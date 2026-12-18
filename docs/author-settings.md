# 插件自己的设置页

已有的 `settings[]` 会自动出现在「主题管理 → 所选主题 → 专属设置」。不需要声明 Activity 或执行脚本。
每次打开都生成一个草稿：开关、颜色、数值、拖动和恢复默认只影响本页预览；点「应用更改」才保存，取消或退出会丢弃草稿。

## 分组与排序

在 `manifest.requires` 中声明 `settings.form_v1`。
在设置项上可填 `scope` 为 `global`、`list` 或 `player`（不填默认为全局）。
它只决定分组和预览场景，不会改变绑定令牌的作用范围，也不授权访问任何全局偏好。

同一作用域内 2 至 12 个 `number` 项可声明相同的 `orderGroup`（1 至 32 位 ASCII 字母、数字、短横或下划线）。
这些项不允许 `bindTarget`。
默认值须为互异的 0 至 1000 整数，每项的最小／最大范围必须包含全组的默认序号。
把这些设置的 ID 用作播放器 HUD 节点的 `orderSetting`，即可通过拖动排序或无障碍的上移／下移改变真实按钮顺序。
带新能力的包最多 64 个设置项。

恢复一项默认会**删除**对应的显式覆盖，而不是把默认色写回，因此亮色或单页自己的规则仍会生效。
启用新字段的主题在旧宿主上会因缺少必需能力而明确拒绝；没有使用新字段的旧主题继续使用现有协议。

实际样例：[`examples/author-settings`](../examples/author-settings)。可按以下命令打包、校验，再导入手表试用：

```sh
rebili-sdk theme build examples/author-settings author-settings.rebtheme --json
rebili-sdk theme validate author-settings.rebtheme --json
```
