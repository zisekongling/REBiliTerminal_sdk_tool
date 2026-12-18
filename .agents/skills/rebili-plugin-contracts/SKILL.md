---
name: rebili-plugin-contracts
description: 查询与核对 RE:哔哩终端宿主插件契约（公开稳定 pageId、6 个组件、8 个操作、2 个 ExtensionSlot、宿主能力、20 个实时 bindTarget）以及主题插件、播放源插件、通用扩展插件的边界。当 AI Agent 需要确认 ID、能力支持或解释插件边界时触发。
---

# RE:哔哩终端宿主插件契约速查（AI Agent）

## 第一原则：实时机读，不要凭记忆拼写

永远优先执行以下命令获取本 SDK 版本对应的精确宿主契约：

```bash
rebili-sdk contracts --json
rebili-sdk plugin list --json
```

## 当前插件生态边界（`appearance_system_refactoring` 分支）

| 插件类型 | 状态 | 容器 / 代码权限 | 说明 |
| --- | --- | --- | --- |
| `theme` | **已正式落地（Schema v1）** | `.rebtheme` ZIP，**纯数据禁止任何代码** | 完整支持颜色/排版/形状/效果/单页/组件混搭/屏幕规则/8种声明式设置/声明式布局/静态资产 |
| `extension` | 规划中（宿主已预留四接口） | 尚未开放外部打包 | 宿主已预留 `PageRegistry` / `ComponentRegistry` / `ActionRegistry` / `ExtensionSlot`，落地后才允许新增页面、组件与跨页功能入口 |
| `playback-source` | 规划中（只读路线图） | 尚未开放外部打包 | 计划第一阶段先在 App 进程内建立 `VideoSource` / `SourceSession` / `PlaybackEngine`，不开放第三方 APK/DEX 加载 |

## 核心稳定 ID 速览

- **常见公开业务页（非完整清单）**：`home.recommend`、`video.detail`、`downloads.list`、`settings.appearance`、`menu.main`、`user.history`、`favorite.videos`、`message.center`、`search.main`、`dynamic.feed`、`reply.detail`、`user.profile`、`user.myspace`。
- **1 个强制恒暗页**：`player.main`（允许暗色覆写，亮色自动被 `HOST_GUARD` 拦截为暗色）。
- **2 个完全隔离伪装页**：`disguise.calculator`、`disguise.bluetooth`（严禁覆盖）。
- **4 个支持组件级混搭的组件**：`card`、`button`、`switch`、`video_card`（另有 `segmented_bar`、`dialog` 已登记样式属性）。
- **永久受保护组件（禁止隐藏）**：`topbar_back`、`topbar_title`、`action_play_pause`（以及 `video.detail` 的 `action_play`）。
- **20 个实时生效的 `settings[].bindTarget`**：
  - 颜色（8）：`colors.primary`、`colors.secondary`、`colors.background`、`colors.surface`、`colors.card`、`colors.textPrimary`、`colors.textSecondary`、`colors.link`
  - 形状（3）：`shapes.cardRadiusDp`、`shapes.buttonRadiusDp`、`shapes.cardStrokeDp`
  - 排版（4）：`typography.pageTitleSp`、`typography.cardTitleSp`、`typography.lineSpacingMultiplier`、`typography.fontAsset`
  - 效果（3）：`effects.glassEnabled`、`effects.ambientGlowEnabled`、`effects.backgroundAsset`
  - 组件（2）：`components.menuStyle`、`components.videoCardStyle`

## 多文件分拆目录编译约定

宿主当前 `ThemePackageCodec` 读取根目录 `manifest.json` + `theme.json`。
使用本 SDK 时，作者仍可按模块化目录组织源码，`rebili-sdk theme build` 会在编译期严格检测同层路径冲突并自动合并为宿主可直接导入的标准 `theme.json`：

- `colors/dark.json` → `theme.colors`
- `colors/light.json` → `theme.light.colors`
- `pages/<pageId>.json` → `theme.pages.<pageId>`
- `components/*.json` → `theme.components`
- `rules.json` / `rules/*.json` → `theme.rules`
- `settings.json` / `settings/*.json` → `theme.settings`
- `icons.json` → `theme.icons`
