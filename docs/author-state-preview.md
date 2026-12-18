# 离线观察状态、屏幕与宿主差异

想知道「锁屏后主题按钮去哪了」和「为什么这个包不能导入」，请先区分**安装资格**和**运行时显示**。以下命令不连接手表、服务或真实账户；示意图不代替 Android 布局和交互测试。

```bash
rebili-sdk theme studio examples/09-orbit-controls --no-open
rebili-sdk theme preview examples/09-orbit-controls locked.html --page player.main --state locked --screen round_466 --json
rebili-sdk theme preview examples/09-orbit-controls wide.html --page player.main --state loading --screen landscape_496x378 --json
rebili-sdk contracts --author-inventory > current-host.json
rebili-sdk theme preview my.rebtheme old.html --host-inventory old-host.json --state long-title --json
```

- Studio 仅监听本机回环地址。在「合成状态」选择访客、断网、加载中、空内容、长标题、常规或播放锁定；可切换目标页面、圆/方/横屏或紧凑低功耗预设。播放器保持恒暗。文件预览也支持以上选项，默认保留原有四屏对照。
- `old-host.json` 须为目标宿主导出的本地清单；未指定则用 SDK 附带版本。不能靠更换清单使旧 SDK 理解新语法。
- `importDecision=sdk-reject`：当前 SDK 无法编译或验证源码/归档，不生成模拟图。目标宿主兼容性尚未确认。
- `reject`：目标缺必需能力，或不允许目标页、节点或动作。CLI 写出原因和草稿报告，返回非零；没有应用主题。
- `static-fallback`：缺少可选能力，不影响整包导入；保留静态外观。
- `native-fallback`：包可导入，但矩形屏的圆形 HUD/菜单、锁屏遮罩或没有菜单项时保留原生界面。`disabled` 表示仅这个操作不可用，例如未准备好的媒体不可跳转。
- `supported` 仅指这个公开契约/视口允许该声明；`not-simulated` 表示没有此挂载点模型，或缺外部父主题，不推断真机能否显示。诊断每行附 `target`、`control` 和 `screen`，不输出真实媒体、私信、账户或提供方清单。
- 目标宿主实现列表/外框能力时，公开导出器会使用生产导入器验证对应挂载点。只有虚构的 `ext.example.catalog` 可演示可选模块缺席：使用匹配的 SDK、宿主清单和样例，选 `--state provider-missing`；从不会按目录、类名、设备或安装包查找真实提供方。
- 报告只读、无脚本；在线/离线、标题、时长等均为固定样例，点击示意控件不会导航或播放。外观/触控、渲染失败、运行时权限与真实媒体状态仍需终端验证。
