import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from rebili_sdk.contracts import export_contracts_snapshot
from rebili_sdk.packager import build_rebtheme
from rebili_sdk.validator import validate_rebtheme_zip

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "examples" / "14-in-app-notice"

class InAppNoticeTests(unittest.TestCase):
    def test_real_cli_archive_with_no_code_or_messages(self):
        with tempfile.TemporaryDirectory() as folder:
            output = Path(folder) / "notice.rebtheme"
            run = subprocess.run([sys.executable, "-m", "rebili_sdk", "theme", "build", str(SOURCE), str(output), "--json"],
                                 env={**os.environ, "PYTHONPATH":str(ROOT/"src")}, capture_output=True, text=True)
            self.assertEqual(0, run.returncode, run.stdout + run.stderr)
            self.assertTrue(validate_rebtheme_zip(output).ok)
            with zipfile.ZipFile(output) as z:
                self.assertEqual({"manifest.json","theme.json"},set(z.namelist()))
                self.assertEqual("top",json.loads(z.read("theme.json"))["noticePresentation"]["edge"])
            self.assertEqual(["banner","capsule"], export_contracts_snapshot()["noticePresentation"]["forms"])

    def test_rejects_undeclared_extra_or_unsafe_contracts(self):
        for bad in [
            None, {}, {"form":"banner","text":"supplied by plugin"}, {"form":"banner","onClick":"open_link"},
            {"form":"capsule","background":"#01234567"}, {"form":"capsule","timing":"0"},
            {"form":"capsule","binding":"private.message"}, {"form":"capsule","unreadHint":1},
            {"form":"capsule","edge":"screen"}, {"form":["capsule"]}, {"form":"capsule","timing":None}
        ]:
            with self.subTest(bad=bad), tempfile.TemporaryDirectory() as folder:
                source=Path(folder)/"source"; shutil.copytree(SOURCE,source)
                (source/"theme.json").write_text(json.dumps({"noticePresentation":bad}))
                result=build_rebtheme(source,Path(folder)/"invalid.rebtheme")
                self.assertFalse(result["ok"], result)
        for which in ("required_only", "optional_only"):
            with self.subTest(which=which), tempfile.TemporaryDirectory() as folder:
                source=Path(folder)/"source"; shutil.copytree(SOURCE,source)
                if which=="required_only":
                    (source/"theme.json").write_text("{}")
                else:
                    m=json.loads((source/"manifest.json").read_text())
                    m["optional"]=m.pop("requires")
                    (source/"manifest.json").write_text(json.dumps(m))
                self.assertFalse(build_rebtheme(source,Path(folder)/"invalid.rebtheme")["ok"])
