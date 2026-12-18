import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from rebili_sdk.scroll_overlay import CAPABILITY, validate_scroll_overlay


ROOT = Path(__file__).resolve().parents[1]


class ScrollOverlayTests(unittest.TestCase):
    def test_cli_source_package_and_schema_snapshot(self):
        def cli(*args):
            p = subprocess.run([sys.executable, "-m", "rebili_sdk", *map(str, args), "--json"], cwd=ROOT,
                               env={**os.environ, "PYTHONPATH": str(ROOT/"src")}, capture_output=True, text=True)
            self.assertEqual(0, p.returncode, p.stdout + p.stderr)
            return json.loads(p.stdout)
        with tempfile.TemporaryDirectory() as d:
            src=ROOT/"examples/scroll-overlay"
            out=Path(d)/"sample.rebtheme"
            cli("theme", "build", src, out)
            cli("theme", "validate", out)
            with zipfile.ZipFile(out) as package:
                self.assertEqual(json.loads((src/"theme.json").read_text()), json.loads(package.read("theme.json")))
            self.assertIn(CAPABILITY, json.dumps(cli("contracts")))

    def test_strict_types_bounds_and_actions(self):
        for fields in [None, [], {"status": "body"}, {"actions": ["top", "top"]}, {"actions": [None]},
                       {"actions": ["private.data"]}, {"endPaddingDp": 81}, {"idleCollapseMs": 999},
                       {"idleCollapseMs": True}, {"cardDepth": 1}, {"excludePages": ["disguise.calculator"]},
                       {"unknown": False}, {"endPaddingDp": 4.0}]:
            with self.subTest(fields=fields):
                self.assertTrue(validate_scroll_overlay({"scrollOverlay": fields}, [CAPABILITY]))
        self.assertTrue(validate_scroll_overlay({"scrollOverlay": {}}, []))
        self.assertFalse(validate_scroll_overlay({}, []))
        self.assertFalse(validate_scroll_overlay({"scrollOverlay":{"actions":[],"status":"off","idleCollapseMs":0}},[CAPABILITY]))
