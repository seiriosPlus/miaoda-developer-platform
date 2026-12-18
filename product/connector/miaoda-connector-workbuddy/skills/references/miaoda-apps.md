# 应用查询与管理

查询、版本、回收站和秒点。创建与修改见 [miaoda-generate](miaoda-generate.md)，发布见 [miaoda-publish](miaoda-publish.md)，源码下载见 [miaoda-source](miaoda-source.md)。

## 命令

```bash
miaoda list-apps --brief                      # 列出应用，推荐
miaoda list-apps --name '待办' --page 1 --size 20
miaoda projects list --brief                  # 与 list-apps 等价
miaoda app-detail --app-id $APP_ID               # 详情，默认补充 conversationId
miaoda app-detail --app-id $APP_ID --no-context  # 跳过 conversationId
miaoda get-context-id --app-id $APP_ID           # 只找回 conversationId
miaoda conversation-history --app-id $APP_ID --limit 3
miaoda conversation-history --app-id $APP_ID --full
miaoda points                                 # 查询剩余秒点
miaoda projects versions --app-id $APP_ID --page 1 --size 10
miaoda projects rollback --app-id $APP_ID --version-id $VERSION_ID
miaoda projects delete --app-id $APP_ID          # 移入回收站
miaoda projects restore --app-id $APP_ID
```

`list-apps` 与 `projects list` 的 `--page` 默认 `1`、`--size` 默认 `20`。`projects versions` 的 `--size` 默认 `10`。

`list-apps` 与 `projects versions` 支持 `--format pretty` 输出可读列表，默认 `json`。给代理使用时保持默认 JSON。

## `list-apps --brief`

返回平台响应对象，应用数组位于 `data.items`（部分响应兼容为 `data.list`）。`--brief` 将每个应用裁剪为：

```json
{
  "status": 0,
  "data": {
    "items": [
      {
        "appId": "app_123",
        "name": "待办事项管理",
        "type": "WEB",
        "appFocus": "DESIGNING",
        "host": "https://app_123.miaoda.online",
        "updatedAt": "2026-08-07T09:30:00Z"
      }
    ]
  }
}
```

- `appId`：后续命令的应用标识。
- `name`、`type`：应用名称与类型，可为空或随平台扩展。
- `appFocus`：生命周期状态，发布前必须用它做预检。
- `host`：平台返回的地址字段，可为空。对外分享不使用它，改用 `app-detail` 的 `publishUrl`。
- `updatedAt`：最后更新时间。

## `app-detail`

成功时返回 `{ "status": 0, "data": { ... } }`。CLI 会清理 `hasBackend`、`hasAppHost`、`sandboxUrl` 等内部字段，并默认从 trajectory 补充 `data.conversationId`；补充失败不影响详情，该字段可能缺失，可改用 `get-context-id` 重试。

```json
{
  "status": 0,
  "data": {
    "appId": "app_123",
    "name": "待办事项管理",
    "appFocus": "DESIGNING",
    "conversationId": "conv_456",
    "host": "https://app_123.miaoda.online",
    "previewUrl": "https://www.miaoda.cn/projects/app_123/",
    "publishUrl": "https://app_123.miaoda.online"
  }
}
```

- `data.appId`：应与请求的 `--app-id` 一致。
- `data.conversationId`：修改已有应用时与 `appId` 成对传给 `chat`。
- `data.appFocus`：发布资格依据。仅 `DESIGNING`、`RELEASED`、`RELEASE_FAILED` 可发布；`NOT_GENERATE`、`WAITING`、`UNDER_CREATING` 继续生成或等待；`CREATE_FAILED` 先定位失败原因。
- `data.previewUrl`：项目开发预览，需开发者登录后才能访问，仅供本人预览编辑，禁止对外分享。
- `data.publishUrl`：发布后的公开地址。未发布、沙盒地址或内部地址时为空字符串。

## 地址规则

地址只取 `app-detail` 的返回值，禁止按 `appId` 拼接。

| 字段 | 用途 | 为空时 |
| --- | --- | --- |
| `previewUrl` | 本人预览编辑，需登录 | 说明暂时没有可预览地址 |
| `publishUrl` | 唯一可对外分享的地址 | 说明尚未发布或地址不可公开，不拿 `previewUrl`、`host` 或猜测的域名代替 |

## 版本与回收站

- `projects versions` 返回版本列表，回滚所需的版本标识从该列表读取，不编造。
- `projects rollback` 不可撤销。执行前向用户展示应用和目标版本，确认后再执行。
- `projects delete` 把应用移入回收站，`projects restore` 恢复。删除前必须向用户确认。
- 回滚、删除和恢复成功时输出一行确认文本，不是 JSON。

## 其他输出

- `get-context-id` 成功时输出 `{ "appId": "...", "conversationId": "..." }`；找不到时以 `1` 退出，错误写入 stderr。
- `conversation-history` 每条摘要一行 JSON，默认截断到 200 字符，`--full` 输出全文，`--limit <n>` 只取最近 n 条。
- `points` 输出一行 `剩余秒点: <数字>`。
