"""The version number must be the same everywhere."""
import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import version  # noqa: E402


class TestVersion(unittest.TestCase):
    def test_semver(self):
        self.assertRegex(version.__version__, r"^\d+\.\d+\.\d+$")
        self.assertRegex(version.RELEASE_DATE, r"^\d{4}-\d{2}-\d{2}$")

    def test_changelog_matches(self):
        first = re.search(r"^## \[(\d+\.\d+\.\d+)\] - (\d{4}-\d{2}-\d{2})", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
        self.assertEqual(first.group(1), version.__version__)
        self.assertEqual(first.group(2), version.RELEASE_DATE)

    def test_readme_and_template(self):
        self.assertIn(f"v{version.__version__}", (ROOT / "README.md").read_text(encoding="utf-8"))
        self.assertIn("verPill", (ROOT / "templates" / "index.html").read_text(encoding="utf-8"))

    def test_api(self):
        import app
        c = app.app.test_client()
        v = c.get("/api/version").get_json()
        self.assertEqual((v["version"], v["a2ui"]), (version.__version__, "0.8"))
        h = c.get("/api/health").get_json()
        self.assertEqual((h["status"], h["version"]), ("ok", version.__version__))
        self.assertEqual(c.get("/api/status").get_json()["version"]["app"], version.__version__)
        self.assertEqual(c.get("/api/a2ui/capabilities").get_json()["extensionUri"], "https://a2ui.org/a2a-extension/a2ui/v0.8")

    def test_client_error_endpoint(self):
        import app, engine
        engine.CLIENT_ERRORS.clear()
        c = app.app.test_client()
        self.assertTrue(c.post("/api/a2ui/client-error", json={"error": {"surfaceId": "s", "message": "image blocked"}}).get_json()["ok"])
        self.assertFalse(c.post("/api/a2ui/client-error", json={"error": "junk"}).get_json()["ok"])
        self.assertEqual(engine.CLIENT_ERRORS, ["surface 's': image blocked"])
        engine.CLIENT_ERRORS.clear()


if __name__ == "__main__":
    unittest.main()
