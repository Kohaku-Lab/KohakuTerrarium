---
title: 前端架构
summary: Vue 3 网页界面的目录布局、状态存储、WebSocket 连接，以及怎么改界面。
tags:
  - dev
  - frontend
---
# 前端架构

给改 Vue 3 网页界面的开发者看的参考：组件树、store 设计、WebSocket 协议，以及怎么加一个视图。

## 开发流程

源码在 `src/kohakuterrarium-frontend/`。构建产物输出到 `src/kohakuterrarium/web_dist/`（配置见 `vite.config.js`），`api/app.py` 和 `serving/web.py` 里的 FastAPI 应用把它当静态文件提供。

```bash
# Dev server (hot reload, points at the Python API via proxy)
# 最后加上 `-- --host 0.0.0.0`，同一网络里的手机也能打开，API 也一起开放
npm run dev --prefix src/kohakuterrarium-frontend

# Production build (writes into src/kohakuterrarium/web_dist)
npm run build --prefix src/kohakuterrarium-frontend

# Lint / format
npm run lint   --prefix src/kohakuterrarium-frontend
npm run format --prefix src/kohakuterrarium-frontend

# Unit tests (vitest + jsdom)
npm run test   --prefix src/kohakuterrarium-frontend
```

分发 KT 时，先跑 `npm run build` 把 `web_dist/` 生成出来，再 `pip install -e .` 或打包。Python 这一侧把构建好的 bundle 当作安装包的一部分发出去。

关系图页面和 Mermaid 的图都用 ELK 排版。构建时两边用的是同一份（`platform/elk/inWorker.js`），在 worker 里运行，所以它的文件只有一个。

## 技术栈

- **Vue 3.5+**，用 `<script setup>` 的 Composition API
- **Pinia 3** 管状态（chat 用 options API 的 store，canvas 和 palette 用 composition API）
- **Vite**，配 UnoCSS、unplugin-auto-import、unplugin-vue-components
- **Element Plus 2.11**：对话框、下拉菜单、选择框、tooltip
- **Monaco Editor**：代码编辑
- **Vditor**：富 Markdown 编辑。它运行时才加载的文件都在构建结果的 `assets/vditor-<版本>/`（`scripts/vite-vditor.mjs`）；代码、公式和 Mermaid 用页面自带的库来画（`features/editor/vditorParts.js`）
- **xterm.js**：终端
- **highlight.js**：画布的代码查看器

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

<a id="会话的布局"></a>

## 对话页面的布局

`features/session/SessionShellV2.vue` 画出一个对话的六个页面。哪个组件画什么，写在 `features/session/model/registry.js` 里，组件第一次用到时才加载：

- `TABS`：对话里的一整页。
- `WIDGETS`：dock 的窗口，浮在聊天上面；钉住后停在侧边栏里。
- `SIDES`：聊天旁边的视图。

`provideSessionV2` 把对话的 context（`features/session/model/sessionContext.js`）交给每个部分：instance、当前打开的页面，以及打开小组件或侧边视图的函数。

<a id="对话栏只有一个组件"></a>

## 显示聊天记录只用一套组件

凡是显示聊天记录的地方，都用 `features/chat/column/ChatTranscript.vue` 来画；它旁边的 `useConversation.js` 负责加载消息、更早的分页，以及某条记录的细节。消息的画法、加载或滚动有问题，修这一处就够了。

| 组件 | 用在哪里 |
| --- | --- |
| `ChatColumn.vue` | 当前打开的对话：聊天记录、提问、排队的消息和输入框。对话页面、两栏聊天、工作区、关系图里的节点、Studio 里的聊天、手机和 VS Code 都用它 |
| `SavedConversation.vue` | 历史里的某个对话，只读，桌面和手机通用。里面的图片、改动和珍珠由 `features/history/viewer/saved/` 找出来 |
| `features/session/side/ConversationPeekSide.vue` | 在聊天旁边看另一段聊天记录 |

挂载哪些行、跟随末尾、读者看到了哪里、分页，都在 `features/chat/transcript/` 里。某个地方需要不一样的行，就传一个 `draw(row, message, context)`，不要加开关。对话的输入框是 `features/chat/composer/ChatComposer.vue`。

一行里放不下的文字只显示开头（`beginningOf`），下面放一个 `WholeButton`；`useWhole` 打开显示全文的窗口。两者都在 `features/chat/whole/` 里。一次调用传入和返回的全部内容走 `useWholeCall`（`features/chat/tools/`），页面缺的部分由它向服务器要。生物输入到屏幕里的文字显示成圆点，有人要看时才显示（`argumentRows`）。

一个对话连续跑了几个小时后，页面只留最新的一段（`features/chat/store/history/held.js`）；更早的内容等有人往上滚时再读回来。读者停在末尾上方时，或者离开时停在那里，什么都不会被丢掉。所以 `messagesByTab` 从来不保证是完整的聊天记录：要完整的就问服务器。

对话还在进行时读历史，读到的可能是旧的。以什么为准，看的是日志里的顺序，而不是哪个响应最后到：实时帧带着自己在日志里的位置（`log_position`），一次读取会说明它读到了哪个位置（`live.position`）；没读到页面上最后显示的那一帧的，不采用，重新请求一次（`features/chat/store/history/upToDate.js`）。页面自己做的、日志里没有位置的改动，用 `_changedHere(tab)` 记下来。在这里做过、日志里还没有的东西（一个回答、一条消息、某个小组件的状态），在服务器拿到之前一直盖在每一份历史上面。所以新增一种帧的处理函数不用自己操心；页面上新增一个会改动行的操作，要调用 `_changedHere`。

一轮改了什么，在每个界面上都是同一张卡片 `features/chat/changes/TurnChanges.vue`：平时是一行，写着文件数、行数和**撤销这一轮**，点一下就展开列表；手机有单独看一个改动的页面，所以传 `show`。用户输入命令后得到的回答，是日志里的一行（`session/command_answers.py`），重新加载的对话和已保存的对话都能看到。它还会发给所有打开着这个对话的窗口，窗口靠 `answer_id` 认出自己已经有的那一份；日志读到之前，页面先显示自己手里的副本（`features/chat/store/commandResults.js`）。

工具失败时，如果错误句子是 KT 自己写的，`features/chat/tools/saidErrors.js` 会找到它对应的文字，展开那次调用时，下面是工具的原话。这些句子和各语言的文字放在 Python 包的 `builtins/tool_words/` 里，终端界面读的也是这一份。测试会读工具源码：改了某个工具里的句子，也要在这个文件夹里改。外部程序或服务说的话一律不翻译。

日志接替实时流时，每一行沿用原来的消息对象（`features/chat/store/continuedRows.js`），读者展开过、选中过的东西因此都还在。所以行的状态绝不能按消息 id 来存。

长对话往上滚仍然顺滑，是因为没变的行不会重画：

- `keptRows` 让一行一直拿同一个 vnode 给 Vue，直到它的消息、或 `draw` 读过的某个响应式数据变了。所以 `draw` 不能读整个列表；一行需要从列表里知道的东西走 `perMessage`（`features/chat/transcript/places.js`），只有这条消息对应的结果变了才通知这一行。
- 只在指针下出现的部分（`useLaterParts`），等各行停稳了再画；指针或键盘焦点在这一行上时立刻画。
- 列表每次绘制时要向每一行问的东西走 `rowFacts`，一条消息在变化之前只读一次。
- 两帧之间只挂载一批行，慢的电脑一批更小。读者往上滚时，上面补进新行，下面很远的行同时撤掉（慢的电脑上撤行单独占一帧）；滚动停下后，两头离得远的行每帧撤几行。
- 更早的一页在显示前先重放一遍（`readyOlderHistory`），分成几段做，段与段之间让出帧。重放结果只对当时依据的记录和分支有效：之后有变化，放进这一页时会重新重放。
- 每一行都做了 containment（`.kt-conversation-row`），上面插入行时它只是整体挪动。行里如果有盖住整个页面的部分，要在这条 CSS 规则里点名。

随文字变高的输入框用 `field-sizing: content`，不认识它的浏览器用 `platform/keyboard/fitToText.js`。绝对不要为了测高度先把输入框缩小：上面的视图会在那一瞬间变高，浏览器挪动它，聊天记录就以为读者在往上滚，于是不再跟着回答走。

<a id="文件放哪里"></a>

## 文件该放哪里

一个文件属于它所讲主题对应的 feature。好几个 feature 都要问、但没有哪个负责画的东西，放 `state/`；没有主题的东西放 `design/`；每个 feature 都需要、而它自己不认识任何 feature 的东西放 `platform/`。

所有文件夹排成一个顺序，写在 `src/structure.json` 里。一个文件夹只 import 自己的文件和排在它前面的文件夹的文件，所以任何两个 feature 都不会互相 import。某个 feature 要显示排在它后面的 feature 的东西时，由调用方传进来，或者由外框（shell）在启动时给它。一个文件夹最多放 20 个文件（测试不算）。这两条由 `src/structure.test.js` 检查，它的报错会告诉你错误的 import 该怎么办。

<a id="不停的小动画"></a>

## 太旧的浏览器

`index.html` 里有一小段 script，检查页面少不了、旧浏览器却没有的东西：`Array.findLast`（Chrome 97、Firefox 104）和正则表达式的 lookbehind（Safari 16.4）。缺了其中一样，或者页面自己的代码读不懂时，它会加载 `public/old-browser.js`，告诉用户浏览器太旧。这两段都是 2009 年的 JavaScript，不用页面上的任何东西。第一个画面或对话如果开始用更新的功能，就把它加进这个检查，也要提高 Android 应用里 `BrowserPart.java` 的 `OLDEST`。

## iPhone 页面的最上缘

在 iOS 27 上，从主屏幕打开的页面，系统会把最上面模糊掉，连第一行也一起；除非在那里找到一个元素，能用它的颜色作时钟那一行的底色。
这个元素就是 `index.html` 里的 `.kt-top-edge`。它什么都不画，Safari 直接读取样式里的 `background-color`。

- Safari 看的是最上缘往下 4 px、左右正中间的位置，要找 `position: fixed` 或 `sticky`、和屏幕一样宽、高度超过 10 px、
  而且不透明的元素。叠在上面的先算，所以它叠在所有东西上面。
- 从主屏幕打开时 `env(safe-area-inset-top)` 是 0，所以这里的高度都不靠它。
- 换颜色时，`paintTopEdge()`（`platform/device/topEdge.js`）会把它重新放进页面：固定位置的元素出现或消失，
  Safari 就会再看一次。最上面的横条用 `useTopBar` 就会做到，自己有底色的整页则用 `useTopEdge`。
- 不用 Vue 的页面（配对、agent 登录、登录完成）各有自己的 `.edge`。

## 手指和 `hover:`

手指最后碰过的东西，浏览器会让它一直停在 `:hover`。手指指着页面时，`platform/device/fingerPoints.js` 会在 `<html>` 上标记 `data-finger`；有这个标记时，`hover:` class（`uno.config.js`）只在手指按住期间有效。`group-hover:` 照旧，因为一行里有哪些按钮要靠它显示。自己写的 CSS 用 `:hover:where(:active, html:not([data-finger]) *)` 就有同样的效果。

## 一直在跑的小动画

转圈的环、呼吸的线条，每画一帧就要付一次整个窗口重绘的代价。所以只要有任务在跑就一直摆着的动画，改成分步走，每秒 30 步，而且全部在同一时刻迈步：`platform/device/inStep.js` 让每个动画都从 1/30 秒的节拍上开始。新动画用 `steps()`，时长里每 1/30 秒一步（1 秒就是 `steps(30)`）。只出现一下的，或者要移动很多 px 的，保持平滑动画。

逐帧画的循环动画保留每张图原本的时长：绝不要往节拍上凑，不然看得出卡顿（`features/looks/figure/clock.js`）。同一种有很多个时（会呼吸的人物、小动物），改成开始的时间错开整数张图：每个播到的位置不同，但都在同一刻换图。

## 文字大小

文字用多大，看它是什么，用字号体系里的 class 表达（`uno.config.js`；具体数值是 `style.css` 里的 `--kt-fs-*` 变量，手机和平板另有一套）。样式表里直接用这些变量。

| Class | 大小 | 用在哪里 |
| --- | --- | --- |
| `kt-text-emphasis` | 16 px | 拿来读的内容：消息、文档 |
| `kt-text-body` | 14 px | 拿来点选和操作的东西：名字、行、标签页、按钮、输入框、菜单 |
| `kt-text-code` | 13.5 px | 代码，以及本身就是代码的名字 |
| `kt-text-caption` | 13 px | 名字下面那行、数值、提示 |
| `kt-text-micro` | 12 px | 计数、小标题 |
| `kt-text-title`、`-h2`、`-h1` | 18、20、24 px | 标题 |

标签怎么写就怎么显示，不强制全大写；它的层级由字号和灰色表示。只有用户要输入的代码和头像里的首字母用大写。标签那一栏
和最长的标签一样宽（`grid-cols-[max-content_minmax(0,1fr)]`），因为同一个词换一种语言可能更长；让出宽度的是值。

强制大写或手写字号会让 `src/style.text-scale.test.js` 失败；有自己一套字号的地方也列在这个测试里。

<a id="页面的宽度"></a>

## 繁体中文的字体

英文和数字用 Inter，代码用 JetBrains Mono（`fonts.css`），两套都随 KT 附带。中日韩文字用电脑里的字体，顺序写在 `style.css`，按页面语言而定。繁体中文例外：Windows 的微软正黑体 UI 笔画粗细是 56/1000，旁边的 Inter 是 88，而且没有中等字重。所以 `zh-TW` 的页面按这个顺序选字体（`--kt-font-han`）：

1. 电脑里已有的 PingFang TC（macOS、iOS）、Noto Sans TC 或 Noto Sans CJK TC；
2. KT 自己的服务器提供的 Noto Sans TC；
3. 微软正黑体 UI：第 2 项还在下载时，以及第 2 项没有的字。

- KT 附带的字体分成 101 个文件，常一起出现的字放在同一个文件。第 1 项都找不到时，浏览器才会下载画面上用得到的那几个。`scripts/vite-chinese-font.mjs` 会去掉 2.5 MB 的罕用字文件。
- 列出这些文件的样式表由 `platform/i18n/chineseFont.js` 加载：只在 `zh-TW`，只在 Windows 和 Linux。手机、平板和 Mac 不会加载。
- 自己指定字体的地方（Monaco、终端、Markdown 编辑器），把 `--kt-font-han` 接在后面。
- 画布上的页面拿得到这份顺序，拿不到文件：它的框架不能从 KT 加载任何东西。
- ◇、■ 这类符号在这些字体里和中文字一样宽。窄的地方要放图标，别用文字符号。

每套字体的许可条款都在构建结果的 `licenses/`（`scripts/vite-licenses.mjs`）。

## 页面宽度

标签页可能放在分屏窗格里，所以页面看的是自己的宽度，不是窗口的宽度。页面根元素带 `kt-pane` class；在它里面，窗格窄于 48 rem 时 `narrow:` 生效，窄于 40 rem 时 `tight:` 生效，手机上两者都生效。脚本里用 `design/split/` 的 `useNarrow(element, rem)`；会自己收起的侧边面板用 `useSidePanel`。带 `kt-pane` 的页面，对话框和菜单要挂到 `body` 上：旧浏览器会把 `position: fixed` 的元素定位在窗格里面。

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
- Vue Flow 把屏幕的一个像素当成画布的一个像素，所以它的元素不跟着页面放大，由它自己的缩放同时负责两者；`useOwnFlow`（`design/dom/ownFlow.js`）给出的是页面像素。要读取或设置画面位置时用它，不要用 `useVueFlow`。
- `useShellKind` 按页面实际有的空间决定布局。手机和桌面各有一个大小，用哪一个（`phoneSized`）只看屏幕，否则这个选择会改变它自己。
- 触控布局不等于用手指。用户在哪里都可以选它（`tablet`：640 px 起两栏，各 320；`compact`：一律一栏）。空间看 `columns`，可以点的东西要多大看 `pointer: coarse`。手指长按或下拉能做的事，鼠标也要能做：右键，或者一个按钮。
- 写给生物的输入框，按键一律交给 `platform/keyboard/send/useSendKey.js` 的 `isSendKey(event)`，不要自己判断 Enter。按键来自实体键盘还是屏幕键盘由 `realKeyboard.js` 判断：看字母或数字键有没有像真的手指那样按住一小段时间，Android 以外的系统也看屏幕键盘占了多少高度。只凭 Enter 本身判断不出来：有些屏幕键盘发出的 Enter 也带 `code`。无法确定时一律换行。布局和这件事无关。
- 手机放到 2 倍时只剩大约 190 px。行在那里会换行，底部那一栏则去掉名称，让所有按钮都看得到（`useWordsFit`）。
- 输入框下面那一排，模型名称最后才截断：放不下时依次去掉模型的选项、其他按钮的文字、供应商（`useGiveWay`）。栏位窄的时候，这一排会移到其他按钮上面，按钮越多就越早移。名称还是放不下，就只留完整的词，例如“…sonnet-5.6”（`features/models/named/shortName.js`）。

## 页面的对齐线

对齐看的是画出来的东西，不是按钮周围看不见的留白：图标的墨迹要对齐上面文字的第一个字母。手机上每个页面两侧各有一条 16 px 的线，运行中的频道是 20 px：`kt-phone-room` 设置 `--kt-side`，页首、消息和消息框上方的内容都以它为准。`scripts/page_lines/measure.py` 用 Chromium 打开页面，列出相距 2 到 12 px 的边缘，以及同一行里对不上的中线，并画在一张图上。命中的地方值得看一眼，不一定是错。

圆的东西，眼睛按它的分量判断，不按外框。`--seen` 就照这个量：把墨迹按自身高度的 3% 做模糊，边缘取分量达到 20% 的位置。按我们页面上的尺寸，结论是各一条规则：

| 东西 | 规则 | Class |
| --- | --- | --- |
| 圆形或两端全圆的药丸形，上下是方的东西 | 超出线 1 px | `round-left`、`round-right` |
| 按钮里单独一个朝右的图标 | 往右挪 1 px | `points-right` |
| 圆角套圆角 | 内圆角半径 = 外圆角半径 - 间距，前提是间距小于外圆角半径的一半 | |
| 圆角半径小于高度三分之一的框、文字、竖排的一列图标 | 按墨迹放在线上 | |

文字永远不按分量挪位置：不然“gypsy”会比“limiter”站得高。

```bash
python scripts/page_lines/measure.py http://127.0.0.1:8001 --size 390 --click "[data-test=rail-settings]" --out page-lines
```

## 放不下的名字和路径

名字截掉后面、保证开头能读：用 `truncate` 或 `line-clamp-*`，从右往左书写的名字也一样。用箭头连起几个名字的一行，加 `dir="ltr"`。路径截掉前面、保证结尾能读：用 `design/PathText.vue`。凡是被截断的内容，tooltip 里给完整文字（`design/dom/cutWords.js`）。

<a id="密钥令牌和登录"></a>

## 密钥、Token 和登录

填这类东西的输入框用 `design/settings/SecretInput.vue`：它显示圆点，浏览器也不会提议把内容存成 KT 的密码。`password` 类型只给登录 KT 的人用（`features/accounts/`）；别处用了，`npm run lint` 不让过。

<a id="几个里选一个"></a>

## 从几个里选一个

用哪种样式，看列表会有多长。两种都在 `design/choice/`，放不下时横向滚动，用 `aria-pressed` 表示选中了哪个。

| 样式 | 用在哪里 |
| --- | --- |
| `Segments` | 从固定的几种里选一种：按类型筛选、模型的选项 |
| `ChoiceRow`，或带 `kt-choice` class 的按钮 | 长度不固定的列表，或可以同时选多个：标签、生物、文件夹 |

圆角药丸（`chip-warm`、`gem-badge`）是标签，没人会去按它。

## 放大看一张图片

所有放大显示单张图片的地方，看图的操作都一样：滚轮、双指缩放、单击、双击、拖动和按键，全在 `platform/links/pictureZoom.js` 里。面板用 `features/pictures/PictureView.vue`；盖住整个页面的是 `platform/links/imageLightbox.js` 的 `openImageLightbox()`。用文字作答的输入框是 `features/questions/AnswerField.vue`。

## WebSocket 协议

### Chat（`/ws/sessions/{session_id}/creatures/{creature_id}/chat`）

现有协议，由 `features/chat/store/chat.js` 管理。推送文本 chunk、工具开始和结束、Token 用量、session info、压缩事件。页面带 `?groups=1` 打开它：同时就绪的 frame 合成一条消息 `{type: "frames", frames: [...]}` 发来，再一个接一个处理（`_takeFrame`）。

上游模型的恢复过程用临时的 `type: "model_recovery"` frame 表示，带 `source`、`turn_index`、`branch_id`、`request_id`、`request_started_at`、`sequence` 和 `phase`（`"waiting"`、`"reconnecting"` 或 `null`）。本地和远程连接时，`session_info.model_recovery` 字段带着当前快照。`features/chat/store/sending/recovery.js` 丢掉过期的 request / sequence 标记，并在一轮结束时清空；chat store 按当前查看的分支决定要不要显示。这些 frame 不进对话记录。它们说的是与模型之间的连接，和浏览器的 `wsStatus` 无关。

### Logs（`/ws/logs`）

跟读服务器进程的日志。消息：`{type: "meta"|"line"|"error", ...}`。每行解析成 `{source, ts, level, module, text}`；`source` 是 `server`（只有管理员能看）或 `creatures`。

### Terminal（`/ws/sessions/{session_id}/creatures/{creature_id}/pty`）

开在 Agent 工作目录里的 PTY shell。消息：
- Client → Server：`{type: "input", data: "..."}`、`{type: "resize", rows, cols}`
- Server → Client：`{type: "output", data: "..."}`、`{type: "error", data: "..."}`

### Files（`/ws/files/{agent_id}`）

文件系统监听（watchfiles）。消息：`{type: "ready"|"change"|"error", ...}`。变更带路径和动作（added/modified/deleted）。目前在 Windows 上不可靠。

<a id="为会话加一个视图"></a>

## 给对话加一个视图

1. 在 `features/session/` 下建组件（`features/session/dock/widgets/`、`features/session/side/`，整页的话建一个自己的文件夹）。
2. 在 `features/session/model/registry.js` 的 `WIDGETS`、`SIDES` 或 `TABS` 里登记它的名字。
3. 在 `features/session/model/sessionModel.js` 里加它的按钮（`MORE_ITEMS`、`dockItems` 或 `SESSION_TABS`）。
4. 在 `platform/i18n/locales/session/` 里加它的文字（`widget.<id>.title`、`side.<id>.title` 或 `tab.<id>`），每种语言都要加。

属于某个扩展包的视图不走这里，做成 [UI 扩展](../guides/ui-extensions.md)。

## 画布的发布

画布检测器除了看聊天记录变长，也看工具结果被替换，所以控制器闲着时，一个后台任务完成仍然能更新一条较早的消息。生成过图片的 job，在实时事件和持久化的历史里都保留 `canvas_preview` metadata；改过文件的 job，在 `change` 里带着改动的行（`utils/file/text/change.py`）。更早的记录没有这份 metadata，这时成功的 `canvas` 图片结果直接提供图片和路径。

画布上关掉过什么，记录存在浏览器本地，按连接目标区分。工具的 job ID 用来认出同一份发布：无论消息是实时的还是重放的，路径写成相对的还是解析后的。从消息里提取的图片和文本块仍然用消息 ID，所以从实时切到历史、ID 重新编号后，关闭状态只能尽力保留。

## 生物可以改的视图（`kt.view`）

有 `ui.view` 插件的生物，可以在用户发消息的那个窗口里打开别的画面。相关代码在 `features/chat/widgets/view/`，设计理由在 `docs/decisions/2026-12-29-view-changes-design.md`。

- `views.js` 记着当前挂载的视图。视图在 setup 里注册 `{id, owner, settings(), mark(), keep()}`，卸载时注销。`owner` 是它所属的 chat scope；实时对话的检查器用 `provideViewOwner` 提供，没有 owner 的视图不会注册。`settings()` 按名称给出 `{values, now, set(value), said(value), brings}`。视图显示的东西一变，`mark()` 就是另一段文字。`keep()` 给出一个函数，调用它就回到现在的画面。
- `windowSaid(owner)` 是每条消息以 `viewing.window` 带上的内容：这个页面的名字（`PAGE`，每次加载都是新的）、消息的编号，以及 `can`，也就是各个名称和可用的值。它同时留下当时的 mark。
- `viewController.js` 是渲染器的 `onOpen` / `onClose`。`spec.page` 是这个页面时它才动作，调用一个接一个处理，并回复一条 `view` 消息：`{outcome, shows, can, other}`。`outcome` 是 `changed`、`same`、`moved`（mark 和消息当时不同）、`unknown` 或 `shown`。回复发不出去时，改动会收回。
- `ViewChangeLine.vue` 是带撤销的那行字，由视图放在自己的内容上方。
- `register.js` 注册渲染器（第 2 版）。由 `main.js` 调用，所以网页界面会声明支持 `kt.view`，共享的 chat 包不会。聊天本身不画任何东西。

| 视图 | 名称 | 文件 |
|---|---|---|
| 对话页面 | `tab`、`beside_chat`、`panel`、`record` | `features/session/model/sessionView.js` |
| 实时记录的轨迹 | `trace_errors_only` | `features/history/viewer/trace/traceView.js` |

新的设置用绝对值，只影响显示，而且 `keep()` 能完整还原。名称和值只用 `a-z` 和 `_`。改动走视图自己的状态，用户和生物走同一条路；做过的改动都不会存成用户的选择（对话 context 的 `showOnce`）。名称要加进 `builtin_skills/tools/adjust_view.md` 的表。

## 用户的选择

`getHybridPrefSync` 和 `setHybridPref`（`platform/prefs/uiPrefs.js`）把选择存在浏览器里，服务器上也留一份。这份归设备还是跟着用户走，都写在一张表 `studio/identity/ui_prefs/belongs.py` 里，每项附理由；表里没写的，会跟着用户带到新设备。所以新增一个关于大小、位置或外观的选择时，要在表里加一行。`writeLocalPref` 用于丢了也没关系的内容，比如草稿、哪一行是打开的。

## 主题

深色和浅色模式由 `platform/prefs/theme.js` 管。组件响应式地读 `useThemeStore().dark`。CSS 用 `html.dark` class 做深色覆盖。UnoCSS 的 `dark:` 前缀处处可用。

Studio 给它的 `ChatTranscriptSection` 实例加上 `kt-conversation-host`，提供共享的聊天配色。共享的聊天记录组件继承宿主的变量，自己不另开一个配色作用域。

在 scoped 的 Vue 样式里写全局深色选择器时，把完整的选择器整个放进 `:global(...)`，例如 `:global(html.dark .kt-chat-composer__shell)`。写成 `:global(.dark) :deep(...)` 的组合，可能编译成一条光秃秃的 `.dark` 规则，丢掉目标组件的选择器。

Vditor 和 xterm.js 有各自的主题系统；两者都 watch `theme.dark`（`platform/prefs/theme.js`），再调用各自的切换主题 API。
