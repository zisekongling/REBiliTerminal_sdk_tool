"""测试宿主契约、7 层解析优先级、6 种显式语义、单页隔离、组件混搭与 HOST_GUARD。"""

from __future__ import annotations

import unittest

from rebili_sdk.builtins_catalog import STYLE_CLASSIC_ID, STYLE_M3_ID
from rebili_sdk.contracts import HOST_ACTIONS, HOST_COMPONENTS, HOST_PAGES, export_contracts_snapshot
from rebili_sdk.resolver import ThemeResolver
from rebili_sdk.tokens import AppearanceScope, SCREEN_PRESETS, ScreenProfile, contrast_ratio


class ContractsAndResolverTest(unittest.TestCase):
    def test_contracts_match_host_baseline(self) -> None:
        snap = export_contracts_snapshot()
        self.assertEqual(snap["schemaVersion"], 1)
        self.assertEqual(len(HOST_PAGES), 34)
        self.assertEqual(len(HOST_COMPONENTS), 6)
        self.assertEqual(len(HOST_ACTIONS), 8)
        expected_capabilities = {
            "colors.semantic", "typography.scale", "shapes.radius", "shapes.stroke", "effects.glass",
            "effects.ambient_glow", "effects.background_scrim", "layout.template", "layout.dsl_v2",
            "motion.transition", "settings.declarative", "scope.page", "scope.component",
        }
        self.assertTrue(expected_capabilities.issubset(snap["capabilities"]))
        self.assertIn(".svg", snap["limits"]["assetAllowedExtensions"]["assets/icons/"])
        self.assertEqual(len(snap["settingBindTargets"]), 20)
        self.assertTrue(HOST_PAGES["player.main"].force_dark)
        self.assertTrue(HOST_PAGES["disguise.calculator"].isolated_theme)

    def test_seven_layer_priority_and_user_reset(self) -> None:
        parent = {
            "manifest": {"schemaVersion": 1, "id": "org.test.parent", "name": "父", "author": "t", "version": "1.0.0", "extends": STYLE_M3_ID},
            "theme": {"shapes": {"cardRadiusDp": "10dp"}},
        }
        child = {
            "manifest": {"schemaVersion": 1, "id": "org.test.child", "name": "子", "author": "t", "version": "1.0.0", "extends": "org.test.parent"},
            "theme": {
                "shapes": {"cardRadiusDp": "12dp"},
                "rules": [{"id": "round_big", "when": {"shape": "round"}, "apply": {"shapes": {"cardRadiusDp": "16dp"}}}],
            },
        }
        resolver = ThemeResolver(extra_themes={"org.test.parent": parent, "org.test.child": child})
        round_scr = SCREEN_PRESETS["round_466"]

        # 6 -> 10 -> 12 -> 16 -> 用户 8 => 8
        with_user = resolver.resolve(
            active_theme_id="org.test.child",
            style_theme_id=None,
            screen=round_scr,
            user_overrides={"shapes": {"cardRadiusDp": "8dp"}},
        )
        self.assertAlmostEqual(with_user.shapes["cardRadiusDp"].value, 8.0)
        self.assertEqual(with_user.shapes["cardRadiusDp"].winner.layer, "USER_OVERRIDE")
        self.assertGreaterEqual(len(with_user.shapes["cardRadiusDp"].trace), 5)

        # @reset 撤回用户覆盖 -> 恢复圆屏规则 16dp
        after_reset = resolver.resolve(
            active_theme_id="org.test.child",
            style_theme_id=None,
            screen=round_scr,
            user_overrides={"shapes": {"cardRadiusDp": "@reset"}},
        )
        self.assertAlmostEqual(after_reset.shapes["cardRadiusDp"].value, 16.0)
        self.assertEqual(after_reset.shapes["cardRadiusDp"].winner.layer, "SCREEN_RULE")

    def test_explicit_zero_unspecified_and_explicit_off(self) -> None:
        sharp = {
            "manifest": {"schemaVersion": 1, "id": "org.test.sharp", "name": "直角", "author": "t", "version": "1.0.0", "extends": STYLE_CLASSIC_ID},
            "theme": {"shapes": {"cardRadiusDp": "0dp"}, "effects": {"glassEnabled": "@off"}},
        }
        resolver = ThemeResolver(extra_themes={"org.test.sharp": sharp})
        res = resolver.resolve(active_theme_id="org.test.sharp", style_theme_id=None)
        self.assertEqual(res.shapes["cardRadiusDp"].value, 0.0)
        self.assertEqual(res.shapes["cardStrokeDp"].value, 1.0)  # 继承 builtin.classic
        self.assertFalse(res.effects["glassEnabled"].value)

    def test_page_override_and_component_mixin_isolation(self) -> None:
        ocean = {
            "manifest": {"schemaVersion": 1, "id": "org.test.ocean", "name": "深海", "author": "t", "version": "1.0.0", "extends": STYLE_M3_ID},
            "theme": {"colors": {"primary": "#398BFF"}},
        }
        card_pack = {
            "manifest": {"schemaVersion": 1, "id": "org.test.cardpack", "name": "卡片包", "author": "t", "version": "1.0.0"},
            "theme": {
                "colors": {"primary": "#00FF00", "card": "#112233"},
                "shapes": {"cardRadiusDp": "18dp", "buttonRadiusDp": "999dp"},
            },
        }
        resolver = ThemeResolver(extra_themes={"org.test.ocean": ocean, "org.test.cardpack": card_pack})
        page_map = {"home.recommend": "org.test.ocean"}

        home = resolver.resolve(
            active_theme_id="builtin.scheme.bilibili_pink",
            scope=AppearanceScope.page("home.recommend"),
            page_theme_overrides=page_map,
        )
        detail = resolver.resolve(
            active_theme_id="builtin.scheme.bilibili_pink",
            scope=AppearanceScope.page("video.detail"),
            page_theme_overrides=page_map,
            component_mixins={"card": "org.test.cardpack"},
        )
        self.assertEqual(home.colors["primary"].value, "#FF398BFF")
        self.assertEqual(detail.colors["primary"].value, "#FFFF6699")  # 未被污染
        self.assertEqual(detail.colors["card"].value, "#FF112233")
        self.assertEqual(detail.shapes["cardRadiusDp"].value, 18.0)
        self.assertEqual(detail.shapes["buttonRadiusDp"].value, 6.0)  # 按钮未受卡片混搭影响

    def test_host_guards_and_declarative_layout_protection(self) -> None:
        custom = {
            "manifest": {"schemaVersion": 1, "id": "org.test.layout", "name": "布局测试", "author": "t", "version": "1.0.0"},
            "theme": {
                "effects": {"glassEnabled": True, "ambientGlowEnabled": True},
                "pages": {
                    "downloads.list": {
                        "template": "compact",
                        "hiddenComponents": ["topbar_clock", "topbar_back", "topbar_title"],
                    }
                },
            },
        }
        resolver = ThemeResolver(extra_themes={"org.test.layout": custom})

        # 播放器恒暗
        player = resolver.resolve(active_theme_id="org.test.layout", is_light_mode=True, scope=AppearanceScope.page("player.main"))
        self.assertFalse(player.is_light_mode)
        self.assertTrue(any("恒暗" in r for r in player.degraded_reasons))

        # 伪装隔离
        disguise = resolver.resolve(active_theme_id="org.test.layout", scope=AppearanceScope.page("disguise.calculator"))
        self.assertEqual(disguise.theme_id, "builtin.scheme.classic_terminal")

        # 低功耗关闭效果
        low_power = resolver.resolve(
            active_theme_id="org.test.layout",
            screen=SCREEN_PRESETS["compact_round_low_power"],
        )
        self.assertFalse(low_power.effects["glassEnabled"].value)
        self.assertFalse(low_power.effects["ambientGlowEnabled"].value)

        # 声明式布局保护必留组件，放行非必要 topbar_clock
        dl = resolver.resolve(active_theme_id="org.test.layout", scope=AppearanceScope.page("downloads.list"))
        self.assertEqual(dl.page_layout.layout_template, "compact")
        self.assertEqual(dl.page_layout.hidden_components, ["topbar_clock"])

    def test_wcag_contrast_calculation(self) -> None:
        self.assertAlmostEqual(contrast_ratio("#FFFFFF", "#000000"), 21.0, places=1)
        self.assertAlmostEqual(contrast_ratio("#000000", "#000000"), 1.0, places=1)


if __name__ == "__main__":
    unittest.main()
