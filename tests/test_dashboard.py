import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from rebili_sdk.dashboard import CAPABILITY, validate_dashboard
from rebili_sdk.validator import validate_rebtheme_zip
from rebili_sdk.contracts import export_contracts_snapshot
from rebili_sdk.packager import diff_themes, inspect_theme


class DashboardContractTests(unittest.TestCase):
    def test_fixture_via_entrypoint(self):
        sample = Path(__file__).resolve().parents[1] / "examples" / "19-native-dashboard"
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp) / "dashboard.rebtheme"
            subprocess.run([sys.executable, "-m", "rebili_sdk", "theme", "build", str(sample), str(target), "--json"],
                           stdout=subprocess.PIPE, check=True)
            with zipfile.ZipFile(target) as z:
                self.assertEqual(json.loads(z.read("theme.json"))["dashboard"]["panels"],
                                 ["downloads", "continue", "favorites"])
            self.assertTrue(validate_rebtheme_zip(target).ok)
            if host := os.environ.get("REBILI_HOST_CHECKOUT"):
                run = subprocess.run([sys.executable, str(Path(host).resolve() / "tools/appearance/theme_pack.py"),
                                      "validate", str(target)], capture_output=True, text=True, check=True)
                self.assertTrue(json.loads(run.stdout)["ok"])
            self.assertEqual(inspect_theme(target)["resolved"]["dashboard"]["layout"], "pairs")
            alt = Path(tmp) / "alt"
            alt.mkdir()
            (alt / "manifest.json").write_bytes((sample / "manifest.json").read_bytes())
            (alt / "theme.json").write_text('{"dashboard":{"panels":["favorites"]}}', encoding="utf-8")
            self.assertEqual({e["token"] for e in diff_themes(target, alt)["changes"]},
                             {"dashboard.layout", "dashboard.panels"})
        self.assertIn("dashboard", export_contracts_snapshot())

    def test_capability_and_invalid_forms(self):
        valid = {"panels": ["continue"]}
        self.assertTrue(validate_dashboard({}, {"dashboard": valid}))
        for field in ("optional", "requires"):
            m = {field: [CAPABILITY]}
            self.assertFalse(validate_dashboard(m, {"dashboard": valid}))
            for bad in [None, {}, [], {"panels": []}, {"panels": ["continue", "continue"]},
                        {"panels": ["private.file"]}, {"panels": [{}]}, {"panels": ["downloads"], "intent": "ignored"},
                        {"panels": ["favorites"], "layout": "auto_run"}]:
                with self.subTest(bad=bad):
                    self.assertTrue(validate_dashboard(m, {"dashboard": bad}))
        self.assertFalse(validate_dashboard({}, {}))
