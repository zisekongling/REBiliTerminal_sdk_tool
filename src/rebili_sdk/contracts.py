"""RE:哔哩终端宿主契约单一真源（严格对齐 `appearance_system_refactoring` 分支源码）。

所有字段与约束均源自宿主 Kotlin 实现：
- `HostExtensionContracts.kt`（16 个页面、6 个组件、8 个操作、2 个 ExtensionSlot）
- `ThemeValidator.kt`（安全上限、禁用扩展名、敏感特征、宿主能力）
- `ThemeSettingsStore.kt`（8 种设置类型与 20 个 bindTarget 白名单）
- `ThemeAssetManager.kt`（字体/背景/图标目录、扩展名、大小与魔数约束）
- `DeclarativeLayoutApplier.kt`（永久受保护组件 ID 与组件映射）
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import re
from typing import Any

SUPPORTED_SCHEMA_VERSION = 1
MAX_INHERITANCE_DEPTH = 8
MAX_ZIP_ENTRIES = 256
MAX_SINGLE_FILE_BYTES = 4 * 1024 * 1024
MAX_TOTAL_UNCOMPRESSED_BYTES = 16 * 1024 * 1024
MAX_COMPRESSION_RATIO = 50.0
MAX_JSON_DEPTH = 16
MAX_IMAGE_PIXEL_EDGE = 2048
MAX_SVG_BYTES = 128 * 1024

# 资产解包安全上限（对齐 ThemeAssetManager.kt）
ASSET_LIMITS_BYTES: dict[str, int] = {
    "assets/fonts/": 8 * 1024 * 1024,
    "assets/backgrounds/": 4 * 1024 * 1024,
    "assets/icons/": 512 * 1024,
}

ASSET_ALLOWED_EXTENSIONS: dict[str, tuple[str, ...]] = {
    "assets/fonts/": (".ttf", ".otf", ".ttc"),
    "assets/backgrounds/": (".png", ".jpg", ".jpeg", ".webp"),
    "assets/icons/": (".png", ".webp", ".svg"),
}

FORBIDDEN_EXTENSIONS: frozenset[str] = frozenset({
    ".dex", ".apk", ".so", ".jar", ".class", ".js", ".mjs", ".cjs",
    ".lua", ".sh", ".bat", ".cmd", ".ps1", ".py", ".exe", ".dll", ".dylib",
})

SENSITIVE_TOKENS: tuple[str, ...] = (
    "SESSDATA",
    "bili_jct",
    "DedeUserID",
    "/storage/emulated/",
    "/data/user/",
    "C:\\Users\\",
)

ID_REGEX = re.compile(r"^[a-z0-9]+(\.[a-z0-9_-]+)+$")
SETTING_ID_REGEX = re.compile(r"^[a-zA-Z0-9_.-]+$")
COLOR_HEX_REGEX = re.compile(r"^#([0-9a-fA-F]{6}|[0-9a-fA-F]{8})$")
SPECIAL_SEMANTICS: frozenset[str] = frozenset({"@inherit", "@follow", "@off", "@reset"})

ALLOWED_SCOPES: tuple[str, ...] = ("global", "module", "page", "region", "component")
ALLOWED_SETTING_TYPES: tuple[str, ...] = (
    "switch",
    "single_choice",
    "slider",
    "number",
    "color",
    "image",
    "font",
    "section",
)
ALLOWED_SCREEN_SHAPES: tuple[str, ...] = ("round", "square", "rect")
ALLOWED_GLASS_PRESETS: tuple[str, ...] = ("balanced", "steady", "crystal")
ALLOWED_SWITCH_WIDGET_KINDS: tuple[str, ...] = ("m3_material_switch", "classic_switch_material")
ALLOWED_MENU_STYLES: tuple[str, ...] = ("icon", "text")
ALLOWED_VIDEO_CARD_STYLES: tuple[str, ...] = ("default", "compact", "cover_top")

KNOWN_HOST_CAPABILITIES: tuple[str, ...] = (
    "colors.semantic",
    "typography.scale",
    "shapes.radius",
    "shapes.stroke",
    "effects.glass",
    "effects.ambient_glow",
    "effects.background_scrim",
    "layout.template",
    "layout.dsl_v2",
    "player.hud_v1",
    "menu.surface_v1",
    "notice.presentation_v1",
    "notice.shake_dismiss_v1",
    "dialog.presentation_v1",
    "message.composer_v1",
    "motion.transition",
    "settings.declarative",
    "scope.page",
    "scope.component",
)

# ThemePackageCodec 实际解析/持久化的令牌白名单
SUPPORTED_COLOR_KEYS: tuple[str, ...] = (
    "primary",
    "primaryDark",
    "primaryLight",
    "secondary",
    "surface",
    "card",
    "background",
    "textPrimary",
    "textSecondary",
    "onPrimary",
    "onSurface",
    "error",
    "link",
)

# Schema 规范中声明的扩展色键（保留兼容警告提示）
EXTENDED_SCHEMA_COLOR_KEYS: tuple[str, ...] = (
    "surfaceContainerHigh",
    "surfaceContainerHighest",
    "textTertiary",
    "warning",
    "success",
    "outlineVariant",
)

SUPPORTED_TYPOGRAPHY_KEYS: tuple[str, ...] = (
    "pageTitleSp",
    "cardTitleSp",
    "bodySp",
    "captionSp",
    "lineSpacingMultiplier",
    "fontAsset",
)

SUPPORTED_SHAPE_KEYS: tuple[str, ...] = (
    "cardRadiusDp",
    "buttonRadiusDp",
    "dialogRadiusDp",
    "cardStrokeDp",
)

SUPPORTED_EFFECT_KEYS: tuple[str, ...] = (
    "glassEnabled",
    "glassPreset",
    "ambientGlowEnabled",
    "backgroundScrimPercent",
    "backgroundAsset",
)

SUPPORTED_COMPONENT_STYLE_KEYS: tuple[str, ...] = (
    "switchWidgetKind",
    "menuStyle",
    "videoCardStyle",
)

# ThemeSettingsStore.buildBoundTokens() 实际生效的 20 个绑定目标白名单
SUPPORTED_SETTING_BIND_TARGETS: tuple[str, ...] = (
    "colors.primary",
    "colors.secondary",
    "colors.background",
    "colors.surface",
    "colors.card",
    "colors.textPrimary",
    "colors.textSecondary",
    "colors.link",
    "shapes.cardRadiusDp",
    "shapes.buttonRadiusDp",
    "shapes.cardStrokeDp",
    "typography.pageTitleSp",
    "typography.cardTitleSp",
    "typography.lineSpacingMultiplier",
    "typography.fontAsset",
    "effects.glassEnabled",
    "effects.ambientGlowEnabled",
    "effects.backgroundAsset",
    "components.menuStyle",
    "components.videoCardStyle",
)

# DeclarativeLayoutApplier 永久保护的组件 ID（任何主题都不可隐藏）
PERMANENTLY_PROTECTED_COMPONENT_IDS: frozenset[str] = frozenset({
    "topbar_back",
    "topbar_title",
    "action_play_pause",
    "back_button",
})

# 宿主内置直接映射到 View ID 的语义组件（其余可通过 tag = "theme_comp:<id>" 扩展）
BUILTIN_DECLARATIVE_COMPONENT_VIEW_IDS: dict[str, str] = {
    "topbar_clock": "R.id.timeText",
    "bottom_bar": "R.id.multiEntryBar",
}


@dataclass(frozen=True)
class PageDescriptor:
    page_id: str
    module_id: str
    display_name: str
    force_dark: bool = False
    isolated_theme: bool = False
    allowed_regions: tuple[str, ...] = ()
    allowed_components: tuple[str, ...] = ()
    required_components: tuple[str, ...] = ("topbar_back",)
    allowed_templates: tuple[str, ...] = ("default",)


@dataclass(frozen=True)
class ComponentDescriptor:
    component_id: str
    display_name: str
    supported_states: tuple[str, ...] = ("default", "pressed", "disabled")
    styleable_properties: tuple[str, ...] = ()
    mixin_supported: bool = False


@dataclass(frozen=True)
class ActionDescriptor:
    action_id: str
    owner_page_id: str
    required_on_owner: bool = False


@dataclass(frozen=True)
class ExtensionSlotDescriptor:
    slot_id: str
    page_id: str
    region_id: str
    accepted_component_ids: tuple[str, ...]
    required_action_ids: tuple[str, ...] = ()
    fallback_template: str = "default"


HOST_PAGES: dict[str, PageDescriptor] = {
    p.page_id: p
    for p in (
        PageDescriptor(
            page_id="home.recommend",
            module_id="home",
            display_name="首页推荐",
            allowed_regions=("topbar", "list"),
            allowed_components=("video_card", "topbar_title", "topbar_clock"),
            required_components=("topbar_back",),
            allowed_templates=("default", "compact", "grid"),
        ),
        PageDescriptor(
            page_id="video.detail",
            module_id="video",
            display_name="视频详情",
            allowed_regions=("topbar", "header", "actions", "tabs", "comments"),
            allowed_components=("video_header", "action_bar", "segmented_bar", "reply_card"),
            required_components=("topbar_back", "action_play"),
            allowed_templates=("default", "compact"),
        ),
        PageDescriptor(
            page_id="downloads.list",
            module_id="local",
            display_name="离线缓存列表",
            allowed_regions=("topbar", "list", "bottom_bar"),
            allowed_components=("topbar_title", "download_card", "action_bar"),
            required_components=("topbar_back",),
            allowed_templates=("default", "compact"),
        ),
        PageDescriptor(
            page_id="settings.appearance",
            module_id="settings",
            display_name="外观设置",
            allowed_regions=("topbar", "list"),
            allowed_components=("topbar_title", "setting_switch", "setting_choice", "setting_card"),
            required_components=("topbar_back",),
            allowed_templates=("default",),
        ),
        PageDescriptor(
            page_id="menu.main",
            module_id="navigation",
            display_name="主菜单",
            allowed_regions=("topbar", "list"),
            allowed_components=("topbar_title", "button"),
            required_components=("topbar_back",),
            allowed_templates=("default", "compact"),
        ),
        PageDescriptor(
            page_id="user.history",
            module_id="user",
            display_name="历史记录",
            allowed_regions=("topbar", "list", "bottom_bar"),
            allowed_components=("topbar_title", "video_card", "action_bar"),
            required_components=("topbar_back",),
            allowed_templates=("default", "compact"),
        ),
        PageDescriptor(
            page_id="favorite.videos",
            module_id="user",
            display_name="收藏夹视频",
            allowed_regions=("topbar", "list", "bottom_bar"),
            allowed_components=("topbar_title", "video_card", "segmented_bar", "action_bar"),
            required_components=("topbar_back",),
            allowed_templates=("default", "compact"),
        ),
        PageDescriptor(
            page_id="message.center",
            module_id="message",
            display_name="消息中心",
            allowed_regions=("topbar", "list"),
            allowed_components=("topbar_title", "card", "user_row"),
            required_components=("topbar_back",),
            allowed_templates=("default",),
        ),
        PageDescriptor(
            page_id="search.main",
            module_id="search",
            display_name="搜索主页",
            allowed_regions=("topbar", "search_bar", "tabs", "list"),
            allowed_components=("topbar_title", "video_card", "segmented_bar", "button"),
            required_components=("topbar_back",),
            allowed_templates=("default", "compact"),
        ),
        PageDescriptor(
            page_id="dynamic.feed",
            module_id="dynamic",
            display_name="动态列表",
            allowed_regions=("topbar", "list"),
            allowed_components=("topbar_title", "card", "button", "video_card"),
            required_components=("topbar_back",),
            allowed_templates=("default", "compact"),
        ),
        PageDescriptor(
            page_id="reply.detail",
            module_id="reply",
            display_name="评论详情",
            allowed_regions=("topbar", "list", "bottom_bar"),
            allowed_components=("topbar_title", "card", "button"),
            required_components=("topbar_back",),
            allowed_templates=("default",),
        ),
        PageDescriptor(
            page_id="user.profile",
            module_id="user",
            display_name="用户主页",
            allowed_regions=("topbar", "tabs", "list"),
            allowed_components=("topbar_title", "card", "segmented_bar", "video_card"),
            required_components=("topbar_back",),
            allowed_templates=("default",),
        ),
        PageDescriptor(
            page_id="user.myspace",
            module_id="user",
            display_name="个人空间",
            allowed_regions=("topbar", "header", "list"),
            allowed_components=("topbar_title", "card", "button"),
            required_components=("topbar_back",),
            allowed_templates=("default",),
        ),
        PageDescriptor(
            page_id="player.main",
            module_id="playback",
            display_name="播放器（强制恒暗）",
            force_dark=True,
            allowed_regions=("controls_top", "controls_bottom", "controls_right", "overlay"),
            allowed_components=("player_controls", "player_panel"),
            required_components=("topbar_back", "action_play_pause"),
            allowed_templates=("default",),
        ),
        PageDescriptor(
            page_id="disguise.calculator",
            module_id="disguise",
            display_name="计算器伪装页（完全隔离）",
            isolated_theme=True,
            allowed_regions=(),
            allowed_components=(),
            required_components=(),
            allowed_templates=("default",),
        ),
        PageDescriptor(
            page_id="disguise.bluetooth",
            module_id="disguise",
            display_name="蓝牙伪装页（完全隔离）",
            isolated_theme=True,
            allowed_regions=(),
            allowed_components=(),
            required_components=(),
            allowed_templates=("default",),
        ),
    )
}

HOST_COMPONENTS: dict[str, ComponentDescriptor] = {
    c.component_id: c
    for c in (
        ComponentDescriptor(
            component_id="card",
            display_name="通用卡片",
            supported_states=("default", "pressed", "selected", "disabled"),
            styleable_properties=("cardColor", "cardRadiusDp", "cardStrokeDp", "cardElevationDp"),
            mixin_supported=True,
        ),
        ComponentDescriptor(
            component_id="button",
            display_name="按钮",
            supported_states=("default", "pressed", "disabled"),
            styleable_properties=("primaryColor", "onPrimaryColor", "buttonRadiusDp"),
            mixin_supported=True,
        ),
        ComponentDescriptor(
            component_id="switch",
            display_name="开关",
            supported_states=("checked", "unchecked", "disabled"),
            styleable_properties=("switchWidgetKind", "primaryColor"),
            mixin_supported=True,
        ),
        ComponentDescriptor(
            component_id="video_card",
            display_name="视频卡片",
            supported_states=("default", "pressed"),
            styleable_properties=("videoCardStyle", "cardRadiusDp", "cardStrokeDp", "cardTitleSp"),
            mixin_supported=True,
        ),
        ComponentDescriptor(
            component_id="segmented_bar",
            display_name="分段栏",
            supported_states=("selected", "unselected", "pressed"),
            styleable_properties=("primaryColor", "textPrimaryColor", "textSecondaryColor"),
            mixin_supported=False,
        ),
        ComponentDescriptor(
            component_id="dialog",
            display_name="终端弹窗",
            supported_states=("default",),
            styleable_properties=("surfaceColor", "onSurfaceColor", "errorColor", "dialogRadiusDp"),
            mixin_supported=False,
        ),
    )
}

HOST_ACTIONS: dict[str, ActionDescriptor] = {
    a.action_id: a
    for a in (
        ActionDescriptor("action_back", "global", required_on_owner=True),
        ActionDescriptor("action_play", "video.detail", required_on_owner=True),
        ActionDescriptor("action_like", "video.detail"),
        ActionDescriptor("action_coin", "video.detail"),
        ActionDescriptor("action_favorite", "video.detail"),
        ActionDescriptor("action_watch_later", "video.detail"),
        ActionDescriptor("action_refresh", "home.recommend"),
        ActionDescriptor("action_play_pause", "player.main", required_on_owner=True),
    )
}

HOST_EXTENSION_SLOTS: tuple[ExtensionSlotDescriptor, ...] = (
    ExtensionSlotDescriptor(
        slot_id="video.detail.actions",
        page_id="video.detail",
        region_id="actions",
        accepted_component_ids=("button", "card"),
        required_action_ids=("action_play",),
    ),
    ExtensionSlotDescriptor(
        slot_id="home.recommend.list",
        page_id="home.recommend",
        region_id="list",
        accepted_component_ids=("video_card",),
    ),
)

TOKEN_NUMERIC_RANGES: dict[str, tuple[float, float]] = {
    "shapes.cardRadiusDp": (0.0, 999.0),
    "shapes.buttonRadiusDp": (0.0, 999.0),
    "shapes.dialogRadiusDp": (0.0, 999.0),
    "shapes.cardStrokeDp": (0.0, 8.0),
    "typography.pageTitleSp": (8.0, 32.0),
    "typography.cardTitleSp": (8.0, 32.0),
    "typography.bodySp": (8.0, 32.0),
    "typography.captionSp": (8.0, 32.0),
    "typography.lineSpacingMultiplier": (0.7, 2.0),
    "effects.backgroundScrimPercent": (0.0, 100.0),
    "effects.cardElevationDp": (0.0, 12.0),
}


def is_action_allowed_on_page(page_id: str, action_id: str) -> bool:
    """校验操作是否属于指定页面（阻断跨页新增功能入口）。"""
    action = HOST_ACTIONS.get(action_id)
    if action is None:
        return False
    return action.owner_page_id == "global" or action.owner_page_id == page_id


def export_contracts_snapshot() -> dict[str, Any]:
    """导出完整宿主契约字典，供 `rebili-sdk contracts --json` 与 AI Agent 直接读取。"""
    from rebili_sdk.dialog_presentation import CAPABILITY as DIALOG_CAPABILITY, ROLES as DIALOG_ROLES
    from rebili_sdk.player_hud import HUD_ACTIONS, HUD_TEXT, HUD_CAPABILITY, HUD_TARGET
    return {
        "dialogPresentation": {"requires": DIALOG_CAPABILITY, "roles": DIALOG_ROLES},
        "messageComposer": {"target": "message.private", "requires": "message.composer_v1",
                            "launcher": ["full", "center"], "controls": ["stacked", "row"],
                            "tools": ["image", "emote", "newline", "phrases"], "jumpOnNew": "boolean"},
        "menuSurface": {"target": "menu.surface", "requires": "menu.surface_v1", "items": "menu.enabled",
                        "pageSizes": [4, 6, 8], "activation": ["tap", "doubleTap"], "itemBind": "menu.label"},
        "playerHud": {"target": HUD_TARGET, "requires": HUD_CAPABILITY, "actions": sorted(HUD_ACTIONS),
                      "textBinds": sorted(HUD_TEXT), "shapes": ["round"], "layouts": ["radial", "seek"]},
        "noticePresentation": {"requires": "notice.presentation_v1", "forms": ["banner", "capsule"],
                               "edges": ["top", "bottom"], "timing": ["host", "reading"], "background": "#RRGGBB",
                               "shakeDismiss": "notice.shake_dismiss_v1 (optional), passive + foreground + host opt-in only",
                               "unreadHint": "requires separate, default-off host setting"},
        "schemaVersion": SUPPORTED_SCHEMA_VERSION,
        "hostProtocolBranch": "appearance_system_refactoring",
        "limits": {
            "maxInheritanceDepth": MAX_INHERITANCE_DEPTH,
            "maxZipEntries": MAX_ZIP_ENTRIES,
            "maxSingleFileBytes": MAX_SINGLE_FILE_BYTES,
            "maxTotalUncompressedBytes": MAX_TOTAL_UNCOMPRESSED_BYTES,
            "maxCompressionRatio": MAX_COMPRESSION_RATIO,
            "maxJsonDepth": MAX_JSON_DEPTH,
            "maxImagePixelEdge": MAX_IMAGE_PIXEL_EDGE,
            "maxSvgBytes": MAX_SVG_BYTES,
            "assetLimitsBytes": ASSET_LIMITS_BYTES,
            "assetAllowedExtensions": {k: list(v) for k, v in ASSET_ALLOWED_EXTENSIONS.items()},
        },
        "capabilities": list(KNOWN_HOST_CAPABILITIES),
        "scopes": list(ALLOWED_SCOPES),
        "settingTypes": list(ALLOWED_SETTING_TYPES),
        "settingBindTargets": list(SUPPORTED_SETTING_BIND_TARGETS),
        "tokenKeys": {
            "colors": list(SUPPORTED_COLOR_KEYS),
            "extendedSchemaColors": list(EXTENDED_SCHEMA_COLOR_KEYS),
            "typography": list(SUPPORTED_TYPOGRAPHY_KEYS),
            "shapes": list(SUPPORTED_SHAPE_KEYS),
            "effects": list(SUPPORTED_EFFECT_KEYS),
            "components": list(SUPPORTED_COMPONENT_STYLE_KEYS),
        },
        "tokenRanges": {k: {"min": v[0], "max": v[1]} for k, v in TOKEN_NUMERIC_RANGES.items()},
        "specialSemantics": sorted(SPECIAL_SEMANTICS),
        "permanentlyProtectedComponents": sorted(PERMANENTLY_PROTECTED_COMPONENT_IDS),
        "builtinDeclarativeComponents": BUILTIN_DECLARATIVE_COMPONENT_VIEW_IDS,
        "pages": {k: asdict(v) for k, v in HOST_PAGES.items()},
        "components": {k: asdict(v) for k, v in HOST_COMPONENTS.items()},
        "actions": {k: asdict(v) for k, v in HOST_ACTIONS.items()},
        "extensionSlots": [asdict(s) for s in HOST_EXTENSION_SLOTS],
        "forbiddenExtensions": sorted(FORBIDDEN_EXTENSIONS),
    }
