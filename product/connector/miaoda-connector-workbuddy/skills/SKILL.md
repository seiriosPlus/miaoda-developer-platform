---
name: miaoda
description: 秒哒（Miaoda）应用搭建平台交互命令，支持通过自然语言对话创建、生成、修改、发布网页/Web应用/小程序/移动App等。
metadata:
  requires: '{"bins": ["miaoda"]}'
  cliHelp: miaoda --help
  ai.workbuddy.version: 1.1.3
author: miaoda
---

# miaoda

操作秒哒（Miaoda）平台资源的 CLI 工具。秒哒是**对话式全栈应用搭建平台**，通过自然语言描述即可生成包含前端界面、后端服务、数据库结构在内的可部署产品。

本文件负责选入口、登录态和通用规则；具体参数、输出字段和状态流转按对应 reference 查阅，不重复加载不相关文档。以下相对路径均相对于技能目录。

本技能调用的可执行文件是 `miaoda`，来自 npm 包 `miaoda-cli`。WorkBuddy 按连接器根目录的 `cli.json`（本文件的上一级）安装和登录：

```bash
npm i -g miaoda-cli
miaoda --version    # 不低于 1.0.4；需要 Node.js >= 18
miaoda status
```

国内源可以用 `cli.json` 里的 `https://registry.npmmirror.com`。包名是 `miaoda-cli`。不要安装 `@lark-apaas/miaoda-cli`，那是另一个产品。

## 认证

尚未确认登录态时先执行 `miaoda status`，已登录直接调用业务命令，不重复登录，也不用 `logout` 修复普通业务错误。

```bash
miaoda login     # 仅在未登录时发起设备授权；--no-browser 跳过自动打开浏览器
miaoda status    # 浏览器授权完成后查看登录状态，token 过期时自动刷新
miaoda logout    # 删除本地登录凭证
```

WorkBuddy 会等待浏览器授权完成并通过状态检查才显示已连接。手动调用时，`login` 打印授权地址后即返回，用户在浏览器完成授权，再执行一次 `miaoda status` 换取凭证。`status` 已登录时退出码为 `0` 并输出 `Logged in`，未登录、授权未完成或凭证失效时以退出码 `1` 结束。

## 命令总览与详情索引

先按下方路由选择命令域，再读取该域的 reference。已在当前上下文中读过且版本未变的内容直接复用。

```
miaoda
├── login / status / logout        # 设备授权登录 → [references/miaoda-auth.md](references/miaoda-auth.md)
├── list-apps                      # 列出应用（推荐 --brief） → [references/miaoda-apps.md](references/miaoda-apps.md)
├── projects                       # 项目管理 → [references/miaoda-apps.md](references/miaoda-apps.md)
│   ├── list                       # 列出应用，与 list-apps 一致
│   ├── delete                     # 移入回收站（写操作，执行前确认）
│   ├── restore                    # 从回收站恢复
│   ├── versions                   # 列出版本
│   ├── rollback                   # 回滚到指定版本（不可撤销，执行前确认）
│   └── pull                       # 下载源码并解压（扣减秒点，执行前确认）
├── app-detail                     # 应用详情，附带 conversationId、previewUrl、publishUrl → [references/miaoda-apps.md](references/miaoda-apps.md)
├── get-context-id                 # 找回丢失的 conversationId → [references/miaoda-apps.md](references/miaoda-apps.md)
├── conversation-history           # 历史对话摘要 → [references/miaoda-apps.md](references/miaoda-apps.md)
├── points                         # 查询剩余秒点 → [references/miaoda-apps.md](references/miaoda-apps.md)
├── chat                           # 新建或修改应用 → [references/miaoda-generate.md](references/miaoda-generate.md)
├── generate-app                   # 确认生成（仅首次创建调用一次） → [references/miaoda-generate.md](references/miaoda-generate.md)
├── trajectory                     # 轮询进度事件 → [references/miaoda-generate.md](references/miaoda-generate.md)
├── fetch-trajectory               # 单次拉取进度事件 → [references/miaoda-generate.md](references/miaoda-generate.md)
├── publish                        # 发布到生产环境 → [references/miaoda-publish.md](references/miaoda-publish.md)
├── publish-status                 # 查询发布状态 → [references/miaoda-publish.md](references/miaoda-publish.md)
├── preview                        # 本地启动开发服务器 → [references/miaoda-source.md](references/miaoda-source.md)
└── build                          # 本地编译 → [references/miaoda-source.md](references/miaoda-source.md)
```

## 任务路由

| 用户意图 | 入口 | 详情 |
| --- | --- | --- |
| 未登录或凭证失效 | `status`，未登录再 `login` | [miaoda-auth](references/miaoda-auth.md) |
| 找已有应用 | `list-apps --brief` | [miaoda-apps](references/miaoda-apps.md) |
| 创建新应用 | `chat` → 出现 `generateApp` 动作后 `generate-app --watch` | [miaoda-generate](references/miaoda-generate.md) |
| 修改已生成应用 | `chat --app-id $APP_ID --context-id $CONTEXT_ID` | [miaoda-generate](references/miaoda-generate.md) |
| 找回会话 | `get-context-id --app-id $APP_ID` | [miaoda-apps](references/miaoda-apps.md) |
| 报告、PPT、分析文档 | `chat`，核对实际产物，`needGenerateApp: false` 时不提交生成 | [miaoda-generate](references/miaoda-generate.md) |
| 发布上线 | `publish --wait`，发布前用 `app-detail` 预检 | [miaoda-publish](references/miaoda-publish.md) |
| 下载源码或本地运行 | `projects pull`，再 `preview` 或 `build` | [miaoda-source](references/miaoda-source.md) |
| 版本回滚、回收站 | `projects versions` / `rollback` / `delete` / `restore` | [miaoda-apps](references/miaoda-apps.md) |

## 通用规则

- **输出解析**：按各命令的 reference 解析 stdout。`points` 和回滚、删除、恢复命令输出文本，`preview`、`build` 直接输出进程日志，`publish --wait` 会输出多行状态。`trajectory`、`fetch-trajectory`、`chat`（默认流式、非交互）、`generate-app --watch` 和 `conversation-history` 按事件逐行输出 JSON（JSON Lines），应逐行解析，不能把整个 stdout 当成一个 JSON 对象。诊断与错误写入 stderr，不得当作成功数据解析。
- **长任务**：运行中的命令必须完整读取到退出后再解析，不能用 `head`、`tail` 或提前关闭输出的管道读取。
- **退出码**：数据命令成功时退出码为 `0`；认证失败、参数校验失败、HTTP/API 错误、请求超时和发布失败均为退出码 `1`。
- **成对传参**：修改已有应用时 `--app-id` 与 `--context-id` 必须成对使用。只传 `--app-id` 时平台会静默创建新应用，CLI 会在此情况下以 `1` 退出。
- **地址只取返回值**：对外分享只用 `app-detail` 返回的非空 `data.publishUrl`，预览只用 `data.previewUrl`，禁止按 `appId` 拼接地址。规则见 [miaoda-apps](references/miaoda-apps.md)。
- **写操作先确认**：`projects pull` 会扣减秒点，`projects rollback` 不可撤销，`projects delete` 会将应用移入回收站，`publish` 会公开上线。执行前展示目标与影响，取得用户明确确认后再执行。
- **单引号传参**：传递多行或含空格的文本参数时使用单引号，减少转义并避免命令注入。

## 错误处理

| 现象 | 处理 |
| --- | --- |
| `miaoda status` 退出码 `1`，或 stderr 含 `未登录`、`未找到有效的登录凭证` | 走 [认证](references/miaoda-auth.md)，不要用 `logout` 修复 |
| stderr 含 `Token 已过期，刷新失败` 或 `Token 已过期且无 refresh_token` | 重新 `login` 后从失败步骤重查状态，不假定未完成的生成或发布已成功 |
| `HTTP 404`、`HTTP 403` 或平台返回无权限 | 先 `list-apps --brief` 确认可访问的 `appId`，不要继续 `trajectory`、`chat` 或 `publish` |
| `appFocus` 不在 `DESIGNING`、`RELEASED`、`RELEASE_FAILED` | 不调用 `publish`，按 [发布规则](references/miaoda-publish.md) 处理 |
| `Error: request timed out`、`HTTP <status>`、`API error` | 保留已知的 `appId`、`conversationId`、`releaseId` 或最后 `eventId`，用 `app-detail`、`publish-status` 或 `trajectory --app-id $APP_ID --last-event-id $EVENT_ID` 续查，避免重复触发生成或发布 |
| 修改命令提示未配对 `--context-id` | 用 `get-context-id --app-id $APP_ID` 恢复后重试 |

可用 `miaoda --help` 和 `miaoda chat --help` 查看更多参数。
