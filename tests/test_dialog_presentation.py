import json
import os
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from rebili_sdk.dialog_presentation import CAPABILITY, validate_dialog_presentation

ROOT = Path(__file__).resolve().parents[1]


class DialogPresentationTests(unittest.TestCase):
    def cli(self, *args):
        process = subprocess.run([sys.executable, "-m", "rebili_sdk", *map(str, args), "--json"],
                                 cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                                 capture_output=True, text=True)
        return process.returncode, json.loads(process.stdout)

    def test_round_trip_and_contracts(self):
        source = ROOT / "examples/13-dialog-presentation"
        with tempfile.TemporaryDirectory() as d:
            out = Path(d) / "reading.rebtheme"
            code, report = self.cli("theme", "build", source, out)
            self.assertEqual(0, code, report)
            self.assertEqual(0, self.cli("theme", "validate", out)[0])
            with zipfile.ZipFile(out) as z:
                self.assertEqual(json.loads((source / "theme.json").read_text()), json.loads(z.read("theme.json")))
        code, contract = self.cli("contracts")
        self.assertEqual(0, code)
        self.assertEqual(sorted(["notice", "menu", "selection", "share"]),
                         sorted(contract["dialogPresentation"]["roles"]))

    def test_rejects_mismatched_capability_and_untrusted_fields(self):
        required = {"requires": [CAPABILITY]}
        valid = {"dialogPresentation": {"notice": {"closeLabel": "close"}}}
        self.assertFalse(validate_dialog_presentation({}, {}))
        self.assertFalse(validate_dialog_presentation(required, valid))
        self.assertTrue(validate_dialog_presentation({"optional": [CAPABILITY]}, valid))
        self.assertTrue(validate_dialog_presentation(required, {}))
        for block in [None, [], {}, {"confirm": {"layout": "cards"}}, {"input": {"layout": "list"}},
                      {"menu": {"order": []}}, {"share": {"icons": "../../assets/private.jpg"}},
                      {"notice": {"textAlign": True}}, {"selection": {"icons": "host"}},
                      {"menu": {"closeLabel": "close"}}, {"notice": {"visibility": "gone"}},
                      {"share": {"action": "send"}}, {"notice": {"bind": "message.text"}}]:
            with self.subTest(block=block):
                self.assertTrue(validate_dialog_presentation(required, {"dialogPresentation": block}))

    def test_build_rejects_invalid_source(self):
        source = ROOT / "examples/13-dialog-presentation"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); (root / "manifest.json").write_bytes((source / "manifest.json").read_bytes())
            (root / "theme.json").write_text(json.dumps({"dialogPresentation": {"notice": {"action": "confirm"}}}))
            output = root / "invalid.rebtheme"
            self.assertNotEqual(0, self.cli("theme", "build", root, output)[0])
            self.assertFalse(output.exists())
