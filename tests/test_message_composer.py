import copy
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
EX = ROOT / "examples" / "15-message-composer"
CAP = "message.composer_v1"


class MessageComposerTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "rebili_sdk", *map(str, args), "--json"],
                              cwd=ROOT, env={**os.environ, "PYTHONPATH": str(ROOT / "src")},
                              text=True, capture_output=True)

    def test_native_slot_example_builds_from_the_authors_cli(self):
        with tempfile.TemporaryDirectory() as d:
            pkg = Path(d) / "pocket.rebtheme"
            built = self.cli("theme", "build", EX, pkg)
            self.assertEqual(0, built.returncode, built.stdout + built.stderr)
            self.assertEqual(0, self.cli("theme", "validate", pkg).returncode)
            with zipfile.ZipFile(pkg) as z:
                self.assertEqual(set(z.namelist()), {"manifest.json", "theme.json"})
                self.assertEqual(json.loads((EX / "theme.json").read_text()),
                                 json.loads(z.read("theme.json")))
            if os.environ.get("REBILI_HOST_CHECKOUT"):
                host = Path(os.environ["REBILI_HOST_CHECKOUT"]) / "tools/appearance/theme_pack.py"
                checked = subprocess.run([sys.executable, str(host), "validate", str(pkg)],
                                         text=True, capture_output=True)
                self.assertEqual(0, checked.returncode, checked.stdout + checked.stderr)

    def test_reject_data_actions_hidden_controls_and_bad_types(self):
        import rebili_sdk.message_composer as contract
        good = json.loads((EX / "theme.json").read_text())
        self.assertFalse(contract.validate_message_composer(good, [CAP]))
        self.assertFalse(contract.validate_message_composer({}, []))
        for field, value in [("bind", "private.body"), ("action", "send"), ("tools", ["emote"]),
                             ("tools", ["image"] * 4), ("tools", [False, {}, [], "emote"]),
                             ("controls", []), ("launcher", "hidden"), ("jumpOnNew", 1),
                             ("jumpOnNew", "true"), ("text", "replacement")]:
            with self.subTest(field=field, value=value):
                example = copy.deepcopy(good)
                example["messageComposer"][field] = value
                self.assertTrue(contract.validate_message_composer(example, [CAP]))
        for bad, caps in [(good, []), ({}, [CAP]), ({"messageComposer": None}, [CAP])]:
            self.assertTrue(contract.validate_message_composer(bad, caps))

    def test_build_fails_if_body_field_or_optional_only_is_present(self):
        for change in ("body", "requires"):
            with tempfile.TemporaryDirectory() as d:
                src = Path(d) / "src"; shutil.copytree(EX, src)
                if change == "body":
                    p = src / "theme.json"; doc = json.loads(p.read_text())
                    doc["messageComposer"]["body"] = "user-input"
                else:
                    p = src / "manifest.json"; doc = json.loads(p.read_text())
                    doc["optional"] = doc.pop("requires")
                p.write_text(json.dumps(doc))
                pkg = Path(d) / "bad.rebtheme"
                self.assertNotEqual(0, self.cli("theme", "build", src, pkg).returncode)
                self.assertFalse(pkg.exists())
