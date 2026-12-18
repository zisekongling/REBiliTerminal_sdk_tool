"""原生结构示意预览：只绘制 SDK 自带假数据，不查询设备上安装的模块或任何真实页面。"""
from __future__ import annotations

import json
from pathlib import Path

from rebili_sdk.native_frame import PAGES, PREFIX, PROVIDER
from rebili_sdk.packager import load_theme_source


def frame_preview(source, out_svg, page, provider_present=False):
    if page not in PAGES and not PROVIDER.fullmatch(page):
        return {"ok": False, "errors": ["指定页不在原生外框契约内"]}
    report, files = load_theme_source(source)
    if not report.ok:
        return {"ok": False, "errors": report.errors, "warnings": report.warnings}
    target = PREFIX + page
    rel = ((report.theme or {}).get("layouts") or {}).get(target)
    enabled = bool(rel) and (page in PAGES or provider_present)
    model = json.loads(files[rel])["root"] if enabled else {}
    bottom = bool(model) and model["children"][0]["slot"] == "body"
    header = next((n for n in model.get("children", []) if n["slot"] == "header"), {})
    x = 16 + int(model.get("paddingHDp", 0))
    align = header.get("gravity", "start")
    inset = x + 6 + int(header.get("paddingHDp", 0))
    anchor, title_x = {"start": ("start", inset), "center": ("middle",112), "end": ("end",224-inset)}[align]
    height = max(32, int(header.get("minHeightDp", 32)))
    y = 208 - height if bottom else 16
    body_y = 30 if bottom else 26 + height
    palette = {"$background": "#182030", "$surface": "#2d3748", "$card": "#43536b"}
    bg = palette.get(model.get("bg"), "#182030")
    band = palette.get(header.get("bg"), "#2d3748")
    # 固定标签和调色板；不插入主题文案、账号数据或可执行内容。
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="224" height="224" viewBox="0 0 224 224" role="img">
<title>原生外框示意（合成数据）</title><rect width="224" height="224" rx="18" fill="{bg}"/>
<rect x="{x}" y="{y}" width="{224-2*x}" height="{height}" rx="5" fill="{band}"/>
<text x="{title_x}" y="{y+height//2+5}" text-anchor="{anchor}" fill="white">‹ 示例页面</text>
"""
    for i in range(3):
        svg += f'<rect x="{x}" y="{body_y+32*i}" width="{224-2*x}" height="22" rx="5" fill="#526277"/>\n'
    svg += "</svg>\n"
    path=Path(out_svg)
    if path.suffix.lower() != ".svg":
        return {"ok": False, "errors": ["预览输出必须为 .svg 文件"]}
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(svg,encoding="utf-8")
    return {"ok": True, "output":str(path),"source":"synthetic-only","nativeFallback":not enabled,
            "headerEdge":"bottom" if bottom else "top", "headerGravity":align, "extraHorizontalDp":model.get("paddingHDp",0),
            "note":"原生结构示意；未联网、未读取设备；颜色为示意，真实手表手感需另测。"}
