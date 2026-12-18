# AI Agent 协作开发指南

本 SDK 专为 **AI Coding Agent 为主**的现代开发工作流设计。无论你使用 Antigravity、Claude Code、Codex 还是 Cursor，都可以通过以下方式获得零摩擦的闭环体验。

## 1. 自动发现与上下文注入

- **仓库级入口**：根目录 [`AGENTS.md`](../AGENTS.md) 提供了命令总表、安全红线和验证标准，主流 AI Agent 打开仓库即可自动加载。
- **按需加载的 4 个 Skills**（位于 `.agents/skills/`）：
  1. `rebili-theme-author`：创建/设计/编译 `.rebtheme` 主题插件；
  2. `rebili-theme-review-audit`：安全审查、WCAG 对比度审计、7 层溯源与版本差异；
  3. `rebili-theme-device-debug`：ADB 推包与真机/模拟器 L1/L2 回归验证；
  4. `rebili-plugin-contracts`：宿主公开页面/6 组件/8 动作/能力/20 `bindTarget` 契约速查。
- **新建主题自带项目级 `AGENTS.md`**：执行 `rebili-sdk theme init ...` 时，SDK 默认会在新建主题工程内生成专属 `AGENTS.md` 与 `.vscode/settings.json`（JSON Schema 绑定）。把新建工程单独发给任意 AI Agent 也能直接理解全部约束。

## 2. 推荐 AI Agent 自修复闭环

```bash
# Step 1: 实时查询宿主契约（零猜测）
rebili-sdk contracts --json

# Step 2: 修改主题源码后，执行安全 + 协议 + WCAG 对比度全量检查
rebili-sdk theme validate ./my-theme --json

# Step 3: 验证暗/亮/圆屏/方屏/低功耗/播放器/伪装页 7 层溯源
rebili-sdk theme inspect ./my-theme --screen round_466 --json
rebili-sdk theme inspect ./my-theme --screen compact_round_low_power --json

# Step 4: 编译并输出确定性 .rebtheme + 离线预览报告
rebili-sdk theme build ./my-theme ./dist/my-theme.rebtheme --json
rebili-sdk theme preview ./my-theme ./dist/preview.html --json
```

## 3. 让人类与 AI 各司其职

- **AI 负责（L0 + L1）**：查契约、生成多文件色板、验证 WCAG 对比度、校验 ZIP 安全/魔数/防越权、核对 7 层溯源与差异对比、通过 ADB 推包并检查日志。
- **人类负责（L2）**：打开 `rebili-sdk theme studio ./my-theme` 或在手表真机试用，决定审美风格、圆屏边缘视觉舒适度与微调方向。
