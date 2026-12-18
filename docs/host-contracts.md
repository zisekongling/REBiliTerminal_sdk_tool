# 宿主插件契约参考（`appearance_system_refactoring`）

> 实时机读版本请执行：`rebili-sdk contracts --json`

## 1. 稳定页面（`PageRegistry`）

下表列出常见页面。完整公开列表运行 `rebili-sdk contracts --author-inventory`；同名页面不代表每个控件都可重写。

| `pageId` | 模块 | 显示名 | 约束 | 允许模板 | 必留组件 |
| --- | --- | --- | --- | --- | --- |
| `home.recommend` | `home` | 首页推荐 | 普通 | `default`, `compact`, `grid` | `topbar_back` |
| `video.detail` | `video` | 视频详情 | 普通 | `default`, `compact` | `topbar_back`, `action_play` |
| `downloads.list` | `local` | 离线缓存列表 | 普通 | `default`, `compact` | `topbar_back` |
| `settings.appearance` | `settings` | 外观设置 | 普通 | `default` | `topbar_back` |
| `menu.main` | `navigation` | 主菜单 | 普通 | `default`, `compact` | `topbar_back` |
| `user.history` | `user` | 历史记录 | 普通 | `default`, `compact` | `topbar_back` |
| `favorite.videos` | `user` | 收藏夹视频 | 普通 | `default`, `compact` | `topbar_back` |
| `message.center` | `message` | 消息中心 | 普通 | `default` | `topbar_back` |
| `search.main` | `search` | 搜索主页 | 普通 | `default`, `compact` | `topbar_back` |
| `dynamic.feed` | `dynamic` | 动态列表 | 普通 | `default`, `compact` | `topbar_back` |
| `reply.detail` | `reply` | 评论详情 | 普通 | `default` | `topbar_back` |
| `user.profile` | `user` | 用户主页 | 普通 | `default` | `topbar_back` |
| `user.myspace` | `user` | 个人空间 | 普通 | `default` | `topbar_back` |
| `player.main` | `playback` | 播放器 | **强制恒暗** | `default` | `topbar_back`, `action_play_pause` |
| `disguise.calculator` | `disguise` | 计算器伪装页 | **完全隔离（禁覆盖）** | `default` | — |
| `disguise.bluetooth` | `disguise` | 蓝牙伪装页 | **完全隔离（禁覆盖）** | `default` | — |

## 2. 6 个登记组件（`ComponentRegistry`）

| `componentId` | 支持组件混搭 | 样式属性 |
| --- | --- | --- |
| `card` | 是 | `cardColor`, `cardRadiusDp`, `cardStrokeDp`, `cardElevationDp` |
| `button` | 是 | `primaryColor`, `onPrimaryColor`, `buttonRadiusDp` |
| `switch` | 是 | `switchWidgetKind`, `primaryColor` |
| `video_card` | 是 | `videoCardStyle`, `cardRadiusDp`, `cardStrokeDp`, `cardTitleSp` |
| `segmented_bar` | 否 | `primaryColor`, `textPrimaryColor`, `textSecondaryColor` |
| `dialog` | 否 | `surfaceColor`, `onSurfaceColor`, `errorColor`, `dialogRadiusDp` |

## 3. 已知宿主能力（`requires` / `optional`）

`colors.semantic`、`typography.scale`、`shapes.radius`、`shapes.stroke`、`effects.glass`、`effects.ambient_glow`、`effects.background_scrim`、`layout.template`、`layout.dsl_v2`、`motion.transition`、`settings.declarative`、`scope.page`、`scope.component`。

## 4. 20 个实时生效的主题专属设置 `bindTarget`

- **颜色**：`colors.primary`、`colors.secondary`、`colors.background`、`colors.surface`、`colors.card`、`colors.textPrimary`、`colors.textSecondary`、`colors.link`
- **形状**：`shapes.cardRadiusDp`、`shapes.buttonRadiusDp`、`shapes.cardStrokeDp`
- **排版**：`typography.pageTitleSp`、`typography.cardTitleSp`、`typography.lineSpacingMultiplier`、`typography.fontAsset`
- **效果**：`effects.glassEnabled`、`effects.ambientGlowEnabled`、`effects.backgroundAsset`
- **组件**：`components.menuStyle`、`components.videoCardStyle`

## 5. 9 套内置父主题 ID

- 风格基座：`builtin.material3`、`builtin.classic`
- 配色主题：`builtin.scheme.classic_terminal`、`builtin.scheme.bilibili_pink`、`builtin.scheme.zhihu_blue`、`builtin.scheme.iqiyi_green`、`builtin.scheme.purple_fantasy`、`builtin.scheme.rainbow_fantasy`、`builtin.scheme.classic_gray`
