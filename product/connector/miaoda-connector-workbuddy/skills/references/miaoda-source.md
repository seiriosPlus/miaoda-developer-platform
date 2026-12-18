# 源码与本地开发

仅当用户明确要求下载、导出、本地预览或编译时使用。网页和应用默认在平台上交付，生成完成不代表需要下载源码。

## 命令

```bash
miaoda projects pull --app-id $APP_ID                # 下载并解压到当前目录
miaoda projects pull --app-id $APP_ID --path $DEST_DIR   # 解压到指定目录
miaoda projects pull --app-id $APP_ID --force        # 目录已存在时直接覆盖
miaoda preview --app-id $APP_ID                      # 安装依赖并启动开发服务器
miaoda build --app-id $APP_ID                        # 安装依赖并编译
miaoda points                                     # 下载前可先查询剩余秒点
```

## 下载

`projects pull` 会扣减秒点。执行前必须向用户说明这一点并取得确认；用户拒绝时不执行。

流程是准备下载任务、等待源码包生成、下载 zip 并解压。成功时 stdout 输出一行：

```json
{ "appId": "app_123", "path": "/absolute/target/dir" }
```

- 解压目标默认为当前目录，源码位于其下与 `appId` 同名的目录。
- 目标里已有同名应用目录时，CLI 会交互询问是否覆盖。非交互环境先确认目录不存在，或用 `--path` 选择其他目录。只有用户明确同意覆盖本地文件后才传 `--force`。
- 进度信息写在 stderr，不作为结果解析。
- 下载失败或超时后先确认是否已经生成过包，不盲目重复执行，避免重复扣点。

## 本地预览与编译

`preview` 和 `build` 在当前目录下与 `appId` 同名的目录中执行，所以要先 `pull` 到该位置。目录不存在时命令以错误退出。

两者都会用 `npm install` 安装依赖，镜像默认 `https://registry.npmmirror.com`，可用环境变量 `MIAODA_NPM_REGISTRY` 覆盖。

| 源码特征 | `preview` | `build` |
| --- | --- | --- |
| 存在 `project.config.json`（Taro 小程序） | `taro build --type h5 --watch` | `taro build --type weapp` |
| 存在 `metro.config.js`（Expo） | `npm run start` | `npm run android`，需要本机 Android 环境 |
| 其他 | `vite --open` | `vite build` |

这两个命令会占用终端直到进程结束，输出直接继承到当前终端，不是 JSON。只在用户明确要本地运行时启动。
