"""父子包各自可发布；构建不复制父文件，检查来源时显式载入父包。"""
from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from rebili_sdk.cli import main
from rebili_sdk.contracts import PARTIAL_CAPABILITY
from rebili_sdk.resolver import ThemeResolver
from rebili_sdk.validator import validate_manifest_and_theme

ROOT = Path(__file__).resolve().parents[1] / "docs" / "examples"
P, C = "org.example.paper", "org.example.paper_reader"


def cli(*args):
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        status = main(["theme", *map(str, args), "--json"])
    return status, json.loads(buf.getvalue())


def entry(key, parent, partial=True, theme=None):
    manifest = {"id": key, "name": key, "version": "1", "schemaVersion": 1, "author": "测试"}
    if parent:
        manifest["extends"] = parent
    if partial:
        manifest["requires"] = [PARTIAL_CAPABILITY]
    return {"manifest": manifest, "theme": theme or {}}


class PartialInheritanceTest(unittest.TestCase):
    def test_two_packages_no_parent_bytes_and_stable_slot_owners(self):
        with tempfile.TemporaryDirectory() as d:
            child, parent = Path(d)/"reader.rebtheme", Path(d)/"paper.rebtheme"
            for src, out in (("partial-reading", child), ("partial-foundation", parent)):
                rc, report = cli("build", ROOT/src, out)
                self.assertEqual(0, rc, report)
            with zipfile.ZipFile(child) as z:
                self.assertNotIn("layouts/page.json", z.namelist())
            rc, out = cli("inspect", child, "--parent", parent, "--page", "video.detail")
            self.assertEqual(0, rc, out)
            self.assertFalse(any(P in w and "安装" in w for w in out["warnings"]))
            r = out["resolved"]
            self.assertEqual(17, r["typography"]["pageTitleSp"]["value"])
            self.assertEqual(16, r["typography"]["cardTitleSp"]["value"])
            self.assertEqual({k: v["value"] for k, v in r["spacing"].items()}, {"paddingHPercent": 4, "paddingBottomPercent": 0})
            self.assertEqual(r["resourceOwners"]["layouts"], {"page.default": P, "item.video_card": C})
            self.assertEqual(r["resourceOwners"]["icons"], {"toolbar": P, "mark": C})
            self.assertNotEqual(0, cli("inspect", child)[0])
            self.assertNotEqual(0, cli("diff", child, child)[0])
            self.assertEqual(0, cli("diff", parent, child)[0])
            self.assertIn("ID 冲突", str(cli("inspect", child, "--parent", parent, "--parent", parent)[1]["errors"]))

    def test_parent_chain_conflict_cycle_missing_and_depth(self):
        e = {C: entry(C, P), P: entry(P, C)}
        r = ThemeResolver(e)
        self.assertIn(f"{C} -> {P} -> {C}", r.dependency_error(C))
        self.assertNotEqual(C, r.resolve(C).theme_id)
        self.assertIn(f"{C} -> {P}", ThemeResolver({C: e[C]}).dependency_error(C))
        e = {f"x.t{i}": entry(f"x.t{i}", f"x.t{i+1}") for i in range(9)}
        e["x.t9"] = entry("x.t9", None, partial=False)
        self.assertIn("深度", ThemeResolver(e).dependency_error("x.t0"))
        self.assertIsNone(ThemeResolver(e).dependency_error("x.t1"))

    def test_legacy_extends_is_not_silently_upgraded(self):
        legacy = entry(C, P, partial=False)
        self.assertEqual(C, ThemeResolver({C: legacy}).resolve(C).theme_id)
        self.assertTrue(validate_manifest_and_theme(legacy["manifest"], {"spacing": {"paddingHPercent": 81}}).ok)

    def test_partial_needs_parent_valid_percent_and_local_assets(self):
        m = entry(C, P)["manifest"]
        self.assertFalse(validate_manifest_and_theme(entry(C, None)["manifest"], {}).ok)
        for spacing in ({"paddingHPercent": 31}, {"paddingBottomPercent": 1.2}, {"paddingTopPercent": True}, []):
            self.assertFalse(validate_manifest_and_theme(m, {"pages": {"video.detail": {"spacing": spacing}}}).ok)
        for path in ("assets/icons/absent.svg", "../paper/mark.svg", "/assets/icons/mark.svg"):
            self.assertFalse(validate_manifest_and_theme(m, {"cardSvg":{"asset":path}}, asset_files={}).ok)
        self.assertTrue(validate_manifest_and_theme(m, {"spacing":{"paddingTopPercent":"@inherit"}}).ok)

    def test_font_owner_page_and_child_token_precedence(self):
        a = {"typography":{"fontAsset":"assets/fonts/face.ttf","pageTitleSp":"13sp"},
             "pages":{"video.detail":{"colors":{"primary":"#112233"}, "typography":{"pageTitleSp":"20sp"}}}}
        child = {"typography":{"pageTitleSp":"16sp"}}
        from rebili_sdk.tokens import AppearanceScope
        resolver = ThemeResolver({C:entry(C, P, theme=child), P:entry(P, None, partial=False, theme=a)})
        r = resolver.resolve(C, style_theme_id=None, scope=AppearanceScope.page("video.detail"))
        self.assertEqual(16, r.typography["pageTitleSp"].value)
        self.assertEqual(P, r.resource_owners["font"])
        self.assertIn(P + "#", r.colors["primary"].winner.source_id)
        self.assertEqual("assets/fonts/face.ttf", r.typography["fontAsset"].value)
        self.assertEqual({}, r.spacing)
