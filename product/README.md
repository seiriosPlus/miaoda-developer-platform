# 产品能力

秒哒已经打包的开放能力都在这里。安装、登录和各渠道的 CLI 差异见 [根 README](../README.md)。

| 目录 | 内容 |
| --- | --- |
| [`connector/miaoda-connector-workbuddy`](connector/miaoda-connector-workbuddy/README.md) | WorkBuddy 连接器，调用 npm 命令 `miaoda` |
| [`expert/miaoda-expert-workbuddy`](expert/miaoda-expert-workbuddy/README.md) | WorkBuddy 专家，依赖上面的连接器 |
| [`skill/miaoda-app-builder-workbuddy`](skill/miaoda-app-builder-workbuddy/README.md) | WorkBuddy Skill，随包 Python CLI |
| [`skill/miaoda-app-builder-qoder`](skill/miaoda-app-builder-qoder/README.md) | Qoder 插件源码，随包 Python CLI |
| [`skill/miaoda-app-builder-qwenwork`](skill/miaoda-app-builder-qwenwork/README.md) | 千问办公独立 Skill，随包 CLI 仅需 Python 3.9 或更高版本的标准库 |
| [`skill/miaoda-app-builder-dsh`](skill/miaoda-app-builder-dsh/README.zh-CN.md) | DeepSeek Harness 原生插件，打包时复用 WorkBuddy 技能的 Python 客户端和参考文档 |

每个能力目录用自己的 `build.sh` 打上传包，见 [根 README 的打包一节](../README.md#打包)。
