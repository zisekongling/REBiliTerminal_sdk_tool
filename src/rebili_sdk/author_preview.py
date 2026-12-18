"""纯离线作者模拟器：分开报告「能否导入」与「此屏幕/状态是否启用某控件」。"""
from __future__ import annotations

from dataclasses import dataclass
import json
from typing import Any

from rebili_sdk.tokens import SCREEN_PRESETS, ScreenProfile


@dataclass(frozen=True)
class Fixture:
    label: str
    title: str
    detail: str
    controls: tuple[str, ...]


# 固定的虚构文案；不调用系统登录态、网络、媒体播放器或消息存储。
STATES = {
    "normal": Fixture("常规", "示例内容", "演示数据 · 02:10 / 04:00", ("播放", "更多")),
    "guest": Fixture("访客", "尚未登录", "仅显示访客可见的示例内容", ("浏览", "返回")),
    "offline": Fixture("断网", "当前离线", "没有网络连接 · 此处不会发起请求", ("重试", "返回")),
    "provider-missing": Fixture("未安装示例扩展", "原生界面", "未提供示例区域 · 不模拟真实模块", ("返回",)),
    "empty": Fixture("空内容", "还没有内容", "示例列表有 0 项", ("返回",)),
    "loading": Fixture("加载中", "正在载入…", "等待内容 · 暂无可用进度", ("返回",)),
    "long-title": Fixture("长标题", "一段用来检查小圆屏换行与裁切的虚构超长标题：从海面出发直到最远处的星光", "请检查返回入口是否仍可见", ("播放", "更多")),
    "locked": Fixture("播放锁定", "播放器已锁定", "原生解锁入口；主题操作暂停", ("原生解锁",)),
}
VIEWPORTS = {**SCREEN_PRESETS, "landscape_496x378": ScreenProfile("rect", 496, 378, 320)}
DEFAULT_SCREENS = (("暗色 · 圆屏 466", "round_466", False), ("亮色 · 圆屏 466", "round_466", True),
                   ("暗色 · 方屏 378×496", "rect_378x496", False), ("低功耗紧凑圆屏", "compact_round_low_power", False))


def analyze(manifest: dict, theme: dict, assets: dict[str, bytes], inventory: dict, page: str | None,
            state: str, screens: list[str]) -> dict[str, Any]:
    """仅对已通过 SDK 校验的主题调用；整包按目标清单诊断，即使屏幕未选中该页。"""
    rows: list[dict] = []
    pages, surfaces = inventory["pages"], inventory["surfaces"]
    caps = set(inventory["capabilities"])
    rejected = False
    omitted = 0

    def emit(result: str, code: str, target: str, control: str = "", screen: str = "") -> None:
        nonlocal rejected, omitted
        if result == "reject":
            rejected = True
        if (".ext." in target or target.startswith("ext.")) and not target.endswith("ext.example.catalog"):
            target = "external-provider"
        if len(rows) < 1024:
            rows.append({"result": result, "code": code, "target": target, "control": control, "screen": screen})
        else:
            omitted += 1

    if isinstance(manifest.get("extends"), str) and not manifest["extends"].startswith("builtin."):
        emit("not-simulated", "external-parent", "manifest")
    if manifest["schemaVersion"] != inventory["themeSchema"]:
        emit("reject", "schema-version", "manifest")
    for key, result in (("requires", "reject"), ("optional", "static-fallback")):
        for cap in manifest.get(key, []):
            if cap not in caps:
                emit(result, "missing-" + key, "manifest", cap)
    for pid, override in (theme.get("pages") or {}).items():
        contract = pages.get(pid)
        if not contract:
            emit("reject", "unregistered-page", pid)
            continue
        if (template := override.get("template")) and template not in contract["templates"]:
            emit("reject", "unknown-template", pid, template)
        for ctrl in override.get("hiddenComponents") or ():
            if ctrl in contract["required"]:
                emit("reject", "required-control", pid, ctrl)
        for action in override.get("addActions") or ():
            if action not in contract["actions"]:
                emit("reject", "unauthorized-action", pid, action)
    for target, path in (theme.get("layouts") or {}).items():
        doc = json.loads(assets[path])
        surface = surfaces.get(target)
        nodes = [("root", doc.get("root", doc))]
        controls = []
        while nodes:
            loc, node = nodes.pop()
            kind = node["type"].strip().lower()
            action = (node.get("action") or "").strip()
            if kind not in inventory["nodes"]:
                emit("reject", "unknown-node", target, loc + ":" + kind)
            if action and action not in (surface["actions"] if surface else inventory["actions"]):
                # 未登记的挂载点没有声明专属动作，不能宣称宿主支持。
                emit("reject", "unknown-action", target, loc + ":" + action)
            if action or kind in ("seek", "slot") or node.get("bind") == "menu.label":
                controls.append((loc, action or node.get("slot") or node.get("bind") or kind, kind == "seek" or action in
                                 ("@player/seek_back", "@player/seek_forward")))
            nodes.extend((loc + "." + str(i), v) for i, v in reversed(list(enumerate(node.get("children") or []))))
        if not surface:
            if page in (None, target):
                emit("not-simulated", "no-surface-model", target)
            continue
        if surface["requires"] not in manifest.get("requires", []):
            emit("reject", "surface-needs-requires", target, surface["requires"])
        if page and page != surface["page"]:
            continue
        for preset in dict.fromkeys(screens):
            shape = VIEWPORTS[preset].shape
            if shape not in surface["shapes"]:
                result, code = "native-fallback", "screen-shape"
            elif state == "provider-missing" and surface["page"] == "ext.example.catalog":
                result, code = "native-fallback", "no-provider"
            elif state == "locked" and target == "player.hud":
                result, code = "native-fallback", "native-lock-overlay"
            elif state == "empty" and target == "menu.surface":
                result, code = "native-fallback", "no-menu-entries"
            else:
                result, code = "supported", "declared-surface"
            emit(result, code, target, screen=preset)
            for loc, action, seek in controls:
                if result == "supported" and state == "loading" and seek and target == "player.hud":
                    emit("disabled", "media-not-prepared", target, loc + ":" + action, preset)
                else:
                    emit(result, code, target, loc + ":" + action, preset)
    if page and page not in pages and page not in inventory.get("syntheticPages", []):
        emit("not-simulated", "no-public-preview", page)
    return {"importDecision": "reject" if rejected else "compatible", "diagnostics": rows, "omitted": omitted}


REASONS = {
    "external-parent": "缺少外部父主题的内容，本次不推断继承布局",
    "schema-version": "协议版本不一致", "missing-requires": "缺少必需能力，整包不能导入",
    "missing-optional": "缺少可选能力，保留静态外观", "unregistered-page": "目标宿主未登记此页面",
    "unknown-template": "目标页不支持此模板", "required-control": "禁止隐藏宿主必留控件",
    "unauthorized-action": "操作不属于此页面", "unknown-node": "目标宿主不支持此节点",
    "unknown-action": "目标宿主不支持此动作", "surface-needs-requires": "未显式声明此挂载点的必需能力",
    "no-surface-model": "未模拟这个布局挂载点，是否实际挂载需在终端验证",
    "screen-shape": "此屏形使用原生界面", "native-lock-overlay": "锁定态交由原生解锁层",
    "no-menu-entries": "菜单没有可显示项，保留原生菜单", "media-not-prepared": "未就绪，跳转时间不可用",
    "no-provider": "虚构提供方未安装，保持原生界面；不会按包名查找扩展",
    "declared-surface": "此形状/状态可使用已声明的挂载点", "no-public-preview": "所选清单未公开此页面",
}
_ACTION_LABELS = {
    "@player/back": "返回", "@player/toggle": "播放/暂停", "@player/seek_back": "快退",
    "@player/seek_forward": "快进", "@player/lock": "锁定", "@player/more": "更多", "@player/loop": "循环",
    "@player/speed": "倍速", "@player/quality": "画质", "@player/danmaku": "弹幕",
    "@player/volume_up": "音量＋", "@player/volume_down": "音量－", "seek": "进度", "menu.label": "示例菜单项",
}


def sample_controls(fixture: Fixture, page: str | None, preset: str, analysis: dict) -> tuple[str, ...]:
    if analysis["importDecision"] == "reject":
        return ("不应用此主题",)
    if page not in ("player.main", "menu.main"):
        return fixture.controls
    target = "player.hud" if page == "player.main" else "menu.surface"
    relevant = [r for r in analysis["diagnostics"] if r["target"] == target and r["screen"] == preset]
    if any(r["result"] == "native-fallback" for r in relevant):
        return fixture.controls if fixture is STATES["locked"] else ("宿主原生控件",)
    labels = []
    for row in relevant:
        if row["control"]:
            action = row["control"].split(":", 1)[-1]
            labels.append(_ACTION_LABELS.get(action, action) + ("（不可用）" if row["result"] == "disabled" else ""))
    return tuple(dict.fromkeys(labels)) or fixture.controls
