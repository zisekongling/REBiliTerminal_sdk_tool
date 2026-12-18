"""One theme may combine all native UI presentation capabilities."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

SDK = Path(__file__).resolve().parents[1]
SURFACES = {
    "13-dialog-presentation": "dialogPresentation",
    "14-in-app-notice": "noticePresentation",
    "15-message-composer": "messageComposer",
}


class NativeSurfaceBundleTest(unittest.TestCase):
    def test_one_theme_combines_all_three_surfaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "theme"
            src.mkdir()
            theme, manifest = {}, {}
            requirements, options = set(), set()
            for dirname, field in SURFACES.items():
                directory = SDK / "examples" / dirname
                example = json.loads((directory / "theme.json").read_text())
                meta = json.loads((directory / "manifest.json").read_text())
                if not manifest:
                    manifest.update(meta)
                    theme.update(example)
                theme[field] = example[field]
                requirements.update(meta["requires"])
                options.update(meta.get("optional", []))

            manifest["id"] = "org.example.native_surface_bundle"
            manifest["requires"] = sorted(requirements)
            manifest["optional"] = sorted(options)
            (src / "theme.json").write_text(json.dumps(theme), encoding="utf-8")
            (src / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
            package = Path(tmp) / "combined.rebtheme"
            env = {**os.environ, "PYTHONPATH": str(SDK / "src")}
            for command in (("build", str(src), str(package)), ("validate", str(package))):
                result = subprocess.run(
                    [sys.executable, "-m", "rebili_sdk", "theme", *command],
                    cwd=SDK, env=env, capture_output=True, text=True, timeout=15,
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)

            with zipfile.ZipFile(package) as archive:
                packed = json.loads(archive.read("theme.json"))
                for field in SURFACES.values():
                    self.assertEqual(theme[field], packed[field])

            if os.environ.get("REBILI_HOST_CHECKOUT"):
                check = Path(os.environ["REBILI_HOST_CHECKOUT"]) / "tools/appearance/theme_pack.py"
                result = subprocess.run(
                    [sys.executable, str(check), "validate", str(package)],
                    capture_output=True, text=True, timeout=15,
                )
                self.assertEqual(0, result.returncode, result.stdout + result.stderr)
