# REBiliTerminal SDK Tool (`rebili-sdk`)

面向 **RE:哔哩终端（ReBiliClient）** 的官方插件开发 SDK，对应宿主仓库 [`zisekongling/BiliTerminal-RE`](https://github.com/zisekongling/BiliTerminal-RE) 的 `appearance_system_refactoring` 分支；**零第三方依赖**（仅需 Python 3.10+），专为 **AI Coding Agent 协作开发**与手表主题作者打造。

## 核心能力

- **AI Agent-First 开箱即用**：
  - 仓库自带权威 [`AGENTS.md`](AGENTS.md) 与 4 个标准化 Agent Skills（`.agents/skills/`），适配 Antigravity / Claude Code / Codex / Cursor 等主流 AI Agent；
  - 所有 CLI 命令支持 `--json` 机读输出与标准退出码，提供 `rebili-sdk contracts --json` 一键读取宿主契约单一真源；
  - `rebili-sdk theme init` 默认为新主题工程自动生成专属 `AGENTS.md` 与 `.vscode/settings.json`（JSON Schema 自动补全）。
- **`.rebtheme` Schema v1 全链路工具**：
  - **多文件源码编译器**：支持极简双文件或模块化目录（`colors/dark.json`、`colors/light.json`、`pages/<pageId>.json`、`components/*.json`、`rules.json`、`settings.json`、`icons.json`），编译期严格检测同层键冲突并输出宿主 100% 直接兼容的确定性 `.rebtheme` 包；
  - **宿主同款安全校验 + WCAG 对比度审计**：完整复刻宿主 `ThemeValidator` / `ThemeAssetManager` / `ThemeSettingsStore` 规则（ZIP 防护、魔数检验、图片像素上限、继承环/深度、16 页面与必留组件边界、敏感信息脱敏、WCAG 2.1 可读性审计）；
  - **7 层解析引擎与完整溯源（`inspect` / `diff`）**：复刻宿主 `ThemeResolver`（`HOST_DEFAULT → PARENT_THEME → CURRENT_THEME → COMPONENT_MIXIN → SCREEN_RULE → USER_OVERRIDE → HOST_GUARD`），输出每个令牌的 `TracedValue` 来源链；
  - **本地手表可视化预览 Studio（`studio` / `preview`）**：零依赖内置 Web 工作台，支持圆屏 466×466 / 方屏 378×496 / 低功耗紧凑圆屏切换、暗/亮模式、播放器恒暗与伪装隔离测试、主题专属设置实时滑块调参、点击令牌查 7 层溯源与一键导出 `.rebtheme`；
  - **ADB 真机/模拟器调试桥（`adb devices` / `theme push`）**：一键编译校验并推送到手表/模拟器（支持普通版与共存版）。
- **通用插件扩展位预留（`plugin list`）**：架构上已预留 `playback-source`（播放源插件）与 `extension`（通用功能扩展插件）注册模型，并严格标明当前宿主落地边界。

## 快速开始

### 安装（Python 3.10+，零外部依赖）

```bash
git clone https://github.com/zisekongling/REBiliTerminal_sdk_tool.git
cd REBiliTerminal_sdk_tool
pip install -e .
```

也可不安装直接运行：

```bash
PYTHONPATH=src python -m rebili_sdk --help
```

### 5 分钟开发并预览一套主题插件

```bash
# 1. 创建模块化明暗主题工程（自动附带 AGENTS.md 与 VS Code Schema）
rebili-sdk theme init my-ocean \
  --id org.example.ocean \
  --name "深海星辰" \
  --author "你的名字" \
  --template modular

# 2. 安全校验 + WCAG 对比度审计
rebili-sdk theme validate my-ocean --json

# 3. 启动本地交互式手表预览 Studio（浏览器实时调参、切圆/方屏、查 7 层溯源）
rebili-sdk theme studio my-ocean

# 4. 编译并打包为确定性 .rebtheme 文件
rebili-sdk theme build my-ocean dist/ocean.rebtheme --json

# 5. 一键推送到已连接的手表或模拟器
rebili-sdk theme push dist/ocean.rebtheme --json
```

## 文档与规范索引

| 文档 | 内容 |
| --- | --- |
| [`AGENTS.md`](AGENTS.md) | AI Agent 核心约束、命令速查与 Skills 路由 |
| [`docs/ai-agent-workflow.md`](docs/ai-agent-workflow.md) | AI Agent 协作开发与 `--json` 自修复闭环指南 |
| [`docs/rebtheme-protocol-v1.md`](docs/rebtheme-protocol-v1.md) | `.rebtheme` Schema v1 精确协议规范（严格对齐宿主源码） |
| [`docs/host-contracts.md`](docs/host-contracts.md) | 宿主 16 页面 / 6 组件 / 8 动作 / 2 插槽 / 12 能力 / 20 `bindTarget` 参考 |
| [`docs/plugin-architecture-roadmap.md`](docs/plugin-architecture-roadmap.md) | 主题插件、通用扩展与播放源插件演进边界 |
| [`examples/`](examples/) | 11 套参考工程（含多文件主题、两种独立播放器 HUD 与普通环形菜单） |
| [`schemas/`](schemas/) | `manifest.schema.json` 与 `theme.schema.json`（Draft 2020-12） |

### 让插件作者自行编写播放器控制层

[HUD 协议与安全边界](docs/player-hud-v1.md)。对比 [轨道布局 + 普通页面环形菜单](examples/09-orbit-controls/) 与 [文字行播放器](examples/10-linear-controls/)：主题 ID、布局树、配色和操作区都来自各自的包；播放、定位、锁定仍由终端执行。

```sh
rebili-sdk theme validate examples/09-orbit-controls --json
rebili-sdk theme build examples/09-orbit-controls orbit.rebtheme --json
rebili-sdk theme build examples/10-linear-controls linear.rebtheme --json
```

[弹窗示例](examples/13-dialog-presentation/) 使用 `dialog.presentation_v1` 声明阅读区、选择列表、分享图标与单键关闭。详见[原生弹窗插槽](docs/dialog-presentation-v1.md)。

[动态主菜单示例](examples/11-dynamic-menu/) 使用 `menu.surface_v1`：显示终端当前真正启用的入口，按用户设置和当前登录状态分页；不写 Activity 名称。详见[菜单合同](docs/menu-surface-v1.md)。

## 单元测试

```bash
PYTHONPATH=src python -m unittest discover -s tests -v
```

应用内反馈（横幅、胶囊与可选前台未读入口）：见[提示契约](docs/in-app-notice-v1.md)及[可打包示例](examples/14-in-app-notice)。

[会话内输入工具示例](examples/15-message-composer/) 使用 [message.composer_v1](docs/message-composer-v1.md) 自定义私信输入区的布局和工具顺序，保留原生编辑器、选图和发送逻辑。
