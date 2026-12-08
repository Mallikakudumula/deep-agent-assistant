"""Full A2UI v0.8 coverage: all 18 standard + 8 custom components, media policy, catalogs, protocol details."""
import json
import os
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from agent_tools import a2ui as A  # noqa: E402

STANDARD_18 = ["Text", "Image", "Icon", "Video", "AudioPlayer", "Row", "Column", "List", "Card", "Tabs", "Divider", "Modal",
               "Button", "CheckBox", "TextField", "DateTimeInput", "MultipleChoice", "Slider"]
BS = lambda s: {"literalString": s}  # noqa: E731
T = lambda i, s="x": {"id": i, "component": {"Text": {"text": BS(s)}}}  # noqa: E731
IMG = "https://upload.wikimedia.org/wikipedia/commons/a/a9/Example.jpg"

# one minimal valid instance of every component in the catalog
MINIMAL = {
    "Text": ({"text": BS("hi"), "usageHint": "h2"}, []),
    "Image": ({"url": BS(IMG), "fit": "cover", "usageHint": "avatar"}, []),
    "Icon": ({"name": BS("check")}, []),
    "Video": ({"url": BS(IMG.replace(".jpg", ".mp4"))}, []),
    "AudioPlayer": ({"url": BS(IMG.replace(".jpg", ".mp3")), "description": BS("a clip")}, []),
    "Row": ({"children": {"explicitList": ["t"]}, "alignment": "center", "distribution": "spaceBetween"}, [T("t")]),
    "Column": ({"children": {"explicitList": ["t"]}, "alignment": "stretch", "distribution": "start"}, [T("t")]),
    "List": ({"children": {"explicitList": ["t"]}, "direction": "horizontal", "alignment": "end"}, [T("t")]),
    "Card": ({"child": "t"}, [T("t")]),
    "Tabs": ({"tabItems": [{"title": BS("One"), "child": "t"}]}, [T("t")]),
    "Divider": ({"axis": "vertical"}, []),
    "Modal": ({"entryPointChild": "t", "contentChild": "u"}, [T("t"), T("u")]),
    "Button": ({"child": "t", "primary": True, "action": {"name": "go", "context": [{"key": "k", "value": BS("v")}]}}, [T("t")]),
    "CheckBox": ({"label": BS("ok"), "value": {"path": "/ok", "literalBoolean": True}}, []),
    "TextField": ({"label": BS("Name"), "text": {"path": "/n", "literalString": ""}, "textFieldType": "obscured", "validationRegexp": "^[a-z]+$"}, []),
    "DateTimeInput": ({"value": {"path": "/d", "literalString": ""}, "enableDate": True, "enableTime": True}, []),
    "MultipleChoice": ({"selections": {"path": "/s", "literalArray": ["a"]}, "options": [{"label": BS("A"), "value": "a"}, {"label": BS("B"), "value": "b"}], "maxAllowedSelections": 1}, []),
    "Slider": ({"value": {"path": "/v", "literalNumber": 5}, "minValue": 0, "maxValue": 10}, []),
    "DataTable": ({"title": BS("t"), "columns": ["A", "B"], "rows": [[1, "x"], [None, True]]}, []),
    "BarChart": ({"title": BS("t"), "labels": ["a", "b"], "values": [1, 2.5], "unit": "u"}, []),
    "ColumnChart": ({"title": BS("t"), "labels": ["a", "b"], "values": [1, -2], "unit": "u"}, []),
    "LineChart": ({"title": BS("t"), "labels": ["a", "b", "c"], "series": [{"name": "S1", "values": [1, 2, 3]}, {"name": "S2", "values": [3, 2, 1]}], "area": True}, []),
    "PieChart": ({"title": BS("t"), "labels": ["a", "b"], "values": [1, 2], "donut": True}, []),
    "Stat": ({"label": BS("l"), "value": BS("1"), "hint": BS("h")}, []),
    "Badge": ({"text": BS("b"), "tone": "success"}, []),
    "Callout": ({"title": BS("t"), "text": BS("c"), "tone": "danger"}, []),
}


def one(ctype, props, extra=(), **begin):
    comps = [{"id": "a", "component": {ctype: props}}] + list(extra)
    b = {"surfaceId": "s", "root": "a"}
    b.update(begin)
    return json.dumps([{"surfaceUpdate": {"surfaceId": "s", "components": comps}}, {"beginRendering": b}])


class Base(unittest.TestCase):
    def setUp(self):
        A.reset_surfaces()
        os.environ.pop("A2UI_MEDIA_HOSTS", None)

    def tearDown(self):
        A.reset_surfaces()
        os.environ.pop("A2UI_MEDIA_HOSTS", None)


class TestCatalogCompleteness(Base):
    def test_counts(self):
        self.assertEqual(sorted(A.STANDARD), sorted(STANDARD_18))
        self.assertEqual(len(A.STANDARD), 18)
        self.assertEqual(len(A.CUSTOM), 8)
        self.assertEqual(set(MINIMAL), set(A.CATALOG))

    def test_every_component_validates(self):
        for name, (props, extra) in MINIMAL.items():
            A.reset_surfaces()
            r = A.apply_messages(one(name, props, extra))
            self.assertTrue(r["ok"], f"{name}: {r['error']}")

    def test_required_properties_are_enforced(self):
        for name, spec in A.CATALOG.items():
            required = [p for p, s in spec["props"].items() if s[1]]
            if not required:
                continue
            props = dict(MINIMAL[name][0])
            props.pop(required[0])
            A.reset_surfaces()
            self.assertFalse(A.apply_messages(one(name, props, MINIMAL[name][1]))["ok"], f"{name} without {required[0]}")

    def test_icons(self):
        for icon in ["accountCircle", "arrowBack", "calendarToday", "locationOn", "shoppingCart", "starHalf", "visibilityOff", "warning"]:
            self.assertIn(icon, A.ICONS)
        self.assertGreaterEqual(len(A.ICONS), 47)
        A.reset_surfaces()
        self.assertFalse(A.apply_messages(one("Icon", {"name": BS("rocket")}))["ok"])


class TestMediaPolicy(Base):
    def test_allowed_and_blocked(self):
        ok = lambda u, c="Image", p="url": A.apply_messages(one(c, {p: BS(u)}))["ok"]  # noqa: E731
        A.reset_surfaces(); self.assertTrue(ok(IMG))
        for bad in ["http://upload.wikimedia.org/x.jpg", "https://evil.example.com/?q=secret", "javascript:alert(1)", "//upload.wikimedia.org/x.jpg", "ftp://upload.wikimedia.org/x"]:
            A.reset_surfaces(); self.assertFalse(ok(bad), bad)

    def test_data_images_only_for_image(self):
        uri = "data:image/png;base64,iVBORw0KGgo="
        A.reset_surfaces(); self.assertTrue(A.apply_messages(one("Image", {"url": BS(uri)}))["ok"])
        A.reset_surfaces(); self.assertFalse(A.apply_messages(one("Video", {"url": BS(uri)}))["ok"])
        A.reset_surfaces(); self.assertFalse(A.apply_messages(one("Image", {"url": BS("data:text/html;base64,PHNjcmlwdD4=")}))["ok"])
        A.reset_surfaces(); self.assertFalse(A.apply_messages(one("Image", {"url": BS("data:image/png;base64," + "A" * 160000)}))["ok"])

    def test_hosts_are_configurable(self):
        os.environ["A2UI_MEDIA_HOSTS"] = "images.example.org, cdn.example.org"
        A.reset_surfaces(); self.assertTrue(A.apply_messages(one("Image", {"url": BS("https://cdn.example.org/a.png")}))["ok"])
        A.reset_surfaces(); self.assertFalse(A.apply_messages(one("Image", {"url": BS(IMG)}))["ok"])
        self.assertEqual(A.media_hosts(), ["images.example.org", "cdn.example.org"])


class TestProtocolDetails(Base):
    def test_catalog_id(self):
        A.reset_surfaces(); self.assertTrue(A.apply_messages(one("Text", {"text": BS("x")}, catalogId=A.STANDARD_CATALOG_ID))["ok"])
        A.reset_surfaces(); self.assertTrue(A.apply_messages(one("BarChart", MINIMAL["BarChart"][0], catalogId=A.CUSTOM_CATALOG_ID))["ok"])
        A.reset_surfaces(); r = A.apply_messages(one("BarChart", MINIMAL["BarChart"][0], catalogId=A.STANDARD_CATALOG_ID))
        self.assertFalse(r["ok"]); self.assertIn("custom component", r["error"])
        A.reset_surfaces(); self.assertFalse(A.apply_messages(one("Text", {"text": BS("x")}, catalogId="https://evil.example/catalog.json"))["ok"])

    def test_weight(self):
        comps = [{"id": "a", "component": {"Row": {"children": {"explicitList": ["t"]}}}}, {**T("t"), "weight": 2}]
        r = A.apply_messages(json.dumps([{"surfaceUpdate": {"surfaceId": "s", "components": comps}}, {"beginRendering": {"surfaceId": "s", "root": "a"}}]))
        self.assertTrue(r["ok"], r["error"])
        self.assertEqual(r["messages"][0]["surfaceUpdate"]["components"][1]["weight"], 2)
        for bad in (0, -1, 11, "2", True):
            A.reset_surfaces()
            comps[1] = {**T("t"), "weight": bad}
            self.assertFalse(A.apply_messages(json.dumps([{"surfaceUpdate": {"surfaceId": "s", "components": comps}}, {"beginRendering": {"surfaceId": "s", "root": "a"}}]))["ok"], bad)

    def test_validation_regexp(self):
        good = {"label": BS("x"), "validationRegexp": "^[0-9]{3}$"}
        self.assertTrue(A.apply_messages(one("TextField", good))["ok"])
        for bad in ("([", "(a+)+$", "(.*)*x", "x" * 101):
            A.reset_surfaces()
            self.assertFalse(A.apply_messages(one("TextField", {"label": BS("x"), "validationRegexp": bad}))["ok"], bad)

    def test_component_specific_rules(self):
        cases = {
            "slider range": ("Slider", {"value": {"literalNumber": 1}, "minValue": 5, "maxValue": 5}),
            "pie negative": ("PieChart", {"labels": ["a", "b"], "values": [3, -1]}),
            "pie zero": ("PieChart", {"labels": ["a"], "values": [0]}),
            "pie too many slices": ("PieChart", {"labels": [str(i) for i in range(13)], "values": [1] * 13}),
            "line series length": ("LineChart", {"labels": ["a", "b"], "series": [{"name": "s", "values": [1]}]}),
            "line too many series": ("LineChart", {"labels": ["a"], "series": [{"name": str(i), "values": [1]} for i in range(5)]}),
            "choice no options": ("MultipleChoice", {"selections": {"path": "/s"}, "options": []}),
            "choice bad array": ("MultipleChoice", {"selections": {"literalArray": [1]}, "options": [{"label": BS("a"), "value": "a"}]}),
            "textfield type": ("TextField", {"label": BS("x"), "textFieldType": "html"}),
            "datetime extra": ("DateTimeInput", {"value": BS("x"), "onchange": "x"}),
        }
        for name, (ctype, props) in cases.items():
            A.reset_surfaces()
            self.assertFalse(A.apply_messages(one(ctype, props))["ok"], name)

    def test_modal_references_are_checked(self):
        A.reset_surfaces()
        r = A.apply_messages(one("Modal", {"entryPointChild": "t", "contentChild": "missing"}, [T("t")]))
        self.assertFalse(r["ok"])
        self.assertIn("missing", r["error"])

    def test_capabilities_advertisement(self):
        c = A.client_capabilities()["a2uiClientCapabilities"]
        self.assertEqual(c["supportedCatalogIds"], [A.STANDARD_CATALOG_ID, A.CUSTOM_CATALOG_ID])
        self.assertEqual(set(c["inlineCatalogs"][0]["components"]), set(A.CUSTOM))
        info = A.catalog_info()
        self.assertEqual(info["counts"], {"standard": 18, "custom": 8, "total": 26})
        self.assertEqual(info["specVersion"], "0.8")
        self.assertTrue(info["extensionUri"].endswith("/v0.8"))

    def test_user_action_timestamp_and_client_errors(self):
        comps = [{"id": "a", "component": {"Button": {"child": "t", "action": {"name": "go"}}}}, T("t", "Go")]
        self.assertTrue(A.apply_messages(one("Button", {"child": "t", "action": {"name": "go"}}, [T("t", "Go")]))["ok"])
        r = A.resolve_action({"surfaceId": "s", "sourceComponentId": "a", "name": "go", "context": {}, "timestamp": "2026-12-05T10:00:00.000Z"})
        self.assertTrue(r["ok"], r["error"])
        self.assertIn("2026-12-05T10:00:00.000Z", r["message"])
        r = A.resolve_action({"surfaceId": "s", "sourceComponentId": "a", "name": "go", "context": {}, "timestamp": "<script>"})
        self.assertTrue(r["ok"]); self.assertNotIn("<script>", r["message"])
        self.assertEqual(A.clean_client_error({"surfaceId": "s", "message": "bad\x00thing"}), "surface 's': badthing")
        self.assertEqual(A.clean_client_error({"surfaceId": "a b", "message": "x"}), "surface '?': x")
        self.assertEqual(A.clean_client_error("nope"), "")
        self.assertEqual(A.clean_client_error({"message": ""}), "")


if __name__ == "__main__":
    unittest.main()
