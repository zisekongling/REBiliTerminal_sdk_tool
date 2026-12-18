# 局部继承包：只交付自己改的部分

`manifest.json` 中沿用已有的单父 `extends`，并将 `theme.partial_v1` 放入 `requires`。
例如 [阅读子包](examples/partial-reading/theme.json) 只更换视频卡、一个图标和两个排版参数。
[基础包](examples/partial-foundation/theme.json) 的整页布局、页面标题和其他图标不需要复制。

```sh
rebili-sdk theme build docs/examples/partial-foundation paper.rebtheme
rebili-sdk theme build docs/examples/partial-reading reader.rebtheme
rebili-sdk theme inspect reader.rebtheme --parent paper.rebtheme --page video.detail --json
```

- **令牌按字段合并**。每层先按协议原有规则选明/暗色，从根到子依次应用全局、匹配的页/区域/组件。
  子包的显式值（包括 0）覆盖父包；未写、`@inherit` 等沿用七层解析语义，不清空同组其他字段。
  手表规则和用户覆盖仍然有效，隔离页和宿主安全保护优先。隐式 M3 风格不覆盖明确选中的父主题。
- **留白分方向**。`spacing.paddingHPercent`、`paddingTopPercent`、`paddingBottomPercent` 均为 0–30 的整数。
  未填的方向继承父包；用户设置过的方向（即使为 0）优先。不会改动圆屏和系统栏安全距离。
- **文件按逻辑键替换**。`layouts`、`icons` 中同键用最近子包的完整声明；不拼接不同文件的 JSON 节点。
  相同相对路径在两个包中代表不同文件。字体、背景、卡片装饰以及布局内部的 SVG 都从声明方读取。
  例如要沿用父字体应省略 `fontAsset`，不要写一个指向父目录的路径。自己声明的文件必须在本包内。
- **页面结构**。模板和重排顺序使用最近的非空声明；隐藏项取并集，宿主再次过滤必留入口。
  父 HUD 的设置仍来自父 HUD，不把父包设置值、私有数据或可执行代码交给子包。
- **依赖**。链最多 8 条边，不从网络下载。可先安装子包，但缺父包时不能试用、绑定或激活。
  卸载父包会取消失效的试用/绑定并回退；子包和它自己的设置保留。重装父包后须手动再选子包。
  `inspect` 可重复传 `--parent` 提供祖先；缺失、循环或同 ID 冲突时明确失败。
- **兼容**。旧包不需要改；没有声明新能力的包保持原有页面覆盖、间距与缺父处理。新包在不支持此能力的旧宿主上会被拒绝。
  局部包不等于“任意拼装多个主题”：这里只能继承一个既定父包。
