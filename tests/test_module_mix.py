"""作者 CLI 编译、归档和契约；用户的模块选择不写入作者包。"""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def cli(*args):
    p = subprocess.run([sys.executable, "-m", "rebili_sdk", *map(str, args), "--json"], cwd=ROOT,
                       env={**os.environ, "PYTHONPATH": str(ROOT / "src")}, capture_output=True, text=True)
    return p.returncode, json.loads(p.stdout)


class ModuleMixTests(unittest.TestCase):
    def test_three_independent_author_examples_build_validate_and_keep_exports(self):
        with tempfile.TemporaryDirectory() as tmp:
            for project, slot in (("09-orbit-controls", "player"), ("11-dynamic-menu", "menu"),
                                  ("01-minimal-primary", "palette")):
                with self.subTest(slot=slot):
                    out = Path(tmp) / (slot + ".rebtheme")
                    rc, detail = cli("theme", "build", ROOT / "examples" / project, out)
                    self.assertEqual(0, rc, detail)
                    self.assertEqual(0, cli("theme", "validate", out)[0])
                    with zipfile.ZipFile(out) as archive:
                        manifest = json.loads(archive.read("manifest.json"))
                    self.assertEqual([slot], manifest["moduleExports"])
                    self.assertNotIn("moduleChoices", manifest)

    def test_bad_declarations_refuse_output_good_legacy_and_opt_out_keep_meaning(self):
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "src"
            shutil.copytree(ROOT / "examples/01-minimal-primary", src)
            mf = src / "manifest.json"
            original = json.loads(mf.read_text())
            for i, slots in enumerate((None, "palette", ["palette", "palette"], ["private"], ["menu"],
                                       ["player"], [7], [], False)):
                with self.subTest(slots=slots):
                    manifest = dict(original)
                    if slots is False:
                        manifest.pop("moduleExports")
                    else:
                        manifest["moduleExports"] = slots
                    mf.write_text(json.dumps(manifest))
                    out = Path(tmp) / (str(i) + ".rebtheme")
                    rc, detail = cli("theme", "build", src, out)
                    if slots is False or slots == []:
                        self.assertEqual(0, rc, detail)
                        with zipfile.ZipFile(out) as archive:
                            actual = json.loads(archive.read("manifest.json"))
                        self.assertEqual(manifest.get("moduleExports"), actual.get("moduleExports"))
                    else:
                        self.assertNotEqual(0, rc, detail)
                        self.assertFalse(out.exists())

    def test_machine_readable_contract_describes_host_owned_choices(self):
        rc, detail = cli("contracts")
        self.assertEqual(0, rc, detail)
        payload = detail.get("contracts", detail)
        self.assertEqual(["player", "menu", "palette"], payload["moduleMix"]["slots"])
        self.assertIn(payload["moduleMix"]["capability"], payload["capabilities"])
        self.assertEqual("host_user", payload["moduleMix"]["choicesOwnedBy"])
