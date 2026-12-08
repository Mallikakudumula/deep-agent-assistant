"""Persistence tests for the local browser chat-history API."""
import importlib.util
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

if importlib.util.find_spec("flask") is None:
    raise unittest.SkipTest("Flask is installed through requirements.txt")

import app
import engine


class AIMessage:
    def __init__(self, content):
        self.content = content
        self.tool_calls = []


class HumanMessage:
    def __init__(self, content):
        self.content = content


class FakeAgent:
    def stream(self, payload, stream_mode="values", config=None):
        yield {"messages": [HumanMessage("question")]}
        yield {"messages": [HumanMessage("question"), AIMessage("Saved answer")]}


class TestChatHistory(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.old_store = app.CHAT_STORE
        app.CHAT_STORE = Path(self.temp.name) / "chat_history.json"
        self.client = app.app.test_client()
        self.old_live, self.old_agent = engine.live_status, engine.get_agent
        engine.live_status = lambda: {"ready": True, "model": engine.FIXED_MODEL, "reason": "ok"}
        engine.get_agent = lambda: FakeAgent()
        engine._AGENT["model"] = engine.FIXED_MODEL

    def tearDown(self):
        app.CHAT_STORE = self.old_store
        engine.live_status, engine.get_agent = self.old_live, self.old_agent
        engine.reset_conversation()
        self.temp.cleanup()

    def test_saves_reopens_renames_and_deletes_conversation(self):
        response = self.client.post("/api/ask", json={"question": "Hello agent", "conversation_id": "chat-1"})
        events = [json.loads(line) for line in response.get_data(as_text=True).splitlines() if line.strip()]
        self.assertEqual(events[0]["conversation_id"], "chat-1")
        self.assertTrue(any(e.get("type") == "answer" for e in events))

        saved = self.client.get("/api/conversations/chat-1")
        self.assertEqual(saved.status_code, 200)
        convo = saved.get_json()
        self.assertEqual(convo["title"], "Hello agent")
        self.assertEqual(convo["messages"][-1]["content"], "Saved answer")

        renamed = self.client.patch("/api/conversations/chat-1", json={"title": "Renamed chat"})
        self.assertEqual(renamed.status_code, 200)
        self.assertEqual(self.client.get("/api/conversations").get_json()["conversations"][0]["title"], "Renamed chat")

        deleted = self.client.delete("/api/conversations/chat-1")
        self.assertEqual(deleted.status_code, 200)
        self.assertEqual(self.client.get("/api/conversations/chat-1").status_code, 404)


if __name__ == "__main__":
    unittest.main()
