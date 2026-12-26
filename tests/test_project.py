import os
import re
import subprocess
import sys
import unittest

from tests.helpers import Case
from app import db, demo, insights, server

ROOT = db.ROOT_DIR
WEB = os.path.join(ROOT, "app", "web")


class Sample(Case):
    def test_sample_data_adds_up(self):
        demo.seed()
        s = insights.safe_to_spend()
        self.assertGreater(s["safe"], 0)
        self.assertEqual(s["days_left"], 10)
        self.assertEqual(s["goals"], 180)  # the emergency fund lives in savings
        self.assertGreater(insights.month_summary()["spent"], 0)

    def test_sample_mode_uses_its_own_folder_and_port(self):
        code = "from app import demo; demo.prepare(); from app import db, server; print(db.DATA_DIR == demo.FOLDER, server.PORT)"
        env = {k: v for k, v in os.environ.items() if not k.startswith("BACKER_")}
        out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, timeout=60).stdout
        self.assertEqual(out.split(), ["True", "5758"])

    def test_sample_mode_turns_off_anything_real(self):
        os.environ["BACKER_DEMO"] = "1"
        try:
            for path in ("/api/simplefin/connect", "/api/system/use-data", "/api/phone/code", "/api/ai/ask"):
                self.assertRaises(ValueError, demo.refuse, path)
            self.assertRaises(ValueError, server.api_settings_save, {}, {"phone_access": True})
        finally:
            del os.environ["BACKER_DEMO"]


class Files(unittest.TestCase):
    def test_every_screen_file_is_loaded_and_every_call_has_a_route(self):
        with open(os.path.join(WEB, "index.html"), encoding="utf-8") as f:
            loaded = re.findall(r'src="/js/([\w-]+\.js)"', f.read())
        self.assertEqual(sorted(loaded), sorted(os.listdir(os.path.join(WEB, "js"))))
        known = {p for _, p in server.ROUTES} | {"/api/export.xlsx", "/api/mcp/download"}
        for name in loaded:
            with open(os.path.join(WEB, "js", name), encoding="utf-8") as f:
                for path in re.findall(r'["`](/api/[a-z/.-]+[a-z])', f.read()):
                    self.assertIn(path, known, name)

    def test_no_database_or_statement_is_tracked(self):
        try:
            files = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.split("\n")
        except OSError:
            self.skipTest("git isn't installed")
        bad = [f for f in files if re.search(r"(^|/)data/|\.(db|csv|xlsx|log)$", f) or f.endswith(".pdf")]
        self.assertEqual(bad, [])
