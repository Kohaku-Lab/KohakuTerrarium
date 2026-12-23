---
title: 前端
summary: Vue 3 dashboard 的版面、狀態 store、WebSocket 接線，以及怎麼貢獻 UI 變更。
tags:
  - dev
  - frontend
---

# 前端架構

Vue 3 web dashboard 的開發者參考。包含元件樹、store 設計、WebSocket 協定，以及怎麼加新 panel。

## 開發迴圈

原始碼在 `src/kohakuterrarium-frontend/`。build 完的輸出會落到 `src/kohakuterrarium/web_dist/` (在 `vite.config.js:48` 設定)，然後 `api/app.py` 與 `serving/web.py` 的 FastAPI app 會把它當靜態檔案讀出來。

```bash
# Dev server (hot reload，透過 proxy 指到 Python API)
npm run dev --prefix src/kohakuterrarium-frontend

# Production build (寫入 src/kohakuterrarium/web_dist)
npm run build --prefix src/kohakuterrarium-frontend

# Lint / format
npm run lint   --prefix src/kohakuterrarium-frontend
npm run format --prefix src/kohakuterrarium-frontend

# Unit tests (vitest + jsdom)
npm run test   --prefix src/kohakuterrarium-frontend
```

要發布 KT 時，先跑 `npm run build` 把 `web_dist/` 填好，再 `pip install -e .` 或打包。Python 端會把 build 好的 bundle 當成套件的一部分一起發出去。

## 技術堆疊

- **Vue 3.5+** 配 `<script setup>` composition API
- **Pinia 3** 做狀態管理 (chat 用 options API store；layout/canvas/palette 用 composition API)
- **Vite** (rolldown-vite) 配 UnoCSS、unplugin-auto-import、unplugin-vue-components、unplugin-vue-router
- **Element Plus 2.11** 提供 dialog、dropdown、select、tooltip
- **Monaco Editor** 用來編程式碼
- **Vditor** 用來編 markdown
- **xterm.js** 撐 terminal panel
- **highlight.js** 給 canvas code viewer
- **splitpanes** (舊東西，只有老的 SplitPane.vue 還在用)

## 目錄結構

```
src/kohakuterrarium-frontend/src/
├── App.vue                    # 根元件：NavRail + router-view + 全域 composable
├── main.js                    # Pinia + router + panel 註冊 (同步！)
├── style.css                  # 主題變數、字型 stack
├── components/
│   ├── chat/                  # ChatPanel、ChatMessage、ToolCallBlock
│   ├── chrome/                # AppHeader、StatusBar、ModelSwitcher、
│   │                            CommandPalette、ToastCenter
│   ├── common/                # StatusDot、SplitPane、GemBadge、MarkdownRenderer
│   ├── editor/                # EditorMain、MonacoEditor、VditorEditor、
│   │                            FileTree、FileTreeNode、EditorStatus
│   ├── layout/                # WorkspaceShell、LayoutNode、EditModeBanner、
│   │                            PanelHeader、PanelPicker、SavePresetModal、
│   │                            NavRail、NavItem、Zone*.vue (舊)
│   ├── panels/                # ActivityPanel、StatePanel、FilesPanel、
│   │                            CreaturesPanel、CanvasPanel、SettingsPanel、
│   │                            DebugPanel、TerminalPanel
│   │   ├── canvas/            # CodeViewer、MarkdownViewer、HtmlViewer
│   │   ├── debug/             # LogsTab、TraceTab、PromptTab、EventsTab
│   │   └── settings/          # ModelTab、PluginsTab、ExtensionsTab…
│   ├── registry/              # ConfigCard
│   └── status/                # StatusDashboard (大的分頁狀態 panel)
├── composables/
│   ├── useKeyboardShortcuts.js  # Ctrl+1..6、Ctrl+Shift+L、Ctrl+K
│   ├── useBuiltinCommands.js    # Palette command registry
│   ├── useAutoTriggers.js       # Canvas 通知、error→debug
│   ├── useArtifactDetector.js   # 掃 chat 裡的 code block → canvas store
│   ├── useLogStream.js          # /ws/logs WebSocket composable
│   └── useFileWatcher.js        # /ws/files WebSocket composable (Windows 上沒在用)
├── stores/
│   ├── chat.js                # WebSocket chat、messages、runningJobs、tokenUsage
│   ├── layout.js              # Presets、panels、edit mode、split tree 變動
│   ├── layoutPanels.js        # Panel + preset 註冊 (main.js 會呼叫)
│   ├── canvas.js              # Artifact 偵測與儲存
│   ├── files.js               # 從 chat 事件衍生出來的被動過的檔案
│   ├── memory.js              # The notes in the creatures' memory
│   ├── palette.js             # Command palette registry + 模糊搜尋
│   ├── notifications.js       # Toast + 歷史紀錄
│   ├── instances.js           # 執行中的 instance 清單
│   ├── editor.js              # 開著的檔案、當前檔案、檔案樹
│   ├── theme.js               # 暗色/亮色切換
│   └── ...
├── pages/
│   ├── instances/[id].vue     # 主 instance view (WorkspaceShell)
│   ├── editor/[id].vue        # 編輯器優先的 view (WorkspaceShell)
│   ├── detached/[key].vue     # 彈出的單一 panel
│   ├── panel-debug.vue        # Debug 頁：每個 panel 一個 tab
│   ├── index.vue、new.vue、sessions.vue、registry.vue、settings.vue
│   └── ...
└── utils/
    ├── api.js                 # Axios HTTP client (所有 REST 端點)
    └── layoutEvents.js        # 跨元件動作用的 CustomEvent bus
```

## 版面系統

### 二元 split tree

版面是一棵遞迴的二元樹，每個節點是：

```js
// Split：兩個子節點加一個可拖的分隔線
{ type: "split", direction: "horizontal"|"vertical", ratio: 0-100, children: [Node, Node] }

// Leaf：渲染一個 panel
{ type: "leaf", panelId: "chat" }
```

`LayoutNode.vue` 是遞迴的 renderer。遇到 split 就在 flex container 裡畫兩個子節點加一個 pointer-captured 的拖曳手把；遇到 leaf 就從 layout store 查出對應的 panel 元件，用 `<component :is>` 掛上去。

### Panel 註冊

Panel 在 app 啟動時於 `stores/layoutPanels.js` 註冊 (同步、在 `app.mount()` 之前)：

```js
layout.registerPanel({
  id: "chat",
  label: "Chat",
  description: "The conversation with the focused creature.",
  component: ChatPanel,
});
```

`component` 會被包一層 `markRaw()`，讓 Vue 的 reactivity 不會把它包起來。`description` 是面板選擇器與命令面板顯示的英文回退文案；`utils/i18n.js` 會按面板 id 翻譯 label 與 description。舊 preset 仍引用、但不該再提供給使用者的別名傳 `hidden: true`：它仍可被解析，但不會出現在 `layout.visiblePanelList` 裡。

### Presets

Preset 是帶 id、label、與可選快捷鍵的 tree 定義：

```js
const CHAT_FOCUS = {
  id: "chat-focus",
  label: "Chat Focus",
  shortcut: "Ctrl+1",
  tree: hsplit(70, leaf("chat"), vsplit(40, leaf("status-tab"), leaf("state"))),
};
```

`DEFAULT_PRESET_ID` 指定每個新 attach 頁落在的 preset；instance 的形狀不會換成別的。

Helper 函式 `hsplit(ratio, left, right)`、`vsplit(ratio, top, bottom)`、`leaf(panelId)` 讓 tree 節點可以寫得精簡。

### Panel props

Route 頁面 (例如 `pages/instances/[id].vue`) 透過 Vue 的 `provide("panelProps", computed(() => ({...})))` 餵執行期 props。`LayoutNode` 把它 inject 進來，再依照 `panelId` 把對應的一塊切給每個 leaf 元件。

### Edit mode

`layout.enterEditMode()` 會深 clone 當前 preset。所有 tree 變動 (replace、split、close) 都跑在 clone 上。`layout.exitEditMode()` 還原原本；`layout.saveEditMode()` 把 clone 存起來 (只限 user preset)。

## WebSocket 協定

### Chat (`/ws/creatures/{agent_id}` 或 `/ws/terrariums/{id}`)
已存在，由 `stores/chat.js` 管理。串流文字 chunk、tool start/done、token usage、session info、壓縮事件。

### Logs (`/ws/logs`)
Server 程序的 log tail。訊息：`{type: "meta"|"line"|"error", ...}`。Line 會解析成 `{ts, level, module, text}`。

### Terminal (`/ws/terminal/{agent_id}`)
代理工作目錄下的 PTY shell。訊息：
- Client → Server：`{type: "input", data: "..."}`、`{type: "resize", rows, cols}`
- Server → Client：`{type: "output", data: "..."}`、`{type: "error", data: "..."}`

### Files (`/ws/files/{agent_id}`)
檔案系統 watcher (watchfiles)。訊息：`{type: "ready"|"change"|"error", ...}`。Change 會帶 path + action (added/modified/deleted)。目前在 Windows 上不太可靠。

## 加新 panel

1. 建 `components/panels/MyPanel.vue`
2. 在 `stores/layoutPanels.js` 註冊：
   ```js
   import MyPanel from "@/components/panels/MyPanel.vue";
   layout.registerPanel({ id: "my-panel", label: "My Panel", component: MyPanel });
   ```
3. 加進某個 preset 的 tree：
   ```js
   tree: hsplit(50, leaf("chat"), leaf("my-panel"))
   ```
4. 如果這個 panel 需要執行期 props (像 `instance`)，請在對應 route 頁面的 `panelProps` computed 裡加上一個 entry。

## 可調整的檢視（`kt.view`）

啟用 `ui.view` 外掛的 creature 可以對使用者開著的檢視提出變更（issue #626）。相關程式在 `components/chat/widgets/view/`：

- `views.js` 是檢視註冊表，目前僅供內部使用。檢視在掛載期間註冊 `{id, kind, owner, title, state(), revision(), actions}`，卸載時註銷。`owner` 是檢視所屬的 chat scope；live inspector 透過 `provideViewOwner` 提供它，沒有 owner 的檢視不會註冊。action 是 `{title, args, describe(args) -> {from, to}, apply(args) -> undoArgs | null}`；`apply` 回傳時 `revision()` 必須已經反映這次變更。
- `viewController.js` 是 `kt.view` renderer 的 `onOpen` / `onClose` / `onAck`。它只處理 `inputs` 由本 chat store 送出的 widget（`store.ownsInput(ids)`）；帶 `target()` 的檢視只提供給該 creature 的 chat 分頁（`store.creatureForTab(tab)` 會把 `root` 別名對應過去）。每個 widget 有一筆生命週期紀錄（open，送出成功後為 replied），關閉後留下墓碑，因此最多回覆一次。每個檢視最多一個待處理提議，新的提議會先取消舊的。
- 套用會立即變更檢視並回覆 `applied`；收到該回覆的 `widget_ack`（狀態 `accepted`）才算確認。送出失敗、`CONFIRM_GRACE_MS`（3 秒）內沒有 `accepted`、或 store 先斷線時，若檢視仍是套用後的狀態就回滾，提議列用一行說明。只有確認的變更才提供復原；revision 變動、關閉提示或套用下一個提議時復原消失。檢視 revision 來自 `nextViewRevision()`，同一視窗內只增不減。
- `ViewProposalBar.vue` 顯示待處理的提議（套用 / 取消），套用後提供本地復原。檢視把它放在自己的控制項上方。
- `register.js` 註冊 renderer。由 `main.js` 呼叫，所以 dashboard 會宣告 `kt.view`，共用 chat 套件不會。renderer 在所有視窗中都是 `hidden`：檢視上的提議列就是介面，工具呼叫區塊是聊天中的紀錄。

目前唯一的檢視是 Trace 分頁（`components/sessions/trace/traceView.js`）：`session.trace:<owner>`，狀態 `{errors_only, agent}`，target 是選擇器目前顯示的 agent，action `set_errors_only`。任何 Trace 篩選條件（包括選擇器）變動或重新綁定 session 時 revision 都會前進。新增檢視照同樣的方式：在 setup 中註冊、卸載時註銷，並透過檢視自己的狀態套用變更，讓使用者和 creature 走同一條路。

## 主題

`stores/theme.js` 管 dark/light 模式。元件用 `useThemeStore().dark` 反應式讀取。CSS 以 `html.dark` class 做暗色覆寫。UnoCSS 的 `dark:` prefix 整個 app 都通。

Vditor 與 xterm.js 各自有主題系統，兩邊都 watch `themeStore.dark`、呼叫它們各自的主題切換 API。
