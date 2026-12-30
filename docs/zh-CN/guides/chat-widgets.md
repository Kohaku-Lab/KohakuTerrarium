---
title: 聊天小组件
summary: 回答里的行内 UI、即时应用、画布里显示什么，以及给扩展包用的小组件渲染器。
tags:
  - guides
  - frontend
  - plugins
---

# 聊天小组件

**小组件**（widget）是生物放进聊天里的可交互界面：画布里的应用、聊天里的卡片、侧边面板里的表单。小组件由网页界面里的**渲染器**（renderer）画出来，终端里也能画一部分；它和生物之间靠消息往来。

两个默认开启的内置插件，让生物不只能用文字回答：

| 插件 | 生物怎么用 | 渲染器 | 生物写什么 |
|---|---|---|---|
| `ui.declarative` | 直接写在回答里，每条回答都能用 | `kt.ui` | 和 Markdown 混写的 `<ui>` 组件标签 |
| `ui.apps` | 调用 `canvas` 工具 | `kt.app` | 网页（在沙箱框架里运行的 HTML）、文档、代码和图片 |

日常用的是行内组件：表格、图表、示意图、统计数字和小计算器，直接写在回答里。行内 UI 不够用时，才用 `canvas` 做一整个页面，比如大型交互、模拟、游戏和复杂的展示。

本页包括：

1. [呈现你的回答](#呈现你的回答)
2. [行内 UI](#行内-ui)
3. [画布（`canvas`）](#画布canvas)
4. [画布显示什么](#画布显示什么)
5. [给扩展包作者](#给扩展包作者)

## 在哪里设置

| 要做什么 | 网页、桌面应用 | ktui | 文件 |
|---|---|---|---|
| 给运行中的某只生物关掉或打开行内 UI、画布 | 在它的聊天里输入 `/plugin disable ui.declarative`；画布是 `ui.apps` | 同左 | |
| 写进生物本身 | **Studio** → 这只生物 → **插件** | | 它配置里的 `plugins:` |

## 呈现你的回答

只要开了任意一个插件，并且连着的客户端画得出来，系统提示词里就会在生物自己的提示词后面多一节 `## Presenting your answer`。这一节开头是“This chat shows more than text. Before you answer, choose the form that serves the user best.”（这个聊天能显示的不只是文字，回答前先选最适合用户的形式），接着每个插件各占一段，最后是“A single fact is one line; reasons and a conversation are prose.”（只答一件事就写一行，讲理由和聊天用普通文字）。

- 有客户端报告 `kt.ui` 时，`ui.declarative` 加入行内组件那一段：每个组件什么时候用、标记怎么写、常用组件的属性，以及一个示例。其余组件用 `info("ui:<name>")` 查。
- `canvas` 可见时（有客户端报告 `kt.app`），`ui.apps` 加入整页那一段。

这一节随连着的客户端变化：浏览器连上或断开时会跟着变；哪一段都用不上时，整节就没有了。插件通过 `BasePlugin.presentation_contribution` 加自己的段落（见[插件](plugins.md)）。

## 行内 UI

### 打开它

默认就是开着的。想在配置里写明，单独加一项：

```yaml
plugins:
  - name: ui.declarative
```

网页界面和 ktui 会报告 `kt.ui`，画出的块可以直接操作。Rich CLI 和 TUI 也报告它，但只把块打印成文字（见[在终端里](#在终端里)）。无界面运行和聊天机器人之类的扩展包输出不报告 `kt.ui`，这时提示词里没有这一节，模型写的就是普通 Markdown。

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

- 块从行首的 `<ui` 开始（代码块里的不算）。行首出现 `</ui>`，块就结束，里面还有没闭合的东西也一样。
- `<state>` 声明会被输入组件修改的值（`bind`）；`<let>` 声明算出来的值，状态一变就重新计算。
- `name="text"` 里可以带 `{expr}`；`name={expr}` 是常量（数字、列表、`{key: value}` 对象）或基于状态的表达式；只写 `name` 表示 true。大括号里的内容如果不是表达式，就原样保留。
- 标签之间的文字是内容：对 `text` 是 Markdown，对 `stat`、`badge`、`heading` 是它们的值，对按钮是按钮文字，对 `code` 和 `diagram` 是原始文本。
- 按钮或表单上的 `send="…"` 把这段文字当作用户的下一条消息发出去。其他操作（滑块、标签页、开关）只在浏览器里运行，不会唤醒生物。

这套标记会转换成 `kt.ui` v1 规格，所以两种写法共用同一个校验器、表达式语言和组件。Python 端和前端跑的是同一份一致性测试文件 `tests/fixtures/kt_ui_markup.json`。

### 组件

| 分组 | 类型 |
|---|---|
| 布局 | `stack`、`grid`、`card`、`section`、`tabs` / `tab`、`accordion`、`divider` |
| 内容 | `text`（Markdown）、`heading`、`badge`、`callout`、`quote`、`stat`、`progress`、`kv`、`list`、`steps`、`timeline`、`tree`、`table`、`code` |
| 图片和链接 | `image`、`gallery`、`compare`、`icon`、`link`、`copy` |
| 数据 | `chart`（`bar`、`stacked`、`line`、`area`、`pie`、`scatter`、`radar`、`heatmap`、`gauge`）、`diagram`（Mermaid 源码）、`math`（LaTeX）、`html`（一个小的沙箱页面） |
| 学习和时间 | `quiz`、`timer` |
| 输入 | `number`、`slider`、`text_input`、`select`、`radio`、`toggle`、`checkbox`、`date`、`rating` |
| 动作 | `button`（`set` 改状态，`send` 发消息）、`form`（`send` 时带上表单里各输入组件绑定的值） |
| 重复 | `each`（`items` 表达式，`as` 给名字；另外提供 `index`） |

`card` 可以带 `icon`（`icon` 组件支持的名称）和 `tone`（决定边缘颜色）。`kv` 用 `columns` 把字段排成最多四列。想让用户填答案的表单，就是一张放了输入组件和 `button send` 的卡片；`<link style="button">` 是外观像按钮的链接。

每个 `accordion` 是一个可折叠面板，有 `title` 和子组件。写上 `date="2026-12-01"`，标题后面会按读者自己的语言和习惯显示日期。要多个面板，就并列着写：

```
<ui>
  <accordion title="One"><text>First</text></accordion>
  <accordion title="Two"><text>Second</text></accordion>
</ui>
```

### 生物的文件

`image`、`gallery`、`table` 和 `chart` 可以用路径引用文件：

```
<ui>
  <image src="out/plot.png" alt="Loss curve"/>
  <table src="data/results.csv" sortable filter/>
  <chart kind="line" src="data/results.csv" x="epoch" y={["train", "val"]}/>
</ui>
```

- `src` 是相对于生物工作目录的路径，也可以是绝对路径。同一个对话里的 artifact 网址也行。
- `table` 和 `chart` 能读 CSV、TSV、JSON（元素是对象或列表的列表、`{columns, rows}` 对象，或各项都是列表的对象）和 JSON Lines。`columns` 按名字挑选表格的列并设置格式；`x` 和 `y` 指定图表的标签列和数值列。不写的话，表格显示所有列，图表用第一列作标签，其余数值列各算一个系列。
- 表格画出符合筛选条件的前 500 行，图表画前 1000 行。文本文件最多读 2 MB，图片最大 32 MB。
- 网页界面在画这个块时才读文件，所以刷新页面或继续对话后，看到的是文件当前的内容。文件不存在或被拒绝访问时，原位置显示一条提示。
- 文件内容只留在浏览器组件里，不会进入 `state` 或表达式，因此任何 `send` 都带不走它。
- 远程 URL、`file:` URL、工作目录以外的网络共享、其他对话的 artifact 都会被拒绝；被限制在自己目录里的账号，看不到目录外的任何文件。块里加载不了远程跟踪像素。
- 文件是在运行这只生物的机器上读的。
- 终端能画图片；`table` 和 `chart` 只打印文件名。

### 表达式

支持数字、字符串、`true` / `false` / `null`、列表、`{key: value}` 对象；来自状态、`let` 和 `each` 的名字；`.key` 和 `[i]`；`+ - * / % **`、比较运算、`and` / `or` / `not`、`a ? b : c`；`list.map(x => …)` 或 `list.map((x, i) => …)` 可以算出一个列表，比如图表的数据。函数有 `round floor ceil abs min max sum avg len pow sqrt clamp fmt pct range join keys values str num`。限制：每个表达式 64 KB、求值最多 100 000 步、`range` 最多 1000 项。两端都要通过 `tests/fixtures/kt_ui_expressions.json`。

### 块可以怎么写

就算写法和上面不完全一致，回答也会按本意画出来：

- **结束位置。** 没写 `</ui>` 的块，到最后一个组件为止，后面重新按 Markdown 处理。如果里面还有组件没闭合，遇到空行后接着 Markdown（比如一个标题）时结束。没闭合的组件会自动闭合。
- **属性值。** 属性要的是数字，`value="200"` 就当数字；要的是开关，`open="true"` 就当开关。列表和对象可以写在引号里，用 JSON、JavaScript 对象或 `a, b` 的形式都行，可以带注释和尾随逗号。
- **名称。** 常见的同义词能用（`stat` 上写 `title` 当标签，写 `variant` 当 `tone`），HTML 标签也行：`<li>`、`<tr>`、`<option>`、`<p>`、`<h2>` 会变成对应的组件。`class`、`style`、`id` 会被忽略。
- **Markdown** 可以直接写在能放子组件的组件里。

出错只影响出错的那一部分。不认识的组件，显示它的子组件或文字；某个属性读不懂，就忽略这个属性照常画；实在画不出来的组件，留下一行写着它名称的小字。只有整个块里没有任何东西可画时，才把源码折叠起来显示。

生物只会听说那些没送到用户眼前的部分。它的下一个请求里会带一小段说明：第几个块、什么原因，以及最多三个相关组件的属性，比如 `- block 2: <pie3>: there is no such component`。自动修好的地方不会提。

回答还在流式输出时，块先显示已经到达的部分；后面的内容到了，已经画好的部分保持不变。

### 在终端里

[ktui](ktui.md) 画出的块带可操作的控件：`tab` 进入最新的那个块，屏幕最后一行会列出可用按键。`←` `→` 改数值，`enter` 按按钮，`esc` 离开这个块。在行内布局下，对话继续往下走之后，块保留最后的值，不再接受输入。

Rich CLI（`kt run --mode cli`）和 TUI 把每个写完的块打印成文字形式：统计数字、表格、列表，图表列出各个系列，按钮显示为 `[label]`。

块还在流式输出时，终端不显示原始标签，而是一行占位提示：ktui 里是“… 正在构建 UI …”，Rich CLI 和 TUI 里是“… building UI …”。终端画不了网页，所以 `ui.apps` 在终端里不提供 `canvas`；把 `canvas` 列在 `tools:` 下，所有客户端里就都有它。

## 画布（`canvas`）

这个插件默认开启。单独加一项可以设置它的选项：

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: common   # default; [] = no network
      default_surface: canvas # or chat
      max_document_kb: 256
```

这个工具、它的技术说明，以及它在[呈现你的回答](#呈现你的回答)里的那一段，只有连着能渲染 `kt.app` 的客户端时模型才看得到（网页界面连上时会报告自己有哪些渲染器）。把 `canvas` 列在 `tools:` 下，所有客户端里都会提供它，插件的选项照样生效。没人看着的时候生物做出来的东西（网页也算），会留在对话里。

### 网页能做什么

一个网页就是一份 HTML 文档。页面里可以用 `window.kt`：

| 调用 | 作用 |
|---|---|
| `kt.data` | 工具通过 `data` 传进来的 JSON |
| `kt.state.get()` / `kt.state.set(patch)` | 跟应用一起保存的状态，刷新页面、继续对话后还在 |
| `kt.send(name, data)` | 给生物发消息；要求用户刚在应用里点击过 |
| `kt.openLink(url)` | 在浏览器里打开链接 |
| `kt.on("theme" \| "data" \| "state", fn)` | 接收宿主推送的变化 |

给应用写样式时用界面的设计变量：`--kt-bg`、`--kt-fg`、`--kt-muted`、`--kt-card`、`--kt-border`、`--kt-accent`（配白字的按钮）、`--kt-accent-text`（强调色的文字）、`--kt-font`、`--kt-mono`。表示状态用 `--kt-done`、`--kt-waiting`、`--kt-failed` 画圆点、进度条或线条；写文字时用同名加 `-text` 的变量。

`<link rel="stylesheet" href="kohaku-gems">` 能让页面直接用上 KT 的外观：按钮、输入框、卡片、列表、表格和图标，都是 `kg-` 开头的类。页面不需要联网就能用它，它跟随深浅色主题，下载页面时会一起打包（约 60 KB），页面自己的样式优先级更高。你没指定外观时生物就用它，各个部件的写法它用 `info` 读 `canvas:gems`。

复选框、输入框和滚动条跟着页面自己画的底色走：底色浅就是浅色的，深色主题下也一样。页面自己设了 `color-scheme` 的话，以页面为准。

页面上该放多少东西、该长什么样，写在给生物看的 `canvas` 文档里（对 `canvas` 用 `info`）：每个页面、表格、图表只回答一个问题，每件事只说一处，不喊口号。

工具没在等待时收到的消息，会作为普通的 `widget_event` 触发器事件送给生物，并标记为不可信内容。如果用了 `wait_for`，工具调用会直接返回第一条匹配的消息，或者返回应用在等待期间遇到的脚本错误。

页面出错时，页面上方有一行显示脚本错误，点开可以看完整列表。做这个页面的生物会随下一条消息读到这些错误和它们在源码里的行号：每个错误只告诉一次，每个版本最多五个，只针对最新版本，并标记为不可信内容。错误不会唤醒任何生物。

<a id="sandbox-与网络"></a>

### 沙箱与网络

- 框架是 `sandbox="allow-scripts allow-forms allow-downloads"`，来源是不透明的（opaque origin）：没有 cookie，访问不了界面的存储和父页面，也不能带凭据调用 API。
- 页面里的 `localStorage` 是一个替身：最多 48 KB，像 `kt.state` 一样跟页面一起保存；`sessionStorage` 只保留到页面重新加载。指向外部网页的链接和 `window.open` 走 `kt.openLink`；`navigator.clipboard.writeText` 在点击之后可用。`alert`、`confirm` 和 `prompt` 什么都不显示。
- `<img src="photos/lake.png">` 按相对于生物工作目录的路径显示图片，前提是这个文件名出现在页面或它的 `data` 里。页面只能拿到这张图，不能读文件，也不能列目录。
- KT 会在应用自己的标记之前放一条 Content-Security-Policy。`connect-src` 里只有用户在页面上方放行的主机：一个都没放行时，应用不能 fetch，不能开 WebSocket，也发不了 beacon。应用自己声明的策略只能在此基础上收得更紧。
- `allowed_hosts` 放开从所列主机加载脚本、样式、字体和图片。预设有 `common`（jsDelivr、cdnjs、unpkg、esm.sh、Google Fonts、Tailwind Play CDN）、`fonts`、`tailwind`。列表里预设和主机名可以混写：`[common, cdn.example.org]`。这些主机几乎能提供任何公开的包，所以这个列表放宽的是“哪些代码能运行”，而不是“数据可以发到哪里”。用户可以在页面上方再放行别的主机，只对这个页面或对所有页面；之后页面就能从它加载、向它请求数据、给它发数据。
- 页面没给颜色、或用了某个 `--kt-*` 颜色的文字，如果在元素自己的底色上看不清，浅底上会改成深色，深底上会改成浅色。

### 修改珍珠

`canvas(action="edit", pearl=<id>, edits=[{find, replace}])` 修改文本，每个 `find` 必须恰好匹配一处；`content` 或 `path` 则整个替换。每次修改都产生一个版本。`version` 指明从哪个版本开始改，不填就按生物最后看到的那个版本算。如果此时已经有生物或用户做出的更新版本，只要 `edits` 改的是新版本没动过的地方，就会应用到新版本上，返回结果会说明这期间改了什么。其他情况一律不做任何修改：调用返回较新的版本，生物在它上面重做自己的修改，谁写的字都不会丢。

`canvas(action="read", pearl=<id>, version=<n>)` 返回某个版本，默认是最新版；不带 `pearl` 时列出这个对话里的所有珍珠。同一对话里的其他生物可以读珍珠；能修改它的有：做出它的生物、创建了那只生物的生物，以及特权生物；做出它的生物离开后也一样。上下文压缩之后，旧调用里的内容会被缩短，用 `read` 可以拿回来。

### 旧名

`show_app` 和 `canvas_image` 是 `canvas` 的旧名。配置、权限列表、已保存的对话记录，以及带着旧参数（`html`、`update`、`patch`、`read`、`path`）的调用都照常可用。配置里列了三个名字中的任意一个，所有客户端里就都有这一个工具。

## 画布显示什么

画布里放的是**珍珠**（Pearl）——生物做出来、对话记录保留每个版本的东西——以及用户用“在画布中打开”放进去的聊天小组件。用户能拿它们做什么，见[画布](canvas.md)。

| 种类 | 怎么来的 |
|---|---|
| `page` | `canvas`：在沙箱框架里运行的 HTML |
| `doc` | `canvas`：Markdown |
| `code` | `canvas`：代码或其他纯文本 |
| `image` | 给 `canvas` 传文件的 `path`，或图像生成；用某颗珍珠里的图片生成的新图，算那颗珍珠的下一个版本 |

每个版本在聊天里都有一张卡片，消息本身已经显示出来的图片除外。用户在画布里打开一个代码块时，它会变成那只生物的一颗珍珠：HTML 块是网页，Markdown 块是文档。`write`、`edit`、`multi_edit` 做的修改显示在工具块里。

用户修改珍珠不会唤醒任何生物。用户发下一条消息时，生物会读到一行说明：哪颗珍珠变了、变了多少；改动不长的话，还会附上改动的行。

用户指着某处时，生物会读到它在哪颗珍珠的哪个版本、元素在页面里的位置和文字，以及行号或用百分比表示的区域。来自珍珠的内容一律标记为不可信。

助手文本里的 `##canvas##` / `##artifact##` 标记也会显示，但已经废弃。

## 给扩展包作者

- **后端。** 工具或插件用 `context.widgets.open(renderer, spec, title=..., surface=..., fallback=...)` 打开小组件，拿到一个 `WidgetHandle`（`update`、`close`、`wait`、`messages`、`state`）。没有任何连着的客户端能渲染这个 id 时，`open` 抛 `RendererUnavailable`。
- **旁注。** 带 `"layout": "line"` 的 `kt.ui` 规格不画成带框的块，而是聊天旁的一行淡色小字；根组件用 `accordion` 的话，点一下展开。里面没有需要回答的内容时，打开后马上关掉。ktui 的显示方式相同，继续对话后也一样；行内布局下只显示标题。
- **问一个问题。** `await context.widgets.ask(renderer, spec, names={...}, timeout_s=..., **open_options)` 打开小组件，返回第一条名称在 `names` 里的消息（超时或关闭时返回 `None`），并且无论从哪条路径退出（取消也算）都会关掉小组件。渲染器会自己回答时给 `of_person=False`，这样不会有人收到“有事等你”的提示。小组件刚送到就发出的回答也不会丢。用它，别自己写 `open` + `wait` + `close`。
- **可见性。** 依赖某个渲染器的工具要声明 `requires_renderers = frozenset({"pkg.board"})`；没有连着的客户端能渲染它时，模型看不到这个工具，提示词里也没有。
- **前端。** 用一条 `kind: widget` 贡献加 `kt.registerWidgetRenderer(id, component, {version, surfaces})` 注册渲染器（见 [UI 扩展](ui-extensions.md)）。组件拿到 `widget`（`id`、`spec`、`state`、`surface` 等）和 `host`（`send`、`setState`、`openInCanvas`、`theme`）。
- **渲染器 hook。** 在应用自身里注册的渲染器（`src/ext/kinds/chat/widgets.js` 的 `registerWidgetRenderer`，共享聊天包也导出它）还能接收几个可选函数。下面前三个以 `{widget, store, tab}` 调用。`store` 是送来这个小组件的那条连接所属的聊天 store；它的 `submitWidgetMessage(tab, widget.id, name, data)` 回复生物，`ownsInput(ids)` 回答给定的输入 id 里有没有这个 store 发出的。
  - `onOpen`：每个小组件运行一次，在它的 open 帧从实时连接到达时，不管聊天里是否已经有它那一行。
  - `onClose`：对实时打开过的小组件运行一次：收到 close 帧时（`ctx.reason` 是服务器给的原因），或者 store 放弃连接时（socket 关闭且不再重连，或 store 解绑、换绑），此时 `ctx.reason = "disconnected"`。短暂的重连不会关掉小组件。
  - `onAck`：这类小组件每收到一个实时的 `widget_ack` 就运行，刚关闭后的一小段时间里也会；`ctx.status` 是 `accepted`、`dropped`、`unknown` 或 `rate_limited`，`ctx.kind` 是 `message` 或 `state`。
  - `hidden(widget)` 返回 `true` 时，聊天里这个小组件什么都不画，外框也没有；`bare(widget)` 返回 `true` 时只画组件本身，没有按钮和“已关闭”的提示。

  从历史记录重建的小组件不会运行前三个函数。扩展包里的 `kind: widget` 贡献不支持这些选项。
- **压缩。** 工具可以重写 `BaseTool.compact_arguments(args)`，缩短自己的旧调用；默认保留全部参数。
