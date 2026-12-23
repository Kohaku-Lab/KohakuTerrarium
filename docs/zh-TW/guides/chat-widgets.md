---
title: 聊天小工具
summary: 回答裡的行內 UI、畫布，以及套件的小工具渲染器。
tags:
  - guides
  - frontend
  - plugins
---

# 聊天小工具

**小工具（widget）** 是生物放進對話裡的互動介面：畫布裡的應用、聊天裡的卡片、側邊的表單。小工具由網頁介面裡的
**渲染器（renderer）** 畫出來，終端機裡也有一部分；它用訊息和生物往來。

有兩個內建的選用外掛，讓生物的回答不只有文字：

| 外掛 | 生物怎麼用 | 渲染器 | 生物寫的內容 |
|---|---|---|---|
| `ui.declarative` | 直接寫在每則回答裡 | `kt.ui` | 和 Markdown 混在一起的 `<ui>` 元件標籤 |
| `ui.apps` | `canvas` 工具 | `kt.app` | 網頁（在 sandbox 框架裡執行的 HTML）、文件、程式碼與圖片 |

平常用的是行內元件：表格、圖表、示意圖、數字與小型計算工具，直接寫進回答裡。行內 UI 不夠用時，例如大型互動、模擬、
遊戲或複雜的展示，才用 `canvas` 做整頁。

這份指南包含：

1. [呈現你的回答](#呈現你的回答)
2. [行內 UI](#行內-ui)
3. [畫布（`canvas`）](#畫布canvas)
4. [畫布顯示什麼](#畫布顯示什麼)
5. [給套件作者](#給套件作者)

## 呈現你的回答

只要打開其中一個外掛，而且連著的用戶端畫得出來，system prompt 就會在生物自己的 prompt 之後多一段
`## Presenting your answer`。開頭請模型在回答前先選擇最適合使用者的形式，接著是每個外掛各一段，最後說明簡短的回答與
一般文字用普通的 Markdown。

- 用戶端回報 `kt.ui` 時，`ui.declarative` 會加入行內元件的部分：什麼時候用哪個元件、標記的寫法、常用元件的屬性，以及
  一個範例。其他元件用 `info("ui:<name>")` 查。
- `canvas` 可以使用時（用戶端回報 `kt.app`），`ui.apps` 會加入整頁的部分。

這一段跟著連著的用戶端改變：瀏覽器連上或離開時會更新，沒有任何部分適用時就不存在。外掛透過
`BasePlugin.presentation_contribution` 加入自己的部分（見[外掛](plugins.md)）。

## 行內 UI

### 打開它

```yaml
plugins:
  - name: ui.declarative
```

網頁介面與 ktui 會回報 `kt.ui`，並畫出可以操作的區塊。Rich CLI 與 TUI 也會回報它，但把區塊印成文字（見
[在終端機裡](#在終端機裡)）。沒有介面的執行方式與聊天機器人這類套件輸出不會回報；這時 prompt 裡沒有這一段，模型寫的是
普通的 Markdown。

### 標記

模型在 Markdown 段落之間寫 `<ui>` 區塊：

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

- 區塊從一行開頭的 `<ui` 開始（不在程式碼區塊裡），到對應的 `</ui>` 結束。
- `<state>` 宣告輸入元件會改變的值（`bind`）；`<let>` 宣告計算出來的值，狀態改變時會重新計算。
- `name="text"` 可以包含 `{expr}`；`name={expr}` 是常數（數字、清單、`{key: value}` 物件）或用狀態計算的運算式；只寫
  `name` 表示 true。`{{` 是大括號本身。
- 標籤之間的文字是內容：`text` 是 Markdown，`stat`、`badge`、`heading` 是它們的值，按鈕是它的文字，`code` 與
  `diagram` 是原始文字。
- 按鈕或表單的 `send="…"` 會把那段文字當作使用者的下一則訊息送出。其他操作（滑桿、分頁、開關）都在瀏覽器裡完成，不會
  喚醒生物。

標記會轉換成 `kt.ui` v1 規格，所以兩者用同一套驗證、運算式語言與元件。Python 與前端都執行同一份一致性測試檔
`tests/fixtures/kt_ui_markup.json`。

### 元件

| 類別 | 種類 |
|---|---|
| 版面 | `stack`、`grid`、`card`、`section`、`tabs` / `tab`、`accordion`、`divider` |
| 內容 | `text`（Markdown）、`heading`、`badge`、`callout`、`quote`、`stat`、`progress`、`kv`、`list`、`steps`、`timeline`、`tree`、`table`、`code` |
| 圖片與連結 | `image`、`gallery`、`compare`、`icon`、`link`、`copy` |
| 資料 | `chart`（`bar`、`stacked`、`line`、`area`、`pie`、`scatter`、`radar`、`heatmap`、`gauge`）、`diagram`（Mermaid 原始碼）、`math`（LaTeX）、`html`（小型 sandbox 頁面） |
| 學習與時間 | `quiz`、`timer` |
| 輸入 | `number`、`slider`、`text_input`、`select`、`radio`、`toggle`、`checkbox`、`date`、`rating` |
| 動作 | `button`（`set` 改變狀態，`send` 送出訊息）、`form`（`send` 會帶上表單裡輸入元件的值） |
| 重複 | `each`（`items` 運算式、`as` 名稱，另外提供 `index`） |

每個 `accordion` 是一個可以收合的面板，必須有 `title` 與子元件。`date="2026-12-01"` 會在標題後面加上日期，用讀者自己的
語言與格式顯示。多個面板就並排寫：

```
<ui>
  <accordion title="One"><text>First</text></accordion>
  <accordion title="Two"><text>Second</text></accordion>
</ui>
```

`accordion` 不支援 `items` 屬性；`{title, content}` 這種項目不能取代它的標題與子元件。

### 工作目錄裡的檔案

`image`、`gallery`、`table` 與 `chart` 可以用路徑指定檔案：

```
<ui>
  <image src="out/plot.png" alt="Loss curve"/>
  <table src="data/results.csv" sortable filter/>
  <chart kind="line" src="data/results.csv" x="epoch" y={["train", "val"]}/>
</ui>
```

- `src` 是相對於生物工作目錄的路徑，或在工作目錄裡的絕對路徑。同一個工作階段的 artifact 網址也可以。
- `table` 與 `chart` 讀取 CSV、TSV、JSON（物件或清單組成的清單、`{columns, rows}` 物件，或由清單組成的物件）與
  JSON Lines。`columns` 以名稱選擇欄位並設定格式；`x` 與 `y` 指定圖表的標籤欄與數值欄。不寫時，表格顯示所有欄位，圖表用
  第一欄當標籤，其他數值欄各成一個數列。
- 表格畫出符合篩選的前 500 列，圖表畫出前 1000 列。文字檔最多讀 2 MB，圖片最多 32 MB。
- 網頁介面在畫出區塊時才讀檔，所以重新整理或恢復的工作階段會顯示檔案現在的內容。檔案不存在或不能讀取時，原位會顯示
  訊息。
- 檔案內容只留在瀏覽器的元件裡，不會進入 `state` 或運算式，所以 `send` 帶不走它。
- 遠端網址、`file:` 網址、網路共用、工作目錄以外的檔案（透過 `..` 或符號連結也一樣）與其他工作階段的檔案都會被拒絕。
  區塊無法載入遠端的追蹤像素。
- 檔案在執行這隻生物的機器上讀取。
- 終端機會畫出圖片；`table` 與 `chart` 的檔案只印出檔名。

### 運算式

數字、字串、`true` / `false` / `null`、清單、`{key: value}` 物件；來自狀態、`let` 與 `each` 的名稱；`.key` 與 `[i]`；
`+ - * / % **`、比較、`and` / `or` / `not`、`a ? b : c`。函式：`round floor ceil abs min max sum avg len pow sqrt clamp
fmt pct range join keys values str num`。限制：每個運算式 2 KB、10 000 個計算步驟、`range` 最多 1000 項。兩邊都通過
`tests/fixtures/kt_ui_expressions.json`。

### 區塊寫錯時

無法轉換或驗證的區塊會顯示成錯誤框，附上原始碼；回答的其他部分不受影響。模型的下一次請求會收到一段簡短說明，列出每個
失敗的區塊與錯誤，例如 `root.children[0].value: is required`，並附上最多三個相關元件的屬性，有的話再加上簡短範例。錯誤
路徑會指出是哪個元件，即使它在很裡面，或錯誤只說缺了某個屬性。不正確的屬性不會被自動改寫；模型得到的是下一次回答的指引。

### 在終端機裡

[ktui](ktui.md) 會畫出帶有控制項的區塊：`tab` 進入最新的一個，畫面最後一行說明能用的按鍵。`←` `→` 改變數值，`enter`
按下按鈕，`esc` 離開區塊。在 `inline` 版面，對話繼續之後，區塊會保留最後的值，不再接受輸入。

Rich CLI（`kt run --mode cli`）與 TUI 把每個完成的區塊印成文字：數字、表格、清單、圖表的數列，按鈕則是 `[label]`。

區塊還在產生時，終端機會顯示「building UI」，而不是原始標籤。終端機畫不出網頁，所以 `ui.apps` 在那裡
不提供 `canvas`；把 `canvas` 寫進 `tools:`，它在每個用戶端都有。

## 畫布（`canvas`）

在生物上打開這個外掛：

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: common   # 預設；[] = 沒有網路
      default_surface: canvas # 或 chat
      max_document_kb: 256
```

這個工具、它的技術說明，以及它在[呈現你的回答](#呈現你的回答)裡的部分，只有在連著能畫 `kt.app` 的用戶端時，模型才看得到
（網頁介面連上時會說明自己有哪些渲染器）。把 `canvas` 寫進 `tools:` 時，它在每個
用戶端都有，外掛的選項仍然有效。沒有人在看時做出來的東西，包括網頁，會留在工作階段裡等人打開。

### 網頁能做什麼

網頁是一份 HTML 文件，裡面的 `window.kt` 提供：

| 呼叫 | 意義 |
|---|---|
| `kt.data` | 工具以 `data` 傳入的 JSON |
| `kt.state.get()` / `kt.state.set(patch)` | 和應用一起保存的狀態，重新整理與恢復後仍在 |
| `kt.send(name, data)` | 送訊息給生物；使用者必須剛在應用裡點過 |
| `kt.openLink(url)` | 使用者確認後打開連結 |
| `kt.on("theme" \| "data" \| "state", fn)` | 由宿主推送的變化 |

應用的樣式請用介面的變數：`--kt-bg`、`--kt-fg`、`--kt-muted`、`--kt-card`、`--kt-border`、`--kt-accent`、
`--kt-font`、`--kt-mono`。

工具沒有在等的訊息，會以一般的 `widget_event` 觸發送到生物那裡，並標為不可信的內容。使用 `wait_for` 時，工具呼叫會直接
返回第一則符合的訊息，或應用在等待期間發生的腳本錯誤。

頁面出錯時，腳本錯誤會顯示在頁面上方的一行裡，點一下展開全部。做這個頁面的生物會在下一則訊息時一起讀到這些錯誤和它們在原始碼
中的行號：每個只說一次，每個版本最多五個，只包括最新版本，並標為不可信的內容。錯誤不會喚醒生物。

### Sandbox 與網路

- 框架是 `sandbox="allow-scripts allow-forms"`，來源不透明：沒有 cookie、沒有介面的儲存空間、碰不到外層頁面，也不能帶著
  憑證呼叫 API。
- Content-Security-Policy 放在應用自己的標記之前。`connect-src` 永遠是 `'none'`：應用不能 fetch、不能打開 WebSocket，也
  不能送 beacon。應用自己宣告的政策只能讓它更嚴格。
- `allowed_hosts` 開放從列出的主機載入腳本、樣式、字型與圖片。預設組合有 `common`（jsDelivr、cdnjs、unpkg、esm.sh、
  Google Fonts、Tailwind Play CDN）、`fonts`、`tailwind`。清單可以混合預設組合與主機名稱：`[common, cdn.example.org]`。
  這些主機幾乎提供任何公開套件，所以清單放寬的是能執行哪些程式碼，而不是資料能送到哪裡。

### 修改珍珠

`canvas(action="edit", pearl=<id>, edits=[{find, replace}])` 修改文字，每個 `find` 必須剛好符合一處；`content` 或
`path` 取代全部內容。每次修改都是一個版本。`version` 寫明從哪個版本改起，不寫就是生物最後看到的那個。已經有更新的版本時
（生物或使用者做的），落在沒有被動過的地方的 `edits` 會套用到最新版本，並告訴生物這段時間改了什麼。其他修改不會改動任何
內容：呼叫回傳較新的版本，讓生物在它上面重做，誰寫的字都不會丟。

`canvas(action="read", pearl=<id>, version=<n>)` 回傳一個版本，預設是最新的；不寫 `pearl` 時列出工作階段裡所有的珍珠。
工作階段裡的其他生物可以讀珍珠，只有做它的生物能改。上下文壓縮之後，舊呼叫裡的內容會縮短，用 `read` 取回。

### 舊名

`show_app` 與 `canvas_image` 是 `canvas` 的舊名。設定、權限清單、保存的工作階段，以及帶著舊參數（`html`、`update`、
`patch`、`read`、`path`）的呼叫都仍然有效。設定裡寫了三個名字中的任何一個，就在每個用戶端都有這一個工具。

## 畫布顯示什麼

畫布只有這些內容：

- **珍珠（Pearl）**：生物做出來的東西，每個版本都保存在工作階段裡；
- 使用者用「在畫布中開啟」放上去的聊天小工具。

| 種類 | 怎麼來的 |
|---|---|
| `page` | `canvas`：在 sandbox 框架裡執行的 HTML |
| `doc` | `canvas`：Markdown |
| `code` | `canvas`：程式碼或其他純文字 |
| `image` | `canvas` 加上檔案的 `path`，或圖片生成；從某顆珍珠裡的圖片生成的新圖片，是那顆珍珠的下一個版本 |

每個版本在聊天裡都有一張卡片，訊息自己已經顯示的圖片除外。畫布的標題列列出所有版本；較早的版本可以和最新的比較，或還原，還原會加入一個新版本。畫布只有在第一顆
珍珠出現、而且側邊空著時才會自己打開；重新整理之後，原本打開的內容會再次打開。

生物還在寫的頁面、文件或程式碼，已經可以在畫布上看到：文件直接排版顯示，頁面和程式碼顯示原始碼；頁面寫完才會畫出來。「正在寫畫布上的內容…」旁邊的
**看它寫** 會打開它，手機上也一樣。被停止的呼叫不會留下版本。

文件的顯示方式和聊天裡的 Markdown 一樣，也可以看原始碼；程式碼有行號，顏色依標題寫的語言（`rate.py`）。

工作階段執行時，使用者可以用標題列的鉛筆修改頁面、文件或程式碼的標題和內容，儲存後就是使用者自己的一個版本。如果生物在這期間
做了更新的版本，什麼都不會被覆蓋：使用者比較兩者之後自己選。生物會在使用者的下一則訊息裡讀到一行說明：哪顆珍珠變了、變了多少，
改動不長時還附上改動的行；只是修改不會喚醒它。手機上不能修改文字。

用標題列的手指圖示，使用者可以指著一個地方說話：點一下選取頁面裡的元素，或文件裡的段落、標題、表格儲存格；拖曳選取頁面或圖片的
一塊區域，或原始碼的幾行。手機上是點一下，在圖片和 `<canvas>` 畫面上可以用手指框出區域。選取的地方會放在給那顆珍珠的製作者的
草稿上方，使用者送出訊息時才會一起送出。生物會讀到是哪顆珍珠的哪個版本、元素在頁面裡的位置和文字，以及行號或用百分比表示的區域；
來自珍珠的內容都標成不可信。送出的訊息也會顯示這個地方，點它會打開那個版本。

資源庫的**珍珠**頁列出所有工作階段裡生物做過的東西，不論工作階段是否在執行，可以用標題、生物、工作階段和專案搜尋。打開一顆會打開
它的工作階段（需要時先恢復），珍珠就在畫布上。使用帳號時，只列出這個帳號的工作階段清單裡有的工作階段。

程式碼區塊留在聊天裡，直到使用者選「在畫布中開啟」：它會成為那個生物的一顆珍珠，HTML 區塊是頁面，Markdown 區塊是文件。
`write`、`edit`、`multi_edit` 的修改顯示在工具區塊裡。助理文字裡的 `##canvas##` / `##artifact##` 標記也會顯示；它們已不建議使用。

## 給套件作者

- **後端。** 工具或外掛用 `context.widgets.open(renderer, spec, title=..., surface=..., fallback=...)` 打開小工具，得到
  `WidgetHandle`（`update`、`close`、`wait`、`messages`、`state`）。沒有任何連著的用戶端能畫這個 id 時，`open` 會拋出
  `RendererUnavailable`。
- **旁註。** `kt.ui` 規格寫上 `"layout": "line"` 時，會是對話旁邊一行淡淡的小字，而不是有框的區塊；以 `accordion` 為根時，
  點一下就展開。裡面沒有要回答的東西時，打開後就立刻關閉它。ktui 以同樣的方式顯示，恢復之後也是；它的 `inline` 版面只顯示
  標題。
- **問一個問題。** `await context.widgets.ask(renderer, spec, names={...}, timeout_s=..., **open_options)` 打開小工具，返回
  第一則名稱在 `names` 裡的訊息（逾時或關閉時是 `None`），並在任何情況下結束時關閉小工具，取消也包含在內。小工具一出現就送出
  的回答也會保留。建議用它，而不是 `open` + `wait` + `close`。
- **可見性。** 需要渲染器的工具宣告 `requires_renderers = frozenset({"pkg.board"})`；沒有連著的用戶端能畫它時，模型看不到這個
  工具，prompt 裡也沒有。
- **前端。** 用 `kind: widget` 貢獻與 `kt.registerWidgetRenderer(id, component, {version, surfaces})` 註冊渲染器（見
  [UI 擴充](ui-extensions.md)）。元件會得到 `widget`（`id`、`spec`、`state`、`surface`……）與 `host`（`send`、
  `setState`、`openInCanvas`、`theme`）。
- **渲染器的掛鉤。** 在應用程式本身註冊的渲染器（`src/ext/kinds/widgets.js` 的 `registerWidgetRenderer`，共用聊天套件也有匯出）
  還可以提供其他函式。下面前三個以 `{widget, store, tab}` 呼叫。`store` 是帶來這個小工具的連線所屬的聊天 store；它的
  `submitWidgetMessage(tab, widget.id, name, data)` 回覆生物，`ownsInput(ids)` 說明那些輸入 id 裡有沒有這個 store 送出的。
  - `onOpen`：每個小工具一次，在它的 open 訊框從即時連線到達時執行，不論聊天裡是否已經有它的一列。
  - `onClose`：即時打開的小工具一次。收到 close 訊框時執行（`ctx.reason` 是伺服器給的原因）；store 放棄連線時也會執行，
    此時 `ctx.reason = "disconnected"`（socket 關閉且不再重連，或 store 解除或改變綁定）。短暫的重連不會關閉小工具。
  - `onAck`：這種小工具的每個即時 `widget_ack` 都會執行，剛關閉之後也是；`ctx.status` 是 `accepted`、`dropped`、
    `unknown` 或 `rate_limited`，`ctx.kind` 是 `message` 或 `state`。
  - `hidden(widget)` 返回 `true` 時，聊天完全不畫這個小工具，連框也沒有；`bare(widget)` 返回 `true` 時只畫元件本身，沒有
    按鈕與「已關閉」的說明。

  從歷史重建的小工具不會執行前三個。套件的 `kind: widget` 貢獻不接受這些選項。
- **壓縮。** 工具可以覆寫 `BaseTool.compact_arguments(args)` 來縮短自己的舊呼叫；預設保持參數不變。
