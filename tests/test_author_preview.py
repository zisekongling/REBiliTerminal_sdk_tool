"""从实际作者 CLI/Studio 入口验证预览状态，并校验宿主产生的公开契约。"""
import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from rebili_sdk.author_preview import STATES
from rebili_sdk.cli import main
from rebili_sdk.contracts import HOST_PAGES, KNOWN_HOST_CAPABILITIES
from rebili_sdk.host_inventory import load_inventory
from rebili_sdk.preview import create_studio_server

ROOT = Path(__file__).resolve().parents[1]
EX = ROOT / "examples"
PLAYER = EX / "09-orbit-controls"
MENU = EX / "11-dynamic-menu"


def cli(*args):
    with contextlib.redirect_stdout(io.StringIO()) as out:
        code = main([str(x) for x in args] + ["--json"])
    return code, json.loads(out.getvalue())


class AuthorPreviewTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.tmp = Path(self.temp.name)
        self.html = self.tmp / "mock.html"

    def preview(self, src, *args):
        return cli("theme", "preview", src, self.html, *args)

    def profile(self, fn):
        inv = load_inventory()
        fn(inv)
        path = self.tmp / "host.json"
        path.write_text(json.dumps(inv))
        return path

    def test_host_inventory_matches_public_sdk_registry_and_host_if_present(self):
        code, p = cli("contracts", "--author-inventory")
        self.assertEqual(code, 0)
        self.assertEqual(set(KNOWN_HOST_CAPABILITIES), set(p["capabilities"]))
        self.assertEqual(set(p["pages"]), {k for k, v in HOST_PAGES.items() if not v.isolated_theme})
        schema = json.loads((ROOT / "schemas/theme.schema.json").read_text())
        self.assertEqual(set(p["pages"]), set(schema["properties"]["pages"]["propertyNames"]["enum"]))
        self.assertNotIn("ext.example.catalog", p["pages"])
        self.assertTrue(all("://" not in k for k in p["pages"]))
        if host := os.environ.get("REBILI_HOST_CHECKOUT"):
            checked = Path(host) / "app/src/test/resources/theme-preview/host-inventory.json"
            self.assertEqual((ROOT / "src/rebili_sdk/host-inventory.json").read_bytes(), checked.read_bytes())

    def test_locked_round_and_rectangle_are_package_compatible_but_native(self):
        for screen, reason in (("round_466", "native-lock-overlay"), ("landscape_496x378", "screen-shape")):
            code, p = self.preview(PLAYER, "--state", "locked", "--screen", screen)
            self.assertEqual(code, 0)
            self.assertEqual((p["importDecision"], p["page"]), ("compatible", "player.main"))
            self.assertTrue(any(r["result"] == "native-fallback" and r["code"] == reason and "@player/toggle" in r["control"]
                                for r in p["diagnostics"]))
            html = self.html.read_text()
            self.assertIn("原生解锁", html)
            self.assertNotIn("<script", html)
        self.assertIn("496×378", self.html.read_text())
        self.assertEqual(self.preview(MENU, "--state", "locked", "--page", "menu.main")[0], 1)

    def test_preview_states_apply_to_archive_and_visible_controls(self):
        pkg = self.tmp / "orbit.rebtheme"
        self.assertEqual(cli("theme", "build", PLAYER, pkg)[0], 0)
        for name in ("guest", "offline", "long-title", "loading", "normal"):
            code, p = self.preview(pkg, "--page", "player.main", "--screen", "round_396", "--state", name)
            self.assertEqual(code, 0)
            self.assertIn(STATES[name].title, self.html.read_text())
            controls = {(r["control"], r["result"]) for r in p["diagnostics"] if r["target"] == "player.hud"}
            self.assertTrue(any("@player/seek_back" in c and s == ("disabled" if name == "loading" else "supported")
                                for c, s in controls))
        code, p = self.preview(MENU, "--page", "menu.main", "--state", "empty", "--screen", "round_466")
        self.assertEqual(code, 0)
        self.assertIn("no-menu-entries", {r["code"] for r in p["diagnostics"]})

    def test_old_host_reject_different_from_static_fallback_and_no_page(self):
        def older(inv):
            inv["capabilities"].remove("player.hud_v1")
        path = self.profile(older)
        code, p = self.preview(PLAYER, "--host-inventory", path)
        self.assertEqual((code, p["importDecision"]), (1, "reject"))
        self.assertTrue(self.html.exists())
        self.assertIn(("reject", "missing-requires"), {(r["result"], r["code"]) for r in p["diagnostics"]})
        source = self.tmp / "source"
        source.mkdir()
        m = {"schemaVersion": 1, "id": "org.example.static", "name": "A & B <demo>", "version": "1", "author": "Test",
             "optional": ["player.hud_v1"]}
        (source / "manifest.json").write_text(json.dumps(m))
        (source / "theme.json").write_text(json.dumps({"pages": {"article.detail": {"template": "default"}}}))
        code, p = self.preview(source, "--host-inventory", path, "--page", "article.detail")
        self.assertEqual((code, p["importDecision"]), (0, "compatible"))
        self.assertIn(("static-fallback", "missing-optional"), {(r["result"], r["code"]) for r in p["diagnostics"]})
        self.assertIn("A &amp; B &lt;demo&gt;", self.html.read_text())
        self.assertNotIn("A & B <demo>", self.html.read_text())
        def without_article(inv):
            inv["pages"].pop("article.detail")
            inv["surfaces"] = {k: v for k, v in inv["surfaces"].items() if v["page"] != "article.detail"}
        path = self.profile(without_article)
        self.assertEqual(self.preview(source, "--host-inventory", path)[1]["importDecision"], "reject")

    def test_invalid_profile_and_nonpublic_page_do_not_write_report(self):
        path = self.tmp / "invalid.json"
        path.write_text('{"inventoryVersion":19}')
        self.assertEqual(self.preview(PLAYER, "--host-inventory", path)[0], 1)
        self.assertEqual(self.preview(PLAYER, "--page", "ext.example.unknown")[0], 1)
        self.assertFalse(self.html.exists())
        with self.assertRaises(ValueError):
            create_studio_server(PLAYER, host="0.0.0.0", port=0)

    def test_studio_live_endpoint_surfaces_state_and_suppresses_isolated_pages(self):
        srv = create_studio_server(PLAYER, port=0)
        th = threading.Thread(target=srv.serve_forever, daemon=True)
        th.start()
        try:
            base = f"http://127.0.0.1:{srv.server_address[1]}"
            with urlopen(base + "/api/state", timeout=3) as r:
                state = json.load(r)
            self.assertIn("long-title", state["authorStates"])
            self.assertEqual(set(state["pages"]), {k for k, v in HOST_PAGES.items() if not v.isolated_theme}
                             | set(load_inventory().get("syntheticPages", [])))
            with urlopen(base, timeout=3) as r:
                self.assertIn('id="authorState"', r.read().decode())
            payload = {"authorState": "locked", "screenPreset": "round_466", "pageId": "player.main"}
            def request():
                return urlopen(Request(base + "/api/resolve", json.dumps(payload).encode(),
                                       headers={"Content-Type": "application/json"}), timeout=3)
            with request() as r:
                mock = json.load(r)["authorPreview"]
            self.assertEqual((mock["state"], mock["controls"]), ("locked", ["原生解锁"]))
            payload["pageId"] = "menu.main"
            with self.assertRaises(HTTPError) as exc:
                request()
            self.assertEqual(exc.exception.code, 400)
        finally:
            srv.shutdown()
            srv.server_close()
            th.join(3)
