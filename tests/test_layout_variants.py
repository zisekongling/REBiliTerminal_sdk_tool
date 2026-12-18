import copy
import json
from pathlib import Path
import tempfile
import unittest
import zipfile

from rebili_sdk.packager import build_rebtheme, inspect_theme
from rebili_sdk.validator import validate_rebtheme_zip

SAMPLE = Path(__file__).resolve().parents[1] / "examples/20-layout-variants"


class LayoutVariantsTest(unittest.TestCase):
    def test_real_build_and_profile_transitions(self):
        profiles = [("round_466", "orbit"), ("square_320", "square"), ("rect_landscape", "wide"),
                    ("compact_round_low_power", "reading"), ("large_text", "reading"),
                    ("rect_378x496", "default"), ("round_466", "orbit")]
        with tempfile.TemporaryDirectory() as tmp:
            pkg = Path(tmp) / "a.rebtheme"
            self.assertTrue(build_rebtheme(SAMPLE, pkg)["ok"])
            for profile, expected in profiles:
                out = inspect_theme(pkg, screen_preset=profile)
                self.assertTrue(out["ok"], out)
                selected = out["layoutVariants"]["home.recommend"]
                self.assertEqual(expected, selected["id"])
                if profile == "rect_landscape":
                    self.assertEqual("row", selected["rootType"])

    def test_discoverable_contract_and_strict_version(self):
        from rebili_sdk.contracts import export_contracts_snapshot
        from rebili_sdk.layout_variants import branches
        contract = export_contracts_snapshot()["layoutVariants"]
        self.assertEqual(["normal", "saving"], contract["conditions"]["power"])
        self.assertEqual("firstMatch", contract["priority"])
        doc = json.loads((SAMPLE / "layouts/feed.json").read_text())
        for version in ["2", 2.0, True]:
            errors = []
            branches({**doc, "dslVersion": version}, {"layout.variants_v1"}, errors)
            self.assertTrue(errors)

    def test_alt_branches_validation_even_when_not_selected(self):
        manifest = json.loads((SAMPLE / "manifest.json").read_text())
        theme = json.loads((SAMPLE / "theme.json").read_text())
        doc = json.loads((SAMPLE / "layouts/feed.json").read_text())
        for apply in (lambda d: d["variants"][0].update(id="default"),
                      lambda d: d["variants"].append(copy.deepcopy(d["variants"][0])),
                      lambda d: d["variants"][0].update({"when": {"user": "owner"}}),
                      lambda d: d["variants"][0].update({"when": {"shape": []}}),
                      lambda d: d["variants"][0].update({"target": "player.hud"}),
                      lambda d: d["variants"][0].update(root={"type":"spacer"}),
                      lambda d: d["variants"][0]["root"]["children"][0].update(action="@player/back"),
                      lambda d: d["variants"][0]["root"]["children"][0].update(type="invalid"),
                      lambda d: d.pop("root"),
                      lambda d: d.update(variants=9 * d["variants"])):
            with self.subTest(mutation=apply), tempfile.TemporaryDirectory() as tmp:
                broken = copy.deepcopy(doc)
                apply(broken)
                pkg = Path(tmp) / "broken.rebtheme"
                with zipfile.ZipFile(pkg, "w") as z:
                    for path, data in (("manifest.json", manifest), ("theme.json", theme), ("layouts/feed.json", broken)):
                        z.writestr(path, json.dumps(data))
                self.assertFalse(validate_rebtheme_zip(pkg).ok)

    def test_optional_capability_does_not_authorize_player(self):
        from rebili_sdk.layouts import validate_layouts
        doc = json.loads((SAMPLE / "layouts/feed.json").read_text())
        errors = []
        validate_layouts({"home.recommend": "layouts/feed.json"}, {"layouts/feed.json": json.dumps(doc).encode()}, errors)
        self.assertTrue(any("layout.variants_v1" in e for e in errors))
        from rebili_sdk.layout_variants import select
        self.assertEqual("saving", select(doc, shape="round", width=360, height=360, font_scale=1,
                                          low_power=True)[0])
