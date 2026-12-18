# 秒哒应用搭建连接器

连接器版本 `1.1.3`，要求 WorkBuddy ≥ 5.0.0、Node.js ≥ 18 和 `miaoda-cli` ≥ 1.0.4。见 [cli.json](cli.json)。

WorkBuddy 会等待用户完成浏览器授权，直到 `miaoda status` 输出 `Logged in` 才显示已连接。命令、登录和参数见 [skills/SKILL.md](skills/SKILL.md)。

## 打包

在本目录执行 `sh build.sh`。可选的第一个参数是 zip 路径；省略时写到 `product/connector/miaoda-connector.zip`。目标文件已存在时脚本退出，不覆盖。

zip 的根就是连接器根，里面只有 `cli.json`、`connector-meta.json`、`icon.svg` 和 `skills/`。`.DS_Store` 不进入包。
