---
title: 聊天小工具
summary: 回答裡的行內 UI、畫布，以及套件的小工具 renderer。
tags:
  - guides
  - frontend
  - plugins
---

# 聊天小工具

**小工具（widget）**是生物放進對話的互動介面：畫布裡的應用、聊天裡的卡片、側邊的表單。小工具由網頁的 **renderer** 畫出來，終端機裡也有一部分；它用訊息跟生物往來。

有兩個內建的選用外掛，讓生物的回答不只有文字：

| 外掛 | 生物怎麼用 | renderer | 生物寫的內容 |
|---|---|---|---|
| `ui.declarative` | 直接寫在每則回答裡 | `kt.ui` | 和 Markdown 混在一起的 `<ui>` 元件標籤 |
| `ui.apps` | `canvas` 工具 | `kt.app` | 網頁（在 sandbox 框架裡執行的 HTML）、文件、程式碼與圖片 |

平常用行內元件：表格、圖表、示意圖、數字、小計算工具，直接寫進回答。行內 UI 不夠時（大型互動、模擬、遊戲、複雜展示）才用 `canvas` 做整頁。

這份指南包含：

1. [呈現你的回答](#呈現你的回答)
2. [行內 UI](#行內-ui)
3. [畫布（`canvas`）](#畫布canvas)
4. [畫布顯示什麼](#畫布顯示什麼)
5. [給套件作者](#給套件作者)

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 檔案 |
|---|---|---|---|
| 對執行中的某隻生物關掉或打開行內 UI 或畫布 | 在它的聊天打 `/plugin disable ui.declarative`; `ui.apps` | 相同 | |
| 寫進生物本身 | **Studio** → 該生物 → **習慣** | | 生物設定的 `plugins:` |

## 呈現你的回答

只要打開其中一個外掛、而且連著的 client 畫得出來，系統提示詞在生物自己的提示詞後面多一段 `## Presenting your answer`。開頭請模型回答前先挑最適合使用者的形式，接著每個外掛各一段，最後說簡短回答和一般文字用普通 Markdown。

- client 回報 `kt.ui` 時，`ui.declarative` 加行內元件那部分：什麼時候用哪個元件、標記寫法、常用屬性和一個範例。其他元件用 `info("ui:<name>")` 查。
- `canvas` 能用時（client 回報 `kt.app`），`ui.apps` 加整頁那部分。

這一段跟著連著的 client 變：瀏覽器連上或離開時更新，沒有任何部分適用時就沒有。外掛透過 `BasePlugin.presentation_contribution` 加自己的部分（見[外掛](plugins.md)）。

## 行內 UI

### 打開它

```yaml
plugins:
  - name: ui.declarative
```

網頁和 ktui 回報 `kt.ui`，畫得出可操作的區塊。Rich CLI 和 TUI 也回報，但把區塊印成文字（見[在終端機裡](#在終端機裡)）。沒有介面的執行方式、聊天機器人這類套件輸出不回報；這時提示詞沒有這一段，模型寫普通 Markdown。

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

- 區塊從行首的 `<ui` 開始（不在程式碼區塊裡）。行首的 `</ui>` 結束它，不管裡面還有什麼沒關。
- `<state>` 宣告輸入元件會改的值（`bind`）；`<let>` 宣告算出來的值，狀態改變時重算。
- `name="text"` 可以含 `{expr}`；`name={expr}` 是常數（數字、清單、`{key: value}` 物件）或用狀態算的運算式；只寫 `name` 是 true。大括號裡不是運算式就照原樣顯示。
- 標籤之間的文字是內容：`text` 是 Markdown，`stat`、`badge`、`heading` 是它們的值，按鈕是它的字，`code`、`diagram` 是原始文字。
- 按鈕或表單的 `send="…"` 把那段文字當使用者下一則訊息送出。其他操作（滑桿、分頁、開關）在瀏覽器裡完成，不叫醒生物。

標記轉成 `kt.ui` v1 規格，兩者用同一套驗證、運算式語言和元件。Python 和前端跑同一份一致性測試檔 `tests/fixtures/kt_ui_markup.json`。

### 元件

| 類別 | 種類 |
|---|---|
| 版面 | `stack`、`grid`、`card`、`section`、`tabs` / `tab`、`accordion`、`divider` |
| 內容 | `text`（Markdown）、`heading`、`badge`、`callout`、`quote`、`stat`、`progress`、`kv`、`list`、`steps`、`timeline`、`tree`、`table`、`code` |
| 圖片和連結 | `image`、`gallery`、`compare`、`icon`、`link`、`copy` |
| 資料 | `chart`（`bar`、`stacked`、`line`、`area`、`pie`、`scatter`、`radar`、`heatmap`、`gauge`）、`diagram`（Mermaid 原始碼）、`math`（LaTeX）、`html`（小型 sandbox 頁面） |
| 學習和時間 | `quiz`、`timer` |
| 輸入 | `number`、`slider`、`text_input`、`select`、`radio`、`toggle`、`checkbox`、`date`、`rating` |
| 動作 | `button`（`set` 改狀態、`send` 送訊息）、`form`（`send` 帶上表單裡輸入元件的值） |
| 重複 | `each`（`items` 運算式、`as` 名稱，另外給 `index`） |

`card` 可以有 `icon`（`icon` 元件的名稱）和 `tone`（邊緣顏色）。`kv` 可以排最多四欄（`columns`）。要使用者回答的表單，就是放了輸入元件和 `button send` 的卡片；`<link style="button">` 是長得像按鈕的連結。

每個 `accordion` 是可收合的面板，有 `title` 和子元件。`date="2026-12-01"` 在標題後加日期，用讀者自己的語言和格式。多個面板並排寫：

```
<ui>
  <accordion title="One"><text>First</text></accordion>
  <accordion title="Two"><text>Second</text></accordion>
</ui>
```

### 生物的檔案

`image`、`gallery`、`table`、`chart` 可以用路徑指檔案：

```
<ui>
  <image src="out/plot.png" alt="Loss curve"/>
  <table src="data/results.csv" sortable filter/>
  <chart kind="line" src="data/results.csv" x="epoch" y={["train", "val"]}/>
</ui>
```

- `src` 是相對生物工作資料夾的路徑或絕對路徑。同一段對話的 artifact 網址也行。
- `table`、`chart` 讀 CSV、TSV、JSON（物件或清單組成的清單、`{columns, rows}` 物件，或清單組成的物件）和 JSON Lines。`columns` 用名稱選欄位和格式；`x`、`y` 指圖表的標籤欄和數值欄。不寫時表格顯示全部欄位，圖表用第一欄當標籤、其他數值欄各一個數列。
- 表格畫篩選後前 500 列，圖表畫前 1000 列。文字檔最多讀 2 MB，圖片最多 32 MB。
- 網頁畫區塊時才讀檔，所以重新整理或之後接著看時顯示檔案現在的內容。檔案不存在或讀不到時，原位顯示訊息。
- 檔案內容只留在瀏覽器的元件裡，不進 `state` 或運算式，所以 `send` 帶不走。
- 遠端網址、`file:` 網址、工作資料夾以外的網路共用、其他對話的 artifact 都拒絕；只能用自己資料夾的帳號看不到外面的檔案。區塊載不了遠端追蹤像素。
- 檔案在跑這隻生物的電腦上讀。
- 終端機畫得出圖片；`table`、`chart` 的檔案只印檔名。

### 運算式

數字、字串、`true` / `false` / `null`、清單、`{key: value}` 物件；狀態、`let`、`each` 來的名稱；`.key` 和 `[i]`；`+ - * / % **`、比較、`and` / `or` / `not`、`a ? b : c`；`list.map(x => …)` 或 `list.map((x, i) => …)` 算出清單，例如圖表資料。函式：`round floor ceil abs min max sum avg len pow sqrt clamp fmt pct range join keys values str num`。限制：每個運算式 64 KB、100 000 個計算步驟、`range` 最多 1000 項。兩邊都過 `tests/fixtures/kt_ui_expressions.json`。

### 區塊可以怎麼寫

寫法跟上面不完全一樣，回答仍照原意畫出來：

- **結尾。** 沒有 `</ui>` 的區塊在最後一個元件後結束，後面又是 Markdown。裡面還有元件沒關時，在空行加 Markdown（例如標題）處結束。沒關的元件自動關。
- **值。** 屬性要數字時 `value="200"` 就是數字；要開關時 `open="true"` 就是開關。清單和物件可以放引號裡，寫成 JSON、JavaScript 物件或 `a, b`，可以有註解和結尾逗號。
- **名稱。** 常見同義詞可用（`stat` 的 `title` 當 `label`、`variant` 當 `tone`），HTML 標籤也行：`<li>`、`<tr>`、`<option>`、`<p>`、`<h2>` 變成對應的元件。`class`、`style`、`id` 忽略。
- **Markdown** 可以直接寫在能包子元件的元件裡。

一個錯只影響它那一部分。不認得的元件顯示子元件或文字；讀不懂某屬性的元件略過那個屬性照畫；畫不出來的元件留一行小字寫名稱。只有完全沒東西可畫的區塊才顯示成收起的原始碼。

生物只知道沒送到使用者的部分。它下一次請求帶一段簡短說明：第幾個區塊、原因、最多三個相關元件的屬性，例如 `- block 2: <pie3>: there is no such component`。自動修正的不提。

回答還在產生時，區塊顯示已收到的部分；後面內容到了，畫好的部分不變。

### 在終端機裡

[ktui](ktui.md) 畫得出帶控制項的區塊：`tab` 進最新的那個，畫面最後一行寫能用的按鍵。`←` `→` 改數值、`enter` 按按鈕、`esc` 離開區塊。`inline` 版面在對話繼續後區塊保留最後的值、不再收輸入。

Rich CLI（`kt run --mode cli`）和 TUI 把每個完成的區塊印成文字：數字、表格、清單、圖表的數列，按鈕是 `[label]`。

區塊還在產生時，終端機顯示「building UI」而不是原始標籤。終端機畫不出網頁，所以 `ui.apps` 在那裡不給 `canvas`；把 `canvas` 寫進 `tools:` 就每個 client 都有。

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

這個工具、它的技術說明，以及它在[呈現你的回答](#呈現你的回答)裡的部分，只有連著能畫 `kt.app` 的 client 時模型才看得到（網頁連上時會說自己有哪些 renderer）。把 `canvas` 寫進 `tools:` 就每個 client 都有，外掛選項仍有效。沒人在看時做的東西（含網頁）留在對話裡等人打開。

### 網頁能做什麼

網頁是一份 HTML 文件，裡面的 `window.kt` 提供：

| 呼叫 | 意思 |
|---|---|
| `kt.data` | 工具用 `data` 傳進來的 JSON |
| `kt.state.get()` / `kt.state.set(patch)` | 和應用一起保存的狀態，重新整理和接著看後都還在 |
| `kt.send(name, data)` | 傳訊息給生物；使用者要剛在應用裡點過 |
| `kt.openLink(url)` | 在瀏覽器打開連結 |
| `kt.on("theme" \| "data" \| "state", fn)` | 宿主推來的變化 |

應用的樣式用介面的變數：`--kt-bg`、`--kt-fg`、`--kt-muted`、`--kt-card`、`--kt-border`、`--kt-accent`（配白字的按鈕）、`--kt-accent-text`（強調色文字）、`--kt-font`、`--kt-mono`。狀態用 `--kt-done`、`--kt-waiting`、`--kt-failed`，畫圓點、長條或線；寫字時用同名加 `-text`。

`<link rel="stylesheet" href="kohaku-gems">` 讓頁面用 KT 的外觀：按鈕、欄位、卡片、清單、表格、圖示都是 `kg-` 開頭的 class。不用連網、跟著深淺色主題；下載頁面會一起帶走（約 60 KB），頁面自己的樣式優先。你沒指定外觀時生物用它，各元件寫法用 `info` 讀 `canvas:gems`。核取方塊、輸入欄、捲軸配合頁面自己畫的底色：淺底用淺色，深色主題也一樣。頁面自己設 `color-scheme` 時由頁面決定。

一個頁面放多少、長什麼樣，寫在給生物看的 `canvas` 說明（對 `canvas` 用 `info`）：每個頁面、表格、圖表各回答一個問題，同一件事只寫一處，不寫口號。

工具沒在等的訊息，以一般的 `widget_event` 觸發送到生物並標為不可信內容。用 `wait_for` 時工具呼叫直接回第一則符合的訊息，或等待期間應用的腳本錯誤。

頁面出錯時腳本錯誤顯示在頁面上面一行，點開看全部。做這頁的生物下一則訊息時一起讀到這些錯誤和原始碼行號：每個只講一次、每版最多五個、只含最新版，標為不可信。錯誤不叫醒生物。

### sandbox 與網路

- 框架是 `sandbox="allow-scripts allow-forms allow-downloads"`，來源不透明：沒有 cookie、沒有介面的儲存、碰不到外層頁面，也不能帶憑證呼叫 API。
- 頁面裡的 `localStorage` 是替代品：最多 48 KB，和 `kt.state` 一樣跟著頁面；`sessionStorage` 只到頁面重新載入。連網連結和 `window.open` 走 `kt.openLink`；`navigator.clipboard.writeText` 點擊後可用。`alert`、`confirm`、`prompt` 不顯示任何東西。
- `<img src="photos/lake.png">` 按相對生物工作資料夾的路徑顯示圖片，前提是檔名出現在頁面或 `data` 裡。頁面只拿那張圖，不能讀或列檔案。
- Content-Security-Policy 放在應用自己的標記之前。`connect-src` 只有使用者在頁面上面允許的主機：沒允許時應用不能 fetch、不能開 WebSocket、不能送 beacon。應用自己宣告的政策只能更嚴。
- `allowed_hosts` 開放從清單主機載腳本、樣式、字型、圖片。預設集有 `common`（jsDelivr、cdnjs、unpkg、esm.sh、Google Fonts、Tailwind Play CDN）、`fonts`、`tailwind`。清單可混預設集和主機名稱：`[common, cdn.example.org]`。這些主機幾乎提供任何公開套件，所以清單放寬的是能跑哪些程式，不是資料送去哪。使用者可以在頁面上面再允許其他主機，只給這頁或所有頁面；之後頁面能從那裡載入、請求資料、送資料過去。
- 頁面沒指定顏色、或用 `--kt-*` 名稱的文字在元素自己底色上看不清楚時，淺底變深、深底變淺。

### 修改珍珠

`canvas(action="edit", pearl=<id>, edits=[{find, replace}])` 改文字，每個 `find` 要剛好符合一處；`content` 或 `path` 取代全部。每次修改是一個版本。`version` 寫從哪版改起，不寫就是生物最後看到的那版。已有更新版（生物或使用者做的）時，落在沒被動過地方的 `edits` 套到最新版，並告訴生物這段時間改了什麼。其他修改不改任何內容：呼叫回傳較新版，讓生物在上面重做，誰寫的字都不丟。

`canvas(action="read", pearl=<id>, version=<n>)` 回傳一版（預設最新）；不寫 `pearl` 時列出對話裡所有珍珠。對話裡其他生物能讀；做它的、開出它的生物和特權生物能改，做它的生物離開後也一樣。context 壓縮後舊呼叫內容會縮短，用 `read` 拿回。

### 舊名

`show_app`、`canvas_image` 是 `canvas` 舊名。設定、權限清單、存下的對話，以及帶舊參數（`html`、`update`、`patch`、`read`、`path`）的呼叫都有效。設定寫了三個名字任一個，就每個 client 都有這一個工具。

## 畫布顯示什麼

畫布上有**珍珠（Pearl）**（生物做的、每版存在對話裡的東西），以及使用者用「在畫布中開啟」放上去的聊天小工具。使用者能對它們做什麼看[畫布](canvas.md)。

| 種類 | 怎麼來的 |
|---|---|
| `page` | `canvas`：sandbox 框架裡跑的 HTML |
| `doc` | `canvas`：Markdown |
| `code` | `canvas`：程式碼或其他純文字 |
| `image` | `canvas` 加檔案 `path`，或圖片生成；從某顆珍珠的圖生成的新圖是那顆的下一版 |

每個版本在聊天有一張卡片（訊息本身已顯示的圖除外）。使用者在畫布打開程式碼區塊時，它變那隻生物的一顆珍珠：HTML 區塊是網頁，Markdown 區塊是文件。`write`、`edit`、`multi_edit` 的修改顯示在工具區塊。

使用者改珍珠不叫醒任何生物。生物在使用者下一則訊息裡讀到一行：哪顆變了、變多少，改動不長時附改的行。

使用者指一個地方時，生物讀到那是哪顆哪版、元素在網頁裡的位置和文字，以及行號或百分比區域。珍珠來的內容都標不可信。

助理文字裡的 `##canvas##` / `##artifact##` 標記也會顯示；不建議再用。

## 給套件作者

- **後端。** 工具或外掛用 `context.widgets.open(renderer, spec, title=..., surface=..., fallback=...)` 打開小工具，得到 `WidgetHandle`（`update`、`close`、`wait`、`messages`、`state`）。沒有任何連著的 client 能畫這個 id 時 `open` 丟 `RendererUnavailable`。
- **旁註。** `kt.ui` 規格寫 `"layout": "line"` 時是對話旁一行淡淡的小字，不是框；以 `accordion` 為根時點一下展開。裡面沒要回答的東西就打開後立刻關掉。ktui 一樣顯示，之後接著看也是；`inline` 版面只顯示標題。
- **問一個問題。** `await context.widgets.ask(renderer, spec, names={...}, timeout_s=..., **open_options)` 打開小工具、回第一則名稱在 `names` 裡的訊息（逾時或關閉是 `None`），任何情況結束都關掉小工具（取消也算）。小工具一出現就送的回答也留著。建議用它而不是 `open` + `wait` + `close`。
- **可見性。** 需要 renderer 的工具宣告 `requires_renderers = frozenset({"pkg.board"})`；沒有連著的 client 能畫時模型看不到，提示詞也沒有。
- **前端。** 用 `kind: widget` 貢獻和 `kt.registerWidgetRenderer(id, component, {version, surfaces})` 註冊 renderer（見 [UI 擴充](ui-extensions.md)）。元件拿到 `widget`（`id`、`spec`、`state`、`surface`……）和 `host`（`send`、`setState`、`openInCanvas`、`theme`）。
- **前端。** 用 `kind: widget` 貢獻與 `kt.registerWidgetRenderer(id, component, {version, surfaces})` 註冊渲染器（見
  [UI 擴充](ui-extensions.md)）。元件會得到 `widget`（`id`、`spec`、`state`、`surface`……）與 `host`（`send`、
  `setState`、`openInCanvas`、`theme`）。
- **renderer 的 hook。** 在應用程式本身註冊的 renderer（`src/ext/kinds/chat/widgets.js` 的 `registerWidgetRenderer`，共用聊天套件也有匯出）還能給其他函式。前三個用 `{widget, store, tab}` 呼叫。`store` 是帶來這個小工具的連線所屬聊天 store；`submitWidgetMessage(tab, widget.id, name, data)` 回生物，`ownsInput(ids)` 說那些輸入 id 裡有沒有這個 store 送的。
  - `onOpen`：每個小工具一次，open 訊框從即時連線到時跑，不管聊天是否已有它那一列。
  - `onClose`：即時打開的小工具一次。收到 close 訊框時跑（`ctx.reason` 是伺服器給的原因）；store 放棄連線時也跑，`ctx.reason = "disconnected"`（socket 關了不再重連，或 store 解除或改綁定）。短暫重連不關小工具。
  - `onAck`：這種小工具的每個即時 `widget_ack` 都跑，剛關掉後也是；`ctx.status` 是 `accepted`、`dropped`、`unknown` 或 `rate_limited`，`ctx.kind` 是 `message` 或 `state`。
  - `hidden(widget)` 回 `true` 時聊天完全不畫這個小工具（連框也沒有）；`bare(widget)` 回 `true` 時只畫元件本身，沒有按鈕和「已關閉」說明。

  從歷史重建的小工具不跑前三個。套件的 `kind: widget` 貢獻不收這些選項。
- **壓縮。** 工具可覆寫 `BaseTool.compact_arguments(args)` 縮短自己的舊呼叫；預設不變。
