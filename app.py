"""Web UI server.   Run:  python app.py   then open http://127.0.0.1:5000"""
import json
import os
import threading
import uuid
from datetime import datetime, timezone
import webbrowser
from pathlib import Path

from flask import Flask, Response, jsonify, render_template, request, stream_with_context
from werkzeug.utils import secure_filename

import engine
from agent_tools import a2ui, database, documents
from version import APP_NAME, A2UI_SPEC_VERSION, RELEASE_DATE, __version__

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 15 * 1024 * 1024  # 15 MB uploads
CHAT_STORE = Path(__file__).parent / "data" / "chat_history.json"
CHAT_LOCK = threading.RLock()


def _load_chats():
    try:
        data = json.loads(CHAT_STORE.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def _save_chats(chats):
    CHAT_STORE.parent.mkdir(parents=True, exist_ok=True)
    tmp = CHAT_STORE.with_suffix(".tmp")
    tmp.write_text(json.dumps(chats, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(CHAT_STORE)


def _new_chat():
    now = datetime.now(timezone.utc).isoformat()
    return {"id": uuid.uuid4().hex, "title": "New chat", "created_at": now,
            "updated_at": now, "messages": [], "history": []}



@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/status")
def api_status():
    return jsonify(engine.status())


@app.post("/api/ask")
def api_ask():
    body = request.get_json(silent=True) or {}
    question = str(body.get("question", ""))[:1000]
    action = body.get("action") if isinstance(body.get("action"), dict) else None
    chat_id = str(body.get("conversation_id", ""))

    def stream():
        with CHAT_LOCK:
            chats = _load_chats()
            convo = chats.get(chat_id)
            if not convo:
                convo = _new_chat()
                chat_id_local = convo["id"]
                chats[chat_id_local] = convo
            else:
                chat_id_local = chat_id
            history = convo.setdefault("history", [])
        answer_text = ""
        shown_question = question
        saved_events = []
        for event in engine.run(question, action=action, history=history):
            if event.get("type") == "answer":
                answer_text = event.get("text", "")
            if event.get("type") not in ("done",):
                saved_events.append(event)
            if event.get("type") == "start":
                shown_question = event.get("question") or question
            yield json.dumps({**event, "conversation_id": chat_id_local}, ensure_ascii=False, default=str) + "\n"
        if answer_text:
            now = datetime.now(timezone.utc).isoformat()
            with CHAT_LOCK:
                chats = _load_chats()
                convo = chats.get(chat_id_local)
                if convo is None:
                    convo = {"id": chat_id_local, "title": "New chat", "created_at": now,
                             "updated_at": now, "messages": [], "history": []}
                    chats[chat_id_local] = convo
                convo["history"] = history
                convo.setdefault("turns", []).append({"question": shown_question, "events": saved_events})
                convo["messages"].extend([{"role": "user", "content": shown_question}, {"role": "assistant", "content": answer_text}])
                if convo["title"] == "New chat":
                    convo["title"] = shown_question[:52] + ("…" if len(shown_question) > 52 else "")
                convo["updated_at"] = now
                _save_chats(chats)

    return Response(stream_with_context(stream()), mimetype="application/x-ndjson",
                    headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/api/conversations")
def api_conversations():
    with CHAT_LOCK:
        chats = _load_chats()
        items = sorted(chats.values(), key=lambda c: c.get("updated_at", ""), reverse=True)
        return jsonify(conversations=[{k: c.get(k) for k in ("id", "title", "updated_at")} for c in items])


@app.get("/api/conversations/<chat_id>")
def api_get_conversation(chat_id):
    with CHAT_LOCK:
        convo = _load_chats().get(chat_id)
        if not convo:
            return jsonify(error="Conversation not found."), 404
        return jsonify(convo)


@app.patch("/api/conversations/<chat_id>")
def api_rename_conversation(chat_id):
    title = str((request.get_json(silent=True) or {}).get("title", "")).strip()[:80]
    if not title:
        return jsonify(error="Title cannot be empty."), 400
    with CHAT_LOCK:
        chats = _load_chats()
        if chat_id not in chats:
            return jsonify(error="Conversation not found."), 404
        chats[chat_id]["title"] = title
        chats[chat_id]["updated_at"] = datetime.now(timezone.utc).isoformat()
        _save_chats(chats)
    return jsonify(ok=True)


@app.delete("/api/conversations/<chat_id>")
def api_delete_conversation(chat_id):
    with CHAT_LOCK:
        chats = _load_chats()
        if chat_id not in chats:
            return jsonify(error="Conversation not found."), 404
        del chats[chat_id]
        _save_chats(chats)
    return jsonify(ok=True)


@app.get("/api/version")
def api_version():
    return jsonify(name=APP_NAME, version=__version__, released=RELEASE_DATE, a2ui=A2UI_SPEC_VERSION)


@app.get("/api/health")
def api_health():
    ls = engine.live_status()
    return jsonify(status="ok", version=__version__, database=database.DB_PATH.exists(), llm_ready=ls["ready"], model=ls["model"], warm=engine._WARM["state"])


@app.get("/api/a2ui/capabilities")
def api_capabilities():
    """a2uiClientCapabilities: the catalogs this client can render (sent to agents so they only use supported components)."""
    return jsonify(a2ui.client_capabilities())


@app.post("/api/a2ui/client-error")
def api_client_error():
    """v0.8 client -> server `error`: the renderer tells the agent that something in its interface could not be drawn."""
    return jsonify(ok=engine.report_client_error((request.get_json(silent=True) or {}).get("error")))


@app.get("/api/a2ui/catalog")
def api_catalog():
    """The catalog of components this client can render (A2UI capability advertisement)."""
    return jsonify(a2ui.catalog_info())


@app.post("/api/reset")
def api_reset():
    engine.reset_conversation()
    return jsonify(ok=True)


@app.post("/api/upload")
def api_upload():
    f = request.files.get("file")
    if not f or not f.filename:
        return jsonify(ok=False, error="No file selected."), 400
    name = secure_filename(f.filename)
    if Path(name).suffix.lower() not in documents.SUPPORTED:
        return jsonify(ok=False, error="Supported types: PDF, DOCX, MD, TXT."), 400
    documents.DOCS_DIR.mkdir(exist_ok=True)
    f.save(documents.DOCS_DIR / name)
    return jsonify(ok=True, name=name)


@app.post("/api/settings")
def api_settings():
    """Keys are kept in this process's memory only (never written to disk)."""
    b = request.get_json(silent=True) or {}
    engine.configure_provider(provider=b.get("provider"), api_key=b.get("api_key"), ollama_model=b.get("ollama_model"))
    if b.get("timeout") not in (None, ""):
        engine.set_timeout(b.get("timeout"))
    engine.warm_up_async()
    return jsonify(engine.status())


if __name__ == "__main__":
    if not database.DB_PATH.exists():
        import setup_data

        setup_data.main()
    port = int(os.getenv("PORT", "5000"))
    url = f"http://127.0.0.1:{port}"
    engine.warm_up_async()
    print(f"\n  {APP_NAME} v{__version__} running at {url}   (Ctrl+C to stop)\n")
    if os.getenv("NO_BROWSER") != "1":
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=port, threaded=True, debug=False)
