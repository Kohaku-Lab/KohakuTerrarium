---
title: UI 擴充
summary: 讓套件、外掛、工具或觸發器在網頁介面裡有自己的 UI。
tags:
  - guides
  - extending
  - frontend
---

# UI 擴充

任何模組都能有自己的網頁介面：**套件**、**外掛**、**工具**或**觸發器**。介面插在固定的掛載點，每個元件都用同一套 SDK 呼叫 `useOwner()`，和**自己的擁有者**溝通。不管擁有者是哪一種，元件的程式碼都一樣。

這一頁包括：

1. [掛載點與擁有者](#掛載點與擁有者)
2. [`ui:` manifest 欄位](#ui-manifest-欄位)
3. [撰寫前端部分](#撰寫前端部分)
4. [撰寫擁有者這一側](#撰寫擁有者這一側)
5. [擁有者的 RPC 與推送協定](#擁有者的-rpc-與推送協定)
6. [載入、資源與安全](#載入資源與安全)
7. [開發流程](#開發流程)
8. [範例：會看對話狀態的虛擬寵物](#範例會看對話狀態的虛擬寵物)
9. [內建的貢獻](#內建的貢獻)

## 掛載點與擁有者

| 掛載類型（`kind:`） | 顯示在哪裡 | 擁有者類型 | 範圍 |
|---|---|---|---|
| `settings` | 設定裡的一個區段 | `package` | 整個主機 |
| `tab` | 工作區分頁（新分頁選單） | `package` | 整個主機 |
| `rail` | 左側欄裡的一組 | `package` | 整個主機 |
| `panel` | 對話 dock 裡的面板：放在它的 **More** 選單，或有自己的按鈕（`dock: true`） | `plugin` | 一隻生物 |
| `tool-renderer` | 取代聊天裡那個工具的呼叫／結果區塊內容 | `tool` | 一隻生物 |
| `trigger-renderer` | 取代聊天裡那個觸發器的事件區塊內容 | `trigger` | 一隻生物 |
| `widget` | 繪製 renderer id 等於這項貢獻 `renderer` 的每個聊天小工具 | 任何 | 小工具打開的地方 |
| `command` | 搜尋（Ctrl+K）裡的一個指令，可附組合鍵 | `package` | 整個主機 |
| `overlay` | 浮在整個應用上方的視窗，每一頁都在，瀏覽器與桌面應用都一樣 | `package` | 整個主機 |
| `status-item` | 對話頂端列的一段 | `package` | 整個主機 |
| `message-renderer` | 取代助理回答裡以它的 `renderer` id 命名、已結束的程式碼圍欄 | 任何 | 畫出回答的地方 |
| `message-decorator` | 訊息上方或下方的額外顯示，在文字之外 | `package` | 整個主機 |
| `file-view` | 工作區檔案的唯讀檢視，依檔名樣式選用，和程式碼編輯器並存 | `package` | 整個主機 |
| `graph-badge` | 圖節點（生物、頻道或群組）上的小元件 | `package` | 整個主機 |
| `graph-panel` | 圖節點詳細資料的一段 | `package` | 整個主機 |
| `tray-item` | 桌面應用系統匣選單的一項 | `package` | 整個主機 |
| `notification-channel` | 有事需要使用者時收到通知的處理函式 | `package` | 整個主機 |
| `voice-recognizer` | 在瀏覽器裡執行的語音辨識器，在語音設定中提供 | `package` | 整個主機 |
| `action` | 訊息、輸入框、分頁、側欄項目、檔案、圖節點或連線上的按鈕或選單項 | `package` | 整個主機 |

`panel` 只在**聚焦的生物載入並啟用那個外掛**時顯示，否則什麼都不畫。工具與觸發器的渲染器會畫出先前與進行中的區塊。兩個套件為同一個工具提供渲染器時，先註冊的那個生效，另一個會寫在瀏覽器 console。

`widget` 貢獻在 `renderer:` 寫出它提供的 renderer id（帶點的 id，例如 `board.grid`；`kt.` 與 `mcp.` 前綴保留）。每個宣告過的小工具渲染器都會在 client 的 `client_hello` 告訴後端，所以需要它的工具會變成可見。

擁有者寫成 `<kind>:<name>`：

- `package:<pkg>`（或只寫 `package`）：套件自己。套件不能聲稱是另一個套件。
- `plugin:<plugin name>`、`tool:<tool name>`、`trigger:<trigger id>`：在生物上執行的模組。觸發器也可以用類別屬性 `ui_name` 對應。

## `ui:` manifest 欄位

```yaml
# kohaku.yaml
ui:
  sdk: ">=1,<2"                 # required SDK range (default ">=1,<2")
  root: ui                      # folder that is served (default "ui")
  entry: ui/index.js            # ESM module; default export register(kt)
  frame: ui/frame.html          # page of `isolation: frame` contributions
  styles: [ui/style.css]        # optional stylesheets
  i18n:                         # optional message bundles (JSON)
    en: ui/i18n/en.json
  handler: my_pkg.ui:PackageUI  # optional package owner class
  api: my_pkg.api:router        # optional raw-route fallback (APIRouter / FastAPI)
  node: my_pkg.node             # optional module whose functions run beside the creatures
  contributes:
    - kind: settings            # settings | tab | rail | panel | tool-renderer | trigger-renderer | widget | overlay | command | status-item | action | message-renderer | message-decorator | file-view | graph-badge | graph-panel | tray-item | notification-channel | voice-recognizer
      id: login                 # [a-z0-9][a-z0-9._-]*, unique in the package
      label: "QQ Bot"
      owner: package            # default for settings / tab / rail
      icon: i-carbon-chat       # optional UnoCSS icon class
      description: ""           # optional
      order: 100                # optional sort order
      minDensity: compact       # compact | regular (tabs)
      isolation: inline         # inline | frame (see "Frame isolation")
    - kind: panel
      id: chats
      label: "QQ chats"
      owner: plugin:qq_feed     # required for panel / renderers
```

規則（檢查時不匯入套件的程式碼）：

- `root` 解析符號連結之後必須在套件裡面；`entry`、`styles` 與 `i18n` 的路徑必須在 `root` 裡面。送出的檔案會對兩者都檢查。
- 只要有 `inline` 的貢獻就必須有 `entry`；只要有 `isolation: frame` 的貢獻就必須有 `frame`（而且在 `root` 裡面）。
- `plugin:` / `tool:` / `trigger:` 擁有者必須是這個套件自己的 manifest 在 `plugins:` / `tools:` / `triggers:` 欄位宣告的模組。（隨網頁介面附帶的內建貢獻例外。）
- `sdk` 是以逗號分隔的 `>= <= > < = ^ ~` 比較式清單。
- 無效的區塊只讓那個套件標為損壞；錯誤顯示在資源庫，那個套件的介面不會載入。

`isolation: frame` 把貢獻當成網頁，在沙盒 iframe 裡執行；見[框架隔離](#框架隔離)。

## 撰寫前端部分

入口模組是普通的 ESM。`vue`、`element-plus` 與 `@kohakuterrarium/ui-sdk` 的裸匯入會透過頁面的 import map 指到網頁介面自己的 Vue 實例與 SDK，所以不需要打包工具，`template:` 字串也能用（模板編譯器在第一次使用時載入）。

```js
import { defineExtension, useOwner } from "@kohakuterrarium/ui-sdk"

const Panel = {
  setup() {
    const owner = useOwner()
    return { owner, reset: () => owner.call("reset") }
  },
  template: `<div>Turns: {{ owner.state.value?.turns ?? 0 }}
    <button @click="reset">Reset</button></div>`,
}

export default defineExtension((kt) => {
  kt.registerPanel("chats", Panel)
})
```

下面以 `kt.` 開頭的片段，都寫在這個函式裡面。

### `kt` 物件（傳給 `register(kt)`）

| 成員 | 用途 |
|---|---|
| `kt.package`、`kt.sdkVersion` | 身分 |
| `kt.signal` | 釋放時取消的 AbortSignal；用於非同步的初始化。太晚註冊的貢獻會被忽略。 |
| `kt.onDispose(callback)` | 註冊同步的清理工作，在套件卸載、重新載入、切換主機或註冊失敗時執行。回傳取消註冊的函式。釋放之後才註冊的 callback 會立刻執行。 |
| `registerTab / registerPanel / registerRailGroup / registerSettingsSection / registerToolRenderer / registerTriggerRenderer / registerWidgetRenderer (id, component, options?)` | 為宣告過的貢獻提供元件。沒宣告的 id 會當場加入；這時屬於執行期模組的類型需要 `options.owner`，沒宣告的小工具需要 `options.renderer`。`registerWidgetRenderer` 還接受 `version` 與 `surfaces`（`chat`、`canvas`、`side-panel`、`modal`）。 |
| `kt.t(key, params)` | 套件 i18n 檔案裡的訊息（`{name}` 插值） |
| `kt.assetUrl(path)` | UI 根目錄下某個檔案的 URL，帶目前有效的 token（token 在過期前更新） |
| `await kt.freshAssetUrl(path)` | 取得新的資源 token 並回傳 URL；用於 iframe 導覽，或長時間閒置後載入資源。更新失敗或擴充／主機改變時會 reject。導覽時不要重用 iframe 舊的、帶 token 的 URL。 |
| `kt.api.get/post/put/patch/delete/request` | 原始 route 的備用方式，目前主機上的 `/api/ext/<pkg>/<path>`。得到 `{data, status, headers}`；被拒絕時丟出錯誤，`error.response` 的格式相同。最後一個參數可以帶 `params`、`headers`、`timeout`（毫秒）、`signal`、`responseType`（`text`、`blob`、`arraybuffer`）和 `onUploadProgress({loaded, total, progress})`；其他選項不起作用，主控台會提示 |
| `kt.ws(path)` | 連到 `/api/ext/<pkg>/<path>` 的 WebSocket（原始 route 的備用方式） |
| `kt.openTab(id)` | 用字串 id 打開套件自己的分頁貢獻；設定這類核心分頁請用 SDK 具名匯出的 `openTab` |
| `kt.registerCommand(id, handler, options?)`、`kt.storage` | 提供[指令](#指令與快捷鍵)的處理函式；每個套件自己的[儲存](#主機服務) |
| `kt.registerStatusItem(id, component, options?)` | 提供[狀態列的一段](#狀態項目) |
| `kt.registerMessageRenderer(id, component, options?)` | 提供[訊息渲染器](#訊息渲染器)的元件；沒宣告的需要 `options.renderer` |
| `kt.registerTrayItem(id, handler)`、`kt.registerNotificationChannel(id, handler)` | 提供[系統匣項目](#系統匣項目)或[通知管道](#通知管道)的處理函式 |
| `kt.registerFileView(id, component, options?)` | 提供[檔案檢視](#檔案檢視)；沒宣告的需要 `options.patterns` |
| `kt.registerGraphBadge(id, component, options?)`、`kt.registerGraphPanel(id, component, options?)` | 提供[圖的標記或面板](#圖的標記與面板) |
| `kt.registerMessageDecorator(id, component, options?)` | 提供[訊息裝飾](#訊息裝飾) |
| `kt.registerAction(id, handler, options?)` | 提供[動作](#動作)的處理函式；沒宣告的動作需要 `options.targets` |
| `kt.registerVoiceRecognizer(id, recognize, options?)` | 提供在瀏覽器裡執行的[語音辨識器](#瀏覽器聽寫)；id 必須在清單裡宣告；`options.live`（SDK 1.4）支援即時聽寫預覽 |
| `kt.registerOverlay(id, component, options?)`、`kt.showOverlay / hideOverlay / toggleOverlay(id)` | 提供並控制[懸浮視窗](#懸浮視窗) |

### SDK 匯出（`@kohakuterrarium/ui-sdk` v1）

SDK 1.4 為 `kt.registerVoiceRecognizer(id, recognize, { live })` 新增選用的 `live` 回呼，用於普通聽寫時的即時預覽（見[瀏覽器聽寫](#瀏覽器聽寫)）。依賴 `live` 的套件宣告 `ui.sdk: ">=1.4,<2"`；保留 `ui.sdk: ">=1.3,<2"` 的套件在 SDK 1.3 上也能載入，只是 SDK 1.3 會忽略第三個參數，仍用整段 `recognize`。

SDK 1.3 新增了 `kt.registerVoiceRecognizer`；用到它的套件必須宣告 `ui.sdk: ">=1.3,<2"`。

SDK 1.2 有 `kt.signal` 與明確的 `useWorkContext({ target, enabled })` 觀察；需要它們的套件宣告 `ui.sdk: ">=1.2,<2"`。

SDK 1.1 有 `NewSessionDialog` 與 `openChat`；使用它們的套件必須宣告 `ui.sdk: ">=1.1,<2"`。

`NewSessionDialog` 是主機平常的建立對話框。只在使用者操作之後掛上它，最好放在 Vue 的 `Teleport`、目標為 `body`。選用的 props `initialConfig`、`initialName`、`initialPwd` 與 `initialAttachMode`（預設 `chat`，或 `both`、`none`）預先填好表單；它們自己不會啟動對話。處理 `close` 來卸下它。`started` 在成功啟動後帶著 `{id, opened}`。

`await openChat({sessionId, creatureId?}, {signal?})` 打開執行中的對話，並聚焦指定的生物（ID、來源名稱或 `root`）。它透過主機驗證目標、重用聊天分頁，絕不建立生物或送出訊息。目標無法使用時 reject；導覽被取消，或查詢期間主機／帳號改變時回傳 `false`。

`SDK_VERSION`、`satisfiesRange`、`defineExtension`、`useExtension`、`useOwner`、`useOverlay`、`useWidget`、`useMessageBlock`、`useMessage`、`useFileView`、`useGraphNode`、`OwnerCallError`、`notifyDesktop`、`openExternal`、`hostInfo`、`useHost`、`useSession`、`useCreature`、`useSessionEvents`、`useWorkContext`、`useLocale`、`useTheme`、`THEME_TOKENS`、`notify`、`ActionButton`、`SettingsGroup`、`SettingsRow`、`confirm`、`openTab`、`FRAME_PROTOCOL`、`FRAME_MESSAGES`、`FRAME_SUPPORTED`、`FrameIsolationUnsupportedError`、`createFrameBridge`（框架協定在網頁介面這一側的部分；框架頁面改用 `window.kt`）。

### 觀察對話的工作

`useWorkContext()` 回傳唯讀的 Vue computed ref，反映 **網頁介面目前對話分頁**的整體活動。

`useSession()` 取得呼叫它的元件所在的對話；`useWorkContext()` 則跟隨聚焦的分頁，那個分頁不是執行中對話的檢視時（例如設定、資源庫或離線的已儲存對話）回傳 `null`。它彙整那段對話裡被觀察的生物已有的聊天與注意事項（不含頻道分頁），不會另開一個監控。切換網頁介面主機後，在聚焦的對話綁定到所選主機之前回傳 `null`；舊綁定的事件不會被當成新主機的工作。

陪伴類的元件可以用 `useWorkContext({ retainLast: true })`，在使用者看預覽或設定時繼續觀察上一個聚焦的執行中對話分頁。追蹤從擴充主機啟動時就開始，早於元件掛上。聚焦另一個執行中的對話會改變綁定；關閉它的分頁或切換主機會清除。這觀察的是已有的聊天連線，不會打開背景監控。

明確的 `target` ref／getter 包含 `{sessionId, creatureId?, label?}`。觀察者保有一條有範圍的聊天連線，不打開也不聚焦分頁；可見的聊天選了另一個 agent 時，它選定的發話者不變。`enabled` 可以是布林值、ref 或 getter。停用或釋放 effect scope 會放開連線。這能在分頁關閉時讀取對話，但絕不啟動生物或模型的一輪。目標是否有效由呼叫端負責，圖改變後必須更新對話 ID。無法解析時回傳 null。

在支援的桌面外殼上，保留的觀察也接受從聚焦的聊天彈出視窗明確選擇。背景事件與設定／懸浮視窗的聚焦不會改變所選對話。從懸浮視窗呼叫的 `openTab` 與 `openChat` 會導覽主視窗。

`includeSpeech: true` 另外提供 `speech`：所選生物進行中回答的短暫快照 `{ stream, sequence, text, active, at }`。`text` 只是最新一塊的最後 256 個 UTF-16 code unit；`at` 是本機收到的時間（毫秒）。`stream` 改變表示新的基準，`sequence` 用來去除重複的快照。非 active 的快照會清空文字。使用快照的程式碼必須讓舊的區塊過期，並在斷線、選擇改變或 `active: false` 時停止。這個選項不會給出完整對話、重播歷史、推理、工具或其他生物的輸出，也不會產生 LLM 呼叫。

| 欄位 | 意義 |
|---|---|
| `hostId` | 對話綁定的主機 ID（與所選網頁介面主機相同），同源主機為 `null`。 |
| `sessionId` | 目前分頁的目標對話或圖 ID。 |
| `label` | 分頁顯示的名稱，沒有時用目標 ID。 |
| `creatureId` | 那段對話裡所選的生物；頻道分頁為空。 |
| `connected` | 綁定的聊天 WebSocket 是否打開。斷線的快照不是新的結果。 |
| `status` | 目前的工作狀態：`'idle'`、`'running'`、`'waiting'`、`'ready'` 或 `'failed'`。 |
| `busy` | 是否有被觀察的生物正在處理或等待背景工作，與待回答的輸入無關。 |
| `started` | 觀察到從閒置變成忙碌的次數，存在記憶體裡。 |
| `completed` | 工作結束、而且沒有等回答的輸入的次數，存在記憶體裡。關掉問題、重播歷史、還原的快照都不會讓它增加。 |

#### 狀態的優先順序

1. **`waiting`**：有輸入提示在等使用者回答。只要需要輸入就優先，可以與 `busy: true` 或 `busy: false` 並存。
2. **`running`**：被觀察的生物正在工作，或背景工作進行中（`busy: true`）。
3. **`ready` / `failed`**：最近結束的工作的結果。`ready` 表示觀察到的工作已結束，不是注意事項的完成計數，也不保證最後的回答已經說完（例如背景工作可能在自動喚醒的回報輪次開始之前就完成）。
4. **`idle`**：沒有進行中的工作，也沒有待回答的輸入。

工作結束後，結果（`ready`/`failed`）留在快照裡；要顯示多久由元件決定。

#### `started` 計數

`started` 只在即時的 `processing_start` 事件讓對話從閒置變成忙碌時增加。重播歷史、重新連線的快照與輸入框的預先狀態都不會使它增加。

用 `completed` 的增加來觸發新的結果提示；只是從 `waiting` 回到保留的 `ready` 不是新的結果。兩個計數有相同的重設與綁定規則。

元件掛上、切換主機或對話、釋放 scope，或計數變小時，應重新取得基準。不要把計數當成任務 ID 存起來，也不要用它重播過去的提示。只涵蓋主機觀察到的對話。

自動測試時，`createMockHost({ work: snapshot })` 接受初始的工作快照，更新 `host.state.work` 會直接驅動元件。

### 設定介面與在地化

套件的設定區段自動沿用主機設定的版面（外層標題、說明、寬度與內距）。自己的貢獻直接畫在這個 container 裡，不要重複頁面標題。

從 `@kohakuterrarium/ui-sdk` 匯入共用的 Vue 控制項：

- `SettingsGroup`：把相關的設定列放進有標題的卡片，和內建設定一致。Props：`title`、`description`。Slots：預設（內容列）、`action`（卡片層的按鈕）。
- `SettingsRow`：一列設定。Props：`title`（必填）、`hint`（選用字串）、`status`（選用的狀態文字）、`tone`（`'muted' | 'ok' | 'warn' | 'error'`，決定狀態文字的顏色）、`inline`（布林值；在窄螢幕保持橫向版面）。Slots：預設（互動控制項）、`detail`（提示下方文字欄裡的補充）。注意 `status` 是自己寫的文字，不是列舉值。
- `ActionButton`：標準按鈕。Props：`variant`（`'primary' | 'secondary' | 'ghost' | 'danger'`）、`size`（`'sm' | 'md'`）、`disabled`、`type`、`icon`。Slots：預設（標籤）。事件：`click`。

測試用的 mock 匯出這些控制項的語意替身。自訂樣式請用公開的 `THEME_TOKENS`，不要用主機內部的 CSS 類別；並在淺色、深色、鍵盤操作與窄螢幕下檢查版面。

`useLocale()` 提供目前語言。翻譯字典由套件自己提供。自己寫的介面文字（標籤、提示、確認與錯誤說明）都應在地化；使用者匯入的名稱與後端原始診斷訊息保持原樣。語言改變時應即時更新文字，不中斷進行中的動畫，也不重設暫時訊息的計時。

應用程式的設定和對話的設定是兩回事。要打開或聚焦某個擴充的設定區段，用 SDK 的**具名匯出**：

```js
import { openTab } from "@kohakuterrarium/ui-sdk"

const openPetSettings = () => openTab({
  kind: "settings",
  id: "settings",
  section: "ext:virtual-pet/pets",
})
```

區段 key 的格式是 `ext:<installed-package-name>/<section-id>`。在貢獻元件裡組合它時，用 `useExtension().package` 取得安裝後的名稱，這樣套件在安裝時改名，連結仍然有效。設定分頁已經打開時，重複呼叫會聚焦那個區段。

`kt.openTab("tab-id")` 只用來打開套件自己宣告的分頁貢獻，接受字串 ID，不接受選項物件。

### 懸浮視窗

`overlay` 畫在整個應用上方的一層，使用者換頁或換分頁時仍然留著。在 manifest 宣告：

```yaml
contributes:
  - kind: overlay
    id: pet
    label: "Desk pet"
    anchor: bottom-right     # top-left | top-right | bottom-left | bottom-right | center
    width: 160               # pixels, default 320
    height: 160              # default 240
    draggable: true          # default true
    resizable: false         # default false
    clickThrough: false      # default false
    defaultVisible: true     # default true
    surface: app             # app | window (window: a native desktop window, see below)
    alwaysOnTop: true        # window surface only, default true
    windowReady: false       # opt in to ready() presentation handshake
    contentPlacement: false  # preserve transparent margins and content-sized geometry
```

```js
const Pet = { template: `<img src="${kt.assetUrl("pet.png")}" alt="Pet">` }
kt.registerOverlay("pet", Pet, { anchor: "top-left" })   // options override the manifest
kt.showOverlay("pet"); kt.hideOverlay("pet"); kt.toggleOverlay("pet")
kt.isOverlayVisible("pet")  // reactive visibility, including a native window still loading
```

在元件裡，`useOverlay()` 回傳 `visible` 與 `bounds`（ref）、`show()`、`hide()`、`toggle()`、`move(left, top)`、`resize(width, height)`、`startDrag(event)`、`mode`（`app` 或 `window`）與 `setHitRegions(regions)`。區域最多 16 個 `[x, y, width, height]` 矩形，以懸浮視窗自己的 CSS 像素為準；`[]` 讓所有輸入穿過，`null` 恢復主機平常的行為。DOM 外框大於可見內容的透明 canvas／iframe 用它們。應用內移動時會以內容為界，允許透明邊緣超出可視範圍。原生視窗用同樣的區域決定滑鼠穿透。

`await getViewport(x, y)` 以懸浮視窗自己的 CSS 像素回傳可見的 `[left, top, width, height]`。用它讓選單留在主機的可視範圍內；原生視窗則是 `(x, y)` 所在螢幕的工作區。透明的懸浮視窗可以超出那個範圍。較舊的桌面外殼回傳 `null`，這時改用懸浮視窗自己的尺寸。

`registerOverlay` 選項裡可以有一個 `controller` 元件，套件載入期間在主視窗掛上一次，懸浮視窗隱藏或在自己的視窗裡時也一樣。它取得 `useExtension()`，但沒有 `useOverlay()` 的 context。用它做輕量的工作／指令轉送與清理，不要用來做第二個渲染器。

- 預設由主機畫標題列與隱藏按鈕，`resizable` 時加上縮放把手。`clickThrough: true` 時主機不畫任何外框，懸浮視窗也不攔截滑鼠；只有帶 `kt-overlay-hit` 類別的元素會攔截。在這種元素的 `pointerdown` 處理函式裡呼叫 `startDrag(event)`，使用者就能移動它。
- 懸浮視窗在第一次顯示時載入。位置、大小與是否顯示依主機記在瀏覽器裡；設定 → 懸浮視窗列出每一個，附開關與「重設位置」。
- 同一個套件恰好宣告一項設定貢獻時，設定 → 懸浮視窗還會有可展開的設定區段。它在展開時才載入，懸浮視窗還沒顯示過也可以。套件有多個設定區段時，在註冊時用 `kt.registerOverlay("pet", Pet, { settingsSection: "preferences" })` 選一個自己的 ID。入口載入後這個連結才可用；別的套件的 ID 會被拒絕。
- `startupGroup: pet` 加入主機的單一寵物選擇。**設定 → 懸浮視窗 → 寵物**決定所選類型，另有顯示開關。顯示另一隻寵物會取代目前的；隱藏時改類型仍保持隱藏。關閉寵物的選擇在重新載入與重啟之後仍有效。各套件自己的設定決定外觀與行為，可以用 `openTab({ kind: "settings", id: "settings", section: "overlays" })` 連到主機的設定。取代時會等前一個原生視窗關閉，包括把同一隻寵物換回應用內；關閉失敗時顯示「重試」，不會同時出現兩隻寵物。
- 較早的偏好先選明確顯示的寵物，再選沒有明確隱藏、預設就顯示的寵物；所以只隱藏 Live2D 時，仍顯示中的 sprite 寵物會保留。沒有任何寵物顯示時，明確的隱藏保持隱藏；只有全新的偏好才使用 `startupFallback: true`。多隻顯示中的寵物會以固定的規則變成一隻。選擇與是否顯示依主機／使用者分開，存在延遲寫入的 UI 偏好裡。後端的偏好在轉換與預設值之前還原，只啟用了經主機驗證的虛擬寵物時也一樣：它有效的 `pet` 群組來自主機共用的貢獻規則。停用的套件不會畫出來；所選套件不見時，不會默默改選另一隻。inline 入口可以用 `kt.consumeStartupFallback(id)` 使用一次性的後備來初始化外觀。其他啟動群組每次執行各使用一次後備。
- 懸浮視窗在網頁介面的來源裡 inline 執行，信任程度與其他貢獻相同。

#### 桌面視窗

`surface: window` 的懸浮視窗，在由已安裝的應用程式（Tauri 外殼）承載網頁介面時，畫在自己的無邊框透明桌面視窗裡。其他地方（瀏覽器、`kt app`）則和 `surface: app` 一樣畫在應用層，所以同一個元件在每種主機上都能用。

- 第三方套件需要同意：使用者必須在**設定 → 懸浮視窗 → 在桌面顯示**打開那一個。在那之前它留在應用層。經主機審查的內建虛擬寵物可以預設在桌面顯示；主機會檢查它完整的 manifest 與 UI 摘要。下面兩個選項都不會給予這項許可。
- `windowReady: true` 保留應用內的渲染器，直到它呼叫 `ready()`；接著建立隱藏的原生渲染器，等它也呼叫 `ready()` 才顯示。應用內容無法使用時呼叫 `ready(false)`。失敗與逾時會保留應用內的顯示，並提供明確的重試。
- `contentPlacement: true` 讓依內容決定大小的視窗，只要還有一部分碰得到，就保持原生位置與大小；它不會定期縮小，也不會把透明邊緣拉回螢幕內。用 `getViewport()` 讓選單保持可見。沒有這個選項時，外殼會把整個視窗放進某個螢幕的工作區。缺少所需能力的外殼使用應用層。
- `alwaysOnTop` 讓它在其他應用之上；`anchor`、`width` 與 `height` 決定它在主螢幕上的初始位置，使用者移到哪裡由外殼記住。
- `clickThrough: true` 時，視窗只在帶 `kt-overlay-hit` 類別的元素上攔截滑鼠，其餘部分讓點擊穿到底下的東西。在這種元素的 `pointerdown` 處理函式裡呼叫 `startDrag(event)` 來移動視窗。沒有可靠全域指標座標的外殼（包括 Wayland）會把這種懸浮視窗留在應用層。
- 沒有 `clickThrough` 時，主機畫一個可以拖動視窗並隱藏懸浮視窗的標題列。
- 在桌面視窗裡，`move(left, top)` 與 `resize(width, height)` 使用邏輯像素，`hide()` 關閉視窗。縮放時保持原生的底部中央錨點；位置使用外殼的幾何，不用 WebView 的 `screenX/Y`。重設位置會把依內容決定大小的懸浮視窗移到中央，其他的回到宣告的大小與錨點；待處理的重設在下次以原生方式打開時套用。
- 視窗載入與主視窗相同的網頁介面來源與 session cookie。外殼只讓懸浮視窗移動、縮放與關閉自己；它不能打開其他視窗，也不能用應用程式的其他原生指令。

### 指令與快捷鍵

`command` 貢獻在搜尋（Ctrl+K）裡加一個指令，並可附一個應用內的組合鍵：

```yaml
contributes:
  - kind: command
    id: toggle-pet
    label: "Toggle desk pet"
    icon: i-carbon-paw
    keywords: "cat overlay"          # extra search words
    shortcut: "Ctrl+Alt+P"           # needs Ctrl, Alt or Meta; one key (A-Z, 0-9, F1-F12)
```

```js
kt.registerCommand("toggle-pet", () => kt.toggleOverlay("pet"))
```

套件載入之前就找得到這個指令；執行指令（或按下快捷鍵）會載入套件，再呼叫處理函式。處理函式失敗時顯示錯誤 toast。在 macOS 上 `Ctrl` 也對應 `Cmd`。應用程式（`Ctrl+K`、`Ctrl+Shift+0`、`Ctrl+1`…`Ctrl+6`）或較早的指令已使用的快捷鍵會被忽略，並在 console 警告。這些快捷鍵在應用視窗有焦點時有效；全系統的快捷鍵是桌面外殼的功能。

### Dock 面板

每個 `panel` 都在對話 dock 的 **More** 選單裡（在手機選單裡是一列）；`dock: true` 改給它一個 dock 按鈕。它以浮動小工具打開，標題是面板的 `label`，也能像內建小工具一樣釘到側邊檢視。只有目前對話的生物載入了它的外掛時才顯示內容，否則會說明。

```yaml
- kind: panel
  id: queue
  label: Queue
  icon: i-carbon-task
  owner: plugin:job_queue
  dock: true
```

### 狀態項目

`status-item` 是對話列裡的一小段。主機決定位置、順序與最大寬度；元件畫出內容並處理自己的點擊（彈出內容用 `el-popover`）。

```yaml
- kind: status-item
  id: branch
  label: Git branch
  side: left          # left | right (default right)
  maxWidth: 120       # 24..320 px (default 160); overflow is clipped
  order: 10           # lower first within a side
```

```js
kt.registerStatusItem("branch", {
  setup() {
    const owner = useOwner()
    return { owner }
  },
  template: `<span>{{ owner.state.value?.branch ?? "—" }}</span>`,
})
```

狀態項目顯示它的擁有者（套件後端）保存的狀態；它不讀取也不修改對話的內容。

### 動作

`action` 在它寫明的地方加上按鈕或選單項。主機以唯讀的描述告訴處理函式操作的對象。動作絕不修改存下的內容：工作由擁有者（套件後端）完成。

```yaml
- kind: action
  id: translate
  label: Translate
  icon: i-carbon-translate
  targets: [message, tab]   # message | composer | tab | rail-item | file | graph-node | graph-edge
  roles: [assistant]        # message only: assistant | user | tool | system (default assistant)
```

```js
kt.registerAction("translate", async (ctx) => {
  if (ctx.target === "message") await kt.api.post("translate", { text: ctx.text })
})
```

| 目標 | 顯示成 | 傳給處理函式的 context |
|---|---|---|
| `message` | 角色相符的訊息，滑鼠移上時的按鈕 | `id`、`role`、`text`、`turn`、`tab` |
| `composer` | 輸入框工具列的按鈕 | `tab`、`draft`、`setDraft(text)`、`insertText(text)` |
| `tab` | 分頁右鍵選單的一列 | `id`、`kind`、`label` |
| `rail-item` | 側欄項目右鍵選單的一列 | `id`、`name` |
| `file` | 工作區檔案樹右鍵選單的一列 | `path`、`name`、`isDirectory`、`node`（檔案所在的電腦，`_host` 是這台伺服器） |
| `graph-node` / `graph-edge` | 圖右鍵選單的一列 | `kind`、`id`、`name`、`sessionId` |

輸入框的 context 只填入使用者正在寫的草稿；使用者送出之前什麼都不會送出。必須到達 agent 或存下的對話的內容，改走後端的外掛 hook。

### 訊息渲染器

`message-renderer` 把助理回答裡的程式碼圍欄畫成元件。它是某種回答格式的顯示端：後端外掛教模型這種格式，模型當普通文字寫出來，渲染器把它畫出來。存下的回答保留原本的圍欄，所以命令列和存下的紀錄顯示原始文字。

```yaml
- kind: message-renderer
  id: poll
  renderer: demo.poll   # dotted id; the fence info string is exactly this
```

````
```demo.poll
{"question": "Which database?", "options": ["SQLite", "Postgres"]}
```
````

```js
import { defineExtension, useMessageBlock } from "@kohakuterrarium/ui-sdk"

kt.registerMessageRenderer("poll", {
  setup() {
    const block = useMessageBlock() // { id, source: Ref<string>, say(text) }
    return { block }
  },
  template: `<button @click="block.say('SQLite')">{{ block.source.value }}</button>`,
})
```

主機套用的規則：

- **只有已結束的圍欄。** 還在串流的圍欄保持原始文字，直到結尾行到達，所以元件不會看到一半的內容。
- **後備。** 渲染器沒有註冊時，圍欄顯示成普通的程式碼區塊。元件無法解析 `source` 時，應畫出原始文字。
- **不可信任的內容。** `source` 是模型寫的文字。把它當資料解析，絕不要當 HTML 插入。需要後端的事都透過 `useOwner()`。
- **回覆。** `say(text)` 把 `text` 當成一般使用者訊息送出，所以 agent 與存下的對話都看得到。以 `/` 開頭的文字會被拒絕。
- **配對。** renderer id 在 `client_hello` 裡通知。外掛把它列在 `prompt_renderers`，並且只在 id 連著時從 `presentation_contribution` 回傳提示詞，所以只有畫得出來時模型才知道這種格式。`examples/ui-extensions/poll-block` 是完整的套件。

### 訊息裝飾

`message-decorator` 在訊息上方（`header`）或下方（`footer`）加上顯示：一行費用、一個標記、一個翻譯開關。它在訊息旁邊，不在文字裡，也不能改變訊息或存下的內容。必須保留的狀態由擁有者（套件後端）或外掛 hook 保存。

```yaml
- kind: message-decorator
  id: cost
  position: footer      # header | footer (default footer)
  roles: [assistant]    # assistant | user | tool | system (default assistant)
  maxHeight: 60         # 16..400 px (default 120); taller content scrolls
```

```js
import { useMessage, useOwner } from "@kohakuterrarium/ui-sdk"

kt.registerMessageDecorator("cost", {
  setup() {
    const message = useMessage() // read-only ref: { id, role, text, turn, tab }
    const owner = useOwner()
    return { message, owner }
  },
  template: `<small>{{ owner.state.value?.costs?.[message.id] ?? "" }}</small>`,
})
```

主機在一則訊息上最多顯示同一套件的三個裝飾。

### 檔案檢視

`file-view` 用你的元件顯示工作區檔案，取代程式碼編輯器。它是目前緩衝區的唯讀呈現：編輯、儲存與檔案本身都留在程式碼編輯器。

```yaml
- kind: file-view
  id: table
  label: Table
  icon: i-carbon-table
  patterns: ["*.csv", "*.tsv"]   # "*.ext" matches the end of the base name; others match exactly; case-insensitive
  defaultView: false             # true opens matching files in this view first
```

```js
import { useFileView } from "@kohakuterrarium/ui-sdk"

kt.registerFileView("table", {
  setup() {
    const file = useFileView() // read-only ref: { path, name, content, language }
    return { file }
  },
  template: `<pre>{{ file.content }}</pre>`,
})
```

編輯器工具列為每個符合的檢視顯示一個按鈕；再按一次正在顯示的檢視就回到程式碼編輯器。內容跟隨緩衝區，所以 agent 的修改或使用者的輸入會更新檢視。

### 圖的標記與面板

`graph-badge` 是圖節點上的小元件；`graph-panel` 是打開的生物或頻道的**詳情**裡的一段，群組則在它的卡片裡。兩者都透過 `useGraphNode()` 讀取節點，並寫明適用的節點類型。

```yaml
- kind: graph-badge
  id: health
  nodes: [creature]            # creature | channel | group (default: all three)
- kind: graph-panel
  id: history
  label: History
  nodes: [creature, channel]
```

```js
import { useGraphNode, useOwner } from "@kohakuterrarium/ui-sdk"

kt.registerGraphBadge("health", {
  setup() {
    const node = useGraphNode() // read-only ref: { kind, id, name, sessionId }
    const owner = useOwner()
    return { node, owner }
  },
  template: `<span>{{ owner.state.value?.health?.[node.id] ?? "" }}</span>`,
})
```

畫布縮得很小時不畫標記。圖的動作（`graph-node`、`graph-edge`）收到同樣的 `{ kind, id, name, sessionId }`。

### 系統匣項目

`tray-item` 在桌面應用的系統匣選單、Show 與 Quit 之間加一項。選擇它會執行處理函式。它只在桌面應用裡有效，其他地方會忽略。外殼最多顯示 12 項，標籤最長 60 個字元；頁面必須開著（視窗可以藏在系統匣裡），因為處理函式在頁面裡執行。

```yaml
- kind: tray-item
  id: pause
  label: Pause the bot
```

```js
kt.registerTrayItem("pause", async () => {
  await kt.api.post("pause", {})
})
```

### 瀏覽器聽寫

在 `ui.contributes` 宣告 `voice-recognizer`，就能沿用現有麥克風和輸入框。使用者可以在目前瀏覽器的**設定 → 語音**選取辨識器。它的入口按需載入：第一次需要這個辨識器時才載入，而不是在某個貢獻繪製時載入。

```yaml
- kind: voice-recognizer
  id: dictation
  label: 瀏覽器聽寫
```

在套件入口用清單裡宣告的相同 ID 註冊；沒宣告的 ID 不能註冊。這裡的 `transcribe` 是你提供的裝置端辨識函式：

```js
const recognize = async ({ samples, language, words = [], signal }) => {
  return transcribe(samples, { language, words, signal })
}
kt.registerVoiceRecognizer("dictation", recognize)
```

`samples` 是一段完整錄音的副本（單聲道 16 kHz `Int16Array`）。`language` 是語言提示，可能為空。回傳最終文字，收到取消訊號時停止處理，失敗時拋出例外。使用者取消或套件卸載時 `signal` 會中止；即使辨識器不理會 `signal`，尚未完成的呼叫也會被拒絕。KT 負責填入文字和重試。用 `kt.onDispose` 釋放 Worker 和模型。辨識器只能 inline 執行（`isolation: frame` 會被拒絕），而且只在它套件的 UI 已啟用並載入時存在。

`words` 是選用的拼寫提示，來自使用者自訂詞彙與目前輸入框相關的名稱。不支援時可忽略。只回傳聽到的內容，不要複誦提示清單：語音對話會在停頓後自動送出。KT 負責偵測停頓並提供完整音訊片段，不要求串流辨識。靜音回傳空字串，失敗時拋出例外。

#### 即時預覽（SDK 1.4）

`recognize` 一律必填。要在普通聽寫時把暫時文字顯示在輸入框上方，把 `live` 函式作為第三個參數傳給同一個註冊呼叫即可（`kt.registerVoiceRecognizer("dictation", recognize, { live })`）。每個辨識器 id 只註冊一次，首個註冊生效：

```js
const live = async ({ audio, language, words = [], signal, preview }) => {
  const chunks = []
  let length = 0
  for await (const chunk of audio) { // Int16Array，16 kHz 單聲道；錄音結束時讀到 EOF
    chunks.push(chunk)
    length += chunk.length
    // 在這裡餵給你自己的串流 session；選用呼叫 preview(text)，傳目前完整預覽文字
  }
  signal.throwIfAborted()
  const all = new Int16Array(length)
  for (let i = 0, at = 0; i < chunks.length; i++) {
    all.set(chunks[i], at)
    at += chunks[i].length
  }
  return transcribe(all, { language, words, signal }) // 讀完 EOF 後回傳整段錄音的完整終稿
}
```

- `live({ audio, language, words, signal, preview })` 回傳 `Promise<string>`，結果是整段錄音的完整終稿。`audio` 是單聲道 16 kHz `Int16Array` 區塊的 `AsyncIterable`。必須先把 `audio` 讀到 EOF（錄音結束時結束）再 resolve；沒讀到 EOF 就結束會讓這次呼叫失敗。`language`、`words`、`signal` 的意義與 `recognize` 相同；只回傳聽到的內容（靜音回傳空字串），不要回傳提示詞清單。
- `preview(text)` 選用。傳目前**完整**預覽文字，不是增量；傳 `""` 可清空目前預覽。KT 只在錄音中或寫入中、且預覽非空時把它顯示在輸入框上方；絕不寫進草稿，也不會單獨送出。取消或卸載後的預覽會被忽略。不提供預覽時完全可以不呼叫 `preview`。
- KT 只在普通聽寫且使用瀏覽器辨識器時呼叫 `live`，錄音達到 0.4 秒（16 kHz 下 6,400 個樣本）就開始，不等下一塊；之後的音訊區塊和收尾音訊繼續從 `audio` 傳入。短於 0.4 秒的錄音仍按誤觸丟棄。語音對話（Talking）從不呼叫 `live`，仍把完整片段交給 `recognize`。`live` 可能和 `recognize` 或另一次 `live` 同時執行，請自行將共用的模型狀態序列化，不要讓重疊的呼叫在請求中途交叉切換模型。
- 沒註冊 `live` 的辨識器（包括 SDK 1.3 的套件）仍在錄音結束時由 `recognize` 一次拿到完整錄音。重試失敗或丟棄的錄音（無論用原辨識來源還是臨時改用的去向）一律對整段錄音做完整轉寫（瀏覽器辨識器走 `recognize`），絕不走 `live`。
- `live` 提前失敗時，KT 會讓錄音繼續、不自動重試，等使用者停止錄音時再報錯並保留錄音，供手動整段重試。失敗請拋出例外；`signal` 中止時停止處理——和 `recognize` 一樣，即使不理會 `signal`，取消或套件卸載時未完成的呼叫也會 reject。取消不能收回已經交給 `audio` 的音訊區塊（引擎可能已處理過）：請停止消費 `audio`、釋放 session 並丟棄遲到的結果。

擴充功能會收到錄音與詞彙提示，請只選擇可信任的套件。若轉送給其他服務，請告知使用者。瀏覽器辨識失敗時 KT 不會自動上傳錄音，使用者可以明確選擇把這段錄音交給主機重試。

### 通知管道

網頁介面發出需要注意的事件時，會呼叫 `notification-channel` 的處理函式：生物在等使用者，或一輪已完成。用它把事件轉到聊天應用或 webhook。它遵守使用者「等待時通知／完成時通知」的設定，並在打開的網頁介面裡執行，所以只有頁面開著時才看得到事件。不能依賴瀏覽器的傳送應放在後端外掛（`on_event`）。

```yaml
- kind: notification-channel
  id: webhook
```

```js
kt.registerNotificationChannel("webhook", async (event) => {
  // event: { kind: "waiting-input" | "completed", title, body, target }
  await kt.api.post("notify", event)
})
```

失敗的處理函式只記錄一次，絕不影響其他管道。

### 框架隔離

`isolation: frame` 的貢獻是一個網頁（`ui:` 區塊的 `frame:`），在 `sandbox="allow-scripts"` 的 iframe 裡執行。頁面的來源是不透明的：它不能讀取網頁介面的 DOM、cookie、本機儲存或 token，不能導覽或打開視窗，也不能自己發出網路請求。它只透過 `window.kt` 與網頁介面溝通，主機在頁面自己的腳本之前注入它。不完全信任的程式碼用這種方式，例如市集上的套件。

```yaml
ui:
  frame: ui/frame.html
  contributes:
    - kind: tab
      id: board
      label: Board
      isolation: frame
```

```html
<!-- ui/frame.html -->
<link rel="stylesheet" href="style.css">
<div id="app"></div>
<script src="app.js"></script>
```

```js
// ui/app.js (a classic script)
async function start() {
  const ctx = await kt.ready // { package, id, locale, dark, tokens, subject }
  const data = await kt.api.get("items") // /api/ext/<package>/items
  const result = await kt.owner.call("reset", {}) // the contribution's owner
  const show = (state) => (document.querySelector("#app").textContent = JSON.stringify(state))
  kt.owner.onState(show)
  kt.notify("saved", "success")
}
start()
```

| `window.kt` | 用途 |
|---|---|
| `ready`、`context`、`onContext(fn)` | 套件、語言、`dark`、主題 `tokens` 與 `subject`：這項貢獻所屬的訊息區塊、訊息、檔案或圖節點 |
| `api.get/post/put/patch/delete(path, data?)`、`api.request({method, path, data})` | 只能用套件自己的 API；其他路徑都會被拒絕 |
| `owner.call(action, args)`、`owner.state`、`owner.onState(fn)`、`owner.on(event, fn)` | 擁有者的 RPC 與推送 |
| `notify(message, kind?)`、`openTab(id)`、`say(text)`、`resize(height)` | toast、打開套件自己的分頁、送出使用者訊息（訊息渲染器）、設定行內框架的高度 |

主機強制的事：

- **內容安全政策。** 腳本、樣式、圖片與字型只能從套件的資源目錄載入（相對 URL 以它為準）；`connect-src`、`frame-src` 與 `object-src` 是 `'none'`，`eval` 被擋下。頁面自己的 `<base>` 與 CSP 標籤會去掉。
- **只有傳統腳本。** ES module 腳本需要跨來源存取，而不透明的來源沒有；請把頁面打包成傳統腳本或行內腳本。
- **一種訊息協定**（`kt-ui-frame/1`），格式都會檢查：大小、路徑與訊息長度有上限，只讀取來自這個 iframe 視窗的訊息，同時最多 32 個進行中的請求。
- **桌面視窗**也是框架，所以用框架的懸浮視窗絕不和頁面共用來源；打開自己的原生視窗仍需使用者同意。

框架貢獻不透過 `entry` 載入；一個套件可以同時有 inline 貢獻（來自 `entry`）與框架貢獻（來自 `frame`）。

### 主機服務

有桌面外殼時使用它，否則使用合理的瀏覽器替代：

| 呼叫 | 行為 |
|---|---|
| `notifyDesktop(title, body?)` | 桌面應用裡是系統通知，其他地方是應用內 toast。解析為 `"native"` 或 `"toast"`。 |
| `openExternal(url)` | 在應用之外打開 `http(s):` 與 `mailto:` 連結。其他 scheme 解析為 `false`。 |
| `hostInfo()` | `{ kind: "tauri" \| "pywebview" \| "browser" }` |
| `kt.storage.get(key, fallback?)`、`.set(key, value)`、`.remove(key)` | 這個瀏覽器／設定檔裡的 JSON 值，每個套件分開；儲存被擋下時留在記憶體。 |
| `await kt.preferences.get(key, fallback?)`、`.set(key, value)`、`.remove(key)` | 只給 inline 擴充：不常改動的 JSON 設定，每個套件分開，使用 KT 的混合 UI 偏好。讀取先用本機的值，再等後端的後備值；寫入在本機立刻生效，並延遲寫到目前主機的 UI 偏好。 |

`useOwner()` 回傳：

| 成員 | 意義 |
|---|---|
| `state` | ref：擁有者的 `ui_state()`，每次 `"state"` 推送時取代 |
| `status` | ref：`idle` / `loading` / `ready` / `absent`（擁有者沒有載入）/ `error` |
| `error` | ref：最近的錯誤訊息 |
| `call(action, args)` | 執行 `ui_call`；失敗時以 `OwnerCallError` reject（`code`、`status`） |
| `on(event, fn)` | 其他推送；`"*"` 收到 `(event, data)`；隨元件移除 |
| `refresh()` | 重新讀取 `ui_state()` |

對執行期的擁有者，範圍是元件所在的對話與其中聚焦的生物；使用者改變聚焦時會跟著改變。

渲染器以 prop 收到自己的區塊：工具渲染器得到 `call`（工具呼叫記錄：`name`、`args`、`status`、`result`……），觸發器渲染器得到 `event`（`triggerName`、`triggerUiName`、`content`、`triggerContent`、`channel`、`sender`）。觸發器渲染器以觸發器 id 或觸發器類別的 `ui_name` 對應，所以執行中加入、id 由系統產生的觸發器也找得到渲染器。

小工具渲染器得到 `widget`（`id`、`renderer`、`version`、`title`、`spec`、`state`、`surface`、`interactive`、`awaiting`、`closed`、`fallback`）與 `host`（`send(name, data)` 送出小工具訊息，`setState(patch)` 延遲儲存狀態）。內層元件用 `useWidget()` 取得同一對物件。

顏色與大小來自 CSS 變數（`THEME_TOKENS`，例如 `--color-surface`、`--color-text`、`--kt-fs-body`）；它們跟隨深色模式。

## 撰寫擁有者這一側

每種擁有者都實作同一個選用的介面：

```python
from kohakuterrarium.modules.ui_owner import (
    OwnerArgumentError, OwnerForbiddenError, UIOwnerMixin,
)

class PackageUI(UIOwnerMixin):                     # referenced by ui.handler
    def ui_state(self, context=None) -> dict:       # sync or async
        return {"bound": self.bound}

    def ui_call(self, action, args, context=None):  # sync or async
        if action == "bind":
            if context.multi_user and not context.is_admin:
                raise OwnerForbiddenError("admins only")
            ...
            self.ui_emit("state", self.ui_state())   # push to subscribers
            return {"ok": True}
        raise OwnerArgumentError(f"unknown action {action}")

    def close(self):          # optional; or `async def aclose(self)`
        ...                   # release resources when the handler is replaced
```

- **套件**：`ui.handler` 指定一個類別；每個主機 process 在第一次用到時建一個實例。只有**這個套件自己的** manifest 改了才重建（裝別的套件不影響它）；被換掉的實例有 `aclose()` / `close()` 的話會呼叫。
- **外掛、工具、觸發器**：在類別上實作這些方法。由指定生物上執行中的實例處理呼叫。`BasePlugin`、`BaseTool` 與 `BaseTrigger` 已經有 `ui_emit`。觸發器可以設定類別屬性 `ui_name`，不論執行期 id 是什麼，都能用 `trigger:<ui_name>` 指定。
- 方法接受 `context` 時，`ui_state` 與 `ui_call` 會收到它。它是 `UICallContext`（由 `kohakuterrarium.api.ext` 匯出）：`user_id`、`role`、`owner`、`creature_id`、`multi_user`（主機是否以多使用者模式執行）與 `is_admin`（多使用者模式下是管理員角色，否則看管理 token，和 `require_admin` 的規則相同）。它的 `data_dir` 是呼叫者放擁有者檔案的目錄，沒有時會建立；外掛用 `PluginContext.data_dir()` 得到同一個。WS 訂閱時會先執行一次 `ui_state(context)`，讓擁有者可以拒絕。
- **錯誤**：動作或參數不對時丟出 `OwnerArgumentError`（400 `bad_request`）；呼叫者不能做這件事時丟出 `OwnerForbiddenError`（403 `owner_forbidden`，在 socket 上是 `error` frame；不記為失敗）。其他例外是 500 `owner_failed`，連同 traceback 記錄。
- 沒有介面訂閱時，`ui_emit(event, data, user_id=None)` 不做任何事；可以從任何執行緒呼叫。

### 多使用者主機（套件擁有者）

套件擁有者由主機的所有使用者共用，所以在多使用者主機上：

- `ui_state` 與 `ui_call` **必須接受 `context`**；否則每個請求、呼叫與訂閱都以 403 `owner_not_multi_user` 拒絕。
- 推送只交給 `ui_emit(..., user_id=)` 指定的使用者。沒有指定對象的推送只在單一使用者的主機上到達訂閱者。

執行期的擁有者（外掛／工具／觸發器）活在某一個使用者的引擎裡，所以它們的推送會到達那隻生物的每個訂閱者。

### 在生物身邊執行的程式碼（`ui.node`）

生物跑在伺服器裡，或在[自己的 process](../reference/configuration.md#節點-process-nodejson) 裡。`ui.handler` 一定在伺服器裡跑，`ui.api` 只要沒用 `current_engine` 也是。所以要看跑著的生物，或看外掛、工具放在記憶體裡的東西，請把程式碼放進 `ui.node` 指定的模組。兩種情況寫法一樣：

```python
# my_pkg/node.py                       (ui.node: my_pkg.node)
from kohakuterrarium.errors import NotFoundError

def bots(engine):
    return [c.name for c in engine.list_creatures()]

async def status(engine, *, creature):         # sync or async
    if creature not in engine:
        raise NotFoundError("That creature does not run")
    return engine.get_creature(creature).get_status()
```

```python
# my_pkg/api.py                        (ui.api: my_pkg.api:router)
from fastapi import APIRouter, Depends
from kohakuterrarium.api.ext import package_node

router = APIRouter()

@router.get("/bots")
async def bots(node=Depends(package_node)):
    return await node.call("bots")

# my_pkg/ui.py                         (ui.handler: my_pkg.ui:PackageUI)
class PackageUI:
    async def ui_state(self, context):
        return {"bots": await context.node.call("bots")}
```

如果 `kohaku.yaml` 的 `framework` 沒有包含正在執行的 KohakuTerrarium 版本，套件的頁面上方會有一行說明，並帶你去更新。頁面照常可用。

- 函式的第一個參數是引擎，其餘是關鍵字參數。參數與回傳值都是 JSON 資料。只能呼叫這個模組自己定義的公開函式；沒有的名字是 `NotFoundError`。
- 30 秒沒有回答就會拋出錯誤。`kohakuterrarium.errors` 的錯誤會原樣到達（在 route 裡 `NotFoundError` 是 404、`InvalidRequestError` 是 400、`ConflictError` 是 409）。
- `node.call(...)` 問的是呼叫者的生物。在有使用者帳號的主機上，`node.call_all(...)` 問每個帳號的生物並回傳清單，有一個沒有回答就拋出錯誤。請放在 `require_admin` 之後。
- 刪除生物可能在用的檔案之前先問，得到回答而且回答說沒有生物在用時才刪除。
- `examples/packages/live2d_pet` 是完整的套件。

### 整個主機的資源

有些套件資源屬於整個主機，不屬於某個使用者（綁在主機上的聊天機器人、硬體裝置）。生物裡的程式碼這樣詢問能不能使用：

```python
from kohakuterrarium.terrarium import host_resources_allowed

def use_the_device(context):  # ToolContext / PluginContext / bound trigger / Agent
    if not host_resources_allowed(context):
        raise PermissionError("Only an administrator may use the device.")
```

答案來自引擎的 `host_resources` 選項（`Terrarium(host_resources=...)`，預設 `True`）。獨立的 agent，或不在任何引擎裡的來源，視為允許。在多使用者主機上，API 層為每個使用者的引擎設定它：管理員是 `True`，其他人與匿名者是 `False`；每次請求都會更新，所以改變角色會套用到執行中的引擎。單一使用者的主機、`kt run` 與 CLI 保持 `True`。

內建的 `budget` 外掛是可以執行的例子（`ui_state()`，加上每輪與每次工具呼叫之後的 `"state"` 推送）。

## 擁有者的 RPC 與推送協定

HTTP（經過一般的認證層；必須登入的多使用者模式下，匿名呼叫得到 401）：

```
POST /api/extensions/owner/state
  {"owner": "plugin:budget", "session_id": "<graph id>", "creature_id": "<id or name>"}
  → {"owner": "plugin:budget", "state": {...}}

POST /api/extensions/owner/call
  {"owner": ..., "session_id": ..., "creature_id": ..., "action": "reset", "args": {}}
  → {"owner": ..., "result": ...}
```

執行期擁有者必須有 `session_id` / `creature_id`，`package:` 擁有者會忽略它們。生物必須屬於呼叫者自己引擎上的那段對話（多使用者模式下每個使用者各一個），所以無法跨對話或使用者接觸到執行期擁有者。宣告它的套件介面停用時，執行期擁有者也會被拒絕。失敗回傳 `{"detail": {"error": <code>, "message": ...}}`：

| 代碼 | 狀態 | 意義 |
|---|---|---|
| `owner_not_loaded` | 404 | 這個範圍裡沒有這個擁有者（也包括：另一段對話或使用者） |
| `owner_disabled` | 404 | 宣告它的套件，介面已停用 |
| `owner_has_no_ui` | 404 | 擁有者兩個方法都沒有實作 |
| `owner_forbidden` | 403 | 擁有者丟出 `OwnerForbiddenError` |
| `owner_not_multi_user` | 403 | 多使用者主機上，套件擁有者沒有 `context` |
| `bad_request` | 400 | `OwnerArgumentError`，或格式不對的請求 |
| `owner_unsupported` | 501 | 生物所在的節點執行的 KT 版本沒有外掛頁面 |
| `owner_failed` | 500 | 擁有者的其他例外 |

推送使用每個主機一條專用、多工的 WebSocket `/ws/extensions/owner`：

```
client → {"op": "subscribe", "id": "s1", "owner": ..., "session_id": ..., "creature_id": ...}
client → {"op": "unsubscribe", "id": "s1"}
client → {"op": "ping"}
server → {"type": "subscribed", "id": "s1", "owner": ...}
server → {"type": "event", "id": "s1", "event": "state", "data": {...}}
server → {"type": "error", "id": "s1", "error": "owner_not_loaded", "message": ...}
server → {"type": "pong"}
server → {"type": "overflow", "dropped": 12}
```

使用專用的 socket 而不用對話的聊天 socket，是因為套件擁有者沒有對話，而且一條 socket 就能以自己的小協定承載頁面上所有的擁有者。client 重新連線後會重新訂閱。

每條 socket 最多排 256 個待送的 frame。慢的 client 落後時，丟掉**最舊**的 frame，下一個 frame 是 `overflow`；網頁介面接著重新讀取那條 socket 上每個擁有者的狀態。伺服器完全無法送出時，socket 結束，它的訂閱會移除。

## 載入、資源與安全

- `GET /api/extensions/ui` 列出每個有介面的套件與它的貢獻、`enabled`、`choice`、`error` 與 `dev_url`。
- 列表一到達就註冊貢獻，所以入口立刻出現；貢獻第一次畫出時才載入入口模組、樣式與語言檔。
- 資源由 `/api/ext/<pkg>/ui/<token>/<path>` 送出。token 是短期的（6 小時），每個 process **為一個套件**簽發，由 `POST /api/extensions/ui/asset-token` `{"package": "<pkg>"}` 取得，只能對那個套件的資源路徑做 GET/HEAD（一個套件的 token 用在另一個套件會回 403 `asset_token_invalid`）。它放在路徑裡，所以相對匯入會帶著它。網頁介面在 token 過期前更新；載入失敗時用新的 token 重新匯入入口一次。
- 已安裝套件的掃描與啟用的選擇快取約 2 秒；安裝、解除安裝與啟用開關立刻生效，manifest 的其他修改在這段時間內生效。
- 每項貢獻都畫在錯誤邊界裡：當掉時顯示帶「重試」的錯誤卡片，絕不弄壞網頁介面。
- 擴充的 JS 在網頁介面的來源裡執行，有完整的存取權，信任程度和套件的 Python 程式碼相同。
- **啟用／停用**：資源庫 → 已安裝 會顯示套件有介面，並附開關（`PUT /api/extensions/ui/<pkg>` `{"enabled": true|false|null}`，需要管理權限）。已安裝的套件在關掉之前都是啟用的，有沒有使用者帳號都一樣。
- 切換到另一個主機（或使用者）會放下那個主機的擴充，載入新主機的。
- 原始的 `ui.api` router 是擁有者 RPC 表達不了時的**備用**（檔案下載、串流）。它在 `/api/ext/<pkg>/` 下提供，使用主機的認證與狀態；主機要求使用者帳號時，匿名請求在到達套件之前就得到 401。請用 `kohakuterrarium.api.ext` 的輔助函式（`current_service`、`package_node`、`current_engine`、`studio`、`current_user`、`require_user`、`require_admin`、`caller_is_admin`、`package_name`），不要匯入 `api.auth`。
- 請透過 `current_service` 或 [`ui.node`](#在生物身邊執行的程式碼uinode) 接觸生物。router 裡有 route 用 `current_engine`，或它的模組匯入 `LocalTerrariumService`，也可以：生物有自己的 process 時，整個 router 都在那個 process 裡跑，WebSocket 和串流也一樣。這時它和 `ui.handler`、伺服器（`request.app.state`）不共用記憶體，也看不到連線電腦上的生物和其他帳號的生物（主機有帳號時，`call_all` 在那裡回 501）。
- 給擴充的 Element Plus 在建置時去掉了 `:root`／深色模式的主題變數，所以以網頁介面的主題為準。

## 開發流程

```bash
kt extension new my-ext --ui      # settings section + plugin side panel, both with useOwner()
kt install ./my-ext -e
kt serve
```

- 修改 `ui/index.js` 後重新載入頁面。Python 的修改在 `kohaku.yaml` 改變（或重新啟動）時生效。
- 用打包工具時：在套件裡執行 `npx vite`，並以 `KT_UI_DEV=my-ext=http://localhost:5174/ui/index.js` 執行網頁介面。產生的 `vite.config.js` 把共用模組留在外部。
- 測試：`npm install && npm test`。`ui/test/kt-sdk/sdk-mock.js` 是 SDK 的測試替身（`createMockHost({ owner: { state, actions } })`、`host.emit(event, data)`、`host.registered`、`host.ownerCalls`）。

## 範例：會看對話狀態的虛擬寵物

[`examples/packages/virtual_pet/`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md) 套件是完整的參考實作，結合自己的設定與懸浮視窗：

- **設定區段**：用 `SettingsGroup`、`SettingsRow` 與 `ActionButton` 匯入、預覽並管理 Codex V1/V2 sprite sheet，不需要有對話在執行。
- **陪伴用的懸浮視窗**：用 `useWorkContext()` 以 sprite 動畫反映目前對話的狀態（忙碌、等待輸入、完成、失敗）。
- **深層連結**：示範從懸浮視窗裡以程式打開擴充的設定。

API 與設計細節見[觀察對話的工作](#觀察對話的工作)與[設定介面與在地化](#設定介面與在地化)。完整的安裝、操作手勢與 sprite 格式見[套件的 README](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md)。

## 內建的貢獻

核心模組用同樣的記錄與 `register(kt)` 入口提供介面；它們的入口是網頁介面自己延遲載入的一塊（`src/ext/builtin/`）。內建的 **Budget** 面板（`plugin:budget`）顯示 budget 外掛的輪次／工具呼叫／時間用量。
