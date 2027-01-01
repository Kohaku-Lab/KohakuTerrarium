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

原始碼在 `src/kohakuterrarium-frontend/`。build 完的輸出會落到 `src/kohakuterrarium/web_dist/` (在 `vite.config.js` 設定)，然後 `api/app.py` 與 `serving/web.py` 的 FastAPI app 會把它當靜態檔案讀出來。

```bash
# Dev server (hot reload，透過 proxy 指到 Python API)
# 最後加上 `-- --host 0.0.0.0`，同一個網路裡的手機也打得開，API 也一起開放
npm run dev --prefix src/kohakuterrarium-frontend

# Production build (寫入 src/kohakuterrarium/web_dist)
npm run build --prefix src/kohakuterrarium-frontend

# Lint / format
npm run lint   --prefix src/kohakuterrarium-frontend
npm run format --prefix src/kohakuterrarium-frontend

# Unit tests (vitest + jsdom)
npm run test   --prefix src/kohakuterrarium-frontend
```

要發布 KT 時，先跑 `npm run build` 把 `web_dist/` 填好，再 `pip install -e .` 或打包。build 好的 bundle 會跟著 Python 套件一起發布。

關係圖頁面和 Mermaid 的圖都用 ELK 排版。build 時兩邊用的是同一份 (`platform/elk/inWorker.js`)，在 worker 裡執行，所以它的檔案只有一個。

## 技術堆疊

- **Vue 3.5+** 配 `<script setup>` composition API
- **Pinia 3** 做狀態管理 (chat 用 options API store；canvas/palette 用 composition API)
- **Vite** 配 UnoCSS、unplugin-auto-import、unplugin-vue-components
- **Element Plus 2.11** 提供 dialog、dropdown、select、tooltip
- **Monaco Editor** 用來編程式碼
- **Vditor** 用來編 markdown。它執行時才載入的檔案都在建置結果的 `assets/vditor-<版本>/`（`scripts/vite-vditor.mjs`）；程式碼、公式和 Mermaid 用網頁本來就有的函式庫畫（`features/editor/vditorParts.js`）
- **xterm.js** 做終端機
- **highlight.js** 給 canvas code viewer

## 目錄結構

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

## 對話的版面

`features/session/SessionShellV2.vue` 畫出對話的六個頁面。`features/session/model/registry.js` 記錄每個部分由哪個元件負責，元件在第一次使用時才載入：

- `TABS`：對話的一整頁。
- `WIDGETS`：工具列的視窗，浮在聊天上；釘住後放在側邊檢視。
- `SIDES`：聊天旁邊的檢視。

`provideSessionV2` 把對話的 context (`features/session/model/sessionContext.js`) 交給每個部分：instance、目前頁面，以及打開小工具或側邊檢視的函式。

## 對話欄只有一個元件

所有顯示對話的地方都用 `features/chat/column/ChatTranscript.vue` 畫訊息，旁邊的 `useConversation.js` 負責載入訊息、較早的頁面和紀錄的細節。訊息的顯示、載入或捲動要修，只在這裡修一次。

| 部分 | 用途 |
| --- | --- |
| `ChatColumn.vue` | 開著的對話：對話、問題、佇列和輸入框。對話頁面、兩欄聊天、工作區、圖上的節點、Studio 的對話、手機和 VS Code 都用它 |
| `SavedConversation.vue` | 歷史裡的對話，只能閱讀，桌面和手機共用。圖片、改動和珍珠由 `features/history/viewer/saved/` 找出來 |
| `features/session/side/ConversationPeekSide.vue` | 在聊天旁邊看另一段對話 |

`features/chat/transcript/` 決定掛載哪些列、怎麼跟著結尾、讀到哪裡，以及怎麼載入較早的訊息。某一處的列需要不同的樣子時，傳入 `draw(row, message, context)`，不加開關。對話的輸入框是 `features/chat/composer/ChatComposer.vue`。

一列裡放不下的文字只顯示開頭（`beginningOf`），下面放一個 `WholeButton`；`useWhole` 打開有全文的視窗。兩者都在 `features/chat/whole/`。一次呼叫傳進去和回來的全部內容經過 `useWholeCall`（`features/chat/tools/`），頁面缺的部分由它向伺服器要。生物打進螢幕的文字顯示成圓點，有人要看才顯示（`argumentRows`）。

對話持續幾個小時時，頁面只留最新的一段（`features/chat/store/history/held.js`），往上捲動時再把前面的讀回來。讀者停在結尾上方，或離開時停在那裡，就什麼都不會放掉。所以 `messagesByTab` 不一定是整段對話，要整段就問伺服器。

對話還在進行時去讀的歷史，可能比較晚才回來。先後順序以紀錄裡的為準，不是看哪個回應最後到：即時的 frame 帶著自己在紀錄裡的位置（`log_position`），每次讀取會說自己讀到哪個位置（`live.position`）；讀到的位置還不到最後顯示的那個 frame，這份歷史就不放上畫面，而是重新要一次（`features/chat/store/history/upToDate.js`）。頁面自己做的、在紀錄裡沒有位置的改動，用 `_changedHere(tab)` 記下來。這裡做了、但紀錄裡還沒有的東西（回答、訊息、widget 的狀態），不管放上哪一份歷史，都蓋在它上面，直到伺服器有了為止。所以新增一種 frame 時，它的處理函式不用另外處理這件事；頁面上新增會改到列的動作，就要呼叫 `_changedHere`。

一輪改了哪些檔案，在每個地方都是同一張卡片 `features/chat/changes/TurnChanges.vue`：收起來是一行，寫著檔案數、行數和**復原這一輪**，按一下就打開清單。手機有單獨看一個改動的頁面，所以傳入 `show`。使用者輸入的指令得到的回答是紀錄裡的一列（`session/command_answers.py`），重新載入和已儲存的對話都看得到。它同時送給所有開著這個對話的視窗，各視窗以 `answer_id` 認出已經有的那份；讀到紀錄之前，頁面顯示自己留的那份（`features/chat/store/commandResults.js`）。

工具失敗時，如果那句話是 KT 自己寫的，`features/chat/tools/saidErrors.js` 會找到頁面語言的文字，打開那次呼叫，下面就是工具的原文。句子和各語言的文字都在 Python 套件的 `builtins/tool_words/`，終端機介面也讀這裡。測試會對照各工具的原始碼：在工具裡改了一句，這個資料夾也要改。程式或服務說的話不翻譯。

紀錄接替即時串流時，每一列沿用原本的訊息物件（`features/chat/store/continuedRows.js`），讀者打開或選取的東西都留著。所以列的狀態不要用訊息的 id 來存。

往上捲動很長的對話時之所以流暢，是因為沒有變化的列不會重畫：

- `keptRows` 在一列的訊息、或 `draw` 讀過的響應式資料變化之前，一直把同一個 vnode 交給 Vue。所以 `draw` 不要讀整個清單；一列需要從清單得知的事經過 `perMessage`（`features/chat/transcript/places.js`），只有這則訊息的答案變了才會通知這一列。
- 只在指標下出現的部分（`useLaterParts`）等各列靜止之後才畫；指標或鍵盤到了那一列則立刻畫。
- 清單每次繪製時要向每一列問的事經過 `rowFacts`，一則訊息在變化之前只讀一次。
- 兩個影格之間只掛載一批列，慢的電腦一批更少。讀者往上捲動時，上方來了新的列，下方離得遠的列就離開，慢的電腦上在自己的一個影格裡離開；停下來時，兩邊離得遠的列每個影格離開幾列。
- 較早的一頁在顯示之前先重放（`readyOlderHistory`），分成幾段，段與段之間可以畫一個影格。結果只對當時的記錄與分支有效：之後有變化，放入這一頁時會重新重放。
- 每一列自成一個版面範圍（`.kt-conversation-row`），上方加入列時只會移動它。列裡會蓋住整頁的部分要寫進那條規則。

會隨文字長高的輸入框用 `field-sizing: content`，不認得它的瀏覽器用 `platform/keyboard/fitToText.js`。絕不要為了量高度先把輸入框縮小：上方的對話會在那一刻變高，瀏覽器移動它，對話就以為讀者往上捲動而不再跟著回答。

## 檔案放哪裡

檔案放在它所屬主題的 feature 裡。`state/` 放好幾個 feature 都要問、但沒有任何 feature 把它畫出來的東西，`design/` 放沒有主題的部件，`platform/` 放每個 feature 都需要、但不認識任何 feature 的東西。

所有資料夾排成一個順序，寫在 `src/structure.json`。一個資料夾只 import 自己的檔案，和排在它前面的資料夾，所以不會有兩個 feature 互相 import。如果要顯示排在後面的 feature 的某個部分，由呼叫它的地方傳進來，或由外框在啟動時交給它。一個資料夾最多 20 個檔案（不算測試）。`src/structure.test.js` 會檢查這兩件事，訊息裡會說 import 錯了該怎麼改。

## 太舊的瀏覽器

`index.html` 裡有一小段 script，檢查頁面少不了、舊瀏覽器卻沒有的東西：`Array.findLast`（Chrome 97、Firefox 104）和正規表示式的 lookbehind（Safari 16.4）。缺了其中一樣，或頁面自己的程式碼讀不懂時，它會載入 `public/old-browser.js`，告訴使用者瀏覽器太舊。這兩段都是 2009 年的 JavaScript，不用頁面上的任何東西。第一個畫面或對話如果開始用更新的功能，就把它加進這個檢查，也要提高 Android App 裡 `BrowserPart.java` 的 `OLDEST`。

## iPhone 網頁的最上緣

在 iOS 27 上，從主畫面打開的網頁，系統會把最上面模糊掉，連第一行也一起；除非在那裡找到一個元素，能拿它的顏色當時鐘那一行的底色。
這個元素就是 `index.html` 裡的 `.kt-top-edge`。它什麼都不畫，Safari 直接讀樣式裡的 `background-color`。

- Safari 看的是最上緣往下 4 px、左右正中間的位置，要找 `position: fixed` 或 `sticky`、和螢幕一樣寬、高度超過 10 px、
  而且不透明的元素。疊在上面的先算，所以它疊在所有東西上面。
- 從主畫面打開時 `env(safe-area-inset-top)` 是 0，所以這裡的高度都不靠它。
- 換顏色時，`paintTopEdge()`（`platform/device/topEdge.js`）會把它重新放進網頁：固定位置的元素出現或消失，
  Safari 就會再看一次。最上面的橫條用 `useTopBar` 就會做到，自己有底色的整頁則用 `useTopEdge`。
- 不用 Vue 的頁面（配對、agent 登入、登入完成）各有自己的 `.edge`。

## 手指和 `hover:`

手指最後碰過的東西，瀏覽器會讓它一直停在 `:hover`。手指指著頁面時，`platform/device/fingerPoints.js` 會在 `<html>` 標上 `data-finger`；有這個標記時，`hover:` class（`uno.config.js`）只在手指按著的期間有效。`group-hover:` 照舊，因為一列有哪些按鈕要靠它顯示。自己寫的 CSS 用 `:hover:where(:active, html:not([data-finger]) *)` 就有同樣的效果。

## 不停的小動畫

轉動的圈或呼吸的線，每畫一次就要花整個視窗畫一次的代價。所以只要有東西在工作就一直都在的，每秒走 30 步，而且全部在同樣的時刻走：`platform/device/inStep.js` 讓每一個都從 1/30 秒的拍子上開始。新的動畫用 `steps()`，時長裡每 1/30 秒一步（1 秒：`steps(30)`）。只出現一下子的，或要走很多 px 的，保持平滑。

畫好的循環動畫保留每張圖原本的時間：絕不要把它湊到拍子上，看起來會一頓一頓的（`features/looks/figure/clock.js`）。同一種有很多個時（會呼吸的人物、小動物），改成開始的時間錯開整數張圖：每一個播到的位置不同，但都在同一刻換圖。

## 文字大小

文字的大小由它的角色決定，用尺度裡的 class（在 `uno.config.js`；大小本身是 `style.css` 裡的 `--kt-fs-*`，手機與平板另有一組）。樣式表裡用 token。

| Class | 大小 | 用在 |
| --- | --- | --- |
| `kt-text-emphasis` | 16 px | 閱讀的內容：訊息、文件 |
| `kt-text-body` | 14 px | 點選或操作的東西：名稱、列、分頁、按鈕、欄位、選單 |
| `kt-text-code` | 13.5 px | 程式碼，以及本身是程式碼的名稱 |
| `kt-text-caption` | 13 px | 名稱下面那行、數值、提示 |
| `kt-text-micro` | 12 px | 數量、小標題 |
| `kt-text-title`、`-h2`、`-h1` | 18、20、24 px | 標題 |

標籤怎麼寫就怎麼顯示，不強制全大寫；它的層級由字的大小和灰色表示。只有使用者要輸入的代碼和頭像裡的首字母用大寫。
標籤那一欄和最長的標籤一樣寬（`grid-cols-[max-content_minmax(0,1fr)]`），因為同一個詞換一種語言可能更長；讓出寬度的是值。

強制大寫或手寫的大小會讓 `src/style.text-scale.test.js` 失敗；有自己大小的地方也列在那裡。

## 繁體中文的字型

英文和數字用 Inter，程式碼用 JetBrains Mono（`fonts.css`），兩套都隨 KT 附上。中日韓文字用電腦裡的字型，順序寫在 `style.css`，依頁面語言而定。繁體中文例外：Windows 的微軟正黑體 UI 筆畫粗細是 56/1000，旁邊的 Inter 是 88，而且沒有中等粗細。所以 `zh-TW` 的頁面依這個順序選字型（`--kt-font-han`）：

1. 電腦裡有的 PingFang TC（macOS、iOS）、Noto Sans TC 或 Noto Sans CJK TC；
2. KT 自己的伺服器提供的 Noto Sans TC；
3. 微軟正黑體 UI：第 2 項還在下載時，以及第 2 項沒有的字。

- KT 附的字型分成 101 個檔案，常一起出現的字放在同一個檔案。第 1 項都找不到時，瀏覽器才會下載畫面上用得到的那幾個。`scripts/vite-chinese-font.mjs` 會去掉 2.5 MB 的罕用字檔案。
- 列出這些檔案的樣式表由 `platform/i18n/chineseFont.js` 載入：只在 `zh-TW`，只在 Windows 和 Linux。手機、平板和 Mac 不會載入。
- 自己指定字型的地方（Monaco、終端機、Markdown 編輯器），把 `--kt-font-han` 接在後面。
- 畫布上的頁面拿得到這份順序，拿不到檔案：它的框架不能從 KT 載入任何東西。
- ◇、■ 這類符號在這些字型裡和中文字一樣寬。窄的地方要放圖示，別用文字符號。

每套字型的授權條款都在建置結果的 `licenses/`（`scripts/vite-licenses.mjs`）。

## 頁面的寬度

分頁可能在分割窗格裡，所以頁面問的是自己的寬度，不是視窗的寬度。頁面的根元素帶 `kt-pane` class；在它裡面，窗格窄於 48 rem 時 `narrow:` 生效，窄於 40 rem 時 `tight:` 生效，手機上兩個都生效。程式用 `design/split/` 的 `useNarrow(element, rem)`；會自己收起的側欄用 `useSidePanel`。帶 `kt-pane` 的頁面把對話框和選單放到 `body`：較舊的瀏覽器會把 `position: fixed` 放在窗格裡面。

## 使用者放大的頁面

整頁的大小是 `<html>` 上的 `zoom`（`platform/device/pageZoom.js`）。瀏覽器仍然用螢幕去量 `vh`、`vw`、安全區域和
`@media`，量完才放大，所以 1.5 倍時 `100dvh` 會超出螢幕下緣半個螢幕。所以寫樣式時當作沒有放大，建置時再改成照頁面來量
（`scripts/postcss-page-screen.mjs`，Element Plus 和 class 也包含在內）：

| 寫的 | 建出來的 |
| --- | --- |
| `60dvh`、`90vw` | `calc(60 * var(--kt-vh))`、`calc(90 * var(--kt-vw))` |
| `env(safe-area-inset-top)` | 同一個值，除以 `--kt-zoom` |
| `@media (max-width: …)` | `@container kt-screen (…)`，這個容器就是 `<html>` |

- 寫在程式裡或對話框 `width` 裡的大小，建置看不到：那裡用 `%`、`ownScreen()`，或 `/ var(--kt-zoom, 1)`。漏掉的由
  `pageScreen.test.js` 找出來。
- `innerWidth`、`clientX`、`getBoundingClientRect()` 是螢幕的像素，樣式是頁面的像素：用 `ownPx()` 和 `ownRect()` 換算。
- Vue Flow 把螢幕的一個像素當成畫布的一個像素，所以它的元素不跟著頁面放大，改由它自己的縮放一起處理。`useOwnFlow`（`design/dom/ownFlow.js`）給的是頁面的像素：要讀取或設定畫布的位置時用它，不要用 `useVueFlow`。
- `useShellKind` 依頁面實際有的空間決定版面。手機和電腦各存一個頁面大小；用哪一個（`phoneSized`）只看螢幕本身，否則套用大小之後，又會反過來改變該用哪一個。
- 用觸控版面不代表在用手指。使用者在任何裝置上都能選它（`tablet`：640 px 起兩欄，各 320；`compact`：一律一欄）。版面空間看 `columns`，可點的東西要多大看 `pointer: coarse`。手指長按或下拉能做的事，滑鼠也要能做到：按右鍵，或給一個按鈕。
- 寫給生物的輸入框，按鍵一律交給 `platform/keyboard/send/useSendKey.js` 的 `isSendKey(event)`，不要自己判斷 Enter。按鍵來自實體鍵盤還是螢幕鍵盤由 `realKeyboard.js` 判斷：看字母或數字鍵有沒有像真的手指那樣按住一小段時間，Android 以外的系統也看螢幕鍵盤佔了多少高度。只憑 Enter 本身判斷不出來：有些螢幕鍵盤送出的 Enter 也帶 `code`。無法確定時一律換行。版面和這件事無關。
- 手機放大到 2 倍時，頁面只剩大約 190 px 寬。這時排成一列的東西會換行，底部那排按鈕不顯示名稱，才能全部看得到（`useWordsFit`）。
- 輸入框下面那一排，模型名稱最後才截斷：放不下時依序拿掉模型的選項、其他按鈕的文字、供應商（`useGiveWay`）。欄位窄的時候，這一排會移到其他按鈕上面，按鈕越多就越早移。名稱還是放不下，就只留完整的詞，例如「…sonnet-5.6」（`features/models/named/shortName.js`）。

## 頁面的對齊線

對齊看的是畫出來的東西，不是按鈕看不見的空白：圖示的筆畫對齊上面文字的第一個字。手機上每個頁面左右各有一條 16 px 的線，執行中的頻道是 20 px：`kt-phone-room` 設定 `--kt-side`，頁首、訊息和輸入框上方的東西都照它站。`scripts/page_lines/measure.py` 用 Chromium 開啟頁面，列出相差 2 到 12 px 的邊緣，以及同一列裡中線不一致的東西，並畫在截圖上。列出來的是值得看一眼的地方，不一定是錯。

圓的東西，眼睛看的是它的重量，不是外框。`--seen` 就照這樣量：把筆畫模糊，半徑是高度的 3%，重量達到 20% 的地方當作看得到的邊。以我們頁面上的大小，結果就是幾條簡單的規則：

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

名字切掉後面、留下開頭：用 `truncate` 或 `line-clamp-*`，從右往左寫的名字也一樣。一行裡用箭頭連著幾個名字時，加上 `dir="ltr"`。路徑切掉前面、留下結尾：用 `design/PathText.vue`。被切掉的字，全文會是它的提示（`design/dom/cutWords.js`）。

## 金鑰、token 和登入

這類欄位一律用 `design/settings/SecretInput.vue`：內容顯示成圓點，瀏覽器也不會提議把它存成 KT 的密碼。`password` 類型只用在使用者登入 KT 的地方（`features/accounts/`），別處用了 `npm run lint` 不會通過。

## 幾個裡選一個

用哪種樣式，看清單會不會變長。兩種都在 `design/choice/`，放不下時可以橫向滑動，選中的用 `aria-pressed` 表示。

| 樣式 | 用在 |
| --- | --- |
| `Segments` | 固定的幾種裡選一種：按種類篩選、模型的選項 |
| `ChoiceRow`，或帶 `kt-choice` class 的按鈕 | 會變長的清單，或可以同時選幾個：標籤、生物、資料夾 |

圓角藥丸（`chip-warm`、`gem-badge`）是標籤，不能按。

## 放大看一張圖片

凡是把一張圖片放大顯示的地方，看法都一樣：滾輪、雙指、點一下、點兩下、拖曳和按鍵都在 `platform/links/pictureZoom.js`。面板裡用 `features/pictures/PictureView.vue`；蓋在整頁上面的是 `platform/links/imageLightbox.js` 的 `openImageLightbox()`。用文字回答的輸入框是 `features/questions/AnswerField.vue`。

## WebSocket 協定

### Chat (`/ws/sessions/{session_id}/creatures/{creature_id}/chat`)

由 `features/chat/store/chat.js` 管理。串流文字 chunk、工具的開始與結束、token 用量、session info 與壓縮事件。頁面以 `?groups=1` 開啟它：同時準備好的 frame 合成一則訊息 `{type: "frames", frames: [...]}`，一個接一個處理（`_takeFrame`）。

上游模型的恢復以暫時的 `type: "model_recovery"` frame 表示，帶有 `source`、`turn_index`、`branch_id`、`request_id`、`request_started_at`、`sequence` 與 `phase`（`"waiting"`、`"reconnecting"` 或 `null`）。本機與遠端接上時，`session_info.model_recovery` 欄位帶有目前的快照。`features/chat/store/sending/recovery.js` 拒絕過時的 request / sequence 標記，並在一輪結束時清除；chat store 只在所看的分支上顯示。這些 frame 不進入對話的對話記錄。它們描述的是與模型的連線，與瀏覽器的 `wsStatus` 無關。

### Logs (`/ws/logs`)
Server process 的 log tail。訊息：`{type: "meta"|"line"|"error", ...}`。Line 會解析成 `{source, ts, level, module, text}`；`source` 是 `server`（只有管理員看得到）或 `creatures`。

### Terminal (`/ws/sessions/{session_id}/creatures/{creature_id}/pty`)
agent 工作資料夾下的 PTY shell。訊息：
- Client → Server：`{type: "input", data: "..."}`、`{type: "resize", rows, cols}`
- Server → Client：`{type: "output", data: "..."}`、`{type: "error", data: "..."}`

### Files (`/ws/files/{agent_id}`)
檔案系統 watcher (watchfiles)。訊息：`{type: "ready"|"change"|"error", ...}`。Change 會帶 path + action (added/modified/deleted)。目前在 Windows 上不太可靠。

## 為對話加一個檢視

1. 在 `features/session/` 下建立元件 (`features/session/dock/widgets/`、`features/session/side/`，或一個頁面自己的資料夾)。
2. 在 `features/session/model/registry.js` 的 `WIDGETS`、`SIDES` 或 `TABS` 登記它。
3. 在 `features/session/model/sessionModel.js` 加上按鈕 (`MORE_ITEMS`、`dockItems` 或 `SESSION_TABS`)。
4. 在 `platform/i18n/locales/session/` 加上每種語言的文字 (`widget.<id>.title`、`side.<id>.title` 或 `tab.<id>`)。

屬於某個套件的檢視請做成 [UI 擴充](../guides/ui-extensions.md)。

## 畫布的發布

畫布偵測器既看對話記錄的增長，也看工具結果的替換，所以控制器閒置時，背景完成的工作仍能更新較早的訊息。做出圖片的 job 在即時事件與保存的歷史中都保留 `canvas_preview` metadata；改了檔案的 job 在 `change` 裡帶著改動的行 (`utils/file/text/change.py`)。較早的記錄沒有這個 metadata 時，成功的 `canvas` 圖片結果會直接提供圖片與路徑。

關閉畫布的記錄存在瀏覽器裡，依接上的對象區分。工具 job 的 ID 用來辨認同一份發布，不論訊息是即時還是重播、路徑是相對還是解析後的。由訊息得來的圖片與文字區塊仍使用訊息 ID，因此從即時轉為歷史、重新編號之後，關閉狀態只能盡力保留。

## 生物可以改的檢視（`kt.view`）

有 `ui.view` 外掛的生物，可以在使用者送出訊息的那個視窗裡打開別的畫面。相關程式在 `features/chat/widgets/view/`，設計理由在 `docs/decisions/2026-12-29-view-changes-design.md`。

- `views.js` 記著目前掛載的檢視。檢視在 setup 裡註冊 `{id, owner, settings(), mark(), keep()}`，卸載時註銷。`owner` 是它所屬的 chat scope；進行中對話的檢視器用 `provideViewOwner` 提供，沒有 owner 的檢視不會註冊。`settings()` 依名稱給出 `{values, now, set(value), said(value), brings}`。檢視顯示的東西一變，`mark()` 就是另一段文字。`keep()` 給出一個函式，呼叫它就回到現在的畫面。
- `windowSaid(owner)` 是每則訊息以 `viewing.window` 帶上的內容：這個頁面的名稱（`PAGE`，每次載入都是新的）、訊息的編號，以及 `can`，也就是各個名稱和可用的值。它同時留下當時的 mark。
- `viewController.js` 是渲染器的 `onOpen` / `onClose`。`spec.page` 是這個頁面時它才動作，呼叫一個接一個處理，並回覆一則 `view` 訊息：`{outcome, shows, can, other}`。`outcome` 是 `changed`、`same`、`moved`（mark 和訊息當時不同）、`unknown` 或 `shown`。回覆送不出去時，改動會收回。
- `ViewChangeLine.vue` 是附復原的那行字，由檢視放在自己的內容上方。
- `register.js` 註冊渲染器（第 2 版）。由 `main.js` 呼叫，所以網頁介面會宣告 `kt.view`，共用的 chat 套件不會。聊天本身不畫任何東西。

| 檢視 | 名稱 | 檔案 |
|---|---|---|
| 對話頁面 | `tab`、`beside_chat`、`panel`、`record` | `features/session/model/sessionView.js` |
| 進行中紀錄的軌跡 | `trace_errors_only` | `features/history/viewer/trace/traceView.js` |

新的設定用絕對值，只影響顯示，而且 `keep()` 能完整還原。名稱和值只用 `a-z` 和 `_`。改動走檢視自己的狀態，使用者和生物走同一條路；做過的改動都不會存成使用者的選擇（對話 context 的 `showOnce`）。名稱要加進 `builtin_skills/tools/adjust_view.md` 的表。

## 使用者的選擇

`getHybridPrefSync` 和 `setHybridPref`（`platform/prefs/uiPrefs.js`）把選擇存在瀏覽器裡，伺服器上也留一份。這份是屬於裝置，還是跟著使用者走，都寫在同一張表 `studio/identity/ui_prefs/belongs.py`，每項附理由；表裡沒寫的，會跟著使用者帶到新裝置。所以新增關於大小、位置或外觀的選擇時，要在表裡加一行。`writeLocalPref` 用在掉了也沒關係的東西，例如草稿、哪一列是打開的。

## 主題

`platform/prefs/theme.js` 管 dark/light 模式。元件用 `useThemeStore().dark` 反應式讀取。CSS 以 `html.dark` class 做暗色覆寫。UnoCSS 的 `dark:` prefix 整個 app 都通。

Studio 在它的 `ChatTranscriptSection` 實例上加 `kt-conversation-host`，提供共用的對話配色。共用的對話元件沿用宿主的 token，不自己建立另一個配色範圍。

在 scoped 的 Vue 樣式裡使用全域暗色選擇器時，把完整的選擇器放進 `:global(...)`，例如 `:global(html.dark .kt-chat-composer__shell)`。把 `:global(.dark) :deep(...)` 組合起來，可能編譯成單獨的 `.dark` 規則而失去目標元件的選擇器。

Vditor 與 xterm.js 各自有主題系統，兩邊都 watch `theme.dark` (`platform/prefs/theme.js`)、呼叫它們各自的主題切換 API。
