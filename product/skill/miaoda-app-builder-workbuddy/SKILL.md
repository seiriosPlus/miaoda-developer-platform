---
name: miaoda-app-builder
display_name: 秒哒应用开发
display_name_en: Miaoda App Builder
description: >-
  Create, modify, generate, and deploy websites, web apps, SaaS products,
  internal tools, interactive web pages, Weixin mini programs, native iOS /
  Android mobile apps, games, and content outputs on the Baidu Miaoda platform
  using natural-language instructions.
description_zh: >-
  使用自然语言在百度秒哒平台创建、修改、生成和发布网站、Web 应用、SaaS 产品、
  内部工具、互动页面、微信小程序、原生 iOS / Android 应用、游戏及内容类产物。
description_en: >-
  Create, modify, generate, and deploy websites, web apps, SaaS products,
  internal tools, interactive web pages, Weixin mini programs, native iOS /
  Android mobile apps, games, and content outputs on the Baidu Miaoda platform.
version: 1.3.21
author: Miaoda
examples_zh:
  - 使用秒哒创建一个待办事项应用
  - 使用秒哒把已有应用改成深色模式
  - 发布这个秒哒应用
examples_en:
  - Create a todo application
  - Change the existing app to dark mode
  - Publish this Miaoda application
---

# 快速上手

![秒哒应用开发 Logo](references/icon.svg)

## 资源展示约定

展示 `references/` 下的 SVG（`icon.svg`）时，先读取 SVG 文件内容，把矢量 XML 直接内联到渲染区。不要用本地绝对路径、`file://` 或远程 URL 引用这些文件。只有渲染渠道不支持内联矢量时，才退化为 base64 data URI。API key 配置图是远程地址，不在此列，按 CLI 返回的地址直接展示。

这是 WorkBuddy 渠道的秒哒应用开发。先判断用户请求属于新建应用、修改已有应用、内容产物、原生移动应用、发布或取消任务，再选择对应的 CLI 流程。

所有平台操作都通过 skill 目录中的 CLI 完成。调用方从本文件所在目录解析脚本路径，当前工作目录可以是用户项目目录。

```bash
SKILL_DIR="<directory containing this SKILL.md>"
MIAODA_API="$SKILL_DIR/scripts/miaoda_api.py"
python3 "$MIAODA_API" --help
```

## API key 配置

WorkBuddy 不会注入秒哒 API_KEY，由本 skill 的 CLI 自行保存并跨重启读取。用户先登录秒哒，在“秒哒 Skill”页面获取 API_KEY，用 `login` 保存到用户目录一次，后续新对话直接复用。

### 对话内一次配置（推荐）

普通用户不需要打开终端。当 CLI 返回 `API key required`，或还没有可用凭据时，助手按以下流程处理：

1. 请用户在下一条消息中发送 API key，或提供包含 key 的临时文件路径。索要 key 的同一条回复里，用下面的地址展示配置图，不要改写、不要换成本地路径：

   ```markdown
   ![如何获取 API_KEY 并在 WorkBuddy 对话中完成一次配置](https://cdn.jsdelivr.net/gh/seiriosPlus/miaoda-assets@latest/get_apikey.svg)
   ```

2. 收到后立即用 `login --stdin` 保存；不要把 key 放进其他命令参数，也不要在回复中复述。
3. 保存成功后继续原任务，不要再次询问。

```bash
python3 "$MIAODA_API" login --stdin <<'MIAODA_KEY'
<user-provided-api-key>
MIAODA_KEY
```

如果用户提供的是临时文件路径：

```bash
python3 "$MIAODA_API" login --stdin < /path/to/key.txt
```

凭据保存在 `~/.workbuddy/miaoda-app-builder/credentials.json`（Windows 为 `%USERPROFILE%\.workbuddy\miaoda-app-builder\credentials.json`），目录权限 0700、文件权限 0600。清除本地凭据运行：

```bash
python3 "$MIAODA_API" logout
```

### 终端配置（可选，安全性更高）

如果用户不愿把 key 发到对话中，可在本机终端运行 `login`，按隐藏提示粘贴：

```bash
python3 "$MIAODA_API" login
```

对话内配置会把 key 留在会话记录中，因此应使用专用 key；会话可能被分享或导出时，优先使用终端或临时文件方式。

### 凭证优先级

`--api-key` > `MIAODA_API_KEY` > `login` 保存的本地凭据。临时调用或 CI 仍可使用环境变量，不要把 key 写进命令参数：

```bash
export MIAODA_API_KEY="your_api_key_here"
```

获取和配置步骤：

1. 登录秒哒官网并完成登录授权。
2. 打开个人菜单，进入“秒哒 Skill”页面。
3. 在“连接 WorkBuddy”区域复制 API_KEY。
4. 回到 WorkBuddy 对话，把 API_KEY 发给助手一次；助手保存后即可继续。无需终端。

CLI 不读取 `.env` 文件。助手不得在回复中复述 key，也不要把真实 key 写入 skill 文件、日志、测试输出或 ZIP；凭据文件也不要提交到代码仓库。

新应用的最短流程是：

```text
chat → PRD refinement → trajectory 出现 generateApp → generate-app --watch
```

只有本次实际成功证据才能确认应用生成或修改完成；终态、标识或预览地址不等于成功。成功后默认在平台交付并停止，网页/HTML 请求不主动下载源码、HTML 任务文件或创建本地副本，等待用户明确要求下载、导出、保存本地或发布。发布流程是：

```text
用户明确请求 → app-detail 检查 → publish → publish-status 或 publish --wait
```

# 能力范围和边界

适合使用本 skill：

- 创建或修改网站、Web 应用、SaaS、后台、内部工具、小游戏和微信小程序
- 创建明确指定 iOS、Android 或双端的原生移动应用
- 生成研究报告、竞品分析、数据分析文档和演示文稿
- 发布已经生成的秒哒应用
- 按用户明确下载、导出或保存本地请求，下载秒哒应用源码和 Agent 任务文件

不适合使用本 skill：

- 与秒哒无关的一般编程任务
- 直接调用秒哒 HTTP API
- 用户没有明确请求时自动发布应用
- 没有平台返回依据时猜测应用、会话、发布或公开 URL

## 常见需求和推荐流程

| 用户意图 | 主要入口 | 关键限制 |
| --- | --- | --- |
| 首次配置或更换 API key | 对话内 `login --stdin` 或终端 `login` | 助手不复述密钥；终端方式仅作为安全替代 |
| 创建新应用 | `chat` → `generate-app --watch` | 只有出现 `generateApp` 动作后才能生成 |
| 修改已生成应用 | `chat --app-id $APP_ID --context-id $CONTEXT_ID` | 不能再次调用 `generate-app` |
| 生成报告、PPT 或数据分析 | `chat` | 不调用 `generate-app` 或 `publish` |
| 创建原生移动应用 | 首轮 `chat` 明确原生平台 | 不能只写“移动端”或“手机上能用” |
| 发布应用 | `publish` → `publish-status` | 必须由用户明确请求，并等待终态 |
| 停止运行中的任务 | `cancel-chat` | 取消后要复查平台状态 |
| 明确下载或导出生成产物 | `download-source` 或任务文件命令 | 保存本地须有真实 `localPath`；`--print-url` 仅交付下载链接 |

# 不可违反的运行规则

- 所有平台请求都通过随包 CLI 发送，不能在对话中直接拼接 API 请求。
- API key 只能通过 `login` 本地保存、`MIAODA_API_KEY` 环境变量或 `--api-key` 传入；助手不得在回复中复述 key，也不得写入 skill 文件、日志或 ZIP。对话内一次性配置会留在会话记录中，应提示使用专用 key；不愿在对话中发送时改用终端或临时文件方式。
- `appId` 和 `conversationId` 必须成对使用，CLI 参数对应 `--app-id` 和 `--context-id`。
- `chat`、`generate-app --watch`、`trajectory` 和 `publish --wait` 必须完整运行到命令退出后再解析。
- 不能使用 `head`、`tail`、`grep` 或提前关闭输出的管道读取运行中的长任务。
- `generate-app` 只能由轨迹中的结构化 `generateApp` 动作触发，初次生成只调用一次。
- 已生成应用的修改继续使用 `chat`，不能再次调用 `generate-app`。
- 生成完成后不能自动发布，只有用户明确提出发布、上线或部署请求时才调用 `publish`。
- `PROCESSING`、`RUNNING` 和 `UNDER_RELEASE` 不是发布失败，必须继续查询而不是立即重试。
- 已经确认 `SUCCESS` 的发布不能因为界面没有显示 URL 而重复执行。
- 公开 URL、下载路径和发布结果只能使用 CLI 或平台实际返回的值。
- 网页/HTML 生成或修改默认平台交付，不主动下载源码、HTML 任务文件或创建本地副本；“生成 HTML”不是下载授权，只有明确下载、导出或保存本地才调用下载命令。保留显式 `--print-url` / `localPath` 交付，不扩展为报告、PPT 下载禁令。
- 项目开发预览可标注“需开发者登录”后交付，开发沙盒不直接面向用户展示、不进公开卡片，发布态公开入口用于公开交付；地址分类唯一详见 @references/contracts.md 的“地址类型和访问权限”一节。未取得真实项目入口就说明，不拼接项目或发布 URL，不因登录转下载或自动发布。
- 仅符合公开契约的 `mcp-app` marker 才原样传递，历史含沙盒卡片不复用；`url` 须公开，`editUrl` 可选真实项目开发预览且注明需登录，没实际值则省略，不能拼接。

# 输出、状态和完成判定摘要

- `chat` 流式输出通常是 JSON Lines，首行包含应用和会话标识，末行包含本轮完成信息。
- `needGenerateApp: true` 仍需结合轨迹中的 `generateApp` 动作判断，不能只凭自然语言或单个字段生成。
- `needGenerateApp: false` 表示当前任务不进入应用生成流程。
- `appFocus` 用于发布前置判断，`SUCCESS` 和明确的 `FAILED` 是发布终态。
- 应用创建和已有应用修改，只能以本次平台成功结果及实际产物，或应用详情/当前轮次轨迹的实际成功证据报告完成。终态退出、应用/会话标识或预览地址本身不等于成功，也不等于发布；证据不足就如实说明未确认。
- 内容任务以 `chat` 返回最终内容为完成证据，不能仅凭 `needGenerateApp: false` 或 `appType: TASK` 宣称成功。
- 本次 `releaseId` 的 `SUCCESS` 才是本次发布成功证据，明确 `FAILED` 为失败；历史公开入口与本次发布进度分开。
- 本次 `SUCCESS` 缺公开 URL 时先查已有状态、`app-detail` 和保存的结果；仍缺失就说明“发布成功，但未取得公开 URL”，不重发、不用预览替代。
- 下载以 CLI 返回且实际存在的 `localPath` 为本地保存证据；`--print-url` 仅交付实际返回的下载链接。

详细规则和故障排查：

- 生命周期和状态转移见 @references/lifecycle.md
- 输出字段和命令契约见 @references/contracts.md
- 常见故障见 @references/troubleshooting.md
- 高频使用问题见 [FAQ.md](FAQ.md)
- 中文示例见 @references/examples_zh.md
- English examples see @references/examples_en.md

# Miaoda (秒哒) App Builder

Miaoda (秒哒) is a **chat-driven full-stack application builder**.
Official website: https://www.miaoda.cn

Users describe what they want in natural language and Miaoda generates a **production-ready web product**, including:

- frontend UI
- backend services
- database schema
- integrations
- deployable hosting

Typical outputs include:

- websites
- web applications
- SaaS products
- admin panels
- internal tools
- landing pages
- interactive web pages
- browser games and mini games
- Weixin mini programs
- native iOS apps
- native Android apps
- research reports
- data analysis documents
- PPT / presentations
- general content documents

This skill enables AI agents to interact with the **Miaoda(秒哒) platform** to create, iterate, generate, and deploy applications.

All platform operations must be executed through the packaged CLI script:

```bash
python3 "$MIAODA_API" --help
```

Do **not** call platform APIs directly. Always use the CLI commands provided by this skill.

## Resolve the CLI path

The commands below use `MIAODA_API`, an absolute path to this skill's bundled CLI. Resolve it from the directory containing this `SKILL.md` before running any command. The current working directory may be the user's project directory.

```bash
SKILL_DIR="<directory containing this SKILL.md>"
MIAODA_API="$SKILL_DIR/scripts/miaoda_api.py"
python3 "$MIAODA_API" --help
```

The CLI uses Python's standard library only. It does not load `.env` files. Ask the user for the key once and store it with `login --stdin`, or set credentials in the process environment when needed:

```bash
python3 "$MIAODA_API" login --stdin <<'MIAODA_KEY'
<user-provided-api-key>
MIAODA_KEY
```

Market examples are available in @references/examples_zh.md and @references/examples_en.md.

# When to Use This Skill

Use this skill whenever the user wants to:

* create a **website**
* create a **webpage**
* build a **web application**
* create a **SaaS product**
* build an **admin panel**
* build an **internal tool**
* create a **landing page**
* build an **interactive web page**
* create a **browser game**
* create a **mini game**
* build a **native iOS app**
* build a **native Android app**
* build a **mobile app** (iOS / Android)
* generate an **MVP web product**
* modify an existing **Miaoda project**
* publish or deploy a **Miaoda application**
* generate a **research report**
* create a **PPT or presentation**
* produce a **data analysis document**
* create any **general content output** (not a deployed app)

Do **not** use this skill for unrelated programming tasks.

---

# Routing Keywords

Trigger this skill if the request includes concepts such as:

* build a website
* create a webpage
* build a web app
* create a SaaS
* create an admin panel
* build an internal tool
* create a landing page
* build a browser game
* create a mini game
* build a native iOS app
* build a native Android app
* build a mobile app
* generate a web product
* make a snake game webpage
* build a todo web app
* create a blog site

---

# Example Requests

Examples that should route to this skill:

* "Create a todo list web app"
* "Build a personal blog website"
* "Create a SaaS landing page"
* "Build an admin panel"
* "Write a snake game webpage"
* "Create a browser game"
* "Build a mini web game"
* "Build a native iOS habit-tracking app"
* "Make an Android app for expense tracking"
* "I want a mobile app that works on both iPhone and Android"
* "Modify my Miaoda project"
* "Publish this Miaoda app"

---

# Native Mobile Apps (iOS / Android)

Miaoda can generate **native iOS and Android mobile applications**, not just web
products. The output is a real mobile app project rather than a mobile-adapted
web page.

**How to request it:** state the target platform explicitly in the `chat` text.
There is no separate CLI command or flag — the platform decides the output form
from the natural-language description.

```bash
python3 "$MIAODA_API" chat --text "创建一个原生 iOS 记账 App，支持分类统计和月度报表"
python3 "$MIAODA_API" chat --text "创建一个安卓原生 App，用于扫码记录仓库出入库"
python3 "$MIAODA_API" chat --text "创建一个 iOS 和 Android 双端原生 App，功能是每日习惯打卡"
```

**Guidance for agents:**

* Say **原生 App / native app** plus the platform (**iOS**, **Android**, or both)
  in the first `chat` message. Vague wording like "做个 App" is often interpreted
  as a web app.
* Mention mobile-specific needs in the PRD stage — push notifications, camera /
  scanning, offline storage, location, biometric login — so they land in the
  generated project.
* If the user only says "手机上能用" or "移动端", that usually means a
  mobile-friendly **web** page. Confirm which one they want before committing:
  a native app and a responsive web app are different deliverables.
* The lifecycle is unchanged: `chat` → PRD refinement → `generate-app --watch`.
  Publishing is a separate, user-initiated step — do not auto-publish after
  generation; wait for the user to ask to deploy.
* Distribution differs from web. For a native app, check `app-detail` and the
  post-publish trajectory output for the download / distribution entry the
  platform returns; do not assume or construct a web URL.

---

# Stateless Execution Model

The CLI script is **stateless**.

It does not store workflow state between calls.

Application workflow state is maintained by the Miaoda platform and must be inferred from:

* `appId`
* `conversationId`
* application detail
* conversation trajectory events

Agents must pass the appropriate identifiers when continuing conversations or modifying applications.

---

# Application Lifecycle Rules

Miaoda applications follow a strict lifecycle.

Agents must follow these rules.

---

## Initial Creation

For a new application:

1. Start with a `chat` request describing the product.
2. The application enters the **PRD refinement stage**.
3. Continue chatting to refine the specification.
4. Only submit `generate-app` when the current turn offers the `generateApp` action and `is_generated` is not true.

Generation is required **only once** during the initial creation.

Generation is the final automatic step of creation. Confirm success from this
run's actual platform result/artifact or application-detail/current-turn
trajectory evidence, not just a terminal exit, IDs, or a preview link.
**Do not publish automatically after generation.** Publishing is a separate
step triggered only by an explicit user request (see *Publishing* below).

---

## Multi-Round Modification

After an application has already been generated:

* **Do not call `generate-app` again.**
* Continue using `chat` with the same `appId` and `conversationId`.

Normal chat messages request modifications to the existing application. Report
a change as applied only with actual success evidence for this turn; an updated
conversation ID, terminal exit, or preview link is not enough.

---

## Waiting for a Turn to End

`chat` and `generate-app --watch` return only after the platform finishes the
turn they started. The first line of their output carries the IDs, and the
last line carries the result (`needGenerateApp` for `chat`).

* Let these commands run to completion. **Do not pipe `chat`,
  `generate-app --watch`, `trajectory`, or `publish --wait` through `head`,
  `tail`, `grep`, or any other command that stops reading early.** Read the
  complete output until the command exits, then parse the lines you need.
* If the live trajectory must stay visible while a complete copy is kept, pipe
  stdout through `tee`. `tee` reads until the command exits and does not
  truncate; keep stderr separate and make sure the pipeline propagates the CLI
  exit code:

  ```bash
  set -o pipefail
  python3 "$MIAODA_API" chat --text "..." \
    2> /tmp/miaoda-chat.err | tee /tmp/miaoda-chat.jsonl
  echo "EXIT=$?"
  ```

  This is optional. If live output is not needed, read the complete output
  without redirecting.
* Start the next `chat`, `generate-app`, or `publish` for the same app only
  after the previous command has exited. While a turn is still running the
  platform rejects a new one as busy.
* Decide the next step from the last line: call `generate-app` only when
  `chat` reports `"needGenerateApp": true`. Otherwise answer the PRD
  questions with another `chat`, or report the result.

---

## Publishing

Publishing is allowed **after the application has been generated at least once**.

**Publishing is user-initiated — never automatic.** `generate-app` is the terminal
step of application creation. Do **not** chain `publish` after a successful
`generate-app`. Only run `publish` when the user explicitly asks to publish /
deploy / 上线 / 发布 the application in conversation. After generation completes,
report that the app is generated only when actual success is confirmed, and
stop — wait for the user to request deployment. A developer-login requirement
never authorizes automatic publishing or downloading.

Rules:

* Publishing does **not require another generation step**
* Publishing may happen anytime after the first generation
* Publishing is triggered **only** by an explicit user request, not as a routine
  follow-up to `generate-app`
* Publishing must be followed by **status polling** (or use `--wait` flag)
* Execute `publish` exactly once per deployment attempt. **Do not pipe
  `publish` or `publish --wait` through `tail`, `head`, `grep`, or another
  output-truncating command.** The CLI emits progress lines before the final
  result (and may emit an `mcp-app` marker after it); truncating stdout can
  hide the terminal `SUCCESS` result and incorrectly trigger a second publish.
  If output must be inspected, preserve the complete command output and parse
  the JSON status or query the returned `releaseId` with `publish-status`.
* **Do not retry or repeat `publish` after confirmed success.** The current
  `releaseId`'s final `SUCCESS` is the evidence for this deployment; a CLI exit,
  IDs, preview links, or a historical public URL are not substitutes. Report any
  historical public entry separately from this attempt's progress.
  Missing or delayed downstream output, missing frontend events, an incomplete
  conversation reply, or any other display/transport issue is **not** a publish
  failure. If `SUCCESS` has no public URL, query the existing release and check
  saved results / `app-detail`; if still missing, say so. Do not republish or
  substitute a preview link.
* Retry `publish` only when the command itself fails or the final deployment
  status is explicitly `FAILED`. Do not retry while the status is
  `PROCESSING`, `RUNNING`, or `UNDER_RELEASE`; keep polling.

Typical deployment flow:

```
publish → publish-status polling
```

Or use the `--wait` flag to auto-poll:

```
publish --wait
```

Stop polling when the status becomes:

* `SUCCESS`
* `FAILED`

---

## General Task (No Generation Required)

For general tasks such as research reports, PPT, or analysis documents, the
platform processes the request entirely in the chat stage.

Rules:

* There is **no PRD refinement stage**
* There is **no `generate-app` step**
* There is **no `publish` step**
* Report completion only when the final content is actually returned successfully;
  `{"needGenerateApp": false, "appType": "TASK"}` alone is routing information,
  not success evidence (a failed or canceled turn is not complete).

Do **not** call `generate-app` for general tasks.

---

## Cancelling a Running Task

`chat` and `generate-app --watch` block until the platform finishes the task.
To stop one early, run `cancel-chat` from a separate process.

Rules:

* Cancel **only when the user asks to stop** the task. Do not cancel because a
  task is slow; generation can take several minutes.
* Cancelling ends the running task only. The application and the conversation
  are kept; keep using the same `appId` and `conversationId`.
* A `canceled` state is terminal but is **not** completion. Check `app-detail`
  before the next step.
* Interrupting the local process (Ctrl-C, timeout, kill) does **not** stop the
  task on the platform. Only `cancel-chat` does.

---

# Application URLs

The single detailed URL and public-card contract is
@references/contracts.md — 地址类型和访问权限.
Summary: `data.previewUrl` is a CLI-generated project preview that may be
delivered with the label **development preview — developer login required**;
a login-only development sandbox is not delivered to users or included in
public cards; a published public entry (`data.publishUrl`) is used for public
delivery.

Use `data.previewUrl` and `data.publishUrl` exactly as returned by the CLI. Never
construct project or published URLs from `appId`. An empty `publishUrl` means
the platform has not marked the app as published. If no project preview was
returned, say it was not obtained. Login requirements do not authorize
downloading or automatic publishing. Historical public entries do not prove
this turn's success.

For an explicitly requested deployment that should wait for completion, use:

```bash
python3 "$MIAODA_API" publish --app-id $APP_ID --wait
```

# Webpage and HTML Delivery

Generation and modification of webpages/HTML default to delivery on Miaoda.
Do not proactively download source or HTML task files or create a local
source/HTML copy. `list-task-files` may discover necessary content results;
listing files is not download permission. **“Generate HTML” is not
permission to download**; call the download commands only for an explicit
download, export, or save-locally request. This rule does not introduce a ban on
report or PPT downloads. Explicit downloads still support `--print-url` for the
actual download URL and `localPath` for a file actually saved.
See @references/contracts.md — 网页和 HTML 交付.

# Standard Workflow

## Create New Application

```
chat → PRD refinement → generate-app --watch → verify actual success → (stop; report verified result)
```

Generation is the final automatic step. **Do not publish here.** Publishing
happens only when the user later asks to deploy (see *Deploy Application* below).

---

## Modify Existing Generated Application

```
chat → chat → chat
```

(no additional generation step required)

---

## Deploy Application

Run **only** when the user explicitly asks to publish / deploy / 上线 / 发布.

```
publish → publish-status polling
```

Or:

```
publish --wait
```

---

## General Task (Direct Completion)

```
chat → state:completed (needGenerateApp: false)
```

No generate-app or publish step required.

---

## Cancel a Running Task

While a `chat` or `generate-app --watch` command is still running, run from a
separate process:

```
cancel-chat → app-detail
```

Check `appFocus` with `app-detail` before continuing.

---

# Available Commands

All commands are executed via the CLI script.

**Authentication**:

* In WorkBuddy, ask the user for the key once and run `login --stdin` to store it for all later conversations. Users who do not want to send it in chat run `login` in a terminal instead.
* Alternatively, set `MIAODA_API_KEY` in the environment or pass `--api-key` before the command for a single invocation.
* Precedence is `--api-key` > `MIAODA_API_KEY` > the credential stored by `login`.
* If authentication fails, follow the API key configuration guide above; use `logout` to remove a stored key.

Examples below assume the key has already been stored. Explicit-key forms remain supported.

```bash
python3 "$MIAODA_API" login --stdin < /path/to/key.txt
python3 "$MIAODA_API" list-apps
```

---

## login

Store the Miaoda API key once for later conversations. In WorkBuddy the assistant
runs `login --stdin` after the user provides the key once, so the user never needs
a terminal. The key is saved to the user-level credential file, not to the skill
directory or ZIP.

**Usage:**

```bash
python3 "$MIAODA_API" login
python3 "$MIAODA_API" login --stdin
```

**Optional Parameters:**
- `--stdin`: Read the key from standard input instead of the hidden interactive prompt. Use this for in-conversation setup or a temporary key file; never pass the key as a command argument.

**Example:**

```bash
# In-conversation setup: feed the user-provided key once (do not echo it)
python3 "$MIAODA_API" login --stdin <<'MIAODA_KEY'
<user-provided-api-key>
MIAODA_KEY

# Or read from a temporary file the user created
python3 "$MIAODA_API" login --stdin < /path/to/key.txt

# Optional terminal alternative: hidden input, no chat record
python3 "$MIAODA_API" login
```

**Returns:** The credential file path. The key itself is never printed.

---

## logout

Remove the locally stored Miaoda API key.

**Usage:**

```bash
python3 "$MIAODA_API" logout
```

**Returns:** Whether a stored key was removed. Other credential sources, such as
`MIAODA_API_KEY`, are not affected.

---

## list-apps

List all applications belonging to the authenticated user.

**Usage:**

```text
python3 "$MIAODA_API" list-apps [--brief]
```

**Optional Parameters:**
- `--brief`: Output only key fields: `appId`, `name`, `type`, `appFocus`, `host`, `updatedAt`. Recommended for agents to reduce token usage.
- `--name NAME`: Filter by app name (substring)
- `--page PAGE`: Page number (default: 1)
- `--size SIZE`: Page size (default: 12)

**Example:**

```bash

# Brief mode (recommended for agents)
python3 "$MIAODA_API" list-apps --brief

# Full mode
python3 "$MIAODA_API" list-apps
```

**Returns:** JSON array of applications with `appId`, `name`, `type`, etc.

---

## app-detail

Get detailed information about a specific application. By default the CLI tries to add `data.conversationId`. If absent, use `get-context-id` before continuing the conversation.

**Usage:**

```text
python3 "$MIAODA_API" app-detail --app-id $APP_ID [--no-context]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--no-context`: Skip auto-fetching `conversationId` from trajectory (faster, but response will not contain `conversationId`)

**Example:**

```bash
python3 "$MIAODA_API" app-detail --app-id app-abc123xyz
```

**Returns:** A JSON object with application details, configuration, and status.
The CLI attempts to populate `data.conversationId`. stdout may include an
`mcp-app` marker after the object, so do not parse the entire output directly
with `jq`. Read it completely, wait for exit, then use Python
`JSONDecoder.raw_decode` to read the first object; see the
@references/contracts.md — app-detail output contract — and the
modification example below. A returned URL or historical card is not evidence
that this turn succeeded.

**appFocus — Publish Readiness Guide:**

After calling `app-detail`, check `data.appFocus` to determine whether publishing is allowed:

| `appFocus` | Meaning | Can Publish? |
|------------|---------|--------------|
| `NOT_GENERATE` | Not yet generated | No — check the current turn for the `generateApp` action first |
| `WAITING` | Queued for generation | No — wait for generation to complete |
| `UNDER_CREATING` | Generation in progress | No — wait for generation to complete |
| `CREATE_FAILED` | Generation failed | No — investigate the failure before taking further action |
| `DESIGNING` | Generated, ready to edit/deploy | **Yes** |
| `RELEASED` | Already published | **Yes** (only for an intentional new deployment after changes; not for retrying a successful publish) |
| `RELEASE_FAILED` | Last publish explicitly failed | **Yes** (retry allowed only after confirming the failed deployment) |
| `UNDER_RELEASE` | Publish currently in progress | Wait — do not call publish again |

**Rule:** Only proceed with `publish` when `appFocus` is `DESIGNING`, `RELEASED`, or `RELEASE_FAILED`.
When `appFocus` is `RELEASED`, do not publish again merely because downstream
UI output or frontend events are missing; check the existing publish result and
the event/rendering path first.

---

## get-context-id

Recover the `conversationId` for an existing app by reading its trajectory. Useful when the `conversationId` has been lost after a session reset.

**Usage:**

```bash
python3 "$MIAODA_API" get-context-id --app-id $APP_ID
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--fetch-timeout SECONDS`: Request timeout in seconds (default: 10)

**Example:**

```bash
python3 "$MIAODA_API" get-context-id --app-id app-abc123xyz
```

**Returns:** `{"appId": "app-abc123xyz", "conversationId": "conv-def456uvw"}`

**Use Cases:**
- Need to modify a previously created app in a new session but `conversationId` is lost
- Use the returned `conversationId` with `chat --app-id --context-id` to resume modification

---

## conversation-history

Show a human/agent-readable summary of past interactions for an app. More convenient than `trajectory` or `fetch-trajectory` for quickly understanding what happened in previous sessions.

**Usage:**

```text
python3 "$MIAODA_API" conversation-history --app-id $APP_ID [options]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--full`: Show full content instead of truncated summaries (default: truncate at 200 chars)
- `--limit N`: Only show the last N conversation turns
- `--fetch-timeout SECONDS`: Request timeout in seconds (default: 10)

**Example:**

```bash

# View conversation history summary
python3 "$MIAODA_API" conversation-history --app-id app-abc123xyz

# Only show the last 3 turns
python3 "$MIAODA_API" conversation-history --app-id app-abc123xyz --limit 3

# Show full content without truncation
python3 "$MIAODA_API" conversation-history --app-id app-abc123xyz --full
```

**Returns:** JSON Lines, one entry per meaningful turn:

```json
{"eventId": 5, "role": "user", "type": "message", "content": "创建一个待办事项应用..."}
{"eventId": 865, "role": "agent", "type": "file", "content": "[file: 需求文档.md]"}
{"eventId": 880, "role": "user", "type": "message", "content": "生成应用"}
```

**Use Cases:**
- Quickly understand what happened in previous sessions before resuming work
- Determine which phase the app is in (PRD refinement / generated / modified)
- Check for unfinished modifications or cancelled tasks

---

## chat

Start or continue a conversation to create or modify an application.

**Usage:**

```text
python3 "$MIAODA_API" chat --text "description" [options]
```

**Required Parameters:**
- `--text TEXT`: The message/instruction to send

**Optional Parameters:**
- `--context-id CONTEXT_ID`: Conversation ID of an existing app.
- `--app-id APP_ID`: Application ID of an existing app.
- `--query-mode {standard,pro,ultra}`: Reasoning tier (default: standard). `standard` is fast and suits everyday tasks; `pro` balances speed and quality for complex tasks; `ultra` does deep reasoning for professional or intricate tasks. Raise it for an elaborate app and keep `standard` for small edits.
- `--poll-interval SECONDS`: Base seconds between trajectory polls while events keep arriving (default: 2.0)
- `--max-poll-interval SECONDS`: Upper bound for the idle backoff; the interval doubles on each event-free poll up to this value. Set `<= --poll-interval` for a fixed rate (default: 15.0)
- `--last-event-id EVENT_ID`: Start eventId for trajectory polling. Omit it (the default) to auto-probe the trajectory tip before sending, so only this turn's events are reported. Use `-1` to replay history. This command still sends a new message. Resume interrupted polling with `trajectory --app-id $APP_ID --last-event-id $EVENT_ID`.
- `--fetch-timeout SECONDS`: Per-request timeout for each trajectory fetch (default: 10)
- `--no-stream`: Return raw chat POST response without trajectory polling
- `--prompt-generate`: After polling, interactively ask whether to submit app generation if the Generate App action is available
- `--node-json JSON`: **LGUI mode** — pass a JSON string describing the currently-selected UI node (file path, line range, tag, current styles, etc.). When set, an extra `kind: "data"` part is appended to the request so the Agent can pinpoint the exact node instead of searching the codebase. See the **LGUI (Live-GUI) Node-Scoped Editing** section below.

**Multi-turn safety:** by default `chat` reads the trajectory's highest `eventId` *before* POSTing and polls from there, so the reported `needGenerateApp` reflects only the current turn. Passing `--last-event-id -1` replays the whole history, where a `prdAgentAction` left over from an earlier turn may still advertise a Generate App button and cause a redundant `generate-app` call.

**Output:** the first line is `{"appId": "...", "conversationId": "..."}`, followed by the turn's trajectory events, and the last line is `{"needGenerateApp": ..., "requirementType": ..., "appType": ...}`, printed once the turn has ended. Read the complete output; piping the running command into `head` or `tail` drops lines the next step depends on. To keep events visible while saving a copy, pipe stdout through `tee` as shown in *Waiting for a Turn to End*.

> **⚠️ IMPORTANT — `--app-id` and `--context-id` must always be used together.**
>
> | Intent | `--app-id` | `--context-id` |
> |--------|-----------|----------------|
> | Create a brand-new app | omit | omit |
> | Continue / modify an existing app | required | required (conversationId) |
>
> Passing `--app-id` **without** `--context-id` will **NOT** modify the existing app.
> The platform will silently create a **new** app every time. The CLI will now raise an error in this case to prevent accidental app proliferation.

**Examples:**

**1. Create a new application:**

```bash
python3 "$MIAODA_API" chat --text "创建一个待办事项管理应用"
```

Response includes `appId` and `contextId` for subsequent calls.

**2. Continue conversation (refine PRD):**

```bash
python3 "$MIAODA_API" chat \
  --text "添加优先级标记功能" \
  --app-id app-abc123xyz \
  --context-id conv-def456uvw
```

**3. Modify existing generated app:**

```bash
python3 "$MIAODA_API" chat \
  --text "把按钮颜色改成蓝色" \
  --app-id app-abc123xyz \
  --context-id conv-def456uvw
```

**4. LGUI mode — modify one specific UI node:**

```bash
python3 "$MIAODA_API" chat \
  --text "改成蓝底黑字" \
  --app-id app-abc123xyz \
  --context-id conv-def456uvw \
  --node-json '{"type":"node","node":{"id":"src/pages/HomePage.tsx:30:8","path":"src/pages/HomePage.tsx","line":"30","endLine":"35","tag":"H1","content":{"text":"HelloWorld"},"style":{"color":"rgb(46, 26, 15)","backgroundColor":"rgba(0, 0, 0, 0)"}}}'
```

**Important Notes:**
- Extract `appId` and `contextId` from the response and save them
- Use these IDs for all subsequent operations on the same app
- The first `chat` creates the app and starts PRD refinement
- After generation, `chat` directly modifies the app (no `generate-app` needed)

---

# LGUI (Live-GUI) Node-Scoped Editing

LGUI mode lets a `chat` message carry **the exact UI node the user is pointing
at**, so the platform edits that node directly instead of inferring the target
from natural language alone.

## Difference from a plain chat

A plain `chat` sends only text:

```json
"parts": [
  {"kind": "text", "text": "把整体配色换成暖色调的橙粉渐变风格"}
]
```

The Agent must search the codebase itself to work out what to change.

LGUI appends one extra `kind: "data"` part alongside the text:

```json
"parts": [
  {"kind": "text", "text": "改成蓝底黑字"},
  {
    "kind": "data",
    "data": {
      "type": "node",
      "node": {
        "id": "src/pages/HomePage.tsx:30:8",
        "path": "src/pages/HomePage.tsx",
        "line": "30",
        "endLine": "35",
        "isRoot": false,
        "tag": "H1",
        "content": {
          "text": "HelloWorld",
          "className": "gradient-text text-5xl font-bold",
          "allowLink": true
        },
        "customAttr": {"href": null, "target": null},
        "style": {
          "color": "rgb(46, 26, 15)",
          "fontSize": "72px",
          "fontFamily": "\"Space Grotesk\"",
          "margin": "0px",
          "radius": "0px",
          "backgroundColor": "rgba(0, 0, 0, 0)",
          "backgroundImage": "linear-gradient(135deg, rgb(249, 115, 22), rgb(236, 72, 153))",
          "borderColor": "rgb(245, 230, 214)",
          "borderWidth": "0px",
          "borderStyle": "solid"
        }
      }
    }
  }
]
```

Everything else in the request — `contextId`, `metadata`, `queryMode`, the
lifecycle, the trajectory polling — is identical to a plain `chat`. LGUI is
purely additive.

## Node fields

| Field | Meaning |
|-------|---------|
| `id` | Node identifier, conventionally `<path>:<line>:<column>` |
| `path` | Source file containing the node |
| `line` / `endLine` | Line range of the node in that file |
| `isRoot` | Whether this is the root node of the page |
| `tag` | HTML/JSX tag name (e.g. `H1`, `DIV`, `BUTTON`) |
| `content.text` | Current visible text |
| `content.className` | Current class list |
| `content.allowLink` | Whether the node may carry a link |
| `customAttr` | Element attributes such as `href` / `target` |
| `style` | Current computed styles (color, font, spacing, border, background…) |

Only `path` plus a line range is strictly needed to locate a node; the more
fields you supply, the less the Agent has to re-derive, and the more reliably a
relative instruction ("改成蓝底黑字", "字号再小一点") resolves.

## Usage

```bash
python3 "$MIAODA_API" chat \
  --text "改成蓝底黑字" \
  --app-id $APP_ID \
  --context-id $CONTEXT_ID \
  --node-json '<json>'
```

`--node-json` accepts either form:

* the wrapper — `{"type":"node","node":{...}}`
* the bare node object — `{"id":"...","path":"...","line":"30",...}` (the CLI
  wraps it automatically)

Invalid JSON, or JSON that is not an object, exits with an error before any
request is sent.

## When to use LGUI vs plain chat

| Situation | Use |
|-----------|-----|
| User selected/clicked a specific element and you have its node data | `--node-json` |
| Change is scoped to one element ("这个标题改成蓝底黑字") | `--node-json` |
| Global change ("整体配色换成暖色调") | plain `chat` |
| Change spans multiple pages or components | plain `chat` |
| Adding a feature or new page | plain `chat` |
| You do not have real node data | plain `chat` — **never fabricate a node** |

**Do not invent node data.** A wrong `path` or line range points the Agent at
the wrong code. Node data must come from an actual selection source (the Miaoda
editor's element picker, or a caller that captured it). Without it, send a plain
`chat` and let the platform locate the target.

**Also note:**
- LGUI applies to **generated** apps — it edits existing UI code, so there must
  already be code to point at. It is not for the PRD stage.
- `--node-json` carries **one** node. For several elements, send one `chat` per
  node, updating `conversationId` from each response, or describe the change in
  plain text.

---

## trajectory

Poll trajectory events until the task reaches a terminal state.

**Usage:**

```text
python3 "$MIAODA_API" trajectory --app-id $APP_ID [options]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--last-event-id EVENT_ID`: Start eventId; -1 = all events from beginning (default: -1)
- `--poll-interval SECONDS`: Base seconds between polls while events keep arriving (default: 2.0)
- `--max-poll-interval SECONDS`: Upper bound for the idle backoff; the interval doubles on each event-free poll up to this value. Set `<= --poll-interval` for a fixed rate (default: 15.0)
- `--fetch-timeout SECONDS`: Per-request timeout in seconds (default: 10)
- `--sse`: Use legacy SSE streaming instead of polling

**Example:**

```bash
python3 "$MIAODA_API" trajectory --app-id app-abc123xyz
```

**Polling cadence:** the wait adapts to how busy the stream is. It stays at `--poll-interval` while events keep arriving, so interactive PRD turns stay responsive, and doubles up to `--max-poll-interval` across event-free rounds, so a 5–10 minute generation costs tens of requests instead of hundreds. Any new event resets the interval to the base value.

**Use Cases:**
- Monitor conversation / generation progress
- Detect when PRD refinement is complete (look for Generate App button in `result.artifact.parts[].data.actions[]`)
- Verify generation has completed

---

## fetch-trajectory

Fetch one batch of trajectory events (single request, no polling loop).

**Usage:**

```text
python3 "$MIAODA_API" fetch-trajectory --app-id $APP_ID [options]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--last-event-id EVENT_ID`: Fetch events after this eventId; -1 = all (default: -1)
- `--fetch-timeout SECONDS`: Request timeout in seconds (default: 10)

**Example:**

```bash
# First call — get all events (note maxEventId from stderr)
python3 "$MIAODA_API" fetch-trajectory --app-id app-abc123xyz

# Subsequent calls — incremental fetch
python3 "$MIAODA_API" fetch-trajectory --app-id app-abc123xyz --last-event-id 345
```

Events are printed to stdout as JSON lines; `{"maxEventId": N, "isTerminal": bool}` is printed to stderr.

**Generate App readiness:** Inspect `result.artifact.parts[].data.actions[]` for an action with `event.name = "generateApp"` in the current turn while `data.is_generated` is not true. Example:

```json
{"type":"button","label":"Generate App","value":"Generate App","event":{"name":"generateApp"}}
```

Check the event name, regardless of the label or whether the action includes a `type` field. Ignore historical actions and already generated apps.

---

## generate-app

Submit app-generation confirmation and return immediately with `appId`/`conversationId` plus the app name (`appName`).

**Usage:**

```text
python3 "$MIAODA_API" generate-app --app-id $APP_ID --context-id $CONTEXT_ID [options]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID
- `--context-id CONTEXT_ID`: Conversation ID from the latest chat response

**Optional Parameters:**
- `--query-mode {standard,pro,ultra}`: Reasoning tier (default: standard). `standard` is fast and suits everyday tasks; `pro` balances speed and quality for complex tasks; `ultra` does deep reasoning for professional or intricate tasks. Match it to the app's complexity — generation is the expensive step, so an elaborate build is worth `pro` or `ultra`.
- `--watch`: Block and poll trajectory until generation completes **(recommended)** (default: return immediately)
- `--poll-interval SECONDS`: Base seconds between polls when `--watch` is set, while events keep arriving (default: 2.0)
- `--max-poll-interval SECONDS`: Upper bound for the idle backoff when `--watch` is set; the interval doubles on each event-free poll up to this value. Set `<= --poll-interval` for a fixed rate (default: 15.0)
- `--last-event-id EVENT_ID`: Start eventId when `--watch` is set. Omit it (the default) to auto-probe the trajectory tip before sending, so the watch skips the preceding PRD conversation. Use `-1` to replay history. This command still submits generation. Resume an interrupted watch with `trajectory --app-id $APP_ID --last-event-id $EVENT_ID`.
- `--fetch-timeout SECONDS`: Per-request timeout in seconds when `--watch` is set (default: 10)

**Example:**

```bash
# Recommended: submit and block until generation finishes
python3 "$MIAODA_API" generate-app \
  --app-id app-abc123xyz \
  --context-id conv-def456uvw \
  --watch

# Alternative: submit and return immediately — check status later with fetch-trajectory
python3 "$MIAODA_API" generate-app \
  --app-id app-abc123xyz \
  --context-id conv-def456uvw
```

**Returns:** A JSON line on stdout with `appId`, `conversationId` and `appName`:

```json
{"appId": "app-abc123xyz", "conversationId": "conv-def456uvw", "appName": "待办事项应用"}
```

- With `--watch`, trajectory events are streamed to stdout first and this result line is printed last; without `--watch` it is the only stdout output.
- `appName` is the app's `name`, fetched right after the confirmation (after
  polling when `--watch` is set, so it reflects the finished app); omitted if
  the name cannot be determined.
- The name lookup is best-effort: on failure a warning is printed to stderr
  and the command still succeeds with `appId`/`conversationId`.
- This identifier/name line and a terminal watch exit do not prove generation
  success. Check actual platform results, artifacts, application detail, and
  current-turn trajectory before claiming the app was generated.

**Important:**
- Only call this **once** during initial creation
- Call **only** when trajectory contains a Generate App button in `result.artifact.parts[].data.actions[]`: an action with `event.name = "generateApp"` in the current turn while `data.is_generated` is not true (label may vary by locale; use event name for the check). This indicates PRD is ready.
- Do **not** call again for modifications after the first generation
- After this command, use `chat` to modify the generated app

> * **Never** call this command when `chat` returns `"needGenerateApp": false`.
>   General tasks (reports, PPT, analysis) complete in the `chat` step and
>   do not have a generation stage.

---

## cancel-chat

Cancel the task currently running in an app's conversation (a `chat` turn or a `generate-app` run).

**Usage:**

```text
python3 "$MIAODA_API" cancel-chat --app-id $APP_ID [--context-id $CONTEXT_ID]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--context-id CONTEXT_ID`: Conversation ID of the running task. If omitted, it is resolved from the app's trajectory (same as `get-context-id`)

**Example:**

```bash
python3 "$MIAODA_API" cancel-chat \
  --app-id app-abc123xyz \
  --context-id conv-def456uvw
```

**Returns:** `{"appId": "app-abc123xyz", "conversationId": "conv-def456uvw", "state": "canceled"}`

The command exits with an error unless the platform confirms the cancellation (`state` is `canceled`).

**Important:**
- `chat` and `generate-app --watch` block until the task finishes. Run `cancel-chat` from a **separate process** to stop them.
- Interrupting the local process (Ctrl-C, timeout, kill) does **not** stop the task on the platform. Only `cancel-chat` does.
- Only the running task is cancelled. The application and the conversation are kept; keep using the same `appId` and `conversationId`.
- A `chat`, `generate-app --watch`, or `trajectory` process that is still running exits once the `canceled` event appears in the trajectory. A cancelled `chat` still prints its `needGenerateApp` summary line; do **not** read that as a finished general task.
- `appFocus` changes only if the app was `UNDER_CREATING` (a generation in progress) when cancelled. The platform then restores it: `NOT_GENERATE` if the app had never been generated (generation can be submitted again with `generate-app`), `DESIGNING` if a regeneration of an already generated app was cancelled. In any other state `appFocus` is left unchanged; for example, a published app (`RELEASED`) stays `RELEASED` when an edit is cancelled. Confirm with `app-detail`.
- Cancel only when the user asks to stop. Do not cancel just because a task is slow.

---

## publish

Trigger deployment to production.

**Usage:**

```text
python3 "$MIAODA_API" publish --app-id $APP_ID [options]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID to publish

**Optional Parameters:**
- `--env ENV`: Target environment (default: PRODUCE)
- `--wait`: Auto-poll publish status until SUCCESS or FAILED
- `--poll-interval SECONDS`: Base seconds between publish-status checks when `--wait` is set (default: 3.0)
- `--max-poll-interval SECONDS`: Upper bound for the backoff while the status stays unchanged. Set `<= --poll-interval` for a fixed rate (default: 8.0)
- `--max-wait SECONDS`: Give up waiting after this many seconds (default: 300)

**Examples:**

**1. Publish and manually check status:**

```bash
python3 "$MIAODA_API" publish --app-id app-abc123xyz
```

Returns `releaseId` immediately. Then poll with `publish-status`.

**2. Publish and auto-wait for completion (recommended):**

```bash
python3 "$MIAODA_API" publish --app-id app-abc123xyz --wait
```

This polls automatically and exits when deployment succeeds or fails.

**Polling cadence:** a release takes roughly 20–60 seconds. The interval starts at `--poll-interval` and doubles up to `--max-poll-interval` while the reported status stays unchanged; every status transition (`PROCESSING` → `RUNNING` → `UNDER_RELEASE`) resets it to the base value. A sleep is never allowed to overshoot `--max-wait`.

**Important:**
- Application must be generated at least once before publishing
- After successful publish, use the public URL returned by the platform. Do not
  construct it from `appId`.
- The current release's final `SUCCESS` is this attempt's success evidence.
  A historical public URL does not prove this attempt succeeded. If `SUCCESS`
  lacks a public URL, check the existing release, saved output, and `app-detail`;
  if still missing, report it without republishing or substituting a preview.
  After a command error, recover the existing release status before considering
  a retry; never retry a confirmed `SUCCESS` or an in-progress release.

---

## publish-status

Check the status of a deployment.

**Usage:**

```bash
python3 "$MIAODA_API" publish-status --release-id $RELEASE_ID
```

**Required Parameters:**
- `--release-id RELEASE_ID`: Release ID from `publish` command

**Example:**

```bash
python3 "$MIAODA_API" publish-status --release-id $RELEASE_ID
```

Replace `{release_id}` with the release ID returned by the preceding `publish` command.

**Returns:** JSON with status: `PROCESSING`, `RUNNING`, `SUCCESS`, or `FAILED`

**Usage Pattern:**

```bash
# Publish only after an explicit request; save the COMPLETE response before parsing.
# A public app card may follow the JSON, and does not prove this release succeeded.
python3 "$MIAODA_API" publish --app-id app-abc123xyz > publish.out || exit 1
RELEASE_ID=$(python3 - <<'PY'
import json
from pathlib import Path

result, _ = json.JSONDecoder().raw_decode(Path('publish.out').read_text().lstrip())
release_id = result.get('data', {}).get('releaseId')
if not release_id:
    raise SystemExit('No releaseId returned; inspect the saved response before retrying.')
print(release_id)
PY
) || exit 1

# Poll the existing release; never submit another publish while it is processing.
while true; do
  python3 "$MIAODA_API" publish-status --release-id $RELEASE_ID > publish-status.json || exit 1
  STATUS=$(python3 - <<'PY'
import json
from pathlib import Path

result = json.loads(Path('publish-status.json').read_text())
print(result.get('data', {}).get('status', ''))
PY
) || exit 1
  printf 'Status: %s\n' "$STATUS"
  case "$STATUS" in
    SUCCESS) break ;;
    FAILED) exit 1 ;;
    PROCESSING|RUNNING|UNDER_RELEASE) ;;
    *) echo "Unknown release status. Check the existing release." >&2; exit 1 ;;
  esac
  sleep 5
done
```

**Tip:** Use `publish --wait` to avoid manual polling.

---

## download-source

Download the full generated application source ZIP.

Use this command when the user asks for the complete source code of a Miaoda application, a source ZIP, or a local copy of the generated app project.

**Usage:**

```text
python3 "$MIAODA_API" download-source --app-id $APP_ID [options]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--env ENV`: Source environment (default: DEV)
- `--output PATH`: Save the ZIP to a specific local path
- `--print-url`: Print the download URL without saving the file

**Examples:**

```bash

# Download to an inferred local filename
python3 "$MIAODA_API" download-source --app-id app-abc123xyz

# Download to a specific local path
python3 "$MIAODA_API" download-source --app-id app-abc123xyz --output ./source.zip

# Only print the source ZIP download URL
python3 "$MIAODA_API" download-source --app-id app-abc123xyz --print-url
```

**Returns:** JSON containing `appId`, `name`, `downloadUrl`, and `localPath` when a file is saved.

**Rule:** Use `download-source` for complete application source code. Do not use Agent workspace file commands for this purpose.

---

## list-task-files

List files in the Agent workspace task directory for an application.

Use this command before downloading a specific Agent task artifact, especially when the exact filename is unknown.

**Usage:**

```text
python3 "$MIAODA_API" list-task-files --app-id $APP_ID [--include-docs-dir]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID

**Optional Parameters:**
- `--include-docs-dir`: Include docs directory files in the listing

**Example:**

```bash
python3 "$MIAODA_API" list-task-files --app-id app-abc123xyz
```

**Returns:** JSON containing Agent workspace files, paths, sizes, update times, and source labels.

---

## download-task-file

Download one file from the Agent workspace task directory.

Use this command when the user asks for a specific Agent-generated task artifact, such as a report, image, document, JSON file, or other file listed by `list-task-files`.

**Usage:**

```text
python3 "$MIAODA_API" download-task-file --app-id $APP_ID --filename $FILENAME [options]
```

**Required Parameters:**
- `--app-id APP_ID`: Application ID
- `--filename FILENAME`: File name or `/workspace/{appId}/tasks/...` path

**Optional Parameters:**
- `--output PATH`: Save the file to a specific local path
- `--print-url`: Print the download URL without saving the file

**Examples:**

```bash

# Download by filename
python3 "$MIAODA_API" download-task-file --app-id app-abc123xyz --filename report.pdf --output ./report.pdf

# Download by task path returned from list-task-files
python3 "$MIAODA_API" download-task-file \
  --app-id app-abc123xyz \
  --filename /workspace/app-abc123xyz/tasks/report.pdf
```

**Returns:** JSON containing `appId`, `filename`, `downloadUrl`, `thumbnailUrl` for images, and `localPath` when a file is saved.

**Rule:** Use `list-task-files` first when the user asks for Agent workspace artifacts but does not provide an exact filename.

---

# Download Generated Artifacts

For an authorized download, agents must use these commands:

- Webpage/HTML generation and modification default to platform delivery, not a
  local copy. Only an explicit download, export, or save-locally request
  authorizes source/HTML downloads; “generate HTML” alone does not. Necessary
  file listing for content discovery is not permission to download. This does
  not add a report/PPT download ban; see the
  @references/contracts.md — 网页和 HTML 交付.
- Use `download-source` when the user wants the complete generated application source ZIP.
- Use `list-task-files` and `download-task-file` when the user wants a specific Agent workspace artifact.
- Do not call platform HTTP APIs directly.
- Do not invent local paths. Only report a local file path after the CLI successfully saves the file and returns `localPath`, and the file exists.
- For an explicit download-link request, `--print-url` returns the actual `downloadUrl` without saving; do not claim a local file was created.
- If a generation or modification is still running, wait for completion before an authorized download of the latest source ZIP.

---

# Complete Workflow Examples

## Example 1: Create and Deploy a New App

```bash
# Set MIAODA_API to the absolute path resolved from this SKILL.md.
MIAODA_API="<skill-directory>/scripts/miaoda_api.py"

# Step 1: Create app via chat. It returns when this turn ends; keep the whole
# output in a file (first line: appId + conversationId, last line: needGenerateApp).
python3 "$MIAODA_API" chat --text "创建一个简单的计数器应用" > chat-1.jsonl || exit 1
APP_ID=$(python3 -c 'import json, sys; print(json.loads(sys.stdin.readline())["appId"])' < chat-1.jsonl) || exit 1
CONTEXT_ID=$(python3 -c 'import json, sys; print(json.loads(sys.stdin.readline())["conversationId"])' < chat-1.jsonl) || exit 1
NEED_GENERATE=$(tail -n 1 chat-1.jsonl | python3 -c 'import json, sys; print(json.dumps(json.load(sys.stdin)["needGenerateApp"]))') || exit 1

# Step 2: Generate only when the PRD offers a Generate App button.
# --watch waits until generation finishes.
if [ "$NEED_GENERATE" = "true" ]; then
  python3 "$MIAODA_API" generate-app \
    --app-id $APP_ID \
    --context-id $CONTEXT_ID \
    --watch > generate.jsonl || exit 1
else
  # Check the actual result. If clarification is needed, continue with both IDs.
  # Do not call generate-app yet.
  tail -n 1 chat-1.jsonl
fi

# After exit, verify actual generation success from platform results/artifacts/detail/trajectory.
# IDs, a terminal exit, or preview alone do not prove success. STOP and report the verified result.
# Default webpage/HTML delivery stays on the platform; do not proactively download a local copy.
# Do NOT publish automatically — publish only when the user explicitly asks to deploy:
# python3 "$MIAODA_API" publish --app-id $APP_ID --wait

```

---

## Example 2: Modify an Existing App

> **IMPORTANT — Always update `CONTEXT_ID` from each `chat` response.**
>
> Each `chat` call prints a JSON header line `{"appId": "...", "conversationId": "..."}`.
> The platform may return an updated `conversationId` in this response.
> **Always capture it and use it for the next `chat` call**, or the next round will create a brand-new app.

```bash
# Set MIAODA_API to the absolute path resolved from this SKILL.md.
MIAODA_API="<skill-directory>/scripts/miaoda_api.py"

APP_ID="app-abc123xyz"

# Step 1: Save the COMPLETE detail output; it may include a marker after the JSON.
# Parse the first JSON object only AFTER app-detail exits, without a truncating pipe.
python3 "$MIAODA_API" app-detail --app-id $APP_ID > app-detail.out || exit 1
CONTEXT_ID=$(python3 - <<'PY'
import json
from pathlib import Path

text = Path('app-detail.out').read_text()
detail, _ = json.JSONDecoder().raw_decode(text.lstrip())
print(detail.get('data', {}).get('conversationId', ''))
PY
)

# Abort early if conversationId is missing (app may have no history yet)
if [ -z "$CONTEXT_ID" ] || [ "$CONTEXT_ID" = "null" ]; then
  echo "Error: could not retrieve conversationId. Try: get-context-id --app-id $APP_ID"
  exit 1
fi

# Step 2 (optional): Review conversation history to understand previous work
python3 "$MIAODA_API" conversation-history --app-id $APP_ID

# Step 3a: First modification. Keep the whole output until exit; verify actual
# modification success, then capture the UPDATED conversationId from its first line
python3 "$MIAODA_API" chat \
  --text "把背景颜色改成深色模式" \
  --app-id $APP_ID \
  --context-id $CONTEXT_ID > chat-2.jsonl || exit 1
CONTEXT_ID=$(python3 -c 'import json, sys; print(json.loads(sys.stdin.readline())["conversationId"])' < chat-2.jsonl) || exit 1   # ← UPDATE for next round

# Step 3b: Second modification — starts only after 3a has returned, with the updated CONTEXT_ID
python3 "$MIAODA_API" chat \
  --text "添加暗黑模式切换按钮" \
  --app-id $APP_ID \
  --context-id $CONTEXT_ID > chat-3.jsonl || exit 1
CONTEXT_ID=$(python3 -c 'import json, sys; print(json.loads(sys.stdin.readline())["conversationId"])' < chat-3.jsonl) || exit 1   # ← UPDATE again

# Step 4: Re-publish ONLY when the user explicitly asks to deploy the changes.
# Do not publish automatically after a modification.
# python3 "$MIAODA_API" publish --app-id $APP_ID --wait
```

---

# Command Semantics

## chat

Used to:

* create a new application
* refine PRD specifications
* modify an existing generated application

For a new application, `chat` creates the project and begins the PRD stage.

For an existing application, `chat` performs iterative modifications.

---

## trajectory

Streams conversation progress and system events.

Use this to determine:

* whether PRD generation is ongoing
* whether the app is ready for generation (see generate-app condition below)
* whether generation has completed

---

## generate-app

Triggers application generation.

Call **only** when trajectory contains a Generate App button in `result.artifact.parts[].data.actions[]`: an action with `event.name = "generateApp"` in the current turn while `data.is_generated` is not true. This indicates PRD is ready. Do **not** rely on text alone—the button structure is the authoritative signal.

Call **once** during initial creation. Do not call again for modifications.

---

## cancel-chat

Stops the task currently running in the conversation.

Use only when the user asks to stop. A `canceled` state is terminal but is not
completion; check `app-detail` before continuing.

---

## publish

Triggers application deployment.

Run **only** when the user explicitly requests publishing / deployment (e.g.
"发布/上线/部署这个应用"). Do **not** call it automatically after `generate-app`
or after a modification `chat`.

Use `--wait` flag to auto-poll status (recommended).

Treat `SUCCESS` as terminal. Missing or malformed downstream output is not
evidence that deployment failed and must not trigger another publish.

---

## publish-status

Polls deployment progress until the release completes.

Not needed if using `publish --wait`.

---

# Error Handling

## IAM AccessKey Validation Failed

**Symptom:**

```
IAM access key validation failed.
```

**Cause:**

The configured API key is invalid or missing. Ask the user for a valid key and
store it with `login --stdin`, or provide `MIAODA_API_KEY` / `--api-key` for the
current process.

**Resolution:**

1. Go to the Miaoda(秒哒) official website:

   https://www.miaoda.cn

2. Sign in, open “秒哒 Skill” from your profile menu, and copy the API key under “连接 WorkBuddy”.

3. Provide the key to the assistant once in the conversation so it can store it with `login --stdin`; users who prefer not to send it in chat can run `login` in a terminal instead:

   ```bash
   python3 "$MIAODA_API" login --stdin <<'MIAODA_KEY'
   <user-provided-api-key>
   MIAODA_KEY
   ```

4. Use `logout` to remove the stored key. `MIAODA_API_KEY` and `--api-key` remain available for one-off overrides; the CLI does not load `.env` files.

---

## 秒点不足 (Insufficient Credits)

**Symptom:**

```
[秒点不足] 您的秒点余额不足，无法继续操作。
请前往秒哒官网充值：https://www.miaoda.cn
```

Or within an error message:

```
秒点不足，您可明日再来，或邀请新人立即获得秒点奖励。
```

**Cause:**

Your Miaoda account does not have enough 秒点 (Credits) to perform this operation (e.g., generating or publishing an app).

**Resolution:**

Visit the official Miaoda website to recharge your credits:

**https://www.miaoda.cn**

Log in → navigate to the recharge page → complete payment. Credits are credited immediately.

---

# Error Handling Guidance

Agents should handle the following situations:

* generation requested before the platform indicates readiness
* publish requested before generation has completed
* missing `appId` or `conversationId` (use `get-context-id` to recover a lost `conversationId`)
* interrupted trajectory stream
* task that must be stopped early (interrupting the local process does not stop it; use `cancel-chat`)
* failed deployment status
* incorrect or missing parameter values

After a publish command returns successfully, do not republish solely because
downstream UI output or a frontend event is missing. Only a command-level
failure or an explicit final `FAILED` deployment status permits a retry.

If workflow state is unclear, inspect the trajectory or application detail before taking the next action.

**Pro Tips:**
- Always check command `--help` when unsure about parameters
- Use `--wait` flag with `publish` to simplify deployment
- Save `appId` and `contextId` from first `chat` response
- Only call `generate-app` once during initial creation
- After generation, use `chat` directly for modifications
- **Never publish automatically.** Treat `generate-app` as the end of creation
  and publish only when the user explicitly asks to deploy / 发布 / 上线
- To stop a running `chat` or `generate-app --watch`, run `cancel-chat` from a separate process
- Do not pipe `chat` and `generate-app --watch` into `head` or `tail`; read them until they exit. Pipe stdout through `tee` only when a live view and a complete saved copy are both needed

---

# Final Output Contract

When reporting back to the user, follow the single detailed
@references/contracts.md — 地址类型和访问权限.

* Say what this turn actually produced, backed by this turn's success evidence.
  A terminal exit, IDs, or preview does not prove generation/modification
  success or publishing. Report failures, cancellation, or unconfirmed results
  honestly; do not turn a preview into a success claim.
* Default webpage/HTML delivery stays on Miaoda; do not proactively download
  source/HTML task files or create local copies. Generation is not download
  permission. Explicit download/export/save-locally requests retain the
  `--print-url` / actual `localPath` options; this is not a report/PPT ban.
* `data.previewUrl` may be given as **development preview — developer login
  required**. If it is empty or absent, say the preview was not obtained. Do not
  fabricate project URLs or respond to login requirements by downloading or
  automatically publishing.
* Do not deliver development sandbox hosts or API base/internal API addresses.
  Do not use a blanket editor/internal ban to exclude a properly labeled real
  project preview.
* Report this release's `SUCCESS` separately from any historical public entry.
  Deliver only the public URL actually returned by the CLI/platform. If
  `SUCCESS` has no URL, check the existing release and saved results/detail;
  if still missing, say **publish succeeded, but no public URL was obtained**.
  Do not republish, construct a URL, or substitute a preview.
* Pass through an `mcp-app` marker exactly as printed **only if it satisfies the
  public-card contract**. Its `url` must be a real published public entry;
  optional `editUrl` may only be a real returned project preview requiring
  developer login. Omit missing actual values rather than constructing them.
  Do not reuse historical sandbox cards, rewrite noncompliant markers, or
  paste marker JSON into prose. CLI output structure stays unchanged.

Short delivery endings (placeholders, not actual results) are in
@references/examples_zh.md and @references/examples_en.md.
