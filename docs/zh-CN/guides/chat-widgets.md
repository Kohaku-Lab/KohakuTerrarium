---
title: 聊天小工具
summary: 回答里的行内 UI、画布，以及包的小工具渲染器。
tags:
  - guides
  - frontend
  - plugins
---

# 聊天小工具

**小工具（widget）** 是生物放进对话里的互动界面：画布里的应用、聊天里的卡片、侧边的表单。小工具由网页界面里的
**渲染器（renderer）** 画出来，终端里也有一部分；它用消息和生物往来。

有两个内置的可选插件，让生物的回答不只有文字：

| 插件 | 生物怎么用 | 渲染器 | 生物写的内容 |
|---|---|---|---|
| `ui.declarative` | 直接写在每条回答里 | `kt.ui` | 和 Markdown 混在一起的 `<ui>` 组件标签 |
| `ui.apps` | `canvas` 工具 | `kt.app` | 网页（在 sandbox 框架里运行的 HTML）、文档、代码与图片 |

平常用的是行内组件：表格、图表、示意图、数字与小型计算工具，直接写进回答里。行内 UI 不够用时，例如大型互动、模拟、
游戏或复杂的展示，才用 `canvas` 做整页。

这份指南包含：

1. [呈现你的回答](#呈现你的回答)
2. [行内 UI](#行内-ui)
3. [画布（`canvas`）](#画布canvas)
4. [画布显示什么](#画布显示什么)
5. [给包作者](#给包作者)

## 呈现你的回答

只要打开其中一个插件，而且连着的客户端画得出来，system prompt 就会在生物自己的 prompt 之后多一段
`## Presenting your answer`。开头请模型在回答前先选择最适合用户的形式，接着是每个插件各一段，最后说明简短的回答与
一般文字用普通的 Markdown。

- 客户端报告 `kt.ui` 时，`ui.declarative` 会加入行内组件的部分：什么时候用哪个组件、标记的写法、常用组件的属性，以及
  一个示例。其他组件用 `info("ui:<name>")` 查。
- `canvas` 可以使用时（客户端报告 `kt.app`），`ui.apps` 会加入整页的部分。

这一段跟着连着的客户端改变：浏览器连上或离开时会更新，没有任何部分适用时就不存在。插件通过
`BasePlugin.presentation_contribution` 加入自己的部分（见[插件](plugins.md)）。

## 行内 UI

### 打开它

```yaml
plugins:
  - name: ui.declarative
```

网页界面与 ktui 会报告 `kt.ui`，并画出可以操作的块。Rich CLI 与 TUI 也会报告它，但把块打印成文字（见
[在终端里](#在终端里)）。没有界面的运行方式与聊天机器人这类包输出不会报告；这时 prompt 里没有这一段，模型写的是
普通的 Markdown。

### 标记

模型在 Markdown 段落之间写 `<ui>` 块：

```
Here is the split:

<ui title="Bill splitter">
  <state total={120} people={3} tip={10}/>
  <let each={round(total * (1 + tip / 100) / people, 2)}/>
  <grid columns={2}>
    <number label="Total" bind="total"/>
    <slider label="Tip %" bind="tip" min={0} max={30}/>
  </grid>
  <stat label="Each pays">{fmt(each, 2)}</stat>
  <button send="Split it so each pays {fmt(each, 2)}">Use this split</button>
</ui>
```

- 块从一行开头的 `<ui` 开始（不在代码块里），到对应的 `</ui>` 结束。
- `<state>` 声明输入组件会改变的值（`bind`）；`<let>` 声明计算出来的值，状态改变时会重新计算。
- `name="text"` 可以包含 `{expr}`；`name={expr}` 是常量（数字、列表、`{key: value}` 对象）或用状态计算的表达式；只写
  `name` 表示 true。`{{` 是大括号本身。
- 标签之间的文字是内容：`text` 是 Markdown，`stat`、`badge`、`heading` 是它们的值，按钮是它的文字，`code` 与
  `diagram` 是原始文字。
- 按钮或表单的 `send="…"` 会把那段文字当作用户的下一条消息送出。其他操作（滑块、标签页、开关）都在浏览器里完成，不会
  唤醒生物。

标记会转换成 `kt.ui` v1 规格，所以两者用同一套验证、表达式语言与组件。Python 与前端都运行同一份一致性测试文件
`tests/fixtures/kt_ui_markup.json`。

### 组件

| 类别 | 种类 |
|---|---|
| 布局 | `stack`、`grid`、`card`、`section`、`tabs` / `tab`、`accordion`、`divider` |
| 内容 | `text`（Markdown）、`heading`、`badge`、`callout`、`quote`、`stat`、`progress`、`kv`、`list`、`steps`、`timeline`、`tree`、`table`、`code` |
| 图片与链接 | `image`、`gallery`、`compare`、`icon`、`link`、`copy` |
| 数据 | `chart`（`bar`、`stacked`、`line`、`area`、`pie`、`scatter`、`radar`、`heatmap`、`gauge`）、`diagram`（Mermaid 源码）、`math`（LaTeX）、`html`（小型 sandbox 页面） |
| 学习与时间 | `quiz`、`timer` |
| 输入 | `number`、`slider`、`text_input`、`select`、`radio`、`toggle`、`checkbox`、`date`、`rating` |
| 动作 | `button`（`set` 改变状态，`send` 送出消息）、`form`（`send` 会带上表单里输入组件的值） |
| 重复 | `each`（`items` 表达式、`as` 名称，另外提供 `index`） |

每个 `accordion` 是一个可以收合的面板，必须有 `title` 与子组件。`date="2026-12-01"` 会在标题后面加上日期，用读者自己的
语言与格式显示。多个面板就并排写：

```
<ui>
  <accordion title="One"><text>First</text></accordion>
  <accordion title="Two"><text>Second</text></accordion>
</ui>
```

`accordion` 不支持 `items` 属性；`{title, content}` 这种项目不能取代它的标题与子组件。

### 工作目录里的文件

`image`、`gallery`、`table` 与 `chart` 可以用路径指定文件：

```
<ui>
  <image src="out/plot.png" alt="Loss curve"/>
  <table src="data/results.csv" sortable filter/>
  <chart kind="line" src="data/results.csv" x="epoch" y={["train", "val"]}/>
</ui>
```

- `src` 是相对于生物工作目录的路径，或在工作目录里的绝对路径。同一个会话的 artifact 网址也可以。
- `table` 与 `chart` 读取 CSV、TSV、JSON（对象或列表组成的列表、`{columns, rows}` 对象，或由列表组成的对象）与
  JSON Lines。`columns` 以名称选择列并设置格式；`x` 与 `y` 指定图表的标签列与数值列。不写时，表格显示所有列，图表用
  第一列当标签，其他数值列各成一个系列。
- 表格画出符合筛选的前 500 行，图表画出前 1000 行。文本文件最多读 2 MB，图片最多 32 MB。
- 网页界面在画出块时才读文件，所以刷新或恢复的会话会显示文件现在的内容。文件不存在或不能读取时，原位会显示
  消息。
- 文件内容只留在浏览器的组件里，不会进入 `state` 或表达式，所以 `send` 带不走它。
- 远程网址、`file:` 网址、网络共享、工作目录以外的文件（通过 `..` 或符号链接也一样）与其他会话的文件都会被拒绝。
  块无法加载远程的跟踪像素。
- 文件在运行这只生物的机器上读取。
- 终端会画出图片；`table` 与 `chart` 的文件只打印出文件名。

### 表达式

数字、字符串、`true` / `false` / `null`、列表、`{key: value}` 对象；来自状态、`let` 与 `each` 的名称；`.key` 与 `[i]`；
`+ - * / % **`、比较、`and` / `or` / `not`、`a ? b : c`。函数：`round floor ceil abs min max sum avg len pow sqrt clamp
fmt pct range join keys values str num`。限制：每个表达式 2 KB、10 000 个计算步骤、`range` 最多 1000 项。两边都通过
`tests/fixtures/kt_ui_expressions.json`。

### 块写错时

无法转换或验证的块会显示成错误框，附上源码；回答的其他部分不受影响。模型的下一次请求会收到一段简短说明，列出每个
失败的块与错误，例如 `root.children[0].value: is required`，并附上最多三个相关组件的属性，有的话再加上简短示例。错误
路径会指出是哪个组件，即使它在很里面，或错误只说缺了某个属性。不正确的属性不会被自动改写；模型得到的是下一次回答的指引。

### 在终端里

[ktui](ktui.md) 会画出带有控件的块：`tab` 进入最新的一个，画面最后一行说明能用的按键。`←` `→` 改变量值，`enter`
按下按钮，`esc` 离开块。在 `inline` 布局，对话继续之后，块会保留最后的值，不再接受输入。

Rich CLI（`kt run --mode cli`）与 TUI 把每个完成的块打印成文字：数字、表格、列表、图表的系列，按钮则是 `[label]`。

块还在产生时，终端会显示「building UI」，而不是原始标签。终端画不出网页，所以 `ui.apps` 在那里
不提供 `canvas`；把 `canvas` 写进 `tools:`，它在每个客户端都有。

## 画布（`canvas`）

在生物上打开这个插件：

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: common   # 默认；[] = 没有网络
      default_surface: canvas # 或 chat
      max_document_kb: 256
```

这个工具、它的技术说明，以及它在[呈现你的回答](#呈现你的回答)里的部分，只有在连着能画 `kt.app` 的客户端时，模型才看得到
（网页界面连上时会说明自己有哪些渲染器）。把 `canvas` 写进 `tools:` 时，它在每个
客户端都有，插件的选项仍然有效。没有人在看时做出来的东西，包括网页，会留在会话里等人打开。

### 网页能做什么

网页是一份 HTML 文档，里面的 `window.kt` 提供：

| 调用 | 意义 |
|---|---|
| `kt.data` | 工具以 `data` 传入的 JSON |
| `kt.state.get()` / `kt.state.set(patch)` | 和应用一起保存的状态，刷新与恢复后仍在 |
| `kt.send(name, data)` | 送消息给生物；用户必须刚在应用里点过 |
| `kt.openLink(url)` | 用户确认后打开链接 |
| `kt.on("theme" \| "data" \| "state", fn)` | 由宿主推送的变化 |

应用的样式请用界面的变量：`--kt-bg`、`--kt-fg`、`--kt-muted`、`--kt-card`、`--kt-border`、`--kt-accent`、
`--kt-font`、`--kt-mono`。

工具没有在等的消息，会以一般的 `widget_event` 触发送到生物那里，并标为不可信的内容。使用 `wait_for` 时，工具调用会直接
返回第一条符合的消息，或应用在等待期间发生的脚本错误。

页面出错时，脚本错误会显示在页面上方的一行里，点一下展开全部。做这个页面的生物会在下一条消息时一起读到这些错误和它们在源码
中的行号：每个只说一次，每个版本最多五个，只包括最新版本，并标为不可信的内容。错误不会唤醒生物。

### Sandbox 与网络

- 框架是 `sandbox="allow-scripts allow-forms"`，来源不透明：没有 cookie、没有界面的存储、碰不到外层页面，也不能带着
  凭证调用 API。
- Content-Security-Policy 放在应用自己的标记之前。`connect-src` 永远是 `'none'`：应用不能 fetch、不能打开 WebSocket，也
  不能送 beacon。应用自己声明的政策只能让它更严格。
- `allowed_hosts` 开放从列出的主机加载脚本、样式、字体与图片。默认组合有 `common`（jsDelivr、cdnjs、unpkg、esm.sh、
  Google Fonts、Tailwind Play CDN）、`fonts`、`tailwind`。列表可以混合默认组合与主机名称：`[common, cdn.example.org]`。
  这些主机几乎提供任何公开包，所以列表放宽的是能运行哪些代码，而不是数据能送到哪里。

### 修改珍珠

`canvas(action="edit", pearl=<id>, edits=[{find, replace}])` 修改文字，每个 `find` 必须刚好符合一处；`content` 或
`path` 取代全部内容。每次修改都是一个版本。`version` 写明从哪个版本改起，不写就是生物最后看到的那个。已经有更新的版本时
（生物或用户做的），落在没有被动过的地方的 `edits` 会套用到最新版本，并告诉生物这段时间改了什么。其他修改不会改动任何
内容：调用返回较新的版本，让生物在它上面重做，谁写的字都不会丢。

`canvas(action="read", pearl=<id>, version=<n>)` 返回一个版本，默认是最新的；不写 `pearl` 时列出会话里所有的珍珠。会话里
的其他生物可以读珍珠，只有做它的生物能改。上下文压缩之后，旧调用里的内容会缩短，用 `read` 取回。

### 旧名

`show_app` 与 `canvas_image` 是 `canvas` 的旧名。配置、权限列表、保存的会话，以及带着旧参数（`html`、`update`、`patch`、
`read`、`path`）的调用都仍然有效。配置里写了三个名字中的任何一个，就在每个客户端都有这一个工具。

## 画布显示什么

画布只有这些内容：

- **珍珠（Pearl）**：生物做出来的东西，每个版本都保存在会话里；
- 用户用「在画布中打开」放上去的聊天小工具。

| 种类 | 怎么来的 |
|---|---|
| `page` | `canvas`：在 sandbox 框架里运行的 HTML |
| `doc` | `canvas`：Markdown |
| `code` | `canvas`：代码或其他纯文字 |
| `image` | `canvas` 加上文件的 `path`，或图片生成；从某颗珍珠里的图片生成的新图片，是那颗珍珠的下一个版本 |

每个版本在聊天里都有一张卡片，消息自己已经显示的图片除外。画布的标题栏列出所有版本；较早的版本可以和最新的比较，或还原，还原会加入一个新版本。画布只有在第一颗
珍珠出现、而且侧边空着时才会自己打开；刷新之后，原本打开的内容会再次打开。

生物还在写的页面、文档或代码，已经可以在画布上看到：文档直接排版显示，页面和代码显示源码；页面写完才会画出来。“正在写画布上的内容…”旁边的
**看它写** 会打开它，手机上也一样。被停止的调用不会留下版本。

文档的显示方式和聊天里的 Markdown 一样，也可以看源代码；代码有行号，颜色按标题写的语言（`rate.py`）。

会话运行时，用户可以用标题栏的铅笔修改页面、文档或代码的标题和内容，保存后就是用户自己的一个版本。如果生物在这期间做了更新的
版本，什么都不会被覆盖：用户比较两者之后自己选。生物会在用户的下一条消息里读到一行说明：哪颗珍珠变了、变了多少，改动不长时
还附上改动的行；只是修改不会唤醒它。手机上不能修改文字。

用标题栏的手指图标，用户可以指着一个地方说话：点一下选中页面里的元素，或文档里的段落、标题、表格单元格；拖动选中页面或图片的
一块区域，或源代码的几行。手机上是点一下，在图片和 `<canvas>` 画面上可以用手指框出区域。选中的地方会放在给那颗珍珠的制作者的
草稿上方，用户送出消息时才会一起送出。生物会读到是哪颗珍珠的哪个版本、元素在页面里的位置和文字，以及行号或用百分比表示的区域；
来自珍珠的内容都标成不可信。送出的消息也会显示这个地方，点它会打开那个版本。

资源库的**珍珠**页列出所有会话里生物做过的东西，不论会话是否在运行，可以按标题、生物、会话和项目搜索。打开一颗会打开它的会话
（需要时先恢复），珍珠就在画布上。使用账号时，只列出这个账号的会话列表里有的会话。

代码块留在聊天里，直到用户选「在画布中打开」：它会成为那个生物的一颗珍珠，HTML 块是页面，Markdown 块是文档。
`write`、`edit`、`multi_edit` 的修改显示在工具块里。助手文字里的 `##canvas##` / `##artifact##` 标记也会显示；它们已不建议使用。

## 给包作者

- **后端。** 工具或插件用 `context.widgets.open(renderer, spec, title=..., surface=..., fallback=...)` 打开小工具，得到
  `WidgetHandle`（`update`、`close`、`wait`、`messages`、`state`）。没有任何连着的客户端能画这个 id 时，`open` 会抛出
  `RendererUnavailable`。
- **旁注。** `kt.ui` 规格写上 `"layout": "line"` 时，会是对话旁边一行淡淡的小字，而不是有框的块；以 `accordion` 为根时，
  点一下就展开。里面没有要回答的东西时，打开后就立刻关闭它。ktui 以同样的方式显示，恢复之后也是；它的 `inline` 布局只显示
  标题。
- **问一个问题。** `await context.widgets.ask(renderer, spec, names={...}, timeout_s=..., **open_options)` 打开小工具，返回
  第一条名称在 `names` 里的消息（超时或关闭时是 `None`），并在任何情况下结束时关闭小工具，取消也包含在内。小工具一出现就送出
  的回答也会保留。建议用它，而不是 `open` + `wait` + `close`。
- **可见性。** 需要渲染器的工具声明 `requires_renderers = frozenset({"pkg.board"})`；没有连着的客户端能画它时，模型看不到这个
  工具，prompt 里也没有。
- **前端。** 用 `kind: widget` 贡献与 `kt.registerWidgetRenderer(id, component, {version, surfaces})` 注册渲染器（见
  [UI 扩展](ui-extensions.md)）。组件会得到 `widget`（`id`、`spec`、`state`、`surface`……）与 `host`（`send`、
  `setState`、`openInCanvas`、`theme`）。
- **渲染器的钩子。** 在应用本身注册的渲染器（`src/ext/kinds/widgets.js` 的 `registerWidgetRenderer`，共享聊天包也有导出）
  还可以提供其他函数。下面前三个以 `{widget, store, tab}` 调用。`store` 是带来这个小工具的连接所属的聊天 store；它的
  `submitWidgetMessage(tab, widget.id, name, data)` 回复生物，`ownsInput(ids)` 说明那些输入 id 里有没有这个 store 送出的。
  - `onOpen`：每个小工具一次，在它的 open 帧从实时连接到达时运行，不论聊天里是否已经有它的一行。
  - `onClose`：实时打开的小工具一次。收到 close 帧时运行（`ctx.reason` 是服务器给的原因）；store 放弃连接时也会运行，
    此时 `ctx.reason = "disconnected"`（socket 关闭且不再重连，或 store 解除或改变绑定）。短暂的重连不会关闭小工具。
  - `onAck`：这种小工具的每个实时 `widget_ack` 都会运行，刚关闭之后也是；`ctx.status` 是 `accepted`、`dropped`、
    `unknown` 或 `rate_limited`，`ctx.kind` 是 `message` 或 `state`。
  - `hidden(widget)` 返回 `true` 时，聊天完全不画这个小工具，连框也没有；`bare(widget)` 返回 `true` 时只画组件本身，没有
    按钮与「已关闭」的说明。

  从历史重建的小工具不会运行前三个。包的 `kind: widget` 贡献不接受这些选项。
- **压缩。** 工具可以重写 `BaseTool.compact_arguments(args)` 来缩短自己的旧调用；默认保持参数不变。
