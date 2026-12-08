"""Checks that the engine turns Deep Agent messages into UI events. Uses a fake agent (imitates LangGraph messages),
so it needs no API key. It also calls the REAL tools, so the structured data that reaches the UI is real."""
import json
import os
import sys
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import engine  # noqa: E402
import setup_data  # noqa: E402
from agent_tools import database as D  # noqa: E402
from agent_tools import a2ui as A  # noqa: E402
from agent_tools import database as D  # noqa: E402
from agent_tools import documents as X  # noqa: E402
from agent_tools import visualize as V  # noqa: E402


class HumanMessage:
    def __init__(self, content): self.content = content


class AIMessage:
    def __init__(self, content="", tool_calls=None): self.content, self.tool_calls = content, tool_calls or []


class ToolMessage:
    def __init__(self, name, content): self.name, self.content = name, content


class FakeAgent:
    """Scripted like a real run: plan -> read skills -> call tools -> answer."""

    def __init__(self):
        self.received = None

    def stream(self, payload, stream_mode="values", config=None):
        self.received = payload["messages"]
        msgs = [HumanMessage("q")]
        yield {"messages": list(msgs)}
        steps = [
            ([{"name": "write_todos", "args": {"todos": [{"content": "Find policy"}, {"content": "Find orders"}]}, "id": "1"},
              {"name": "read_file", "args": {"file_path": "/skills/multi-source-answer/SKILL.md"}, "id": "2"}], None),
            ([{"name": "read_file", "args": {"file_path": "/skills/document-search/SKILL.md"}, "id": "3"},
              {"name": "search_documents", "args": {"query": "refund policy"}, "id": "4"}], ("search_documents", lambda: X.search_documents("refund policy"))),
            ([{"name": "list_tables", "args": {}, "id": "5"}], ("list_tables", D.list_tables)),
            ([{"name": "run_sql_query", "args": {"sql": "SELECT * FROM orders WHERE status='Refunded'"}, "id": "6"}],
             ("run_sql_query", lambda: D.run_sql_query("SELECT * FROM orders WHERE status='Refunded'"))),
            ([{"name": "ls", "args": {"path": "/"}, "id": "7"}], None),
        ]
        for calls, result in steps:
            msgs.append(AIMessage(tool_calls=calls))
            yield {"messages": list(msgs)}
            if result:
                msgs.append(ToolMessage(result[0], result[1]()))
                yield {"messages": list(msgs)}
        msgs.append(AIMessage(content=[{"type": "text", "text": "**Refund policy** (refund_policy.md) and **1 refunded order** (Database)."}]))
        yield {"messages": list(msgs)}


UI_MSGS = json.dumps([
    {"surfaceUpdate": {"surfaceId": "stock", "components": [
        {"id": "root", "component": {"Column": {"children": {"explicitList": ["t", "go"]}}}},
        {"id": "t", "component": {"Text": {"text": {"literalString": "Low stock"}, "usageHint": "h3"}}},
        {"id": "go", "component": {"Button": {"child": "go_t", "action": {"name": "show_pending_orders"}}}},
        {"id": "go_t", "component": {"Text": {"text": {"literalString": "Show pending orders"}}}}]}},
    {"beginRendering": {"surfaceId": "stock", "root": "root"}}])


class FakeUIAgent:
    """First sends an INVALID interface (agent must see the error), then a valid one, then answers."""

    def __init__(self):
        self.received = None

    def stream(self, payload, stream_mode="values", config=None):
        self.received = payload["messages"]
        msgs = [HumanMessage("q")]
        yield {"messages": list(msgs)}
        for call_args in ('[{"surfaceUpdate": {"surfaceId": "stock", "components": []}}]', UI_MSGS):
            msgs.append(AIMessage(tool_calls=[{"name": "render_ui", "args": {"messages": call_args}, "id": "u"}]))
            yield {"messages": list(msgs)}
            msgs.append(ToolMessage("render_ui", A.render_ui(call_args)))
            yield {"messages": list(msgs)}
        msgs.append(AIMessage(content="Here is the stock overview."))
        yield {"messages": list(msgs)}


class TestEngine(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        setup_data.main()

    def setUp(self):
        self.fake = FakeAgent()
        self._old = (engine.live_status, engine.get_agent)
        engine.live_status = lambda: {"ready": True, "model": "fake:model", "reason": "ok"}
        engine.get_agent = lambda: self.fake
        engine._AGENT["model"] = "fake:model"
        engine.reset_conversation()

    def tearDown(self):
        engine.live_status, engine.get_agent = self._old
        engine.reset_conversation()

    def test_event_flow(self):
        ev = list(engine.run("What is the refund policy and which orders were refunded?"))
        types = [e["type"] for e in ev]
        for t in ("start", "plan", "skill", "route", "tool_call", "tool_result", "step", "answer", "done"):
            self.assertIn(t, types)
        self.assertEqual(types[-1], "done")
        self.assertLess(types.index("tool_call"), types.index("tool_result"))
        self.assertEqual([e["name"] for e in ev if e["type"] == "skill"], ["multi-source-answer", "document-search"])
        self.assertEqual(next(e for e in ev if e["type"] == "route" and len(e["sources"]) == 2)["sources"], ["documents", "database"])

    def test_structured_results_reach_the_ui(self):
        ev = list(engine.run("q"))
        res = {e["tool"]: e for e in ev if e["type"] == "tool_result"}
        self.assertEqual(res["list_tables"]["data"]["kind"], "tables")
        self.assertEqual(res["run_sql_query"]["data"]["rows"][0][-1], "Refunded")
        self.assertEqual(res["search_documents"]["data"]["results"][0]["file"], "refund_policy.md")
        self.assertIn("1 row", res["run_sql_query"]["summary"])

    def test_answer_text_from_content_blocks(self):
        ans = next(e for e in engine.run("q") if e["type"] == "answer")
        self.assertIn("Refund policy", ans["text"])

    def test_conversation_memory(self):
        list(engine.run("first question"))
        list(engine.run("follow up"))
        roles = [m["role"] for m in self.fake.received]
        self.assertEqual(roles, ["user", "assistant", "user"])
        self.assertEqual(self.fake.received[-1]["content"], "follow up")
        engine.reset_conversation()
        self.assertEqual(engine.HISTORY, [])

    def test_empty_question(self):
        self.assertEqual(next(iter(engine.run("  ")))["type"], "error")

    def test_not_configured_gives_clear_error(self):
        engine.live_status = lambda: {"ready": False, "model": None, "reason": "No LLM configured."}
        ev = list(engine.run("hello"))
        self.assertEqual([e["type"] for e in ev], ["start", "error", "done"])
        self.assertIn("No LLM", ev[1]["message"])

    def test_agent_crash_becomes_friendly_error(self):
        def boom():
            raise RuntimeError("Error code: 401 - invalid x-api-key")
        engine.get_agent = boom
        ev = list(engine.run("hello"))
        self.assertIn("API key", next(e for e in ev if e["type"] == "error")["message"])
        self.assertEqual(ev[-1]["type"], "done")

    def test_status_exposes_groq_and_ollama(self):
        import os
        engine.live_status = self._old[0]
        os.environ.pop("MODEL_NAME", None)
        self.assertEqual(engine.pick_model(), "groq:openai/gpt-oss-120b")
        self.assertEqual(engine.provider_of(engine.pick_model()), "groq")
        st = engine.status()
        self.assertEqual(set(st["providers"]), {"groq", "ollama"})
        self.assertEqual(len(st["providers"]["groq"]["models"]), 1)
        self.assertEqual(len(st["skills"]), 6)
        self.assertEqual(st["a2ui"]["specVersion"], "0.8")
        self.assertEqual(len(st["a2ui"]["components"]), 26)


class FakeChartAgent:
    """The fast path: ONE sql query, then show_data (real tools), then a short answer."""

    def __init__(self):
        self.received = None

    def stream(self, payload, stream_mode="values", config=None):
        self.received, self.config = payload["messages"], config
        sql = "SELECT department, ROUND(AVG(salary)) AS avg_salary FROM employees GROUP BY department ORDER BY avg_salary DESC"
        msgs = [HumanMessage("q")]
        yield {"messages": list(msgs)}
        msgs.append(AIMessage(tool_calls=[{"name": "run_sql_query", "args": {"sql": sql}, "id": "1"}]))
        yield {"messages": list(msgs)}
        msgs.append(ToolMessage("run_sql_query", D.run_sql_query(sql)))
        yield {"messages": list(msgs)}
        args = {"title": "Average salary by department", "view": "dashboard", "chart": "column", "label_column": "department", "value_columns": "avg_salary", "follow_ups": "Show Sales only"}
        msgs.append(AIMessage(tool_calls=[{"name": "show_data", "args": args, "id": "2"}]))
        yield {"messages": list(msgs)}
        msgs.append(ToolMessage("show_data", V.show_data(**args)))
        yield {"messages": list(msgs)}
        msgs.append(AIMessage(content="Engineering pays the most on average (Database, employees)."))
        yield {"messages": list(msgs)}


class SlowAgent:
    def stream(self, payload, stream_mode="values", config=None):
        for i in range(5):
            time.sleep(0.12)
            yield {"messages": [HumanMessage("q")] + [AIMessage(tool_calls=[{"name": "ls", "args": {}, "id": str(j)}]) for j in range(i + 1)]}


class TestSpeedFeatures(unittest.TestCase):
    def setUp(self):
        self._old = (engine.live_status, engine.get_agent)
        engine.live_status = lambda: {"ready": True, "model": "fake:model", "reason": "ok"}
        engine._AGENT["model"] = "fake:model"
        engine.reset_conversation()

    def tearDown(self):
        engine.live_status, engine.get_agent = self._old
        engine.reset_conversation()
        os.environ.pop("AGENT_TIMEOUT", None)
        engine._TIMEOUT["override"] = None

    def test_show_data_becomes_a_chart_event(self):
        fake = FakeChartAgent()
        engine.get_agent = lambda: fake
        ev = list(engine.run("Compare average salary by department as a bar chart"))
        types = [e["type"] for e in ev]
        self.assertEqual(types.count("tool_call"), 1)            # a single SQL call
        call = next(e for e in ev if e["type"] == "a2ui_call")
        self.assertEqual(call["tool"], "show_data")
        ui = next(e for e in ev if e["type"] == "a2ui")
        self.assertEqual(ui["tool"], "show_data")
        self.assertIn("Dashboard 'Average salary by department'", ui["summary"])
        comps = {c["id"]: c["component"] for m in ui["messages"] if "surfaceUpdate" in m for c in m["surfaceUpdate"]["components"]}
        rows = D.get_result()["rows"]
        self.assertEqual(comps["chart"]["ColumnChart"]["values"], [r[1] for r in rows])  # exact numbers from the database
        self.assertEqual(fake.config, {"recursion_limit": 40})
        self.assertLess(types.index("a2ui"), types.index("answer"))

    def test_time_limit_stops_runaway_runs(self):
        os.environ["AGENT_TIMEOUT"] = "0.25"
        engine.get_agent = lambda: SlowAgent()
        ev = list(engine.run("q"))
        err = next(e for e in ev if e["type"] == "error")
        self.assertIn("too long", err["message"])
        self.assertNotIn("answer", [e["type"] for e in ev])
        self.assertEqual(engine.HISTORY, [])  # a stopped run is not remembered
        self.assertEqual(ev[-1]["type"], "done")

    def test_time_limit_defaults_and_settings(self):
        os.environ.pop("AGENT_TIMEOUT", None)
        self.assertEqual(engine.agent_timeout(), 300.0)
        os.environ["AGENT_TIMEOUT"] = "200"
        self.assertEqual(engine.agent_timeout(), 200.0)
        os.environ["AGENT_TIMEOUT"] = "nonsense"
        self.assertEqual(engine.agent_timeout(), 300.0)
        self.assertEqual(engine.set_timeout("450"), 450.0)        # the Settings dialog wins over the environment
        self.assertEqual(engine.agent_timeout(), 450.0)
        self.assertEqual(engine.set_timeout(5), 30.0)             # clamped to 30 s ... 30 min
        self.assertEqual(engine.set_timeout(99999), 1800.0)
        self.assertIsNone(engine.set_timeout("abc"))
        self.assertIsNone(engine.set_timeout(float("nan")))
        self.assertEqual(engine.agent_timeout(), 1800.0)          # a bad value changes nothing
        self.assertEqual(engine.status()["timeout"], 1800.0)

    def test_settings_api_changes_the_time_limit(self):
        import importlib.util
        if importlib.util.find_spec("flask") is None:
            self.skipTest("Flask is installed through requirements.txt")
        import app
        c = app.app.test_client()
        self.assertEqual(c.post("/api/settings", json={"timeout": 600}).get_json()["timeout"], 600.0)
        self.assertEqual(c.post("/api/settings", json={"timeout": ""}).get_json()["timeout"], 600.0)  # empty field keeps it
        self.assertEqual(c.post("/api/settings", json={"timeout": 10}).get_json()["timeout"], 30.0)

    def test_browser_reported_problems_reach_the_agent_once(self):
        fake = FakeChartAgent()
        engine.get_agent = lambda: fake
        self.assertTrue(engine.report_client_error({"surfaceId": "s", "message": "image blocked: host not allowed"}))
        list(engine.run("again"))
        self.assertIn("Interface problems reported by the browser: surface 's': image blocked", fake.received[-1]["content"])
        list(engine.run("and again"))
        self.assertNotIn("Interface problems", fake.received[-1]["content"])

    def test_prompt_contains_the_schema_and_speed_rules(self):
        import prompts
        p = prompts.system_prompt()
        self.assertIn("employees (12 rows)", p)
        self.assertIn("status TEXT {", p)          # allowed values of short text columns
        self.assertIn("SAME step (parallel)", p)
        self.assertIn("show_data", p)
        self.assertEqual(len(prompts.TOOL_NAMES), 10)
        for name in prompts.TOOL_NAMES:
            self.assertIn(name, p)

    def test_agent_module_matches_prompt_tools(self):
        try:
            import agent
        except ModuleNotFoundError:
            self.skipTest("langchain not installed")
        import prompts
        self.assertEqual(tuple(t.name for t in agent.TOOLS), prompts.TOOL_NAMES)

    def test_groq_and_ollama_provider_configuration(self):
        st = engine.status()["providers"]
        self.assertEqual(set(st), {"groq", "ollama"})
        self.assertEqual(st["groq"]["default"], "groq:openai/gpt-oss-120b")
        self.assertEqual(st["ollama"]["default"], "ollama:qwen2.5:7b")
        self.assertEqual(engine.PROVIDERS["groq"]["env"], "GROQ_API_KEY")
        self.assertEqual(engine.PROVIDERS["groq"]["package"], "langchain-groq")
        self.assertEqual(engine.PROVIDERS["ollama"]["package"], "langchain-ollama")
        self.assertEqual(engine.pick_model(), "groq:openai/gpt-oss-120b")
        engine.configure_provider("ollama", ollama_model="qwen2.5:7b")
        self.assertEqual(engine.pick_model(), "ollama:qwen2.5:7b")
        engine.configure_provider("groq")

    def test_groq_key_validation(self):
        import os
        engine.live_status = self._old[0]
        old = os.environ.pop("GROQ_API_KEY", None)
        try:
            live = engine.live_status()
            self.assertFalse(live["ready"])
            self.assertIn("GROQ_API_KEY", live["reason"])
            os.environ["GROQ_API_KEY"] = "gsk_test"
            self.assertIsNone(engine.wrong_key_message("groq", "gsk_test"))
        finally:
            os.environ.pop("GROQ_API_KEY", None)
            if old is not None:
                os.environ["GROQ_API_KEY"] = old

    def test_friendly_errors_groq_cases(self):
        self.assertIn("broken tool call", engine._friendly_error(RuntimeError("Error code: 400 - {'error': {'code': 'tool_use_failed'}}")))
        self.assertIn("switch to Ollama", engine._friendly_error(RuntimeError("Error code: 413 - Request too large for model on tokens per minute (TPM)")))
        self.assertIn("rate limit", engine._friendly_error(RuntimeError("Error code: 429 - Rate limit reached")))

    def test_fixed_model_cannot_be_overridden_by_settings(self):
        import os
        old = os.environ.get("MODEL_NAME")
        try:
            os.environ["MODEL_NAME"] = "xai:grok-4.3"
            self.assertEqual(engine.pick_model(), "groq:openai/gpt-oss-120b")
        finally:
            os.environ.pop("MODEL_NAME", None)
            if old is not None:
                os.environ["MODEL_NAME"] = old

    def test_settings_endpoint_selects_ollama(self):
        import importlib.util, os
        if importlib.util.find_spec("flask") is None:
            self.skipTest("Flask is installed through requirements.txt")
        import app
        old = os.environ.get("GROQ_API_KEY")
        warm, engine.warm_up_async = engine.warm_up_async, lambda: None
        try:
            j = app.app.test_client().post("/api/settings", json={"provider": "ollama", "ollama_model": "qwen2.5:7b"}).get_json()
            self.assertEqual(j["provider"], "ollama")
            self.assertEqual(j["live"]["model"], "ollama:qwen2.5:7b")
            self.assertEqual(set(j["providers"]), {"groq", "ollama"})
        finally:
            engine.warm_up_async = warm
            if old is not None: os.environ["GROQ_API_KEY"] = old

    def test_friendly_errors_for_limits_and_permission(self):
        self.assertIn("rate limit", engine._friendly_error(RuntimeError("Error code: 429 - too many requests")))
        self.assertIn("credits", engine._friendly_error(RuntimeError("Your account has no credits or licenses")))
        self.assertIn("denied access", engine._friendly_error(RuntimeError("Error code: 403 - no access to model")))
        self.assertIn("API key", engine._friendly_error(RuntimeError("Incorrect API key provided")))   # existing behaviour kept
        self.assertTrue(engine._friendly_error(RuntimeError("id req_4291 failed")).startswith("RuntimeError"))  # no false match

    def test_warm_up_builds_the_index(self):
        engine.live_status = lambda: {"ready": False, "model": None, "reason": "x"}
        engine.warm_up()
        self.assertEqual(engine._WARM["state"], "ready")
        self.assertIsNotNone(engine._WARM["seconds"])


class TestEngineA2UI(unittest.TestCase):
    def setUp(self):
        self.fake = FakeUIAgent()
        self._old = (engine.live_status, engine.get_agent)
        engine.live_status = lambda: {"ready": True, "model": "fake:model", "reason": "ok"}
        engine.get_agent = lambda: self.fake
        engine._AGENT["model"] = "fake:model"
        engine.reset_conversation()

    def tearDown(self):
        engine.live_status, engine.get_agent = self._old
        engine.reset_conversation()

    def test_invalid_then_valid_interface(self):
        ev = list(engine.run("show stock"))
        types = [e["type"] for e in ev]
        self.assertEqual(types.count("a2ui_call"), 2)
        err = next(e for e in ev if e["type"] == "a2ui_error")
        self.assertIn("components", err["message"])
        ui = next(e for e in ev if e["type"] == "a2ui")
        self.assertEqual(ui["surfaces"], ["stock"])
        self.assertEqual(ui["components"], 4)
        self.assertEqual(ui["messages"][-1]["beginRendering"]["root"], "root")
        self.assertLess(types.index("a2ui_error"), types.index("a2ui"))
        self.assertLess(types.index("a2ui"), types.index("answer"))

    def test_button_press_goes_back_to_the_agent(self):
        list(engine.run("show stock"))
        ev = list(engine.run("Show pending orders", action={"surfaceId": "stock", "sourceComponentId": "go", "name": "show_pending_orders", "context": {}}))
        start = next(e for e in ev if e["type"] == "start")
        self.assertTrue(start["via_action"])
        self.assertEqual(start["question"], "Show pending orders")
        sent = self.fake.received[-1]["content"]
        self.assertIn("[USER INTERFACE ACTION]", sent)
        self.assertIn("show_pending_orders", sent)
        self.assertIn("surfaces on screen: stock", sent)  # the agent is told which interface is on screen

    def test_forged_action_never_reaches_the_agent(self):
        list(engine.run("show stock"))
        self.fake.received = None
        ev = list(engine.run("", action={"surfaceId": "stock", "sourceComponentId": "go", "name": "drop_everything", "context": {}}))
        self.assertEqual([e["type"] for e in ev], ["error", "done"])
        self.assertIsNone(self.fake.received)

    def test_new_chat_clears_interfaces(self):
        list(engine.run("show stock"))
        self.assertEqual(len(A.surfaces_summary()), 1)
        engine.reset_conversation()
        self.assertEqual(A.surfaces_summary(), [])


if __name__ == "__main__":
    unittest.main()
