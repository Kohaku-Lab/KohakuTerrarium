---
title: 內建功能參考
summary: 隨附的工具、sub-agent、觸發器、輸入與輸出：參數形式、行為與預設值。
tags:
  - reference
  - builtins
---

# 內建功能參考

什麼都不用裝就能給生物的東西：工具、sub-agent、輸入、輸出、斜線指令、模型服務和 preset，連同它們的參數。套件帶來的東西用 `kt extension list` 列。

| 用途 | 工具名稱 |
|---|---|
| 檔案和指令 | `bash`、`python`、`read`、`write`、`edit`、`multi_edit`、`glob`、`grep`、`tree`、`notebook_read`、`notebook_edit` |
| 網路 | `web_search`、`web_fetch`、六個 `browser_*` |
| 自己的螢幕 | `computer_look`、`computer_do` |
| 圖片、影片、網頁 | `image_gen`、`video_gen`、`canvas`、`adjust_view` |
| 找你 | `ask` |
| 記事情 | `memory`、`search_history`、`info`、`skill` |
| 時間和長期工作 | `add_timer`、`add_schedule`、`add_happening`、`watch_channel`、`delete_trigger`、`wake_later`、`stop_task`、`drive_*` |
| 其他生物 | `send_channel`、`send_message`、`group_*` |
| 別的程式的工具 | `mcp_*` |
| 整個 KT（給 Gems） | `kt_*` |

工具和 sub-agent 是什麼，見[工具](../concepts/modules/tool.md)和[sub-agent](../concepts/modules/sub-agent.md)。怎麼用，見[做一隻生物](../guides/creatures.md)和[自訂模組](../guides/custom-modules.md)。

## 工具

內建工具類別位於 `src/kohakuterrarium/builtins/tools/`。在生物設定中的 `tools:` 底下，只寫名稱就可以註冊。

### Shell 與腳本

**`bash`**：執行 shell 指令。所有平台預設使用 `bash`（Windows 上使用 Git Bash）。可透過 `type="..."` 選擇其他 shell：`bash`、`zsh`、`sh`、`fish`、`pwsh` 或 `powershell`。會擷取 stdout 與 stderr；超過 32 KB 時給出開頭、結尾，以及存有完整輸出的檔案（用 `max_output` 可改大小）。直接執行。

- 參數：`command`（必填）、`type`（shell，預設 `bash`）、`timeout`（秒）。
- 沒給 `timeout` 時，執行超過 60 秒的指令會轉到背景繼續跑，結果在之後的輪次送達；給了 `timeout` 則到時結束。sub-agent、`background_jobs: false`、外部 agent 與 `kt mcp-serve` 沒有背景可轉，這種指令在 60 秒後結束。
- `run_in_background=true` 用來啟動伺服器或耗時的指令：約三秒後輪次繼續，並得到它目前的輸出、輸出檔案與工作 id。`python` 也一樣。
- 同一次回答裡的 `bash`、`write`、`edit`、`multi_edit`、`notebook_edit` 和 `browser_*` 按寫下的順序執行；等待不算進 `timeout`，期間網頁與終端介面會顯示在等哪個工作。在背景執行的不會擋住其他呼叫。

**`python`**：執行 Python 子程序。在生物的工作資料夾執行。直接執行。

- 參數：`code`（必填）、`timeout`（秒）。沒給 `timeout` 時，和 shell 指令一樣會轉到背景，但不需要排隊。

### 檔案操作

**`read`**：讀取文字、圖片、PDF、聲音或影片。會記錄每個檔案的讀取狀態。圖片會以 `base64` data URL 回傳。PDF 支援需要 `pymupdf`。聲音和影片會直接給聽得懂、看得懂的模型；其他模型收到長度、響度和頻譜圖，影片則有從中擷取的圖片（[說明](../guides/giving-files.md)）。直接執行。

- 參數：`path`（str）、`offset`（int，可選）、`limit`（int，可選）：行數、PDF 的頁數，或錄音與影片的秒數。

**`write`**：建立或覆寫檔案。會建立父目錄。除非先讀取過檔案，否則會阻止覆寫。直接執行。

- 參數：`path`（必填）、`content`（必填）。

**`edit`**：自動偵測 unified diff（`@@`）或搜尋／取代形式。不接受二進位檔案。直接執行。

- 參數：`path`（必填）、`old`、`new`、`replace_all`（預設 false），或改用 `diff`（unified diff）。

**`multi_edit`**：對單一檔案依序套用一串編輯。以檔案為單位保持原子性。`strict`（預設）要每個編輯都成功才寫入；`strict=false` 寫入第一個失敗之前的編輯；`best_effort` 略過失敗項目。直接執行。

- 參數：`path`（必填）、`edits`（必填，`{old, new, replace_all}` 清單）、`strict`（預設 true）、`best_effort`（需要 `strict=false`）。

**`glob`**：依修改時間排序的 glob。遵守 `.gitignore`。會提早終止。直接執行。

- 參數：`pattern`（必填）、`path`、`limit`（預設 100）、`gitignore`（預設 true）、`timeout`（預設 60 秒）。
- 每個資料夾只搜尋一次：連結指向的資料夾如果本身就在搜尋範圍內，就在它原本的位置搜尋，否則就經由連結搜尋。起點在 `/proc`、`/sys` 上層的搜尋會略過這兩個資料夾。超過 `timeout` 時，輸出會列出還沒搜完的資料夾。`grep` 也一樣。
- 輸出：從工作資料夾開始的路徑，在它之外則是絕對路徑；`grep` 也一樣。來自同一個很深的資料夾的長列表只寫一次該資料夾（`.../ = src/deep/`），每條路徑以 `.../` 開頭。

**`grep`**：跨檔案進行正規表示式搜尋。支援 `ignore_case`。會略過二進位檔案。直接執行。

- 參數：`pattern`（必填）、`path`、`glob`（限定檔案）、`limit`（預設 50）、`ignore_case`、`gitignore`（預設 true）、`timeout`（預設 60 秒）。

**`tree`**：目錄列表，並為 markdown 檔案附上 YAML frontmatter 摘要。直接執行。

- 參數：`path`、`depth`（預設 3）、`limit`（預設 100）、`hidden`、`gitignore`（預設 true）。

**`notebook_read`**：將 Jupyter notebook (`.ipynb`) 讀成精簡 Markdown 摘要、指定 cell 或原始 JSON。直接執行。

- 參數：`path`（必填）、`cell_id`、`offset`、`limit`、`include_outputs`（`none`、`summary` 或 `all`）、`include_metadata`、`max_source_chars`、`max_output_chars`。

**`notebook_edit`**：替換、插入、刪除或追加 Jupyter notebook cell，並保留 notebook metadata。直接執行。

- 參數：`path`（必填）、`cell_id`、`new_source`、`cell_type`、`edit_mode`（`replace`、`insert` 或 `delete`）、`insert_location`、`clear_outputs`、`edits`（一次多個編輯）、`strict`、`best_effort`。

### Web

**`web_fetch`**：將 URL 擷取為 Markdown。預設 `backend: auto` 依序嘗試頁面本身 → 空的瀏覽器（頁面不用瀏覽器時文字太少，而且有瀏覽器可用）→ Jina → 整頁內容（含選單）；`backend: deepseek` 使用直連 Fetch，`fallback: auto` 明確允許暫時故障後回退。連結保留完整網址，`links: true` 再列出內文以外的連結，例如選單裡的。PDF 和 `read` 讀到的一樣，一次 20 頁。

- 參數：`url`、`max_length`（1–100000，預設 100000）、`offset`（從第幾個字元開始，PDF 則是第幾頁）、`links`。

**`web_search`**：預設 DuckDuckGo，可選 `codex`、`deepseek_api`（直連 Search）和 `deepseek`（舊 Responses，僅 Pro）。DeepSeek Key 透過 `kt config key set deepseek` 設定。`fallback: duckduckgo` 僅處理暫時故障。後端獨立於生物主模型。直連結果保留來源 URL，不標記為模型驗證過的引用。

- 參數：`query`（必填）、`max_results`（舊的別名 `limit`）、`need_content` 和 `ori_question`（這兩個只給 `deepseek_api`）。
- 直連 query 為 1–128 字元，結果數為 1–50；`localization` 執行時設定填寫 IP。

### Browser

由 [`browser` 外掛](builtin-plugins.md#browser)提供，不必列在 `tools:` 底下：啟用外掛就會加入全部六個，停用則會移除。它們共用每隻生物（及其 sub-agent）的一個 Chromium，頁面來的文字會包在標記為不受信任的 `page_content` 元素裡回傳。除了 `browser_tabs` 以外，每個工具都接受選用的 `tab`（預設為使用中分頁）。每個選用參數也接受空值（`""`、`0`、`false`、`[]`），代表沒有提供，給必須填滿每個參數的模型使用。見 [瀏覽器](../guides/browser.md)。

**`browser_navigate`**：開啟 URL，或上一頁、下一頁、重新載入。回傳頁首行（分頁 id 與 URL）以及帶 ref 的頁面文字；頁面超過 8000 個字元時顯示開著的對話框、主要內容的開頭與控制項。PDF 會逐頁顯示文字。網路政策拒絕的 URL 會回傳指出原因的錯誤。

- 參數：`url`（http 或 https）、`action`（預設 `goto`，另有 `back`、`forward`、`reload`；後三者會忽略 `url`）。

**`browser_snapshot`**：以帶元素 ref（`e12`；分頁載入新頁面後或 frame 內為 `f1e12` / `f2e12`）的無障礙樹呈現目前頁面；ref 標在可互動元素、frame、對話框、表格、列、article 與有名稱的 container 上，frame 的來源與頁面不同時寫在它那一行；隱藏文字會丟掉，密碼與密鑰的值會遮蔽，長度上限為外掛的 `snapshot_max_chars`。沒有瀏覽器在跑時會啟動它。

- 參數：`ref`（單一子樹）、`depth`（0 表示不限）、`query`（符合的行與其祖先，標題帶出它底下的內容）、`interactive`（只列控制項）、`start`（從第幾行開始）、`boxes`（元素在 viewport 中的像素位置）。

**`browser_act`**：在單一分頁上依序執行一批動作，遇到第一個失敗就停。每個動作回傳一行狀態，加上頁面的變化（新增或變更的行、消失的部分、標成 `(moved)` 的元素、導覽、新開的分頁及其文字、對話框、下載、被擋下的請求）；載入了新頁面、或變化會藏住的比顯示的多時，改為顯示整個頁面。導向被擋下頁面的動作會回報為失敗並結束這批動作；卡住的動作（預設超過 60 秒）也會結束這批動作。動作數量不限，一批最多執行 10 分鐘。`click`、`hover`、`drag`、`scroll`、`upload` 也接受 viewport 座標（`x` / `y`、`to_x` / `to_y`）；非空的 `ref` 優先於座標。

- 參數：`actions`（動作物件清單：`open`、`click`、`type`、`select`、`check`、`press`、`hover`、`scroll`、`drag`、`upload`、`wait`、`repeat`、`dialog`）、`files`（`upload` 動作索引用的路徑）。

**`browser_screenshot`**：把 viewport、單一元素或整頁擷取成 CSS 像素的圖片（PNG；超過約 500 KB 時改用 JPEG，仍然太大時縮小；整頁與元素最高 8000 px）。使用原生工具呼叫時圖片會送到模型；文字型的工具呼叫格式只會送出文字那一行。沒有瀏覽器在跑時會啟動它。

- 參數：`ref`（優先於 `full_page`）、`full_page`、`path`（另外把圖片寫入該檔案；sandbox 把它當成檔案寫入來檢查）。

**`browser_tabs`**：列出、開啟、選取或關閉分頁，或關閉瀏覽器（下一次呼叫會啟動新的）。`list` 不會啟動瀏覽器；帶 `url` 的 `new` 會開啟該頁面，和 `browser_navigate` 一樣。最多 20 個分頁；超出後 `new` 會被拒絕。

- 參數：`action`（預設 `list`，另有 `new`、`select`、`close`、`close_browser`）、`tab`（`select` / `close` 用）、`url`（`new` 用）。

**`browser_eval`**：在頁面中執行 JavaScript 運算式或函式（可接收一個元素），回傳 JSON 結果（在 10000 個字元處截斷；`path` 把完整結果寫入檔案）。腳本以頁面的權限執行：它看得到頁面持有的一切，包括輸入過的密鑰，也能改變頁面，並經由瀏覽器的 proxy 發出請求。想在沒有它的情況下使用外掛，就關掉這個工具（`/module disable browser_eval`）。

- 參數：`expression`、`ref`、`path`。


### 螢幕、滑鼠和鍵盤

由 [`computer` 外掛](builtin-plugins.md#computer)提供：在「設定」→ **電腦與瀏覽器**打開一個地點後，每隻生物都有。見[電腦操作](../guides/computer-use.md)。

**`computer_look`**：螢幕或其中一塊的畫面、開著的視窗，要的話還有上面的文字。直接執行。

- 參數：`region`（`[x, y, width, height]`）、`window`、`text`（順便讀出文字）、`place`（用哪一台電腦）。

**`computer_do`**：照清單做一串步驟，回傳發生了什麼，畫面靜下來後附一張新畫面。直接執行。

- 參數：`steps`（必填，例如 `{"do": "click", "x": 400, "y": 300}` 這樣的清單）、`on_new_window`（預設 `stop`，或 `go`）、`place`。
- 步驟：`click`（點座標或點在文字上）、`move`、`down`、`up`、`drag`、`scroll`、`key`、`type`、`menu`、`open`、`wait`、`check`、`picture`、`repeat`、`run`（一段腳本）、`listen`（錄下正在播的聲音）。欄位看 `info("computer_do")`。

### Provider-native 媒體

**`image_gen`**：用[你選的模型](../guides/models-and-keys.md#畫圖用的模型)產生或修改圖片：ChatGPT、Grok、OpenAI、Gemini、OpenRouter，或你加在任何供應商底下的模型。用 ChatGPT 或 Grok 訂閱的生物本來就有它，不要的話寫 `disable_provider_tools: [image_gen]`；其他生物要把它列在 `tools:` 底下。它是一般的工具：結果帶有圖片，產生的檔案存進這段對話紀錄的 artifacts 目錄。`grok_image_gen` 是它以前給 Grok 用的名字，意思是用 Grok 模型的 `image_gen`。

- 參數：`prompt`；`title`，也是檔案的名稱；`pearl`，要修改的圖片，結果是它的下一個版本；`transparent_background`；`aspect_ratio`、`resolution`、`quality`、`n`；參考用的圖片：`referenced_image_paths`（本機檔案或圖片的 id）和 `num_last_images_to_include`（對話中最近的圖片）；工具選項設了 `gif: true` 時另外有 `gif`（`frame_count`、`frame_duration_ms`）。
- 選項：`model`（`provider/model`）、`last_pictures`（0 到 16；-1 是由生物決定）、`gif`。
- 模型做不到的長寬比、解析度或參考圖張數，開始畫之前就會拒絕。ChatGPT 的尺寸和品質由它自己決定。
- 有自己的 `base_url` / `api_key` 的 Codex 後端（私有或企業部署）會在 `{base_url}/images/generations` 與 `/images/edits` 收到帶有該金鑰的請求；它必須提供這些 Codex Images endpoint。

**`video_gen`**：用文字或一張圖生成影片。用 Grok 訂閱的生物本來就有，不要的話寫 `disable_provider_tools: [video_gen]`。

- 參數：`prompt`（必填）、`title`、`input_image`（網址、檔案、之前做過的圖，或 `latest`）、`duration`（1 到 15 秒）、`aspect_ratio`、`resolution`（`480p`、`720p` 或 `1080p`）、`model`。
- 要花幾分鐘。生成到一半時 KT 停掉的話，那一支就沒了。

### Canvas

**`canvas`**：製作、修改和讀取珍珠：聊天旁邊 canvas 上的網頁（可執行的 HTML）、Markdown 文件、程式碼和圖片，版本保存在對話裡。`show_app` 和 `canvas_image` 是它的舊名，在設定與呼叫中仍然有效。連接 Web UI 時由 `ui.apps` 外掛提供；寫進 `tools:` 則在所有 client 都有。改動時若已有更新的版本（例如使用者改過），互不相碰的修改會合在一起；有衝突時不改動任何內容，而是回傳那個版本。

- 參數：`action`（make、edit、read）；`kind`、`title`、`content` 或 `path`；`pearl`、`version`、`edits`；網頁另有 `data`、`surface`、`wait_for`、`timeout_s`。

**`adjust_view`**：在使用者正在用的視窗裡打開他想看的東西：分頁、聊天旁邊的關係圖、只看錯誤。參數：`change`、`to`、`window`。屬於外掛 [`ui.view`](builtin-plugins.md#uiview)。

- 參數：`view`、`action`、`args`、`revision`；沒寫 `view` 就列出全部。

### 互動與記憶

**`ask`**：問使用者：一個問題、一個選擇，或把做好的東西交給使用者點頭。使用者按按鈕或用自己的話回答。有 `wait` 時答案就是結果；沒有時呼叫返回一個 id，答案以訊息送來。`ask_user` 是它的舊名，在設定與呼叫中仍然有效；設定裡的 `show_card` 會被略過。見[等你決定的事](../guides/proposals.md)。

- 參數：`title`、`text`、`show`、`options`、`wait`、`yes`、`then`、`ran`、`undo`、`until`、`id`、`close`、`folder`。

**`memory`**：生物的記憶：有名字的筆記；舊訊息被摘要時，筆記不會跟著改寫。摘要之後，原文會自己回來，合計大約 2,000 個 token 為止；放不下的只附開頭，或只列名稱和第一行。除非設定寫 `memory: false`，每隻生物都有。`scratchpad` 是它的舊名；列出 `scratchpad` 的設定會得到舊的工具（`action` 為 `get` | `set` | `delete` | `list`，加上 `key`、`value`），用的是同一份筆記。

- 參數：`action`（`write` | `edit` | `read` | `delete`）、`name`、`content`、`old`（`edit` 用：要被取代的文字）、`where`（`session` | `team` | `kept`）。
- 保留（`kept`）的筆記在以後的對話也有；是哪些由設定的 `memory.folder` 決定。團隊（`team`）的筆記由這個圖的所有生物共用，有一個以上的生物時才提供。不寫 `where` 時依序找對話、團隊、保留的筆記，新的筆記屬於對話。
- 已知格式的金鑰在儲存筆記時會被遮住。

**`search_history`**：搜尋本對話先前說過、做過的事。每個命中都附帶前後的事件；工具事件各佔一行。`search_memory` 是它的舊名，在設定與呼叫中仍然有效。

- 參數：`query` 或 `anchor`；過濾條件 `types`、`tool`、`rounds`、`agent`；`before` / `after`（預設 1，使用 anchor 時為 3）、`full`、`offset`、`scope`（`selected` 或 `raw`）、`mode`（`auto`、`fts`、`semantic` 或 `hybrid`）、`k`（預設 5）。

### 通訊

**`send_message`**：向某個頻道發出訊息。會先解析生物本地頻道，再解析環境中的共用頻道。直接執行。

- 參數：`channel`（必填）、`message`（必填）、`reply_to`。

### 內省

**`info`**：按需載入任一工具或 sub-agent 的文件。會委派到 `src/kohakuterrarium/builtin_skills/` 底下的 skill manifest，以及各 agent 的覆寫設定。直接執行。

- 參數：`name`（必填，工具或 sub-agent 名稱）。

**`skill`**：瀏覽、搜尋或載入 process 式 skill。省略 `name` 時瀏覽，傳入 `query` 時依名稱與描述搜尋模型可發現的 skill（不載入正文）；傳入 `name` 與可選 `arguments` 時呼叫。直接執行。

- 參數：`name`、`arguments`、`query`、`offset`（預設 0）、`limit`（預設 10，最大 50）。

**`stop_task`**：依 id 取消正在執行的背景工作。工作結束後才回答，之後不會再有它的訊息。移除觸發器用 `delete_trigger`。直接執行。

- 參數：`job_id`（必填，由啟動它的呼叫回傳）。

**`delete_trigger`**：移除這隻生物的計時器、排程或其他觸發器。直接執行。

- 參數：`trigger_id`（必填，來自建立它的呼叫，或它送來的訊息）。

**`wake_later`**：過一陣子醒一次，附一句給自己的話。只有 [`/persistent`](../guides/goal.md#persistent) 開著時才有。直接執行。

參數是 `seconds` 和 `note`，兩個都必填。

### 可安裝的 trigger（以 `type: trigger` 形式暴露為工具）

每個通用觸發器類別都會透過 `modules/trigger/callable.py:CallableTriggerTool` 包裝成各自的工具。生物可以在 `tools:` 底下列出觸發器的 `setup_tool_name`，並指定 `type: trigger` 來選擇啟用。這三個工具都會立即回傳已安裝的 trigger id；觸發器本身則在背景中執行。計時器和排程每次觸發時，生物會收到 `[Trigger <id> fired]` 這一行和下面的 prompt；用這個 id 呼叫 `delete_trigger` 就會結束。

**`add_timer`**（包裝 `TimerTrigger`）：安裝週期性計時器。

- 參數：`interval`（秒，必填）、`prompt`（必填）、`immediate`（bool，預設 false）。

**`watch_channel`**（包裝 `ChannelTrigger`）：監聽具名頻道。

- 參數：`channel_name`（必填）、`prompt`（可選，支援 `{content}`）、`filter_sender`（可選）。
- agent 自己的名稱會自動設為 `ignore_sender`，以避免自我觸發。

**`add_schedule`**（包裝 `SchedulerTrigger`）：對齊時鐘的排程。

- 參數：`prompt`（必填）；`every_minutes`、`daily_at`（HH:MM）、`hourly_at`（0-59）三者必須且只能擇一；`days` 選填（`mon` 到 `sun`、`1` 到 `31`、`last`；當月沒有的日期算作最後一天）。電腦睡過去的時間，醒來後會補一次。

**`add_happening`**（包裝 `HappeningTrigger`）：使用者的裝置上發生的事，例如手機開始充電。

- 參數：`what`（`charging`、`unplugged`、`tag`、`arrived`、`left`）與 `prompt`（必填）；選填 `which`（貼紙或地點的名稱）、`between`（兩個時間）與 `days`。

### 群組工具（圖編輯器）

這些工具檢查或變更呼叫者所在的[圖](../concepts/glossary.md#graph--圖)。生態瓶的每隻生物都有，會造成變更的那些用在自己的團隊上：自己、它開出來的生物，以及那些再開出來的。[特權節點](../concepts/glossary.md#privileged-node--特權節點)則用在整張圖上，其他特權節點除外。完整規則見[特權節點](../concepts/multi-agent/privileged-node.md#誰可以做什麼)。其他電腦上的成員也適用。電腦離線時，仍可移除它的成員和頻道，也可停止、暫停或強制停止成員，等它回來就會執行；在那之前，啟動或繼續可以取消。其他變更不會做。

- **`send_channel`**：把訊息廣播到呼叫者已接線為 send 的頻道。特權生物能在群組的每一條頻道上傳送，包括只有其他電腦上的生物在用的頻道。參數：`channel`（必填）、`message`（必填）、`reply_to`、`decision`、`metadata`。
- **`group_send`**：繞過頻道，直接送訊息給一隻生物：呼叫者的建立者、自己的團隊或特權節點，在其他電腦上也可以。那台電腦離線時（`held_for`），或團隊正在恢復時（`team_comes_back`），訊息會等待。參數：`to`（必填）、`message`（必填）。
- **`group_status`**：成員（狀態、誰開的、最多能開多少）、頻道（監聽者、發送者、由誰建立、是否關閉）、輸出接線、還能開多少，以及可以開的生物。列出所有電腦上的成員，以及電腦從何時起離線。加上 `models`（`all`，或名稱裡的幾個字）時，還會列出 `group_add_node` 的 `llm` 可以填的模型和各自的選項，每台連線中的電腦分開列，只列供應商在那裡已有金鑰或已登入的。參數：`include_history`、`history_limit`、`include_spawnable`、`models`。
- **`group_add_node`**：開一隻生物當呼叫者的幫手，可附上第一件任務。呼叫者不能開任何生物時沒有這個工具。設定檔中的 `group_spawn_child` 是同一個工具。參數：`config_path`（必填；路徑或 `@pkg/creatures/<name>`）、`name`、`task`、`channels`、`spawn_limit`、`llm`、`pwd`；主機連接多台電腦時還有 `machine`：孩子在那台電腦上執行，它的資料夾會一起送去。`llm` 填的模型在那裡不能用時，什麼都不會啟動，回答裡會列出最接近的幾個。用 `bud_of` 代替 `config_path` 時，孩子是從那隻生物[分化](../guides/become-two.md)出來的，知道它知道的一切；`pwd` 填那隻生物的資料夾，兩隻就在同一個資料夾工作。
- **`group_remove_node`**：移除一隻生物。它開出來的生物和頻道交給開它的那隻，除非 `subtree` 為 true。會把圖切成兩半的變更留給特權節點，此時圖會[自動分裂](../concepts/glossary.md#auto-split--auto-merge--自動分裂--自動合併)。參數：`creature_id`（必填）、`subtree`。
- **`group_control_node`**：在不移除的前提下，改變一隻生物是否工作。`pause` 讓它做完這一輪、不再開始新的，`resume` 讓它繼續；`stop` 取消它的工作，`start` 讓它回來；`kill` 停止卡住的生物，並標示為已終止。參數：`creature_id`（必填）、`action`（必填：`pause`、`resume`、`stop`、`start` 或 `kill`）。
- **`group_channel`**：建立、變更或刪除頻道，加入或離開頻道，讀取較早的訊息。參數：`action`（必填：`create`、`update`、`delete`、`wire` 或 `unwire`）、`channel`（必填）、`description`、`closed`、`creature_id`、`creature_ids`、`direction`（`send`、`listen` 或 `both`）。
- **`group_wire`**：加入或移除一條輸出接線。參數：`action`（必填：`add` 或 `remove`）、`from`（預設為呼叫者）、`to`、`edge_id`（`remove` 用）、`with_content`、`prompt`、`prompt_format`、`allow_self_trigger`。

### Drive

[Drive](../guides/goal.md) 是生物跨很多輪一直追的目標。除非 Drive 關掉了，生態瓶裡每隻生物都有這些工具，可以管自己和自己團隊的 Drive。

- **`drive_create`**：開始一個。參數：`title`（必填）、`kind`、`spec`、`priority`、`idempotency_key`。
- **`drive_status`**：列出全部，或看一個。參數：`drive_id`。
- **`drive_update`**：改標題、spec 或優先順序。參數：`drive_id`、`expected_revision`（兩個都必填）、`title`、`spec`、`priority`、`idempotency_key`。
- **`drive_report`**：記下進度和證據。參數：`drive_id`、`summary`（兩個都必填）、`evidence`、`idempotency_key`。
- **`drive_transition`**：改狀態：達成、等待，或重新進行。參數：`drive_id`、`status`（兩個都必填）、`reason`、`evidence`、`expected_revision`。
- **`group_drive`**：特權生物管整個群組的所有 Drive。參數：`action`（必填：`create`、`list`、`assign`、`unassign`、`transfer_owner`、`wake`、`retire` 或 `replay`）、`drive_id`、`assignee`、`new_owner`、`title`、`kind`、`spec`、`priority`、`expected_revision`、`delivery_id`、`idempotency_key`。

### 整個 KT

[Gems](../guides/gems.md) 有這些工具，從外面來[管理 KT 的 agent](../guides/symbionts.md#整個-kt) 也有：

- **`kt_look`**：KT 裡現在在做什麼、怎麼運作、怎麼設定的。
- **`kt_start`**：交任務給一隻生物或一個團隊，開一段對話；或接著做存下的對話。
- **`kt_send`**：傳訊息給任一段對話裡的生物或頻道，或傳給使用者。
- **`kt_change`**：停止、重做、搬移或修改一段對話和它的圖。
- **`kt_set`**：改設定、安裝或移除套件、加 MCP 伺服器。
- **`kt_point`**：把使用者頁面上的某個控制項框起來，或在那裡開始一段教學。
- **`kt_work`**：維護使用者看得到的清單，決定下次什麼時候醒。

---

## sub-agent

隨附的 sub-agent 設定位於 `src/kohakuterrarium/builtins/subagents/`。在生物設定中的 `subagents:` 底下，以名稱引用就可以。

內建的 `worker`、`plan`、`research`、`coordinator`、`response` 已移除：舊設定引用它們時，會記一則警告並跳過，嚴格啟動也一樣。請更新 kt-biome 或該設定；自訂 sub-agent 仍可使用。

`explore`、`critic` 與 `fork` 用 `budget` 外掛提醒收尾：每 12 次模型呼叫、每 40 次工具呼叫一次，不會被強制停下，且不自動壓縮。`explore` 與 `critic` 的 context 與 diff 由父 agent 提供；較大的工作交給圖裡的生物。

`fork` 從父 agent context 的獨立快照開始，並透過隔離的供應商沿用同一個模型；`fork()` 無法回傳不同實例的供應商會被拒絕，不會共用。`fork_enabled: false` 會停用 context fork 與 `/btw`；啟用時，`subagents:` 裡名為 `fork` 的項目會取代預設。

其餘內建 sub-agent 載入 `auto-compact`，turn 限制 `40/60`、工具呼叫 `75/100`。

| 名稱 | 工具 | 用途 |
|---|---|---|
| `explore` | `glob`, `grep`, `read`, `tree` | 範圍有限的工作區查詢，附上證據。 |
| `critic` | `read`, `glob`, `grep`, `tree` | 範圍有限的獨立審查；不修改，也不跑測試套件。 |
| `fork` | `read`, `glob`, `grep`, `tree` | 帶著父 agent context 快照的小型支線任務，預設啟用。不能寫入、不能用 shell、不能協調圖，也不能再往下委派。 |
| `memory_read` | 在 memory 資料夾上使用 `tree`、`read`、`grep` | 從記憶資料夾（`memory.path`）的檔案裡找出事實。 |
| `memory_write` | `tree`, `read`, `write` | 把事實寫進那些檔案。 |
| `summarize` | （無工具） | 為交接或重置濃縮對話。 |

---

## 輸入

隨附的輸入模組位於 `src/kohakuterrarium/builtins/inputs/`。

**`cli`**：Stdin 提示。選項：`prompt`、`exit_commands`。

**`cli_nonblocking`**：介面與 `cli` 相同，但在每個按鍵之間會把控制權交回 event loop (輸入過程中觸發器會觸發時特別有用)。不讀斜線指令。選項：`prompt`、`exit_commands`、`timeout`（兩次查看鍵盤之間的秒數，預設 `0.1`）。

**`none`**：不接收輸入。供僅使用觸發器的 agent 使用。

音訊/ASR 實作不是內建輸入。conversational 範例在 `examples/agent-apps/conversational/custom/` 底下提供 opt-in 的 `ASRModule`/Whisper 自訂輸入檔；請透過 `type: custom` 載入。

另外兩種輸入型別會動態解析：

- `tui`：在 TUI 模式下由 Textual app 掛載。
- `custom` / `package`：透過 `module` + `class` 欄位載入。

---

## 輸出

隨附的輸出模組位於 `src/kohakuterrarium/builtins/outputs/`。

**`stdout`**：輸出到 stdout。選項：`prefix`、`suffix`、`stream_suffix`、`flush_on_stream`。

**`stdout_prefixed`**：加上每行 prefix 的 `stdout`，用來標記側輸出。

**`console_tts`**：只在 console 顯示的 TTS shim，會用可設定的 `char_delay` 把合成後的文字逐字印出來。給 demo 與測試用，沒有音訊後端。

**`dummy_tts`**：安靜的 TTS，會觸發平常那套 TTS 生命週期事件但沒有輸出。測試用。

其他 route 型別：

- `tui`：渲染到 Textual TUI 的 widget 樹。
- `custom` / `package`：透過模組 + class 載入。

沒有叫做 `tts` 的內建輸出。真正發出聲音的（Fish、Edge、OpenAI 等）要自己寫或用套件裡的，繼承 `TTSModule`。

---

## 使用者命令

Slash 指令位於 `src/kohakuterrarium/builtins/user_commands/`，作用於你正在對話的生物。外掛與套件會加入更多，例如 [`/goal`](../guides/goal.md)；[ktui](../guides/ktui.md#指令) 也有自己的指令。

指令以網頁介面的語言回答；在終端裡則用電腦的語言：英文、繁體中文、簡體中文、日文、德文或韓文。先看 `LC_ALL`、`LC_MESSAGES`、`LANG`，再看 Windows 或 macOS 的顯示語言；顯示語言不在這六種之內時，看地區設定的語言，都沒有就用英文。設定 `LC_ALL=en_US.UTF-8` 就會以英文回答。

| 指令 | 別名 | 用途 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出指令。 |
| `/status` | `/info` | 模型、訊息數、工具、作業、壓縮狀態。 |
| `/model [name]` | `/llm` | 顯示目前的模型或切換。可以寫 `provider/name[@variations]`。 |
| `/model pictures [name \| default]` | | 顯示或更換畫圖用的模型；`last 0-16`、`last creature`、`last default` 決定最近的圖片一起送幾張。 |
| `/model key [name \| default]` | | 列出這個模型的供應商有哪些金鑰，或選這段對話優先使用的那把；`default` 照設定裡的順序。 |
| `/settings` | `/config` | 打開設定：金鑰、供應商、模型、MCP 伺服器。 |
| `/clear` | | 清除對話。對話的記錄仍保留歷史。 |
| `/compact` | | 立刻壓縮 context。 |
| `/regen` | `/regenerate`, `/retry` | 重新回答上一輪，成為新的分支。 |
| `/unsent [send\|drop] [編號]` | | 列出未傳送的訊息，傳送或捨棄它們。沒有編號就是全部。 |
| `/edit <message_index> <new content>` | | 修改過去的使用者訊息，並從那裡重新執行，成為新的分支。 |
| `/branch [<turn> <branch_id>\|latest]` | `/br` | 列出一輪的分支或選擇其中一個。新訊息與恢復的對話都從所選的分支繼續。 |
| `/fork [event_id] [--name name]` | | 把對話複製成新的 `.kohakutr` 檔案，目前這個不變。 |
| `/btw <question>` | | 帶著對話的 context 問一個旁支問題。問題與回答都不會進入對話。 |
| `/btw --continue <question>`、`/btw --more\|--open\|--stop` | | 接著問最新的旁支問題、被費用上限停下後放寬上限並接著回答（`--more`）、再次顯示，或停止它。後面接編號（`--open <id>`）就是指較早的一段；只打 `/btw` 會列出它們。 |
| `/memory [name]` | `/scratchpad`, `/pad` | 顯示或修改記憶：`set <name> <text>`、`share <name>`、`keep <name>`、`here <name>`（保留或團隊的筆記改為只留在這段對話）、`delete <name>`、`before <name>`（以前寫的內容）、`back <name> [number]`（重新存入以前的內容或已刪除的筆記）、`clear`、`from <project>`（資料夾改名前的筆記）。 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 列出或切換外掛。 |
| `/module [list\|enable\|disable\|set\|edit\|reset] [name]` | `/modules`, `/mod` | 外掛與工具和它們的選項：列出、切換、修改。 |
| `/tool_options [tool] [option=value]` | `/tool-options`, `/tooloptions` | 顯示或修改由供應商執行的工具的選項，只對這段對話有效。`--reset` 清除。 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 列出或切換 process 式 skill。 |
| `/<skill-name> [args]` | | 執行已啟用的 process 式 skill（沒有同名指令時）。 |
| `/system_prompt` | `/sysprompt`, `/system-prompt` | 顯示模型實際收到的系統提示詞。 |
| `/triggers` | `/trigger` | 列出會叫醒生物的東西，其中的時間有編號。 |
| `/triggers every 30m\|hourly 15\|daily 09:00 [on mon,thu] <內容>` | | 到這些時間就告訴生物這句話（[定時提醒](../guides/creatures.md#定時提醒)）。 |
| `/triggers when charging\|unplugged\|tag 書桌\|arrived 家裡\|left 家裡: <內容>` | | [手機上](../guides/creatures.md#由充電貼紙或地點叫醒)發生這件事時就告訴生物這句話。 |
| `/triggers remove <編號\|名稱>` | | 移除其中一個時間。 |
| `/workspace [path]` | `/pwd`, `/cwd` | 顯示或切換工作資料夾。 |
| `/env [filter]` | `/environment` | 列出環境變數。看起來像憑證的值會隱藏。 |
| `/repair-images` | | 列出歷史裡遺失的圖片，經你確認後替換。 |
| `/jobs` | | 列出這隻生物正在執行的作業。 |
| `/channels` | | 列出這隻生物所在的頻道。 |
| `/drives [list\|show\|create\|pause\|resume\|wake\|cancel\|progress]` | | 列出並修改 [從 Python 使用 Drive](../guides/programmatic-drive.md)。 |
| `/spawn <recipe>` | | 從設定啟動另一隻生物。限特權生物。 |
| `/bud [--same] [--name 名字] [text]` | | 讓這隻生物[分化成兩隻](../guides/become-two.md)。`text` 是對新的那隻說的話；加上 `--same` 就在同一個資料夾工作。 |
| `/give-back [name]` | `/give_back` | 分化出來的生物寫下原本那隻該知道的事，然後離開。 |
| `/start [name]` | | 啟動已停止的生物。 |
| `/stop [name]` | | 停止這隻生物，或指定的生物。 |
| `/goal <objective>` | | 朝一個目標做到達成；`/goal show`、`list`、`pause`、`resume`、`cancel`、`complete`、`assign <id> <creature>`（[目標](../guides/goal.md)）。生態瓶裡每隻生物都有。 |
| `/persistent [on\|off\|status]` | | 盯著一件沒有明確終點的事，下次什麼時候醒由生物自己定（[更多](../guides/goal.md#persistent)）。 |
| `/more` | | 一輪被金額上限停下後放行繼續。有外掛 [`budget`](builtin-plugins.md#budget) 時才有。 |
| `/computer [list\|reset\|delete <id>]` | | 看保留著的桌面、把這隻生物的重置、刪掉一個（[更多](../guides/computer-use.md#桌面會保留)）。 |
| `/exit` | `/quit`, `/q` | 離開。 |

---

## 框架命令

LLM 可輸出的內嵌指令，可取代工具呼叫。它們會直接與框架溝通（不經過工具往返）。定義於 `src/kohakuterrarium/commands/`。

框架指令使用與工具呼叫**同一語法家族**：它們存在於文字形式的 `tool_format`（bracket / XML）；`native` 的生物用的是 `info` 與 `skill` 工具。bracket 形式如下，要填的地方直接寫識別字：

- `[/info]tool_or_subagent[info/]`：按需載入某個工具、sub-agent 或 process 性 skill 的文件。
- `[/read_job]job_id[read_job/]`：讀取背景 job 的輸出。內文支援 `--lines N` 與 `--offset M`。
- `[/jobs][jobs/]`：列出仍在執行中的 jobs 與其 ID。
- `[/wait]job_id[wait/]`：阻塞目前這一輪，直到背景 job 完成。
- `[/skill]skill_name [args][skill/]`：把 process 性 skill 的內容交給模型，用於明確呼叫。

指令名稱與工具名稱共用命名空間，所以讀取 job 輸出的那一個叫 `read_job`。

---

## LLM providers

KT 認得名字的服務如下。每一個怎麼接、訂閱怎麼用，看[模型與金鑰](../guides/models-and-keys.md)：

| 供應商 | 類型 | 連到哪裡 | 說明 |
|---|---|---|---|
| `codex` | `codex` | OpenAI Responses API | 透過 `CodexOAuthProvider` route。沒有 `base_url` 時用 ChatGPT 訂閱的 OAuth（`kt login codex`）；有 `base_url` 時用 API key 連到自訂的 OpenAI Responses endpoint（不用 OAuth）。附帶 `image_gen` 等 provider-native 工具。 |
| `openai` | `openai` | OpenAI `/chat/completions` | API-key 驗證 (`OPENAI_API_KEY`)。 |
| `openrouter` | `openai` | 對 OpenRouter 的 OpenAI-compat | API-key 驗證 (`OPENROUTER_API_KEY`)；統一的 `reasoning` 參數。 |
| `anthropic` | `anthropic` | Anthropic-compatible Messages API | API-key 驗證 (`ANTHROPIC_API_KEY`)。使用官方 `anthropic` SDK。Claude 專屬旋鈕走 `extra_body` (`thinking.*`、`output_config.*`)。除非停用，會自動加上提示詞快取標記。 |
| `gemini` | `openai` | Google 相容 OpenAI 的位址 | 用 API 金鑰（`GEMINI_API_KEY`）。 |
| `mimo` | `openai` | 小米 MiMo | `kt login mimo`。 |
| `kimi-code` | `anthropic` | Kimi Code 相容 Anthropic 的位址 | 用 API 金鑰（`KIMI_CODE_API_KEY`）。 |
| `glm-coding` | `anthropic` | GLM Coding Plan 相容 Anthropic 的位址 | 用 API 金鑰（`GLM_CODING_API_KEY`），以 Bearer 送出。 |
| `grok-subscription` | `grok-subscription` | 用訂閱的 Grok | `kt login grok-subscription`。帶 `image_gen` 和 `video_gen`。 |
| `deepseek`、`qwen`、`minimax`、`opencode-go`、`groq` | `openai` | 各家相容 OpenAI 的位址 | 用 API 金鑰：`kt login <name>`。Groq 是給[語音](../guides/voice.md)用的。 |

自己電腦上的伺服器（Ollama、LM Studio、vLLM、llama.cpp 等等）會自己找到，看[模型與金鑰](../guides/models-and-keys.md)。

自己加的供應商，backend 類型是 `openai`、`anthropic` 和 `codex`；套件可以[帶別的](../guides/packages.md#自訂-llm-後端llm_backends)。以前寫的 `codex-oauth` 也讀得懂（見[設定檔參考](configuration.md#llm-profile-kohakuterrariumllm_profilesyaml)）。

其他供應商相容 OpenAI 的 `/chat/completions` 時，寫 `backend_type: openai`；相容 Anthropic 的 `/v1/messages` 時，寫 `backend_type: anthropic`。

## LLM presets

位於 `src/kohakuterrarium/llm/presets/`，那裡的 README 寫明每個數值出自哪個官方頁面。在 `llm:` 或 `--llm` 裡寫成 `provider/name`。沒有選擇模型時，KT 用該供應商的第一個；`kt model list --all` 列出全部。

有預設的，是 KT 推薦的模型，或 KT 替它多設了什麼（思考強度、快取、速度）。供應商的其他模型來自它自己的清單：在設定 → **模型**、ktui，或用 `kt config llm add` 新增。

### ChatGPT 登入（`codex`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `gpt-6.2-sol` (`sol`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.3-astra` (`astra`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.1-terra` (`terra`) | 1M | `low`, `medium`, `high`, **`xhigh`**, `max` | `speed` |
| `gpt-6-luna` (`luna`) | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | `speed` |

免費的 ChatGPT 帳號在設定時會用 `gpt-6-luna`，也就是這種帳號有的模型。

### OpenRouter（`openrouter`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `deepseek-v4.1-flash-1214` (`deepseek`) | 1.05M | `off`, `low`, **`high`**, `max` | - |
| `gemini-helium` | 1.05M | `minimal`, `low`, **`medium`**, `high`, `xhigh` | - |
| `claude-sonnet-5.6` | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6.2-sol` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `claude-opus-5.6` | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `claude-fable-5.2` | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | - |
| `claude-haiku-5.5` | 1M | `off`, `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6.3-astra` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6.1-terra` | 1.05M | `off`, `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6-luna` | 1.05M | `off`, `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gemini-4-neon` | 1.05M | `low`, **`medium`**, `high`, `xhigh` | - |
| `gemini-4-carbon` | 1.05M | `low`, **`medium`**, `high` | - |
| `gemini-4-hydrogen` | 1.05M | `low`, **`medium`**, `high`, `xhigh` | - |
| `gemini-3.8-flash` | 1.05M | `low`, `medium`, **`high`** | - |
| `gemini-3.5-flash-lite` | 1.05M | `minimal`, `low`, `medium`, **`high`** | - |
| `glm-5.4` (`glm`) | 1.05M | `low`, `high`, **`max`** | - |
| `glm-5.3-flash` | 1.05M | `low`, `high`, **`max`** | - |
| `kimi-k3.1-pro` (`kimi`, `kimi-coder`) | 1.05M | `off`, `low`, `high`, **`max`** | - |
| `minimax-m4` (`minimax`) | 1.05M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `minimax-m3.1-flash` | 1.05M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `qwen4-max` (`qwen`, `qwen-max`, `qwen-coder`) | 1M | `off`, `low`, **`high`**, `xhigh` | - |
| `qwen3.8-flash` (`qwen-flash`) | 1M | `off`, `low`, `medium`, **`high`** | - |
| `grok-4.7` (`grok`, `grok-fast`, `grok-code`) | 500k | `low`, `medium`, **`high`**, `xhigh` | - |
| `mimo-v2.6-pro` | 1.05M | `off`, **`on`** | - |
| `mimo-v2.6-flash` | 1.05M | `off`, **`on`** | - |
| `mistral-5-flash` (`mistral`, `devstral`, `magistral`) | 1.05M | `low`, **`high`**, `max` | - |
| `mistral-5-nano` (`mistral-small`, `ministral`) | 1.05M | `low`, **`high`**, `max` | - |
| `muse-ember-1.1` (`muse`) | 1.05M | `minimal`, `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `nano-banana-3` | 131k | - | - |

### Anthropic（`anthropic`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `claude-sonnet-5.6` (`claude`, `claude-sonnet`, `sonnet`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |
| `claude-opus-5.6` (`claude-opus`, `opus`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |
| `claude-fable-5.2` (`claude-fable`, `fable`) | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | `cache` |
| `claude-haiku-5.5` (`claude-haiku`, `haiku`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |

`claude-opus-5.6` 要求 Anthropic 組織或工作區的資料保留期為 30 天，標準保留的組織已經符合。零資料保留的組織會收到「your organization or workspace must have data retention enabled」，除非 Anthropic 特別開放。這時請用 `anthropic/claude-opus-5.5`；它和 `claude-sonnet-5.6` 沒有這個要求。

### OpenAI API（`openai`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `gpt-6.2-sol` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |
| `gpt-6.3-astra` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.1-terra` | 1.05M | `none`, `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |
| `gpt-6-luna` | 1.05M | `none`, `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |

### Google Gemini（`gemini`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `gemini-helium` (`gemini`, `helium`) | 1.05M | `minimal`, `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-4-neon` (`neon`) | 1.05M | `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-4-carbon` (`gemini-pro`, `gemini-carbon`, `carbon`, `argon`) | 1.05M | `low`, **`medium`**, `high` | - |
| `gemini-4-hydrogen` | 1.05M | `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-3.5-flash-lite` (`gemini-lite`) | 1.05M | `minimal`, `low`, **`medium`**, `high` | - |
| `gemini-3.8-flash` (`gemini-flash`) | 1.05M | `low`, `medium`, **`high`** | - |

### 小米 MiMo（`mimo`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `mimo-v2.6-pro` (`mimo`) | 1.05M | `off`, **`on`** | - |
| `mimo-v2.6-flash` | 1.05M | `off`, **`on`** | - |

### Kimi Code（`kimi-code`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `kimi-for-coding` (`kimi-code`) | 262k | `low`, `high`, `max` | - |
| `k3.2-flash` | 262k | `low`, **`high`**, `max` | - |
| `k3.1-pro` | 262k | `low`, **`high`**, `max` | - |

`kimi-for-coding` 每種方案都有，其他的需要更高的方案。視窗是 1M；方案允許時，`context=1m` 用滿它。

### GLM Coding Plan（`glm-coding`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `glm-5.4` (`glm-code`, `glm-coding`) | 262k | `low`, `high`, **`max`** | - |
| `glm-5.3-flash` | 262k | `low`, `high`, **`max`** | - |

視窗是 1M；預設使用 262k，`context=1m` 用滿它。

### Grok 訂閱（`grok-subscription`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `grok-4.7-subscription` | 500k | `low`, `medium`, `high`, `xhigh` | - |
| `grok-4.7-build-fast-subscription` | 500k | - | - |

### DeepSeek（`deepseek`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `deepseek-flash` | 1M | `low`, **`high`**, `max` | - |
| `deepseek-v4-pro` | 1M | `low`, **`high`**, `max` | - |

### Qwen（`qwen`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `qwen4-max` | 1M | `low`, **`high`**, `xhigh` | - |
| `qwen3.8-flash` | 1M | - | - |

### MiniMax（`minimax`）

| 預設（短名） | context | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `minimax-m4` | 1M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `minimax-m3.1-flash` | 1M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |

### 較早的模型和名稱

- **較早的模型**：供應商還在提供的，預設會保留，寫了它的設定就執行那個模型。清單把它們放在「更多」後面，旁邊寫著較新的。
- **已經停用的模型**：它的名稱會執行同一供應商的後繼模型，並在 log 裡寫一行。後繼模型沒有的選項會略去。
- **帶路線的名稱**（`claude-opus-5.6-or`、`gpt-5.5-api`、`gemini-3.8-flash-direct`、`or-gpt-5.4`）指 `openrouter`、`openai` 或廠商自己 API 的預設。
- **短名**（`opus`、`sol`、`gemini`）跟著一個系列最新的模型走：生物設定、`--llm` 或 `default_model` 寫 `opus`，就執行已安裝的 KT 所對應的模型。執行中選定模型的對話會保留那個模型。要固定用一個模型，寫全名：`anthropic/claude-opus-5.5`。

同名的使用者預設始終優先。

每個預設各有自己的 token 視窗（`max_context` / `max_output`），`kt model show <name>` 會顯示。`controller.max_tokens` 會覆蓋 `max_output`；要調整壓縮視窗，請設定 `compact.max_tokens`。

已安裝的套件所提供的 `llm_presets` 也會併入內建預設；見 [configuration.md 的 Package manifest](configuration.md#套件-manifest-kohakuyaml)。

## Variation groups

variation group 讓一個預設提供多個可調的選項，不必複製整個條目。在 `llm:` / `--llm` 裡用 `preset@group=option`，或用 `controller.variation_selections` 選擇；見 [configuration reference 的 Variation selector](configuration.md#variation-selector)。上面的表列出每個預設的思考強度；`kt model show <name>` 顯示全部 group。

| Group | 選項 | 改變什麼 |
|---|---|---|
| `reasoning`，Gemini 和 MiMo 是 `thinking` | 該模型有的強度；可以關閉思考的有 `none` / `off` | 模型思考多少。模型沒有的已知強度，取比它低的最近一個，再沒有就取最低的。 |
| `speed` | `normal`、`fast`，部分模型有 `ultrafast` | OpenAI 的服務層級（`fast` 即 `service_tier: priority`） |
| `mode` | `standard`、`pro` | 部分 GPT 模型的 `reasoning.mode` |
| `cache` | `5m`、`1h` | Claude 把請求開頭保留多久 |

強度寫在哪裡：`reasoning_effort`（ChatGPT 登入）、`extra_body.reasoning.effort`（OpenAI、OpenRouter）、`extra_body.output_config.effort`（Anthropic、Kimi Code）、`extra_body.reasoning_effort`（DeepSeek、Qwen、MiniMax）、`extra_body.extra_body.google.thinking_config.thinking_level`（Gemini；它的 OpenAI 相容 endpoint 只讀請求內文裡 `extra_body` 物件中的 `google`）。

---

## Prompt 區段

`prompt/aggregator.py` 由帶門控的框架區段組合出系統提示詞：生物的基礎提示詞、`## Available Functions` 與 `## Function Documentation`（文字工具格式或 `full` 文件模式）、`## Tool guidance`、外掛貢獻、`## Skills`、group 區塊（僅限處於圖中的生物）以及執行模型。主題不存在的區段不會輸出。

外掛透過在 `BasePlugin` 子類別上覆寫 `get_prompt_content(context)` 來增加文字，並在生物 config 的 `plugins` 欄位註冊。hook 見 [外掛 hook](plugin-hooks.md)。工具透過 `prompt_contribution()` 向彙整的 `## Tool guidance` 區段貢獻一行或短段落的指引。

---

## Compose 代數

運算子優先順序：`* > >> > & > |`。

| 運算子 | 意義 |
|---|---|
| `a >> b` | 串行 (會自動攤平)。`>> {key: fn}` 形成 Router。 |
| `a & b` | 乘積 (`asyncio.gather`；廣播輸入)。 |
| `a \| b` | Fallback (攔例外、試下一個)。 |
| `a * N` | 重試 (最多總共 N 次)。 |

可以直接建立的有 `Pure`、`Sequence`、`Product`、`Fallback`、`Retry`、`Router`、`Iterator`。`agent(config_path)` 給你一隻一直在的 agent，`factory(config)` 則每次呼叫都用一隻新的。

`step(creature)` 收一隻已經住在生態瓶裡的生物，`first(a, b, …)` 全部問、拿第一個回答。

Runnable 方法：`.map(f)` (輸出後處理)、`.contramap(f)` (輸入前處理)、`.fails_when(pred)` (依 predicate raise)、`.each(limit)` (清單的每一項)、`.until(done, limit)` (重複)、`.within(seconds)` (時間上限)、`.returns(type)` (有型別的回答)、`.trace(x)` 和 `.stream(x)` (每一步做了什麼)。見[用 Python 寫流程](../guides/composition.md)。

---

## MCP surface

內建 MCP meta-tool。有 MCP 伺服器的生物會自動得到 `mcp_list` 與 `mcp_call`，伺服器有資源時也會得到兩個資源工具；最後兩個需列在 `tools:` 中：

- `mcp_list`：有界的 server 概覽、單伺服器工具摘要、關鍵詞搜尋，或檢視單一工具的參數與 server instructions。
- `mcp_call`：在指定 server 上呼叫工具。
- `mcp_list_resources`：列出某個 server 的資源與資源範本。
- `mcp_read_resource`：在該 server 已開啟的對話上依 URI 讀取一個資源。
- `mcp_connect`：連到設定裡寫好的伺服器。
- `mcp_disconnect`：拆掉連線。

Server 摘要會在系統提示裡以 `## Available MCP Tools` 出現（預設由 `mcp_tool_listing: compact` 保持有界；設為 `full` 可恢復舊版完整清單）。Transport：`stdio`（子程序）、`streamable_http`（現代 HTTP MCP），以及舊式 `http`/`sse` SSE endpoint。

Python 介面：`kohakuterrarium.mcp` 的 `MCPServerConfig`、`MCPClientManager`。

---

## Extension

套件的 `kohaku.yaml` 可以貢獻 `creatures`、`terrariums`、`tools`、`plugins`、`subagents`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts`、`framework_hints`、`llm_presets`、`llm_backends`、`chat_apps`、`voice_services`、`stickers`、`drive_registrations`、`ui` 和 `python_dependencies`。`kt extension list` 會做 inventory。Python 模組依 `module:class` 參照解析；config 透過 `@pkg/path` 解析。見 [設定檔參考：Package manifest](configuration.md#套件-manifest-kohakuyaml)。

---

## 延伸閱讀

- 概念：[工具](../concepts/modules/tool.md)、[sub-agent](../concepts/modules/sub-agent.md)、[頻道](../concepts/modules/channel.md)、[用法模式](../concepts/patterns.md)。
- 指南：[做一隻生物](../guides/creatures.md)、[自訂模組](../guides/custom-modules.md)、[外掛](../guides/plugins.md)。
- 參考：[設定檔](configuration.md)、[外掛 hook](plugin-hooks.md)、[Python API](python.md)、[命令列](cli.md)。
