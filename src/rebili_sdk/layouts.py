"""Layout DSL v2 文件契约（对应宿主 ThemePackageCodec、ThemeLayoutParser）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from rebili_sdk.list_surface import validate_list_surface
from rebili_sdk.native_frame import validate_native_frame
from rebili_sdk.menu_surface import validate_menu_surface
from rebili_sdk.player_hud import HUD_ACTIONS, HUD_TARGET, validate_hud_layout
from rebili_sdk.contracts import (
    HOST_PAGES, MAX_TOTAL_UNCOMPRESSED_BYTES, MAX_ZIP_ENTRIES, SENSITIVE_TOKENS,
)

MAX_LAYOUT_BYTES = 256 * 1024
MAX_DEPTH = 12
MAX_NODES = 80
MAX_CHILDREN = 32

DSL_NODE_TYPES = frozenset({
    "column", "row", "stack", "grid", "radial", "card", "text", "image", "svg", "button", "spacer", "slot",
})
DSL_ACTIONS = frozenset({
    "@action/back", "@action/open_menu", "@action/open_search", "@action/open_recommend",
    "@action/open_history", "@action/open_downloads", "@action/open_dynamic",
    "@action/open_myspace", "@action/open_settings", "@action/open_theme_manager", "@action/refresh",
})


def _safe_path(path: Any, prefix: str, suffix: str, *, ignore_case: bool = False) -> bool:
    return (
        isinstance(path, str) and path == path.strip() and path.startswith(prefix)
        and (path.lower() if ignore_case else path).endswith(suffix)
        and ".." not in path and "\\" not in path and "\x00" not in path
        and ":" not in path and all(part not in ("", ".") for part in path.split("/"))  # Windows 上也必须是相对路径
    )


def _layout_refs(overrides: Any, errors: list[str]) -> dict[str, str]:
    if not isinstance(overrides, dict):
        errors.append("theme.layouts 必须是 {目标 ID: 布局相对路径} 对象")
        return {}
    if len(overrides) > MAX_ZIP_ENTRIES:
        errors.append(f"theme.layouts: 每个包最多支持 {MAX_ZIP_ENTRIES} 个目标映射")
        return {}
    refs = {}
    for target, path in overrides.items():
        if not isinstance(target, str) or not target.strip() or target != target.strip():
            errors.append(f"theme.layouts: 非法目标 ID {target!r}")
        elif not _safe_path(path, "layouts/", ".json"):
            errors.append(f"layouts[{target}]: 必须是 layouts/ 下的安全 .json 相对路径，实际 {path!r}")
        elif (page := HOST_PAGES.get(target)) and page.isolated_theme:
            errors.append(f"layouts[{target}]: 独立隔离页面不可覆盖")
        else:
            refs[target] = path
    return refs


def collect_layout_files(src: Path, overrides: Any, errors: list[str]) -> dict[str, bytes]:
    """仅收集 theme.layouts 显式引用的文件；不跟随任何符号链接。"""
    paths = set(_layout_refs(overrides, errors).values())
    if len(paths) + 2 > MAX_ZIP_ENTRIES:
        errors.append("布局文件数量超过 ZIP 条目上限")
        return {}
    files: dict[str, bytes] = {}
    total = 0
    for rel in sorted(paths):
        path = src / rel
        if any((src / p).is_symlink() for p in (Path(rel), *Path(rel).parents)):
            errors.append(f"{rel}: 布局路径不可包含符号链接")
            continue
        try:
            if not path.is_file():
                errors.append(f"{rel}: 声明的布局文件不存在")
                continue
            with path.open("rb") as stream:
                data = stream.read(MAX_LAYOUT_BYTES + 1)
        except OSError as exc:
            errors.append(f"{rel}: 无法读取布局 ({exc})")
            continue
        if len(data) > MAX_LAYOUT_BYTES:
            errors.append(f"{rel}: 布局超过 {MAX_LAYOUT_BYTES} 字节")
            continue
        total += len(data)
        if total > MAX_TOTAL_UNCOMPRESSED_BYTES:
            errors.append("布局文件总体积超过 ZIP 解包上限")
            break
        files[rel] = data
    return files


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"字段重复: {key}")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError(f"非法 JSON 数值: {value}")


def _validate_document(
    doc: Any, *, target: str, path: str, asset_files: dict[str, bytes],
    errors: list[str], capabilities: Iterable[str], settings: Any = None,
) -> None:
    """宿主的 Layout DSL 1..2 共用同一组节点及动作；未知行为不能随包放行。"""
    if not isinstance(doc, dict):
        errors.append(f"{path}: 布局必须是 JSON 对象")
        return
    version = doc.get("dslVersion", 2)
    if type(version) is not int or version not in (1, 2):
        errors.append(f"{path}: 不支持的 dslVersion {version!r}")
        return
    errors.extend(f"layouts[{target}] ({path}): {msg}" for msg in
                  validate_hud_layout(doc, target, capabilities, settings))
    errors.extend(f"layouts[{target}] ({path}): {msg}" for msg in validate_menu_surface(doc, target, capabilities))
    errors.extend(f"layouts[{target}] ({path}): {msg}" for msg in validate_list_surface(doc, target, capabilities))
    errors.extend(f"layouts[{target}] ({path}): {msg}" for msg in validate_native_frame(doc, target, capabilities))
    node_types = DSL_NODE_TYPES | {"seek"} if target == HUD_TARGET else DSL_NODE_TYPES
    actions = HUD_ACTIONS if target == HUD_TARGET else DSL_ACTIONS
    count = 0

    def walk(node: Any, depth: int, label: str) -> None:
        nonlocal count
        if count >= MAX_NODES:
            if count == MAX_NODES:
                errors.append(f"{path}: 节点总数超过 {MAX_NODES}")
                count += 1
            return
        count += 1
        if depth > MAX_DEPTH:
            errors.append(f"{label}: 节点深度超过 {MAX_DEPTH}")
            return
        if not isinstance(node, dict):
            errors.append(f"{label}: 节点必须是对象")
            return
        kind = node.get("type")
        if not isinstance(kind, str) or kind.strip().lower() not in node_types:
            errors.append(f"{label}: 不支持的节点类型 {kind!r}")
            return
        action = node.get("action", "")
        if not isinstance(action, str) or (action.strip() and action.strip() not in actions):
            errors.append(f"{label}: 不允许的宿主动作 {action!r}")
        if kind.strip().lower() == "slot":
            slot = node.get("slot")
            if not isinstance(slot, str) or not slot.strip():
                errors.append(f"{label}: slot 节点必须声明非空 slot ID")
        svg = node.get("svgAsset", "")
        if svg != "":
            if not _safe_path(svg, "assets/icons/", ".svg", ignore_case=True):
                errors.append(f"{label}: 非法 svgAsset 相对路径 {svg!r}")
            elif svg not in asset_files:
                errors.append(f"{label}: 引用的 SVG 文件不存在: {svg}")
        children = node.get("children", [])
        if not isinstance(children, list):
            errors.append(f"{label}: children 必须是数组")
        elif len(children) > MAX_CHILDREN:
            errors.append(f"{label}: 每个节点最多 {MAX_CHILDREN} 个直接子节点")
        else:
            for i, child in enumerate(children):
                walk(child, depth + 1, f"{label}.children[{i}]")

    walk(doc.get("root", doc), 1, f"layouts[{target}] ({path}):root")


def validate_layouts(
    overrides: Any, asset_files: dict[str, bytes] | None, errors: list[str], *,
    capabilities: Iterable[str] = (), settings: Any = None,
) -> None:
    refs = _layout_refs(overrides, errors)
    if asset_files is None:  # 单独校验 metadata 时没有文件表；build/validate ZIP 总是传字典（可空）。
        return
    targets: dict[str, list[str]] = {}
    for target, path in refs.items():
        targets.setdefault(path, []).append(target)
    # 读取别处生成的包时，校验额外携带的布局也是有限、非执行的数据。
    for path in asset_files:
        if path.startswith("layouts/") and path not in targets:
            if _safe_path(path, "layouts/", ".json"):
                targets[path] = [""]
            else:
                errors.append(f"{path}: layouts/ 下只支持安全的 .json 相对路径")
    for path, names in targets.items():
        data = asset_files.get(path)
        if data is None:
            errors.append(f"layouts[{names[0]}]: 声明的布局文件不存在: {path}")
            continue
        if len(data) > MAX_LAYOUT_BYTES:
            errors.append(f"{path}: 布局超过 {MAX_LAYOUT_BYTES} 字节")
            continue
        try:
            text = data.decode("utf-8")
            doc = json.loads(text, object_pairs_hook=_unique_keys, parse_constant=_invalid_constant)
        except (ValueError, RecursionError) as exc:
            errors.append(f"{path}: 布局 JSON 解析失败 ({exc})")
            continue
        if any(token in text for token in SENSITIVE_TOKENS):
            errors.append(f"{path}: 布局含敏感信息或本机绝对路径")
            continue
        for target in names:
            _validate_document(doc, target=target, path=path, asset_files=asset_files,
                               errors=errors, capabilities=capabilities, settings=settings)
