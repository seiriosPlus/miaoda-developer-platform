# 故障排查

先区分认证、网络、平台任务状态和输出展示问题。不要因为没有看到预期的前端输出就重复提交会改变平台状态的命令。

| 场景 | 检查 | 处理 |
| --- | --- | --- |
| API key 缺失 | CLI 的 `API key required` 提示；再检查 `MIAODA_API_KEY`、`--api-key` 和凭据文件 | 助手请用户提供一次 key，并在同一条回复里展示 `https://cdn.jsdelivr.net/gh/seiriosPlus/miaoda-assets@latest/get_apikey.svg`；用 `login --stdin` 保存到用户目录后继续 |
| 每个对话都要重新配置 | `~/.workbuddy/miaoda-app-builder/credentials.json` 是否存在、HOME 是否一致 | 在对话中完成一次 `login --stdin`（或终端 `login`）；不要依赖每次对话注入环境变量，CLI 自行跨重启持久化 Token |
| API key 无效 | HTTP 响应和服务端错误信息 | 更新有效凭证，避免重复发送同一失败请求 |
| 秒点不足 | stderr 的业务错误和充值提示 | 充值或等待额度恢复，不能按网络失败无限重试 |
| 应用缺少 conversationId | `app-detail`、`get-context-id` | 恢复上下文后再继续 `chat` |
| 应用处于生成中 | `appFocus` 和 trajectory | 等待，不重复调用 `generate-app` 或 `publish` |
| 轨迹暂时没有新事件 | 轮询游标和任务状态 | 按退避间隔继续查询，不能直接判定失败 |
| 生成按钮没有出现 | 最新一轮轨迹中的 `generateApp` 动作 | 继续需求澄清，不直接调用 `generate-app` |
| 命令返回 busy | 上一条同应用命令是否已经退出 | 等待前一命令结束，再使用最新上下文重试 |
| 本地进程被中断 | `app-detail` 和 trajectory | 需要停止平台任务时另行调用 `cancel-chat` |
| 取消结果不明确 | 取消接口和后续应用状态 | 通过 `app-detail` 复查，不把本地退出当成平台取消 |
| 发布处于处理中 | `publish-status` 的 `PROCESSING`、`RUNNING` 或 `UNDER_RELEASE` | 继续查询，不重复调用 `publish` |
| 发布明确失败 | 最终状态 `FAILED` 和失败原因 | 记录 `releaseId` 和原因，确认后再发起新的尝试 |
| 发布成功但没有 URL | 本次 `releaseId`、`SUCCESS` 和已有发布结果 | 先查询已有结果；仍缺失就报告未取得公开 URL，不重复发布，不用预览替代 |
| 有历史公开入口但本次发布处理中 | 历史结果与本次 `releaseId` 的状态 | 分别报告历史入口和本次进度，不宣称本次发布成功 |
| 生成/修改命令退出但成功未确认 | 本次平台结果、应用详情和当前轮次轨迹 | 终态、标识或预览不等于成功；如失败、取消或证据不足，如实报告 |
| 预览要求登录或仅返回开发沙盒 | 平台实返入口及 [URL 契约](contracts.md#地址类型和访问权限) | 项目开发预览注明需开发者登录；沙盒不交付；未取得项目入口就说明，不拼接、不转下载、不自动发布 |
| 历史 `mcp-app` 卡片包含沙盒 | 卡片 `url`、可选 `editUrl` 与公开契约 | 不复用不合规卡片；只有符合契约的 marker 才原样传递 |
| `app-detail` 直接 `jq` 解析失败 | 完整 stdout 是否在首个 JSON 对象后附带 marker | 完整读取到命令退出，再用 `JSONDecoder.raw_decode` 读取首对象，见 [输出契约](contracts.md#app-detail-输出) |
| 输出被截断 | 是否使用 `head`、`tail`、`grep` 或提前关闭管道 | 保存完整输出，命令退出后再解析需要的行 |
| 原生 App 被识别成 Web | 首轮请求描述 | 写明“原生 App”和 iOS、Android 或双端目标平台 |
| 下载结果不确定 | CLI 返回的 `localPath` | 只使用实际返回且存在的本地路径 |
| 从项目目录找不到脚本 | 当前工作目录和脚本引用 | 从 `SKILL.md` 或 README 所在目录解析绝对 CLI 路径 |

## 认证问题

推荐在对话中配置一次，普通用户不需要打开终端：CLI 返回缺少密钥时，助手请用户提供一次 key，执行 `login --stdin` 保存后继续原任务。也可以用临时文件重定向输入；不愿在对话中发送 key 时，改用终端 `login` 的隐藏输入。

```bash
python3 "$MIAODA_API" login --stdin <<'MIAODA_KEY'
<user-provided-api-key>
MIAODA_KEY
python3 "$MIAODA_API" list-apps --brief
```

`login` 默认隐藏输入；对话内或文件输入使用 `--stdin`。凭据保存在 `~/.workbuddy/miaoda-app-builder/credentials.json`，目录权限 0700、文件权限 0600。如果提示权限过宽，运行 `chmod 600` 修正；如果文件损坏，先 `logout` 再 `login`。对话内配置会留在会话记录中，应使用专用 key；会话可能被分享或导出时改用终端或临时文件。

临时覆盖可使用环境变量或单次参数：

```bash
export MIAODA_API_KEY="your_api_key_here"
python3 "$MIAODA_API" list-apps --brief
```

CLI 不读取 `.env` 文件。助手不得在回复中复述 key，也不要把真实 API key 写入 skill、项目文档、日志、测试输出或压缩包；对话内配置仅限用户主动发送的那一次。

## 上下文恢复

继续已有应用前先确认两个标识都存在。

```bash
python3 "$MIAODA_API" app-detail --app-id $APP_ID
python3 "$MIAODA_API" get-context-id --app-id $APP_ID
```

拿到最新 `conversationId` 后，再调用：

```bash
python3 "$MIAODA_API" chat \
  --app-id $APP_ID \
  --context-id $CONTEXT_ID \
  --text "继续修改需求"
```

不要只提供 `appId` 让 CLI 猜测要创建还是修改，也不要伪造会话 ID。

## 长任务和输出解析

完整读取长任务输出，再在命令退出后解析。如果希望轨迹保持实时可见并同时留一份完整副本，使用 `tee`：

```bash
set -o pipefail
python3 "$MIAODA_API" chat --text "创建一个客户管理系统" \
  2> /tmp/miaoda-chat.err | tee /tmp/miaoda-chat.jsonl
echo "EXIT=$?"
python3 - <<'PY'
from pathlib import Path

lines = Path('/tmp/miaoda-chat.jsonl').read_text().splitlines()
print(lines[0])
print(lines[-1])
PY
```

`tee` 会持续读到命令退出，不会截断。stderr 单独保存，便于区分进度/错误和 JSONL。不需要实时展示时，也可以直接读取完整输出，不必重定向。

不要在仍有平台任务运行时通过提前关闭 stdout 的方式提取首行或末行。这样会让下游进程收到断管信号，也可能导致错误的重复操作判断。

## 发布问题

发布前先检查 `appFocus`，发布后保存 `releaseId`。只有 `SUCCESS` 或明确 `FAILED` 才是终态。

```bash
python3 "$MIAODA_API" publish --app-id $APP_ID --wait
```

如果命令因网络或输出问题中断，先查询本次已有发布状态，再决定是否重试。本次 `releaseId` 对应 `SUCCESS` 才是本次成功证据；历史公开入口要与本次进度分开，不能证明本次成功。只要平台已经返回本次 `SUCCESS`，就不能重新提交相同发布动作。

`SUCCESS` 缺 URL 时，先查询已有 `publish-status`、`app-detail` 和完整保存的发布结果；仍未取得就说明“发布成功，但未取得公开 URL”，不重发、不用预览替代。项目开发预览可明确标注需开发者登录，沙盒不交付；详细分类和 marker 规则统一见 [地址类型和访问权限](contracts.md#地址类型和访问权限)。

## 网页/HTML 交付和下载问题

网页/HTML 生成或修改默认平台交付，不主动下载源码、HTML 任务文件或创建本地副本。生成 HTML、预览需登录、未取得公开 URL 都不是下载授权；仅明确下载、导出或保存本地时进入下载流程，必要的内容结果发现不受影响。这不扩展为报告/PPT 下载禁令，详见 [网页和 HTML 交付](contracts.md#网页和-html-交付)。

显式请求下载链接可用 `--print-url`，只报告实际 `downloadUrl`；本地保存必须由 CLI 返回且文件实际存在的 `localPath` 证明。不要为获得网页交付入口而转为下载或自动发布。
