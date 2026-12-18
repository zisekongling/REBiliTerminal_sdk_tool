"""核心令牌语义模型、作用域、屏幕配置与 WCAG 对比度工具。

严格复刻宿主 `TokenValue.kt` 与 `ScreenProfile.kt` 的语义定义：
- 6 种显式值语义（Unspecified / Inherit / FollowTheme / ExplicitOff / ExplicitZero / Explicit）+ ResetToDefault
- 5 级外观作用域（Global / Module / Page / Region / Component）
- 7 层合并优先级（HOST_DEFAULT → HOST_GUARD）
- 严禁根据物理 PPI 推导逻辑 densityDpi
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import math
from typing import Any


class TokenKind(str, Enum):
    UNSPECIFIED = "unspecified"
    INHERIT = "inherit"
    FOLLOW_THEME = "follow_theme"
    EXPLICIT_OFF = "explicit_off"
    EXPLICIT_ZERO = "explicit_zero"
    RESET_TO_DEFAULT = "reset_to_default"
    EXPLICIT = "explicit"


@dataclass(frozen=True)
class TokenValue:
    kind: TokenKind
    value: Any = None

    @staticmethod
    def unspecified() -> "TokenValue":
        return TokenValue(TokenKind.UNSPECIFIED)

    @staticmethod
    def inherit() -> "TokenValue":
        return TokenValue(TokenKind.INHERIT)

    @staticmethod
    def follow() -> "TokenValue":
        return TokenValue(TokenKind.FOLLOW_THEME)

    @staticmethod
    def off() -> "TokenValue":
        return TokenValue(TokenKind.EXPLICIT_OFF)

    @staticmethod
    def zero() -> "TokenValue":
        return TokenValue(TokenKind.EXPLICIT_ZERO)

    @staticmethod
    def reset() -> "TokenValue":
        return TokenValue(TokenKind.RESET_TO_DEFAULT)

    @staticmethod
    def explicit(val: Any) -> "TokenValue":
        return TokenValue(TokenKind.EXPLICIT, val)

    @property
    def is_specified(self) -> bool:
        return self.kind != TokenKind.UNSPECIFIED

    def to_dict(self) -> dict[str, Any]:
        return {"kind": self.kind.value, "value": self.value}


class ResolutionLayer(str, Enum):
    HOST_DEFAULT = "HOST_DEFAULT"
    PARENT_THEME = "PARENT_THEME"
    CURRENT_THEME = "CURRENT_THEME"
    COMPONENT_MIXIN = "COMPONENT_MIXIN"
    SCREEN_RULE = "SCREEN_RULE"
    USER_OVERRIDE = "USER_OVERRIDE"
    HOST_GUARD = "HOST_GUARD"


@dataclass(frozen=True)
class AppearanceScope:
    level: str  # global | module | page | region | component
    module_id: str | None = None
    page_id: str | None = None
    region_id: str | None = None
    component_id: str | None = None

    @property
    def specificity(self) -> int:
        return {"global": 0, "module": 1, "page": 2, "region": 3, "component": 4}[self.level]

    @property
    def stable_key(self) -> str:
        if self.level == "global":
            return "global"
        if self.level == "module":
            return f"module:{self.module_id}"
        if self.level == "page":
            return f"page:{self.page_id}"
        if self.level == "region":
            return f"region:{self.page_id}/{self.region_id}"
        return f"component:{self.page_id}/{self.region_id}/{self.component_id}"

    def matches(self, target: "AppearanceScope") -> bool:
        if self.level == "global":
            return True
        if self.level == "module":
            return target.level == "module" and target.module_id == self.module_id
        if self.level == "page":
            return target.level in ("page", "region", "component") and target.page_id == self.page_id
        if self.level == "region":
            return (
                target.level in ("region", "component")
                and target.page_id == self.page_id
                and target.region_id == self.region_id
            )
        return (
            target.level == "component"
            and target.page_id == self.page_id
            and target.region_id == self.region_id
            and target.component_id == self.component_id
        )

    @staticmethod
    def global_scope() -> "AppearanceScope":
        return AppearanceScope(level="global")

    @staticmethod
    def page(page_id: str) -> "AppearanceScope":
        return AppearanceScope(level="page", page_id=page_id)

    @staticmethod
    def region(page_id: str, region_id: str) -> "AppearanceScope":
        return AppearanceScope(level="region", page_id=page_id, region_id=region_id)

    @staticmethod
    def component(page_id: str, region_id: str, component_id: str) -> "AppearanceScope":
        return AppearanceScope(
            level="component",
            page_id=page_id,
            region_id=region_id,
            component_id=component_id,
        )


@dataclass(frozen=True)
class OriginTraceEntry:
    layer: str
    scope: str
    source_id: str
    raw_kind: str
    raw_value: Any
    accepted: bool
    note: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "layer": self.layer,
            "scope": self.scope,
            "sourceId": self.source_id,
            "rawKind": self.raw_kind,
            "rawValue": self.raw_value,
            "accepted": self.accepted,
            "note": self.note,
        }


@dataclass(frozen=True)
class TracedValue:
    value: Any
    winner: OriginTraceEntry
    trace: list[OriginTraceEntry] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "value": self.value,
            "winner": self.winner.to_dict(),
            "trace": [t.to_dict() for t in self.trace],
        }


@dataclass(frozen=True)
class ScreenProfile:
    """不可变手表屏幕与设备配置（对齐 `ScreenProfile.kt`）。"""

    shape: str = "round"  # round | square | rect
    available_width_px: int = 466
    available_height_px: int = 466
    system_density_dpi: int = 320
    custom_density_dpi: int | None = None
    font_scale: float = 1.0
    safe_insets_px: tuple[int, int, int, int] = (0, 0, 0, 0)  # left, top, right, bottom
    api_level: int = 34
    performance_tier: str = "standard"  # low | standard | high
    low_power_mode: bool = False
    reduced_motion: bool = False
    high_contrast: bool = False
    touch_exploration: bool = False
    low_battery: bool = False
    round_adapt_enabled: bool = True

    @property
    def effective_density_dpi(self) -> int:
        if self.custom_density_dpi is not None and self.custom_density_dpi >= 72:
            return self.custom_density_dpi
        return max(self.system_density_dpi, 120)

    @property
    def effective_density(self) -> float:
        return self.effective_density_dpi / 160.0

    @property
    def available_width_dp(self) -> float:
        l, _, r, _ = self.safe_insets_px
        return max(self.available_width_px - l - r, 0) / self.effective_density

    @property
    def available_height_dp(self) -> float:
        _, t, _, b = self.safe_insets_px
        return max(self.available_height_px - t - b, 0) / self.effective_density

    @property
    def shortest_side_dp(self) -> float:
        return min(self.available_width_dp, self.available_height_dp)

    @property
    def is_compact_watch(self) -> bool:
        return self.shortest_side_dp < 200.0

    @property
    def should_degrade_effects(self) -> bool:
        return self.low_power_mode or self.performance_tier == "low" or self.api_level < 21

    def to_dict(self) -> dict[str, Any]:
        return {
            "shape": self.shape,
            "availableWidthPx": self.available_width_px,
            "availableHeightPx": self.available_height_px,
            "effectiveDensityDpi": self.effective_density_dpi,
            "availableWidthDp": round(self.available_width_dp, 1),
            "availableHeightDp": round(self.available_height_dp, 1),
            "fontScale": self.font_scale,
            "apiLevel": self.api_level,
            "performanceTier": self.performance_tier,
            "lowPowerMode": self.low_power_mode,
            "lowBattery": self.low_battery,
            "reducedMotion": self.reduced_motion,
            "highContrast": self.high_contrast,
            "touchExploration": self.touch_exploration,
            "roundAdaptEnabled": self.round_adapt_enabled,
            "isCompactWatch": self.is_compact_watch,
            "shouldDegradeEffects": self.should_degrade_effects,
        }


# 典型手表屏幕预设（源自 RE:哔哩终端匿名机型样本与官方 AVD 基线）
SCREEN_PRESETS: dict[str, ScreenProfile] = {
    "round_466": ScreenProfile("round", 466, 466, 320),
    "round_large_text": ScreenProfile(font_scale=1.3),
    "round_extra_large_text": ScreenProfile(font_scale=1.6),
    "round_high_contrast": ScreenProfile(high_contrast=True),
    "round_reader": ScreenProfile(touch_exploration=True),
    "round_reduced_motion": ScreenProfile(reduced_motion=True),
    "round_low_battery": ScreenProfile(low_battery=True),
    "round_396": ScreenProfile("round", 396, 396, 320),
    "rect_378x496": ScreenProfile("rect", 378, 496, 320),
    "rect_372x430": ScreenProfile("rect", 372, 430, 320),
    "square_320": ScreenProfile("square", 320, 320, 280),
    "compact_round_low_power": ScreenProfile(
        "round", 360, 360, 320, font_scale=1.3, api_level=21, performance_tier="low", low_power_mode=True
    ),
}


def parse_hex_color(raw: str) -> tuple[int, int, int, int]:
    """解析 `#RRGGBB` 或 `#AARRGGBB` 为 `(a, r, g, b)`（0..255）。"""
    clean = raw.strip().lstrip("#")
    if len(clean) == 6:
        val = int(clean, 16)
        return (255, (val >> 16) & 0xFF, (val >> 8) & 0xFF, val & 0xFF)
    if len(clean) == 8:
        val = int(clean, 16)
        return ((val >> 24) & 0xFF, (val >> 16) & 0xFF, (val >> 8) & 0xFF, val & 0xFF)
    raise ValueError(f"非法颜色格式: {raw!r}")


def normalize_hex_color(raw: str) -> str:
    """将合法 `#RRGGBB` 或 `#AARRGGBB` 规范化为 `#AARRGGBB` 大写格式。"""
    a, r, g, b = parse_hex_color(raw)
    return f"#{a:02X}{r:02X}{g:02X}{b:02X}"


def hex_to_css_rgba(raw: str) -> str:
    """将 `#AARRGGBB` / `#RRGGBB` 转为 CSS `rgba(r, g, b, a)`。"""
    a, r, g, b = parse_hex_color(raw)
    if a == 255:
        return f"#{r:02X}{g:02X}{b:02X}"
    return f"rgba({r}, {g}, {b}, {a / 255.0:.3f})"


def composite_over(fg_hex: str, bg_hex: str) -> tuple[int, int, int]:
    """将可能带 Alpha 的前景色合成到不透明背景色上，返回 `(r, g, b)`。"""
    fa, fr, fg, fb = parse_hex_color(fg_hex)
    _, br, bg, bb = parse_hex_color(bg_hex)
    alpha = fa / 255.0
    r = round(fr * alpha + br * (1.0 - alpha))
    g = round(fg * alpha + bg * (1.0 - alpha))
    b = round(fb * alpha + bb * (1.0 - alpha))
    return (r, g, b)


def _relative_luminance(r: int, g: int, b: int) -> float:
    def _lin(ch: int) -> float:
        s = ch / 255.0
        return s / 12.92 if s <= 0.03928 else math.pow((s + 0.055) / 1.055, 2.4)

    return 0.2126 * _lin(r) + 0.7152 * _lin(g) + 0.0722 * _lin(b)


def contrast_ratio(fg_hex: str, bg_hex: str) -> float:
    """计算 WCAG 2.1 对比度（范围 1.0..21.0）。"""
    fr, fg, fb = composite_over(fg_hex, bg_hex)
    _, br, bg, bb = parse_hex_color(bg_hex)
    l1 = _relative_luminance(fr, fg, fb)
    l2 = _relative_luminance(br, bg, bb)
    lighter = max(l1, l2)
    darker = min(l1, l2)
    return round((lighter + 0.05) / (darker + 0.05), 2)


def auto_contrast_on_color(bg_hex: str) -> str:
    """对齐 `ComponentRenderer.contrastOnColor()` 的自动高对比前景色计算。"""
    _, r, g, b = parse_hex_color(bg_hex)
    luma = 0.299 * r + 0.587 * g + 0.114 * b
    return "#FF1B1B1F" if luma > 165.0 else "#FFFFFFFF"
