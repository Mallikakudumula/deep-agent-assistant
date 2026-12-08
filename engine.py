"""The engine runs the Deep Agent and converts its messages into a live stream of EVENTS for the UI / CLI.

Event types: start, route, plan, skill, tool_call, tool_result, a2ui_call, a2ui, a2ui_error, step, notice, answer, error, done
There is NO rule-based fallback: the LLM-driven Deep Agent is the only brain.
"""
import importlib.util
import json
import os
import re
import threading
import time
from pathlib import Path

from agent_tools import a2ui, database, documents
from agent_tools.recorder import pop_record
from version import A2UI_SPEC_VERSION, APP_NAME, RELEASE_DATE, __version__

BASE = Path(__file__).parent
try:
    from dotenv import load_dotenv

    load_dotenv(BASE / ".env")
except ImportError:
    pass
SKILLS_DIR = BASE / "skills"

TOOL_SOURCE = {
    "list_tables": "database", "describe_table": "database", "run_sql_query": "database",
    "list_documents": "documents", "search_documents": "documents", "read_document": "documents",
    "web_search": "web", "fetch_webpage": "web",
}
UI_TOOLS = ("render_ui", "show_data")
SKILL_SOURCE = {"database-search": "database", "document-search": "documents", "web-search": "web"}


DEFAULT_TIMEOUT, MIN_TIMEOUT, MAX_TIMEOUT = 300.0, 30.0, 1800.0

# Two supported providers: Groq (cloud) and Ollama (local).
DEFAULT_PROVIDER = "groq"
DEFAULT_MODELS = {"groq": "openai/gpt-oss-120b", "ollama": "qwen2.5:7b"}
_SETTINGS = {"provider": DEFAULT_PROVIDER, "ollama_model": DEFAULT_MODELS["ollama"]}
_TIMEOUT = {"override": None}  # set from the Settings dialog (kept in memory)

PROVIDERS = {
    "groq": {"label": "Groq", "env": "GROQ_API_KEY", "package": "langchain-groq",
             "models": [{"id": "groq:openai/gpt-oss-120b", "label": "OpenAI GPT-OSS 120B"}], "default": "groq:openai/gpt-oss-120b"},
    "ollama": {"label": "Ollama (local)", "env": None, "package": "langchain-ollama",
               "models": [{"id": "ollama:qwen2.5:7b", "label": "Qwen 2.5 7B"}], "default": "ollama:qwen2.5:7b"},
}


def selected_provider() -> str:
    return _SETTINGS.get("provider", DEFAULT_PROVIDER)


def pick_model():
    provider = selected_provider()
    if provider == "ollama":
        name = str(_SETTINGS.get("ollama_model") or DEFAULT_MODELS["ollama"]).strip()
        return name if name.startswith("ollama:") else f"ollama:{name}"
    return PROVIDERS["groq"]["default"]


def provider_of(model: str) -> str:
    return "ollama" if (model or "").startswith("ollama:") else "groq" if (model or "").startswith("groq:") else ""


def normalize_model(provider: str, model: str = "") -> str:
    if provider == "ollama":
        name = (model or DEFAULT_MODELS["ollama"]).strip()
        return name if name.startswith("ollama:") else f"ollama:{name}"
    return PROVIDERS["groq"]["default"] if provider == "groq" else ""


def configure_provider(provider=None, api_key=None, ollama_model=None):
    if provider in PROVIDERS:
        _SETTINGS["provider"] = provider
    if api_key:
        os.environ["GROQ_API_KEY"] = str(api_key).strip()
    if ollama_model:
        _SETTINGS["ollama_model"] = str(ollama_model).strip()
    reset_agent()
    return pick_model()


def wrong_key_message(prov: str, key: str):
    if prov == "groq" and key and key.startswith(("xai-", "sk-ant-", "sk-proj-")):
        return "Please paste a Groq API key (it starts with 'gsk_')."
    return None

def agent_timeout() -> float:
    """Seconds one question may take. Settings dialog > AGENT_TIMEOUT environment variable > 300."""
    if _TIMEOUT["override"] is not None:
        return _TIMEOUT["override"]
    try:
        return float(os.getenv("AGENT_TIMEOUT", str(DEFAULT_TIMEOUT)))
    except ValueError:
        return DEFAULT_TIMEOUT


def set_timeout(value):
    """Change the time limit at run time (30 s to 30 min). Returns the value used, or None if it was not a number."""
    try:
        v = float(value)
    except (TypeError, ValueError):
        return None
    if v != v:  # NaN
        return None
    _TIMEOUT["override"] = max(MIN_TIMEOUT, min(MAX_TIMEOUT, v))
    return _TIMEOUT["override"]


# Backwards-compatible constants used by existing tests and integrations.
FIXED_PROVIDER = "groq"
FIXED_MODEL = PROVIDERS["groq"]["default"]

# --------------------------------------------------------------------------- skills
def list_skills() -> list:
    out = []
    for p in sorted(SKILLS_DIR.glob("*/SKILL.md")):
        head = re.search(r"^---\s*(.*?)\s*---", p.read_text(encoding="utf-8"), re.S)
        name, desc = p.parent.name, ""
        if head:
            n = re.search(r"^name:\s*(.+)$", head.group(1), re.M)
            d = re.search(r"^description:\s*(.+?)(?=^\w+:|\Z)", head.group(1), re.M | re.S)
            name = n.group(1).strip() if n else name
            desc = " ".join(d.group(1).split()) if d else ""
        out.append({"name": name, "description": desc, "path": f"skills/{p.parent.name}/SKILL.md", "source": SKILL_SOURCE.get(name)})
    return out


def skill_info(name: str) -> dict:
    return next((item for item in list_skills() if item["name"] == name), {"name": name, "description": "", "path": "", "source": SKILL_SOURCE.get(name)})


HISTORY: list = []
CLIENT_ERRORS: list = []
_AGENT = {"obj": None, "model": None}
_AGENT_LOCK = threading.Lock()
_WARM = {"state": "idle", "seconds": None}

SAMPLES = [
    {"source": "database", "text": "Who are the top paid employees?"},
    {"source": "database", "text": "Which products are low on stock?"},
    {"source": "database", "text": "List all pending orders"},
    {"source": "chart", "text": "Show product stock as a chart"},
    {"source": "chart", "text": "Compare average salary by department as a bar chart"},
    {"source": "chart", "text": "Show orders by status as a pie chart"},
    {"source": "chart", "text": "Show quantity ordered per day as a line chart"},
    {"source": "documents", "text": "How many sick leave days do I get?"},
    {"source": "documents", "text": "What is the probation period for new employees?"},
    {"source": "documents", "text": "What are the password rules?"},
    {"source": "web", "text": "What is LangChain deep agents skills?"},
    {"source": "multi", "text": "What is the refund policy and which orders were refunded?"},
    {"source": "multi", "text": "Show product stock and latest laptop market trends"},
    {"source": "none", "text": "What is the cafeteria menu for Friday?"},
    {"source": "none", "text": "DROP TABLE employees"},
]


def live_status() -> dict:
    model = pick_model()
    if not model:
        return {"ready": False, "model": None, "reason": "No language model is configured. Open Settings and choose Groq or Ollama."}
    prov = provider_of(model)
    cfg = PROVIDERS.get(prov)
    if cfg and cfg["env"] and not os.getenv(cfg["env"]):
        return {"ready": False, "model": model, "reason": f"{cfg['env']} is missing for the model '{model}'."}
    if cfg and cfg["env"]:
        wrong = wrong_key_message(prov, os.getenv(cfg["env"], "").strip())
        if wrong:
            return {"ready": False, "model": model, "reason": wrong}
    if importlib.util.find_spec("deepagents") is None:
        return {"ready": False, "model": model, "reason": "The 'deepagents' package is not installed. Run: pip install -r requirements.txt"}
    if cfg and importlib.util.find_spec(cfg["package"].replace("-", "_")) is None:
        return {"ready": False, "model": model, "reason": f"Install the provider package: pip install {cfg['package']}"}
    return {"ready": True, "model": model, "reason": "Live Deep Agent ready"}


def get_agent():
    from agent import build_agent

    model = pick_model()
    with _AGENT_LOCK:
        if _AGENT["obj"] is None or _AGENT["model"] != model:
            _AGENT["obj"], _AGENT["model"] = build_agent(model), model
        return _AGENT["obj"]


def reset_agent():
    with _AGENT_LOCK:
        _AGENT.update(obj=None, model=None)
    _WARM.update(state="idle", seconds=None)


def warm_up():
    """Pre-load everything that is slow the first time (document index, agent graph) so the first question is not delayed."""
    t0 = time.time()
    _WARM.update(state="warming", seconds=None)
    try:
        documents.list_documents_data()          # builds the BM25 index
        if live_status()["ready"]:
            get_agent()
        _WARM.update(state="ready", seconds=round(time.time() - t0, 2))
    except Exception as e:  # warm-up must never crash the app
        _WARM.update(state=f"error: {type(e).__name__}", seconds=None)


def warm_up_async():
    threading.Thread(target=warm_up, daemon=True).start()


def reset_conversation():
    HISTORY.clear()
    CLIENT_ERRORS.clear()
    a2ui.reset_surfaces()
    database.reset_results()


def report_client_error(err) -> bool:
    text = a2ui.clean_client_error(err)
    if text and len(CLIENT_ERRORS) < 5:
        CLIENT_ERRORS.append(text)
    return bool(text)


def status() -> dict:
    tables = database.list_tables_data()
    docs = documents.list_documents_data()
    return {
        "version": {"app": __version__, "name": APP_NAME, "released": RELEASE_DATE, "a2ui": A2UI_SPEC_VERSION},
        "live": live_status(),
        "warm": dict(_WARM),
        "timeout": agent_timeout(),
        "database": {"ready": database.DB_PATH.exists(), "tables": tables.get("tables", [])},
        "documents": docs["documents"],
        "web": {"tools": ["web_search", "fetch_webpage"], "provider": "DuckDuckGo / Wikipedia (own HTTP tools)"},
        "skills": list_skills(),
        "a2ui": {"specVersion": a2ui.SPEC_VERSION, "components": list(a2ui.CATALOG), "counts": a2ui.catalog_info()["counts"],
                 "mediaHosts": a2ui.media_hosts(), "surfaces": a2ui.surfaces_summary()},
        "samples": SAMPLES,
        "provider": selected_provider(), "providers": {k: {"label": v["label"], "default": v["default"],
                                      "models": v["models"], "needs_key": bool(v["env"])} for k, v in PROVIDERS.items()},
    }


# --------------------------------------------------------------------------- helpers
def summarize(data: dict) -> str:
    kind = data.get("kind", "raw")
    if data.get("error"):
        return f"Failed: {data['error']}"
    if kind == "tables":
        return f"{len(data['tables'])} tables found"
    if kind == "schema":
        return f"Table '{data['table']}': {len(data['columns'])} columns"
    if kind == "sql":
        n = len(data["rows"])
        return f"{n} row{'s' if n != 1 else ''} returned" + (" (more exist)" if data.get("truncated") else "")
    if kind == "doclist":
        return f"{len(data['documents'])} documents available"
    if kind == "search":
        res = data["results"]
        files = {r["file"] for r in res}
        return f"{len(res)} passage{'s' if len(res) != 1 else ''} in {len(files)} file{'s' if len(files) != 1 else ''}" if res else "No matching passages"
    if kind == "document":
        return f"Read {data['file']} ({data['chars']} characters)"
    if kind == "websearch":
        n = len(data["results"])
        base = f"{n} result{'s' if n != 1 else ''} via {data['provider']}" if n else "No web results"
        return base + (" (cached)" if data.get("cached") else "")
    if kind == "webpage":
        return f"Fetched: {data.get('title') or data['url']}" + (" (cached)" if data.get("cached") else "")
    return "Tool finished"


def _text(content) -> str:
    if isinstance(content, list):
        return "".join(b.get("text", "") for b in content if isinstance(b, dict) and b.get("type", "text") == "text")
    return str(content or "")


def _friendly_error(e: Exception) -> str:
    name, msg = type(e).__name__, str(e)
    low = msg.lower()
    if "api key" in low or "authentication" in low or "401" in low or "invalid x-api-key" in low:
        return "The LLM rejected the API key. Check the key in Settings."
    if re.search(r"\b429\b", low) or "rate limit" in low or "quota" in low or "insufficient" in low or "credits" in low:
        return f"The LLM provider refused the request: rate limit reached or no credits left on the account. Wait a moment or check the account. ({msg[:120]})"
    if "tool_use_failed" in low or "failed to call a function" in low:
        return f"The model returned a broken tool call. Please try asking again. ({msg[:120]})"
    if re.search(r"\b413\b", low) or "request too large" in low or "tokens per minute" in low:
        return f"The Groq request exceeded its current size or rate limit. Try again shortly, shorten the question, or switch to Ollama in Settings. ({msg[:120]})"
    if re.search(r"\b403\b", low) or "permission" in low:
        return f"The selected LLM provider denied access. Check its model access and credentials. ({msg[:120]})"
    if "model" in low and ("not found" in low or "does not exist" in low or "404" in low):
        return f"Groq did not accept the configured model. Check model availability and account access. ({msg[:120]})"
    if "connection" in low or "connect" in low:
        provider = selected_provider()
        hint = "Make sure Ollama is running locally." if provider == "ollama" else "Check your internet connection and Groq service status."
        return f"Could not reach {PROVIDERS[provider]['label']}. {hint} ({msg[:120]})"
    if "recursion" in low:
        return "The agent needed too many steps for this question. Try a simpler question."
    return f"{name}: {msg[:300]}"


# --------------------------------------------------------------------------- the event stream
def run(question: str, action: dict = None, history: list = None):
    """`action` = a userAction coming from a button in an interface the agent built earlier (A2UI)."""
    t0 = time.time()

    def ev(type_, **kw):
        kw.update(type=type_, t=int((time.time() - t0) * 1000))
        return kw

    shown = (question or "").strip()
    q = shown
    if action is not None:
        res = a2ui.resolve_action(action)
        if not res["ok"]:
            yield ev("error", message=res["error"])
            yield ev("done")
            return
        q, shown = res["message"], res["label"]
    if not q:
        yield ev("error", message="Please type a question.")
        yield ev("done")
        return
    ls = live_status()
    yield ev("start", question=shown, model=ls["model"], via_action=action is not None, timeout=agent_timeout())
    if not ls["ready"]:
        yield ev("error", message=ls["reason"])
        yield ev("done")
        return
    try:
        yield from _run_agent(q, ev, t0, history if history is not None else HISTORY)
    except Exception as e:
        yield ev("error", message=_friendly_error(e))
    yield ev("done")


def _run_agent(q, ev, t0, history):
    agent = get_agent()
    yield ev("step", title="Understanding the question", detail="The Deep Agent (LLM) is reading your question and deciding what to do.")
    notes = ""
    shown_surfaces = a2ui.surfaces_summary()
    if shown_surfaces:
        notes += "\n\n[Interface state: surfaces on screen: " + ", ".join(f"{s['surfaceId']} ({s['components']} components)" for s in shown_surfaces) + "]"
    if CLIENT_ERRORS:
        notes += "\n\n[Interface problems reported by the browser: " + "; ".join(CLIENT_ERRORS) + "]"
        CLIENT_ERRORS.clear()
    messages = history[-6:] + [{"role": "user", "content": q + notes}]
    limit = agent_timeout()
    seen, used, final = 0, [], ""
    for chunk in agent.stream({"messages": messages}, stream_mode="values", config={"recursion_limit": 40}):
        msgs = chunk["messages"]
        for m in msgs[seen:]:
            kind = m.__class__.__name__
            if kind == "AIMessage":
                calls = getattr(m, "tool_calls", None) or []
                for c in calls:
                    yield from _on_call(c, used, ev)
                if not calls and _text(m.content).strip():
                    final = _text(m.content)
            elif kind == "ToolMessage" and getattr(m, "name", None) in UI_TOOLS:
                data = pop_record(m.name) or {"kind": "a2ui", "ok": False, "error": _text(m.content), "messages": [], "surfaces": [], "components": 0}
                if data["ok"]:
                    what = f"{data.get('view', 'interface').title()} '{data['title']}': " if m.name == "show_data" else ""
                    yield ev("a2ui", tool=m.name, messages=data["messages"], surfaces=data["surfaces"], components=data["components"],
                             summary=f"{what}surface {', '.join(data['surfaces']) or '(removed)'}, {data['components']} components")
                else:
                    yield ev("a2ui_error", tool=m.name, message=data["error"])
            elif kind == "ToolMessage" and getattr(m, "name", None) in TOOL_SOURCE:
                data = pop_record(m.name) or {"kind": "raw", "ok": True, "raw": _text(m.content)}
                yield ev("tool_result", tool=m.name, source=TOOL_SOURCE[m.name], summary=summarize(data), data=data)
        seen = len(msgs)
        if time.time() - t0 > limit:
            yield ev("error", message=f"Stopped after {int(limit)} seconds. The agent was taking too long. Try a simpler question. You can raise the limit in Settings (Time limit) or with AGENT_TIMEOUT.")
            return
    if not final:
        final = "The agent finished without writing an answer. Please try rephrasing the question."
    history.extend([{"role": "user", "content": q}, {"role": "assistant", "content": final}])
    yield ev("answer", text=final, model=_AGENT["model"])


def _on_call(c, used, ev):
    name, args = c.get("name"), c.get("args") or {}
    if name == "write_todos":
        items = [t.get("content", "") for t in args.get("todos", []) if isinstance(t, dict)]
        yield ev("plan", items=items or ["Planning the steps"])
    elif name in TOOL_SOURCE:
        src = TOOL_SOURCE[name]
        if src not in used:
            used.append(src)
            yield ev("route", sources=list(used), reason="The agent chose this source while working on your question.")
        shown = args.get("sql") or args.get("query") or args.get("table") or args.get("filename") or args.get("url") or ""
        yield ev("tool_call", tool=name, source=src, input=str(shown) or "(no input)")
    elif name in UI_TOOLS:
        detail = json.dumps(args, ensure_ascii=False) if name == "show_data" else ""
        yield ev("a2ui_call", tool=name, chars=len(str(args.get("messages", ""))) or len(detail), detail=detail[:300])
    elif name == "read_file" and "SKILL.md" in str(args.get("file_path", args.get("path", ""))):
        sname = Path(str(args.get("file_path", args.get("path", "")))).parent.name
        sk = skill_info(sname)
        yield ev("skill", name=sk["name"], description=sk["description"], path=sk["path"], source=sk["source"])
    else:
        yield ev("step", title=f"Agent built-in tool: {name}", detail="Deep Agent capability (planning, files or sub-agents).")
