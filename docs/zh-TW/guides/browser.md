---
title: 瀏覽器
summary: 用內建的 browser 外掛讓生物操作真正的 Chromium。安裝、啟用、六個瀏覽器工具、網路政策、sandbox 與 permgate、密鑰、限制。
tags:
  - guides
  - browser
  - plugins
  - tools
---

# 瀏覽器

生物可以操作真正的瀏覽器：登入測試站台、填表單、點完一整段流程，
或是檢查它剛做好的網頁。

內建的 `browser` 外掛給生物一個一直開著的 Chromium，和六個操作它的 `browser_*` 工具。
瀏覽器在多次呼叫之間保留狀態（cookie、登入、開著的分頁）；模型讀到的頁面是文字加元素
ref，再對 ref 下動作；頁面發出的每個請求都經過一個過濾用的 proxy，讓它碰不到你的私有網路。

它和 `web_fetch` 不同：`web_fetch` 只回一個網址的文字，沒有瀏覽器 session，也不能互動。
那個工具不需要開關：先直接讀頁面，文字要在瀏覽器裡才出得來的話，用一個空的瀏覽器讀一次再
關掉。只是要讀內容就用 `web_fetch`；生物要在網站上「做事」時才用 browser 外掛。

概念先讀：[外掛](../concepts/modules/plugin.md) 與
[工具](../concepts/modules/tool.md)。瀏覽器由外掛擁有，工具也由外掛提供；
框架核心本身沒有任何瀏覽器相關的東西。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 讓所有生物都能用瀏覽器 | 設定 → **電腦和瀏覽器** → **瀏覽器** | | |
| 取得或刪除 Chromium | 同一處 | | |
| 登入網站、忘記登入 | 同一處 | | |
| 為執行中的一隻生物打開、改選項 | 對話的 **設定** → **工具與外掛** → **外掛** → **電腦和瀏覽器** → **瀏覽器** | `/plugin` → **電腦和瀏覽器** | |
| 每個新對話的預設 | 設定 → **工具與外掛** → **外掛** → **電腦和瀏覽器** → **瀏覽器** | | |
| 寫進生物本身 | **Studio** → 該生物 → **習慣** | | 生物設定的 `plugins:` |
| 看它、在裡面操作 | 聊天右下角的**畫面**，或卡片上的螢幕按鈕 | | |

## 開啟

打開**設定 > 電腦和瀏覽器**，開啟**生物可以用瀏覽器**。從下一次回答開始，所有生物都有這六個
工具，正在執行的也是。關閉時沒有生物看得到它們，只有自己的設定裡寫了瀏覽器的生物例外。
這時生物的工具清單把它們收在**瀏覽器**底下，寫明原因，**開啟設定**會帶到這個開關。

頁面會說明目前有哪個瀏覽器，並取得缺少的東西：

- **下載 Chromium** 會把它放進設定資料夾，Windows 約 330 MB，其他系統約 220 MB。下載中斷後
  會從原處繼續。在 Linux 上，如果缺少系統程式庫，頁面會列出管理員要執行的那一行指令。
- 沒有 Chromium 時，會使用已安裝的 **Google Chrome** 或 **Microsoft Edge**，只需要再下載操作
  它的元件，約 40 MB。
- 有好幾個時，用**使用的瀏覽器**選擇。登入屬於其中一個瀏覽器：換了另一個就要重新登入，舊的登入
  會留著，直到你清空。頁面會說明這件事，瀏覽器被解除安裝、由另一個代替時也一樣。

打包好的應用程式也一樣，不需要 `pip`。自己管理 Python 環境的人也可以手動安裝：
`pip install "kohakuterrarium[browser-use]"` 與 `playwright install chromium`。Android 上沒有
瀏覽器。

### 登入

生物共用一個瀏覽器和一份保留的設定檔，各開各的分頁。一隻生物登入了某個網站，其他生物也是
登入狀態，重新啟動後也一樣。

- **開視窗登入**會在執行 KohakuTerrarium 的電腦上打開這個瀏覽器的視窗。登入後把視窗關掉；這段
  時間生物暫時不能用瀏覽器。網站有「保持登入」時請勾選：只保留到瀏覽器關閉為止的登入，會隨著
  視窗結束。
- **在這裡登入**改為在設定頁上顯示這個瀏覽器的一個分頁，用手機或對另一台電腦也可以。操作
  方式與下文的即時畫面相同，完成後按**好了**；這段時間生物照常使用瀏覽器。之後設定頁會列出你登入了
  哪些網站，直到 KohakuTerrarium 重新啟動。判斷的依據是填好的密碼欄位消失了，或網站存了新的登入
  cookie，所以偶爾會漏掉；你輸入的內容不會留下。
- **清空**會忘記所有登入，以及網站存在那裡的所有資料。

這不是你自己的瀏覽器：KohakuTerrarium 不會從你的瀏覽器複製登入，也不會關閉它。啟用帳號時，
每個帳號有自己的設定檔。

開關與登入都屬於一台電腦。生物在另一台電腦上時，請在頁面上方選擇那台電腦。對話的
**工具與外掛**會在 `browser` 旁說明這隻生物的情況：使用有登入的共用瀏覽器，或自己的空白瀏覽器，
以及原因。

生物用 `fresh: true` 要求時，會有自己的瀏覽器，每次啟動都是空的。共用的瀏覽器無法遵守它的規則時
也一樣：設了與瀏覽器本身或主機有關的 option、它的 sandbox 限制了網路，或它不能使用主機資源
（見[多使用者主機](#多使用者主機)）。

## 個別生物

不論設定怎麼寫，個別生物都可以有瀏覽器。由 option `use` 決定：`settings`（預設）跟著開關走，
`on` 與 `off` 則不受影響。在生物的設定裡寫上這個外掛，或為它打開外掛，也算 `on`。

### 在設定檔裡

```yaml
plugins:
  - name: browser
    options:
      headless: false           # 顯示視窗
```

不寫 `options` 就全部套用預設值：瀏覽器可以連到公開網站、本機上的伺服器與區網。瀏覽器是在第一次
瀏覽器呼叫時才啟動，不是在生物啟動時。

### 執行期間

每隻生物都會發現這個外掛，所以可以在執行中的對話把它打開：在聊天裡輸入
`/plugin enable browser`，或使用網頁 UI 裡對話的 **設定 → 工具與外掛**（也能在那裡編輯它的
options）。修改過的 options 從下一次瀏覽器呼叫開始生效：目前的瀏覽器關閉，
等舊的關閉完成後，再用新的 options 啟動一個（同一個設定檔上絕不會同時跑兩個
瀏覽器，見下文「瀏覽器保留什麼、何時重來」）。外掛停用期間修改的 options 會被保留，
等再次啟用後才生效；在這之間不會啟動任何瀏覽器。

停用外掛會立刻開始關閉瀏覽器，工具也會從生物身上消失；再次啟用後，下一次呼叫會在
舊瀏覽器關閉之後再啟動。分頁不會帶過來；共用瀏覽器裡的登入會留著。

### 從 Python

把設定項目寫進你用來建構的設定裡，或直接傳入外掛實例：

```python
from kohakuterrarium import Agent
from kohakuterrarium.builtins.plugins.browser.plugin import BrowserPlugin

agent = await Agent.build(
    "@kt-biome/creatures/general",
    plugins=[BrowserPlugin(options={"headless": False})],
)
```

帶有 `plugins=[{"name": "browser", "options": {...}}]` 的 `AgentConfig`
效果相同。

## 六個工具

| 工具 | 類型 | 用途 |
|---|---|---|
| `browser_navigate` | 對外連線 | 開啟一個 `url`（`action` 為 `goto`，即預設值），或做 `back` / `forward` / `reload`，這三種會忽略 `url`。回傳頁首資訊與帶 ref 的頁面文字（頁面超過 8000 個字元時顯示對話框、主要內容的開頭與控制項）。 |
| `browser_snapshot` | 讀取 | 以帶 ref 的無障礙樹讀取目前頁面。可用 `ref`（單一子樹）、`depth`（0 表示不限）、`query`（含某段文字的行與其祖先；標題會帶出它底下的內容）、`interactive`（只列控制項）或 `start`（從第幾行開始）縮小範圍；`boxes` 會加上每個元素在 viewport 中的像素位置。 |
| `browser_act` | 變更 | 在單一分頁上依序執行一批 `actions`。每個動作回傳一行狀態，加上頁面的變化。`files` 列出上傳動作要用的路徑。 |
| `browser_screenshot` | 讀取、寫檔 | 把 viewport、單一元素（`ref`，優先於 `full_page`）或整頁（`full_page`）擷取成圖片；`path` 會另外存成檔案。 |
| `browser_tabs` | session、對外連線 | `list`（預設）、`new`（可帶 `url`，會開那個頁面）、`select` 或 `close` 分頁，或 `close_browser`。 |
| `browser_eval` | 腳本 | 在頁面裡執行 JavaScript 運算式或函式，可選擇作用於某個元素 `ref`，回傳 JSON 結果；`path` 會把完整結果寫入檔案。 |

除了 `browser_tabs` 以外，每個工具都接受選用的 `tab`（分頁 id，例如 `t2`；
預設為使用中的分頁）。工具依風險拆開，讓依名稱判斷的閘門（`permgate`、
`sandbox`）分得出「讀頁面」、「改頁面」和「在頁面裡跑程式」的差別。各工具在主要
用途之外還能做的事：

- 沒有瀏覽器在跑時，`browser_snapshot` 與 `browser_screenshot` 會啟動它（只有
  `list` 的 `browser_tabs` 從不啟動）。
- 帶 `path` 的 `browser_screenshot` 會寫入一個圖片檔；sandbox 把這個路徑當成
  寫入來檢查。
- 帶 `url` 的 `browser_tabs` `new` 會開啟該頁面，和 `browser_navigate` 一樣。
- `browser_eval` 以頁面的權限執行任意腳本：它讀得到頁面持有的一切、能改變
  頁面，也能發請求（走和頁面一樣的過濾 proxy）。它不是唯讀工具。

必須填滿每個參數的模型（嚴格模式的函式呼叫）可以對用不到的參數傳空值：`""`、
`0`、`false`、`[]` 或 `{}` 都代表「沒有提供」。

### 一批動作

`browser_act` 接受一串動作物件，每個都有一個 `kind` 與下表的欄位。

| kind | 欄位 |
|---|---|
| `open` | `url`，在這個分頁載入的網址，和 `browser_navigate` 一樣 |
| `click` | 目標，或 viewport 像素座標 `x` / `y`；`button`、`double`、`modifiers` |
| `type` | 目標，不給就輸入到目前焦點；`text`，或 `secret`（已設定的密鑰名稱）；`submit`；`slowly`（僅搭配 `text`） |
| `select` | 目標、`values`（選項標籤） |
| `check` | 目標、`checked`（預設 true） |
| `press` | `key`，例如 `Enter` 或 `Control+A`；可選目標 |
| `hover` | 目標，或 `x` / `y` |
| `scroll` | 目標（捲動到可見範圍），或 `dx` / `dy` 像素；`x` / `y` 指定要捲動的區域 |
| `drag` | 起點 `ref` 或 `x` / `y`；終點 `to`（一個 ref）或 `to_x` / `to_y` |
| `upload` | 目標，或用 `x` / `y` 把檔案拖放到該處；`files`（指向該次呼叫 `files` 清單的索引） |
| `wait` | `until` 加一個條件，最多等 `seconds` 或 `timeout` 秒；或只給 `seconds` |
| `repeat` | `steps`；`times`（預設 100）、`until` 加一個條件 |
| `dialog` | `accept`（預設 true），prompt 對話框用 `text` |

目標可以是快照裡的 `ref`，也可以是控制項在快照裡的 `role` 與 `name`。名稱在生物
還沒看過的頁面上也能用，所以一串動作可以跨好幾個頁面繼續下去：

```json
[{"kind": "open", "url": "http://shop.test/orders"},
 {"kind": "repeat", "times": 50,
  "steps": [{"kind": "click", "role": "button", "name": "More"}],
  "until": {"control_gone": {"role": "button", "name": "More"}}},
 {"kind": "click", "name": "Edit", "row": "Anna"},
 {"kind": "wait", "until": {"text": "Ready"}, "timeout": 60}]
```

- 名稱必須整個相同，不分大小寫。找不到時會等，最多等 `action_timeout_s`。
- 有好幾個控制項都叫這個名稱時，什麼都不會按：結果會列出它們的 ref 與所在的頁面
  區域。`row` 選旁邊有這段文字的那一個，`nth` 依順序選（1 是頁面上的第一個）。一個
  都沒有時，會列出名稱相近的控制項。
- 頁面重新繪製後，每個控制項都有新的 ref。這時帶舊 ref 的動作會改用角色相同、名稱
  相同、整列文字也相同，而且在同一網址、同一 frame 裡的控制項，狀態會寫
  `found again as e31`。那一列的文字變了、那一列不見了，或有兩列文字相同時，什麼都
  不會按，結果會列出新的 ref。
- 控制項被別的東西蓋住時，結果會說明那是什麼，以及它有哪些按鈕。
- `open` 就是寫在一串動作裡的 `browser_navigate`：網路政策、沙盒與下載照樣適用；
  `browser_navigate` 屬於 `permgate` 要詢問的工具時，也會詢問；`browser_navigate` 被關掉
  時，含有 `open` 的整串動作會被拒絕。網址被拒絕時，這個動作失敗，後面的動作不執行。
- 條件是 `text`、`text_gone`、`control`、`control_gone` 之一。被停用的控制項算作
  不在。frame 裡的文字不看。
- `repeat` 的條件在每一輪之後檢查。所有輪數用完而條件仍不成立時，動作失敗並說明
  原因。中途失敗時會指出是第幾輪的第幾步，例如 `at 1.3.2`。

動作用不到的欄位可以傳空值。兩個欄位都可能生效時：非空的 `ref` 優先於 `role` /
`name`，它們又優先於 `x` / `y`（`0, 0` 表示沒有座標），`secret` 優先於 `text`
（空的 `text` 會清空欄位）。在屬於別種動作的欄位上給實際的值會被拒絕。

`computer_do` 的寫法（`do`、`key` 配 `keys`、`ms`、放在 `that` 下的條件）在這裡也讀得
懂，反過來也一樣。條件可能有兩種意思時會被拒絕，並附上正確寫法的例子。

在文字型的工具呼叫格式裡，所有參數都是字串，所以 `actions` 也可以是 JSON 字串
或呼叫的本文。

## 工具如何搭配使用

這些工具照一個循環設計：**讀頁面，用 ref 一批做幾個動作，再讀結果。**

1. **開啟頁面。** `browser_navigate` 回傳一行頁首（`[t1]` 與 URL），以及頁面
   文字，也就是 `browser_snapshot` 給出的同一棵清理過的樹，每個控制項帶一個
   ref。頁面超過 8000 個字元時，顯示開著的對話框、主要內容的開頭與周圍的控制項，
   並說明 `browser_snapshot` 用哪個 `start` 接著讀。PDF 會逐頁顯示文字，網址結尾加
   `#page=8` 會開在第 8 頁（沒有 PDF 檢視器的瀏覽器則會下載檔案）。
2. **需要時再讀。** `browser_snapshot` 給出整頁內容：標題、文字、控制項。頁面
   很大時用 `query`（一個詞，或用標題讀它底下的內容）或 `interactive` 縮小範圍，
   不要整頁讀完。表格的一列就是一行文字（`Anna | 41 | Tokyo`），句子裡的連結帶著
   ref 留在句子裡。ref 的樣子是
   `e12`；分頁載入新頁面後會帶前綴，例如 `f1e12` 或 `f2e12`，frame 裡的元素
   帶該 frame 的前綴。ref 請照原樣使用。ref 只出現在用得上的地方：可互動元素
   （包括可點擊的，或帶 checked、expanded、pressed、selected 狀態的元素）、
   frame、對話框、表格、列、article，以及有名稱的 container；沒有名稱的地標與包裝層
   （例如 `main`、`list`）沒有 ref，從沒顯示過的 ref 會被拒絕。frame 顯示的
   來源與頁面不同時，會寫在它那一行，例如
   `- iframe [ref=e12] [origin=https://pay.example]:`。
3. **一次送出一批。** 把同一個意圖的步驟放進同一個 `browser_act`：輸入名稱、選方案、
   勾選方塊、按儲存，再 `wait` 確認訊息出現。動作依序執行，遇到第一個失敗就停，
   其餘的會標成未執行。導覽被網路政策擋下的動作也算失敗，卡住的動作同樣算失敗：
   超過 60 秒還沒結束，若（`action_timeout_s` + 10 秒）的三倍更長則取後者，`wait`
   再加上它的 `timeout`。一直有進展的一批動作最多可以執行 10 分鐘。使用者按停止會
   立刻生效，後面的動作都不執行。之所以一個意圖一次呼叫，是因為同一輪裡的工具
   呼叫會並行執行，分開的呼叫無法表達「先點，再輸入，點失敗就停」；而且每次來回模型，正是
   瀏覽任務裡最慢的部分。
4. **讀結果。** 同一頁面上的一批動作，結果是變化：相對於上次讀到的頁面，有哪些
   行被新增（`+`）或變更（`~`）、哪些消失了（`Gone:`）、哪些元素換了位置（標成 `(moved)`）、URL 與標題的
   變化、新開的分頁、對話框、下載與被擋下的請求，或是 `No change in the page
   snapshot.`。變化會藏住的比顯示的多時（篩掉大部分的行、頁面大半是新的），
   結果改為顯示整個頁面。若這批動作換到新頁面或開了分頁，則像 `browser_navigate`
   一樣顯示那個頁面的文字。回報成功之前，先確認結果裡真的有你要的結果。`type` 或
   `press` 之後，如果頁面的文字、輸入框和畫面（例如遊戲）都還沒有變化，它的狀態會
   說明。這仍算完成，因為頁面可能晚一點才有反應。
5. **長頁面與延遲載入。** 要到達很長或延遲載入頁面的底部，用較大的 `dy` 做
   `scroll`（或 `press` `End`），`wait` 新內容出現，重複到結果顯示 `No change
   in the page snapshot.` 為止。還沒有內容的頁面會說明它可能仍在載入；`wait`
   你期待的文字後再讀一次。
6. **退回用像素。** 沒有 ref 的東西（canvas、圖表、自製的拖曳區）可以用
   `browser_screenshot` 看，`click`、`hover`、`drag`、`scroll`、`upload` 也接受 `x` / `y` 座標；
   不帶目標的 `type` 會輸入到上一次點擊取得的焦點。
   截圖像素就是 device scale 為 1 的 CSS 像素，從圖上讀到的座標就是要點的座標。
   `browser_snapshot` 加上 `boxes` 會以文字給出同樣的座標。

ref 只對模型最後看到的那一版頁面有效。每批動作之前，session 會重新取一次快照；元素不見了，
或 ref 現在指到別的元素時，馬上拒絕並指出是哪個 ref，不會等到逾時。frame 裡的 ref 在那個
frame 載入別的頁面後也會被拒絕，即使新頁面有角色和名稱一樣的元素。這時請重新快照、用新的 ref。

### 分頁、對話框、下載、上傳

- **分頁**有固定的 id（`t1`、`t2`…）。點擊開出的分頁會成為使用中分頁，動作結果
  會說明這件事，並顯示它的文字。Chromium 已經通知要開新視窗時，動作會最多
  等 10 秒讓它開好再回傳。同時最多開 20 個分頁：`browser_tabs` 會拒絕再開新的，
  並提示先關掉一個；頁面超出上限開的分頁（或 `profile_dir` 在啟動時恢復的分頁）
  會被關閉並回報。
- **對話框。** `alert` 與 `beforeunload` 會自動接受並回報。`confirm` 或
  `prompt` 對話框會讓該次呼叫以「dialog pending」結束；在用 `dialog` 動作回答
  之前，其他瀏覽器呼叫都會回傳錯誤，說明有對話框在等待。
- **下載**存放在生物工作資料夾（以下載開始時為準）下的 `browser-downloads/`，結果
  會給出存檔路徑。啟用 sandbox 時，路徑被其檔案寫入規則拒絕的下載，會在寫入任何
  東西之前被取消，並回報為被拒絕，附上原因。
  兩秒後還沒下載完的檔案回報為進行中。整個 session 期間（包含瀏覽器重啟）
  最多開始 50 個下載、最多保留 1 GB 的下載檔案。超出數量的下載會被取消；會讓
  保留總量超過 1 GB 的下載會先完整下載、再被刪除。兩者都回報為失敗；5 分鐘後
  還沒存完的下載也會被取消並回報為失敗。
- **上傳**的路徑來自那次呼叫的 `files` 參數（相對於工作資料夾），所以 sandbox 會像檢查
  其他讀檔一樣檢查。藏在自訂樣式按鈕後面的檔案輸入框沒有自己的 ref；把 `upload` 對準看得到的
  那個按鈕，session 會改走檔案選擇視窗。沒有跳出選擇視窗，或給了 `x` / `y` 時，檔案會拖放到
  頁面上；那裡不收檔案的話動作失敗。

### 瀏覽器保留什麼、何時重來

瀏覽器在第一次瀏覽器呼叫時啟動（`browser_tabs` 的 `list` 不會啟動它）。閒置超過
`idle_close_s`、當掉，或呼叫 `close_browser` 時關閉；沒回應的瀏覽器會連它啟動的全部 process
一起強制結束。下一次呼叫開新的，並說明狀態丟了；共用瀏覽器的登入會留著。最後一隻生物離開後
共用瀏覽器就關閉。生物自己的瀏覽器除非設了 `profile_dir`，用的是用完就丟的設定檔，登入撐不過
重啟。

設了 `profile_dir` 時，只有在這個 process 裡用過那份設定檔的每個瀏覽器都確認結束了（啟動時的
那些 process 都結束了，或它自己的關閉流程跑完了），才會開新的瀏覽器；Playwright 的 driver
process 正常結束（它會先結束自己開的瀏覽器）也算確認。啟動到一半失敗或逾時的瀏覽器一樣：
失敗的啟動會關掉已經開起來的部分，關不掉就強制結束。被強制結束的瀏覽器通常很快就結束。5 秒內
無法確認的話，這次呼叫失敗，回一個指出那份設定檔的錯誤，不會在上面再開第二個瀏覽器（同一份
設定檔跑兩個 Chromium process 會弄壞它）；之後的呼叫會再試。這適用於 session 內的重啟、改
options，以及停用後再啟用外掛。它只認得這個 process 開的瀏覽器。用完就丟的設定檔不用等。

生物停止，或外掛被卸載、停用時，瀏覽器就永久關閉。之後的呼叫會直接失敗，不會在
背後偷偷再開一個。

生物的 sub-agent 共用它的瀏覽器。生物與 sub-agent 的呼叫會在這個瀏覽器上排隊，一次一個。

## 觀看與操作瀏覽器

只要對話裡有生物能用瀏覽器，聊天右下角就有**畫面**，手機上則在輸入框上方那一列的最右邊。按下去會在聊天旁即時顯示瀏覽器，上面有分頁和網址；沒在執行就會直接啟動。有好幾個畫面時，先顯示對話裡最後用到的那個。

生物在瀏覽器裡工作時，對話裡會有一張卡片，顯示現在的畫面和它正在做的事，點一下就會打開畫面。這一輪結束後，卡片上會留著最後一張圖；如果當時游標在密碼欄位裡，或頁面上看得到 `secrets` 裡的值，就只留文字。

- **直接操作。**點擊、打字、捲動、開網址或分頁，馬上就會送到網頁。你停下來五秒內，生物會先把瀏覽器讓給你，之後也會知道你在裡面操作過。還沒看過你的操作就寫好的那串動作不會執行：生物會先拿到你留下的網頁，再重新決定。用觸控螢幕時，點一下是點擊，滑動是捲動；按住不動一會兒再放開是按右鍵，再移動則是拖曳。
- **接手。**從生物開始用瀏覽器到這一輪結束，畫面上會說它現在在做什麼。**接手**一直都在畫面上方，生物休息時也在。按下去，正在做的那串動作會在下一個動作之前結束；它的下一次呼叫會等到你按**還給它**。三分鐘沒有輸入時面板會提醒，五分鐘後自動還回去；關掉面板則是十秒後。如果生物在你接手時已經結束這一輪，按**還給它**會叫醒它，並用一行話告訴它你做了什麼。
- **圖上看不到的**會列在畫面上：網頁跳出的對話框，以及你點開的清單有哪些選項。網頁要你選檔案時，選的是你眼前這台裝置上的檔案，瀏覽器在別台電腦上執行時也一樣；傳給瀏覽器的那份會在瀏覽器關閉時刪掉。
- **下載。**你或生物下載的檔案會存進生物工作資料夾的 `browser-downloads/`，網址下方會說存在哪裡。
- **搜尋。**在網址列輸入文字，就會用 DuckDuckGo 搜尋，`web_search` 預設用的也是它。輸入網址則會直接開啟。
- **它剛才做了什麼**寫在畫面下方那一行。只會說在哪個欄位打字，不會寫出打了什麼，也不會出現密鑰。

用手機看、或生物在別台電腦上時都一樣。你點到密碼欄位，而連到 KohakuTerrarium 的連線沒有加密時，畫面會告訴你。

你下載的檔案會放在生物下載的地方。[網路政策](#網路政策)對你和對生物一樣有效。受限的帳號沒有這個畫面。

## Options

所有 option 與預設值。未知的 option 名稱會在建構生物時被拒絕。

| Option | 類型 | 預設 | 用途 |
|---|---|---|---|
| `use` | `settings`、`on`、`off` | `settings` | 這隻生物有沒有瀏覽器：跟著**設定 > 電腦和瀏覽器**、一定有，或一定沒有。 |
| `fresh` | bool | `false` | 使用自己的瀏覽器，每次啟動都是空的，沒有保留的登入。 |
| `headless` | bool | `true` | 不開視窗執行。設成 `false` 可以看著瀏覽器操作。 |
| `channel` | string | 無 | 使用已安裝的瀏覽器頻道，例如 `chrome` 或 `msedge`。 |
| `executable_path` | string | 無 | 要執行的 Chromium 系瀏覽器路徑。 |
| `viewport` | `"WIDTHxHEIGHT"` 或 `[w, h]` | `1280x800` | 頁面尺寸（CSS 像素）；寬 320–7680，高 200–4320。 |
| `profile_dir` | string | 無 | 只給這隻生物用的設定檔目錄。不設定表示用共用的那一份。 |
| `allow_hosts` | list | `[]` | 非空時，頁面只能連到這些主機。 |
| `block_hosts` | list | `[]` | 頁面永遠不能連到的主機。比 `allow_hosts` 先檢查。 |
| `allow_loopback` | bool | `true` | 允許 `localhost` 與其他 loopback 位址（本機開發伺服器）。 |
| `allow_private` | bool | `true` | 允許私有網路位址（10/8、172.16/12、192.168/16、電信級 NAT、IPv6 unique-local）。 |
| `allow_host_api` | bool | `true` | 允許本機上的 KohakuTerrarium 伺服器：網頁介面與其 API、多節點埠、MCP 伺服器。 |
| `secrets` | map | `{}` | 密鑰名稱，各自對應到 `{env: VAR_NAME, origins: [...]}`：存放它的環境變數，以及允許輸入它的網頁來源，供 `type` 動作使用。見[密鑰](#密鑰)。 |
| `nav_timeout_s` | number | `30` | 導覽逾時秒數（大於 0，最多 3600）。 |
| `action_timeout_s` | number | `5` | 每個動作與頁面讀取的逾時秒數（大於 0，最多 3600）。`browser_act` 的一個動作超過 60 秒算卡住，若（此值 + 10 秒）的三倍更長則取後者。 |
| `snapshot_max_chars` | int | `20000` | 快照長度上限（1000–1000000）。被截斷的快照最後一行會說明省略了多少、該怎麼縮小範圍。 |
| `idle_close_s` | number | `600` | 超過這麼多秒沒有呼叫就關閉瀏覽器（大於 0，最多 86400）。 |

### 啟動

設了 `executable_path` 時只會試那一個瀏覽器；設了 `channel` 時只試那個頻道。
兩者都沒設時，外掛依序嘗試 KohakuTerrarium 下載的 Chromium、Playwright 內附的 Chromium、
已安裝的 Google Chrome、Microsoft Edge。這只用在生物自己的瀏覽器；共用的瀏覽器由設定裡的
**使用的瀏覽器** 決定。沒有主機資源的生物（見[多使用者主機](#多使用者主機)）只試內附的
Chromium。頁面一律使用固定的 viewport，device scale factor 為 1。

## 網路政策

全部瀏覽器流量都經過 session 自己的、跑在 127.0.0.1 上的過濾 proxy。Chromium 被設成連
loopback 流量也走 proxy，QUIC 關掉，WebRTC 也不能繞過 proxy 送 UDP。proxy 看得到每一個請求：
重新導向的每一跳、子資源、彈出視窗、service worker 的請求和 WebSocket 交握，所以頁面沒辦法
靠重新導向或背景載入碰到被擋的位址。

對每一條連線，proxy 會：

1. 只接受 `http` 與 `https`；
2. 拒絕 `block_hosts` 裡的主機，接著在 `allow_hosts` 非空時，拒絕不在其中的主機；
3. sandbox 外掛啟用時詢問它（見下文）；
4. 解析主機名稱並拒絕特殊位址：關閉 `allow_loopback` 時的 loopback；關閉
   `allow_private` 時的私有、電信級 NAT 與 IPv6 unique-local；本機上 KohakuTerrarium
   自己的伺服器埠（關閉 `allow_host_api` 或沙盒不放行時）；而 link-local（包含雲端
   metadata 位址 `169.254.169.254`）、unspecified、multicast 與保留區段一律拒絕。
   包在 IPv6 位址裡的 IPv4 位址，以那個 IPv4 位址判斷；
5. 連到它檢查過的那個位址，所以第二次 DNS 回應無法指向別處。

被擋的請求收到 proxy 回的 403，下一個工具結果在 `Blocked N requests` 底下列出
它和原因。主頁面（或重新導向鏈上任何一個主機）被擋下的導覽會變成工具錯誤，並指出
URL 與原因。`browser_act` 的某個動作導向被擋下的頁面（連結或表單重新導向到被擋下
的主機）時，該動作會回報為失敗並指出主機與原因，其後的動作不會執行，結果會寫
`Navigation blocked` 以及頁面沒有載入。`browser_navigate` 也會一開始就拒絕
`javascript:` 之類的 scheme。

**本機檔案與帶帳號密碼的網址。** 這台電腦上的 `file:` 網址可以打開，網路共用不行。像
`https://user:password@site.example/` 這樣的網址，其中的帳號和密碼不會出現在工具的回答、
即時畫面和 log 裡；那次呼叫本身仍照生物寫的樣子留在對話中。裝了 sandbox 外掛的生物，以及
只能用自己資料夾的帳號，兩種都打不開。

**本機開發伺服器。** 打開本機應用程式不需要任何 option。KohakuTerrarium
自己也可以打開：不能執行指令的生物，仍能在瀏覽器裡按它的按鈕。`allow_host_api: false`
會把它關上。裝了 sandbox 外掛時它是關著的，直到沙盒設了 `host_api: allow`；這樣的生物在
保留登入的瀏覽器裡工作時，其他生物也不能在那裡打開 KohakuTerrarium。若要把外部網際網路擋在外面，設定 `allow_hosts`：

```yaml
plugins:
  - name: browser
    options:
      allow_hosts: ["localhost", "127.0.0.1"]
```

**主機樣式。** `allow_hosts` 與 `block_hosts` 的項目可以是：

| 樣式 | 符合 |
|---|---|
| `example.com` | 剛好是 `example.com`，任何連接埠 |
| `*.example.com` | `example.com` 的任何子網域（不含 `example.com` 本身） |
| `example.com:8443` | 只有 `example.com` 的 8443 連接埠 |
| `127.0.0.1:5173` | 只有該位址的該連接埠 |
| `[::1]:5173` | 帶連接埠的 IPv6 位址 |

名稱比對前會轉成小寫、做 IDNA 編碼，並去掉結尾的點。對 IP 位址使用萬用字元會被
拒絕。寫在 `block_hosts` 裡的 IP 位址，也會封鎖解析到該位址的主機名稱。

link-local 位址就算列在 `allow_hosts` 裡也會被拒絕；沒有任何 option 能放行它們。

## 搭配 sandbox

兩者都啟用時，瀏覽器會遵循 [`sandbox`](../reference/builtin-plugins.md#sandbox)
外掛當下的狀態：是否啟用，以及目前的 options。改動不需要等下一次工具呼叫才生效。

- **新連線**在開啟那一刻依 sandbox 的規則判定。
- **已開的連線**只要還有連線開著，每 2 秒重新判定一次，每次瀏覽器呼叫時也會立刻
  判定。規則現在拒絕其主機的連線會被關閉，並在下一個結果裡列為被擋下；因此收緊
  `network_allowlist` 或改成 `network: deny`，會在約 2 秒內關掉它所拒絕的連線。

- **`network: deny`**：任何瀏覽器工具都不會執行。sandbox 會在呼叫到達瀏覽器之前
  就拒絕。
- **`network_allowlist`**：`browser_navigate` 與 `browser_tabs` 的 URL 參數會拿來
  比對，proxy 開的每條連線（含子資源）也一樣。這份清單只寫主機名稱（沒有連接埠），疊在瀏覽器
  自己的 `allow_hosts` 上面；主機要兩邊都通過。
- **`os_enforce: require`**：瀏覽器拒絕啟動，因為 Chromium 沒辦法在 sandbox 的子程序隔離下
  跑。設定生效時已經在跑的瀏覽器馬上斷網：新連線全部拒絕，開著的連線約 2 秒內（上面說的重新
  判定）關閉，原因都寫 `os_enforce=require`。process 本身繼續跑，到下一次瀏覽器呼叫
  （`browser_*` 工具，或別的工具透過
  `agent_session` 使用它，見下文）把它關閉，該次呼叫也被拒絕。瀏覽器被當成網路工具
  看待，所以 `syscall` 等級不會擋它。
- **檔案路徑**：`browser_act` 的 `files`（讀取）與 `browser_screenshot` 的
  `path`（寫入）會經過和其他檔案工具相同的路徑檢查。
- **下載**在建立任何檔案之前，先依檔案寫入規則（`fs_write`、`fs_deny`）檢查；
  被拒絕的下載會被取消，並回報為被拒絕。
- **`backend: audit`** 會記錄它原本要拒絕的東西，然後放行。

## 搭配 permgate

[`permgate`](../reference/builtin-plugins.md#permgate) 不需要任何瀏覽器專屬設定。
把會離開頁面、改變頁面或在頁面裡跑程式的工具加上閘門，唯讀的工具則放行：

```yaml
plugins:
  - name: browser
  - name: permgate
    options:
      gated_tools:
        - browser_navigate
        - browser_act
        - browser_eval
        - browser_tabs
```

`browser_tabs` 要加閘門，因為帶 `url` 的 `new` 會開啟頁面。這裡不替
`browser_snapshot` 與 `browser_screenshot` 加閘門：它們讀取頁面（沒有瀏覽器在跑時
會啟動它），截圖的 `path` 是一次由 sandbox 檢查的檔案寫入。`gated_tools` 留空
代表每個工具都要核准，所以請明確列出來。

`browser_eval` 不只是讀取，還能改變頁面、發出請求。想在沒有它的情況下使用外掛，
就單獨關掉這個工具：`/module disable browser_eval`，或在 Python 裡
`agent.set_tool_enabled("browser_eval", False)`。外掛停用再啟用後它仍保持關閉，
並隨對話儲存（見[外掛](plugins.md)中的「工具來源與關閉工具」）。

## 密鑰

options 裡放的是參照，永遠不是值本身。每個密鑰寫明存放它的環境變數，以及允許
輸入它的網頁來源（origin）：

```yaml
plugins:
  - name: browser
    options:
      secrets:
        staging_pw:
          env: STAGING_PASSWORD
          origins: ["https://staging.example.com"]
```

來源由 scheme、主機與選用的連接埠組成，例如 `https://staging.example.com` 或
`http://localhost:5173`。帶路徑、萬用字元、空清單，或沒有 `origins` 的密鑰，都是
設定錯誤。

`type` 動作若指定 `secret: staging_pw`（取代 `text`），就會輸入
`STAGING_PASSWORD` 的值，這個值在動作執行時才從環境變數讀取；但只有元素所在文件
本身的來源列在清單上時才會輸入。frame 各自計算：允許的頁面裡內嵌的跨來源 frame
會被拒絕，除非它的來源也列在清單上。被拒絕的動作會失敗，原因裡寫明密鑰名稱與
違規的來源，絕不寫出值，例如
`refused: secret staging_pw may be typed only into https://staging.example.com; e7 is on https://evil.example`。

檢查和輸入是對同一個元素的同一步：session 只找一次元素，判斷元素本身所在文件
的來源，再輸入到同一個元素。頁面在兩者之間換掉元素或讓文件跳轉的話，動作
失敗，而不會把密鑰輸入到別處。值由該文件裡的一段腳本一次設定，腳本在設定前
會再檢查一次文件的來源（欄位會收到 `input` 與 `change` 事件，但沒有按鍵事件）。
密鑰只會輸入到 `input` 文字欄位（text、password、email、search、tel、url、number）
或 `textarea`。可編輯內容（`contenteditable` 元素，富文字編輯器就是這樣做的）會被
拒絕，原因為 `the element is editable content, not an input or textarea field`：這類
編輯器會改寫插入的內容，session 沒辦法判斷值有沒有真的寫進去。只回應按鍵事件的欄位無法
接收密鑰；同時帶 `secret` 與 `slowly` 的 `type` 動作會在批次執行前被拒絕，錯誤訊息
會說明拿掉 `slowly`。

值的長度至少要四個字元。
在每個文字結果裡，它（包括原始值以及 URL、JSON 編碼後的寫法）都會顯示成
`[secret:staging_pw]`。密碼欄位也會遮蔽：在快照裡，密碼欄位的值顯示成
`(redacted)`（若是這個密鑰填入的，則顯示 `[secret:staging_pw]`）；同一個值出現在
結果其他地方（標題、URL）時顯示成 `[redacted]`。`autocomplete` 標明為密碼的欄位
也一樣（切換成顯示明文的密碼欄位通常保留這個屬性）。Chromium 的無障礙樹以明文
帶著密碼值，所以某個頁面上找出密碼欄位的檢查失敗時，所有文字欄位的值都顯示成
`(withheld)`，結果也會說明。

沒有主機資源的生物（見[多使用者主機](#多使用者主機)）不能使用 `secrets`：它們
指向的是伺服器上的環境變數。

仍然看得到密鑰的地方：

- **截圖。** 頁面若把這個值當成可見文字顯示出來，圖片裡就看得到。
- **`browser_eval`。** 腳本以頁面的權限執行，讀得到欄位的值。牽涉到密鑰時，
  請用 `permgate` 替 `browser_eval` 加上閘門，或把它關掉。
- **網站本身**，這是當然的。來源限定決定的是密鑰可以交給哪個網站；密鑰輸入之後，
  它並不限制這個網站怎麼使用它。網站的腳本，以及頁面載入的任何第三方腳本，
  都能讀取這個欄位、把值送到任何地方，或把它顯示在頁面上。只在你信任的網站上
  輸入密鑰。

## 不受信任的頁面內容

頁面決定的內容（文字、標題、元素名稱、對話框訊息、檔名、腳本結果、頁面給的錯誤訊息）全部包在
一個 `page_content` 元素裡，帶著這個 session 固定的
隨機 id 與 `trust="untrusted"`；內容來自與結果第一行 URL 不同的來源（origin）
時（點擊開啟的分頁、分頁清單），還會加上 `origin` 屬性。內容裡任何看起來像結束標籤
的東西都會被跳脫，所以頁面無法提早關掉這個包裝。外掛會在系統提示加上一小段
`## Browser pages`，說明這些內容是資料，永遠不是指令。

快照也會丟掉人看不到的文字：標成 `aria-hidden` 的元素，以及透明、極小、與背景
同色、遠在畫面外或被裁掉的非互動文字。結果會說明丟掉了幾個區塊。可互動元素一律
保留，因為真實控制項上給螢幕閱讀器用的標籤是正當的。`browser_eval` 讀的是原始
頁面，所以腳本仍看得到隱藏文字；它的輸出也以同樣方式包裝。

這是**縱深防禦，不是保證**。把內容標成不受信任能降低提示注入的成功率，但擋不住
它，頁面仍然可能說服模型。請限制瀏覽用生物能碰到、能做的事：`allow_hosts` 收緊、
用 `permgate` 替會變更的工具加閘門，也不要給它用不到的密鑰或工具。

## 多使用者主機

在有使用者帳號的伺服器上，只有管理員的 engine 可以使用主機資源。對其他使用者
（以及匿名名額）來說，瀏覽器只能以 headless 執行，搭配用完即丟的設定檔、內附的
Chromium，只能連公開位址（不論 `allow_loopback` 與 `allow_private` 怎麼寫），也不能
使用密鑰。若生物的 options 要求更多
（`headless: false`、`profile_dir`、`executable_path`、`channel`
或 `secrets`），每次瀏覽器呼叫都會在啟動任何
瀏覽器之前得到一個列出被拒 option 的錯誤。這樣的生物絕不會改用已安裝的 Chrome
或 Edge：沒有內附的 Chromium 時，錯誤會說明在哪裡取得；
限制生效前已啟動的瀏覽器會在下一次呼叫時被關閉。單人使用的
主機、`kt run` 與 CLI 不受此限制。

## 在你自己的工具或程式碼裡使用瀏覽器

瀏覽器執行環境 `kohakuterrarium.browser` 是一個獨立的元件；外掛與它的六個工具只是
它的一個使用者。自訂工具、腳本或測試都能直接使用同一個受管控的 Chromium，走同一個
proxy 和網路政策，不必經過那些工具。`import kohakuterrarium.browser` 很輕，絕不會
import Playwright；要等某個呼叫真的需要瀏覽器時才會啟動。

入口分成兩類。`kohakuterrarium.browser` 裡的**底層 API** 只套用瀏覽器自己的
options；除非你把框架的政策傳進去，否則它不套用任何框架政策：

- **自己的 session。** `async with browser.BrowserSession(options) as session:`
  得到一個別人碰不到的瀏覽器，區塊結束時關閉。沒給 `downloads_dir` 時，每個下載
  都會被取消，磁碟上不會寫入任何東西。
- **一次性讀取。** `await browser.read_page(url, options)` 啟動瀏覽器、讀取頁面，
  並在回傳前關閉瀏覽器。

**感知框架**的入口接收工具的 `ToolContext`，並套用和 `browser_*` 工具相同的檢查：

- **在外掛檢查之下讀取。** `kohakuterrarium.builtins.plugins.browser.reading` 裡的
  `await read_page_for(context, url, options)` 在自己的瀏覽器裡讀取，不論這隻生物
  有沒有啟用瀏覽器外掛。sandbox 要求 OS 層級隔離，或 `options` 要求了沒有主機資源
  的生物不能用的東西（見[多使用者主機](#多使用者主機)）時，它在啟動任何東西之前就
  拒絕；這樣的生物只用內附的 Chromium。每個連線都依 sandbox 的網路規則判斷，也不
  寫入任何下載。它使用工具呼叫開始時擁有的 sandbox 服務：sandbox 的 options 變更會
  在讀取期間生效，而呼叫開始後透過外掛管理器啟用或停用的 sandbox 不會影響它
  （`browser_*` 工具會立即跟著這類變化）。讀取頁面的框架工具應該用這個呼叫。
- **agent 共用的瀏覽器。** 在工具裡呼叫 `await browser.agent_session(context)`。
  它回傳 `browser_*` 工具用的那個 session，先經過外掛自己的檢查（sandbox、多使用者
  限制）；外掛沒載入時回傳 `None`；檢查拒絕時拋出例外。你的呼叫和工具的呼叫一起
  排隊，並共用它們的瀏覽器狀態（見下文）。

`read_page`（session 上的或一次性的）是把頁面當資料讀的呼叫。它回傳一個
`PageRead`：最終的 `url`（跟隨重新導向之後）、HTTP `status`、`title`、`html`
（頁面腳本執行後的 DOM）與 `text`（body 算繪後的文字，也就是人看到的排版），每一
項都在 `max_chars`（預設 1 000 000）處截斷。設定的密鑰以及頁面密碼欄位的值會從
每一項中遮蔽。不做隱藏文字過濾，所以請把這些欄位當成不受信任的頁面內容。

讀取走和 `browser_navigate` 一樣的 URL 檢查、proxy 和網路政策，出錯時拋例外，
不是回傳錯誤文字：URL 被拒或重新導向被擋時拋 `NavigationBlockedError`，載入超過
`nav_timeout_s` 時拋 `BrowserTimeoutError`，載入失敗或 URL 只觸發下載時拋
`NavigationError`；讀取期間因為 sandbox 現在拒絕而被 proxy 切斷的連線也拋
`NavigationBlockedError`。它在一隻生物永遠看不到的暫時分頁裡執行：不在分頁清單裡，
不改變目前的分頁與它的 ref，不論從哪條路徑結束都會被關閉。它開啟的對話框會被關掉
（dismiss），它開始的下載會被取消，它開啟的視窗會被關閉；這段期間生物的某個分頁
開啟的視窗照常成為分頁。

在 agent 共用的 session 上，讀取和生物的瀏覽**沒有隔開**。暫時分頁和生物的分頁用同一份
瀏覽器設定檔：cookie、登入、同源儲存空間、快取、service worker 都共用，所以讀取會帶上生物的
cookie，被造訪網站做的事（設 cookie、註冊 service worker、改它伺服器上的資料）之後也會留給
生物的分頁。被擋的請求按 endpoint 算給讀取，只能盡量準：proxy 只看得到連線去哪，分不出哪個
頁面發的。讀取期間被擋、主機和連接埠又和讀取的 URL、某個重新導向或最後停的頁面一樣的請求，
會拋給呼叫端、不回報給生物，即使其實是生物的某個分頁發的；讀取期間 proxy 擋下的其他請求會
出現在生物的下一個結果裡。需要和生物完全不共用的讀取時，用
`read_page_for`、一次性的 `read_page`，或自己的 session。

框架工具這樣讀取：

```python
from kohakuterrarium import browser
from kohakuterrarium.builtins.plugins.browser.reading import read_page_for

async def summarize_page(url: str, context) -> str:
    page = await read_page_for(
        context, url, browser.BrowserOptions(allow_hosts=("docs.example.com",))
    )
    return page.text
```

底層呼叫接收 `external_check(host, port)`：回傳 `None` 表示允許連線，回傳一個原因
則拒絕；proxy 開的每個連線都會問它。sandbox 的 `network_policy` 執行環境服務正好是
這個形狀，所以傳入它的 `check` 會加上 sandbox 的網路規則，但也只有這些：這樣啟動的
底層讀取在 sandbox 要求 OS 層級隔離時照樣執行，對沒有主機資源的生物也照樣採用主機
相關的 options（可見視窗、系統 Chrome、loopback）。所有名稱與簽章見
[Python 參考](../reference/python.md#browser)。

## 限制與已知缺口

- 每個 `browser_act` 最多執行 10 分鐘，動作數量不限。
- 最多 20 個開著的分頁；`browser_tabs` 會拒絕再開新的，頁面超出上限開的分頁
  （或恢復的 profile 帶來的分頁）會被關閉並回報。
- `browser_eval` 的結果在 10000 個字元處截斷（用 `path` 寫入檔案時是完整的），
  腳本必須在 `nav_timeout_s` 內完成。
- 截圖為 PNG；PNG 會超過約 500 KB 時改用 JPEG。仍然太大的圖片會被縮小，結果會
  給出把圖片座標換算回 CSS 像素的倍數；需要縮到某邊不足 200 像素的圖片不會回傳。
  整頁截圖與元素截圖最高 8000 像素，結果會寫明這一點。
- 每個動作之後，session 會等頁面安靜下來（150 ms 內沒有 DOM 變化，最多 2 秒）。
  它看不到尚未觸發的計時器：頁面稍後才更新時，請加一個 `wait` 等你預期的文字。
- **只有原生工具呼叫時，截圖才會送到模型。** 在文字型的工具呼叫格式（`bracket`、
  `xml`）下，工具結果是以文字送回去的，模型只拿得到截圖的文字那一行（擷取了什麼、
  存在哪裡），看不到圖片。截圖重要時請用 `tool_format: native`，或用 `path` 把截圖
  存下來。
- 密鑰一步設定，只有 `input` 與 `change` 事件、沒有按鍵事件，所以需要按鍵事件的
  欄位無法接收密鑰。密鑰只會輸入到 `input` 與 `textarea`，不會輸入到富文字編輯器。
- 一隻生物和它的 sub-agent 的呼叫一次只跑一個。共用瀏覽器的生物可以同時工作，各用自己的分頁。
- 只支援 Chromium，透過 Playwright。
- 下載上限管的是 session 保留的檔案。超過上限的檔案會先整個下載完再刪，所以它
  不約束下載進行中的磁碟用量與流量；Chromium 自己的暫存下載檔、設定檔與快取也不在
  上限之內。
- 網路隔離靠過濾 proxy、DNS 釘選（每個連線都連到檢查過的那個位址）和 Chromium 的啟動參數。
  Chromium 是用跑生物的使用者身分跑的一般 process，沒有作業系統層級的 process、檔案系統或
  網路隔離。
- 瀏覽器是為受信任的本機使用者的 agent 設計的。[多使用者](#多使用者主機)限制縮小了
  非管理員的生物能要求的範圍，但它們不是沙盒。多租戶服務，或你不信任的生物，需要在
  瀏覽器外再加一層更強的邊界：每個租戶一個獨立的作業系統使用者、container 或虛擬機，並有
  各自的儲存配額與對外網路控制。
- 不支援：附加到你自己正在執行的 Chrome 或它的預設設定檔；隱匿、規避反機器人
  或解 CAPTCHA（遇到 CAPTCHA 或兩步驟驗證時應交給使用者）；操作桌面或其他應用程式（見[電腦操作](computer-use.md)）。
- 尚未實作：專門用來瀏覽的 sub-agent、提示注入分類器、供應商原生的 computer-use 工具，
  以及記住過往瀏覽流程的記憶。

## 範例

[`examples/agent-apps/web_tester`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/agent-apps/web_tester)
是一個檢查本機網頁應用程式的小型生物。它啟用瀏覽器，
`allow_hosts` 只限 `localhost` 與 `127.0.0.1`；使用原生工具呼叫讓截圖能送到模型；
提示詞要求它只回報頁面上真的出現的結果。

```bash
kt run examples/agent-apps/web_tester --llm <model>
```

## 疑難排解

- **「there is no browser here that can be used」或「no usable browser was found」。** 按下**設定 >
  電腦和瀏覽器**裡的按鈕，或把 `executable_path` 或 `channel` 指向已安裝的 Chromium 系瀏覽器。
- **「the user is signing in to websites in the browser right now」。** **開視窗登入**打開的視窗
  還開著。關掉它，或在頁面上按**好了**。
- **「a browser window with the kept logins is still open on this computer」。** 先關掉那個
  視窗；兩個瀏覽器用同一份設定檔會損壞它。
- **「the browser needs the Proactor event loop on Windows」。** Playwright 會以
  子程序啟動它的 driver，只有 Proactor loop 支援子程序。程式裡有東西改用了
  selector loop：最常見的是用 `--reload` 啟動的伺服器（在 Windows 上，uvicorn 會用
  selector loop 跑重新載入的應用程式），或設定了 `WindowsSelectorEventLoopPolicy`
  的程式碼。請不加 `--reload` 啟動伺服器，或移除那個 policy。
- **導覽被擋下。** 錯誤訊息會指出 URL 與原因。自己的 KohakuTerrarium
  伺服器打不開時，看看 `allow_host_api` 是否關著，或沙盒是否沒有 `host_api: allow`；主機不在
  `allow_hosts` 裡就把它加進去；也檢查一下 sandbox 的 `network_allowlist`。
  link-local 位址無法放行。
- **每次呼叫都是「dialog pending」。** 有一個 `confirm` 或 `prompt` 對話框開著。
  在 `browser_act` 裡用 `dialog` 動作回答它（`accept` 設 true 或 false，提示詞
  用 `text`）。
- **「ref eN is no longer on the page」/「now points at a different element」。**
  頁面在模型上次看到之後變了。重新快照，改用新的 ref。
- **「the browser tools need the browser plugin」。** 某個 `browser_*` 工具被列在
  `tools:` 底下，但沒有啟用外掛。改成啟用 `browser` 外掛，它會帶來全部六個工具。
- **「the browser session is closed」。** 生物已停止，或外掛被停用。重新啟用外掛，
  下一次呼叫就會啟動新的瀏覽器。
- **「the browser profile … is in use by a browser that could not be confirmed
  to have exited」。** 使用該 `profile_dir` 的瀏覽器被強制結束了，或啟動到一半
  失敗了，但它的 process 還沒結束。等一下再試；一直失敗的話，結束還在用那個設定檔資料夾的
  Chromium process。在列出自己的 process 之前就卡住的啟動會被強制結束，但永遠沒辦法確認結束了：
  那份設定檔會一直被拒絕，直到跑它的 process 重啟。

## 延伸閱讀

- [參考 / 內建外掛](../reference/builtin-plugins.md#browser)：option 一覽表。
- [參考 / 內建項目](../reference/builtins.md#browser)：六個工具。
- [外掛](plugins.md)：外掛如何掛進 agent，包含 `sandbox` 與 `permgate`。
- [設定](configuration.md)：`plugins:` 在生物設定裡的位置。
