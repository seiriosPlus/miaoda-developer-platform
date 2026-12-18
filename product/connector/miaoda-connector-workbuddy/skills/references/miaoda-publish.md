# 发布

只有用户明确要求发布、上线或部署时才执行。生成完成不会自动发布。

## 命令

```bash
miaoda publish --app-id $APP_ID --wait          # 发布并等待终态，推荐
miaoda publish --app-id $APP_ID                 # 只提交，返回 releaseId
miaoda publish-status --release-id $RELEASE_ID      # 查询已有发布任务
```

`--env` 指定目标环境，默认 `PRODUCE`。没有明确要求时不改。

## 发布前预检

先读 `app-detail` 的 `data.appFocus`：

| `appFocus` | 处理 |
| --- | --- |
| `DESIGNING`、`RELEASED`、`RELEASE_FAILED` | 可以发布 |
| `NOT_GENERATE`、`WAITING`、`UNDER_CREATING` | 不发布，继续等待生成或按生成流程处理 |
| `CREATE_FAILED` | 不发布，先定位生成失败原因 |

## 状态

`publish-status` 成功时返回 `{ "status": 0, "data": { "status": "..." } }`：

```json
{
  "status": 0,
  "data": {
    "releaseId": "release_789",
    "status": "SUCCESS"
  }
}
```

| `data.status` | 含义 | 处理 |
| --- | --- | --- |
| `SUCCESS` | 本次发布成功 | 结束。缺公开地址时再查 `app-detail`，仍没有就说明，不重新发布 |
| `FAILED` | 本次发布失败 | 以错误结束，向用户说明，不自动重试 |
| `PROCESSING` | 进行中 | 继续用同一个 `releaseId` 查询 |
| 缺失或其他值 | 未知 | 按 `UNKNOWN` 处理，继续谨慎查询或人工确认 |

`publish --wait` 会先输出 `{ "releaseId": "...", "status": "PROCESSING" }`，随后持续输出状态行；遇到 `SUCCESS` 成功结束，遇到 `FAILED` 以退出码 `1` 结束。

## 约束

- `PROCESSING` 期间不再次调用 `publish`，重复提交会叠加发布任务。
- 已确认 `SUCCESS` 后，不因为界面没显示地址而重新发布。
- 对外分享只用发布成功后 `app-detail` 返回的非空 `publishUrl`。历史公开地址不证明本次发布成功。
- 超时或结果未知时，用已拿到的 `releaseId` 调 `publish-status`，不重新提交。
