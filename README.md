<p align="center">
  <img src="./asserts/miaoda-logo.png" alt="秒哒" width="88">
</p>

<h1 align="center">秒哒开放能力</h1>

<p align="center">在 WorkBuddy、Qoder、千问办公或 DeepSeek Harness 中用自然语言创建、修改和发布秒哒应用。</p>

<p align="center">
  <a href="https://www.miaoda.cn">秒哒官网</a> ·
  <a href="#快速开始">快速开始</a> ·
  <a href="./product/README.md">源码目录</a> ·
  <a href="./LICENSE">Apache-2.0</a>
</p>

## 目录

[能力概览](#能力概览) · [选择接入方式](#选择接入方式) · [安装与登录](#安装与登录) · [快速开始](#快速开始) · [命令参考](#命令参考) · [打包](#打包) · [许可证](#许可证)

## 能力概览

[秒哒](https://www.miaoda.cn) 是对话式应用搭建平台。你可以先描述想做的产品，再通过多轮对话补充需求、查看生成结果、修改应用，最后决定是否上线。本仓库提供 WorkBuddy 连接器、专家和技能，千问办公独立技能，以及 Qoder 和 DeepSeek Harness 插件源码。

| 你想做什么 | 可以这样说 |
| --- | --- |
| 创建网站、Web 应用、小程序或原生 App | “做一个待办事项应用，按截止日期排序，支持标记完成。” |
| 修改已有应用 | “给刚才的待办应用增加优先级筛选，保留原来的排序。” |
| 发布应用 | “把这个版本发布上线，给我可以公开访问的链接。” |
| 生成报告、PPT 或数据分析结果 | “分析这份销售数据，按地区汇总并生成报告。” |

## 选择接入方式

按使用场景选择一个入口。WorkBuddy 专家复用连接器，DeepSeek Harness 插件复用 WorkBuddy 技能的 Python 客户端，渠道标识和本地凭据分开。

| 使用场景 | 包与文档 | 版本 | 调用方式 |
| --- | --- | --- | --- |
| 在 WorkBuddy 管理应用、查看版本、下载源码或本地预览 | [WorkBuddy 连接器](product/connector/miaoda-connector-workbuddy/README.md) | 1.1.3 | `miaoda`，浏览器授权 |
| 通过「秒哒应用开发专家」对话搭建应用 | [WorkBuddy 专家](product/expert/miaoda-expert-workbuddy/README.md) | 1.0.3 | 依赖已安装的 `miaoda` 连接器 |
| 在 WorkBuddy 使用 API key，或需要取消任务、下载任务文件 | [WorkBuddy 技能](product/skill/miaoda-app-builder-workbuddy/README.md) | 1.3.21 | 随包 Python 脚本，可本地保存 API key |
| 在 Qoder 中搭建应用 | [Qoder 插件](product/skill/miaoda-app-builder-qoder/README.md) | 1.1.7 | 随包 Python 脚本，从环境读取 API key |
| 在千问办公中创建、修改和发布应用 | [千问办公技能](product/skill/miaoda-app-builder-qwenwork/README.md) | 1.1.6 | 随包 Python 脚本，从环境读取 API key |
| 在 DeepSeek Harness 中通过对话搭建应用 | [DSH 插件](product/skill/miaoda-app-builder-dsh/README.zh-CN.md) | 1.2.0 | 原生插件注册 `/miaoda-app-builder`，随包 Python 脚本 |

## 安装与登录

### WorkBuddy 连接器与专家

在 WorkBuddy 中使用连接器时，WorkBuddy 按 [cli.json](product/connector/miaoda-connector-workbuddy/cli.json) 安装并调用 [miaoda-cli](https://www.npmjs.com/package/miaoda-cli)。要求 WorkBuddy ≥ 5.0.0、Node.js ≥ 18、`miaoda-cli` ≥ 1.0.4。**打开授权页后，请在浏览器中完成授权。** WorkBuddy 等到 `miaoda status` 输出 `Logged in` 才显示已连接。

手动使用命令行时，先安装并检查登录状态。

```bash
npm i -g miaoda-cli
# 连接器登记的国内源
npm i -g miaoda-cli --registry=https://registry.npmmirror.com

miaoda --version
miaoda status
```

安装 `miaoda` 时使用包名 `miaoda-cli`。不要安装 `@lark-apaas/miaoda-cli`，那是另一个产品的命令行，可执行文件名碰巧也叫 `miaoda`。

已登录可直接进入[快速开始](#快速开始)。未登录且没有待完成的授权时，执行 `miaoda login`。如需自行打开链接，改用 `miaoda login --no-browser`。在浏览器授权后再次执行 `miaoda status` 完成登录。详见[认证流程](product/connector/miaoda-connector-workbuddy/skills/references/miaoda-auth.md)。

### WorkBuddy 技能

需要 Python 3，只使用标准库。在秒哒个人菜单打开「秒哒 Skill」，从「连接 WorkBuddy」区域复制 API key。在仓库根目录执行以下命令，按提示在终端隐藏输入密钥。

```bash
MIAODA_API="$PWD/product/skill/miaoda-app-builder-workbuddy/scripts/miaoda_api.py"
python3 "$MIAODA_API" login
python3 "$MIAODA_API" list-apps --brief
```

脚本按 `--api-key`、`MIAODA_API_KEY`、本地凭据的顺序查找密钥。`login` 将凭据保存在 `~/.workbuddy/miaoda-app-builder/credentials.json`，`logout` 删除该文件。对话内配置和 `login --stdin` 见[技能说明](product/skill/miaoda-app-builder-workbuddy/README.md#api-key-配置)。

### Qoder 插件

需要 Python 3.9 或更高版本，只使用标准库。在启动 Qoder 的环境中设置 `MIAODA_API_KEY`。脚本也接受全局参数 `--api-key`，没有 `login` 子命令。配置后可在仓库根目录验证。

```bash
python3 product/skill/miaoda-app-builder-qoder/scripts/miaoda_api.py list-apps --brief
```

### 千问办公技能

使用 Python 3.9 或更高版本，仅需标准库，无需安装连接器。请自行在千问办公运行环境中配置 `MIAODA_API_KEY`，详见[安装与验证说明](product/skill/miaoda-app-builder-qwenwork/README.md)。

### DeepSeek Harness 插件

在「插件 → 添加插件」中输入 `github:seiriosPlus/miaoda_for_deepseek_harness`，安装后点击「立即启用」。在智能体会话中输入 `/miaoda-app-builder 列出我的秒哒应用`。首次使用时，在本机终端运行技能给出的登录命令，隐藏输入 API Key。详见[安装和授权](product/skill/miaoda-app-builder-dsh/README.zh-CN.md)。

## 快速开始

以下示例使用连接器的 `miaoda` 命令。每一步都等命令退出并检查完整输出，再决定下一步。

### 1. 创建待办应用

```bash
miaoda chat --text '创建一个待办事项应用，支持新增、标记完成和按截止日期排序'
```

把返回的 `appId` 和 `conversationId` 分别赋给 Shell 变量 `APP_ID` 和 `CONTEXT_ID`。如果秒哒需要更多信息，带上这两个标识继续回答。每轮都使用最新返回的会话 ID。

```bash
miaoda chat --app-id $APP_ID --context-id $CONTEXT_ID --text '只供个人使用，不需要多人协作'
```

### 2. 确认生成与预览

仅当本轮轨迹出现 `generateApp` 动作且尚未生成时，执行一次生成确认。报告、PPT 等任务返回 `needGenerateApp: false` 时，直接检查产物，跳过生成和发布。

```bash
miaoda generate-app --app-id $APP_ID --context-id $CONTEXT_ID --watch
miaoda app-detail --app-id $APP_ID
```

核对本轮生成结果后，用 `data.previewUrl` 登录预览。后续修改继续用带两个标识的 `chat`。如果轮询中断，用 `miaoda trajectory --app-id $APP_ID` 续查，避免重复提交。

### 3. 按需发布

只有明确要求上线时才发布。先检查上一步的 `data.appFocus`，仅 `DESIGNING`、`RELEASED` 或 `RELEASE_FAILED` 可以发布。

```bash
miaoda publish --app-id $APP_ID --wait
```

本次发布返回 `SUCCESS` 后，再查 `app-detail`，仅分享非空的 `data.publishUrl`。若等待中断，将已返回的 `releaseId` 保存为 `RELEASE_ID`，执行 `miaoda publish-status --release-id $RELEASE_ID` 查询原任务。

## 命令参考

以下列出子命令。连接器使用 `miaoda`，技能使用各自的 `python3 scripts/miaoda_api.py`。参数和输出格式有差异，可在子命令后加 `--help` 查看。

| 操作 | 连接器与专家 | WorkBuddy 技能与 DSH 插件 | Qoder 插件 |
| --- | --- | --- | --- |
| 认证 | `login`、`status`、`logout` | `login`、`logout` | 环境变量或全局参数 |
| 应用列表与详情 | `list-apps`、`app-detail` | 同左 | 同左 |
| 恢复会话与查看历史 | `get-context-id`、`conversation-history` | 同左 | 同左 |
| 创建、修改与确认生成 | `chat`、`generate-app --watch` | 同左 | 同左 |
| 持续或单次查询进度 | `trajectory`、`fetch-trajectory` | 同左 | 同左 |
| 取消任务 | — | `cancel-chat` | — |
| 发布与查询状态 | `publish`、`publish-status` | 同左 | 同左 |
| 版本和回收站 | `projects versions`、`projects rollback`、`projects delete`、`projects restore` | — | — |
| 下载源码 | `projects pull`，扣减秒点并解压 | `download-source` | `download-source` |
| 查看和下载任务文件 | — | `list-task-files`、`download-task-file` | 同左 |
| 查询秒点、本地预览和编译 | `points`、`preview`、`build` | — | — |

- **连接器**详见[应用与版本](product/connector/miaoda-connector-workbuddy/skills/references/miaoda-apps.md)、[创建与修改](product/connector/miaoda-connector-workbuddy/skills/references/miaoda-generate.md)、[发布](product/connector/miaoda-connector-workbuddy/skills/references/miaoda-publish.md)和[源码与本地开发](product/connector/miaoda-connector-workbuddy/skills/references/miaoda-source.md)。下载源码前请确认秒点消耗。
- **WorkBuddy 技能与 DSH 插件**共用 Python 脚本，登录路径按各渠道说明配置。通用输出解析和交付规则见 [CLI 输出和状态契约](product/skill/miaoda-app-builder-workbuddy/references/contracts.md)。
- **千问办公技能**与 WorkBuddy 技能的子命令基本相同，但不含 `login` / `logout`。调用条件和示例见[技能说明](product/skill/miaoda-app-builder-qwenwork/SKILL.md)。
- **Qoder 插件**只将文件下载到 `./miaoda-downloads/`。明确要求开启微信小程序渠道时才给 `publish` 加 `--enable-weapp-mini-program`。详见[命令说明](product/skill/miaoda-app-builder-qoder/references/commands.md)。

## 打包

进入[对应包目录](product/README.md)执行 `sh build.sh`。也可将尚不存在的输出文件路径作为第一个参数，例如 `sh build.sh /tmp/miaoda-connector.zip`。目标已存在时脚本退出，不覆盖。

| 包 | 默认输出路径（相对仓库根目录） | 压缩包结构 |
| --- | --- | --- |
| WorkBuddy 连接器 | `product/connector/miaoda-connector.zip` | 根目录含 `cli.json`、`connector-meta.json`、`icon.svg`、`skills/` |
| WorkBuddy 专家 | `product/expert/miaoda-expert.zip` | 根目录含 `.codebuddy-plugin/`、`agents/`、`avatars/` |
| WorkBuddy 技能 | `product/skill/miaoda-app-builder.zip` | 顶层为 `miaoda-app-builder/`，排除测试、README、构建脚本、Python 缓存和 `.DS_Store` |
| Qoder 插件 | `product/skill/miaoda-qoder.zip` | 按[白名单](product/skill/miaoda-app-builder-qoder/scripts/package_plugin.py)包含插件元数据和 `skills/miaoda-app-builder/` |
| 千问办公技能 | `product/skill/miaoda-qwenwork.zip` | 顶层为 `miaoda-app-builder/`，仅包含[打包清单](product/skill/miaoda-app-builder-qwenwork/scripts/package_plugin.py)中的 7 个文件 |
| DeepSeek Harness 插件 | `product/skill/dsh-plugin-miaoda.tgz` | npm bundle，含 Cordis 入口、Skill 和共享客户端。用 [export.py](product/skill/miaoda-app-builder-dsh/scripts/export.py) 同步到[分发仓库](https://github.com/seiriosPlus/miaoda_for_deepseek_harness) |

## 许可证

[Apache License 2.0](LICENSE)
