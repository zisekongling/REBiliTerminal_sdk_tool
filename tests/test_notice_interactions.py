"""通过可发布的主题包验证可选动作必须依赖原生普通提示，而非传感器权限。"""
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from rebili_sdk.in_app_notice import CAPABILITY, SHAKE
from rebili_sdk.packager import build_rebtheme
from rebili_sdk.validator import validate_rebtheme_zip

BASE = Path(__file__).resolve().parents[1] / "examples" / "14-in-app-notice"

class NoticeInteractionTests(unittest.TestCase):
    def test_optional_roundtrip_and_required_dependency(self):
        with tempfile.TemporaryDirectory() as work:
            src = Path(work) / "src"
            shutil.copytree(BASE, src)
            m = src / "manifest.json"
            meta = json.loads(m.read_text())
            out = Path(work) / "notice.rebtheme"
            for req, opt, ok in [
                ([CAPABILITY], [SHAKE], True), ([CAPABILITY, SHAKE], [], True),
                ([CAPABILITY], [], True), ([], [SHAKE], False), ([SHAKE], [], False),
            ]:
                with self.subTest(req=req, opt=opt):
                    m.write_text(json.dumps({**meta, "requires": req, "optional": opt}))
                    self.assertEqual(ok, build_rebtheme(src, out)["ok"])
                    if ok:
                        self.assertTrue(validate_rebtheme_zip(out).ok)
                        with ZipFile(out) as z:
                            self.assertEqual(opt, json.loads(z.read("manifest.json"))["optional"])
