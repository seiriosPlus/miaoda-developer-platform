# LGUI（Live-GUI）元素级修改

LGUI 让对话消息携带用户选中的确切界面节点，平台可以直接修改该节点，无需仅凭自然语言推断目标。

## 与普通对话的区别

普通对话只发送文本。

```json
"parts": [
  {"kind": "text", "text": "把整体配色换成暖色调的橙粉渐变风格"}
]
```

智能体需要自行搜索代码库，确定修改位置。LGUI 在文本旁增加一个 `kind: "data"` 数据块。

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

其余请求字段（`contextId`、`metadata`、`queryMode`）、任务生命周期和轨迹轮询均与普通对话相同。

## 节点字段

| 字段 | 含义 |
| --- | --- |
| `id` | 节点标识，通常为 `path:line:column` |
| `path` | 节点所在的源文件 |
| `line` / `endLine` | 节点在文件中的起止行号 |
| `isRoot` | 是否为页面根节点 |
| `tag` | HTML/JSX 标签名，例如 `H1`、`DIV`、`BUTTON` |
| `content.text` | 当前可见文本 |
| `content.className` | 当前样式类列表 |
| `content.allowLink` | 节点是否允许添加链接 |
| `customAttr` | 元素属性，例如 `href`、`target` |
| `style` | 当前计算样式，包括颜色、字体、间距、边框和背景等 |

定位节点只需路径和行号范围。提供的字段越完整，智能体需要重新推断的信息越少，越能准确理解“改成蓝底黑字”“字号再小一点”等相对修改要求。

## 用法

```bash
python3 "$MIAODA_API" chat \
  --text "改成蓝底黑字" \
  --app-id $APP_ID \
  --context-id $CONTEXT_ID \
  --node-json "$NODE_JSON"
```

`--node-json` 接受两种形式。

- 带外层包装的对象 `{"type":"node","node":{...}}`。
- 节点对象 `{"id":"...","path":"...","line":"30",...}`，CLI 会自动补上外层包装。

如果 JSON 无效或解析结果不是对象，脚本会在发送任何请求前报错退出。

## 选择修改方式

| 场景 | 方式 |
| --- | --- |
| 用户选中或点击了具体元素，且已取得节点数据 | `--node-json` |
| 只改一个元素，例如“这个标题改成蓝底黑字” | 有真实节点时用 `--node-json` |
| 全局修改，例如“整体配色换成暖色调” | 普通对话 |
| 跨多个页面或组件修改 | 普通对话 |
| 新增功能或页面 | 普通对话 |
| 没有真实节点数据 | 普通对话，严禁编造节点 |

**不要编造节点数据。** 错误的路径或行号会让智能体改错代码。节点必须来自秒哒编辑器的元素选择器，或捕获了实际选择结果的调用方。缺少真实数据时用普通对话，让平台自行定位。

LGUI 用于已生成的应用，依赖已有界面代码，需求文档（PRD）阶段不适用。每次 `--node-json` 只能携带一个节点。修改多个元素时，逐个节点发送对话并根据每次返回更新 `conversationId`，也可以用纯文本描述整体修改。
