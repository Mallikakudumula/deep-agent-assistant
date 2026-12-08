"""DOCUMENT tools: list, search (own BM25 ranking) and read PDF / Word / Markdown / text files."""
import math
import re
from collections import Counter
from pathlib import Path

from .recorder import record

DOCS_DIR = Path(__file__).resolve().parent.parent / "documents"
SUPPORTED = {".md", ".txt", ".pdf", ".docx"}
STOP = set("a an the is are was were be to of in on for and or what which who how do does did can i my me we our you your "
           "it this that with from at by about as if any there their tell give show please should would".split())
K1, B = 1.5, 0.75  # BM25 parameters


def tokenize(text: str) -> list:
    out = []
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOP or len(w) < 2:
            continue
        for suf in ("ing", "ed", "es", "s"):  # light stemming
            if w.endswith(suf) and len(w) - len(suf) >= 3:
                w = w[: -len(suf)]
                break
        out.append(w)
    return out


# ------------------------------------------------------------------ readers (file -> [(location, text)])
def _is_heading(line: str, prev: str) -> bool:
    s, p = line.strip(), prev.rstrip()
    if not s or len(s) > 60 or len(s.split()) > 8 or not s[0].isupper() or s.endswith((".", ",", ";", ":")):
        return False
    return p == "" or p.endswith((".", "!", "?")) or len(p) <= 40


def _read_pdf(path: Path):
    from pypdf import PdfReader

    out = []
    for page_no, page in enumerate(PdfReader(str(path)).pages, 1):
        loc, buf, prev = f"Page {page_no}", [], ""
        sections = []
        for line in (page.extract_text() or "").splitlines():
            if _is_heading(line, prev):
                if buf:
                    sections.append((loc, " ".join(buf)))
                loc, buf = f"Page {page_no} > {line.strip()}", []
            elif line.strip():
                buf.append(line.strip())
            prev = line.strip()
        if buf:
            sections.append((loc, " ".join(buf)))
        out += sections
    return out


def _read_docx(path: Path):
    from docx import Document

    doc = Document(str(path))
    out, loc, buf = [], path.stem, []
    for p in doc.paragraphs:
        if not p.text.strip():
            continue
        if p.style is not None and p.style.name.lower().startswith(("heading", "title")):
            if buf:
                out.append((loc, " ".join(buf)))
            loc, buf = p.text.strip(), []
        else:
            buf.append(p.text.strip())
    if buf:
        out.append((loc, " ".join(buf)))
    for i, tbl in enumerate(doc.tables, 1):
        rows = ["; ".join(c.text.strip() for c in r.cells) for r in tbl.rows]
        if rows:
            out.append((f"Table {i}", " | ".join(rows)))
    return out


def _read_text(path: Path):
    out, loc = [], path.stem
    for block in re.split(r"\n\s*\n", path.read_text(encoding="utf-8", errors="ignore")):
        block = block.strip()
        if not block:
            continue
        if block.startswith("#"):
            loc = block.lstrip("# ").split("\n")[0].strip()
            if "\n" not in block:
                continue
            block = "\n".join(block.split("\n")[1:]).strip()
        out.append((loc, block))
    return out


# ------------------------------------------------------------------ index (rebuilt automatically when files change)
_INDEX = {"sig": None, "chunks": [], "df": Counter(), "avgdl": 1.0}


def _files() -> list:
    return [p for p in sorted(DOCS_DIR.glob("*")) if p.suffix.lower() in SUPPORTED]


def _build_index() -> dict:
    files = _files()
    sig = tuple((p.name, p.stat().st_mtime, p.stat().st_size) for p in files)
    if _INDEX["sig"] == sig:
        return _INDEX
    chunks = []
    for p in files:
        ext = p.suffix.lower()
        try:
            parts = _read_pdf(p) if ext == ".pdf" else _read_docx(p) if ext == ".docx" else _read_text(p)
        except Exception as e:  # one unreadable file must not break search
            print(f"  (could not read {p.name}: {e})")
            continue
        for loc, text in parts:
            toks = tokenize(text) + tokenize(loc) * 2 + tokenize(p.stem.replace("_", " "))  # headings count double
            chunks.append({"file": p.name, "type": ext.lstrip("."), "location": loc, "text": text,
                           "tf": Counter(toks), "len": len(toks)})
    df = Counter()
    for c in chunks:
        df.update(c["tf"].keys())
    _INDEX.update(sig=sig, chunks=chunks, df=df, avgdl=(sum(c["len"] for c in chunks) / len(chunks)) if chunks else 1.0)
    return _INDEX


def bm25_rank(query: str, top_k: int = 5) -> list:
    idx = _build_index()
    q_terms = list(dict.fromkeys(tokenize(query)))
    if not q_terms or not idx["chunks"]:
        return []
    n = len(idx["chunks"])
    need = 2 if len(q_terms) >= 2 else 1  # multi-word queries need at least two matching terms
    scored = []
    for c in idx["chunks"]:
        matched = [t for t in q_terms if t in c["tf"]]
        if len(matched) < need:
            continue
        score = 0.0
        for t in matched:
            idf = math.log(1 + (n - idx["df"][t] + 0.5) / (idx["df"][t] + 0.5))
            tf = c["tf"][t]
            score += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * c["len"] / idx["avgdl"]))
        scored.append((score, c, matched))
    scored.sort(key=lambda x: -x[0])
    return [{"file": c["file"], "type": c["type"], "location": c["location"], "text": c["text"],
             "score": round(s, 2), "matched": m} for s, c, m in scored[:top_k]]


# ------------------------------------------------------------------ tools
def list_documents_data() -> dict:
    idx = _build_index()
    docs = []
    for p in _files():
        docs.append({"name": p.name, "type": p.suffix.lower().lstrip("."), "size_kb": round(p.stat().st_size / 1024, 1),
                     "sections": sum(1 for c in idx["chunks"] if c["file"] == p.name)})
    return {"kind": "doclist", "ok": True, "documents": docs, "error": None}


def list_documents() -> str:
    d = record("list_documents", list_documents_data())
    if not d["documents"]:
        return "No documents are available."
    return "\n".join(f"- {x['name']} ({x['type']}, {x['sections']} sections)" for x in d["documents"])


def search_documents_data(query: str, top_k: int = 5) -> dict:
    out = {"kind": "search", "ok": True, "query": query, "results": [], "error": None}
    if not (query or "").strip():
        return {**out, "ok": False, "error": "Empty query."}
    out["results"] = bm25_rank(query, top_k)
    return out


def search_documents(query: str) -> str:
    d = record("search_documents", search_documents_data(query))
    if d["error"]:
        return f"ERROR: {d['error']}"
    if not d["results"]:
        return "NO_RESULTS: no passage in the documents matches this query."
    return "\n\n".join(f"[{r['file']} > {r['location']} | relevance {r['score']}]\n{r['text']}" for r in d["results"])


def read_document_data(filename: str, max_chars: int = 8000) -> dict:
    out = {"kind": "document", "ok": False, "file": filename, "type": "", "text": "", "chars": 0, "truncated": False, "error": None}
    name = Path(filename or "").name  # block path traversal
    p = DOCS_DIR / name
    if not name or p not in _files():
        out["error"] = f"Document '{filename}' not found. Use list_documents to see the available files."
        return out
    idx = _build_index()
    text = "\n\n".join(f"## {c['location']}\n{c['text']}" for c in idx["chunks"] if c["file"] == name)
    out.update(ok=True, file=name, type=p.suffix.lower().lstrip("."), chars=len(text), truncated=len(text) > max_chars, text=text[:max_chars])
    return out


def read_document(filename: str) -> str:
    d = record("read_document", read_document_data(filename))
    if d["error"]:
        return f"ERROR: {d['error']}"
    return d["text"] + ("\n\n[truncated]" if d["truncated"] else "")
