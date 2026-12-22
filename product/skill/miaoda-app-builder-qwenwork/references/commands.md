# 命令参数

沿用 [SKILL.md](../SKILL.md) 中的脚本路径。查看某个命令的完整帮助时，在子命令后加 `--help`。

```sh
python3 "$MIAODA_API" chat --help
```

## 定位应用

- 按名称部分匹配，默认从第 1 页开始，每页 12 条。结果较多时调整 `--page` 和 `--size`。`--brief` 仅保留关键字段。
- 详情默认尝试获取会话标识。仅查看基本信息时可加 `--no-context`。详情可能附带公开卡片，先解析首个 JSON 对象，诊断信息单独处理。
- 历史记录的 `--limit` 为正数时只取最近指定条数，省略或传非正数时返回全部。

## 提交与跟踪

- 新建时写清使用者和核心功能。原生应用要指定 iOS、Android 或双端，手机浏览器网页按网站处理。
- 对话和首次生成默认使用 `standard` 模式，仅在明确需要时指定 `--query-mode pro` 或 `--query-mode ultra`。不使用交互式 `--prompt-generate`，以便先核对用户确认和本轮需求动作。
- 单次查询和持续跟踪都可用 `--last-event-id` 过滤已经读取的事件。没有记录时省略该参数。轮询可用 `--poll-interval` 调整间隔，`--fetch-timeout` 控制单次请求，`--max-wait` 控制总等待时间，单位均为秒。

## 发布与下载

发布默认环境为 `PRODUCE`，源码下载默认环境为 `DEV`。发布加 `--wait` 等待结果。仅获取下载链接时，两种下载命令均可加 `--print-url`。

```sh
python3 "$MIAODA_API" download-source --app-id $APP_ID --print-url
python3 "$MIAODA_API" download-task-file --app-id $APP_ID --filename "分析报告.pdf" --output "分析报告-第二版.pdf"
```

任务文件名取自实际列表。查找文档目录时可为列表命令加 `--include-docs-dir`。`--output` 只接受不以点开头的文件名，不含目录。文件只写入当前工作区的 `./miaoda-downloads/`，不覆盖已有文件。

文件传输限 1 GiB、600 秒。只接受平台返回的 HTTPS 地址，主机须匹配 `*.bcebos.com`、`*.miaoda.cn` 或 `*.appmiaoda.com`，端口仅限默认端口或 443。初始地址和最多 3 次跳转逐一检查，下载请求不带密钥且忽略代理环境。
