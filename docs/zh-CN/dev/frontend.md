---
title: 前端架构
summary: Vue 3 网页界面布局、状态存储、WebSocket 连接和 UI 贡献方式。
tags:
  - dev
  - frontend
---
# 前端架构

这篇文档面向前端和全栈开发者，主要介绍 Vue 3 网页界面的组织方式、状态放在哪里、WebSocket 如何流转，以及如何新增 panel。

## 开发流程

源码位于 `src/kohakuterrarium-frontend/`。构建产物会输出到 `src/kohakuterrarium/web_dist/`（配置见 `vite.config.js:48`），然后由 `api/app.py` 和 `serving/web.py` 中的 FastAPI 作为静态文件提供。

```bash
# 开发服务器（热更新，通过代理连接 Python API）
npm run dev --prefix src/kohakuterrarium-frontend

# 生产构建（输出到 src/kohakuterrarium/web_dist）
npm run build --prefix src/kohakuterrarium-frontend

# Lint / 格式化
npm run lint   --prefix src/kohakuterrarium-frontend
npm run format --prefix src/kohakuterrarium-frontend

# 单元测试（vitest + jsdom）
npm run test   --prefix src/kohakuterrarium-frontend
```

发版前先运行 `npm run build`，确认 `web_dist/` 已生成，再去执行 `pip install -e .` 或打包。否则 Python 包中不会包含前端 bundle。

## 技术栈

- **Vue 3.5+**，使用 `<script setup>` 和 Composition API
- **Pinia 3** 做状态管理（chat 使用 options store，canvas/palette 使用 composition store）
- **Vite**，外加 UnoCSS、unplugin-auto-import、unplugin-vue-components
- **Element Plus 2.11**，主要用于 dialog、dropdown、select、tooltip
- **Monaco Editor**，代码编辑器
- **Vditor**，Markdown 编辑器
- **xterm.js**，终端面板
- **highlight.js**，canvas 中的代码查看器

## 目录结构

```
src/kohakuterrarium-frontend/src/
├── main.js, App.vue                 # start, router, the frame of the page
├── style.css, print.css, fonts.css  # theme variables, the printed page, fonts
├── structure.json                   # the order of the folders: who may import whom
├── platform/                        # API client, sockets, languages, theme, hosts, desktop bridge; knows no feature
├── design/                          # controls and layout parts without a subject
├── state/                           # what several features ask and none of them draws; no components
│   ├── sessions/                    # running and saved sessions, their members, projects and names
│   ├── tabs/ settings/ palette/     # what is open and where it is
│   ├── machines/ gems/ setup/       # machines, Gems, how far the first run is
│   └── attention/ waiting/ resume/ newSession/ message/
├── features/                        # one folder per subject, with its components, stores and helpers
│   ├── shell/                       # the frame: list on the left, tabs, phone shell, palette, windows
│   ├── session/                     # a session: its pages, dock, side views, members, phone layout
│   ├── chat/                        # transcript, messages, tool calls, composer, inline UI, rooms
│   ├── graph/ canvas/ drives/ memory/ screen/ files/ editor/    # what stands beside a chat
│   ├── lab/ history/ waiting/ newSession/ find/ places/         # ways to a session and to a page
│   ├── settings/ setup/ accounts/ models/ cluster/ update/      # settings, first run, sign-in, machines
│   ├── catalog/ studio/                                         # packages, creature and module editing
│   ├── gems/ symbionts/                                         # who looks after the whole KT
│   ├── markdown/ pageFrame/ pictures/ stickers/ looks/          # text, pages and pictures in a message
│   └── phone/ questions/ attention/ pointing/                   # parts that many of the others show
├── ext/                             # the host of UI extensions, their kinds, overlays, the SDK
└── public/chat/                     # what the shared chat package offers to other apps
```

## 会话的布局

`features/session/SessionShellV2.vue` 画出会话的六个页面。`features/session/model/registry.js` 记录每个部分由哪个组件
负责，组件在第一次使用时才加载：

- `TABS`：会话的一整页。
- `WIDGETS`：工具栏的窗口，浮在聊天上；钉住后放在侧边视图。
- `SIDES`：聊天旁边的视图。

`provideSessionV2` 把会话的 context (`features/session/model/sessionContext.js`) 交给每个部分：instance、当前页面，以及打开
小工具或侧边视图的函数。

## 对话栏只有一个组件

所有显示对话的地方都用 `features/chat/column/ChatTranscript.vue` 画消息，旁边的 `useConversation.js` 负责加载消息、较早的页面和记录的
细节。消息的显示、加载或滚动要修，只在这里修一次。

| 部分 | 用途 |
| --- | --- |
| `ChatColumn.vue` | 打开的会话：对话、问题、队列和输入框。会话页面、两栏聊天、工作区、图上的节点、Studio 的对话、手机和 VS Code 都用它 |
| `SavedConversation.vue` | 历史里的会话，只能阅读，桌面和手机共用。图片、改动和珍珠由 `features/history/viewer/saved/` 找出来 |
| `features/session/side/ConversationPeekSide.vue` | 在聊天旁边看另一段对话 |

`features/chat/transcript/` 决定挂载哪些行、怎么跟着结尾、读到哪里，以及怎么加载较早的消息。某一处的行需要不同的样子时，传入
`draw(row, message, context)`，不加开关。会话的输入框是 `features/chat/composer/ChatComposer.vue`。

对话持续几个小时时，页面只留最新的一段（`features/chat/store/history/held.js`），往上滚动时再把前面的读回来。读者停在结尾上方，或离开时停在
那里，就什么都不会放掉。所以 `messagesByTab` 不一定是整段对话，要整段就问服务器。

一轮改了哪些文件，在每个地方都是同一张卡片 `features/chat/changes/TurnChanges.vue`：地方够大时整张显示，加上 `folded`
（图上的节点、工作区侧栏）时是可以打开的一行，手机有单独看一个改动的页面，所以传入 `show`。用户输入的命令得到的回答是记录里的一行
（`session/command_answers.py`），重新加载和已保存的对话都看得到。它同时发给所有开着这个对话的窗口，各窗口以 `answer_id` 认出已经有的那份；读到记录之前，页面显示自己留的那份（`features/chat/store/commandResults.js`）。

工具失败时，如果那句话是 KT 自己写的，`features/chat/tools/saidErrors.js` 会找到页面语言的文字，
打开那次调用，下面就是工具的原文。句子和各语言的文字都在 Python 包的 `builtins/tool_words/`，终端界面也读这里。测试会对照各工具的源码：在工具里改了一句，这个文件夹也要改。程序或服务说的话不翻译。

记录接替实时流时，每一行沿用原来的消息对象（`features/chat/store/continuedRows.js`），读者打开或选中的东西都留着。所以行的状态不要用消息的
id 来存。

往上滚动很长的对话时之所以流畅，是因为没有变化的行不会重画：

- `keptRows` 在一行的消息、或 `draw` 读过的响应式数据变化之前，一直把同一个 vnode 交给 Vue。所以 `draw` 不要读整个列表；
  一行需要从列表得知的事经过 `perMessage`（`features/chat/transcript/places.js`），只有这条消息的答案变了才会通知这一行。
- 只在指针下出现的部分（`useLaterParts`）等各行静止之后才画；指针或键盘到了那一行则立刻画。
- 列表每次绘制时要向每一行问的事经过 `rowFacts`，一条消息在变化之前只读一次。
- 两帧之间只挂载一批行，慢的电脑一批更少。读者往上滚动时，上方来了新的行，下方离得远的行就离开，慢的电脑上在自己的一帧里离开；停下来时，两边离得远的行每帧离开几行。
- 较早的一页在显示之前先重放（`readyOlderHistory`），分成几段，段与段之间可以画一帧。结果只对当时的记录与分支有效：之后有变化，放入这一页时会重新重放。
- 每一行自成一个布局范围（`.kt-conversation-row`），上方加入行时只会移动它。行里会盖住整页的部分要写进那条规则。

会随文字长高的输入框用 `field-sizing: content`，不认得它的浏览器用 `platform/keyboard/fitToText.js`。绝不要为了量高度先把输入框缩小：
上方的对话会在那一刻变高，浏览器移动它，对话就以为读者往上滚动而不再跟着回答。

## 文件放哪里

文件放在它所属主题的 feature 里。`state/` 放好几个 feature 都要问、但没有任何 feature 把它画出来的东西，`design/` 放没有
主题的部件，`platform/` 放每个 feature 都需要、但不认识任何 feature 的东西。

所有文件夹排成一个顺序，写在 `src/structure.json`。一个文件夹只 import 自己的文件，和排在它前面的文件夹，所以不会有两个
feature 互相 import。如果要显示排在后面的 feature 的某个部分，由调用它的地方传进来，或由外框在启动时交给它。一个文件夹最多
20 个文件（不算测试）。`src/structure.test.js` 会检查这两件事，消息里会说 import 错了该怎么改。

## 不停的小动画

转动的圈或呼吸的线，每画一次就要花整个窗口画一次的代价。所以只要有东西在工作就一直都在的，每秒走 30 步，而且全部在同样的时刻走：
`platform/device/inStep.js` 让每一个都从 1/30 秒的拍子上开始。新的动画用 `steps()`，时长里每 1/30 秒一步（1 秒：`steps(30)`）。
只出现一下子的，或要走很多 px 的，保持平滑。

画好的循环动画保留每张图原本的时间：绝不要把它凑到拍子上，看起来会一顿一顿的（`features/looks/figure/clock.js`）。

## 文字大小

文字的大小由它的角色决定，用尺度里的 class（在 `uno.config.js`；大小本身是 `style.css` 里的 `--kt-fs-*`，手机与平板另有一组）。
样式表里用 Token。

| Class | 大小 | 用在 |
| --- | --- | --- |
| `kt-text-emphasis` | 16 px | 阅读的内容：消息、文档 |
| `kt-text-body` | 14 px | 点选或操作的东西：名称、行、标签页、按钮、字段、菜单 |
| `kt-text-code` | 13.5 px | 代码，以及本身是代码的名称 |
| `kt-text-caption` | 13 px | 名称下面那行、数值、提示 |
| `kt-text-micro` | 12 px | 数量、全大写的小标题 |
| `kt-text-title`、`-h2`、`-h1` | 18、20、24 px | 标题 |

手写的大小会让 `src/style.text-scale.test.js` 失败；有自己大小的地方也列在那里。

## 页面的宽度

标签页可能在分割窗格里，所以页面问的是自己的宽度，不是窗口的宽度。页面的根元素带 `kt-pane` class；在它里面，窗格窄于
48 rem 时 `narrow:` 生效，窄于 40 rem 时 `tight:` 生效，手机上两个都生效。脚本用 `design/split/` 的
`useNarrow(element, rem)`；会自己收起的侧栏用 `useSidePanel`。带 `kt-pane` 的页面把对话框和菜单放到 `body`：较旧的浏览器会把
`position: fixed` 放在窗格里面。

## 用户放大的页面

整页的大小是 `<html>` 上的 `zoom`（`platform/device/pageZoom.js`）。浏览器仍然用屏幕去量 `vh`、`vw`、安全区域和
`@media`，量完才放大，所以 1.5 倍时 `100dvh` 会超出屏幕下缘半个屏幕。因此所有样式都按没有缩放的样子写，由构建改成用页面去量
（`scripts/postcss-page-screen.mjs`，Element Plus 和 class 也包括在内）：

| 写的 | 构建出来的 |
| --- | --- |
| `60dvh`、`90vw` | `calc(60 * var(--kt-vh))`、`calc(90 * var(--kt-vw))` |
| `env(safe-area-inset-top)` | 同一个值，除以 `--kt-zoom` |
| `@media (max-width: …)` | `@container kt-screen (…)`，这个容器就是 `<html>` |

- 写在脚本里或对话框 `width` 里的大小，构建看不到：那里用 `%`、`ownScreen()`，或 `/ var(--kt-zoom, 1)`。漏掉的由
  `pageScreen.test.js` 找出来。
- `innerWidth`、`clientX`、`getBoundingClientRect()` 是屏幕的像素，样式是页面的像素：用 `ownPx()` 和 `ownRect()` 换算。
- `useShellKind` 按页面实际有的空间决定布局。手机和桌面各有一个大小，用哪一个（`phoneSized`）只看屏幕，否则这个选择会改变它自己。
- 手机放到 2 倍时只剩大约 190 px。行在那里会换行，底部那一栏则去掉名称，让所有按钮都看得到（`useWordsFit`）。

## 页面的对齐线

对齐看的是画出来的东西，不是按钮看不见的空白：图标的笔画对齐上面文字的第一个字。手机上每个页面左右各有一条 16 px 的线。
`scripts/page_lines/measure.py` 用 Chromium 打开页面，列出相差 2 到 12 px 的边缘，以及同一行里中线不一致的东西，
并画在截图上。列出来的是值得看一眼的地方，不一定是错。

圆的东西，眼睛看的是它的重量，不是外框。`--seen` 就照这样量：把笔画模糊，半径是高度的 3%，重量达到 20% 的地方当作
看得到的边。以我们页面上的大小，结果就是几条简单的规则：

| 东西 | 规则 | Class |
| --- | --- | --- |
| 圆形或整个圆端的药丸，上下是方的东西 | 超出线 1 px | `round-left`、`round-right` |
| 按钮里单独一个指向右边的图标 | 往右 1 px | `points-right` |
| 圆角里的圆角 | 内圆角 = 外圆角 - 间距，间距小于外圆角一半时才用 | |
| 圆角小于高度三分之一的框、文字、竖排的图标 | 按笔画放在线上 | |

文字不按重量移动，不然“gypsy”会站得比“limiter”高。

```bash
python scripts/page_lines/measure.py http://127.0.0.1:8001 --size 390 --click "[data-test=rail-settings]" --out page-lines
```

## 放不下的名字和路径

名字切掉后面、留下开头：用 `truncate` 或 `line-clamp-*`，从右往左写的名字也一样。一行里用箭头连着几个名字时，加上
`dir="ltr"`。路径切掉前面、留下结尾：用 `design/PathText.vue`。被切掉的字，全文会是它的提示
（`design/dom/cutWords.js`）。

## 密钥、令牌和登录

这类输入框一律用 `design/settings/SecretInput.vue`：内容显示成圆点，浏览器也不会提议把它存成 KT 的密码。`password` 类型只用在
用户登录 KT 的地方（`features/accounts/`），别处用了 `npm run lint` 不会通过。

## 几个里选一个

用哪种样式，看清单会不会变长。两种都在 `design/choice/`，放不下时可以横向滑动，选中的用 `aria-pressed` 表示。

| 样式 | 用在 |
| --- | --- |
| `Segments` | 固定的几种里选一种：按种类筛选、模型的选项 |
| `ChoiceRow`，或带 `kt-choice` class 的按钮 | 会变长的清单，或可以同时选几个：标签、生物、文件夹 |

圆角药丸（`chip-warm`、`gem-badge`）是标签，不能按。

## 放大看一张图片

凡是把一张图片放大显示的地方，看法都一样：滚轮、双指、点一下、点两下、拖动和按键都在 `platform/links/pictureZoom.js`。面板里用 `features/pictures/PictureView.vue`；盖在整页上面的是 `platform/links/imageLightbox.js` 的 `openImageLightbox()`。用文字回答的输入框是 `features/questions/AnswerField.vue`。

## WebSocket 协议

### Chat（`/ws/sessions/{session_id}/creatures/{creature_id}/chat`）

由 `features/chat/store/chat.js` 管理。流式传输文字 chunk、工具的开始与结束、Token 用量、session info 与压缩事件。页面以 `?groups=1` 打开它：同时准备好的 frame 合成一条消息 `{type: "frames", frames: [...]}`，
一个接一个处理（`_takeFrame`）。

上游模型的恢复以暂时的 `type: "model_recovery"` frame 表示，带有 `source`、`turn_index`、`branch_id`、`request_id`、`request_started_at`、`sequence` 与 `phase`（`"waiting"`、`"reconnecting"` 或 `null`）。本机与远程接上时，`session_info.model_recovery` 字段带有当前的快照。`features/chat/store/sending/recovery.js` 拒绝过时的 request / sequence 标记，并在一轮结束时清除；chat store 只在所看的分支上显示。这些 frame 不进入会话的对话记录。它们描述的是与模型的连接，与浏览器的 `wsStatus` 无关。

### Logs（`/ws/logs`）

服务端日志 tail。消息格式为 `{type: "meta"|"line"|"error", ...}`。
日志行会被解析为 `{source, ts, level, module, text}`。

### Terminal（`/ws/sessions/{session_id}/creatures/{creature_id}/pty`）

Agent 工作文件夹下的 PTY shell。消息格式如下：
- Client → Server: `{type: "input", data: "..."}`、`{type: "resize", rows, cols}`
- Server → Client: `{type: "output", data: "..."}`、`{type: "error", data: "..."}`

### Files（`/ws/files/{agent_id}`）

文件系统 watcher（watchfiles）。消息格式为：
`{type: "ready"|"change"|"error", ...}`。`change` 会带 `path` 和 `action`（added/modified/deleted）。这一部分在 Windows 上还不够稳定。

## 为会话加一个视图

1. 在 `features/session/` 下创建组件 (`features/session/dock/widgets/`、`features/session/side/`，或一个页面自己的文件夹)。
2. 在 `features/session/model/registry.js` 的 `WIDGETS`、`SIDES` 或 `TABS` 登记它。
3. 在 `features/session/model/sessionModel.js` 加上按钮 (`MORE_ITEMS`、`dockItems` 或 `SESSION_TABS`)。
4. 在 `platform/i18n/locales/session/` 加上每种语言的文字 (`widget.<id>.title`、`side.<id>.title` 或 `tab.<id>`)。

属于某个包的视图请做成 [UI 扩展](../guides/ui-extensions.md)。

## 画布的发布

画布检测器既看对话记录的增长，也看工具结果的替换，所以控制器闲置时，后台完成的工作仍能更新较早的消息。做出图片的 job 在实时事件与保存的历史中都保留 `canvas_preview` metadata；改了文件的 job 在 `change` 里带着改动的行 (`utils/file/text/change.py`)。较早的记录没有这个 metadata 时，成功的 `canvas` 图片结果会直接提供图片与路径。

关闭画布的记录存在浏览器里，依接上的对象区分。工具 job 的 ID 用来辨认同一份发布，不论消息是实时还是重放、路径是相对还是解析后的。由消息得来的图片与文字块仍使用消息 ID，因此从实时转为历史、重新编号之后，关闭状态只能尽力保留。

## 可调整的视图（`kt.view`）

启用 `ui.view` 插件的生物可以对用户开着的视图提出变更（issue #626）。相关程序在 `features/chat/widgets/view/`：

- `views.js` 是视图注册表，当前仅供内部使用。视图在挂载期间注册 `{id, kind, owner, title, state(), revision(), actions}`，也可以有 `target()`（当前显示的生物），卸载时注销。`owner` 是视图所属的 chat scope；live inspector 通过 `provideViewOwner` 提供它，没有 owner 的视图不会注册。action 是 `{title, args, describe(args) -> {from, to}, apply(args) -> undoArgs | null}`；`apply` 返回时 `revision()` 必须已经反映这次变更。
- `viewController.js` 是 `kt.view` renderer 的 `onOpen` / `onClose` / `onAck`。它只处理 `inputs` 由本 chat store 发送的 widget（`store.ownsInput(ids)`）；带 `target()` 的视图只提供给该生物的 chat 分页（`store.creatureForTab(tab)` 会把 `root` 别名对应过去）。每个 widget 有一笔生命周期记录（open，发送成功后为 replied），关闭后留下墓碑，因此最多回复一次。每个视图最多一个待处理提议，新的提议会先取消旧的。
- 应用会立即变更视图并回复 `applied`；收到该回复的 `widget_ack`（状态 `accepted`）才算确认（`dropped`、`unknown`、`rate_limited` 的 ack 单独不作决定，因为丛集里每个 worker 都可能各回一次）。发送失败、`CONFIRM_GRACE_MS`（3 秒）内没有 `accepted`、或 store 先断线时，若视图仍是应用后的状态就回滚，提议列用一行说明。只有确认的变更才提供恢复；revision 变动、关闭提示或应用下一个提议时恢复消失。视图 revision 来自 `nextViewRevision()`，同一窗口内只增不减。放弃连接的 store 会撤回待处理的提议，不作回复。
- `ViewProposalBar.vue` 显示待处理的提议（应用 / 取消），应用后提供本地恢复。视图把它放在自己的控件上方。
- `register.js` 注册 renderer。由 `main.js` 调用，所以网页界面会声明 `kt.view`，共享 chat 包不会。renderer 在所有窗口中都是 `hidden`：视图上的提议列就是界面，工具调用块是聊天中的记录。

当前唯一的视图是 Trace 分页（`features/history/viewer/trace/traceView.js`）：`session.trace:<owner>`，状态 `{errors_only, agent}`，target 是选择器当前显示的 Agent，action `set_errors_only`。任何 Trace 筛选条件（包括选择器）变动或重新绑定会话时 revision 都会前进。选择器的值是 session namespace，等于作为 chat 分页名称的生物名称；附加 Agent 的 namespace 不会对应到任何分页，所以不会提供。新增视图照同样的方式：在 setup 中注册、卸载时注销，并通过视图自己的状态应用变更，让用户和生物走同一条路。

## 主题

`platform/prefs/theme.js` 管 dark/light 模式。组件用 `useThemeStore().dark` 反应式读取。CSS 以 `html.dark` class 做暗色覆盖。UnoCSS 的 `dark:` prefix 整个 app 都通。

Studio 在它的 `ChatTranscriptSection` 实例上加 `kt-conversation-host`，提供共享的对话配色。共享的对话组件沿用宿主的 Token，不自己创建另一个配色范围。

在 scoped 的 Vue 样式里使用全局暗色选择器时，把完整的选择器放进 `:global(...)`，例如 `:global(html.dark .kt-chat-composer__shell)`。把 `:global(.dark) :deep(...)` 组合起来，可能编译成单独的 `.dark` 规则而失去目标组件的选择器。

Vditor 与 xterm.js 各自有主题系统，两边都 watch `theme.dark` (`platform/prefs/theme.js`)、调用它们各自的主题切换 API。
