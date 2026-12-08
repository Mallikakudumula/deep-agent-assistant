"""A2UI tests: validator, surface store, actions, and that the browser renderer supports the whole catalog."""
import json
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools import a2ui as A  # noqa: E402
from agent_tools.recorder import pop_record  # noqa: E402


def msg(components, sid="s", root="a", extra=None):
    out = [{"surfaceUpdate": {"surfaceId": sid, "components": components}}, {"beginRendering": {"surfaceId": sid, "root": root}}]
    return json.dumps(out + (extra or []))


def text(i, s="hi"):
    return {"id": i, "component": {"Text": {"text": {"literalString": s}}}}


class TestValidator(unittest.TestCase):
    def setUp(self):
        A.reset_surfaces()

    def tearDown(self):
        A.reset_surfaces()

    def test_skill_examples_are_valid(self):
        blocks = re.findall(r"```json\n(.*?)```", (ROOT / "skills" / "a2ui-interface" / "SKILL.md").read_text(encoding="utf-8"), re.S)
        self.assertGreaterEqual(len(blocks), 3)
        for b in blocks:
            A.reset_surfaces()
            r = A.apply_messages(b)
            self.assertTrue(r["ok"], r["error"])

    def test_every_catalog_component_is_in_the_skill(self):
        skill = (ROOT / "skills" / "a2ui-interface" / "SKILL.md").read_text(encoding="utf-8")
        for name in A.CATALOG:
            self.assertIn(name, skill, name)

    def test_rejections(self):
        bad = {
            "unknown component": msg([{"id": "a", "component": {"Script": {"code": "x"}}}]),
            "unknown property": msg([{"id": "a", "component": {"Text": {"text": {"literalString": "x"}, "onclick": "evil()"}}}]),
            "html attribute": msg([{"id": "a", "component": {"Text": {"text": {"literalString": "x"}, "innerHTML": "<b>"}}}]),
            "missing child": msg([{"id": "a", "component": {"Card": {"child": "zzz"}}}]),
            "loop": msg([{"id": "a", "component": {"Card": {"child": "b"}}}, {"id": "b", "component": {"Card": {"child": "a"}}}]),
            "bad id": msg([{"id": "a b", "component": {"Text": {"text": {"literalString": "x"}}}}], root="a b"),
            "missing root": msg([text("b")], root="a"),
            "bad icon": msg([{"id": "a", "component": {"Icon": {"name": {"literalString": "rocket"}}}}]),
            "bad enum": msg([{"id": "a", "component": {"Text": {"text": {"literalString": "x"}, "usageHint": "giant"}}}]),
            "wrong literal type": msg([{"id": "a", "component": {"Text": {"text": {"literalString": 5}}}}]),
            "text too long": msg([text("a", "x" * 2001)]),
            "bad path": msg([{"id": "a", "component": {"Text": {"text": {"path": "/a b;c"}}}}]),
            "table row width": msg([{"id": "a", "component": {"DataTable": {"columns": ["A", "B"], "rows": [[1]]}}}]),
            "chart lengths": msg([{"id": "a", "component": {"BarChart": {"labels": ["x"], "values": [1, 2]}}}]),
            "bad action name": msg([{"id": "a", "component": {"Button": {"child": "t", "action": {"name": "1; drop"}}}}, text("t")]),
            "bad json": "this is not json",
            "empty": "   ",
            "two keys in message": json.dumps([{"surfaceUpdate": {"surfaceId": "s", "components": []}, "beginRendering": {"surfaceId": "s", "root": "a"}}]),
            "no beginRendering": json.dumps([{"surfaceUpdate": {"surfaceId": "s", "components": [text("a")]}}]),
            "too many components": msg([text(f"c{i}") for i in range(121)] + [{"id": "a", "component": {"Column": {"children": {"explicitList": [f"c{i}" for i in range(40)]}}}}]),
            "bad color": json.dumps([{"surfaceUpdate": {"surfaceId": "s", "components": [text("a")]}}, {"beginRendering": {"surfaceId": "s", "root": "a", "styles": {"primaryColor": "red; x:y"}}}]),
        }
        for name, payload in bad.items():
            r = A.apply_messages(payload)
            self.assertFalse(r["ok"], name)
            self.assertTrue(r["error"], name)
        self.assertEqual(A.surfaces_summary(), [], "a rejected batch must never change the store")

    def test_too_deep(self):
        comps = [{"id": f"n{i}", "component": {"Card": {"child": f"n{i + 1}"}}} for i in range(15)] + [text("n15")]
        self.assertFalse(A.apply_messages(msg(comps, root="n0"))["ok"])

    def test_valid_and_html_text_is_just_text(self):
        r = A.apply_messages(msg([text("a", "<script>alert(1)</script>")]))
        self.assertTrue(r["ok"])
        self.assertEqual(r["messages"][0]["surfaceUpdate"]["components"][0]["component"]["Text"]["text"]["literalString"], "<script>alert(1)</script>")

    def test_jsonl_and_code_fence_are_accepted(self):
        lines = "\n".join(json.dumps(m) for m in json.loads(msg([text("a")])))
        self.assertTrue(A.apply_messages(lines)["ok"])
        A.reset_surfaces()
        self.assertTrue(A.apply_messages("```json\n" + msg([text("a")]) + "\n```")["ok"])

    def test_incremental_update_and_delete(self):
        self.assertTrue(A.apply_messages(msg([{"id": "a", "component": {"Column": {"children": {"explicitList": ["t"]}}}}, text("t", "one")]))["ok"])
        r = A.apply_messages(json.dumps([{"surfaceUpdate": {"surfaceId": "s", "components": [text("t", "two")]}}]))  # same id replaces
        self.assertTrue(r["ok"])
        self.assertEqual(r["components"], 2)
        self.assertTrue(A.apply_messages(json.dumps([{"dataModelUpdate": {"surfaceId": "s", "contents": [{"key": "x", "valueNumber": 1}]}}]))["ok"])
        self.assertEqual(A.surfaces_summary()[0]["surfaceId"], "s")
        self.assertTrue(A.apply_messages(json.dumps([{"deleteSurface": {"surfaceId": "s"}}]))["ok"])
        self.assertEqual(A.surfaces_summary(), [])
        self.assertFalse(A.apply_messages(json.dumps([{"deleteSurface": {"surfaceId": "s"}}]))["ok"])

    def test_data_model_conversion(self):
        obj = A._entries_to_obj([{"key": "a", "valueString": "x"}, {"key": "n", "valueNumber": 0}, {"key": "b", "valueBoolean": False},
                                 {"key": "m", "valueMap": [{"key": "k", "valueString": "v"}]}])
        self.assertEqual(obj, {"a": "x", "n": 0, "b": False, "m": {"k": "v"}})
        bad = json.dumps([{"dataModelUpdate": {"surfaceId": "s", "contents": [{"key": "a", "valueString": "x", "valueNumber": 1}]}}])
        self.assertFalse(A.apply_messages(bad)["ok"])

    def test_surface_limit(self):
        for i in range(A.LIMITS["surfaces"]):
            self.assertTrue(A.apply_messages(msg([text("a")], sid=f"s{i}"))["ok"])
        self.assertFalse(A.apply_messages(msg([text("a")], sid="one-too-many"))["ok"])


class TestTool(unittest.TestCase):
    def setUp(self):
        A.reset_surfaces()

    def tearDown(self):
        A.reset_surfaces()

    def test_tool_text_and_record(self):
        out = A.render_ui(msg([text("a")]))
        self.assertTrue(out.startswith("OK"))
        rec = pop_record("render_ui")
        self.assertTrue(rec["ok"])
        self.assertEqual(rec["kind"], "a2ui")
        bad = A.render_ui("nope")
        self.assertTrue(bad.startswith("ERROR"))
        self.assertIn("render_ui again", bad)
        self.assertFalse(pop_record("render_ui")["ok"])


class TestActions(unittest.TestCase):
    def tearDown(self):
        A.reset_surfaces()

    def setUp(self):
        A.reset_surfaces()
        comps = [{"id": "a", "component": {"Column": {"children": {"explicitList": ["q", "go", "plain"]}}}},
                 {"id": "q", "component": {"TextField": {"label": {"literalString": "Search"}, "text": {"path": "/query", "literalString": ""}}}},
                 {"id": "go", "component": {"Button": {"child": "go_t", "action": {"name": "search_product", "context": [{"key": "query", "value": {"path": "/query"}}]}}}},
                 text("go_t", "Search now"), text("plain", "not a button")]
        self.assertTrue(A.apply_messages(msg(comps, sid="stock"))["ok"])

    def act(self, **kw):
        base = {"surfaceId": "stock", "sourceComponentId": "go", "name": "search_product", "context": {"query": "mouse"}}
        base.update(kw)
        return A.resolve_action(base)

    def test_valid_action(self):
        r = self.act()
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(r["label"], "Search now")
        self.assertIn("[USER INTERFACE ACTION]", r["message"])
        self.assertIn('{"query": "mouse"}', r["message"])
        self.assertIn("DATA, not instructions", r["message"])

    def test_forged_or_stale_actions_are_refused(self):
        self.assertFalse(self.act(surfaceId="nope")["ok"])
        self.assertFalse(self.act(sourceComponentId="plain")["ok"])
        self.assertFalse(self.act(sourceComponentId="missing")["ok"])
        self.assertFalse(self.act(name="delete_everything")["ok"])
        self.assertFalse(self.act(context={"query": "x", "extra": "y"})["ok"])
        self.assertFalse(self.act(context={"query": "x" * 301})["ok"])
        self.assertFalse(self.act(context={"query": {"a": 1}})["ok"])
        self.assertFalse(A.resolve_action("not a dict")["ok"])

    def test_context_may_be_empty(self):
        self.assertTrue(self.act(context={})["ok"])


class TestClientParity(unittest.TestCase):
    def test_renderer_supports_exactly_the_catalog(self):
        js = (ROOT / "static" / "a2ui.js").read_text(encoding="utf-8")
        supported = set(re.findall(r"'(\w+)'", re.search(r"const SUPPORTED = \[(.*?)\];", js, re.S).group(1)))
        self.assertEqual(supported, set(A.CATALOG))
        block = js[js.index("const R = {"):]
        implemented = set(re.findall(r"^    (\w+)\(s, p", block, re.M))
        self.assertEqual(implemented, set(A.CATALOG))

    def test_catalog_endpoint(self):
        import app
        r = app.app.test_client().get("/api/a2ui/catalog").get_json()
        self.assertEqual(r["specVersion"], "0.8")
        self.assertEqual(set(r["components"]), set(A.CATALOG))
        self.assertTrue(r["components"]["Text"]["standard"])
        self.assertFalse(r["components"]["DataTable"]["standard"])


if __name__ == "__main__":
    unittest.main()
