"""7 层优先级主题解析引擎与来源溯源（严格复刻宿主 `ThemeResolver.kt` 与 `DeclarativeLayoutApplier.kt`）。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from rebili_sdk.builtins_catalog import (
    DEFAULT_SCHEME_ID,
    STYLE_M3_ID,
    build_builtin_themes,
    get_host_default_palette,
)
from rebili_sdk.contracts import (
    BUILTIN_DECLARATIVE_COMPONENT_VIEW_IDS,
    HOST_PAGES,
    PERMANENTLY_PROTECTED_COMPONENT_IDS,
    PageDescriptor,
    SUPPORTED_COLOR_KEYS,
    SUPPORTED_COMPONENT_STYLE_KEYS,
    SUPPORTED_EFFECT_KEYS,
    SUPPORTED_SHAPE_KEYS,
    SUPPORTED_TYPOGRAPHY_KEYS,
)
from rebili_sdk.tokens import (
    AppearanceScope,
    OriginTraceEntry,
    ResolutionLayer,
    ScreenProfile,
    TokenKind,
    TokenValue,
    TracedValue,
    normalize_hex_color,
)


@dataclass
class ResolvedPageLayout:
    layout_template: str | None = None
    hidden_components: list[str] = field(default_factory=list)
    reordered_components: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "layoutTemplate": self.layout_template,
            "hiddenComponents": self.hidden_components,
            "reorderedComponents": self.reordered_components,
        }


@dataclass
class ResolvedAppearance:
    theme_id: str
    scope: str
    is_light_mode: bool
    screen: ScreenProfile
    colors: dict[str, TracedValue]
    typography: dict[str, TracedValue]
    shapes: dict[str, TracedValue]
    effects: dict[str, TracedValue]
    components: dict[str, TracedValue]
    icon_overrides: dict[str, str]
    page_layout: ResolvedPageLayout
    degraded_reasons: list[str] = field(default_factory=list)

    watch_comfort: dict[str, Any] = field(default_factory=dict)

    def flat_values(self) -> dict[str, Any]:
        out: dict[str, Any] = {}
        for group_name, mapping in (
            ("colors", self.colors),
            ("typography", self.typography),
            ("shapes", self.shapes),
            ("effects", self.effects),
            ("components", self.components),
        ):
            for k, tv in mapping.items():
                out[f"{group_name}.{k}"] = tv.value
        return out

    def to_dict(self) -> dict[str, Any]:
        return {
            "themeId": self.theme_id,
            "scope": self.scope,
            "isLightMode": self.is_light_mode,
            "screen": self.screen.to_dict(),
            "colors": {k: v.to_dict() for k, v in self.colors.items()},
            "typography": {k: v.to_dict() for k, v in self.typography.items()},
            "shapes": {k: v.to_dict() for k, v in self.shapes.items()},
            "effects": {k: v.to_dict() for k, v in self.effects.items()},
            "components": {k: v.to_dict() for k, v in self.components.items()},
            "iconOverrides": self.icon_overrides,
            "pageLayout": self.page_layout.to_dict(),
            "degradedReasons": self.degraded_reasons,
            "watchComfort": self.watch_comfort,
        }


def _parse_special(raw: Any) -> TokenValue | None:
    if not isinstance(raw, str):
        return None
    mapping = {
        "@inherit": TokenValue.inherit(),
        "@follow": TokenValue.follow(),
        "@off": TokenValue.off(),
        "@reset": TokenValue.reset(),
    }
    return mapping.get(raw)


def _parse_color_tv(raw: Any) -> TokenValue:
    if raw is None:
        return TokenValue.unspecified()
    sp = _parse_special(raw)
    if sp is not None:
        return sp
    if isinstance(raw, str) and raw.startswith("#"):
        return TokenValue.explicit(normalize_hex_color(raw))
    return TokenValue.unspecified()


def _parse_float_tv(raw: Any, unit: str) -> TokenValue:
    if raw is None:
        return TokenValue.unspecified()
    sp = _parse_special(raw)
    if sp is not None:
        return sp
    if isinstance(raw, str):
        s = raw[:-len(unit)] if unit and raw.endswith(unit) else raw
        try:
            num = float(s)
        except ValueError:
            return TokenValue.unspecified()
    elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
        num = float(raw)
    else:
        return TokenValue.unspecified()
    return TokenValue.zero() if num == 0.0 else TokenValue.explicit(num)


def _parse_int_tv(raw: Any) -> TokenValue:
    if raw is None:
        return TokenValue.unspecified()
    sp = _parse_special(raw)
    if sp is not None:
        return sp
    if isinstance(raw, str):
        try:
            num = int(float(raw))
        except ValueError:
            return TokenValue.unspecified()
    elif isinstance(raw, (int, float)) and not isinstance(raw, bool):
        num = int(raw)
    else:
        return TokenValue.unspecified()
    return TokenValue.zero() if num == 0 else TokenValue.explicit(num)


def _parse_bool_tv(raw: Any) -> TokenValue:
    if raw is None:
        return TokenValue.unspecified()
    sp = _parse_special(raw)
    if sp is not None:
        return sp
    if isinstance(raw, bool):
        return TokenValue.explicit(raw)
    if isinstance(raw, str):
        return TokenValue.explicit(raw.lower() == "true")
    return TokenValue.unspecified()


def _parse_str_tv(raw: Any) -> TokenValue:
    if raw is None:
        return TokenValue.unspecified()
    sp = _parse_special(raw)
    if sp is not None:
        return sp
    if isinstance(raw, str):
        return TokenValue.explicit(raw)
    return TokenValue.unspecified()


def _decode_token_map(obj: dict[str, Any] | None) -> dict[str, TokenValue]:
    if not isinstance(obj, dict):
        return {}
    out: dict[str, TokenValue] = {}
    c = obj.get("colors") or {}
    if isinstance(c, dict):
        for k in SUPPORTED_COLOR_KEYS:
            if k in c:
                out[f"colors.{k}"] = _parse_color_tv(c[k])
    t = obj.get("typography") or {}
    if isinstance(t, dict):
        for k in ("pageTitleSp", "cardTitleSp", "bodySp", "captionSp"):
            if k in t:
                out[f"typography.{k}"] = _parse_float_tv(t[k], "sp")
        if "lineSpacingMultiplier" in t:
            out["typography.lineSpacingMultiplier"] = _parse_float_tv(t["lineSpacingMultiplier"], "")
        if "fontAsset" in t:
            out["typography.fontAsset"] = _parse_str_tv(t["fontAsset"])
    s = obj.get("shapes") or {}
    if isinstance(s, dict):
        for k in SUPPORTED_SHAPE_KEYS:
            if k in s:
                out[f"shapes.{k}"] = _parse_float_tv(s[k], "dp")
    e = obj.get("effects") or {}
    if isinstance(e, dict):
        for k in ("glassEnabled", "ambientGlowEnabled"):
            if k in e:
                out[f"effects.{k}"] = _parse_bool_tv(e[k])
        if "glassPreset" in e:
            out["effects.glassPreset"] = _parse_str_tv(e["glassPreset"])
        if "backgroundScrimPercent" in e:
            out["effects.backgroundScrimPercent"] = _parse_int_tv(e["backgroundScrimPercent"])
        if "backgroundAsset" in e:
            out["effects.backgroundAsset"] = _parse_str_tv(e["backgroundAsset"])
    comp = obj.get("components") or {}
    if isinstance(comp, dict):
        for k in SUPPORTED_COMPONENT_STYLE_KEYS:
            if k in comp:
                val = comp[k].lower() if k == "switchWidgetKind" and isinstance(comp[k], str) else comp[k]
                out[f"components.{k}"] = _parse_str_tv(val)
    return out


def _tokens_for_mode(theme_obj: dict[str, Any], is_light: bool) -> dict[str, TokenValue]:
    if is_light and isinstance(theme_obj.get("light"), dict):
        return _decode_token_map(theme_obj["light"])
    return _decode_token_map(theme_obj)


def _rule_matches(when: dict[str, Any], screen: ScreenProfile) -> bool:
    if not isinstance(when, dict):
        return False
    if "shape" in when and when["shape"] != screen.shape:
        return False
    if "maxWidthDp" in when and screen.available_width_dp > float(when["maxWidthDp"]):
        return False
    if "minWidthDp" in when and screen.available_width_dp < float(when["minWidthDp"]):
        return False
    if "minFontScale" in when and screen.font_scale < float(when["minFontScale"]):
        return False
    if "maxApiLevel" in when and screen.api_level > int(when["maxApiLevel"]):
        return False
    if when.get("lowPowerOnly") and not screen.low_power_mode:
        return False
    return True


def _filter_component_mixin(comp_id: str, tokens: dict[str, TokenValue]) -> dict[str, TokenValue]:
    """严格组件混搭隔离（对齐 `ThemeResolver.filterComponentMixinTokens`）。"""
    allowed_keys = {
        "card": ("colors.card", "shapes.cardRadiusDp", "shapes.cardStrokeDp"),
        "button": ("shapes.buttonRadiusDp",),
        "switch": ("components.switchWidgetKind",),
        "video_card": ("components.videoCardStyle", "typography.cardTitleSp"),
    }.get(comp_id, ())
    return {k: v for k, v in tokens.items() if k in allowed_keys}


def _build_setting_bound_tokens(
    theme_obj: dict[str, Any],
    setting_values: dict[str, Any] | None,
) -> dict[str, TokenValue]:
    """将主题专属 `settings[]` 按 `bindTarget` 转化为令牌覆写（对齐 `ThemeSettingsStore.buildBoundTokens`）。"""
    defs = theme_obj.get("settings") or []
    if not isinstance(defs, list) or not defs:
        return {}
    out: dict[str, TokenValue] = {}
    overrides = setting_values or {}
    for item in defs:
        if not isinstance(item, dict):
            continue
        target = str(item.get("bindTarget") or "").strip()
        if not target or target.startswith("global.") or target.startswith("prefs."):
            continue
        sid = item.get("id")
        raw_val = overrides.get(sid, item.get("default"))
        if raw_val is None:
            continue
        sval = str(raw_val)
        if target.startswith("colors.") and target.split(".", 1)[1] in (
            "primary", "secondary", "background", "surface", "card", "textPrimary", "textSecondary", "link"
        ):
            try:
                out[target] = TokenValue.explicit(normalize_hex_color(sval))
            except ValueError:
                pass
        elif target in ("shapes.cardRadiusDp", "shapes.buttonRadiusDp", "shapes.cardStrokeDp"):
            out[target] = _parse_float_tv(sval, "dp")
        elif target in ("typography.pageTitleSp", "typography.cardTitleSp"):
            out[target] = _parse_float_tv(sval, "sp")
        elif target == "typography.lineSpacingMultiplier":
            out[target] = _parse_float_tv(sval, "")
        elif target == "typography.fontAsset":
            out[target] = TokenValue.explicit(sval)
        elif target in ("effects.glassEnabled", "effects.ambientGlowEnabled"):
            out[target] = TokenValue.explicit(True) if sval.lower() == "true" else TokenValue.off()
        elif target == "effects.backgroundAsset":
            out[target] = TokenValue.explicit(sval)
        elif target in ("components.menuStyle", "components.videoCardStyle"):
            out[target] = TokenValue.explicit(sval)
    return out


def compute_safe_layout_plan(
    page_desc: PageDescriptor | None,
    raw_hidden: list[str],
    raw_order: list[str],
    raw_template: str | None,
) -> ResolvedPageLayout:
    """对齐 `DeclarativeLayoutApplier.computeSafeLayoutPlan()` 的纯函数安全过滤。"""
    if page_desc is not None and page_desc.isolated_theme:
        return ResolvedPageLayout()

    protected = set(PERMANENTLY_PROTECTED_COMPONENT_IDS)
    if page_desc is not None:
        protected |= set(page_desc.required_components)

    safe_hidden: list[str] = []
    for cid in raw_hidden:
        c = str(cid).strip()
        if c and c not in protected and c not in safe_hidden:
            safe_hidden.append(c)

    allowed = set(page_desc.allowed_components) if page_desc is not None else None
    safe_order: list[str] = []
    for cid in raw_order:
        c = str(cid).strip()
        if not c or c in safe_order:
            continue
        if allowed is None or not allowed or c in allowed or c in BUILTIN_DECLARATIVE_COMPONENT_VIEW_IDS:
            safe_order.append(c)

    safe_tpl: str | None = None
    if raw_template and str(raw_template).strip():
        t = str(raw_template).strip()
        if page_desc is None or not page_desc.allowed_templates or t in page_desc.allowed_templates:
            safe_tpl = t

    return ResolvedPageLayout(
        layout_template=safe_tpl,
        hidden_components=safe_hidden,
        reordered_components=safe_order,
    )


class ThemeResolver:
    """统一主题 7 层解析器（支持任意第三方主题 + 内置主题组合）。"""

    def __init__(self, extra_themes: dict[str, dict[str, Any]] | None = None) -> None:
        self.themes: dict[str, dict[str, Any]] = build_builtin_themes()
        self.external_ids = set(extra_themes or {})
        if extra_themes:
            self.themes.update(extra_themes)

    def _inheritance_chain(self, theme_id: str) -> list[tuple[str, dict[str, Any]]]:
        rev: list[tuple[str, dict[str, Any]]] = []
        seen: set[str] = set()
        cur_id: str | None = theme_id
        while cur_id and cur_id not in seen:
            entry = self.themes.get(cur_id)
            if entry is None:
                break
            seen.add(cur_id)
            rev.append((cur_id, entry))
            cur_id = entry.get("manifest", {}).get("extends")
        rev.reverse()
        return rev

    def resolve(
        self,
        active_theme_id: str = DEFAULT_SCHEME_ID,
        style_theme_id: str | None = STYLE_M3_ID,
        is_light_mode: bool = False,
        scope: AppearanceScope | None = None,
        page_theme_overrides: dict[str, str] | None = None,
        component_mixins: dict[str, str] | None = None,
        user_overrides: dict[str, Any] | None = None,
        setting_values: dict[str, Any] | None = None,
        screen: ScreenProfile | None = None,
    ) -> ResolvedAppearance:
        req_scope = scope or AppearanceScope.global_scope()
        req_screen = screen or ScreenProfile()
        page_overrides_map = page_theme_overrides or {}
        mixins_map = component_mixins or {}

        page_id = req_scope.page_id
        page_desc = HOST_PAGES.get(page_id) if page_id else None

        effective_light = False if (page_desc and page_desc.force_dark) else is_light_mode
        degraded_reasons: list[str] = []
        if page_desc and page_desc.force_dark and is_light_mode:
            degraded_reasons.append(f"HOST_GUARD: 页面 {page_desc.page_id} 强制恒暗")

        if page_desc and page_desc.isolated_theme:
            resolved_theme_id = DEFAULT_SCHEME_ID
            degraded_reasons.append(f"HOST_GUARD: 页面 {page_desc.page_id} 伪装隔离，强制回落内置默认")
        elif page_id and page_id in page_overrides_map:
            resolved_theme_id = page_overrides_map[page_id]
        else:
            resolved_theme_id = active_theme_id

        if resolved_theme_id not in self.themes:
            degraded_reasons.append(f"主题 {resolved_theme_id} 未找到，回落内置默认")
            resolved_theme_id = DEFAULT_SCHEME_ID

        active_entry = self.themes[resolved_theme_id]
        active_theme_obj = active_entry["theme"]
        chain = self._inheritance_chain(resolved_theme_id)

        # (layer, scope_key, source_id, token_map)
        layers: list[tuple[ResolutionLayer, str, str, dict[str, TokenValue]]] = []

        # L1: HOST_DEFAULT
        default_palette = get_host_default_palette(effective_light)
        host_defaults: dict[str, TokenValue] = {
            **{f"colors.{k}": TokenValue.explicit(v) for k, v in default_palette.items()},
            "typography.pageTitleSp": TokenValue.explicit(14.0),
            "typography.cardTitleSp": TokenValue.explicit(13.0),
            "typography.bodySp": TokenValue.explicit(13.0),
            "typography.captionSp": TokenValue.explicit(11.0),
            "typography.lineSpacingMultiplier": TokenValue.explicit(1.0),
            "typography.fontAsset": TokenValue.explicit(""),
            "shapes.cardRadiusDp": TokenValue.explicit(6.0),
            "shapes.buttonRadiusDp": TokenValue.explicit(6.0),
            "shapes.dialogRadiusDp": TokenValue.explicit(6.0),
            "shapes.cardStrokeDp": TokenValue.zero(),
            "effects.glassEnabled": TokenValue.off(),
            "effects.glassPreset": TokenValue.explicit("balanced"),
            "effects.ambientGlowEnabled": TokenValue.off(),
            "effects.backgroundScrimPercent": TokenValue.explicit(0),
            "effects.backgroundAsset": TokenValue.explicit(""),
            "components.switchWidgetKind": TokenValue.explicit("m3_material_switch"),
            "components.menuStyle": TokenValue.explicit("icon"),
            "components.videoCardStyle": TokenValue.explicit("default"),
        }
        layers.append((ResolutionLayer.HOST_DEFAULT, "global", "host.default", host_defaults))

        # L2: PARENT_THEME（根 -> 直接父级）
        for anc_id, anc_entry in chain[:-1]:
            layers.append(
                (
                    ResolutionLayer.PARENT_THEME,
                    "global",
                    anc_id,
                    _tokens_for_mode(anc_entry["theme"], effective_light),
                )
            )

        # 可选风格叠加（位于当前主题下层）
        if (
            not (page_desc and page_desc.isolated_theme)
            and style_theme_id
            and style_theme_id != resolved_theme_id
            and style_theme_id in self.themes
        ):
            layers.append(
                (
                    ResolutionLayer.CURRENT_THEME,
                    "global",
                    style_theme_id,
                    _tokens_for_mode(self.themes[style_theme_id]["theme"], effective_light),
                )
            )

        # L3: CURRENT_THEME（全局 + 匹配当前作用域的 pages 覆盖 + 主题专属设置 bindTarget）
        cur_scope_key = f"page:{page_id}" if (page_id and page_id in page_overrides_map) else "global"
        layers.append(
            (
                ResolutionLayer.CURRENT_THEME,
                cur_scope_key,
                resolved_theme_id,
                _tokens_for_mode(active_theme_obj, effective_light),
            )
        )

        matching_page_overrides: list[tuple[AppearanceScope, dict[str, Any]]] = []
        pages_obj = active_theme_obj.get("pages") or {}
        if isinstance(pages_obj, dict) and not (page_desc and page_desc.isolated_theme):
            for pid, p_def in pages_obj.items():
                if not isinstance(p_def, dict):
                    continue
                if p_def.get("component") and p_def.get("region"):
                    ov_scope = AppearanceScope.component(pid, p_def["region"], p_def["component"])
                elif p_def.get("region"):
                    ov_scope = AppearanceScope.region(pid, p_def["region"])
                else:
                    ov_scope = AppearanceScope.page(pid)
                if ov_scope.matches(req_scope):
                    matching_page_overrides.append((ov_scope, p_def))
            matching_page_overrides.sort(key=lambda pair: pair[0].specificity)
            for ov_scope, p_def in matching_page_overrides:
                layers.append(
                    (
                        ResolutionLayer.CURRENT_THEME,
                        ov_scope.stable_key,
                        f"{resolved_theme_id}#{ov_scope.stable_key}",
                        _decode_token_map(p_def),
                    )
                )

        bound_setting_tokens = _build_setting_bound_tokens(active_theme_obj, setting_values)
        if bound_setting_tokens and not (page_desc and page_desc.isolated_theme):
            layers.append(
                (
                    ResolutionLayer.CURRENT_THEME,
                    req_scope.stable_key,
                    f"theme_settings:{resolved_theme_id}",
                    bound_setting_tokens,
                )
            )

        # L4: COMPONENT_MIXIN
        if not (page_desc and page_desc.isolated_theme):
            for comp_id, mixin_tid in mixins_map.items():
                mixin_entry = self.themes.get(mixin_tid)
                if mixin_entry is None:
                    continue
                scoped = _filter_component_mixin(comp_id, _tokens_for_mode(mixin_entry["theme"], effective_light))
                layers.append(
                    (
                        ResolutionLayer.COMPONENT_MIXIN,
                        "global",
                        f"mixin:{comp_id}@{mixin_tid}",
                        scoped,
                    )
                )

        # L5: SCREEN_RULE（按继承链从父到子、按声明顺序匹配）
        for anc_id, anc_entry in chain:
            for idx, rule in enumerate(anc_entry["theme"].get("rules") or []):
                if isinstance(rule, dict) and _rule_matches(rule.get("when") or {}, req_screen):
                    rid = rule.get("id", f"rule_{idx}")
                    layers.append(
                        (
                            ResolutionLayer.SCREEN_RULE,
                            "global",
                            f"{anc_id}#rule:{rid}",
                            _decode_token_map(rule.get("apply")),
                        )
                    )

        # L6: USER_OVERRIDE
        if user_overrides and not (page_desc and page_desc.isolated_theme):
            layers.append(
                (
                    ResolutionLayer.USER_OVERRIDE,
                    req_scope.stable_key,
                    "user.override",
                    _decode_token_map(user_overrides),
                )
            )

        # L7: HOST_GUARD（低功耗 / 低端 / API < 21 静态降级）
        pref = next((a["theme"]["watchComfort"] for _, a in reversed(chain)
                     if isinstance(a["theme"].get("watchComfort"), dict)), None)
        external = (resolved_theme_id in self.external_ids or style_theme_id in self.external_ids
                    or any(t in self.external_ids for t in (component_mixins or {}).values()))
        usable = not (page_desc and page_desc.isolated_theme) and (pref is not None or external)
        pref = pref or {}
        high = bool(usable and (pref.get("highContrast") or req_screen.high_contrast))
        large = bool(usable and req_screen.font_scale >= 1.3)
        touch = bool(usable and req_screen.touch_exploration)
        static = bool(usable and (pref.get("reduceMotion") or req_screen.reduced_motion
                                  or req_screen.should_degrade_effects or req_screen.low_battery))
        n = pref.get("roundInsetDp", 0)
        inset = (min(int(max(0, min(24, n)) * req_screen.effective_density + 0.5),
                     min(req_screen.available_width_px, req_screen.available_height_px) // 8)
                 if usable and req_screen.shape == "round" and req_screen.round_adapt_enabled
                 and type(n) in (int, float) and 0 <= n <= 24 else 0)
        native = high or (large and req_screen.font_scale >= 1.6) or touch
        if native:
            degraded_reasons.append("HOST_GUARD: 可读性优先，使用原生布局与操作入口")
            layers.append((ResolutionLayer.HOST_GUARD, "global", "host.guard.type",
                           {"typography.fontAsset": TokenValue.explicit("")}))
        if high:
            bg, fg = ("#FFFFFFFF", "#FF000000") if effective_light else ("#FF000000", "#FFFFFFFF")
            surface_keys = {"background", "card", "surface", "surfaceContainerHigh", "surfaceContainerHighest", "onPrimary"}
            c = {f"colors.{key}": TokenValue.explicit(bg if key in surface_keys else fg)
                 for key in SUPPORTED_COLOR_KEYS}
            c["effects.backgroundAsset"] = TokenValue.explicit("")
            layers.append((ResolutionLayer.HOST_GUARD, "global", "host.guard.contrast", c))
        if req_screen.should_degrade_effects or static or high:
            degraded_reasons.append("HOST_GUARD: 低性能/低功耗设备静态回退，关闭玻璃与氛围光")
            layers.append(
                (
                    ResolutionLayer.HOST_GUARD,
                    "global",
                    "host.guard.low_power",
                    {
                        "effects.glassEnabled": TokenValue.off(),
                        "effects.ambientGlowEnabled": TokenValue.off(),
                    },
                )
            )

        # 逐令牌合并溯源
        def _resolve_key(key: str, fallback: Any, zero_val: Any, off_val: Any = None) -> TracedValue:
            current = fallback
            winner = OriginTraceEntry(
                layer=ResolutionLayer.HOST_DEFAULT.value,
                scope="global",
                source_id="host.fallback",
                raw_kind=TokenKind.EXPLICIT.value,
                raw_value=fallback,
                accepted=True,
                note="宿主兜底默认值",
            )
            trace: list[OriginTraceEntry] = []
            for layer, sc_key, src_id, tmap in layers:
                tv = tmap.get(key)
                if tv is None or tv.kind == TokenKind.UNSPECIFIED:
                    continue
                if tv.kind == TokenKind.INHERIT:
                    trace.append(OriginTraceEntry(layer.value, sc_key, src_id, tv.kind.value, "@inherit", False, "显式继承上层值"))
                elif tv.kind == TokenKind.FOLLOW_THEME:
                    trace.append(OriginTraceEntry(layer.value, sc_key, src_id, tv.kind.value, "@follow", False, "跟随当前基础主题"))
                elif tv.kind == TokenKind.RESET_TO_DEFAULT:
                    trace.append(OriginTraceEntry(layer.value, sc_key, src_id, tv.kind.value, "@reset", False, "用户重置为默认，保留下层生效值"))
                elif tv.kind == TokenKind.EXPLICIT_OFF:
                    if off_val is not None:
                        current = off_val
                        entry = OriginTraceEntry(layer.value, sc_key, src_id, tv.kind.value, "@off", True, "显式关闭")
                        winner = entry
                        trace.append(entry)
                elif tv.kind == TokenKind.EXPLICIT_ZERO:
                    current = zero_val
                    entry = OriginTraceEntry(layer.value, sc_key, src_id, tv.kind.value, zero_val, True, "显式零值")
                    winner = entry
                    trace.append(entry)
                elif tv.kind == TokenKind.EXPLICIT:
                    current = tv.value
                    entry = OriginTraceEntry(layer.value, sc_key, src_id, tv.kind.value, tv.value, True, f"显式覆盖为 {tv.value}")
                    winner = entry
                    trace.append(entry)
            return TracedValue(value=current, winner=winner, trace=trace)

        colors_res = {
            k: _resolve_key(f"colors.{k}", default_palette[k], "#00000000") for k in SUPPORTED_COLOR_KEYS
        }
        typography_res = {
            "pageTitleSp": _resolve_key("typography.pageTitleSp", 14.0, 0.0),
            "cardTitleSp": _resolve_key("typography.cardTitleSp", 13.0, 0.0),
            "bodySp": _resolve_key("typography.bodySp", 13.0, 0.0),
            "captionSp": _resolve_key("typography.captionSp", 11.0, 0.0),
            "lineSpacingMultiplier": _resolve_key("typography.lineSpacingMultiplier", 1.0, 0.0),
            "fontAsset": _resolve_key("typography.fontAsset", "", ""),
        }
        shapes_res = {
            "cardRadiusDp": _resolve_key("shapes.cardRadiusDp", 6.0, 0.0),
            "buttonRadiusDp": _resolve_key("shapes.buttonRadiusDp", 6.0, 0.0),
            "dialogRadiusDp": _resolve_key("shapes.dialogRadiusDp", 6.0, 0.0),
            "cardStrokeDp": _resolve_key("shapes.cardStrokeDp", 0.0, 0.0),
        }
        effects_res = {
            "glassEnabled": _resolve_key("effects.glassEnabled", False, False, off_val=False),
            "glassPreset": _resolve_key("effects.glassPreset", "balanced", ""),
            "ambientGlowEnabled": _resolve_key("effects.ambientGlowEnabled", False, False, off_val=False),
            "backgroundScrimPercent": _resolve_key("effects.backgroundScrimPercent", 0, 0),
            "backgroundAsset": _resolve_key("effects.backgroundAsset", "", ""),
        }
        components_res = {
            "switchWidgetKind": _resolve_key("components.switchWidgetKind", "m3_material_switch", "m3_material_switch"),
            "menuStyle": _resolve_key("components.menuStyle", "icon", ""),
            "videoCardStyle": _resolve_key("components.videoCardStyle", "default", ""),
        }

        merged_icons: dict[str, str] = {}
        resolved_layout = ResolvedPageLayout()
        if not (page_desc and page_desc.isolated_theme):
            for _, anc_entry in chain:
                icons = anc_entry["theme"].get("icons")
                if isinstance(icons, dict):
                    merged_icons.update(icons)
            tpl: str | None = None
            hidden: list[str] = []
            order: list[str] = []
            for _, p_def in matching_page_overrides:
                if p_def.get("template"):
                    tpl = str(p_def["template"])
                for h in p_def.get("hiddenComponents") or []:
                    if h not in hidden:
                        hidden.append(str(h))
                if p_def.get("reorderedComponents"):
                    order = [str(x) for x in p_def["reorderedComponents"]]
            resolved_layout = compute_safe_layout_plan(page_desc, hidden, order, tpl)

        return ResolvedAppearance(
            theme_id=resolved_theme_id,
            scope=req_scope.stable_key,
            is_light_mode=effective_light,
            screen=req_screen,
            colors=colors_res,
            typography=typography_res,
            shapes=shapes_res,
            effects=effects_res,
            components=components_res,
            icon_overrides={} if native else merged_icons,
            page_layout=ResolvedPageLayout() if native else resolved_layout,
            watch_comfort={"minRoundInsetPx": inset, "nativeLayout": native, "highContrast": high,
                           "largeText": large, "touchExploration": touch, "staticEffects": static},
            degraded_reasons=degraded_reasons,
        )
