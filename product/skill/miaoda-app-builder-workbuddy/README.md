# 秒哒应用开发 WorkBuddy Skill

这是 WorkBuddy 渠道的秒哒应用开发 skill 包。它通过随包提供的 `scripts/miaoda_api.py` 调用秒哒平台，支持应用创建、需求澄清、应用修改、内容产物生成、应用发布和产物下载。

本目录的命令入口是 `scripts/miaoda_api.py`（下文的 `$MIAODA_API`）。鉴权是 API key：`login --stdin`、环境变量 `MIAODA_API_KEY` 或 `--api-key`。

## 3 分钟上手

所有平台操作都通过 skill 内的 CLI 完成。调用方应从 `SKILL.md` 或本文件所在目录解析脚本路径，不依赖当前工作目录。

```bash
SKILL_DIR="<directory containing this README.md>"
MIAODA_API="$SKILL_DIR/scripts/miaoda_api.py"
python3 "$MIAODA_API" --help
```

## API key 配置

先登录秒哒，在个人菜单中进入“秒哒 Skill”页面，从“连接 WorkBuddy”区域复制 API_KEY。

普通用户不需要打开终端：在 WorkBuddy 对话中把 key 发给助手一次，助手执行 `login --stdin` 保存到用户目录，后续新对话直接复用，不再要求每个对话重新配置。助手不会在回复中复述 key。也可由用户把 key 写入临时文件，再执行 `login --stdin < /path/to/key.txt`。若不愿在对话中发送 key，可改用终端 `login` 的隐藏输入。

```bash
python3 "$MIAODA_API" login --stdin <<'MIAODA_KEY'
<user-provided-api-key>
MIAODA_KEY
```

凭据保存在 `~/.workbuddy/miaoda-app-builder/credentials.json`，目录权限 0700、文件权限 0600；WorkBuddy 不注入 Token，由 CLI 自行保存并跨重启读取。清除本地凭据使用 `logout`。

凭证读写逻辑见 [miaoda_api.py](scripts/miaoda_api.py)。本技能独立保存 API key，WorkBuddy 连接器使用浏览器授权。

凭证优先级为 `--api-key` > `MIAODA_API_KEY` > `login` 保存的本地凭据；临时调用仍可使用环境变量或 `--api-key`。对话内配置会把 key 留在会话记录中，建议使用专用 key，并避免分享或导出会话；需要更高安全性时改用终端或临时文件方式。

CLI 不读取 `.env` 文件。不要把真实 API key 写入 skill 文件、示例、测试输出或 ZIP；助手不得在回复中复述或记录 key，对话内配置时 key 仅由用户主动发送一次。配置图和完整步骤见 [SKILL.md](SKILL.md#api-key-配置)。

最短工作流如下。

1. 新应用从 `chat` 开始。
2. 继续使用返回的 `appId` 和 `conversationId` 澄清需求。
3. 只有轨迹中出现 `generateApp` 动作时，才调用 `generate-app`。
4. 完整等待生成任务退出，并检查平台返回的本次实际成功证据；终态、标识或预览地址不等于生成成功。
5. 生成成功后默认在平台交付，等待用户明确要求发布；网页/HTML 生成或修改不主动下载源码、HTML 任务文件，也不创建本地副本。
6. 发布后持续查询状态，直到本次发布为 `SUCCESS` 或明确的 `FAILED`；历史公开入口不代表本次发布成功。

## 任务路由

| 用户意图 | 主要入口 | 完成判定 |
| --- | --- | --- |
| 首次配置或更换 API key | 对话内 `login --stdin`（终端 `login` 为安全替代） / `logout` | 助手不复述密钥；本地保存一次，后续对话复用 |
| 创建新应用 | `chat` → `generate-app --watch` | 平台返回本次生成的实际成功证据 |
| 修改已生成应用 | `chat --app-id $APP_ID --context-id $CONTEXT_ID` | 平台返回当前轮次修改的实际成功证据 |
| 生成报告、PPT 或数据分析 | `chat` | 确认已返回本次最终内容，`needGenerateApp: false` 时不调用生成和发布 |
| 创建原生移动应用 | 首轮 `chat` 明确写出 iOS、Android 或双端原生 App | 平台返回本次生成的实际成功证据 |
| 发布应用 | `publish` → `publish-status` 或 `publish --wait` | 本次 `SUCCESS` 才是成功；明确 `FAILED` 为失败 |
| 停止运行中的任务 | `cancel-chat` | 平台返回取消结果，随后复查应用状态 |
| 明确下载或导出生成产物 | `download-source` 或 `list-task-files` → `download-task-file` | 本地保存须有实际存在的 `localPath`；`--print-url` 仅返回下载链接 |

## 必须遵守的边界

- 所有秒哒平台请求都通过随包 CLI 发送，不直接拼接或调用 HTTP API。
- `generate-app` 只能在当前轨迹出现 `generateApp` 动作后调用，初次生成只调用一次。
- 生成完成后不会自动发布，发布必须由用户明确提出发布、上线或部署请求。
- `PROCESSING`、`RUNNING` 和 `UNDER_RELEASE` 表示继续等待，不能立即重复提交发布。
- 已经确认 `SUCCESS` 的发布不能因为界面没有显示 URL 而重复执行。
- 运行中的长任务必须完整读取到命令退出后再解析，不能用 `head`、`tail` 或提前关闭输出的管道读取。
- 公开 URL、下载路径和发布结果只能使用 CLI 或平台实际返回的值；`SUCCESS` 缺 URL 时先查已有结果，仍缺失就说明，不用预览替代。
- 网页/HTML 生成或修改默认平台交付，“生成 HTML”不授权下载；仅明确下载、导出或保存本地才调用下载命令，保留 `--print-url` 与实际 `localPath` 的交付方式，不扩展为报告/PPT 下载禁令。
- 三类入口摘要：项目开发预览可标注“需开发者登录”后交付，开发沙盒不交付，发布态公开入口用于公开交付；不能拼接项目或发布 URL，也不因登录而下载或自动发布。详细规则唯一见 [URL 和公开卡片契约](references/contracts.md#地址类型和访问权限)。
- 仅符合公开契约的 `mcp-app` marker 才原样传递；卡片 `url` 必须公开，`editUrl` 可选真实项目开发预览，没实际值则省略，历史沙盒卡片不复用。
- API key 只能通过 `login` 本地保存、`MIAODA_API_KEY` 环境变量或 `--api-key` 传入。助手不得在回复中复述 key，也不得写入 skill 文件、日志或 ZIP；对话内配置应使用专用 key 并说明会留在会话记录中，不愿这样发送时改用终端隐藏输入或临时文件。

## 文档导航

| 文件 | 用途 |
| --- | --- |
| `SKILL.md` | 运行时入口、路由、生命周期摘要、命令参考和硬边界 |
| `FAQ.md` | 高频使用问题和决策说明 |
| `references/lifecycle.md` | 应用创建、修改、内容任务、发布和取消的状态转移 |
| `references/contracts.md` | CLI 子命令、JSON/JSONL、状态字段、URL、下载和退出码契约 |
| `references/troubleshooting.md` | 认证、上下文、轮询、发布、取消和下载故障排查 |
| `references/examples_zh.md` | 中文市场展示和请求示例 |
| `references/examples_en.md` | English market examples and request patterns |
| `scripts/miaoda_api.py` | 随包提供的标准库 HTTP CLI |
| `build.sh` | 打出上传用的 zip |

## 包身份和打包

WorkBuddy 渠道目录和业务 skill 身份分开维护。

```text
目录名：miaoda-app-builder-workbuddy
name：miaoda-app-builder
ownerId：miaoda-app-builder
slug：miaoda-app-builder
version：1.3.21
```

在本目录执行：

```bash
sh build.sh
# 或指定尚不存在的输出路径
sh build.sh /tmp/miaoda-app-builder.zip
```

省略参数时，zip 写到 `product/skill/miaoda-app-builder.zip`。目标已存在时脚本退出，不覆盖。

zip 内的顶层目录名是 `miaoda-app-builder`（与 frontmatter `name` 一致），不是磁盘上的 `miaoda-app-builder-workbuddy/`。包内不包含 `tests/`、本 README、`build.sh`、`__pycache__/`、`*.pyc` 和 `.DS_Store`。
