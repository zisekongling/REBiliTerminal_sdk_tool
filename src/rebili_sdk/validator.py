"""`.rebtheme` 协议、容器安全、资产魔数与 WCAG 可读性校验器。

与宿主 `ThemeValidator.kt`、`ThemeAssetManager.kt`、`ThemeSettingsStore.kt` 保持 100% 规则一致，
并增加适合开发期与 AI Agent 自修复的 WCAG 对比度审计与精确诊断建议。
"""

from __future__ import annotations

from dataclasses import dataclass, field
import io
import json
from pathlib import Path
import re
import struct
from typing import Any
import xml.etree.ElementTree as ET
import zipfile

from rebili_sdk.builtins_catalog import build_builtin_themes
from rebili_sdk.contracts import (
    ALLOWED_GLASS_PRESETS,
    ALLOWED_MENU_STYLES,
    ALLOWED_SCOPES,
    ALLOWED_SCREEN_SHAPES,
    ALLOWED_SETTING_TYPES,
    ALLOWED_SWITCH_WIDGET_KINDS,
    ALLOWED_VIDEO_CARD_STYLES,
    ASSET_ALLOWED_EXTENSIONS,
    ASSET_LIMITS_BYTES,
    COLOR_HEX_REGEX,
    EXTENDED_SCHEMA_COLOR_KEYS,
    FORBIDDEN_EXTENSIONS,
    HOST_PAGES,
    ID_REGEX,
    KNOWN_HOST_CAPABILITIES, INSET_KEYS, PARTIAL_CAPABILITY,
    MAX_COMPRESSION_RATIO,
    MAX_IMAGE_PIXEL_EDGE,
    MAX_INHERITANCE_DEPTH,
    MAX_JSON_DEPTH,
    MAX_SINGLE_FILE_BYTES,
    MAX_SVG_BYTES,
    MAX_TOTAL_UNCOMPRESSED_BYTES,
    MAX_ZIP_ENTRIES,
    PERMANENTLY_PROTECTED_COMPONENT_IDS,
    SENSITIVE_TOKENS,
    SETTING_ID_REGEX,
    SPECIAL_SEMANTICS,
    SUPPORTED_COLOR_KEYS,
    SUPPORTED_COMPONENT_STYLE_KEYS,
    SUPPORTED_EFFECT_KEYS,
    SUPPORTED_SCHEMA_VERSION,
    SUPPORTED_SETTING_BIND_TARGETS,
    SUPPORTED_SHAPE_KEYS,
    SUPPORTED_TYPOGRAPHY_KEYS,
    TOKEN_NUMERIC_RANGES,
    is_action_allowed_on_page,
)
from rebili_sdk.layouts import validate_layouts
from rebili_sdk.tokens import contrast_ratio


@dataclass
class ValidationReport:
    ok: bool
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    contrast_checks: list[dict[str, Any]] = field(default_factory=list)
    manifest: dict[str, Any] | None = None
    theme: dict[str, Any] | None = None
    assets: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ok": self.ok,
            "errorCount": len(self.errors),
            "warningCount": len(self.warnings),
            "errors": self.errors,
            "warnings": self.warnings,
            "contrastChecks": self.contrast_checks,
            "themeId": self.manifest.get("id") if isinstance(self.manifest, dict) else None,
            "version": self.manifest.get("version") if isinstance(self.manifest, dict) else None,
            "assets": self.assets,
        }


def _json_depth(obj: Any, depth: int = 0) -> int:
    if depth > MAX_JSON_DEPTH:
        return depth
    if isinstance(obj, dict):
        return max((_json_depth(v, depth + 1) for v in obj.values()), default=depth + 1)
    if isinstance(obj, list):
        return max((_json_depth(v, depth + 1) for v in obj), default=depth + 1)
    return depth


def has_valid_font_magic(data: bytes) -> bool:
    if len(data) < 4:
        return False
    if data[:4] == b"\x00\x01\x00\x00":
        return True
    return data[:4] in (b"OTTO", b"true", b"ttcf")


def has_valid_image_magic(data: bytes) -> bool:
    if len(data) < 4:
        return False
    if data[:4] == b"\x89PNG":
        return True
    if data[:3] == b"\xff\xd8\xff":
        return True
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return True
    return False


def probe_image_dimensions(data: bytes) -> tuple[int, int] | None:
    """无依赖读取 PNG / JPEG / WebP 图像宽高，用于检测超过 2048×2048 的超大图片。"""
    # PNG: IHDR 在第 16..24 字节
    if len(data) >= 24 and data[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", data[16:24])
        return (w, h)
    # WebP: VP8X / VP8L / VP8
    if len(data) >= 30 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            w = 1 + int.from_bytes(data[24:27], "little")
            h = 1 + int.from_bytes(data[27:30], "little")
            return (w, h)
        if chunk == b"VP8L" and len(data) >= 25:
            bits = int.from_bytes(data[21:25], "little")
            w = (bits & 0x3FFF) + 1
            h = ((bits >> 14) & 0x3FFF) + 1
            return (w, h)
        if chunk == b"VP8 " and len(data) >= 30:
            w = struct.unpack("<H", data[26:28])[0] & 0x3FFF
            h = struct.unpack("<H", data[28:30])[0] & 0x3FFF
            return (w, h)
    # JPEG: 扫描 SOF0/SOF1/SOF2 段
    if len(data) >= 4 and data[:2] == b"\xff\xd8":
        i = 2
        while i + 9 < len(data):
            if data[i] != 0xFF:
                i += 1
                continue
            marker = data[i + 1]
            if marker in (0xD8, 0xD9, 0x01) or 0xD0 <= marker <= 0xD7:
                i += 2
                continue
            if i + 4 > len(data):
                break
            seg_len = struct.unpack(">H", data[i + 2 : i + 4])[0]
            if marker in (0xC0, 0xC1, 0xC2) and i + 9 <= len(data):
                h, w = struct.unpack(">HH", data[i + 5 : i + 9])
                return (w, h)
            if seg_len < 2:
                break
            i += 2 + seg_len
    return None


def _validate_svg(path: str, data: bytes, errors: list[str]) -> None:
    """仅允许宿主 MiniSvgParser 可消费的静态、本地 SVG；解析前先拒绝 DTD 等内容。"""
    if len(data) > MAX_SVG_BYTES:
        errors.append(f"{path}: SVG 超过 {MAX_SVG_BYTES} 字节")
        return
    try:
        text = data.decode("utf-8")
        lower = text.lower()
        if any(token in lower for token in (
            "<!doctype", "<!entity", "<script", "<foreignobject", "javascript:", "<?xml-stylesheet",
        )) or any(token in text for token in SENSITIVE_TOKENS):
            raise ValueError("不是安全的静态 SVG")
        root = ET.fromstring(text)
        svg_ns = "{http://www.w3.org/2000/svg}"
        if root.tag not in ("svg", f"{svg_ns}svg") or "<svg" not in lower:
            raise ValueError("根节点必须是 svg")
        shapes = {"path", "circle", "ellipse", "rect", "line", "polygon", "polyline"}
        count = 0
        for node in root.iter():
            tag = node.tag.removeprefix(svg_ns)
            if tag in shapes:
                count += 1
            elif tag not in {"svg", "g", "title", "desc"}:
                raise ValueError(f"不支持的 SVG 元素 {tag}")
            for key, val in node.attrib.items():
                attr = key.rsplit("}", 1)[-1].lower()
                if attr.startswith("on") or attr in ("href", "style", "base") or "url(" in val.lower():
                    raise ValueError("不支持 SVG 外部资源、事件或样式引用")
        if count > 256:
            raise ValueError("SVG 图元超过宿主上限 256")
    except (ValueError, ET.ParseError) as exc:
        errors.append(f"{path}: SVG 无效 ({exc})")


def validate_asset_bytes(rel_path: str, data: bytes, errors: list[str], warnings: list[str]) -> None:
    """按宿主 `ThemeAssetManager.kt` 规则校验包内字体/背景/图标文件。"""
    norm = rel_path.replace("\\", "/").lstrip("/")
    matched_prefix = next((p for p in ASSET_LIMITS_BYTES if norm.startswith(p)), None)
    if matched_prefix is None:
        if norm.lower().endswith(".svg"):
            _validate_svg(norm, data, errors)
        return

    lower = norm.lower()
    allowed_exts = ASSET_ALLOWED_EXTENSIONS[matched_prefix]
    if not any(lower.endswith(ext) for ext in allowed_exts):
        errors.append(f"{norm}: 不支持的资产扩展名，仅允许 {', '.join(allowed_exts)}")
        return

    limit = ASSET_LIMITS_BYTES[matched_prefix]
    if len(data) > limit:
        errors.append(f"{norm}: 资产体积超限（{len(data)} bytes > {limit} bytes）")
        return

    if matched_prefix == "assets/icons/" and lower.endswith(".svg"):
        _validate_svg(norm, data, errors)
    elif matched_prefix == "assets/fonts/":
        if not has_valid_font_magic(data):
            errors.append(f"{norm}: 字体文件头魔数非法（必须为真实 TTF/OTF/TTC）")
    else:
        if not has_valid_image_magic(data):
            errors.append(f"{norm}: 图片文件头魔数非法（必须为真实 PNG/JPEG/WebP）")
            return
        dims = probe_image_dimensions(data)
        if dims is not None:
            w, h = dims
            if w > MAX_IMAGE_PIXEL_EDGE or h > MAX_IMAGE_PIXEL_EDGE:
                errors.append(
                    f"{norm}: 图片分辨率 {w}×{h} 超过上限 {MAX_IMAGE_PIXEL_EDGE}×{MAX_IMAGE_PIXEL_EDGE}"
                )
            elif matched_prefix == "assets/icons/" and (w > 256 or h > 256):
                warnings.append(f"{norm}: 图标尺寸 {w}×{h} 偏大，手表端建议 ≤ 128×128 以节约内存")


def _parse_numeric_token(val: Any, unit: str, path: str, errors: list[str]) -> float | None:
    if val in SPECIAL_SEMANTICS:
        return None
    if isinstance(val, str) and val.startswith("$setting."):
        return None
    if isinstance(val, bool):
        errors.append(f"{path}: 期望数值，实际为布尔值 {val!r}")
        return None
    if isinstance(val, (int, float)):
        return float(val)
    if isinstance(val, str):
        raw = val[:-len(unit)] if unit and val.endswith(unit) else val
        try:
            return float(raw)
        except ValueError:
            errors.append(f"{path}: 非法 {unit or '数值'} 取值 {val!r}")
            return None
    errors.append(f"{path}: 期望数值或带 `{unit}` 单位的字符串，实际 {val!r}")
    return None


def _validate_tokens_block(
    block: dict[str, Any],
    prefix: str,
    errors: list[str],
    warnings: list[str],
    asset_paths: set[str] | None = None,
) -> None:
    # colors
    colors = block.get("colors")
    if colors is not None:
        if not isinstance(colors, dict):
            errors.append(f"{prefix}colors 必须是 JSON 对象")
        else:
            for k, v in colors.items():
                p = f"{prefix}colors.{k}"
                if k not in SUPPORTED_COLOR_KEYS:
                    if k in EXTENDED_SCHEMA_COLOR_KEYS:
                        warnings.append(
                            f"{p}: 属于 Schema 扩展色键，当前宿主 `ThemePackageCodec` 尚未直接解析，建议同时配置核心色键"
                        )
                    else:
                        warnings.append(f"{p}: 未知颜色键（宿主可能忽略）")
                if v in SPECIAL_SEMANTICS or (
                    isinstance(v, str) and (v.startswith("$color.") or v.startswith("$setting."))
                ):
                    continue
                if not isinstance(v, str) or not COLOR_HEX_REGEX.match(v):
                    errors.append(f"{p}: 非法颜色值 {v!r}（需为 #RRGGBB 或 #AARRGGBB）")

    # shapes
    shapes = block.get("shapes")
    if shapes is not None:
        if not isinstance(shapes, dict):
            errors.append(f"{prefix}shapes 必须是 JSON 对象")
        else:
            for k, v in shapes.items():
                p = f"{prefix}shapes.{k}"
                if k not in SUPPORTED_SHAPE_KEYS:
                    warnings.append(f"{p}: 未知形状键（宿主可能忽略）")
                num = _parse_numeric_token(v, "dp", p, errors)
                if num is not None:
                    lo, hi = TOKEN_NUMERIC_RANGES.get(f"shapes.{k}", (0.0, 999.0))
                    if num < lo or num > hi:
                        errors.append(f"{p}: 超出允许范围 [{lo}, {hi}]，实际 {num}")

    # typography
    typo = block.get("typography")
    if typo is not None:
        if not isinstance(typo, dict):
            errors.append(f"{prefix}typography 必须是 JSON 对象")
        else:
            for k, v in typo.items():
                p = f"{prefix}typography.{k}"
                if k not in SUPPORTED_TYPOGRAPHY_KEYS:
                    warnings.append(f"{p}: 未知排版键（宿主可能忽略）")
                if k == "fontAsset":
                    if v in SPECIAL_SEMANTICS:
                        continue
                    if not isinstance(v, str) or not v.startswith("assets/fonts/") or ".." in v:
                        errors.append(f"{p}: fontAsset 必须指向 `assets/fonts/...` 相对路径，实际 {v!r}")
                    elif asset_paths is not None and v not in asset_paths:
                        errors.append(f"{p}: 引用的字体文件在包内不存在: {v}")
                elif k == "lineSpacingMultiplier":
                    num = _parse_numeric_token(v, "", p, errors)
                    if num is not None and not (0.7 <= num <= 2.0):
                        errors.append(f"{p}: 超出允许范围 [0.7, 2.0]，实际 {num}")
                elif k.endswith("Sp"):
                    num = _parse_numeric_token(v, "sp", p, errors)
                    if num is not None and not (8.0 <= num <= 32.0):
                        errors.append(f"{p}: 超出允许范围 [8, 32]，实际 {num}")

    # effects
    effects = block.get("effects")
    if effects is not None:
        if not isinstance(effects, dict):
            errors.append(f"{prefix}effects 必须是 JSON 对象")
        else:
            for k, v in effects.items():
                p = f"{prefix}effects.{k}"
                if k not in SUPPORTED_EFFECT_KEYS:
                    warnings.append(f"{p}: 未知效果键（宿主可能忽略）")
                if k in ("glassEnabled", "ambientGlowEnabled"):
                    if v not in SPECIAL_SEMANTICS and not isinstance(v, bool) and v not in ("true", "false"):
                        errors.append(f"{p}: 期望布尔值或 @off/@inherit，实际 {v!r}")
                elif k == "glassPreset":
                    if v not in SPECIAL_SEMANTICS and v not in ALLOWED_GLASS_PRESETS:
                        errors.append(f"{p}: 非法 glassPreset {v!r}，允许: {', '.join(ALLOWED_GLASS_PRESETS)}")
                elif k == "backgroundScrimPercent":
                    num = _parse_numeric_token(v, "", p, errors)
                    if num is not None and not (0 <= num <= 100):
                        errors.append(f"{p}: 超出允许范围 [0, 100]，实际 {num}")
                elif k == "backgroundAsset":
                    if v in SPECIAL_SEMANTICS:
                        continue
                    if not isinstance(v, str) or not v.startswith("assets/backgrounds/") or ".." in v:
                        errors.append(
                            f"{p}: backgroundAsset 必须指向 `assets/backgrounds/...` 相对路径，实际 {v!r}"
                        )
                    elif asset_paths is not None and v not in asset_paths:
                        errors.append(f"{p}: 引用的背景图文件在包内不存在: {v}")

    # components
    comp = block.get("components")
    if comp is not None:
        if not isinstance(comp, dict):
            errors.append(f"{prefix}components 必须是 JSON 对象")
        else:
            for k, v in comp.items():
                p = f"{prefix}components.{k}"
                if k not in SUPPORTED_COMPONENT_STYLE_KEYS:
                    warnings.append(f"{p}: 未知组件样式键（当前宿主解析 {', '.join(SUPPORTED_COMPONENT_STYLE_KEYS)}）")
                if k == "switchWidgetKind" and v not in SPECIAL_SEMANTICS:
                    if not isinstance(v, str) or v.lower() not in ALLOWED_SWITCH_WIDGET_KINDS:
                        errors.append(
                            f"{p}: 非法 switchWidgetKind {v!r}，允许: {', '.join(ALLOWED_SWITCH_WIDGET_KINDS)}"
                        )
                elif k == "menuStyle" and v not in SPECIAL_SEMANTICS:
                    if v not in ALLOWED_MENU_STYLES:
                        errors.append(f"{p}: 非法 menuStyle {v!r}，允许: {', '.join(ALLOWED_MENU_STYLES)}")
                elif k == "videoCardStyle" and v not in SPECIAL_SEMANTICS:
                    if v not in ALLOWED_VIDEO_CARD_STYLES:
                        warnings.append(
                            f"{p}: 非常规 videoCardStyle {v!r}（常见值: {', '.join(ALLOWED_VIDEO_CARD_STYLES)}）"
                        )


def _partial_block(block: Any, prefix: str, errors: list[str], assets: set[str] | None) -> None:
    if not isinstance(block, dict):
        return
    if "cardSvg" in block:
        dec = block["cardSvg"]
        path = dec.get("asset") if isinstance(dec, dict) else None
        if not isinstance(path, str) or not path.startswith("assets/icons/") or "\\" in path or ".." in path or (assets is not None and path not in assets):
            errors.append(f"{prefix}cardSvg.asset：必须是本包内的图标")
    spacing = block.get("spacing")
    if spacing is not None:
        if not isinstance(spacing, dict):
            errors.append(f"{prefix}spacing 必须是 JSON 对象")
        else:
            for key in INSET_KEYS:
                if key not in spacing:
                    continue
                value = spacing[key]
                if isinstance(value, str) and value in SPECIAL_SEMANTICS:
                    continue
                if type(value) is not int or not 0 <= value <= 30:
                    errors.append(f"{prefix}spacing.{key}: 需要 0..30 的整数百分比")


def _check_inheritance_chain(
    manifest: dict[str, Any],
    lookup_theme: dict[str, dict[str, Any]],
    errors: list[str],
    warnings: list[str],
) -> None:
    tid = manifest.get("id")
    visited: list[str] = [tid] if isinstance(tid, str) else []
    parent_id = manifest.get("extends")
    depth = 0
    while parent_id is not None:
        depth += 1
        if depth > MAX_INHERITANCE_DEPTH:
            errors.append(f"主题继承深度超过上限 {MAX_INHERITANCE_DEPTH}")
            return
        if parent_id in visited:
            chain_str = " -> ".join(visited + [parent_id])
            errors.append(f"检测到主题循环继承：{chain_str}")
            return
        visited.append(parent_id)
        parent = lookup_theme.get(parent_id)
        if parent is None:
            if not parent_id.startswith("builtin."):
                warnings.append(f"父主题 `{parent_id}` 不在内置目录中，安装前需确保设备已安装该父主题")
            else:
                errors.append(f"引用了不存在的内置父主题：`{parent_id}`")
            return
        parent_id = parent.get("manifest", {}).get("extends")


def validate_manifest_and_theme(
    manifest: Any,
    theme: Any,
    asset_files: dict[str, bytes] | None = None,
    extra_themes: dict[str, dict[str, Any]] | None = None,
    run_contrast_audit: bool = True,
) -> ValidationReport:
    """全面校验解码后的 manifest、theme 与静态资产。"""
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(manifest, dict):
        return ValidationReport(ok=False, errors=["manifest.json 必须是 JSON 对象"])
    if not isinstance(theme, dict):
        return ValidationReport(ok=False, errors=["theme.json 必须是 JSON 对象"])

    if _json_depth(manifest) > MAX_JSON_DEPTH or _json_depth(theme) > MAX_JSON_DEPTH:
        errors.append(f"JSON 嵌套深度超过上限 {MAX_JSON_DEPTH}")

    # 1. manifest 校验
    if manifest.get("schemaVersion") != SUPPORTED_SCHEMA_VERSION:
        errors.append(f"不支持的 schemaVersion: {manifest.get('schemaVersion')!r}（仅支持 {SUPPORTED_SCHEMA_VERSION}）")

    tid = manifest.get("id", "")
    if not isinstance(tid, str) or not ID_REGEX.match(tid):
        errors.append(f"非法主题 id: {tid!r}（须匹配 ^[a-z0-9]+(\\.[a-z0-9_-]+)+$，如 org.example.ocean）")
    elif tid.startswith("builtin.") and manifest.get("source") != "BUILTIN":
        errors.append(f"第三方主题禁止使用内置保留前缀 `builtin.`: {tid}")

    for field_name in ("name", "author", "version"):
        v = manifest.get(field_name)
        if not isinstance(v, str) or not (1 <= len(v.strip()) <= 64):
            errors.append(f"manifest.{field_name} 缺失或长度非法（需 1..64 字符）")

    extends = manifest.get("extends")
    if extends is not None:
        if not isinstance(extends, str) or not ID_REGEX.match(extends):
            errors.append(f"manifest.extends 非法: {extends!r}")

    lookup = build_builtin_themes()
    if extra_themes:
        lookup.update(extra_themes)
    if isinstance(extends, str) and ID_REGEX.match(extends):
        _check_inheritance_chain(manifest, lookup, errors, warnings)

    requires = manifest.get("requires", [])
    if isinstance(requires, list) and PARTIAL_CAPABILITY in requires and not extends:
        errors.append("局部覆盖包必须声明 manifest.extends")
    if isinstance(manifest.get("optional"), list) and PARTIAL_CAPABILITY in manifest["optional"]:
        errors.append("局部覆盖须声明为 requires，不能静默降级")
    if not isinstance(requires, list):
        errors.append("manifest.requires 必须是字符串数组")
    else:
        for req in requires:
            if req not in KNOWN_HOST_CAPABILITIES:
                errors.append(f"未知必需能力: {req}")

    optional = manifest.get("optional", [])
    if not isinstance(optional, list):
        errors.append("manifest.optional 必须是字符串数组")
    else:
        for opt in optional:
            if opt not in KNOWN_HOST_CAPABILITIES:
                warnings.append(f"未知可选能力（宿主将静态回退）: {opt}")

    scopes = manifest.get("supportedScopes", [])
    if scopes is not None:
        if not isinstance(scopes, list):
            errors.append("manifest.supportedScopes 必须是字符串数组")
        else:
            bad_scopes = [s for s in scopes if s not in ALLOWED_SCOPES]
            if bad_scopes:
                errors.append(f"非法作用域声明: {bad_scopes}")

    # 2. 资产校验
    asset_paths: set[str] | None = set(asset_files.keys()) if asset_files is not None else None
    if asset_files:
        for rel_path, data in sorted(asset_files.items()):
            validate_asset_bytes(rel_path, data, errors, warnings)

    validate_layouts(
        theme.get("layouts", {}), asset_files, errors,
        capabilities=[c for c in requires if isinstance(c, str)] if isinstance(requires, list) else [],
        settings=theme.get("settings", []) if isinstance(theme.get("settings", []), list) else [],
    )

    if isinstance(requires, list) and PARTIAL_CAPABILITY in requires:
        _partial_block(theme, "", errors, asset_paths)
        _partial_block(theme.get("light"), "light.", errors, asset_paths)
        if isinstance(theme.get("pages"), dict):
            for pid, block in theme["pages"].items():
                _partial_block(block, f"pages.{pid}.", errors, asset_paths)
        if isinstance(theme.get("rules"), list):
            for i, rule in enumerate(theme["rules"]):
                if isinstance(rule, dict):
                    _partial_block(rule.get("apply"), f"rules[{i}].apply.", errors, asset_paths)

    # 3. 令牌校验（dark + light）
    _validate_tokens_block(theme, "", errors, warnings, asset_paths=asset_paths)
    light_obj = theme.get("light")
    if light_obj is not None:
        if not isinstance(light_obj, dict):
            errors.append("theme.light 必须是 JSON 对象")
        else:
            _validate_tokens_block(light_obj, "light.", errors, warnings, asset_paths=asset_paths)

    # 4. icons 映射校验
    icons_obj = theme.get("icons")
    if icons_obj is not None:
        if not isinstance(icons_obj, dict):
            errors.append("theme.icons 必须是 JSON 对象")
        else:
            for icon_key, rel in icons_obj.items():
                if not isinstance(rel, str) or not rel.startswith("assets/icons/") or ".." in rel:
                    errors.append(f"icons.{icon_key}: 路径必须以 `assets/icons/` 开头且不含 `..`，实际 {rel!r}")
                elif asset_paths is not None and rel not in asset_paths:
                    errors.append(f"icons.{icon_key}: 引用的图标文件在包内不存在: {rel}")

    # 5. pages 局部覆盖边界校验
    pages_obj = theme.get("pages")
    if pages_obj is not None:
        if not isinstance(pages_obj, dict):
            errors.append("theme.pages 必须是 JSON 对象")
        else:
            for page_id, p_def in pages_obj.items():
                page_desc = HOST_PAGES.get(page_id)
                if page_desc is None:
                    errors.append(f"pages.{page_id}: 未登记的页面 ID（请运行 `rebili-sdk contracts` 查询合法 pageId）")
                    continue
                if not isinstance(p_def, dict):
                    errors.append(f"pages.{page_id}: 必须是 JSON 对象")
                    continue
                if page_desc.isolated_theme:
                    errors.append(f"pages.{page_id}: 属于独立隔离伪装页，禁止外部主题覆盖")
                if p_def.get("newEntries"):
                    errors.append(f"pages.{page_id}: 首版主题禁止新增功能入口（newEntries）")
                for action_id in p_def.get("addActions") or []:
                    if not is_action_allowed_on_page(page_id, action_id):
                        errors.append(f"pages.{page_id}: 禁止引入跨页或未授权操作 `{action_id}`")
                    else:
                        warnings.append(
                            f"pages.{page_id}: 首版主题仅修饰/重排已有操作，不建议在 `addActions` 中声明 `{action_id}`"
                        )
                tpl = p_def.get("template")
                if tpl is not None and tpl not in page_desc.allowed_templates:
                    errors.append(
                        f"pages.{page_id}: 不支持模板 `{tpl}`（允许: {', '.join(page_desc.allowed_templates)}）"
                    )
                protected = set(PERMANENTLY_PROTECTED_COMPONENT_IDS) | set(page_desc.required_components)
                for hidden in p_def.get("hiddenComponents") or []:
                    if hidden in protected:
                        errors.append(f"pages.{page_id}: 禁止隐藏必留组件 `{hidden}`")
                _validate_tokens_block(p_def, f"pages.{page_id}.", errors, warnings, asset_paths=asset_paths)

    # 6. rules 条件校验
    rules_arr = theme.get("rules")
    if rules_arr is not None:
        if not isinstance(rules_arr, list):
            errors.append("theme.rules 必须是 JSON 数组")
        else:
            for idx, r in enumerate(rules_arr):
                if not isinstance(r, dict):
                    errors.append(f"rules[{idx}]: 必须是 JSON 对象")
                    continue
                when = r.get("when")
                if not isinstance(when, dict) or not when:
                    errors.append(f"rules[{idx}].when: 必须是非空条件对象")
                else:
                    sh = when.get("shape")
                    if sh is not None and sh not in ALLOWED_SCREEN_SHAPES:
                        errors.append(
                            f"rules[{idx}].when.shape: 非法屏幕形状 {sh!r}（允许: {', '.join(ALLOWED_SCREEN_SHAPES)}）"
                        )
                    if "physicalPpi" in when or "ppi" in when:
                        errors.append(f"rules[{idx}].when: 严禁使用物理 PPI 匹配条件，请使用 maxWidthDp / minWidthDp")
                apply_obj = r.get("apply")
                if not isinstance(apply_obj, dict):
                    errors.append(f"rules[{idx}].apply: 必须是令牌对象")
                else:
                    _validate_tokens_block(
                        apply_obj, f"rules[{idx}].apply.", errors, warnings, asset_paths=asset_paths
                    )

    # 7. settings 专属设置校验
    settings_arr = theme.get("settings")
    if settings_arr is not None:
        if not isinstance(settings_arr, list):
            errors.append("theme.settings 必须是 JSON 数组")
        else:
            seen_ids: set[str] = set()
            for idx, item in enumerate(settings_arr):
                if not isinstance(item, dict):
                    errors.append(f"settings[{idx}]: 必须是 JSON 对象")
                    continue
                sid = item.get("id")
                stype = item.get("type")
                if not isinstance(sid, str) or not SETTING_ID_REGEX.match(sid):
                    errors.append(f"settings[{idx}].id 非法: {sid!r}")
                elif sid in seen_ids:
                    errors.append(f"settings[{idx}].id 重复: {sid}")
                else:
                    seen_ids.add(sid)
                if stype not in ALLOWED_SETTING_TYPES:
                    errors.append(f"settings[{idx}].type 不支持: {stype!r}")
                if stype == "slider":
                    lo, hi = item.get("min"), item.get("max")
                    raw_def = item.get("default")
                    try:
                        dv = float(raw_def)
                    except (TypeError, ValueError):
                        dv = None
                    if (
                        not isinstance(lo, (int, float))
                        or not isinstance(hi, (int, float))
                        or dv is None
                        or lo >= hi
                        or not (lo <= dv <= hi)
                    ):
                        errors.append(f"settings[{idx}] ({sid}): slider 的 min/max/default 范围非法")
                elif stype == "single_choice":
                    opts = item.get("options")
                    if not isinstance(opts, list) or not opts:
                        errors.append(f"settings[{idx}] ({sid}): single_choice 必须提供非空 options 数组")
                    elif str(item.get("default", "")) not in [str(o) for o in opts]:
                        errors.append(f"settings[{idx}] ({sid}): default 不在 options 列表中")
                elif stype == "color":
                    dv = str(item.get("default", ""))
                    if not COLOR_HEX_REGEX.match(dv):
                        errors.append(f"settings[{idx}] ({sid}): color 默认值必须为 #RRGGBB 或 #AARRGGBB")
                bind = item.get("bindTarget")
                if isinstance(bind, str) and bind.strip():
                    if bind.startswith("global.") or bind.startswith("prefs."):
                        errors.append(f"settings[{idx}] ({sid}): 禁止直接绑定宿主全局偏好 `{bind}`")
                    elif bind not in SUPPORTED_SETTING_BIND_TARGETS:
                        warnings.append(
                            f"settings[{idx}] ({sid}): bindTarget `{bind}` 不在宿主内置 20 个实时令牌白名单中（将仅保存值，不自动覆写令牌）"
                        )

    # 8. 敏感信息脱敏检查
    dumped = json.dumps(manifest, ensure_ascii=False) + "\n" + json.dumps(theme, ensure_ascii=False)
    for token in SENSITIVE_TOKENS:
        if token in dumped:
            errors.append(f"包含禁止导出的敏感信息或本机绝对路径: {token}")

    # 9. WCAG 对比度审计（仅在基础结构合法时执行）
    contrast_checks: list[dict[str, Any]] = []
    if run_contrast_audit and len(errors) == 0:
        from rebili_sdk.resolver import ThemeResolver

        resolver = ThemeResolver(extra_themes={tid: {"manifest": manifest, "theme": theme}, **(extra_themes or {})})
        for is_light in (False, True):
            mode_label = "light" if is_light else "dark"
            resolved = resolver.resolve(active_theme_id=tid, is_light_mode=is_light)
            pairs = [
                ("textPrimary / background", resolved.colors["textPrimary"].value, resolved.colors["background"].value, 4.5),
                ("textPrimary / card", resolved.colors["textPrimary"].value, resolved.colors["card"].value, 4.5),
                ("textSecondary / card", resolved.colors["textSecondary"].value, resolved.colors["card"].value, 3.0),
                ("onPrimary / primary", resolved.colors["onPrimary"].value, resolved.colors["primary"].value, 3.0),
                ("link / background", resolved.colors["link"].value, resolved.colors["background"].value, 3.0),
            ]
            for label, fg, bg, threshold in pairs:
                ratio = contrast_ratio(fg, bg)
                passed = ratio >= threshold
                contrast_checks.append(
                    {
                        "mode": mode_label,
                        "pair": label,
                        "fg": fg,
                        "bg": bg,
                        "ratio": ratio,
                        "minRequired": threshold,
                        "pass": passed,
                    }
                )
                if not passed:
                    warnings.append(
                        f"可读性提示 [{mode_label}] {label} 对比度 {ratio}:1 低于建议值 {threshold}:1（{fg} on {bg}）"
                    )

    return ValidationReport(
        ok=(len(errors) == 0),
        errors=errors,
        warnings=warnings,
        contrast_checks=contrast_checks,
        manifest=manifest,
        theme=theme,
        assets=sorted(asset_files.keys()) if asset_files else [],
    )


def validate_rebtheme_zip(zip_path_or_bytes: str | Path | bytes | bytearray) -> ValidationReport:
    """安全解压并校验 `.rebtheme` ZIP 文件（防御路径穿越、重复条目、压缩炸弹与可执行代码）。"""
    errors: list[str] = []
    warnings: list[str] = []
    src: Any = (
        io.BytesIO(zip_path_or_bytes)
        if isinstance(zip_path_or_bytes, (bytes, bytearray))
        else Path(zip_path_or_bytes)
    )
    try:
        zf = zipfile.ZipFile(src, "r")
    except (zipfile.BadZipFile, OSError) as exc:
        return ValidationReport(ok=False, errors=[f"损坏或无法读取的 ZIP 包: {exc}"])

    payloads: dict[str, bytes] = {}
    with zf:
        infos = zf.infolist()
        if len(infos) > MAX_ZIP_ENTRIES:
            return ValidationReport(ok=False, errors=[f"ZIP 条目数量超限: {len(infos)} > {MAX_ZIP_ENTRIES}"])

        seen_names: set[str] = set()
        total_uncompressed = 0

        for info in infos:
            name = info.filename
            if name.endswith("/"):
                continue
            if name.startswith("/") or name.startswith("\\") or "\\" in name or re.match(r"^[a-zA-Z]:", name):
                errors.append(f"非法路径（绝对路径或反斜杠）: {name}")
                continue
            parts = name.split("/")
            if any(p in ("", ".", "..") for p in parts):
                errors.append(f"非法路径穿越: {name}")
                continue
            if name in seen_names:
                errors.append(f"ZIP 内存在重复条目: {name}")
                continue
            seen_names.add(name)

            ext = Path(name).suffix.lower()
            if ext in FORBIDDEN_EXTENSIONS:
                errors.append(f"禁止携带可执行或脚本文件: {name}")
                continue

            if info.file_size > MAX_SINGLE_FILE_BYTES:
                errors.append(f"单文件声明体积超限: {name} ({info.file_size} bytes)")
                continue
            if info.compress_size > 0 and (info.file_size / info.compress_size) > MAX_COMPRESSION_RATIO:
                errors.append(f"疑似压缩炸弹（压缩比过高）: {name}")
                continue

            with zf.open(info, "r") as fp:
                chunk = fp.read(MAX_SINGLE_FILE_BYTES + 1)
            if len(chunk) > MAX_SINGLE_FILE_BYTES:
                errors.append(f"单文件实际解压超限: {name}")
                continue
            total_uncompressed += len(chunk)
            if total_uncompressed > MAX_TOTAL_UNCOMPRESSED_BYTES:
                errors.append(f"总解压体积超过上限 {MAX_TOTAL_UNCOMPRESSED_BYTES} bytes")
                break
            payloads[name] = chunk

    if "manifest.json" not in payloads:
        errors.append("缺少必填文件 manifest.json")
    if "theme.json" not in payloads:
        errors.append("缺少必填文件 theme.json")
    if errors:
        return ValidationReport(ok=False, errors=errors, warnings=warnings)

    try:
        manifest = json.loads(payloads["manifest.json"].decode("utf-8"))
        theme = json.loads(payloads["theme.json"].decode("utf-8"))
    except Exception as exc:
        return ValidationReport(ok=False, errors=[f"JSON 解析失败: {exc}"], warnings=warnings)

    asset_files = {k: v for k, v in payloads.items() if k not in ("manifest.json", "theme.json")}
    report = validate_manifest_and_theme(manifest, theme, asset_files=asset_files)
    report.warnings = warnings + report.warnings
    return report
