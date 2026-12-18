"""主题插件工程脚手架（AI Agent 友好：默认自带 `AGENTS.md` 与 VS Code JSON Schema 绑定）。"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from rebili_sdk.contracts import HOST_PAGES, ID_REGEX

TEMPLATES = ("minimal", "modular", "single-page", "component-mixin", "configurable")


def _project_agents_md(theme_id: str, name: str, template: str) -> str:
    return f"""# AGENTS.md — `{name}` (`{theme_id}`)

本目录是一个 **RE:哔哩终端（ReBiliClient）`.rebtheme` Schema v1** 主题插件工程（模板：`{template}`）。

## AI Agent 开发铁律

1. **绝不添加可执行代码**：本包必须是纯数据 ZIP（禁止 `.dex/.apk/.so/.js/.lua/.py/.sh` 等脚本或二进制）。
2. **先查宿主契约，不要凭记忆猜 ID**：运行 `rebili-sdk contracts --json` 获取对应版本的合法 `pageId`、6 个组件、8 个操作、可声明的宿主能力与 20 个实时 `bindTarget`。
3. **禁止越权行为**：
   - 禁止覆盖伪装隔离页（`disguise.calculator`、`disguise.bluetooth`）。
   - 禁止隐藏必留返回入口与关键操作（`topbar_back`、`topbar_title`、`action_play`、`action_play_pause`）。
   - 禁止跨页引入其他页面的功能入口（`addActions` / `newEntries`）。
   - 禁止专属设置绑定宿主全局键（`global.*` / `prefs.*`）。
   - 禁止写入个人路径（`C:\\Users\\`、`/storage/emulated/`）或账号凭据（`SESSDATA`、`bili_jct`）。
4. **手表小屏可读性优先**：暗色与亮色均须通过 WCAG 对比度审计（正文 ≥ 4.5:1，副文/按钮/链接 ≥ 3.0:1）；屏幕规则按有效窗口 dp（`maxWidthDp` / `minWidthDp`）匹配，严禁用物理 PPI。

## 标准开发与自验证闭环

每次修改 JSON 或资产后，依次执行以下机读命令直到 `ok: true` 且无高风险警告：

```bash
# 1. 静态协议 + 安全 + 资产魔数 + WCAG 对比度校验
rebili-sdk theme validate . --json

# 2. 查看 7 层合并结果与来源溯源（分别检查暗/亮、圆屏/方屏）
rebili-sdk theme inspect . --screen round_466 --json
rebili-sdk theme inspect . --screen rect_378x496 --light --json

# 3. 与内置默认主题对比差异
rebili-sdk theme diff builtin.scheme.classic_terminal . --json

# 4. 编译并打包为宿主可直接导入的 .rebtheme
rebili-sdk theme build . dist/{theme_id.split('.')[-1]}.rebtheme --json

# 5. （可选）启动本地手表可视化预览工作台
rebili-sdk theme studio .
```
"""


def _vscode_settings_json() -> dict[str, Any]:
    return {
        "json.schemas": [
            {
                "fileMatch": ["manifest.json"],
                "url": "https://raw.githubusercontent.com/zisekongling/REBiliTerminal_sdk_tool/main/schemas/manifest.schema.json",
            },
            {
                "fileMatch": ["theme.json"],
                "url": "https://raw.githubusercontent.com/zisekongling/REBiliTerminal_sdk_tool/main/schemas/theme.schema.json",
            },
        ]
    }


def init_theme_project(
    target_dir: str | Path,
    theme_id: str,
    name: str,
    author: str = "Theme Author",
    template: str = "minimal",
    page_id: str = "video.detail",
    agent_ready: bool = True,
    force: bool = False,
) -> dict[str, Any]:
    """初始化一个标准 `.rebtheme` 主题开发目录。"""
    if not ID_REGEX.match(theme_id) or theme_id.startswith("builtin."):
        return {
            "ok": False,
            "errors": [f"非法主题 ID `{theme_id}`：须为反向域名格式（如 org.example.ocean）且不可用 `builtin.` 前缀"],
        }
    if template not in TEMPLATES:
        return {"ok": False, "errors": [f"未知模板 `{template}`，可选: {', '.join(TEMPLATES)}"]}
    if template == "single-page" and (page_id not in HOST_PAGES or HOST_PAGES[page_id].isolated_theme):
        return {"ok": False, "errors": [f"页面 `{page_id}` 不存在或属于禁止覆盖的伪装隔离页"]}

    root = Path(target_dir)
    if root.exists() and any(root.iterdir()) and not force:
        return {"ok": False, "errors": [f"目标目录非空: {root}（如需覆盖请传入 --force）"]}

    root.mkdir(parents=True, exist_ok=True)
    created: list[str] = []

    def _write_json(rel: str, obj: Any) -> None:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(obj, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        created.append(rel)

    def _write_text(rel: str, content: str) -> None:
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")
        created.append(rel)

    if template == "minimal":
        _write_json(
            "manifest.json",
            {
                "schemaVersion": 1,
                "id": theme_id,
                "name": name,
                "author": author,
                "version": "1.0.0",
                "extends": "builtin.material3",
                "requires": ["colors.semantic"],
                "optional": [],
                "supportedScopes": ["global"],
            },
        )
        _write_json(
            "theme.json",
            {
                "colors": {
                    "primary": "#398BFF",
                    "secondary": "#24C8D8",
                    "link": "#66CCFF",
                },
                "shapes": {
                    "cardRadiusDp": "12dp",
                    "cardStrokeDp": "1dp",
                },
            },
        )

    elif template == "modular":
        _write_json(
            "manifest.json",
            {
                "schemaVersion": 1,
                "id": theme_id,
                "name": name,
                "author": author,
                "version": "1.0.0",
                "extends": "builtin.material3",
                "requires": ["colors.semantic", "shapes.radius", "settings.declarative"],
                "optional": ["effects.glass", "effects.ambient_glow"],
                "supportedScopes": ["global", "page"],
            },
        )
        _write_json(
            "theme.json",
            {
                "shapes": {
                    "cardRadiusDp": "12dp",
                    "buttonRadiusDp": "18dp",
                    "dialogRadiusDp": "14dp",
                    "cardStrokeDp": "1dp",
                },
                "typography": {
                    "pageTitleSp": "14sp",
                    "cardTitleSp": "13sp",
                    "lineSpacingMultiplier": 1.0,
                },
            },
        )
        _write_json(
            "colors/dark.json",
            {
                "primary": "#38BDF8",
                "primaryDark": "#0284C7",
                "primaryLight": "#7DD3FC",
                "secondary": "#818CF8",
                "background": "#0F172A",
                "surface": "#1E293B",
                "card": "#243247",
                "textPrimary": "#F1F5F9",
                "textSecondary": "#94A3B8",
                "onPrimary": "#082F49",
                "error": "#F87171",
                "link": "#7DD3FC",
            },
        )
        _write_json(
            "colors/light.json",
            {
                "primary": "#0284C7",
                "primaryDark": "#0369A1",
                "primaryLight": "#38BDF8",
                "secondary": "#4F46E5",
                "background": "#F1F5F9",
                "surface": "#F8FAFC",
                "card": "#FFFFFF",
                "textPrimary": "#0F172A",
                "textSecondary": "#475569",
                "onPrimary": "#FFFFFF",
                "error": "#DC2626",
                "link": "#0369A1",
            },
        )
        _write_json(
            "pages/video.detail.json",
            {
                "template": "compact",
                "shapes": {"cardRadiusDp": "10dp"},
            },
        )
        _write_json(
            "rules.json",
            [
                {
                    "id": "round_watch_radius",
                    "when": {"shape": "round"},
                    "apply": {"shapes": {"cardRadiusDp": "14dp"}},
                },
                {
                    "id": "compact_watch_title",
                    "when": {"maxWidthDp": 200},
                    "apply": {"typography": {"pageTitleSp": "12sp", "cardTitleSp": "11sp"}},
                },
                {
                    "id": "low_power_degrade",
                    "when": {"lowPowerOnly": True},
                    "apply": {"effects": {"glassEnabled": "@off", "ambientGlowEnabled": "@off"}},
                },
            ],
        )
        _write_json(
            "settings.json",
            [
                {"id": "sec_appearance", "title": "外观调节", "type": "section", "default": ""},
                {
                    "id": "accent_color",
                    "title": "强调主色",
                    "type": "color",
                    "default": "#38BDF8",
                    "bindTarget": "colors.primary",
                },
                {
                    "id": "card_radius",
                    "title": "卡片圆角",
                    "type": "slider",
                    "min": 0,
                    "max": 24,
                    "default": 12,
                    "unit": "dp",
                    "bindTarget": "shapes.cardRadiusDp",
                },
            ],
        )

    elif template == "single-page":
        _write_json(
            "manifest.json",
            {
                "schemaVersion": 1,
                "id": theme_id,
                "name": name,
                "author": author,
                "version": "1.0.0",
                "extends": "builtin.material3",
                "requires": ["scope.page", "layout.template"],
                "optional": [],
                "supportedScopes": ["page"],
            },
        )
        _write_json(
            "theme.json",
            {
                "pages": {
                    page_id: {
                        "template": "compact",
                        "colors": {"primary": "#00D2D3", "link": "#48DBFB"},
                        "shapes": {"cardRadiusDp": "12dp", "cardStrokeDp": "1dp"},
                    }
                }
            },
        )

    elif template == "component-mixin":
        _write_json(
            "manifest.json",
            {
                "schemaVersion": 1,
                "id": theme_id,
                "name": name,
                "author": author,
                "version": "1.0.0",
                "requires": ["scope.component", "shapes.radius", "shapes.stroke"],
                "optional": [],
                "supportedScopes": ["component"],
            },
        )
        _write_json(
            "theme.json",
            {
                "colors": {"card": "#232B3A"},
                "shapes": {"cardRadiusDp": "16dp", "cardStrokeDp": "1.5dp"},
            },
        )

    elif template == "configurable":
        _write_json(
            "manifest.json",
            {
                "schemaVersion": 1,
                "id": theme_id,
                "name": name,
                "author": author,
                "version": "1.0.0",
                "extends": "builtin.material3",
                "requires": ["settings.declarative", "colors.semantic", "shapes.radius"],
                "optional": ["effects.glass"],
                "supportedScopes": ["global"],
            },
        )
        _write_json(
            "theme.json",
            {
                "colors": {
                    "primary": "#7C5CFF",
                    "secondary": "#38BDF8",
                    "background": "#12131C",
                    "surface": "#1C1E2C",
                    "card": "#242738",
                    "textPrimary": "#F4F5FA",
                    "textSecondary": "#A6ACCD",
                    "onPrimary": "#FFFFFF",
                    "link": "#7DD3FC",
                },
                "shapes": {"cardRadiusDp": "12dp", "cardStrokeDp": "1dp"},
                "settings": [
                    {"id": "sec_main", "title": "主题自定义", "type": "section", "default": ""},
                    {
                        "id": "primary_hex",
                        "title": "主色调",
                        "type": "color",
                        "default": "#7C5CFF",
                        "bindTarget": "colors.primary",
                    },
                    {
                        "id": "card_radius",
                        "title": "卡片圆角",
                        "type": "slider",
                        "min": 0,
                        "max": 24,
                        "default": 12,
                        "unit": "dp",
                        "bindTarget": "shapes.cardRadiusDp",
                    },
                    {
                        "id": "enable_glass",
                        "title": "启用玻璃质感",
                        "type": "switch",
                        "default": "false",
                        "bindTarget": "effects.glassEnabled",
                    },
                    {
                        "id": "menu_style",
                        "title": "主菜单风格",
                        "type": "single_choice",
                        "options": ["icon", "text"],
                        "default": "icon",
                        "bindTarget": "components.menuStyle",
                    },
                ],
            },
        )

    if agent_ready:
        _write_text("AGENTS.md", _project_agents_md(theme_id, name, template))
        _write_json(".vscode/settings.json", _vscode_settings_json())

    return {
        "ok": True,
        "dir": str(root),
        "themeId": theme_id,
        "template": template,
        "agentReady": agent_ready,
        "createdFiles": sorted(created),
    }
