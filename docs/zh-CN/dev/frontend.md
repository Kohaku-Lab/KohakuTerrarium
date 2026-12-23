---
title: 前端架构
summary: Vue 3 仪表板布局、状态存储、WebSocket 连接和 UI 贡献方式。
tags:
  - dev
  - frontend
---
# 前端架构

这篇文档面向前端和全栈开发者，主要介绍 Vue 3 仪表板的组织方式、状态放在哪里、WebSocket 如何流转，以及如何新增 panel。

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
- **Vite**（rolldown-vite），外加 UnoCSS、unplugin-auto-import、unplugin-vue-components
- **Element Plus 2.11**，主要用于 dialog、dropdown、select、tooltip
- **Monaco Editor**，代码编辑器
- **Vditor**，Markdown 编辑器
- **xterm.js**，终端面板
- **highlight.js**，canvas 中的代码查看器

## 目录结构

```
src/kohakuterrarium-frontend/src/
├── main.js, App.vue           # start, router, the frame of the page
├── style.css, print.css, fonts.css  # theme variables, the printed page, fonts
├── features/                  # one folder per subject, with its components, stores and helpers
│   ├── session/               # a session: chat, graph, status, workspace, debug, settings, dock, side, touch
│   ├── chat/                  # transcript, messages, tool calls, composer, markdown, widgets, the chat store
│   ├── shell/                 # list on the left, tabs, phone shell, new session, palette, windows, updates
│   ├── graph/ drives/ canvas/ memory/ models/ editor/ catalog/ studio/ history/
│   ├── cluster/ lab/ accounts/ settings/ setup/ guests/ attention/
│   └── gems/ symbionts/
├── design/                    # controls and layout parts without a subject
├── platform/                  # API client, sockets, preferences, languages, theme, hosts, desktop bridge
├── ext/                       # the host of UI extensions and the SDK
└── public/chat/               # what the shared chat package offers to other apps
```

## 会话的布局

`features/session/SessionShellV2.vue` 画出会话的六个页面。`features/session/model/registry.js` 记录每个部分由哪个组件
负责，组件在第一次使用时才加载：

- `TABS`：会话的一整页。
- `WIDGETS`：工具栏的浮动小工具；钉住后占满侧边视图。
- `SIDES`：聊天旁边的视图。

`provideSessionV2` 把会话的 context (`features/session/model/sessionContext.js`) 交给每个部分：instance、当前页面，以及打开
小工具或侧边视图的函数。

## 文件放哪里

文件放在它所属主题的 feature 里。`design/` 放没有主题的部件，`platform/` 放每个 feature 都需要、但不认识任何 feature 的东西。
`platform` 只 import `platform`；`design` 只 import `design` 与 `platform`。一个文件夹大约最多 25 个文件，超过前先按主题拆开。

## WebSocket 协议

### Chat（`/ws/sessions/{session_id}/creatures/{creature_id}/chat`）

这一部分已经有现成实现，位于 `features/chat/store/chat.js`。它会流式接收文本 chunk、tool start/done、token usage、session 信息以及 compaction 事件。

### Logs（`/ws/logs`）

服务端日志 tail。消息格式为 `{type: "meta"|"line"|"error", ...}`。
日志行会被解析为 `{ts, level, module, text}`。

### Terminal（`/ws/sessions/{session_id}/creatures/{creature_id}/pty`）

agent 工作目录下的 PTY shell。消息格式如下：
- Client → Server: `{type: "input", data: "..."}`、`{type: "resize", rows, cols}`
- Server → Client: `{type: "output", data: "..."}`、`{type: "error", data: "..."}`

### Files（`/ws/files/{agent_id}`）

文件系统 watcher（watchfiles）。消息格式为：
`{type: "ready"|"change"|"error", ...}`。`change` 会带 `path` 和 `action`（added/modified/deleted）。这一部分在 Windows 上还不够稳定。

## 为会话加一个视图

1. 在 `features/session/` 下创建组件 (`dock/widgets/`、`side/`，或一个页面自己的文件夹)。
2. 在 `features/session/model/registry.js` 的 `WIDGETS`、`SIDES` 或 `TABS` 登记它。
3. 在 `features/session/model/sessionModel.js` 加上按钮 (`MORE_ITEMS`、`dockItems` 或 `SESSION_TABS`)。
4. 在 `features/session/model/strings/` 加上每种语言的文字 (`widget.<id>.title`、`side.<id>.title` 或 `tab.<id>`)。

属于某个包的视图请做成 [UI 扩展](../guides/ui-extensions.md)。

## 可调整的视图（`kt.view`）

启用 `ui.view` 插件的生物可以对用户打开着的视图提出修改（issue #626）。相关代码在 `features/chat/widgets/view/`：

- `views.js` 是视图注册表，目前仅供内部使用。视图在挂载期间注册 `{id, kind, owner, title, state(), revision(), actions}`，卸载时注销。`owner` 是视图所属的 chat scope；live inspector 通过 `provideViewOwner` 提供它，没有 owner 的视图不会注册。action 是 `{title, args, describe(args) -> {from, to}, apply(args) -> undoArgs | null}`；`apply` 返回时 `revision()` 必须已经反映这次修改。
- `viewController.js` 是 `kt.view` renderer 的 `onOpen` / `onClose` / `onAck`。它只处理 `inputs` 由本 chat store 发出的 widget（`store.ownsInput(ids)`）；带 `target()` 的视图只提供给该生物的 chat 标签页（`store.creatureForTab(tab)` 会把 `root` 别名映射过去）。每个 widget 有一条生命周期记录（open，发送成功后为 replied），关闭后留下墓碑，因此最多回复一次。每个视图最多一个待处理提议，新的提议会先取消旧的。
- 应用会立即修改视图并回复 `applied`；收到该回复的 `widget_ack`（状态 `accepted`）才算确认。发送失败、`CONFIRM_GRACE_MS`（3 秒）内没有 `accepted`、或 store 先断开时，若视图仍是应用后的状态就回滚，提议条用一行说明。只有确认的修改才提供撤销；revision 变化、关闭提示或应用下一个提议时撤销消失。视图 revision 来自 `nextViewRevision()`，同一窗口内只增不减。
- `ViewProposalBar.vue` 显示待处理的提议（应用 / 取消），应用后提供本地撤销。视图把它放在自己的控件上方。
- `register.js` 注册 renderer。由 `main.js` 调用，所以 dashboard 会声明 `kt.view`，共享 chat 包不会。renderer 在所有窗口中都是 `hidden`：视图上的提议条就是界面，工具调用块是聊天中的记录。

目前唯一的视图是 Trace 标签页（`features/history/viewer/trace/traceView.js`）：`session.trace:<owner>`，状态 `{errors_only, agent}`，target 是选择器当前显示的 agent，action `set_errors_only`。任何 Trace 筛选条件（包括选择器）变化或重新绑定会话时 revision 都会前进。新增视图照同样的方式：在 setup 中注册、卸载时注销，并通过视图自身的状态应用修改，让用户和生物走同一条路径。

## 主题

`platform/theme/theme.js` 负责管理深浅色模式。组件中直接使用 `useThemeStore().dark`。CSS 侧使用 `html.dark` 进行深色覆盖，UnoCSS 的 `dark:` 前缀也可以继续使用。

Vditor 和 xterm.js 还有各自的主题系统。它们都会监听 `themeStore.dark`，然后调用各自的切换 API。
