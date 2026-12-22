# 秒哒应用生成器 · 千问办公 1.1.6

在千问办公中用自然语言创建和修改秒哒应用、查看进度、停止当前任务、登录预览、发布或下载源码。独立 Skill 自带 Python CLI，仅需 Python 3.9 或更高版本的标准库，无需连接器。

## 安装与验证

将下方构建的 ZIP 导入千问办公。登录[秒哒官网](https://www.miaoda.cn)，从头像菜单打开「秒哒 Skill」，复制 API Key，自行在千问办公运行环境中设置私密变量 `MIAODA_API_KEY`。请勿在对话中发送密钥或通过 `--api-key` 传入密钥。

在运行环境中检查变量是否已设置。输出 `configured` 表示已设置，`missing` 表示尚未设置。此检查不验证密钥有效性。

```sh
python3 -c "import os; print('configured' if os.environ.get('MIAODA_API_KEY') else 'missing')"
```

完整命令和确认流程见 [SKILL.md](SKILL.md)。创建、生成或修改应用前，助手会说明可能扣减秒点并取得同意。公开发布需要明确确认范围。

## 离线测试

在本源码目录运行以下命令，无需密钥。测试使用模拟响应。

```sh
python3 -S -B scripts/miaoda_api.py --help
python3 -B -m unittest discover -s tests
python3 -B tests/validate_skill.py
```

校验器检查归档路径、文件清单、内容与源码是否一致、重复构建和防覆盖行为。如需单独检查原始 1.1.5 ZIP 的文件清单和 CRC，可将该 ZIP 路径作为校验器的第一个参数。

## 打包

```sh
sh build.sh
# 或指定新文件，父目录须已存在
sh build.sh /tmp/miaoda-qwenwork-1.1.6.zip
```

默认输出到 `../miaoda-qwenwork.zip`，不覆盖已有文件。[打包脚本](scripts/package_plugin.py)在顶层目录 `miaoda-app-builder/` 下仅收录以下 7 个文件。

| 文件 | 用途 |
| --- | --- |
| [SKILL.md](SKILL.md) | 技能元数据、主流程和命令表 |
| [scripts/miaoda_api.py](scripts/miaoda_api.py) | CLI 入口，渠道标识为 `qwenwork` |
| [references/commands.md](references/commands.md) | 参数与下载限制 |
| [references/lifecycle.md](references/lifecycle.md) | 生成、停止和发布流程 |
| [references/troubleshooting.md](references/troubleshooting.md) | 异常处理与续查 |
| [references/lgui.md](references/lgui.md) | 元素级修改 |
| [LICENSE](LICENSE) | 许可证 |
