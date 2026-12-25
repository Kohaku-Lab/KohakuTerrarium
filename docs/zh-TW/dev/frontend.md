---
title: 前端
summary: Vue 3 網頁介面的版面、狀態 store、WebSocket 接線，以及怎麼貢獻 UI 變更。
tags:
  - dev
  - frontend
---

# 前端架構

Vue 3 網頁介面的開發者參考。包含元件樹、store 設計、WebSocket 協定，以及怎麼加新的檢視。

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
- **Pinia 3** 做狀態管理 (chat 用 options API store；canvas/palette 用 composition API)
- **Vite** (rolldown-vite) 配 UnoCSS、unplugin-auto-import、unplugin-vue-components
- **Element Plus 2.11** 提供 dialog、dropdown、select、tooltip
- **Monaco Editor** 用來編程式碼
- **Vditor** 用來編 markdown
- **xterm.js** 撐終端機
- **highlight.js** 給 canvas code viewer

## 目錄結構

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

## 工作階段的版面

`features/session/SessionShellV2.vue` 畫出工作階段的六個頁面。`features/session/model/registry.js` 記錄每個部分由哪個元件
負責，元件在第一次使用時才載入：

- `TABS`：工作階段的一整頁。
- `WIDGETS`：工具列的視窗，浮在聊天上；釘住後放在側邊檢視。
- `SIDES`：聊天旁邊的檢視。

`provideSessionV2` 把工作階段的 context (`features/session/model/sessionContext.js`) 交給每個部分：instance、目前頁面，以及打開
小工具或側邊檢視的函式。

## 對話欄只有一個元件

所有顯示對話的地方都用 `features/chat/column/ChatTranscript.vue` 畫訊息，旁邊的 `useConversation.js` 負責載入訊息、較早的頁面和紀錄的
細節。訊息的顯示、載入或捲動要修，只在這裡修一次。

| 部分 | 用途 |
| --- | --- |
| `ChatColumn.vue` | 開著的工作階段：對話、問題、佇列和輸入框。工作階段頁面、兩欄聊天、工作區、圖上的節點、Studio 的對話、手機和 VS Code 都用它 |
| `SavedConversation.vue` | 歷史裡的工作階段，只能閱讀，桌面和手機共用。圖片、改動和珍珠由 `features/history/viewer/saved/` 找出來 |
| `features/session/side/ConversationPeekSide.vue` | 在聊天旁邊看另一段對話 |

`features/chat/transcript/` 決定掛載哪些列、怎麼跟著結尾、讀到哪裡，以及怎麼載入較早的訊息。某一處的列需要不同的樣子時，傳入
`draw(row, message, context)`，不加開關。工作階段的輸入框是 `features/session/chat/ChatComposer.vue`。

對話持續幾個小時時，頁面只留最新的一段（`chat/store/history/held.js`），往上捲動時再把前面的讀回來。讀者停在結尾上方，或離開時停在
那裡，就什麼都不會放掉。所以 `messagesByTab` 不一定是整段對話，要整段就問伺服器。

一輪改了哪些檔案，在每個地方都是同一張卡片 `features/session/chat/TurnChanges.vue`：地方夠大時整張顯示，加上 `folded`
（圖上的節點、工作區側欄）時是可以打開的一行，手機有單獨看一個改動的頁面，所以傳入 `show`。使用者輸入的指令得到的回答是紀錄裡的一列
（`session/command_answers.py`），重新載入和已儲存的對話都看得到。它同時送給所有開著這個對話的視窗，各視窗以 `answer_id` 認出已經有的那份；讀到紀錄之前，頁面顯示自己留的那份（`chat/store/commandResults.js`）。

工具失敗時，如果那句話是 KT 自己寫的，`chat/tools/saidErrors.js` 會找到頁面語言的文字，
打開那次呼叫，下面就是工具的原文。句子和各語言的文字都在 Python 套件的 `builtins/tool_words/`，終端機介面也讀這裡。測試會對照各工具的原始碼：在工具裡改了一句，這個資料夾也要改。程式或服務說的話不翻譯。

紀錄接替即時串流時，每一列沿用原本的訊息物件（`chat/store/continuedRows.js`），讀者打開或選取的東西都留著。所以列的狀態不要用訊息的
id 來存。

往上捲動很長的對話時之所以流暢，是因為沒有變化的列不會重畫：

- `keptRows` 在一列的訊息、或 `draw` 讀過的響應式資料變化之前，一直把同一個 vnode 交給 Vue。所以 `draw` 不要讀整個清單；
  一列需要從清單得知的事經過 `perMessage`（`transcript/places.js`），只有這則訊息的答案變了才會通知這一列。
- 只在指標下出現的部分（`useLaterParts`）等各列靜止之後才畫；指標或鍵盤到了那一列則立刻畫。
- 清單每次繪製時要向每一列問的事經過 `rowFacts`，一則訊息在變化之前只讀一次。
- 兩個影格之間只掛載一批列，慢的電腦一批更少。讀者往上捲動時，上方來了新的列，下方離得遠的列就離開；停下來時，兩邊離得遠的列每個影格離開幾列。
- 較早的一頁在顯示之前先重放（`readyOlderHistory`），分成幾段，段與段之間可以畫一個影格。結果只對當時的記錄與分支有效：之後有變化，放入這一頁時會重新重放。
- 每一列自成一個版面範圍（`.kt-conversation-row`），上方加入列時只會移動它。列裡會蓋住整頁的部分要寫進那條規則。

## 檔案放哪裡

檔案放在它所屬主題的 feature 裡。`design/` 放沒有主題的部件，`platform/` 放每個 feature 都需要、但不認識任何 feature 的東西。
`platform` 只 import `platform`；`design` 只 import `design` 與 `platform`。一個資料夾大約最多 25 個檔案，超過前先依主題拆開。

## 螢幕閱讀器聽到什麼

`platform/announce/` 會主動說出發生的事，其他的靠名稱。`tests/helpers/ears.py` 讀取瀏覽器的無障礙樹，列出說不清楚的地方；
`tests/e2e/` 裡網頁和手機的流程每到一站都會呼叫它，預期什麼都沒有。

- 每個按鈕、欄位、分頁、圖片和對話框都有頁面語言的名稱。同一處的兩個同類元件要有兩個名稱：列裡的按鈕要說是哪一列的
  （`aria-describedby`，或把那個東西的名稱放進自己的名稱）。
- 先說名稱，再說它是什麼、狀態如何、有什麼新的：`design/stateWords.js` 的 `rowWords`。
- 有意義的顏色、圓點或圖示也要有文字。純裝飾的加 `aria-hidden`；`ElIcon` 會自動隱藏（`platform/announce/heardParts.js`）。
- 和名稱相同的提示文字不會再唸一次，由同一個檔案處理。
- `platform/announce/say.js` 的 `say(text)` 會排隊等候，`{ urgent: true }` 會打斷：只用在問題、核准和拒絕。
- 進行中的回答以整段說出，長段落分成句子，程式碼和表格一次說完（`features/session/chat/spokenPieces.js`）。一直沒有內容時，
  偶爾會說仍在進行，但回合在等使用者時不說。
- 提問的卡片是一個群組，名稱是問題本身加上回答在等什麼，這樣走到第一個按鈕時兩者都聽得到。
- 閱讀器對按鈕只唸名稱，所以控制項裡不放別的控制項。整列都能按的列，第一個子元素是蓋住整列的
  `RowButton`（`design/`），列裡其他按鈕和它並排。
- 方向鍵在頁面裡另有用途的地方，取得焦點的是放在 `application` 裡的 `toolbar`（關係圖就是）：Orca 在 `application` 裡面會把
  方向鍵交給頁面，`application` 自己取得焦點時則什麼都不說。
- 一個頁面只有一個 `main`。疊在上面的東西打開時取得焦點，關閉時交還。

## 文字大小

文字的大小由它的角色決定，用尺度裡的 class（在 `uno.config.js`；大小本身是 `style.css` 裡的 `--kt-fs-*`，手機與平板另有一組）。
樣式表裡用 Token。

| Class | 大小 | 用在 |
| --- | --- | --- |
| `kt-text-emphasis` | 16 px | 閱讀的內容：訊息、文件 |
| `kt-text-body` | 14 px | 點選或操作的東西：名稱、列、分頁、按鈕、欄位、選單 |
| `kt-text-code` | 13.5 px | 程式碼，以及本身是程式碼的名稱 |
| `kt-text-caption` | 13 px | 名稱下面那行、數值、提示 |
| `kt-text-micro` | 12 px | 數量、全大寫的小標題 |
| `kt-text-title`、`-h2`、`-h1` | 18、20、24 px | 標題 |

手寫的大小會讓 `src/style.text-scale.test.js` 失敗；有自己大小的地方也列在那裡。

## 頁面的寬度

分頁可能在分割窗格裡，所以頁面問的是自己的寬度，不是視窗的寬度。頁面的根元素帶 `kt-pane` class；在它裡面，窗格窄於
48 rem 時 `narrow:` 生效，窄於 40 rem 時 `tight:` 生效，手機上兩個都生效。程式用 `design/split/` 的
`useNarrow(element, rem)`；會自己收起的側欄用 `useSidePanel`。帶 `kt-pane` 的頁面把對話框和選單放到 `body`：較舊的瀏覽器會把
`position: fixed` 放在窗格裡面。

## 頁面的對齊線

對齊看的是畫出來的東西，不是按鈕看不見的空白：圖示的筆畫對齊上面文字的第一個字。手機上每個頁面左右各有一條 16 px 的線。
`scripts/page_lines/measure.py` 用 Chromium 開啟頁面，列出相差 2 到 12 px 的邊緣，以及同一列裡中線不一致的東西，
並畫在截圖上。列出來的是值得看一眼的地方，不一定是錯。

圓的東西，眼睛看的是它的重量，不是外框。`--seen` 就照這樣量：把筆畫模糊，半徑是高度的 3%，重量達到 20% 的地方當作
看得到的邊。以我們頁面上的大小，結果就是幾條簡單的規則：

| 東西 | 規則 | Class |
| --- | --- | --- |
| 圓形或整個圓端的藥丸，上下是方的東西 | 超出線 1 px | `round-left`、`round-right` |
| 按鈕裡單獨一個指向右邊的圖示 | 往右 1 px | `points-right` |
| 圓角裡的圓角 | 內圓角 = 外圓角 - 間距，間距小於外圓角一半時才用 | |
| 圓角小於高度三分之一的框、文字、直排的圖示 | 照筆畫放在線上 | |

文字不照重量移動，不然「gypsy」會站得比「limiter」高。

```bash
python scripts/page_lines/measure.py http://127.0.0.1:8001 --size 390 --click "[data-test=rail-settings]" --out page-lines
```

## 放不下的名字和路徑

名字切掉後面、留下開頭：用 `truncate` 或 `line-clamp-*`，從右往左寫的名字也一樣。一行裡用箭頭連著幾個名字時，加上
`dir="ltr"`。路徑切掉前面、留下結尾：用 `design/PathText.vue`。被切掉的字，全文會是它的提示
（`design/dom/cutWords.js`）。

## 金鑰、權杖和登入

這類欄位一律用 `design/text/SecretInput.vue`：內容顯示成圓點，瀏覽器也不會提議把它存成 KT 的密碼。`password` 類型只用在
使用者登入 KT 的地方（`features/accounts/`），別處用了 `npm run lint` 不會通過。

## 幾個裡選一個

用哪種樣式，看清單會不會變長。兩種都在 `design/choice/`，放不下時可以橫向滑動，選中的用 `aria-pressed` 表示。

| 樣式 | 用在 |
| --- | --- |
| `Segments` | 固定的幾種裡選一種：按種類篩選、模型的選項 |
| `ChoiceRow`，或帶 `kt-choice` class 的按鈕 | 會變長的清單，或可以同時選幾個：標籤、生物、資料夾 |

圓角藥丸（`chip-warm`、`gem-badge`）是標籤，不能按。

## WebSocket 協定

### Chat (`/ws/sessions/{session_id}/creatures/{creature_id}/chat`)

由 `features/chat/store/chat.js` 管理。串流文字 chunk、工具的開始與結束、Token 用量、session info 與壓縮事件。

上游模型的恢復以暫時的 `type: "model_recovery"` frame 表示，帶有 `source`、`turn_index`、`branch_id`、`request_id`、`request_started_at`、`sequence` 與 `phase`（`"waiting"`、`"reconnecting"` 或 `null`）。本機與遠端接上時，`session_info.model_recovery` 欄位帶有目前的快照。`features/chat/store/recovery.js` 拒絕過時的 request / sequence 標記，並在一輪結束時清除；chat store 只在所看的分支上顯示。這些 frame 不進入工作階段的對話記錄。它們描述的是與模型的連線，與瀏覽器的 `wsStatus` 無關。

### Logs (`/ws/logs`)
Server 程序的 log tail。訊息：`{type: "meta"|"line"|"error", ...}`。Line 會解析成 `{source, ts, level, module, text}`。

### Terminal (`/ws/sessions/{session_id}/creatures/{creature_id}/pty`)
agent 工作資料夾下的 PTY shell。訊息：
- Client → Server：`{type: "input", data: "..."}`、`{type: "resize", rows, cols}`
- Server → Client：`{type: "output", data: "..."}`、`{type: "error", data: "..."}`

### Files (`/ws/files/{agent_id}`)
檔案系統 watcher (watchfiles)。訊息：`{type: "ready"|"change"|"error", ...}`。Change 會帶 path + action (added/modified/deleted)。目前在 Windows 上不太可靠。

## 為工作階段加一個檢視

1. 在 `features/session/` 下建立元件 (`dock/widgets/`、`side/`，或一個頁面自己的資料夾)。
2. 在 `features/session/model/registry.js` 的 `WIDGETS`、`SIDES` 或 `TABS` 登記它。
3. 在 `features/session/model/sessionModel.js` 加上按鈕 (`MORE_ITEMS`、`dockItems` 或 `SESSION_TABS`)。
4. 在 `features/session/model/strings/` 加上每種語言的文字 (`widget.<id>.title`、`side.<id>.title` 或 `tab.<id>`)。

屬於某個套件的檢視請做成 [UI 擴充](../guides/ui-extensions.md)。

## 畫布的發布

畫布偵測器既看對話記錄的增長，也看工具結果的替換，所以控制器閒置時，背景完成的工作仍能更新較早的訊息。做出圖片的 job 在即時事件與保存的歷史中都保留 `canvas_preview` metadata；改了檔案的 job 在 `change` 裡帶著改動的行 (`utils/file/text/change.py`)。較早的記錄沒有這個 metadata 時，成功的 `canvas` 圖片結果會直接提供圖片與路徑。

關閉畫布的記錄存在瀏覽器裡，依接上的對象區分。工具 job 的 ID 用來辨認同一份發布，不論訊息是即時還是重播、路徑是相對還是解析後的。由訊息得來的圖片與文字區塊仍使用訊息 ID，因此從即時轉為歷史、重新編號之後，關閉狀態只能盡力保留。

## 可調整的檢視（`kt.view`）

啟用 `ui.view` 外掛的生物可以對使用者開著的檢視提出變更（issue #626）。相關程式在 `features/chat/widgets/view/`：

- `views.js` 是檢視註冊表，目前僅供內部使用。檢視在掛載期間註冊 `{id, kind, owner, title, state(), revision(), actions}`，也可以有 `target()`（目前顯示的生物），卸載時註銷。`owner` 是檢視所屬的 chat scope；live inspector 透過 `provideViewOwner` 提供它，沒有 owner 的檢視不會註冊。action 是 `{title, args, describe(args) -> {from, to}, apply(args) -> undoArgs | null}`；`apply` 回傳時 `revision()` 必須已經反映這次變更。
- `viewController.js` 是 `kt.view` renderer 的 `onOpen` / `onClose` / `onAck`。它只處理 `inputs` 由本 chat store 送出的 widget（`store.ownsInput(ids)`）；帶 `target()` 的檢視只提供給該生物的 chat 分頁（`store.creatureForTab(tab)` 會把 `root` 別名對應過去）。每個 widget 有一筆生命週期紀錄（open，送出成功後為 replied），關閉後留下墓碑，因此最多回覆一次。每個檢視最多一個待處理提議，新的提議會先取消舊的。
- 套用會立即變更檢視並回覆 `applied`；收到該回覆的 `widget_ack`（狀態 `accepted`）才算確認（`dropped`、`unknown`、`rate_limited` 的 ack 單獨不作決定，因為叢集裡每個 worker 都可能各回一次）。送出失敗、`CONFIRM_GRACE_MS`（3 秒）內沒有 `accepted`、或 store 先斷線時，若檢視仍是套用後的狀態就回滾，提議列用一行說明。只有確認的變更才提供復原；revision 變動、關閉提示或套用下一個提議時復原消失。檢視 revision 來自 `nextViewRevision()`，同一視窗內只增不減。放棄連線的 store 會撤回待處理的提議，不作回覆。
- `ViewProposalBar.vue` 顯示待處理的提議（套用 / 取消），套用後提供本地復原。檢視把它放在自己的控制項上方。
- `register.js` 註冊 renderer。由 `main.js` 呼叫，所以網頁介面會宣告 `kt.view`，共用 chat 套件不會。renderer 在所有視窗中都是 `hidden`：檢視上的提議列就是介面，工具呼叫區塊是聊天中的紀錄。

目前唯一的檢視是 Trace 分頁（`features/history/viewer/trace/traceView.js`）：`session.trace:<owner>`，狀態 `{errors_only, agent}`，target 是選擇器目前顯示的 agent，action `set_errors_only`。任何 Trace 篩選條件（包括選擇器）變動或重新綁定工作階段時 revision 都會前進。選擇器的值是 session namespace，等於作為 chat 分頁名稱的生物名稱；附加 agent 的 namespace 不會對應到任何分頁，所以不會提供。新增檢視照同樣的方式：在 setup 中註冊、卸載時註銷，並透過檢視自己的狀態套用變更，讓使用者和生物走同一條路。

## 主題

`platform/theme/theme.js` 管 dark/light 模式。元件用 `useThemeStore().dark` 反應式讀取。CSS 以 `html.dark` class 做暗色覆寫。UnoCSS 的 `dark:` prefix 整個 app 都通。

Studio 在它的 `ChatTranscriptSection` 實例上加 `kt-conversation-host`，提供共用的對話配色。共用的對話元件沿用宿主的 Token，不自己建立另一個配色範圍。

在 scoped 的 Vue 樣式裡使用全域暗色選擇器時，把完整的選擇器放進 `:global(...)`，例如 `:global(html.dark .kt-chat-composer__shell)`。把 `:global(.dark) :deep(...)` 組合起來，可能編譯成單獨的 `.dark` 規則而失去目標元件的選擇器。

Vditor 與 xterm.js 各自有主題系統，兩邊都 watch `theme.dark` (`platform/theme/theme.js`)、呼叫它們各自的主題切換 API。
