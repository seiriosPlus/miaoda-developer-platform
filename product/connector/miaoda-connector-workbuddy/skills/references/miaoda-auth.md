# 认证

秒哒使用 OAuth 2.0 设备授权。凭证由 CLI 保存在本机并跨重启复用，不需要在每次对话中重新登录。

## WorkBuddy 连接状态

WorkBuddy 按 [cli.json](../../cli.json) 发起登录并等待浏览器授权完成。打开授权页后仍处于等待状态，只有 `miaoda status` 输出匹配 `Logged in` 才显示已连接。

## 手动执行 CLI

```bash
miaoda login             # 发起设备授权，打印授权地址后返回
miaoda login --no-browser # 不自动打开浏览器，只打印授权地址
miaoda status            # 检查登录态；有待完成的授权时换取一次 token
miaoda logout            # 删除本地登录凭证
```

## 手动登录流程

先执行 `miaoda status`。已登录时直接使用，已有待完成的授权时继续原流程。仅在未登录且没有有效授权流程时发起登录。

1. 执行 `miaoda login`，把输出中的授权地址原样给用户。
2. 用户在浏览器完成授权。`login` 不会等待授权完成。
3. 再执行一次 `miaoda status`。授权已完成时换取 token 并输出 `Logged in`；尚未完成时提示原因并以退出码 `1` 结束，用户完成后再执行一次即可。

`status` 只尝试换取一次，不会循环等待。token 过期且本地有 `refresh_token` 时，`status` 和业务命令都会自动刷新。

## 退出码

| 结果 | 退出码 | 输出 |
| --- | --- | --- |
| 已登录，或本次成功换取 token | `0` | `Logged in` |
| 未登录 | `1` | 提示执行 `miaoda login` |
| 授权尚未在浏览器完成 | `1` | 提示完成授权后再次执行 `miaoda status` |
| 授权过期、刷新失败或凭证失效 | `1` | 提示重新执行 `miaoda login` |

`logout` 在未登录时重复执行也应成功返回，不把"已经登出"当成错误。

## 约束

- 不在回复中复述 token、授权码或本地凭证文件内容。
- 凭证失效时重新走登录流程，不通过 `logout` 修复查询、生成或发布失败。
- 重新登录后从失败的那一步重查状态，不假定中断的生成或发布已经成功。
- 本连接器的登录入口以 `cli.json` 为准：`miaoda login`、`miaoda status`、`miaoda logout`。
