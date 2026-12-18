# CLI 输出和状态契约

本文件描述 skill 调用方需要依赖的 CLI 契约。命令参数以 `scripts/miaoda_api.py --help` 为最终来源。

## 子命令集合

当前 CLI 提供以下 16 个子命令。

```text
login
logout
list-apps
app-detail
chat
generate-app
cancel-chat
trajectory
get-context-id
conversation-history
fetch-trajectory
publish
publish-status
download-source
list-task-files
download-task-file
```

平台请求都通过 CLI 发送。脚本使用 Python 标准库 HTTP 实现，不需要安装 `requests`。

## 认证和退出码

- `login` 将 API key 保存到用户级凭证文件，供后续对话复用；`logout` 删除该文件。两者不访问平台。
- 凭证优先级为 `--api-key` > `MIAODA_API_KEY` > `login` 保存的本地凭据。
- 普通用户不需要终端：CLI 返回缺少密钥时，助手请用户提供一次 key，并用 `login --stdin` 保存后继续原任务；用户也可把 key 写入临时文件后重定向输入。终端 `login` 的隐藏输入是可选的更高安全替代。
- 本地凭据路径为 `~/.workbuddy/miaoda-app-builder/credentials.json`（Windows 为 `%USERPROFILE%\.workbuddy\miaoda-app-builder\credentials.json`），目录权限 0700、文件权限 0600，原子写入并拒绝符号链接。文件是本地明文凭据，依赖文件权限保护，不要共享、同步或提交该目录。
- `login` 默认使用隐藏交互输入；对话内或文件输入使用 `--stdin`。助手不得在回复中复述 key，不得把 key 写入 skill 文件、日志或 ZIP，也不得通过命令行参数传递；CLI 输出不打印密钥。对话内配置会留在会话记录中，应提示使用专用 key，会话可能被分享或导出时改用终端或临时文件。
- CLI 不读取 `.env` 文件。凭证文件损坏、权限过宽或被符号链接时，仅在 stderr 提示，不影响其他凭证来源。
- 缺少 API key、参数错误、HTTP 错误和业务失败都会以失败退出。
- 失败时应同时保留 stdout 和 stderr，便于区分平台响应与 CLI 错误。
- 秒点不足等业务错误可能带有充值提示，不能当作网络错误重试。
- 业务命令捕获 Ctrl-C 后以 `130` 退出。中断本地轮询不会取消平台任务。

## stdout 和 stderr

- stdout 承载命令结果、JSON、JSONL 事件和用户需要的公开结果。
- stderr 承载进度、诊断信息、轮询提示和错误上下文。
- `chat`、`trajectory`、`generate-app --watch` 和 `publish --wait` 的输出可能包含多行事件。
- 运行中的命令必须完整读取到进程退出。命令完成后才能从文件中解析首行、末行或最终 JSON。
- 需要同时保留实时展示和完整副本时，可将 stdout 通过 `tee` 写入文件；`tee` 会持续读到命令退出，不会截断。stderr 应单独保留，并用 `pipefail` 等方式保留 CLI 的退出码。不能使用 `head`、`tail`、`grep` 或提前关闭输出的管道。

## chat 输出

新建时省略两个标识。修改时，流式和 `--no-stream` 模式都要求同时提供有效的 `--app-id` 和 `--context-id`。确认生成也需要这两个标识。

默认流式 `chat` 使用 JSON Lines。

- 首行通常包含 `appId` 和 `conversationId`。
- 中间行是平台轨迹事件或响应内容。
- 轨迹事件可能包含 `result.artifact.parts[].data.actions[]`。
- 当本轮 `prdAgentAction` 的 `is_generated` 不为 `true`，且存在 `event.name` 为 `generateApp` 的 action 时，才具备调用 `generate-app` 的条件。
- 最终行包含本轮完成信息，可能包含 `needGenerateApp`、`appType` 或 `requirementType`。
- `needGenerateApp: false` 时，不能调用 `generate-app`。

`--no-stream` 返回单次 chat 响应，适用于不需要轨迹轮询的调用。

## 标识字段

- `appId` 标识秒哒应用。
- `conversationId` 标识应用当前对话上下文。
- CLI 的 `--context-id` 参数传入 `conversationId`。
- 继续已有应用时需要同时传入 `--app-id` 和 `--context-id`。
- 缺少 `conversationId` 时，先使用 `app-detail` 或 `get-context-id` 恢复，不要猜测或创建新的上下文。

## generate-app 输出

- `generate-app` 只提交初次应用生成确认。
- `generate-app --watch` 会持续读取轨迹并等待本轮终态。
- 返回应用和会话标识不等于生成成功；命令退出或轨迹终态也可能对应失败、取消或结果未确认。
- 只有平台返回的本次成功结果及实际生成产物，或应用详情、当前轮次轨迹中的实际成功证据，才能支持“生成成功”或“修改完成”的结论。预览地址、应用 ID、会话 ID 不能单独作为成功证据。
- 证据不足时报告已取得的状态及未确认项，不宣称成功。生成或修改成功不代表发布成功，也不触发自动发布。
- 已生成应用的后续修改继续使用 `chat`。

## app-detail 输出

- 默认会尝试从轨迹补充 `conversationId`。
- `--no-context` 跳过上下文补充。
- `data.appFocus` 用于判断是否满足发布前置条件。
- `data.previewUrl` 是 CLI 按项目路由规则生成的开发预览入口（`https://www.miaoda.cn/projects/<app_id>/`），需开发者登录，不是公开发布入口。
- `data.publishUrl` 只在平台标记应用已发布（`hasAppHost`）且返回真实 `host` 时有值，否则为空字符串；不得用沙盒、编辑页或 API 地址填充。
- 应用状态、发布状态和公开 URL 以平台返回为准；历史公开入口不能证明本次修改或发布成功。
- stdout 可能在首个 JSON 对象后附带 `mcp-app` marker，不能把整段输出直接交给 `jq` 当成纯 JSON。
- 完整读取 stdout 并等待命令退出，再读取首对象；重定向到文件只是保留完整输出的一种方式，也可以直接把 stdout 交给读取到 EOF 的解析器。不要用 `jq` 直接处理可能带 marker 的输出，也不要按行截断。marker 是否可交付按下文的 [URL 和公开卡片契约](#地址类型和访问权限) 判断，不新增 CLI 输出模式。

```bash
# 方式一：先保存完整输出，命令退出后再解析
python3 "$MIAODA_API" app-detail --app-id $APP_ID > /tmp/miaoda-detail.out
python3 - <<'PY'
import json
from pathlib import Path

text = Path('/tmp/miaoda-detail.out').read_text()
detail, _ = json.JSONDecoder().raw_decode(text.lstrip())
print(detail.get('data', {}).get('conversationId', ''))
PY
```

```bash
# 方式二：不落盘，直接把完整 stdout 交给 Python 解析
python3 "$MIAODA_API" app-detail --app-id $APP_ID 2> /tmp/miaoda-detail.err \
  | python3 -c 'import json, sys; detail, _ = json.JSONDecoder().raw_decode(sys.stdin.read().lstrip()); print(detail.get("data", {}).get("conversationId", ""))'
```

## publish 输出

- `publish` 发起一次发布尝试。
- 非等待模式可能返回 `releaseId`，调用方应使用它查询 `publish-status`。
- `publish --wait` 会持续查询直到最终状态或超时。
- 本次 `releaseId` 对应的 `SUCCESS` 才是本次发布成功证据；命令退出、应用标识、预览地址或历史公开入口都不能替代。
- `FAILED` 是明确失败终态，确认失败原因后才允许新的发布尝试。
- `PROCESSING`、`RUNNING` 和 `UNDER_RELEASE` 不是失败，不得立即重复发布。历史公开入口与本次发布进度必须分别报告。
- 已确认本次 `SUCCESS` 但缺少公开 URL 时，先用已有 `releaseId` 查询 `publish-status`，并检查 `app-detail` 和已保存的发布结果；仍未取得就说明“发布成功，但未取得公开 URL”。不能重发，也不能用开发预览或沙盒替代公开 URL。
- 仅符合下文公开契约的 `mcp-app` marker 才原样传递；公开 URL 使用 CLI/平台实返值。

## trajectory 输出

- `trajectory` 用于轮询直到终态。
- `fetch-trajectory` 只获取一批事件并返回游标信息。
- 事件可能按 `eventId` 去重，调用方要保存最新游标。
- `get-context-id` 从轨迹中获取可继续使用的会话上下文。
- 轨迹没有新事件时继续使用退避间隔，不能据此判定任务失败。

## 网页和 HTML 交付

- 网页/HTML 生成和修改默认在秒哒平台交付，不主动调用 `download-source` / `download-task-file` 下载源码或 HTML 任务文件，也不自行创建本地源码或 HTML 副本。“生成 HTML”不是下载授权；只有用户明确要求下载、导出或保存本地时才调用相应下载命令。必要时可用 `list-task-files` 发现内容结果，但列出文件不授权下载或创建本地副本。
- 该默认规则仅针对网页/HTML 交付，不扩展为报告、PPT 等内容产物的下载禁令。预览需登录或未取得公开 URL 也不构成下载授权。

## 下载输出

- `download-source` 下载完整应用源码 ZIP。
- `list-task-files` 列出 Agent 工作区任务文件。
- `download-task-file` 下载指定任务文件。
- 显式请求下载链接时，可使用下载命令的 `--print-url`，只交付实际返回的 `downloadUrl`，不宣称已保存本地。
- 成功下载后 CLI 返回实际 `localPath`。
- 只有文件存在且 CLI 已返回 `localPath` 时，才能向用户报告下载完成。
- 下载使用临时文件并在完成后原子替换，异常时不应留下可误用的临时文件。

## 地址类型和访问权限

本节是三类应用地址和公开卡片的唯一详细契约，其他文档只保留摘要并链接到这里。以下地址形态用于分类，不是实际返回结果或拼接模板。

| 地址类型 | 形态（占位示意） | 用户交付规则 |
| --- | --- | --- |
| 项目开发预览入口 | `https://www.miaoda.cn/projects/<app_id>/`（项目 preview） | CLI 在 `data.previewUrl` 中按此规则生成；项目页左侧为预览、右侧为对话轨迹，需开发者登录。可作为开发预览入口交付，必须明确标注“开发预览，需开发者登录”，不能称为公开发布入口。 |
| 开发沙盒 | `https://<app_id>-vitesandbox[-<region>-<n>].miaoda.cn` | 需登录的开发沙盒，不直接面向用户展示，不放入公开卡片；不能作为开发预览交付入口或公开 URL 的替代值。 |
| 发布态公开入口 | `https://<app_id>.miaoda.online` | 只在 `data.publishUrl` 有值时交付该值；是否为本次发布成功仍须核对本次 `releaseId` 的 `SUCCESS`。 |

- `data.previewUrl` 和 `data.publishUrl` 由 CLI 返回，直接使用其值即可。除这两个字段外，不得自行根据 `appId` 拼接 projects 入口或发布 URL，也不得从沙盒地址推导公开 URL。
- `data.publishUrl` 为空字符串表示平台未标记应用已发布，不得用其他地址替代。未取得 previewUrl 时，明确说“未取得项目开发预览入口”，不虚构。需要开发者登录不表示要改为下载，也不授权自动发布。
- API base URL、内部 API 地址不能交付；不要用“所有 editor/internal 地址一律禁止”误排除真实且已标注的 projects 开发预览入口。开发沙盒始终不交付。
- 历史已发布公开入口可以明确标注为历史入口，但与本次生成、修改、发布结果和进度分开；不能声称它证明本次成功或包含本次修改。
- 本次发布为 `SUCCESS` 但未取得公开 URL 时，按 [publish 输出](#publish-输出) 查询已有结果；仍缺失就如实说明，不重发、不拿预览替代。

### `mcp-app` 公开卡片

- 只有符合本节公开契约的 CLI `mcp-app` marker 才能原样传递供宿主渲染；不复制 marker JSON 到正文、不改写 marker，也不复用历史含沙盒的卡片。
- 卡片 `url` 必须是平台真实返回的发布态公开入口，不能是 projects、开发沙盒或 API 地址；只有开发预览或没有真实公开 URL 时，不输出公开卡片。
- `editUrl` 是可选字段，只能使用平台真实返回且属于当前 `appId` 的 projects 开发预览入口，并标注需开发者登录；未取得实际值就省略，不能根据 `appId` 拼接，也不能填开发沙盒。
- 若 CLI marker 不符合公开契约，不传递该卡片、不自行改写或补造字段；仍可用普通文字交付已核实的公开 URL 或标注后的 projects 开发预览入口。CLI 结构不变，不引入新的预览字段。

## 公开结果

公开 URL、开发预览入口、下载路径、应用 ID、会话 ID 和 release ID 都必须使用 CLI 或平台实际返回的值。仅按已核实的本次成功证据报告生成、修改或发布成功；没有可交付入口时明确说明未取得，不虚构结果。
