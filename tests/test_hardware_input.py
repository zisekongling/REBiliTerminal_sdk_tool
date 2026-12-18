import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from rebili_sdk.packager import build_rebtheme
from rebili_sdk.contracts import export_contracts_snapshot
from rebili_sdk.validator import validate_manifest_and_theme

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs/examples/hardware-input"
MANIFEST = json.loads((SOURCE / "manifest.json").read_text(encoding="utf8"))
THEME = json.loads((SOURCE / "theme.json").read_text(encoding="utf8"))
CAP = "input.hardware_v1"


class HardwareInputTests(unittest.TestCase):
    def test_boundary_and_fallback(self):
        self.assertTrue(validate_manifest_and_theme(MANIFEST, {}).ok)
        for field, values in (("listStepDp", (8, 96)), ("playerSeekSeconds", (1, 10)), ("playerDpad", ("focus",))):
            for value in values:
                for declared in ("requires", "optional"):
                    manifest = dict(MANIFEST, optional=[])
                    manifest[declared] = [CAP]
                    self.assertTrue(validate_manifest_and_theme(manifest, {"hardwareInput": {field: value}}).ok)

    def test_reject_non_declarative_and_lossy_inputs(self):
        for bad in (None, [], {}, {"listStepDp": True}, {"listStepDp": 7}, {"listStepDp": 97},
                    {"playerSeekSeconds": "3"}, {"playerSeekSeconds": 1.5}, {"playerSeekSeconds": 11},
                    {"playerDpad": "seek"}, {"power": "home"}, {"playerDpad": "focus", "keyCode": 4}):
            with self.subTest(bad=bad):
                self.assertFalse(validate_manifest_and_theme(MANIFEST, {"hardwareInput": bad}).ok)
        self.assertFalse(validate_manifest_and_theme(dict(MANIFEST, optional=[]), THEME).ok)

    def test_packed_example_and_machine_contract(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/"example.rebtheme"
            result = build_rebtheme(SOURCE, out)
            self.assertTrue(result["ok"], result)
            with zipfile.ZipFile(out) as z:
                self.assertEqual(THEME, json.loads(z.read("theme.json")))
        public = export_contracts_snapshot()["hardwareInput"]
        self.assertEqual([8, 96], public["bounds"]["listStepDp"])
        self.assertEqual(["focus"], public["playerDpad"])
        self.assertTrue(public["requiresUserOptIn"])
