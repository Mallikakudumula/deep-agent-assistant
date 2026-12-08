"""WEB tools written with the Python standard library only:
  web_search    - DuckDuckGo HTML endpoint, with Wikipedia's search API as a backup
  fetch_webpage - download a page and extract its readable text
Both refuse private/local addresses (SSRF protection) and always return plain errors instead of crashing."""
import html
import time
import ipaddress
import json
import os
import re
import socket
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser

from .recorder import record

UA = "Mozilla/5.0 (compatible; DeepAgentStudent/1.0)"
TIMEOUT = 8
MAX_BYTES = 1_500_000


# ------------------------------------------------------------------ small TTL cache (repeat questions are instant)
_CACHE: dict = {}
CACHE_TTL = 600        # successful results
FAIL_TTL = 45          # failures (so an offline PC does not wait for timeouts again and again)


def _cache_get(key):
    hit = _CACHE.get(key)
    if hit and time.time() < hit[0]:
        return hit[1]
    return None


def _cache_put(key, value, ttl):
    if len(_CACHE) > 200:
        _CACHE.clear()
    _CACHE[key] = (time.time() + ttl, value)
    return value


def clear_cache() -> None:
    _CACHE.clear()


# ------------------------------------------------------------------ safe HTTP
def check_public_url(url: str):
    """Returns (ok, reason). Only http/https to public internet addresses."""
    p = urllib.parse.urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        return False, "Only http(s) URLs are allowed."
    if os.getenv("ALLOW_PRIVATE_URLS") == "1":  # used only by the automated tests
        return True, ""
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80))
    except socket.gaierror:
        return False, f"Could not resolve host '{p.hostname}'."
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            return False, "Private or local addresses are blocked."
    return True, ""


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        ok, why = check_public_url(newurl)
        if not ok:
            raise urllib.error.URLError(f"Redirect blocked: {why}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def http_get(url: str, data: dict = None):
    """Returns (text, content_type, final_url). Raises on any problem (callers turn it into an error string)."""
    ok, why = check_public_url(url)
    if not ok:
        raise ValueError(why)
    body = urllib.parse.urlencode(data).encode() if data else None
    req = urllib.request.Request(url, data=body, headers={"User-Agent": UA, "Accept-Language": "en"})
    opener = urllib.request.build_opener(_SafeRedirect)
    with opener.open(req, timeout=TIMEOUT) as r:
        raw = r.read(MAX_BYTES)
        ctype = r.headers.get("Content-Type", "")
        m = re.search(r"charset=([\w-]+)", ctype)
        return raw.decode(m.group(1) if m else "utf-8", errors="replace"), ctype, r.geturl()


# ------------------------------------------------------------------ HTML helpers
class _SearchParser(HTMLParser):
    """Collects DuckDuckGo result links (class result__a) and snippets (class result__snippet)."""

    def __init__(self):
        super().__init__()
        self.results, self._mode, self._buf, self._href = [], None, [], ""

    def handle_starttag(self, tag, attrs):
        if tag != "a":
            return
        a = dict(attrs)
        cls = a.get("class") or ""
        if "result__a" in cls:
            self._mode, self._buf, self._href = "title", [], a.get("href", "")
        elif "result__snippet" in cls:
            self._mode, self._buf = "snippet", []

    def handle_data(self, data):
        if self._mode:
            self._buf.append(data)

    def handle_endtag(self, tag):
        if tag != "a" or not self._mode:
            return
        text = " ".join("".join(self._buf).split())
        if self._mode == "title":
            self.results.append({"title": text, "url": _unwrap_ddg(self._href), "snippet": ""})
        elif self.results:
            self.results[-1]["snippet"] = text
        self._mode = None


def _unwrap_ddg(href: str) -> str:
    href = html.unescape(href)
    if href.startswith("//"):
        href = "https:" + href
    q = urllib.parse.parse_qs(urllib.parse.urlparse(href).query)
    return q["uddg"][0] if "uddg" in q else href


def parse_ddg_html(page: str) -> list:
    p = _SearchParser()
    p.feed(page)
    return [r for r in p.results if r["title"] and r["url"].startswith("http")]


def parse_wikipedia(payload: dict) -> list:
    out = []
    for item in payload.get("query", {}).get("search", []):
        title = item.get("title", "")
        snippet = " ".join(re.sub(r"<[^>]+>", "", html.unescape(item.get("snippet", ""))).split())
        out.append({"title": title, "snippet": snippet, "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(title.replace(" ", "_"))})
    return out


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "aside"}
    BLOCK = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "section", "article", "table"}

    def __init__(self):
        super().__init__()
        self.title, self.parts, self._skip, self._in_title = "", [], 0, False

    def handle_starttag(self, tag, attrs):
        if tag in self.SKIP:
            self._skip += 1
        elif tag == "title":
            self._in_title = True
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag in self.SKIP and self._skip:
            self._skip -= 1
        elif tag == "title":
            self._in_title = False
        elif tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
        elif not self._skip:
            self.parts.append(data)


def html_to_text(page: str):
    p = _TextExtractor()
    p.feed(page)
    text = re.sub(r"[ \t]+", " ", "".join(p.parts))
    text = "\n".join(line.strip() for line in text.splitlines())
    return " ".join(p.title.split()), re.sub(r"\n{3,}", "\n\n", text).strip()


# ------------------------------------------------------------------ tools
def web_search_data(query: str, max_results: int = 5) -> dict:
    out = {"kind": "websearch", "ok": False, "query": query, "provider": "", "results": [], "error": None, "cached": False}
    if not (query or "").strip():
        out["error"] = "Empty query."
        return out
    key = ("search", query.strip().lower(), max_results)
    hit = _cache_get(key)
    if hit:
        return {**hit, "cached": True}
    errors = []
    try:
        page, _, _ = http_get("https://html.duckduckgo.com/html/", {"q": query})
        res = parse_ddg_html(page)[:max_results]
        if res:
            return _cache_put(key, {**out, "ok": True, "provider": "DuckDuckGo", "results": res}, CACHE_TTL)
        errors.append("DuckDuckGo returned no results")
    except Exception as e:
        errors.append(f"DuckDuckGo failed: {e}")
    try:
        url = "https://en.wikipedia.org/w/api.php?" + urllib.parse.urlencode(
            {"action": "query", "list": "search", "srsearch": query, "format": "json", "srlimit": max_results})
        text, _, _ = http_get(url)
        res = parse_wikipedia(json.loads(text))
        return _cache_put(key, {**out, "ok": True, "provider": "Wikipedia", "results": res}, CACHE_TTL)
    except Exception as e:
        errors.append(f"Wikipedia failed: {e}")
    out["error"] = "Web search is unavailable (" + "; ".join(errors) + "). Check the internet connection."
    return _cache_put(key, out, FAIL_TTL)


def web_search(query: str) -> str:
    d = record("web_search", web_search_data(query))
    if d["error"]:
        return f"ERROR: {d['error']}"
    if not d["results"]:
        return "NO_RESULTS: the web search found nothing."
    return f"(via {d['provider']})\n\n" + "\n\n".join(f"{r['title']}\n{r['snippet']}\nURL: {r['url']}" for r in d["results"])


def fetch_webpage_data(url: str, max_chars: int = 6000) -> dict:
    out = {"kind": "webpage", "ok": False, "url": url, "title": "", "text": "", "truncated": False, "error": None, "cached": False}
    key = ("page", url, max_chars)
    hit = _cache_get(key)
    if hit:
        return {**hit, "cached": True}
    try:
        page, ctype, final = http_get(url)
        if "html" not in ctype.lower() and "text" not in ctype.lower():
            out["error"] = f"Unsupported content type: {ctype or 'unknown'}"
            return out
        title, text = html_to_text(page) if "html" in ctype.lower() else ("", page)
        out.update(ok=True, url=final, title=title, text=text[:max_chars], truncated=len(text) > max_chars)
        return _cache_put(key, out, CACHE_TTL)
    except Exception as e:
        out["error"] = f"Could not fetch the page: {e}"
    return _cache_put(key, out, FAIL_TTL)


def fetch_webpage(url: str) -> str:
    d = record("fetch_webpage", fetch_webpage_data(url))
    if d["error"]:
        return f"ERROR: {d['error']}"
    return f"Title: {d['title']}\nURL: {d['url']}\n\n{d['text']}" + ("\n\n[truncated]" if d["truncated"] else "")
