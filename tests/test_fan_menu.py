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


class FanMenuCliTest(unittest.TestCase):
    def build(self, src, output):
        return subprocess.run(
            [sys.executable, "-m", "rebili_sdk", "theme", "build", str(src), str(output), "--json"],
            cwd=ROOT, capture_output=True, text=True, env={**os.environ, "PYTHONPATH": str(ROOT/"src")})

    def test_old_and_new_packages_build_and_preserve_their_geometry(self):
        for example, wanted in [("11-dynamic-menu", None), ("fan-menu", "fan")]:
            with self.subTest(example=example), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)/"menu.rebtheme"
                run = self.build(ROOT/"examples"/example, out)
                self.assertEqual(0, run.returncode, run.stdout)
                with zipfile.ZipFile(out) as pack:
                    self.assertEqual(wanted, json.loads(pack.read("layouts/navigation.json"))["root"].get("menuGeometry"))

    def test_invalid_capability_type_and_scope_fail_at_build(self):
        for path, mutate in [
            ("manifest.json", lambda o: o["requires"].remove("menu.fan_v1")),
            ("layouts/navigation.json", lambda o: o["root"].update(menuGeometry="script")),
            ("layouts/navigation.json", lambda o: o["root"].update(menuGeometry=None)),
            ("layouts/navigation.json", lambda o: o["root"]["children"][0].update(menuGeometry="fan")),
        ]:
            with self.subTest(path=path), tempfile.TemporaryDirectory() as tmp:
                src = Path(tmp)/"src"
                shutil.copytree(ROOT/"examples/fan-menu", src)
                f = src/path
                data = json.loads(f.read_text())
                mutate(data)
                f.write_text(json.dumps(data))
                self.assertNotEqual(0, self.build(src, Path(tmp)/"bad.rebtheme").returncode)
