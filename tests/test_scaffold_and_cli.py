"""测试 5 种脚手架模板（含 AGENTS.md）、CLI --json 闭环、8 套官方示例、预览 HTML 与 Studio API。"""

from __future__ import annotations

import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.request import Request, urlopen

from rebili_sdk.cli import main as cli_main
from rebili_sdk.packager import build_rebtheme
from rebili_sdk.preview import create_studio_server
from rebili_sdk.scaffold import TEMPLATES, init_theme_project

SDK_ROOT = Path(__file__).resolve().parents[1]


def _run_cli(argv: list[str]) -> tuple[int, str]:
    buf = io.StringIO()
    import contextlib

    with contextlib.redirect_stdout(buf):
        code = cli_main(argv)
    return code, buf.getvalue()


class ScaffoldCliAndStudioTest(unittest.TestCase):
    def test_all_five_templates_init_validate_and_build(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for tpl in TEMPLATES:
                d = Path(tmp) / tpl
                res = init_theme_project(d, theme_id=f"org.test.{tpl.replace('-', '_')}", name=f"测试-{tpl}", template=tpl)
                self.assertTrue(res["ok"], res)
                self.assertTrue((d / "AGENTS.md").is_file())
                self.assertTrue((d / ".vscode/settings.json").is_file())
                out_pkg = Path(tmp) / f"{tpl}.rebtheme"
                built = build_rebtheme(d, out_pkg)
                self.assertTrue(built["ok"], f"模板 {tpl} 构建失败: {built}")

    def test_all_official_examples_build_and_validate(self) -> None:
        ex_dir = SDK_ROOT / "examples"
        dirs = sorted(p for p in ex_dir.iterdir() if p.is_dir())
        shipped = {"01-minimal-primary", "02-custom-components", "03-full-light-dark",
                   "04-video-detail-only", "05-card-component-only", "06-adaptive-round-compact",
                   "07-with-custom-settings", "08-modular-full-studio", "09-orbit-controls",
                   "10-linear-controls", "11-dynamic-menu", "13-dialog-presentation", "14-in-app-notice", "15-message-composer"}
        self.assertTrue(shipped.issubset({d.name for d in dirs}))  # allow additional official examples
        with tempfile.TemporaryDirectory() as tmp:
            for d in dirs:
                out_pkg = Path(tmp) / f"{d.name}.rebtheme"
                res = build_rebtheme(d, out_pkg)
                self.assertTrue(res["ok"], f"示例 {d.name} 构建失败: {res}")

    def test_cli_json_end_to_end_pipeline(self) -> None:
        code, out = _run_cli(["contracts", "--json"])
        self.assertEqual(code, 0)
        contracts = json.loads(out)
        self.assertEqual(len(contracts["pages"]), 16)

        code, out = _run_cli(["plugin", "list", "--json"])
        self.assertEqual(code, 0)
        self.assertEqual(len(json.loads(out)["plugins"]), 3)

        ex8 = str(SDK_ROOT / "examples/08-modular-full-studio")
        with tempfile.TemporaryDirectory() as tmp:
            pkg = str(Path(tmp) / "aurora.rebtheme")
            html_out = str(Path(tmp) / "preview.html")

            code, out = _run_cli(["theme", "validate", ex8, "--json"])
            self.assertEqual(code, 0, out)
            self.assertTrue(json.loads(out)["ok"])

            code, out = _run_cli(["theme", "build", ex8, pkg, "--json"])
            self.assertEqual(code, 0, out)
            self.assertTrue(json.loads(out)["ok"])

            code, out = _run_cli(["theme", "inspect", pkg, "--page", "downloads.list", "--json"])
            self.assertEqual(code, 0, out)
            insp = json.loads(out)
            self.assertEqual(insp["resolved"]["pageLayout"]["hiddenComponents"], ["topbar_clock"])

            code, out = _run_cli(["theme", "diff", "builtin.scheme.classic_terminal", pkg, "--json"])
            self.assertEqual(code, 0, out)
            self.assertGreater(json.loads(out)["diffCount"], 0)

            code, out = _run_cli(["theme", "preview", pkg, html_out, "--json"])
            self.assertEqual(code, 0, out)
            self.assertTrue(Path(html_out).is_file())

    def test_studio_http_server_endpoints(self) -> None:
        ex8 = SDK_ROOT / "examples/08-modular-full-studio"
        server = create_studio_server(ex8, host="127.0.0.1", port=0)
        port = server.server_address[1]
        t = threading.Thread(target=server.serve_forever, daemon=True)
        t.start()
        try:
            with urlopen(f"http://127.0.0.1:{port}/api/state", timeout=5) as resp:
                state = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(state["ok"])
                self.assertEqual(state["manifest"]["id"], "org.rebili.example.modular_aurora")

            req = Request(
                f"http://127.0.0.1:{port}/api/resolve",
                data=json.dumps(
                    {
                        "screenPreset": "round_466",
                        "pageId": "downloads.list",
                        "isLightMode": False,
                        "settingValues": {"accent": "#22C58B"},
                    }
                ).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urlopen(req, timeout=5) as resp:
                resolved = json.loads(resp.read().decode("utf-8"))
                self.assertTrue(resolved["ok"])
                self.assertEqual(resolved["resolved"]["colors"]["primary"]["value"], "#FF22C58B")

            with urlopen(f"http://127.0.0.1:{port}/api/download", timeout=5) as resp:
                raw_zip = resp.read()
                self.assertTrue(raw_zip.startswith(b"PK"))
        finally:
            server.shutdown()
            server.server_close()
            t.join(timeout=3)


if __name__ == "__main__":
    unittest.main()
