import copy
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

from rebili_sdk.contracts import export_contracts_snapshot
from rebili_sdk.validator import validate_manifest_and_theme, validate_rebtheme_zip

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples/12-corner-shortcuts"


class CornerShortcutTests(unittest.TestCase):
    def test_sdk_cli_and_host(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "corners.rebtheme"
            p = subprocess.run([sys.executable, "-m", "rebili_sdk", "theme", "build", str(EX), str(out), "--json"],
                env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True, check=True)
            self.assertTrue(json.loads(p.stdout)["ok"])
            with zipfile.ZipFile(out) as z:
                self.assertEqual(json.loads(z.read("theme.json")), json.loads((EX / "theme.json").read_text()))
            self.assertTrue(validate_rebtheme_zip(out).ok)
            if "REBILI_HOST_CHECKOUT" in os.environ:
                tool = Path(os.environ["REBILI_HOST_CHECKOUT"]) / "tools/appearance/theme_pack.py"
                subprocess.run([sys.executable, str(tool), "validate", str(out)], check=True, capture_output=True)
            self.assertEqual(export_contracts_snapshot()["cornerShortcuts"]["requires"], "navigation.corner_shortcuts_v1")

    def test_deny_unknown_or_unusable_settings(self):
        manifest=json.loads((EX/"manifest.json").read_text()); original=json.loads((EX/"theme.json").read_text())
        def update(i, **kw):
            return lambda m,t: t["settings"][i].update(kw)
        for mutate in [
            lambda m,t: m.update(requires=[]), lambda m,t: t.update(cornerShortcuts=None),
            lambda m,t: t.update(cornerShortcuts={"distanceDp":"distance"}),
            lambda m,t: t["cornerShortcuts"].update(upperRight="bottom"),
            lambda m,t: t["cornerShortcuts"].update(unknown="script"),
            lambda m,t: t["cornerShortcuts"].update(upperRight="absent"),
            update(0, default="@shortcut/menu"), update(0, options=["@shortcut/off","@action/open_settings"]),
            update(1, options=["@shortcut/favorites"]), update(1, options=["@shortcut/off","@shortcut/off"]),
            update(0, bindTarget="colors.primary"), update(2, max=600), update(2, min=12),
            update(2, default=99), update(2, type="number"),
        ]:
            m=copy.deepcopy(manifest); t=copy.deepcopy(original); mutate(m,t)
            with self.subTest(t=t["cornerShortcuts"], settings=t["settings"]):
                self.assertFalse(validate_manifest_and_theme(m,t).ok)
        t=copy.deepcopy(original); t["cornerShortcuts"]={"upperRight":"top"}
        self.assertTrue(validate_manifest_and_theme(manifest,t).ok)
