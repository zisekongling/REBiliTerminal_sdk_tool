"""面向作者的舒适度配置检查和运行时预览。"""
import unittest
from dataclasses import replace
from rebili_sdk.tokens import ScreenProfile, AppearanceScope, contrast_ratio
from rebili_sdk.validator import validate_manifest_and_theme
from rebili_sdk.resolver import ThemeResolver
from rebili_sdk.contracts import export_contracts_snapshot


class ComfortTest(unittest.TestCase):
    manifest = {"schemaVersion":1, "id":"org.test.comfort", "name":"舒适度", "author":"t",
                "version":"1", "optional":["watch.comfort_v1"]}

    def result(self, policy, screen, page="home.recommend", light=False):
        theme = {"watchComfort":policy, "colors":{"textPrimary":"#555555","background":"#555555"},
                 "typography":{"fontAsset":"assets/fonts/demo.ttf"},
                 "effects":{"glassEnabled":True,"ambientGlowEnabled":True,"backgroundAsset":"assets/backgrounds/demo.png"}}
        resolver = ThemeResolver(extra_themes={self.manifest["id"]:{"manifest":self.manifest,"theme":theme}})
        return resolver.resolve(active_theme_id=self.manifest["id"],screen=screen,
            scope=AppearanceScope.page(page), is_light_mode=light,
            user_overrides={"effects":{"glassEnabled":True},"colors":{"textPrimary":"#555555"}})

    def test_author_validation(self):
        self.assertIn("watch.comfort_v1", export_contracts_snapshot()["capabilities"])
        for value in (None, [], {"unknown":0}, {"roundInsetDp":25}, {"roundInsetDp":True},
                      {"roundInsetDp":1.5}, {"roundInsetDp":-1}, {"highContrast":"off"}, {"reduceMotion":1}):
            with self.subTest(value=value):
                self.assertFalse(validate_manifest_and_theme(self.manifest,{"watchComfort":value}).ok)
        self.assertFalse(validate_manifest_and_theme(dict(self.manifest,optional=[]),{"watchComfort":{}}).ok)
        for n in (0,24,6.0):
            self.assertTrue(validate_manifest_and_theme(self.manifest,{"watchComfort":{"roundInsetDp":n}}).ok)

    def test_bounded_round_margin(self):
        profile = ScreenProfile(available_width_px=100,available_height_px=92,system_density_dpi=320)
        for variant, want in [(profile,11),(replace(profile,shape="rect"),0),
                              (replace(profile,round_adapt_enabled=False),0)]:
            self.assertEqual(self.result({"roundInsetDp":24},variant).watch_comfort["minRoundInsetPx"],want)

    def test_native_precedence_and_contrast(self):
        for signal in ({"touch_exploration":True},{"font_scale":1.60},{"high_contrast":True}):
            self.assertTrue(self.result({},ScreenProfile(**signal)).watch_comfort["nativeLayout"])
        for light in (True,False):
            r=self.result({"highContrast":True},ScreenProfile(),light=light)
            self.assertEqual(contrast_ratio(r.colors['textPrimary'].value,r.colors['background'].value),21)
            self.assertFalse(r.effects['glassEnabled'].value)
            self.assertTrue(r.watch_comfort['nativeLayout'])
            self.assertFalse(r.icon_overrides)
            self.assertEqual(r.typography["fontAsset"].value, "")
            self.assertEqual(r.effects["backgroundAsset"].value, "")
        normal = self.result({}, ScreenProfile())
        self.assertEqual(normal.typography["fontAsset"].value, "assets/fonts/demo.ttf")
        self.assertEqual(normal.effects["backgroundAsset"].value, "assets/backgrounds/demo.png")
        self.assertFalse(self.result({},ScreenProfile(font_scale=1.59)).watch_comfort["nativeLayout"])
        self.assertTrue(self.result({},ScreenProfile(font_scale=1.3)).watch_comfort["largeText"])

    def test_static_when_host_or_author_asks(self):
        for pref, signal in (({},{"low_battery":True}),({},{"low_power_mode":True}),
                             ({},{"reduced_motion":True}),({"reduceMotion":True},{})):
            r=self.result(pref,ScreenProfile(**signal))
            self.assertFalse(r.effects['ambientGlowEnabled'].value)
            self.assertTrue(r.watch_comfort['staticEffects'])
            self.assertFalse(r.watch_comfort['nativeLayout'])
        self.assertFalse(self.result({},ScreenProfile()).watch_comfort['staticEffects'])

    def test_tool_can_inspect_author_example_in_all_comfort_profiles(self):
        from pathlib import Path
        from rebili_sdk.packager import inspect_theme
        src = Path(__file__).resolve().parent.parent / "examples/06-adaptive-round-compact"
        cases = [("round_large_text", "largeText"), ("round_extra_large_text", "nativeLayout"),
                 ("round_reader", "nativeLayout"), ("round_high_contrast", "highContrast"),
                 ("round_low_battery", "staticEffects"), ("round_reduced_motion", "staticEffects")]
        for name, key in cases:
            with self.subTest(name=name):
                result = inspect_theme(src, screen_preset=name)
                self.assertTrue(result["ok"])
                self.assertTrue(result["resolved"]["watchComfort"][key])
        rect = inspect_theme(src, screen_preset="rect_378x496")
        self.assertEqual(rect["resolved"]["watchComfort"]["minRoundInsetPx"], 0)

    def test_isolated_page_not_affected(self):
        r=self.result({"highContrast":True,"roundInsetDp":24},ScreenProfile(),page="disguise.calculator")
        self.assertFalse(r.watch_comfort["nativeLayout"])
        self.assertEqual(r.watch_comfort["minRoundInsetPx"],0)
