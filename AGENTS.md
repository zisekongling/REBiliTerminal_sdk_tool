# AGENTS.md — RE:哔哩终端插件开发 SDK (`REBiliTerminal_sdk_tool`)

本文件是面向 **AI Coding Agent**（Antigravity / Claude Code / Codex / Cursor 等）的权威操作手册。
使用本 SDK 开发、修改或审查 RE:哔哩终端插件时，请严格遵守以下约束。宿主仓库是 [`zisekongling/BiliTerminal-RE`](https://github.com/zisekongling/BiliTerminal-RE) 的 `appearance_system_refactoring` 分支（本地工程目录常叫 `ReBiliClient`，不是另一个 GitHub 仓库）。

## 1. 语言与交互约定

- 与用户交流、代码注释、主题名称/说明与文档默认使用**中文**。
- 遇到设计取舍（配色风格、目标页面范围、是否包含亮色或专属设置、是否推送真机）时，给出 2–3 个具体选项并标明推荐项，先确认再批量改动。

## 2. AI Agent 首选命令（全量支持 `--json` 机读）

所有 CLI 命令均可直接通过 `rebili-sdk`（安装后）或 `PYTHONPATH=src python -m rebili_sdk` 运行；**AI Agent 务必优先追加 `--json`** 以获得稳定结构化结果（退出码 `0` = 成功，`1` = 校验/执行失败，`2` = 参数错误）：

| 任务 | 推荐命令 |
| --- | --- |
| 查询最新宿主契约（页面/组件/动作/能力/bindTarget） | `rebili-sdk contracts --json` |
| 查询已落地与规划中的插件类型 | `rebili-sdk plugin list --json` |
| 初始化新主题插件（自动生成项目级 `AGENTS.md` + Schema） | `rebili-sdk theme init <dir> --id org.author.name --name "名称" --template modular --json` |
| 校验主题源码目录或 `.rebtheme` 包（含安全 + WCAG 对比度） | `rebili-sdk theme validate <dir_or_pkg> --json` |
| 编译（合并 `colors/`、`pages/` 等分拆目录）并打包 `.rebtheme` | `rebili-sdk theme build <dir> <out.rebtheme> --json` |
| 7 层解析与完整覆盖溯源（支持圆/方屏、明暗、页面作用域） | `rebili-sdk theme inspect <dir_or_pkg> --page video.detail --screen round_466 --json` |
| 对比两个主题或与内置默认主题的差异 | `rebili-sdk theme diff builtin.scheme.classic_terminal <dir_or_pkg> --json` |
| 生成离线多屏手表 HTML 预览与审计报告 | `rebili-sdk theme preview <dir_or_pkg> preview.html --json` |
| 启动本地交互式可视化手表 Studio（供用户浏览器实时调参） | `rebili-sdk theme studio <dir_or_pkg>` |
| ADB 列出设备并推送 `.rebtheme` 到手表/模拟器 | `rebili-sdk adb devices --json` / `rebili-sdk theme push <dir_or_pkg> --json` |

## 3. 内置 Skills（按任务场景加载）

本仓库在 `.agents/skills/` 下提供了 4 个面向不同开发阶段的 Skill，执行对应任务前请先读取其 `SKILL.md`：

| Skill | 路径 | 触发场景 |
| --- | --- | --- |
| `rebili-theme-author` | `.agents/skills/rebili-theme-author/SKILL.md` | 从零设计、编写、调优、分文件组织并打包 `.rebtheme` 主题插件 |
| `rebili-theme-review-audit` | `.agents/skills/rebili-theme-review-audit/SKILL.md` | 安全审查、WCAG 可读性审计、7 层覆盖溯源分析与跨版本差异对比 |
| `rebili-theme-device-debug` | `.agents/skills/rebili-theme-device-debug/SKILL.md` | 通过 ADB 推送到手表真机/模拟器、导入试用、安全恢复与崩溃排查 |
| `rebili-plugin-contracts` | `.agents/skills/rebili-plugin-contracts/SKILL.md` | 核对宿主公开页面/6 个组件/8 个动作/能力/20 个 `bindTarget` 及通用插件演进边界 |

## 4. 不可触碰的安全与协议红线

1. **纯数据，零可执行代码**：`.rebtheme` 内严禁出现 `.dex`、`.apk`、`.so`、`.jar`、`.class`、`.js`、`.lua`、`.sh`、`.bat`、`.ps1`、`.py`、`.exe` 等脚本或二进制。
2. **宿主契约以 `rebili-sdk contracts --json` 为唯一真源**：不要凭记忆拼 `pageId`、能力名或 `bindTarget`。
3. **禁止越权与破坏安全边界**：
   - 严禁覆盖伪装隔离页（`disguise.calculator`、`disguise.bluetooth`）；
   - 播放器页（`player.main`）受 `HOST_GUARD` 强制恒暗，不要试图在播放器启用亮色；
   - 严禁隐藏必留组件（`topbar_back`、`topbar_title`、`action_play`、`action_play_pause`）；
   - 严禁在首版主题中通过 `addActions` / `newEntries` 跨页新增功能入口；
   - 严禁让专属设置 `bindTarget` 指向 `global.*` 或 `prefs.*`；
   - 严禁写入账号凭据（`SESSDATA`、`bili_jct`、`DedeUserID`）或本机绝对路径（`C:\Users\`、`/storage/emulated/`、`/data/user/`）。
4. **手表端优先**：所有屏幕规则必须基于有效窗口 dp（`maxWidthDp` / `minWidthDp`）和形状（`round` / `square` / `rect`），**严禁使用物理 PPI**；正文对比度目标 ≥ 4.5:1，副文/按钮/链接 ≥ 3.0:1。
5. **同层冲突零容忍**：使用分拆目录（`colors/dark.json`、`pages/*.json` 等）时，同一语义路径不得在两份文件中重复赋值。
6. **不要编造未落地的插件类型**：目前 `appearance_system_refactoring` 分支仅正式落地 `theme`（`.rebtheme` Schema v1）；`playback-source`（播放源插件）与 `extension`（通用功能扩展插件）处于规划态，详见 `docs/plugin-architecture-roadmap.md`。

## 5. 修改本 SDK 自身代码时的验证要求

改动 `src/rebili_sdk/`、`schemas/` 或 `examples/` 后，必须运行全套单元测试且 100% 通过：

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```
