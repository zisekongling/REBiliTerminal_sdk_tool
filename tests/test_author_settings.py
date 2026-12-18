import copy
import json
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile

from rebili_sdk.settings_form import CAPABILITY, validate_settings_form
from rebili_sdk.validator import validate_rebtheme_zip

SAMPLE = Path(__file__).resolve().parents[1] / "examples" / "author-settings"


class AuthorSettingsTest(unittest.TestCase):
    def setUp(self):
        self.rows = json.loads((SAMPLE / "theme.json").read_text())["settings"]
    def test_metadata_and_guardrails(self):
        self.assertEqual([], validate_settings_form(self.rows, [CAPABILITY]))
        self.assertTrue(validate_settings_form(self.rows, []))
        for override in ({"scope": "private"}, {"scope": []}, {"orderGroup": "bad.dot"},
                         {"min": 2}, {"max": "2"}, {"default": 2}, {"default": 1001},
                         {"type": "color"}, {"bindTarget": "prefs.secret"}, {"scope": "list"}):
            rows = copy.deepcopy(self.rows)
            rows[2].update(override)
            self.assertTrue(validate_settings_form(rows, [CAPABILITY]), override)
        self.assertTrue(validate_settings_form(self.rows[:-1], [CAPABILITY]))
        self.assertEqual([], validate_settings_form([{"id":"legacy", "type":"section"}], []))

    def test_real_cli_pack_and_validate(self):
        import subprocess, sys
        with tempfile.TemporaryDirectory() as td:
            out = Path(td) / "settings.rebtheme"
            result = subprocess.run([sys.executable, "-m", "rebili_sdk", "theme", "build", str(SAMPLE), str(out), "--json"], capture_output=True, text=True)
            self.assertEqual(0, result.returncode, result.stdout + result.stderr)
            self.assertTrue(validate_rebtheme_zip(out).ok)
            with ZipFile(out) as package:
                self.assertEqual(self.rows, json.loads(package.read("theme.json"))["settings"])
