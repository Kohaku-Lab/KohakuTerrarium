---
title: 內建模組
summary: 隨附的工具、子代理、trigger、輸入與輸出：參數形式、行為與預設值。
tags:
  - reference
  - builtins
---

# 內建模組

KohakuTerrarium 隨附的所有內建工具、子代理、輸入、輸出、使用者命令、框架命令、LLM provider 與 LLM preset，都整理在這裡。

如果你想了解工具與子代理各自的形狀，請閱讀
[concepts/modules/tool](../concepts/modules/tool.md) 與
[concepts/modules/sub-agent](../concepts/modules/sub-agent.md)。
如果你需要以任務為導向的說明，請參考 [guides/creatures](../guides/creatures.md)
與 [guides/custom-modules](../guides/custom-modules.md)。

## 工具

內建工具類別位於
`src/kohakuterrarium/builtins/tools/`。在生物設定中的 `tools:`
底下，使用裸名稱即可註冊。

### Shell 與腳本

**`bash`**：執行 shell 命令。所有平台預設使用 `bash`（Windows 上使用 Git Bash）。可透過 `type="..."` 選擇其他 shell：`bash`、`zsh`、`sh`、`fish`、`pwsh` 或 `powershell`。會擷取 stdout 與 stderr；超過 32 KB 時給出開頭、結尾，以及存有完整輸出的檔案（用 `max_output` 可改大小）。直接執行。

- 參數：`command`（必填）、`type`（shell，預設 `bash`）、`timeout`（秒）、
  `allow_concurrent`（不等一次一個的鎖）。
- 沒給 `timeout` 時，執行超過 60 秒的指令會轉到背景繼續跑，結果在之後的回合送達；給了
  `timeout` 則到時結束。子代理、`background_jobs: false`、外部 agent 與 `kt mcp-serve`
  沒有背景可轉，這種指令在 60 秒後結束。
- `run_in_background=true` 用來啟動伺服器或耗時的指令：約三秒後回合繼續，並得到它目前的輸出、
  輸出檔案與工作 id。`python` 也一樣。
- `bash`、`write`、`edit`、`multi_edit`、`notebook_edit` 一次只執行一個。自己轉到背景的指令仍然算；
  用 `run_in_background=true` 啟動的指令只算到它啟動為止。
  等了 60 秒還輪不到的呼叫不會開始（等待不算進它的 `timeout`），並回答它在等哪個工作；生物可以繼續等、用
  `stop_task` 停掉它，或加上 `allow_concurrent=true` 重來。等待期間，網頁與終端介面會顯示在等哪個工作。

**`python`**：執行 Python 子程序。在生物的工作目錄執行。直接執行。

- 參數：`code`（必填）、`timeout`（秒）。沒給 `timeout` 時，和 shell 指令一樣會轉到背景，但不需要排隊。

### 檔案操作

**`read`**：讀取文字、圖片或 PDF 內容。會記錄每個檔案的讀取狀態。圖片會以 `base64` data URL 回傳。PDF 支援需要
`pymupdf`。直接執行。

- 參數：`path`（str）、`offset`（int，可選）、`limit`（int，可選）。

**`write`**：建立或覆寫檔案。會建立父目錄。除非先讀取過檔案，否則會阻止覆寫。直接執行。

- 參數：`path`（必填）、`content`（必填）。

**`edit`**：自動偵測 unified diff（`@@`）或搜尋／取代形式。不接受二進位檔案。直接執行。

- 參數：`path`（必填）、`old`、`new`、`replace_all`（預設 false），
  或改用 `diff`（unified diff）。

**`multi_edit`**：對單一檔案依序套用一串編輯。以檔案為單位保持原子性。`strict`（預設）要每個編輯都成功才寫入；`strict=false` 寫入第一個失敗之前的編輯；`best_effort` 略過失敗項目。直接執行。

- 參數：`path`（必填）、`edits`（必填，`{old, new, replace_all}` 清單）、
  `strict`（預設 true）、`best_effort`（需要 `strict=false`）。

**`glob`**：依修改時間排序的 glob。遵守 `.gitignore`。會提早終止。直接執行。

- 參數：`pattern`（必填）、`path`、`limit`（預設 100）、
  `gitignore`（預設 true）。
- 輸出：從工作目錄開始的路徑，在它之外則是絕對路徑；`grep` 也一樣。來自同一個
  很深的資料夾的長列表只寫一次該資料夾（`.../ = src/deep/`），每條路徑以 `.../` 開頭。

**`grep`**：跨檔案進行正規表示式搜尋。支援 `ignore_case`。會略過二進位檔案。直接執行。

- 參數：`pattern`（必填）、`path`、`glob`（限定檔案）、`limit`（預設 50）、
  `ignore_case`、`gitignore`（預設 true）。

**`tree`**：目錄列表，並為 markdown 檔案附上 YAML frontmatter 摘要。直接執行。

- 參數：`path`、`depth`（預設 3）、`limit`（預設 100）、`hidden`、
  `gitignore`（預設 true）。

**`notebook_read`**：將 Jupyter notebook (`.ipynb`) 讀成精簡 Markdown 摘要、指定 cell 或原始 JSON。直接執行。

- 參數：`path`（必填）、`cell_id`、`offset`、`limit`、
  `include_outputs`（`none`、`summary` 或 `all`）、`include_metadata`、
  `max_source_chars`、`max_output_chars`。

**`notebook_edit`**：替換、插入、刪除或追加 Jupyter notebook cell，並保留 notebook metadata。直接執行。

- 參數：`path`（必填）、`cell_id`、`new_source`、`cell_type`、
  `edit_mode`（`replace`、`insert` 或 `delete`）、`insert_location`、
  `clear_outputs`、`edits`（一次多個編輯）、`strict`、`best_effort`。

### Web

**`web_fetch`**：將 URL 擷取為 Markdown。預設 `backend: auto` 依序嘗試
頁面本身 → 空的瀏覽器（頁面不用瀏覽器時文字太少，而且有瀏覽器可用）→ Jina → 整頁內容（含選單）；
`backend: deepseek` 使用直連 Fetch，`fallback: auto` 明確允許暫時故障後回退。

- 參數：`url`、`max_length`（1–100000，預設 100000）。

**`web_search`**：預設 DuckDuckGo，可選 `codex`、`deepseek_api`（直連 Search）
和 `deepseek`（舊 Responses，僅 Pro）。DeepSeek Key 透過 `kt config key set deepseek`
設定。`fallback: duckduckgo` 僅處理暫時故障。後端獨立於生物主模型。
直連結果保留來源 URL，不標記為模型驗證過的引用。

- 參數：`query`（必填）、`max_results`（相容 `limit`）；直連另支援
  `need_content`、`ori_question`。
- 直連 query 為 1–128 字元，結果數為 1–50；`localization` 執行時設定填寫 IP。

### Browser

由 [`browser` 外掛](builtin-plugins.md#browser)提供，不必列在 `tools:` 底下：
啟用外掛就會加入全部六個，停用則會移除。它們共用每隻生物（及其子代理）的一個
Chromium，頁面來的文字會包在標記為不受信任的 `page_content` 元素裡回傳。除了
`browser_tabs` 以外，每個工具都接受選用的 `tab`（預設為使用中分頁）。每個選用
參數也接受空值（`""`、`0`、`false`、`[]`），代表沒有提供，給必須填滿每個參數的
模型使用。見 [guides/browser](../guides/browser.md)。

**`browser_navigate`**：開啟 URL，或上一頁、下一頁、重新載入。回傳頁首行（分頁 id
與 URL）以及帶 ref 的頁面文字；頁面超過 8000 個字元時只列可互動元素。網路政策拒絕的 URL 會回傳指出原因的錯誤。

- 參數：`url`（http 或 https）、`action`（預設 `goto`，另有 `back`、`forward`、
  `reload`；後三者會忽略 `url`）。

**`browser_snapshot`**：以帶元素 ref（`e12`；分頁載入新頁面後或 frame 內為 `f1e12` / `f2e12`）的無障礙樹呈現
目前頁面；ref 標在可互動元素、frame、對話框、表格、列、article 與有名稱的容器上，frame 的來源與頁面不同時寫在它那一行；隱藏文字會丟掉，密碼與密鑰的值會遮蔽，長度上限為外掛的
`snapshot_max_chars`。沒有瀏覽器在跑時會啟動它。

- 參數：`ref`（單一子樹）、`depth`（0 表示不限）、`query`（符合的行與其祖先）、`interactive`
  （只列控制項）、`boxes`（元素在 viewport 中的像素位置）。

**`browser_act`**：在單一分頁上依序執行一批動作，遇到第一個失敗就停。每個動作回傳
一行狀態，加上頁面的變化（新增或變更的行、標成 `(moved)` 的元素、導覽、新開的
分頁及其文字、對話框、下載、被擋下的請求）；載入了新頁面、或變化會藏住的比顯示的多時，改為顯示整個頁面。導向被擋下頁面的動作會回報為失敗並結束這批動作；卡住的動作（預設超過 60 秒）也會結束這批動作。動作數量不限，一批最多執行 10 分鐘。`click`、
`hover`、`drag` 也接受 viewport 座標（`x` / `y`、`to_x` / `to_y`）；非空的 `ref`
優先於座標。

- 參數：`actions`（動作物件清單：`click`、`type`、`select`、`check`、`press`、
  `hover`、`scroll`、`drag`、`upload`、`wait`、`dialog`）、`files`（`upload`
  動作索引用的路徑）。

**`browser_screenshot`**：把 viewport、單一元素或整頁擷取成 CSS 像素的圖片（PNG；
超過約 500 KB 時改用 JPEG，仍然太大時縮小；整頁與元素最高 8000 px）。使用原生工具呼叫時圖片會送到模型；
文字型的工具呼叫格式只會送出文字那一行。沒有瀏覽器在跑時會啟動它。

- 參數：`ref`（優先於 `full_page`）、`full_page`、`path`（另外把圖片寫入該檔案；
  sandbox 把它當成檔案寫入來檢查）。

**`browser_tabs`**：列出、開啟、選取或關閉分頁，或關閉瀏覽器（下一次呼叫會啟動
新的）。`list` 不會啟動瀏覽器；帶 `url` 的 `new` 會開啟該頁面，和 `browser_navigate` 一樣。最多 20 個分頁；超出後 `new` 會被拒絕。

- 參數：`action`（預設 `list`，另有 `new`、`select`、`close`、`close_browser`）、
  `tab`（`select` / `close` 用）、`url`（`new` 用）。

**`browser_eval`**：在頁面中執行 JavaScript 運算式或函式（可接收一個元素），回傳
JSON 結果（在 10000 個字元處截斷）。指令碼以頁面的權限執行：它看得到頁面持有的一切，包括輸入過的密鑰，
也能改變頁面，並經由瀏覽器的代理發出請求。想在沒有它的情況下使用外掛，就關掉這個工具
（`/module disable browser_eval`）。

- 參數：`expression`、`ref`。


### Provider-native 媒體

**`image_gen`**：以 Codex 訂閱的 Images 端點產生或編輯圖片（預設 `gpt-image-2.6-sunburst`，可用工具選項 `model` 更改；需要 `kt login codex`）。使用 Codex 的生物會自動加入，除非以 `disable_provider_tools: [image_gen]` 退出；列在 `tools:` 底下時，任何模型都能用。它是一般的工具：結果帶有圖片，session store 會把產生的檔案存進工作階段的 artifacts 目錄。

- 參數：`prompt`；`transparent_background`；編輯時用 `referenced_image_paths`（最多 5 個本機檔案）或 `num_last_images_to_include`（對話中最近的 1 到 5 張圖片）；工具選項設了 `gif: true` 時另有 `gif`（`frame_count`、`frame_duration_ms`）。
- 尺寸、品質與靜態圖片的格式由後端決定。
- 有自己的 `base_url` / `api_key` 的 Codex 後端（私有或企業部署）會在 `{base_url}/images/generations` 與 `/images/edits` 收到帶有該金鑰的請求；它必須提供這些 Codex Images 端點。

### Canvas

**`canvas`**：製作、修改和讀取珍珠：聊天旁邊 canvas 上的網頁（可執行的 HTML）、Markdown 文件、程式碼和圖片，版本保存在工作階段裡。`show_app` 和 `canvas_image` 是它的舊名，在設定與呼叫中仍然有效。連接 Web UI 時由 `ui.apps` 外掛提供；寫進 `tools:` 則在所有用戶端都有。改動時若已有更新的版本（例如使用者改過），互不相碰的修改會合在一起；有衝突時不改動任何內容，而是回傳那個版本。

- 參數：`action`（make、edit、read）；`kind`、`title`、`content` 或 `path`；`pearl`、`version`、`edits`；網頁另有 `data`、`surface`、`wait_for`、`timeout_s`。

### 互動與記憶

**`ask_user`**：在使用者打開的介面裡提出一個自由回答的問題，並等待回答。沒有介面連著時立刻返回。

- 參數：`question`（必填）、`placeholder`、`multiline`、
  `timeout_s`（預設不限）、`surface`（`chat` 或 `modal`）。

**`show_card`**：顯示一張卡片，可以帶按鈕，並返回按下的按鈕。沒有按鈕、或只有連結的卡片不會等待。

- 參數：`title`（必填）、`subtitle`、`icon`、`accent`、`body`（Markdown）、`fields`（`{label, value}`）、
  `footer`、`actions`（`{id, label, style?, url?}`）、`wait_for_reply`、`timeout_s`。

**`memory`**：生物的記憶：有名字的筆記，舊訊息被摘要之後一字不差地回來。除非設定寫 `memory: false`，每隻生物都有。`scratchpad` 是它的舊名；列出 `scratchpad` 的設定會得到舊的工具（`action` 為 `get` | `set` | `delete` | `list`，加上 `key`、`value`），用的是同一份筆記。

- 參數：`action`（`write` | `edit` | `read` | `delete`）、`name`、`content`、`old`（`edit` 用：要被取代的文字）、`where`（`session` | `team` | `kept`）。
- 保留（`kept`）的筆記在以後的工作階段也有；是哪些由設定的 `memory.folder` 決定。團隊（`team`）的筆記由這個 graph 的所有生物共用，有一個以上的生物時才提供。不寫 `where` 時依序找工作階段、團隊、保留的筆記，新的筆記屬於工作階段。
- 已知格式的金鑰在儲存筆記時會被遮住。

**`search_history`**：搜尋本工作階段先前說過、做過的事。每個命中都附帶前後的事件；工具事件各佔一行。`search_memory` 是它的舊名，在設定與呼叫中仍然有效。

- 參數：`query` 或 `anchor`；過濾條件 `types`、`tool`、`rounds`、`agent`；
  `before` / `after`（預設 1，使用 anchor 時為 3）、`full`、`offset`、
  `scope`（`selected` 或 `raw`）、
  `mode`（`auto`、`fts`、`semantic` 或 `hybrid`）、`k`（預設 5）。

### 通訊

**`send_message`**：向某個 channel 發出訊息。會先解析生物本地 channel，再解析環境中的共用 channel。直接執行。

- 參數：`channel`（必填）、`message`（必填）、`reply_to`。

### 內省

**`info`**：按需載入任一工具或子代理的文件。會委派到
`src/kohakuterrarium/builtin_skills/` 底下的 skill manifest，以及各 agent 的覆寫設定。直接執行。

- 參數：`name`（必填，工具或子代理名稱）。

**`skill`**：瀏覽、搜尋或載入程序式 skill。省略 `name` 時瀏覽，傳入 `query` 時依名稱與描述搜尋模型可發現的 skill（不載入正文）；傳入 `name` 與可選 `arguments` 時呼叫。直接執行。

- 參數：`name`、`arguments`、`query`、`offset`（預設 0）、`limit`（預設 10，最大 50）。

**`stop_task`**：依 id 取消正在執行的背景工作。工作結束後才回答，之後不會再有它的訊息。移除 trigger 用 `delete_trigger`。直接執行。

- 參數：`job_id`（必填，由啟動它的呼叫回傳）。

### 可安裝的 trigger（以 `type: trigger` 形式暴露為工具）

每個通用 trigger 類別都會透過
`modules/trigger/callable.py:CallableTriggerTool` 包裝成各自的工具。生物可以在 `tools:`
底下列出 trigger 的 `setup_tool_name`，並指定
`type: trigger` 來選擇啟用。工具描述會以前綴
`**Trigger**: ` 開頭，讓 LLM 知道呼叫它會安裝一個長期存在的副作用。這三個工具都會立即回傳已安裝的 trigger id；trigger 本身則在背景中執行。

**`add_timer`**（包裝 `TimerTrigger`）：安裝週期性計時器。

- 參數：`interval`（秒，必填）、`prompt`（必填）、`immediate`（bool，預設 false）。

**`watch_channel`**（包裝 `ChannelTrigger`）：監聽具名 channel。

- 參數：`channel_name`（必填）、`prompt`（可選，支援 `{content}`）、`filter_sender`（可選）。
- agent 自己的名稱會自動設為 `ignore_sender`，以避免自我觸發。

**`add_schedule`**（包裝 `SchedulerTrigger`）：對齊時鐘的排程。

- 參數：`prompt`（必填）；`every_minutes`、`daily_at`（HH:MM）、`hourly_at`（0-59）三者必須且只能擇一。

### 群組工具（圖編輯器）

這些工具檢查或變更呼叫者所在的[圖](../concepts/glossary.md#graph--圖)。生態瓶
的每隻生物都有，會造成變更的那些用在自己的團隊上：自己、它生成的生物，以及它們再
生成的生物。[特權節點](../concepts/glossary.md#privileged-node--特權節點)則用在整張
圖上，其他特權節點除外。完整規則見
[特權節點](../concepts/multi-agent/privileged-node.md#誰可以做什麼)。其他機器上的成員
也適用。機器離線時，仍可移除它的成員和頻道，也可停止、暫停或強制停止成員，等它回來就會執行；在那之前，啟動或繼續可以取消。其他變更不會做。

- **`send_channel`**：把訊息廣播到呼叫者已接線為 send 的頻道。特權生物能在群組的每一條
  頻道上發送，包括只有其他機器上的生物在用的頻道。
  參數：`channel`（必填）、`message`（必填）、`reply_to`、`metadata`。
- **`group_send`**：繞過頻道，直接送訊息給一隻生物：呼叫者的創建者、自己的團隊或
  特權節點，在其他機器上也可以。那台機器離線時訊息會等待（`held_for`）。
  參數：`to`（必填）、`message`（必填）。
- **`group_status`**：成員（狀態、由誰生成、底下可以有多少）、頻道（監聽者、發送者、由誰
  建立、是否關閉）、輸出接線、還能生成多少，以及可生成的生物。列出所有機器上的
  成員，以及機器從何時起離線。
  參數：`include_history`、`history_limit`、`include_spawnable`。
- **`group_add_node`**：生成一隻生物作為呼叫者的孩子，可附上第一件任務。呼叫者底下
  不能有生物時沒有這個工具。設定檔中的 `group_spawn_child` 是同一個工具。
  參數：`config_path`（必填；路徑或 `@pkg/creatures/<name>`）、`name`、`task`、
  `channels`、`spawn_limit`、`llm`、`pwd`；主機連接多台機器時還有 `machine`：孩子在
  那台機器上執行，它的資料夾會一起送去。
- **`group_remove_node`**：移除一隻生物。它的孩子與頻道交給它的創建者，除非
  `subtree` 為 true。會把圖切成兩半的變更留給特權節點，此時圖會
  [自動分裂](../concepts/glossary.md#auto-split--auto-merge--自動分裂--自動合併)。
  參數：`creature_id`（必填）、`subtree`。
- **`group_control_node`**：在不移除的前提下，改變一隻生物是否工作。
  `pause` 讓它做完這個回合、不再開始新的，`resume` 讓它繼續；`stop` 取消它的工作，
  `start` 讓它回來；`kill` 停止卡住的生物，並標示為已終止。
  參數：`creature_id`（必填）、`action`（必填：`pause`、`resume`、`stop`、
  `start` 或 `kill`）。
- **`group_channel`**：建立、變更或刪除頻道，加入或離開頻道，讀取較早的訊息。
  參數：`action`（必填：`create`、`update`、`delete`、`wire` 或 `unwire`）、
  `channel`（必填）、`description`、`closed`、`creature_id`、`creature_ids`、
  `direction`（`send`、`listen` 或 `both`）。
- **`group_wire`**：加入或移除一條輸出接線。
  參數：`action`（必填：`add` 或 `remove`）、`from`（預設為呼叫者）、`to`、
  `edge_id`（`remove` 用）、`with_content`、`prompt`、`prompt_format`、
  `allow_self_trigger`。

---

## 子代理

隨附的子代理設定位於
`src/kohakuterrarium/builtins/subagents/`。在生物設定中的 `subagents:`
底下，以名稱引用即可。

內建的 `worker`、`plan`、`research`、`coordinator`、`response` 已移除：舊設定引用它們時，會記一則警告並跳過，嚴格啟動也一樣。請更新 kt-biome 或該設定；自訂子代理仍可使用。

`explore`、`critic` 與 `fork` 用 `budget` 外掛提醒收尾：每 12 次模型呼叫、每 40 次工具呼叫一次，不會被強制停下，且不自動壓縮。`explore` 與 `critic` 的上下文與 diff 由父代理提供；較大的工作交給圖裡的生物。

`fork` 從父代理上下文的獨立快照開始，並透過隔離的 provider 沿用同一個模型；`fork()` 無法回傳不同實例的 provider 會被拒絕，不會共用。`fork_enabled: false` 會停用上下文 fork 與 `/btw`；啟用時，`subagents:` 裡名為 `fork` 的項目會取代預設。

其餘內建子代理載入 `auto-compact`，turn 限制 `40/60`、工具呼叫 `75/100`。

| 名稱 | 工具 | 用途 |
|---|---|---|
| `explore` | `glob`, `grep`, `read`, `tree` | 範圍有限的工作區查詢，附上證據。 |
| `critic` | `read`, `glob`, `grep`, `tree` | 範圍有限的獨立審查；不修改，也不跑測試套件。 |
| `fork` | `read`, `glob`, `grep`, `tree` | 帶著父代理上下文快照的小型支線任務，預設啟用。不能寫入、不能用 shell、不能協調圖，也不能再往下委派。 |
| `memory_read` | 在 memory 資料夾上使用 `tree`、`read`、`grep` | 從記憶資料夾（`memory.path`）的檔案裡找出事實。 |
| `memory_write` | `tree`, `read`, `write` | 把事實寫進那些檔案。 |
| `summarize` | （無工具） | 為交接或重置濃縮對話。 |

---

## 輸入

隨附的輸入模組位於 `src/kohakuterrarium/builtins/inputs/`。

**`cli`**：Stdin 提示。選項：`prompt`、`exit_commands`。

**`cli_nonblocking`**：介面與 `cli` 相同，但在每個按鍵之間會把控制權交回 event loop (輸入過程中 trigger 會觸發時特別有用)。不讀斜線指令。選項：`prompt`、`exit_commands`、`timeout`（兩次查看鍵盤之間的秒數，預設 `0.1`）。

**`none`**：不接收輸入。供僅使用 trigger 的 agent 使用。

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

其他路由型別：

- `tui`：渲染到 Textual TUI 的 widget 樹。
- `custom` / `package`：透過 module + class 載入。

沒有純 `tts` 這個 registry key。真正的 TTS 後端 (Fish、Edge、OpenAI 等) 以 custom/package 輸出的形式出貨，繼承 `TTSModule`。

---

## 使用者命令

Slash 指令位於 `src/kohakuterrarium/builtins/user_commands/`，作用於你正在對話的生物。外掛與套件會加入更多，
例如 [`/goal`](../guides/goal.md)；[ktui](../guides/ktui.md#指令) 也有自己的指令。

指令以網頁介面的語言回答；在終端裡則用電腦的語言（`LC_ALL`、`LC_MESSAGES`、`LANG`）：英文、繁體中文、
簡體中文、日文、德文或韓文。設定 `LC_ALL=en_US.UTF-8` 就會以英文回答。

| 指令 | 別名 | 用途 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出指令。 |
| `/status` | `/info` | 模型、訊息數、工具、作業、壓縮狀態。 |
| `/model [name]` | `/llm` | 顯示目前的模型或切換。可以寫 `provider/name[@variations]`。 |
| `/settings` | `/config` | 打開設定：金鑰、供應商、模型、MCP 伺服器。 |
| `/clear` | | 清除對話。工作階段的記錄仍保留歷史。 |
| `/compact` | | 立刻壓縮上下文。 |
| `/regen` | `/regenerate`, `/retry` | 重新回答上一輪，成為新的分支。 |
| `/unsent [send\|drop] [編號]` | | 列出未傳送的訊息，傳送或捨棄它們。沒有編號就是全部。 |
| `/edit <message_index> <new content>` | | 修改過去的使用者訊息，並從那裡重新執行，成為新的分支。 |
| `/branch [<turn> <branch_id>\|latest]` | `/br` | 列出一輪的分支或選擇其中一個。新訊息與恢復的工作階段都從所選的分支繼續。 |
| `/fork [event_id] [--name name]` | | 把工作階段複製成新的 `.kohakutr` 檔案，目前這個不變。 |
| `/btw <question>` | | 帶著對話的上下文問一個旁支問題。問題與回答都不會進入對話。 |
| `/btw --continue\|--open\|--stop <job_id>` | | 繼續一個旁支問題（`--continue <job_id> <question>`）、再次顯示，或停止它。 |
| `/memory [name]` | `/scratchpad`, `/pad` | 顯示或修改記憶：`set <name> <text>`、`share <name>`、`keep <name>`、`delete <name>`、`clear`。 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 列出或切換外掛。 |
| `/module [list\|enable\|disable\|set\|edit\|reset] [name]` | `/modules`, `/mod` | 外掛與工具和它們的選項：列出、切換、修改。 |
| `/tool_options [tool] [option=value]` | `/tool-options`, `/tooloptions` | 顯示或修改由供應商執行的工具的選項，只對這個工作階段有效。`--reset` 清除。 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 列出或切換程序式 skill。 |
| `/<skill-name> [args]` | | 執行已啟用的程序式 skill（沒有同名指令時）。 |
| `/system_prompt` | `/sysprompt`, `/system-prompt` | 顯示模型實際收到的 system prompt。 |
| `/triggers` | `/trigger` | 列出作用中的觸發器。 |
| `/workspace [path]` | `/pwd`, `/cwd` | 顯示或切換工作目錄。 |
| `/env [filter]` | `/environment` | 列出環境變數。看起來像憑證的值會隱藏。 |
| `/repair-images` | | 列出歷史裡遺失的圖片，經你確認後替換。 |
| `/jobs` | | 列出這隻生物正在執行的作業。 |
| `/channels` | | 列出這隻生物所在的頻道。 |
| `/drives [list\|show\|create\|pause\|resume\|wake\|cancel\|progress]` | | 列出並修改 [Drive](../guides/programmatic-drive.md)。 |
| `/spawn <recipe>` | | 從設定啟動另一隻生物。限特權生物。 |
| `/start [name]` | | 啟動已停止的生物。 |
| `/stop [name]` | | 停止這隻生物，或指定的生物。 |
| `/exit` | `/quit`, `/q` | 離開。 |

---

## 框架命令

LLM 可輸出的內嵌指令，可取代工具呼叫。它們會直接與框架溝通（不經過工具往返）。定義於
`src/kohakuterrarium/commands/`。

框架命令使用與工具呼叫**同一語法家族**：它們存在於文字形式的 `tool_format`（bracket / XML）；`native` 的生物用的是 `info` 與 `skill` 工具。bracket 形式如下，佔位處是裸識別字：

- `[/info]tool_or_subagent[info/]`：按需載入某個工具、子代理或程序性技能的文件。
- `[/read_job]job_id[read_job/]`：讀取背景 job 的輸出。內文支援 `--lines N` 與 `--offset M`。
- `[/jobs][jobs/]`：列出仍在執行中的 jobs 與其 ID。
- `[/wait]job_id[wait/]`：阻塞目前這一輪，直到背景 job 完成。
- `[/skill]skill_name [args][skill/]`：把程序性技能的內容交給模型，用於明確呼叫。

命令名稱與工具名稱共用命名空間；為了避免與讀檔工具 `read` 衝突，讀取 job 輸出的命令命名為 `read_job`。定義於 `src/kohakuterrarium/commands/`。

---

## LLM providers

內建 provider 類型 (backend)：

| Provider | Backend type | Transport | 說明 |
|---|---|---|---|
| `codex` | `codex` | OpenAI Responses API | 透過 `CodexOAuthProvider` 路由。沒有 `base_url` 時用 ChatGPT 訂閱的 OAuth（`kt login codex`）；有 `base_url` 時用 API key 連到自訂的 OpenAI Responses 端點（不用 OAuth）。附帶 `image_gen` 等 provider-native 工具。 |
| `openai` | `openai` | OpenAI `/chat/completions` | API-key 驗證 (`OPENAI_API_KEY`)。 |
| `openrouter` | `openai` | 對 OpenRouter 的 OpenAI-compat | API-key 驗證 (`OPENROUTER_API_KEY`)；統一的 `reasoning` 參數。 |
| `anthropic` | `anthropic` | Anthropic-compatible Messages API | API-key 驗證 (`ANTHROPIC_API_KEY`)。使用官方 `anthropic` SDK。Claude 專屬旋鈕走 `extra_body` (`thinking.*`、`output_config.*`)。除非停用，會自動加上 prompt 快取標記。 |
| `gemini` | `openai` | Google 的 OpenAI-compat endpoint | API-key 驗證 (`GEMINI_API_KEY`)。 |
| `mimo` | `openai` | 小米 MiMo | `kt login mimo`。 |
| `kimi-code` | `anthropic` | Kimi Code Anthropic-compatible endpoint | API-key 驗證 (`KIMI_CODE_API_KEY`)。 |
| `glm-coding` | `anthropic` | GLM Coding Plan Anthropic-compatible endpoint | API-key 驗證 (`GLM_CODING_API_KEY`)，使用 Bearer token。 |

標準的 backend type 是 `openai`、`anthropic` 與 `codex`。舊的 `codex-oauth` backend type 值在讀取時會默默遷移 (見 [configuration 參考](configuration.md#llm-profile-kohakuterrariumllm_profilesyaml))。

其他供應商若暴露 OpenAI-compatible `/chat/completions` API，請設 `backend_type: openai`；若暴露 Anthropic-compatible `/v1/messages` API，請設 `backend_type: anthropic`。

## LLM presets

隨附於 `src/kohakuterrarium/llm/presets/catalog.py`。可作為 `llm:` 或 `--llm` 的值。

命名慣例 (2026-04 重構後)：

- 直連 / 原生 API 變體是主要名稱 (`claude-opus-4.7`、`gemini-4-argon`、`mimo-v2-pro`)。
- 走 OpenRouter 的變體用 `-or` 後綴 (`claude-opus-4.7-or`)。
- 不帶路由後綴的 OpenAI 模型（例如 `gpt-6-sol`）可使用 **Codex OAuth**。OpenAI API 直連用 `-api`，OpenRouter 用 `-or`，也可明確指定 provider。
- 舊名稱 (`claude-opus-4.6-direct`、`or-gpt-5.4`、`mimo-v2-pro-direct`…) 以別名保留，既有 config 仍然可用。

### OpenAI 透過 Codex OAuth

- `gpt-6-astra`（`gpt6`）、`gpt-6-sol` 及其他 `gpt-6` 變體
- `gpt-5.6-sol`（`gpt56`）及其他 `gpt-5.6` 變體

### OpenAI 直連 API (`-api` 後綴)

- `gpt-5.4-api` (舊別名：`gpt-5.4-direct`)
- `gpt-5.4-mini-api` (`gpt-5.4-mini-direct`)
- `gpt-5.4-nano-api` (`gpt-5.4-nano-direct`)
- `gpt-5.5-api`

### OpenAI 透過 OpenRouter (`-or` 後綴)

- `gpt-5.5-or`（別名包含 `gpt-5.4-or`、`or-gpt-5.4`）
- `gpt-6-luna-or`（別名包含 `gpt-5.4-mini-or`、`gpt-5.4-nano-or` 及其 `or-` 前綴形式）

### Anthropic Claude 直連 （無後綴，主要）

走原生 Anthropic-compatible Messages API。Effort 走 `extra_body.output_config.effort`。

- `claude-fable-5.2` (別名：`claude-fable`、`fable`)
- `claude-fable-5.1`
- `claude-fable-5`
- `claude-opus-5.6` (別名：`claude-opus`、`opus`)
- `claude-opus-5.5`
- `claude-opus-5`
- `claude-opus-4.8` (舊：`claude-opus-4.6`、`claude-opus-4.6-direct`)
- `claude-opus-4.7`
- `claude-sonnet-5.6` (別名：`claude`、`claude-sonnet`、`sonnet`；Anthropic 的隱含預設模型)
- `claude-sonnet-5.5`
- `claude-sonnet-5` (舊：`claude-sonnet-4.6`、`claude-sonnet-4.6-direct`)
- `claude-haiku-5.5` (別名：`claude-haiku`、`haiku`)
- `claude-haiku-4.5` (舊：`claude-haiku-4.5-direct`)

短名稱指向該系列最新的版本。生物設定、`--llm` 或 `default_model` 裡寫 `opus`，會使用目前安裝的 KT 版本所對應的模型。執行中選過模型的 session 會保留當時選的那個模型。要固定在某個模型，請寫全名：`anthropic/claude-opus-5.5`。

`claude-opus-5.6` 要求 Anthropic 組織或 workspace 啟用 30 天資料保留。使用標準保留設定的組織已經符合。使用零資料保留的組織會收到「your organization or workspace must have data retention enabled」錯誤，除非 Anthropic 已將該組織列為符合資格。這種情況請使用 `anthropic/claude-opus-5.5`；它和 `claude-sonnet-5.6` 都沒有這項要求。

### Anthropic Claude 透過 OpenRouter (`-or` 後綴)

- `claude-fable-5.2-or`
- `claude-fable-5.1-or`
- `claude-fable-5-or`
- `claude-opus-5.6-or`
- `claude-opus-5.5-or`
- `claude-opus-5-or`
- `claude-opus-4.8-or` (舊：`claude-opus-4.6-or`)
- `claude-opus-4.7-or`
- `claude-sonnet-5.6-or`
- `claude-sonnet-5.5-or`
- `claude-sonnet-5-or` (舊：`claude-sonnet-4.6-or`)
- `claude-haiku-5.5-or`
- `claude-haiku-4.5-or`

### Google Gemini 直連 (OpenAI-compat)

- `gemini-4-carbon`（`gemini-pro`；Gemini 的隱含預設模型）
- `gemini-4-argon`（`gemini`）
- `gemini-3.8-flash` (`gemini-flash`)
- `gemini-3.5-flash-lite` (`gemini-lite`)

### Google Gemini 透過 OpenRouter (`-or` 後綴)

- `gemini-4-argon-or`
- `gemini-3.8-flash-or`
- `gemini-3.5-flash-lite-or`
- `nano-banana` (Nano Banana 2.1 生圖模型，OpenRouter)

### 已棄用的預設集

已退役的預設集仍可解析，會落到同一 provider 上的後繼預設集並記錄警告：
`gemini-3.1-pro` → `gemini-4-argon`、`gemini-3.5-flash` → `gemini-3.8-flash`、
`gemini-3.1-flash-lite` → `gemini-3.5-flash-lite`（`gemini` 與 `openrouter`，
含 `-direct` / `-or` 名稱）。
已刪除的預設集在原路由上不再解析。同名的使用者預設集優先。

### Google Gemma (OpenRouter)

- `gemma-4-31b` (別名：`gemma`、`gemma-4`)
- `gemma-4-26b`

### Qwen (OpenRouter)

- `qwen3.5-plus` (`qwen`)
- `qwen3.5-flash`
- `qwen3.5-397b`
- `qwen3.5-27b`
- `qwen3-coder` (`qwen-coder`)
- `qwen3-coder-plus`

### Moonshot Kimi (OpenRouter)

- `kimi-k2.5` (`kimi`)
- `kimi-k2-thinking`

### Moonshot Kimi Code Direct (Anthropic-compatible)

- `kimi-for-coding` (`kimi-code`)

### MiniMax (OpenRouter)

- `minimax-m2.7` (`minimax`)
- `minimax-m2.5`

### 小米 MiMo 直連 （無後綴，主要）

- `mimo/mimo-v2.6-pro`（`mimo`）
- `mimo/mimo-v2.6-flash`
- `mimo-v2-pro`（舊別名：`mimo-v2-pro-direct`）
- `mimo-v2-flash` (舊別名：`mimo-v2-flash-direct`)

### 小米 MiMo 透過 OpenRouter (`-or` 後綴)

- `mimo-v2.6-pro-or`（OpenRouter 的隱含預設模型）
- `mimo-v2-pro-or`
- `mimo-v2-flash-or`

### GLM (Z.ai，OpenRouter)

- `glm-5`
- `glm-5-turbo` (別名：`glm`)

### GLM Coding Plan Direct (Anthropic-compatible)

- `glm-5.3`（`glm-code`、`glm-coding`）
- `glm-5.1`
- `glm-5-turbo`
- `glm-4.7`
- `glm-4.5-air`

### xAI Grok（訂閱）

以 `grok-subscription` 後端沿用本機 Grok CLI 的訂閱登入：

- `grok-subscription/grok-4.7-subscription` → `grok-4.7`
- `grok-subscription/grok-4.7-build-fast-subscription` → `grok-4.7-build-fast`
- `grok-subscription/grok-4.6-subscription` → `grok-4.6`
- `grok-subscription/grok-4.5-subscription` → `grok-4.5`

這些 preset 的上下文上限是 500,000 token，輸出上限是 65,536 token。能用哪些模型取決於訂閱帳號。Fast 使用訂閱的 Fast 模型 ID，不會改走 OpenRouter 或 API key 的 provider。它們不會改變既有的預設模型。

### xAI Grok (OpenRouter)

- `grok-4` (`grok`)
- `grok-4.20`
- `grok-4.20-multi`
- `grok-4-fast` (`grok-fast`)
- `grok-4.1-fast`
- `grok-code-fast` (`grok-code`)
- `grok-3`
- `grok-3-mini`

### Mistral (OpenRouter)

- `mistral-large-3` (別名：`mistral`、`mistral-large`)
- `mistral-medium-3.1` (`mistral-medium`)
- `mistral-medium-3`
- `mistral-small-4` (`mistral-small`)
- `mistral-small-3.2`
- `magistral-medium` (`magistral`)
- `magistral-small`
- `codestral`
- `devstral-medium`
- `devstral-small`
- `pixtral-large`
- `ministral-3-14b` (`ministral`)
- `ministral-3-8b`

每個 preset 的 token window (`max_context` / `max_output`) 會因 preset 而異，確切值請看 `src/kohakuterrarium/llm/presets/catalog.py`，或執行 `kt config llm show <name>`。`controller.max_tokens` 會覆寫 `max_output`；要調壓縮時的 window，請設 `compact.max_tokens`。

內建 preset 合併時也會把安裝套件貢獻的 `llm_presets` 一併納入；見 [configuration.md：Package manifest](configuration.md#套件-manifest-kohakuyaml)。

## Variation groups

Variation group 讓單一 preset 暴露多組旋鈕而不用重複建立條目。在 `llm:` / `--llm` 裡用 `preset@group=option` 簡寫，或用 `controller.variation_selections` 指定；見 [configuration 參考：Variation selector](configuration.md#variation-selector)。

這裡沒列到的 preset 就沒有 variation group，預設值是固定的。

### OpenAI：Codex OAuth

| Preset | Group | Options |
|---|---|---|
| `gpt-6-sol` | `reasoning` | `low`、`medium`、`high`、`xhigh`、`max` |
| `gpt-6-sol` | `speed` | `normal`、`fast` (對映 `service_tier: priority`) |

### OpenAI：直連 API (`-api` 後綴)

Patch 到 `extra_body.reasoning.effort`。

| Preset | Group | Options |
|---|---|---|
| `gpt-5.4-api`、`gpt-5.4-mini-api`、`gpt-5.4-nano-api`、`gpt-5.5-api` | `reasoning` | `none`、`low`、`medium`、`high`、`xhigh` |

### OpenAI：OpenRouter (`-or` 後綴)

透過 OpenRouter 統一參數 patch 到 `extra_body.reasoning.effort`。

| Preset | Group | Options |
|---|---|---|
| `gpt-5.5-or` | `reasoning` | `minimal`、`low`、`medium`、`high`、`xhigh` |

### Anthropic：直連

透過 compat 層 patch 到 `extra_body.output_config.effort`。

| Preset | Group | Options |
|---|---|---|
| 除 `claude-haiku-4.5` 外的所有直連 Claude preset | `reasoning` | `low`、`medium`、`high`、`xhigh`、`max` |
| 所有直連 Claude preset | `cache` | `5m`、`1h` |

沒有選擇檔位時，`claude-opus-5.6` 與 `claude-sonnet-5.6` 使用 `medium`，`claude-sonnet-5.5` 使用 `high`。

Haiku 4.5 走較舊的 extended-thinking (`budget_tokens`)，沒有 `reasoning` group。

### Anthropic：OpenRouter (`-or` 後綴)

Patch 到 `extra_body.reasoning.effort`。

| Preset | Group | Options |
|---|---|---|
| `claude-fable-5.2-or`、`claude-fable-5.1-or`、`claude-opus-5.6-or`、`claude-opus-5.5-or`、`claude-opus-5-or`、`claude-sonnet-5.6-or`、`claude-sonnet-5.5-or` | `reasoning` | `low`、`medium`、`high`、`xhigh`、`max` |
| `claude-fable-5-or`、`claude-opus-4.8-or`、`claude-opus-4.7-or`、`claude-sonnet-5-or` | `reasoning` | `minimal`、`low`、`medium`、`high`、`xhigh` |
| `claude-haiku-5.5-or` | `reasoning` | `off`、`low`、`medium`、`high`、`xhigh`、`max` |
| `claude-haiku-4.5-or` | `reasoning` | `off`、`low`、`medium`、`high` |

### Google Gemini：直連

Patch 到 `extra_body.extra_body.google.thinking_config.thinking_level`：Gemini
OpenAI-compat 端點只在請求本體層級的 `extra_body` 物件中讀取 `google`。

| Preset | Group | Options |
|---|---|---|
| `gemini-4-argon` (預設 `high`)、`gemini-3.8-flash` (預設 `high`) | `thinking` | `low`、`medium`、`high` |
| `gemini-3.5-flash-lite` (預設 `medium`) | `thinking` | `minimal`、`low`、`medium`、`high` |

### Google Gemini：OpenRouter

| Preset | Group | Options |
|---|---|---|
| `gemini-4-argon-or`、`gemini-3.8-flash-or` | `reasoning` | `low`、`medium`、`high` |
| `gemini-3.5-flash-lite-or` | `reasoning` | `minimal`、`low`、`medium`、`high` |

### Gemma / Qwen / Kimi / MiMo / GLM：OpenRouter

共用同一個 OpenRouter 統一 reasoning group (除非另行註明)。

| Preset | Group | Options |
|---|---|---|
| `gemma-4-31b`、`gemma-4-26b` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `qwen3.5-plus`、`qwen3.5-flash`、`qwen3.5-397b`、`qwen3.5-27b`、`qwen3-coder`、`qwen3-coder-plus` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `kimi-k2.5` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `mimo-v2-pro`、`mimo-v2-flash`、`mimo-v2-pro-or`、`mimo-v2-flash-or` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `glm-5`、`glm-5-turbo` | `reasoning` | `minimal`、`low`、`medium`、`high` |

`kimi-k2-thinking` 永遠開 thinking，沒有 variation group。

### Mistral：OpenRouter

| Preset | Group | Options |
|---|---|---|
| `mistral-small-4` | `reasoning` | `none`、`high` |

其他 Mistral preset (`mistral-large-3`、`mistral-medium-*`、`mistral-small-3.2`、`codestral`、`devstral-*`、`pixtral-large`、`ministral-*`) 不是 reasoning 模型。`magistral-medium` 與 `magistral-small` 是永遠開 reasoning，沒有 variation group。

### Grok / MiniMax：OpenRouter

Grok 4.x (`grok-4`、`grok-4.20`、`grok-4.20-multi`、`grok-4-fast`、`grok-4.1-fast`、`grok-code-fast`) 的 reasoning 是強制開啟且不可設定。`grok-3` / `grok-3-mini` 是舊的非 reasoning 模型。`minimax-m2.7` / `minimax-m2.5` 強制開 reasoning。都沒有 variation group。

---

## Prompt 區段

`prompt/aggregator.py` 由帶門控的框架區段組合出 system prompt：生物的基礎 prompt、`## Available Functions` 與 `## Function Documentation`（文字工具格式或 `full` 文件模式）、`## Tool guidance`、外掛貢獻、`## Skills`、group 區塊（僅限處於圖中的生物）以及執行模型。主題不存在的區段不會輸出。

外掛透過在 `BasePlugin` 子類別上覆寫 `get_prompt_content(context)` 來增加文字，並在生物 config 的 `plugins` 欄位註冊。hook 見 [plugin-hooks.md](plugin-hooks.md)。工具透過 `prompt_contribution()` 向彙整的 `## Tool guidance` 區段貢獻一行或短段落的指引。

---

## Compose 代數

運算子優先順序：`* > | > & > >>`。

| 運算子 | 意義 |
|---|---|
| `a >> b` | 串行 (會自動攤平)。`>> {key: fn}` 形成 Router。 |
| `a & b` | 乘積 (`asyncio.gather`；廣播 input)。 |
| `a \| b` | Fallback (攔例外、試下一個)。 |
| `a * N` | 重試 (額外 N 次)。 |

Factory：`Pure`、`Sequence`、`Product`、`Fallback`、`Retry`、`Router`、`Iterator`。包裝 helper：`agent(config_path)` 給常駐代理，`factory(config)` 給每次呼叫都 ephemeral 的代理。

Runnable 方法：`.map(f)` (輸出後處理)、`.contramap(f)` (輸入前處理)、`.fails_when(pred)` (依 predicate raise)。

---

## MCP surface

內建 MCP meta-tool。有 MCP 伺服器的生物會自動得到 `mcp_list` 與 `mcp_call`，伺服器有資源時也會得到兩個資源工具；最後兩個需列在 `tools:` 中：

- `mcp_list`：有界的 server 概覽、單伺服器工具摘要、關鍵詞搜尋，或檢視單一工具的參數與 server instructions。
- `mcp_call`：在指定 server 上呼叫 tool。
- `mcp_list_resources`：列出某個 server 的資源與資源範本。
- `mcp_read_resource`：在該 server 已開啟的工作階段上依 URI 讀取一個資源。
- `mcp_connect`：連上 config 裡宣告的 server。
- `mcp_disconnect`：拆掉連線。

Server 摘要會在系統提示裡以 `## Available MCP Tools` 出現（預設由 `mcp_tool_listing: compact` 保持有界；設為 `full` 可恢復舊版完整清單）。Transport：`stdio`（子行程）、`streamable_http`（現代 HTTP MCP），以及舊式 `http`/`sse` SSE 端點。

Python 介面：`kohakuterrarium.mcp` 的 `MCPServerConfig`、`MCPClientManager`。

---

## Extension

套件的 `kohaku.yaml` 可以貢獻 `creatures`、`terrariums`、`tools`、`plugins`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts`、`framework_hints`、`llm_presets`、`python_dependencies`。`kt extension list` 會做 inventory。Python 模組依 `module:class` 參照解析；config 透過 `@pkg/path` 解析。見 [configuration.md：Package manifest](configuration.md#套件-manifest-kohakuyaml)。

---

## 延伸閱讀

- 概念：[tool](../concepts/modules/tool.md)、[sub-agent](../concepts/modules/sub-agent.md)、[channel](../concepts/modules/channel.md)、[patterns](../concepts/patterns.md)。
- 指南：[生物](../guides/creatures.md)、[custom modules](../guides/custom-modules.md)、[plugins](../guides/plugins.md)。
- 參考：[configuration](configuration.md)、[plugin-hooks](plugin-hooks.md)、[python](python.md)、[cli](cli.md)。
