---
title: 工作階段與恢復
summary: 生物為什麼停了、.kohakutr 工作階段檔怎麼運作、怎麼恢復一隻生物，以及怎麼重播對話歷程。
tags:
  - guides
  - session
  - persistence
---

# 工作階段

寫給想持久化、恢復或封存 agent 執行紀錄的讀者。

工作階段 (session) 將一次執行的對話、事件、子代理對話、頻道歷史、記憶、job 紀錄、可恢復的觸發器與設定 metadata 記錄在 `.kohakutr` 檔案中。恢復會根據這些紀錄重建生物 (creature)，而不是為執行中的程序建立快照，也不會回復外部資源的狀態。

概念入門：[歷史與壓縮](../concepts/modules/history-and-compaction.md)、[工作階段與環境](../concepts/modules/session-and-environment.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 繼續舊的工作階段 | **歷史** → 那個工作階段 → **恢復** | `/resume`，或啟動畫面（`kt-ui`） | `kt resume`、`kt resume --last` |
| 用說過的話找工作階段 | **歷史**：在搜尋打一個字詞，或選月份、生物、專案；也可以用 Ctrl+K | | |
| 在一個工作階段裡搜尋 | **歷史** → **檢視** → **搜尋** | | `kt search <session> <文字>` |
| 留在最上面，或收起來 | 工作階段的選單（**歷史** 裡的 `···`、側邊欄裡按右鍵、手機上長按）→ **釘選**、**隱藏** | 啟動畫面 | |
| 從中間在新的工作階段繼續 | 回答下方的分支按鈕，聊天中與 **歷史** → **檢視** 都有 | `/fork` | |
| 比較兩個 | **歷史** → **檢視** → **比較** | | |
| 交給別人，或存成檔案 | **歷史** → 工作階段的選單（`···`）→ **匯出成工作階段檔案**、**網頁** 或 **Markdown** | `/export` | |
| 打開別人給你的 | **歷史** → **打開工作階段檔案** | | `kt resume <檔案>` |
| 刪除 | **歷史** → 工作階段的選單（`···`）→ **刪除**；勾選那裡的方塊，會一併刪除它的圖片與影片 | 啟動畫面 | |
| 一次刪除多個 | **歷史** → **選取多個**；手機上在搜尋旁邊的面板裡 | | |
| 把工作階段放在別的資料夾 | | | `KT_SESSION_DIR`，或這一次加 `--session <檔案>` |
| 這一次不儲存 | | | `--no-session` |
| 選擇那一行摘要由誰撰寫 | 設定 → **行為** → **進階** → **工作階段摘要** | | |

## 生物為什麼停了

它的聊天最後會說明是哪一種：

| 你看到的 | 為什麼停了 | 怎麼辦 |
|---|---|---|
| 它回答完了 | 這一輪結束了；沒有工作時生物不會自己繼續 | 再寫給它，或給它一個一直做下去的 [驅力](goal.md) |
| 有按鈕的問題 | 它[改東西前先詢問](asking-before-changes.md)，或有事要問你 | 回答它 |
| 「…再試一次」和時間 | 模型的服務沒有回應 | [不必做什麼，它會自己接著做](models-and-keys.md#模型沒有回答時) |
| 紅色的錯誤 | 模型拒絕了：金鑰不對、額度用完、沒有這個模型 | 修好或換一個模型，再送一次訊息 |
| **已停止**和原因 | 到了[上限](cost.md#在上限停下來)，或它一直重複同一個呼叫而沒有進展 | 寫給它，說說換什麼做法；或改掉上限 |
| 輸入框上方有**繼續** | 它還在做的時候 KT 結束了 | 按**繼續**，或寫給它 |
| 工作階段只在**歷史**裡 | 它被結束了，或 KT 關掉了 | **恢復** |

問 Gems 或管理 KT 的外面的 agent，它們看到的是同樣的原因。

## `.kohakutr` 檔案

`.kohakutr` 是一個 SQLite 資料庫 (透過 KohakuVault)，主要的表：

| 表 | 用途 |
|---|---|
| `meta` | 工作階段 metadata、設定快照、生態瓶拓樸 |
| `state` | 各 agent 的記憶筆記、輪次計數、累積 token 用量、可恢復的觸發器 |
| `events` | append-only 日誌：每個文字 chunk、工具呼叫、觸發、token 用量事件 |
| `channels` | 以頻道名稱為 key 的頻道訊息歷史 |
| `subagents` | 以 parent + name + run 為 key 的子代理對話快照 |
| `jobs` | 工具與子代理的 job 紀錄 |
| `messages` | 各 agent 與分支儲存的對話，切成共用的段 (為了快速恢復) |
| `conversation` | 每個代理最新儲存的對話由哪些訊息組成 |
| `event_paths` | 每個事件所在的分支 |
| `turn_rollup` | 每一輪的 token 與花費 |
| `history_blocks`, `history_vectors` | events 的關鍵字（FTS5）與向量索引 (給 `kt search` 用；向量由 `kt embedding` 建立) |

事件資料是 append-only 的，版本管理透過 KohakuVault 的 auto-pack。二進位產物可以放在旁邊的 `<session>.artifacts/` 目錄，所以如果一次執行產生了圖片或其他二進位輸出，封存時要把 `.kohakutr` 檔和它的 artifacts 目錄一起帶走。

### 損壞的工作階段檔

檔案損壞的工作階段會連同名稱留在每一份清單裡，並說明檔案已損壞。如果還有內容讀得到，恢復它時會救回那些內容，損壞的檔案保留在新檔案旁邊；如果什麼都讀不到，就無法開啟。兩種都可以在**歷史**裡原樣下載（**下載檔案**）和刪除。最新的變更如果還在旁邊的 `-wal` 檔裡，下載的就是包含兩者的 zip 檔；兩個檔案要放在一起。KohakuTerrarium 不會自行刪除損壞的工作階段。

### 這台電腦說不的時候

磁碟滿了、檔案被防毒軟體或 OneDrive 之類的同步程式佔用、資料夾是唯讀的、磁碟機不在：KT 會在網頁、ktui 和終端機說出是哪個檔案、為什麼。

- **工作階段進行中**：對話裡會有一行說它無法儲存。KT 把內容留在記憶體，自己重試，全部寫進檔案後就拿掉那一行。在那之前關閉工作階段或 KT，會遺失最近的訊息。
- **設定**：舊檔案保持原樣。檔案能寫入之後再儲存一次。
- **新的工作階段**：檔案建立不了就不會開始。讓資料夾可以寫入，或用 `KT_SESSION_DIR` 換一個。
- **工作資料夾不見了**：回答之前，對話裡會有一行說明。生物會繼續，但它的指令會失敗，直到資料夾回來或你換一個。
- **電腦睡眠過**：醒來後這個回合會繼續。如果某個指令的時限在睡眠中用完，生物會知道電腦睡眠過。
- **`kt run --task`** 會把這些訊息印在 stderr，不混進回答。

### 舊格式的工作階段

開啟舊格式的工作階段並繼續時，會在旁邊寫出新檔 `<name>.kohakutr-v4`，並在新檔上繼續。舊檔保持原樣，所以兩份檔案會多佔硬碟空間。很長的工作階段要花幾秒轉換，只有這一次。在「歷史」裡檢視舊工作階段、在裡面搜尋、從它分支，都不會改動它的檔案。已儲存工作階段的搜尋索引是工作階段旁邊 `.kt-search` 裡單獨的檔案，隨時可以刪除。KohakuTerrarium 2.x 會在舊檔上繼續，舊檔裡是轉換前的工作階段；在那裡寫下的內容，等新版開啟或列出這個工作階段時，會成為另一個工作階段。2.2 會拒絕旁邊還有 `.kohakutr.v3` 檔的工作階段，請先把那個檔案移走。用新版建立的工作階段只能用新版開啟。

「設定 > 檔案」會列出這些舊檔和它們佔用的空間，並可以在那裡刪除。刪除後 2.x 就無法再開啟這些工作階段，工作階段損壞時 KohakuTerrarium 也無法再用舊檔修復。舊檔後來又被寫入過的工作階段不在清單裡。

有些較舊的寫入端記錄了帶事件、輪次與分支 ID 的標準訊息，卻沒有更新工作階段的格式標記。遷移會原樣保留這些事件日誌、快照與壓縮參照，不會再轉換一次。

如果一個工作階段混有標準歷史與舊式歷史、只有快照的代理，或只有觀測事件的代理，遷移會在建立目標之前拒絕。重複或無效的事件 ID 也需要先明確修復。原本的工作階段保持完整；遷移不會猜測新的身分，也不會自動修復先前遷移過的檔案。

### 壓縮後的編輯與重新產生

壓縮會改變即時提示並寫入快速恢復快照，但不會刪除追加式事件日誌。Studio 使用持久化的 `event_id`、`turn_index` 和 `branch_id` 定位可編輯的使用者訊息。儲存並重新執行或重新產生時，會從目標歷程建立新分支，只重用來源歷程仍相容的摘要與快照，不重用依賴已修改內容的表示。舊分支及其後續事件仍可切換與恢復。定位缺失、歧義、指向回合中注入輸入或與所選分支衝突時，操作會在不修改歷程的情況下失敗。

### 多模態編輯、重新產生與分支

歷程穩定時，編輯或重新產生一個使用者輪次會從事件日誌重建其原始文字、圖片與檔案內容區塊。重新產生會重用這些區塊；編輯則提供新的內容區塊清單，並建立同層分支。繼續較早的分支時，使用該分支的歷程與相容快照，恢復後也一樣。在 Studio 中只修改文字會保留附件；刪除或替換附件只影響新分支。

儲存的助理訊息與已完成的工具結果保留結構化內容及呼叫／結果配對。失敗的工具也可能傳回診斷媒體或部分檔案；儲存的輸出仍保持結構化，錯誤與結束狀態另外記錄。重播已完成的結果不會再次執行工具。產生的圖片位元組不同時使用不同的產物路徑，因此新的同層分支不會覆寫較早產生的圖片。已完成的背景結果可供保留其呼叫的相容分支使用，不適用於排除了該呼叫的分支；儲存結果本身不會繼續未選取的分支。

內嵌位元組是不可變副本：data URL 與內嵌檔案內容（包含二進位 `FilePart.data_base64`）保留在歷程中，因此修改擷取檔案在工作區中的衍生副本不會改變後續重播。二進位檔案在儲存前不會被簡化為顯示用的預留文字。準備請求時仍受檔案讀取器與供應商能力約束；儲存位元組不代表模型能讀取所有 MIME 類型，顯示預覽會省略 base64 內容。工作區的即時路徑（`file://` 等）是動態參照，準備請求時會重新從磁碟讀取。

產生的產物位於所屬工作階段檔旁的 `<session>.artifacts/`（`generated_images/`、`generated_videos/`、`tool_outputs/`）。即使 `KT_SESSION_DIR` 指向不同的預設目錄，明確指定的 `--session` 路徑、程式介面的 `session=` 或 `Terrarium(session_dir=...)` 仍決定這些產物的歸屬。送出的請求在供應商邊界把儲存的產物 URL 解析為 data URL；對話快照保留簡短的工作階段相對參照。只解析供應商本次選用內容中的本機圖片：被請求預算排除的圖片，或屬於供應商不會作為圖片傳送的角色的圖片，不必為本次請求保持可讀。

`read` 讀到圖片時，結果保存當時驗證過的位元組：有儲存空間時存成工作階段產物，否則內嵌保存。之後刪除或覆寫來源圖片不會改變先前的結果；再讀一次同一路徑則取得新內容。已儲存的 `file://` 參照是即時參照。

限制：

- Studio 拒絕行內編輯含有文字、圖片與檔案以外內容類型的使用者訊息。
- 含多個文字區塊的使用者訊息仍可重新執行，但 Studio 不會把這些文字合併改寫成一個欄位。
- 輪次或壓縮正在執行，或背景工作尚未完成時，切換歷程、編輯／重新產生與倒回會被拒絕。同一分支上的一般輸入會排隊，不是歷程切換。
- `/branch <turn> <branch_id>` 與 `/branch latest` 也是歷程切換。所選分支會隨工作階段儲存：下一則訊息在該分支上繼續，重新開啟工作階段時也會顯示並恢復該分支。被 `/clear` 清除的上下文不會恢復。
- 快照恢復的是儲存的訊息與參照，不是缺少的產物檔案、程序或外部副作用。請把工作階段檔及其產物目錄一起封存。必要的本機圖片缺少時，準備請求會失敗，不會默默省略；不保證遠端 URL 可用。
- 這些保證涵蓋框架的文字／圖片／檔案表示與所選供應商的能力，不承諾無損的視覺摘要或跨供應商的歷程遷移。

### 穩定多模態歷程與壓縮、checkpoint

編輯未壓縮的尾端時，可以重用來源輸入未變的摘要。編輯被該摘要消費過的輪次時，則會在不使用依賴該輪次的摘要的情況下重建目標前綴。返回較早分支或恢復其相容 checkpoint 時，使用該分支的有效上下文，包括保留的媒體與呼叫／結果關係。僅為恢復歷程，不會重新執行原工具或摘要程序。

壓縮向摘要模型傳送文字投影，而不是把原始圖片交給模型做視覺分析。已被所選摘要替代的媒體，不必重新出現在後續 provider 請求中，但原始事件與仍可用的產物檔案仍保留在儲存的歷程中。摘要未消費的後來工具結果，不會僅因其呼叫來自祖先輪次就一併被涵蓋；仍適用既有來源紀錄與上下文省略規則。

checkpoint 可能已包含經過省略的工具輸出，而原始歷程重建可能在重新套用目前省略策略前恢復該輸出的完整表示。這些表示不必是完全相同的字典。應在相同摘要、使用者輸入保留與省略策略下比較有效上下文；合法的完整表示恢復，不等於重新帶回已被所選摘要消費的媒體。本機媒體只針對 provider 最終有效輸入檢查可用性，因此排除的媒體不會阻斷續聊，必要媒體缺少仍明確失敗。這些規則適用於穩定歷程，不包含壓縮或背景工作仍在執行時的歷程操作。

### 從乾淨的文字 checkpoint 直接繼續

正常完成並乾淨關閉的單一生物工作階段，在恢復後的預設輸出是 `NoneOutput`、沒有連接具名或次要的輸出、也沒有需要歷史事件的輸出接線時，可以從目前的 checkpoint 直接恢復。這條路徑保留存下的文字對話與已完成的同步工具輸出，然後走一般的請求與事件寫入 API。存下的工具不會再次執行。

有壓縮或上下文截斷、待處理工作、多模態訊息、設定了外掛或預設外掛、設定或可恢復的觸發器、啟動觸發器、MCP server 或生態瓶的工作階段，由較舊寫入端產生的檔案，以及 metadata 不支援或不一致的 checkpoint，都使用一般的恢復路徑。

寫入端在 checkpoint 旁準備一小筆接續記錄，關閉時確定事件計數已乾淨儲存才發布。記錄不含第二份訊息。它區分對話已套用到的位置與最後一個事件的位置：同一輪裡的外掛 hook 計時記錄可以跟在 checkpoint 之後，而不改變對話。附加有意義的事件、取代歷史快照，或事件索引失效，都會使它不能重用。每次可寫入的開啟都會先取走磁碟上的記錄再修改；唯讀檢視會保留它。所以，可寫入地開啟檢視而沒有產生新的可用 checkpoint 時，下一次恢復走一般路徑。

這條路徑在第一次一般接續之前都不讀取歷史事件的**內容**。開啟 store 仍可能掃描事件的 key，目前的行內 checkpoint 目錄也可能解碼其他 checkpoint 記錄。它不保證恢復時間固定，也不會加快歷史顯示。較舊的寫入端不維護這份接續記錄；跨版本輪流寫入不在保證範圍內。大量或直接修改歷史時，必須恢復 store 的計數並使衍生的事件索引失效，才能再重用。

## 工作階段存在哪

```
~/.kohakuterrarium/sessions/<name>.kohakutr
```

`<name>` 由 KT 產生，例如 `graph_1a2b3c4d5e6f_7a8b9c0d`，不代表內容：要找工作階段就用標題。`kt run` 與 `kt resume` 結束時會印出這個名稱。`KT_SESSION_DIR` 會統一調整 CLI、Studio 與 web API 的根目錄；單次執行明確指定的 `--session <path>` 優先。產生的媒體存放在所屬執行的工作階段檔旁，包含自訂 `session=` 路徑或 `Terrarium(session_dir=...)` 指定的目錄；兩者不同時，不會改存到全域 `KT_SESSION_DIR` 下。目錄名稱固定為：provider 產生圖片使用 `generated_images/`，影片使用 `generated_videos/`，一般工具的二進位輸出仍使用 `tool_outputs/`。刪除工作階段不會刪除其產物，除非你選擇刪除：確認框裡有一個針對圖片、影片與其他檔案的選項，預設不勾選，並顯示數量與大小。即使勾選，如果另一個已儲存的工作階段可能還要顯示它們（分叉、合併或拆分出的工作階段，或同一團隊的工作階段），產物仍會保留。工作階段的珍珠會隨工作階段一起刪除；分叉保有自己的珍珠。留在執行 KT 的電腦上的檔案，連同大小列在「設定 → **檔案**」，可以在那裡刪除：單一工作階段的檔案直接刪除，全部刪除前會先詢問。使用 `--no-session` 可停用工作階段持久化。

什麼都沒發生的 `kt run` 不會留下工作階段檔。只要有過一個回合、頻道裡有訊息、有 Drive、取了名稱、改動過圖，或還有訊息在等待，檔案就會保留。用 `--session <path>` 指定的檔案一律保留，無法讀取的檔案也是。

已送出但還沒進入任何回合的訊息，在恢復工作階段後會標示為**未傳送**，停在輸入框上方。網頁與 ktui 可以在那裡傳送或收回它；`--mode cli` 與 `--mode tui` 會在開始時用一行說明：`/unsent` 列出這些訊息，`/unsent send` 傳送，`/unsent drop` 捨棄。

### 執行期儲存邊界

程序執行期間，請保持工作階段儲存目錄及其上層目錄的位置不變。執行時刪除、重新
命名或移動這些目錄屬於未定義行為，由呼叫端負責；透過 Web 檔案管理、Lab、編輯器、
shell 指令或外部程式進行的操作也不例外。框架不會增加檔案系統監控或權限閘門
來強制執行這項要求。

同樣，透過通用檔案 API、寫入／編輯工具或直接資料庫存取，編輯、取代、刪除或重新
命名 `.kohakutr` 資料庫及相關 SQLite 檔案（例如 `-wal`、`-shm`），不屬於
支援的執行期維護操作。正常的記錄、Memory 更新、遷移、fork 和工作階段刪除應使用
工作階段 API。與工作階段儲存無關的一般專案檔案編輯不受影響。

下文的 metadata 讀取協調僅涵蓋單機單一程序內受支援的框架操作，不協調外部程序或
繞過這些操作的任意自訂程式碼，也不重新設計既有舊版讀寫路徑之間的並行關係。

### 從原始碼 checkout 檢查離線工作階段

在相依套件可用的原始碼 checkout 中執行：

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

檢查腳本擁有一個 `SessionStore.open_readonly()` 控制代碼，只關閉自己的控制代碼；
輸出失敗或中斷時也會執行關閉。它不改變工作階段狀態或最近活動時間，也不在關閉時
持久化重建的事件計數器。它沿用現有 Store 資源登記：同一程序內的快速讀取會延遲
其開啟，來源資源是否已釋放不確定時則阻止開啟。

這是**業務唯讀**，不是 SQLite `mode=ro`：native 資料表初始化和 SQLite 協調仍
可能修改 schema 或檔案位元組。請對離線工作階段使用此腳本，不要與另一個寫入同一
檔案的程序同時使用。它既不借用也不終結執行中 owner 的 Store，也不增加跨程序協調。

摘要計數列舉 key，不解碼事件／頻道／子代理的 payload；明確指定的詳細資料和搜尋
選項仍會讀取內容。開啟沒有持久化事件計數器的舊工作階段時，Store 建構階段仍可能
掃描事件值。僅按 key 統計摘要的最佳化並未消除這項獨立的舊版啟動成本。

### 已儲存 Conversation 的統計按需載入

開啟或重新整理已儲存工作階段檢視器的 **Conversation** 分頁時，會載入歷史索引、樹和
歷史頁，不主動計算統計摘要。索引中的 `viewer_agents` 按**同一個 Store** 未篩選摘要的
預設順序列出主代理和 attached 代理，不代表叢集合併摘要的完整目錄。歷史索引仍只對應
一個 Store；`targets` 保留原有合法 Conversation 目標（含頻道），發現
attached 命名空間不會自動將其變成新的 Conversation 目標。

切換至 Trace、Overview 或 Cost 時，才按需請求目前的摘要；同一資料重新整理代次重用
已成功或進行中的摘要請求。除非使用者明確選擇代理，Trace 仍等待未篩選摘要決定預設
選擇。Live Inspector 即使停留在 Conversation，也保持摘要與 header 總量更新。僅列舉
key 的代理探索不會消除舊工作階段缺少持久化計數器時的 Store 初始化掃描。

## 存了什麼

每個輪次 KohakuTerrarium 會記錄：

- **對話快照**：原始 message dict，透過 msgpack，分段存放，分支之間共用。保留 `tool_calls`、多模態內容與 metadata。
- **事件日誌**：每個 chunk、工具呼叫、子代理輸出、觸發器觸發、頻道訊息、壓縮、中斷或錯誤各一筆。這是正典的歷史。
- **子代理對話**：在子代理被銷毀前保存，事後可以檢視它做了什麼。
- **記憶與頻道訊息**：按 agent 與按頻道。
- **Job 紀錄**：長時間執行的工具與子代理的輸出。
- **可恢復的觸發器**：任何 `resumable: True` 的 `BaseTrigger` 子類別會序列化進 `state`，恢復時還原。
- **設定快照**：執行當下完整解析後的設定，所以就算磁碟上的設定改了，恢復也能重建 agent。
- **二進位產物**：產生的圖片等二進位輸出，寫在 session 檔旁邊的 `<session>.artifacts/` 下。

## 恢復

### Web 恢復預檢的 metadata 讀取

`POST /api/sessions/{name}/resume/preflight` 會在其**本機 metadata 讀取後段**
自動嘗試選擇性唯讀查詢，不需要設定開關或請求參數。查詢可見已提交的 SQLite WAL
資料，將 metadata 資料列讀入記憶體並釋放來源資源後，再由私有記憶體解碼器解碼。
它不會對來源檔案執行遷移、checkpoint 或業務狀態更新。

Best effort 指的是**受准入控制的最佳化**，而不是靜默復原錯誤：

- 若相關已登記的舊版資源（例如執行中的 Store 或 Memory 索引）佔用來源檔案，或
  另一個快速讀取先取得准入，本機讀取會使用既有的複製路徑。在作出此選擇前，前置
  路徑解析階段本身也可能等待正在執行的快速讀取。
- 候選來源 SQL 一旦開始，讀取或解碼失敗就會回報錯誤，不再透過複製重試。
  本機候選 SQL／解碼失敗回傳 HTTP 500，
  `detail.code = session_metadata_read_failed`。
- 若無法確認來源資源已釋放，程序內針對該檔案身分的相關已登記存取將繼續被阻止。
  預檢的資源錯誤映射回傳 HTTP 503，
  `detail.code = session_metadata_resource_unavailable`；後續請求在路徑解析
  階段遇到該狀態時也如此。這不是應盲目重試的一般忙碌回應。請停止相關工作，等待
  worker 完成，然後正常關閉／重新啟動程序；重新啟動不等於資料庫修復。來源控制
  代碼或 worker 可能仍存活時，不要手動清除佔用狀態。
- 已確認來源資源釋放後發生的私有解碼器失敗，不會隔離來源檔案。

這項最佳化不擴展到共用分類或版本探測讀取、遠端／叢集預檢分支、歷史瀏覽、其他
metadata 使用端或實際恢復操作，也不提供跨程序安全保證。上述
[執行期儲存邊界](#執行期儲存邊界)是受支援執行條件的一部分。

### CLI 恢復

```bash
kt resume --last            # 最近的工作階段
kt resume                   # 最近 10 個；按 Enter 選最新的
kt resume 購物清單         # 用標題，或標題的一部分
kt resume graph_1a2b        # 用檔名，或檔名的一部分
kt resume ~/backup/run.kohakutr
```

[worker](laboratory.md) 上的工作階段會透過這台電腦上執行中的 KT 在那個 worker 上繼續；清單會寫出它的機器。加上 `--here` 就在這台電腦上繼續。

工作階段會連同所有生物、頻道與接線一起恢復。沒有指定 `--mode` 時在 ktui 裡開啟。

旗標與 `kt run` 相同：`--mode`（`cli`、`plain`、`tui`、`ktui`）、`--llm`、`--log-level`、`--log-stderr`。`--pwd <dir>` 改在另一個資料夾工作；原來的資料夾不見又沒有 `--pwd` 時，`kt resume` 會詢問。`--missing-images` 決定怎麼處理[不見的圖片](#疑難排解)。

圖合併之後，恢復已退役的來源檔會沿著它記錄的接續者，到目前的圖與最新的對話。那張圖已在同一個引擎裡執行時，恢復直接回傳它，不重建生物。已在執行的工作階段一律原樣回傳：請求裡寫的其他資料夾或模型不會改變任何事；請在執行中的工作階段上修改。檢視歷史與明確的分叉仍使用你選的檔案。接續者不見了、合併的 checkpoint 沒完成，或後來的拆分有歧義時，恢復會以錯誤停止；請明確選擇目前的工作階段，不要重新打開過時的歷史。封存合併過的執行時，要保留被參照的接續檔。

程式化恢復是同一套 (見[從 Python 操作工作階段](#從-python-操作工作階段))：

```python
from kohakuterrarium import Terrarium

# 從已儲存的工作階段開一個新引擎...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...或接進一個已經在跑其他圖的引擎。
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

兩者都接受路徑或 `SessionStore`；`llm=` 可以不寫，用來指定模型，可以是選擇器字串或模型物件，優先於這個工作階段裡先前用 `/model` 選的模型。圖的工作階段為每隻生物各存一個工作目錄。恢復在取得可寫入的 store、建立執行期、登記生命週期或接入生物之前，先做唯讀的工作目錄檢查。存下的目錄不能用時，呼叫端必須提供新的目錄、以唯讀打開歷史，或取消；不會默默退回 KohakuTerrarium 程序的目錄。

用 `workspace_overrides={"creature-id": "/new/path"}` 只替換指定的生物。多隻生物共用的失效路徑也可以用檢查回傳的 `gap_id` 指定，只替換那一組的成員。單一值的 `pwd=` 把同一個目錄用於所有成員，不能和 `workspace_overrides` 一起用。

接入成功後，確認過的替換會寫回圖的 manifest 與舊式 metadata，之後的恢復都沿用。儲存 checkpoint 失敗時，恢復會還原原本的工作目錄 metadata；沒有完全還原時記為 `partial_dirty`，不會當作正常，之後的檢查與恢復都會拒絕，直到修復那個工作階段。遠端與叢集的工作階段在實際執行各成員的 worker 上驗證路徑，並在第一次接入之前檢查所有成員。叢集 API 的呼叫端可以用成員的工作階段 ID 限定替換，所以不同 worker 上相同的生物或路徑組可以指到不同目錄。

檔案存在但無法恢復（未知的類型、metadata 缺少設定路徑，或工作目錄沒有解決）時，會丟出有型別的恢復錯誤。

恢復做的事：

1. 讀取工作階段的圖：有哪些生物、各自執行用的設定、頻道與接線。
2. 照著它重建生物，掛上同一個 `SessionStore`。
3. 放回對話、記憶、頻道與觸發器的狀態。
4. 啟動控制器；先前說過的都在上下文裡。

工作階段沿用自己的設定。改了生物的 `config.yaml`、提示詞或 `terrarium.yaml`，之後新開的工作階段會用到，已儲存的不會。在工作階段裡切換的東西（模型、外掛、工具）會跟著它保存。

### 恢復後的 id

生物 id 在一個引擎裡唯一，名稱則不必。用同一份配方啟動的兩個團隊都有名為
`coder` 的生物，id 分別是 `coder` 和 `coder_2`。恢復的生物依序取得：

1. 儲存時的 id，只要沒有執行中的生物在用；
2. 否則取它以前執行時用過、現在空著的 id；
3. 否則取依名稱編號的新 id（`coder_3`）。

工作階段會以目前的 id 儲存，所以關閉後再恢復仍是同樣的 id，即使不帶編號的 id
已經空出來。Drive、輸出接線、父子關係和頻道連線都跟著生物到新 id，歷史仍記在
它的名稱下。

在自己的工作階段裡，用名稱或以前的 id 仍找得到該生物。在工作階段之外，id 只代表
正在使用它的那隻生物。圖 id 同理：空著時保留，被占用時更換，因此分叉或副本可以
與來源同時開啟。

## Web UI 中的開放工作階段

頁面左側的 **執行中** 只列出目前仍附加 runtime 的工作階段。持久化工作階段的生命週期仍是獨立維度：

- **在線且開放：** runtime 已附加，因此工作階段顯示在 Rail 中。
- **休眠且開放：** 目前沒有附加 runtime。儲存的工作階段仍可從 **歷史** 開啟，但不在這個清單裡。
- **已結束：** 使用者明確結束工作階段。儲存的歷史仍可在 **歷史** 中檢視。

關閉 Chat 或 Inspector 分頁只會 detach 該檢視，不會停止或結束工作階段，因此仍在線的 runtime 會保留在 Rail 中。後端將已停止或斷線的生物回報為非活躍後，對應列會在下一次重新整理時消失。**歷史** 頁的 **檢視** 只讀取；**恢復** 會重新啟動它。

每個新持久化的工作階段都有穩定的 `conversation_id`。runtime graph ID 在重新啟動或恢復後可以改變，檔案也可以移動或重新命名，但這些變化不會產生重複記錄。`GET /api/sessions/open` 使用此 identity 聚合在線 runtime 與帶開放 marker 的已儲存 session，並讓在線列優先；Rail 只渲染 `is_live: true` 的列。Session index 與查詢依已驗證使用者的 session directory 隔離，因此一位使用者的索引不會回傳另一位使用者的資料。

儲存的生命週期 marker 是明確的。引入 marker 之前建立的舊 session 仍可在歷史中存取。一般 runtime Stop 會保留開放 marker，並記錄 paused/dormant 狀態；明確 **End** 會清除 marker 並記錄 terminal 狀態。本機、遠端與 cluster 操作都會在 Rail 重新整理前同步儲存檔中的 marker。

Resume 依儲存工作階段執行 singleflight：兩個瀏覽器同時要求時只執行一次伺服器端恢復；取消其中一個等待者不會取消共享恢復，失敗後仍可重試。Cluster resume 採 all-or-error 語意：任何成員恢復失敗或儲存的連線無法重建時，伺服器會補償已恢復成員、清理 partial runtime metadata、保留原始儲存生命週期，並回傳非成功回應，而不是留下 degraded partial cluster。

## 在 Studio 中找到已儲存的工作階段

**歷史** 頁面顯示生態瓶或主要生物的名稱，下面是標題。恢復、歷史與刪除使用檔案名稱。打開的聊天與檢視分頁在執行期 metadata 到達時更新名稱，不會關閉分頁。

清單的預覽取主要生物存下的目前對話中，最後一則不是空白的使用者訊息，不含工具回饋。沒有可讀快照的舊工作階段使用第一個使用者輸入事件；空的對話預覽為空。這是一小段文字預覽，不是 AI 摘要；壓縮後的快照可能不含較早的使用者訊息。

在那個頁面可以搜尋、選擇專案、月份或生物，並依最近使用、最新建立排序，搜尋時還能依**最符合**排序。搜尋涵蓋所有已儲存的工作階段，不只是畫面上的：標題、摘要、資料夾、生物，以及你和生物說過的話。工具傳回的內容，用工作階段裡面的搜尋來找。因為說過的話而找到的列會顯示那個地方，**檢視** 會直接打開到那裡。在**搜尋**分頁裡點一筆結果，會打開對話中的那個地方；結果上的小按鈕打開**軌跡**裡的那一輪。

每個工作階段說過的話只讀一次。更新後 KT 會自己在背景讀完，有生物在工作時會放慢。在那之前搜尋，會先顯示已找到的，並說明還剩幾個工作階段。

**釘選**和**隱藏**在工作階段的選單裡，要一次處理多個就用**選取多個**。釘選的在它的專案裡和**歷史**裡排在最前面，最近用過的在上。隱藏的不再出現在側邊欄和手機的第一頁；在**歷史**裡，搜尋旁邊的眼睛會把它們顯示出來，搜尋也找得到，並會註明。隱藏的工作階段在執行或向你提問時，會回到原來的位置。兩者都依使用者存在伺服器上，所以每個瀏覽器、手機和終端介面看到的都一樣。

## 從中間繼續

回答下方的分支按鈕，會把工作階段到那個回答為止的內容複製成新的工作階段並打開它。原來的那個保持不變。新的工作階段帶有到那裡為止的檔案、輪次與 token 數。**檢視** → **比較** 可以對照兩者，旁邊的 **工作階段樹** 顯示誰從誰而來。在別的機器上的工作階段，以及 Gems 自己住的工作階段，沒有這個按鈕。

## 專案

專案就是一個工作資料夾。側邊欄的**專案**把它們列出來，底下是各自執行中和已儲存的工作階段，
一個儲存庫的歷史集中在一處。**歷史**頁列出所有工作階段，最近用過的在前；**依專案分組**會改成按專案排列，
篩選器則只顯示一個專案。

- 每個不同的工作階段資料夾 (`pwd`) 都是一個**發現的**專案，不額外儲存。位於已知專案
  資料夾之子資料夾中的工作階段屬於該專案；專案巢狀時，最深的那個優先。
- **新增資料夾**、改名、釘選或隱藏會讓它成為**已存的**專案。已存專案儲存在設定目錄的
  `projects.json`（啟用多使用者驗證時每位使用者一份 `users/<id>/projects.json`）。
- **忘記**只刪除已存記錄。工作階段保留；仍有工作階段的資料夾會再次以發現的專案出現。
- **順序：**釘選的在前，接著是最近用過的。把專案拖到你要的位置；之後新的專案會排在最前面。
  專案裡的工作階段也可以這樣拖。
- **把工作階段移到另一個專案：**拖過去就好，它的生物從此在那個資料夾工作。執行中的會等這一輪
  結束才移動。其他機器上的、有[外部生物](external-creatures.md)的、生物在不同資料夾的，以及
  沙箱鎖住資料夾的工作階段不能移動。
- 沒有資料夾的工作階段（較舊的工作階段、各生物使用不同資料夾的生態瓶）列為**未分類**。

遠端 worker 節點上的資料夾與本機同一路徑是不同的專案。端點與
`GET /api/sessions` 的 `project` 篩選參數見 [HTTP API：專案](../reference/http.md#專案-projects)。

## HTTP 歷史分頁

歷史端點每次回傳一頁，`limit` 預設與上限都是 400 筆記錄。請把 `history_page` 和記錄一起保存；一次回應不是完整的日誌。頁面不含 `plugin_hook_timing` 記錄，追蹤檢視器用的 `GET /api/sessions/{session_name}/events` 會回傳它們。一筆記錄彙總一整輪的呼叫：`hooks` 依外掛與 hook 列出 `count`、`total_ms` 和 `longest_ms`；被攔下的呼叫單獨成一筆。

- 執行中的生物：`GET /api/sessions/{session_id}/creatures/{creature_id}/history`。
- 已儲存的目標：`GET /api/sessions/{session_name}/history/{target}`。
- `stream=events`（預設）在 `events` 回傳實際的事件列；`stream=snapshot` 在 `messages` 回傳對話訊息列。頻道回傳 `stream=channel`，記錄放在 `messages`。

已儲存工作階段的 metadata 與可用目標清單來自 `GET /api/sessions/{session_name}/history`；目標頁不含舊式的 `meta` 欄位。

第一次不帶游標。要讀較舊的記錄，把最舊那一頁的 `before` 送回；要追上新的記錄，把最新那一頁的 `after` 送回。接續時附上回傳的 `history_id` 與 `stream`。游標是不透明的，必須做 URL 編碼，不要解析，也不要換成數字的事件 ID。不要同時送 `before` 與 `after`。各方向在 `has_older` 或 `has_newer` 為 true 時繼續。`reset_required` 為 true 時，丟掉那個 stream 已快取的範圍，不帶游標與 history ID 重新開始。

`paged=false` 與不是正數的 limit（包括 `limit=0`）回傳 HTTP 400。執行中的端點也拒絕 `since_event_id`；請用不透明的 `after` 游標。只有快照的工作階段，即使第一頁要求的是事件，也可能回傳 `stream=snapshot`；請一律檢查回應的 stream。

每個事件都在 `parent_branch_path` 寫出先前每一輪的分支，所以在長的工作階段裡，路徑比事件還大。`shared_paths=true` 時，一頁把每條路徑只在 `history_page.branch_paths` 送一次，事件用 `parent_branch_path_ref` 以位置指出自己的路徑。一個條目是 `[kept, added]`：前一個條目的前 `kept` 對，接著 `added`。頁面因位元組上限而結束時，這樣也能放進更多事件。

重新整理同一段歷史的最新處時，保留先前載入的頁面。從不完整範圍算出的 token 總數只是部分。很大的記錄可能是帶有 `_history_truncated` 與 `_history_detail` 的預覽；向執行中生物端點的 `history/detail`，或已儲存歷史端點的 `{target}/detail`，送出 `stream`、`history_id` 與 `ref=_history_detail`，就能展開一筆。要離線檢視全部，用下面的 `SessionReader`。

## 中斷與恢復的工作流

```bash
kt-ui @kt-biome/creatures/swe
# 工作中... 然後輸入 /exit，或在沒有東西執行時按兩次 Ctrl+C
# 之後：
kt resume --last
```

在 [ktui](ktui.md) 裡，按兩次 Esc 會停止正在執行的這一輪，按一次 Ctrl+C 也會。離開時會儲存工作階段，並印出恢復它的指令。被強制結束 (SIGKILL) 時會跳過最後一次儲存，但事件是發生時就寫入的，幾乎都已經在磁碟上。

## 複製或封存工作階段

整個 KT，包括專案、Gems 和設定：[備份與搬家](back-up-and-move.md)。

工作階段選單裡的 **匯出成工作階段檔案** 會給你一個以標題命名的檔案：`.kohakutr`，有圖片或其他檔案時則是連同它們的 zip。裡面是整個工作階段，也包括工具傳回的內容。拿到的人用 **打開工作階段檔案** 打開，就能閱讀、搜尋並接著做。網頁只供閱讀，任何瀏覽器都能開。

```bash
# 備份
cp ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr* ~/backups/   # with its Drives (.drives)
cp -r ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.artifacts ~/backups/   # 若存在

# 從移動後的位置恢復
kt resume ~/backups/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr
```

不恢復、只檢視，用下面的 `SessionReader`，它以唯讀模式開檔，
檢視永遠不會動到 `status` 或 `last_active`。

## 從 Python 操作工作階段

### 建立工作階段：引擎持有的持久化

持久化是引擎上的一個關鍵字參數；session metadata 由框架自己寫入並驗證：

```python
from kohakuterrarium import Terrarium

# Autosession：每張圖在 session_dir 得到一個檔案。單獨加入的生物以自己的 id 命名，
# 配方、合併與分割的圖以圖命名。
engine = Terrarium(session_dir="runs/")

# 用 session= 逐生物控制：
c = await engine.add_creature(
    "@kt-biome/creatures/general",
    session="runs/student-42.kohakutr",   # 在這個精確路徑建立 store
)
# session=True   -> 在預設 session 目錄建立
# session=False  -> 不持久化，即使 autosession 開著
# session=<SessionStore> -> 直接掛上既有的 store
# session=None (預設) -> 跟隨引擎 (autosession / 圖既有的 store / 不存)

# 配方：整張圖一個 terrarium 型的 store。
await engine.apply_recipe("@kt-biome/terrariums/swe_team", session="runs/team.kohakutr")
```

`await engine.shutdown()` (或離開 `async with` 區塊) 會關閉引擎
建立的每個 store，檔案不會再卡在 `status: "running"`。

### 恢復

- `await Terrarium.resume(store_or_path, *, pwd=None, llm=None, io="none", ...)`：
  建一個新引擎並接入已儲存的工作階段。
- `await engine.adopt_session(store_or_path, *, pwd=None, llm=None, io="none", ...)`：
  恢復進執行中的引擎；回傳新的 `graph_id`。

兩者也接受 `workspace_overrides` 與 `missing_images`，見 [Python API](../reference/python.md#terrarium-引擎)。

恢復會重建工作階段保存的圖，每隻生物使用自己的工作目錄；不會對你的程序做 `os.chdir`。目錄失效時怎麼替換，見 [CLI 恢復](#cli-恢復)。

檔案存不下 Python 物件。如果 creature 的模型、工具或外掛是以物件傳入的（`llm=provider`、`tools=[...]`），重新開啟後會用它設定裡的模型，也沒有那些工具和外掛；`NotRestoredWarning` 會說明少了什麼。在 `resume` 傳入 `llm=` 可以重新給所有 creature 一個模型，其他的用 `creature.agent.add_tool(...)` 和 `await creature.agent.add_plugin(...)` 加回來。

以物件傳入模型的 creature，凡是設定裡沒有另外指定模型的地方都用這個物件：它自己的回合、壓縮、工作階段標題、子代理，以及它在同一台機器上啟動的 creature。物件沒辦法送到另一台機器；在那裡啟動的 creature 會用那台機器的預設模型，`group_add_node` 的結果會說明這一點。

用 Python 建立、由較早版本儲存的團隊，檔案裡可能只有第一個 creature 的設定。其他 creature 會保留對話和最後的系統提示詞，並使用預設的模型和工具。

### 讀取：`SessionReader`

`SessionReader` 是 `.kohakutr` 檔案的唯讀檢視介面。它透過
`SessionStore.open_readonly` 開啟，讀取永遠不會更新 `last_active`
或改動 `status`：

```python
from kohakuterrarium import SessionReader

with SessionReader("~/backups/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr") as r:
    print(r.meta["status"], r.agents)

    for turn in r.turns():               # 重組出來的 live-branch 輪次
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"[{turn.source}] {turn.user_text!r} -> "
              f"{turn.assistant_text[:60]!r} tools={tools}")

    events = r.events()                  # 原始的 append-only 日誌
    convo = r.conversation()             # 最終快照 (message dict)
    chan = r.channel_messages("tasks")   # 一條頻道的歷史

    r.index()                            # 臨時建 FTS 索引，然後：
    hits = r.search("score.json", k=5)
```

`turns()` 會跳過重新生成 / 編輯過的兄弟分支：你看到的就是
所有檢視器顯示的同一條 live branch。`search()` 只對已建索引的
工作階段回傳結果 (`kt embedding`，或用 `reader.index()` 臨時建 FTS)。

需要原始讀寫存取時，`SessionStore(path)` 還在，但任何列表 /
預覽 / 檢視器用途請用 `SessionStore.open_readonly(path)` (或直接用
`SessionReader`)：一般的開檔 + 關檔會把工作階段標成 paused 並更新
`last_active`，把「最近使用」的排序弄亂。

## 壓縮

上下文滿了之後，壓縮會縮小對話。逐生物設定：

```yaml
compact:
  enabled: true
  threshold: 0.8              # 上下文到視窗的 80% 時壓縮
  target: 0.5                 # 壓縮後目標 50%
  keep_recent_turns: 5        # 永遠原樣保留最後 N 個輪次
  compact_model: openai/gpt-6-luna  # 摘要這一步用便宜的模型
```

壓縮在背景執行 (見 [concepts/modules/history-and-compaction](../concepts/modules/history-and-compaction.md))：控制器照常跑；新摘要好了，再把對話換過去。每次壓縮都會記錄成事件。

寫摘要要付那個模型的完整輸入價格，所以可以為所有生物另選一個便宜的模型：設定 → **模型** → **壓縮用的模型**，或 ktui 的設定頁上的同一項。試過的例子是 DeepSeek V4.1 Flash (preset `openrouter/deepseek-v4.1-flash-1214`，不是較貴的 `openrouter/deepseek-v4.1-flash`)：在三段長對話的小規模試驗裡，靠它的摘要繼續工作，和靠 Claude Sonnet 5.6 的摘要一樣順利，每次花 0.003 到 0.014 美元、一到三分鐘。從下一次壓縮起生效，執行中的生物與 worker 機器上的也一樣。生物自己的 `compact_model` 優先；在那裡寫 `inherit` 表示用生物自己的模型。選定的模型失敗時，由生物自己的模型撰寫摘要，聊天裡那一行會寫出兩者。它的視窗比生物的小也沒關係：文字會分段摘要。

手動壓縮：

```
/compact
```

在 CLI / TUI 提示符下。把長工作階段交接出去、或當成上下文丟給下一次執行之前，先壓一下很有用。

## 列表與搜尋工作階段

`kt serve` 的網頁介面與 `GET /api/sessions` 使用一份 sidecar 索引：`<session_dir>/.kt-index.kvault` 這一個 SQLite 檔，快取每個工作階段列表所需的 metadata（名稱、狀態、最後活動時間、代理、預覽…），並對文字欄位提供 BM25 搜尋。你不需要直接碰它；伺服器重新啟動，或在伺服器沒開時用 `kt run` 開始的工作階段，它都能保持一致。

`GET /api/sessions` 的查詢參數：

| 參數 | 預設 | 備註 |
|---|---|---|
| `limit` | `20` | 頁面大小，最多 `500` |
| `offset` | `0` | 頁面位移 |
| `search` | `""` | 標題、摘要、路徑、生物和說過的話裡的字；每個詞都要有，打出開頭就夠 |
| `read` | `false` | 搭配 `search`：花大約一秒，讀還沒有搜尋過的工作階段裡說過的話；回應的 `unread` 是還剩幾個 |
| `after`、`before` | (無) | ISO 時間：最後活動在 `after` 當時或之後、`before` 之前 |
| `creature` | (無) | 只列有這個名字的生物的工作階段 |
| `gems` | `true` | `false` 會略過 Gems 自己住的工作階段 |
| `sort` | `last_active` | `last_active` \| `created_at` \| `name` \| `status` \| `relevance` |
| `order` | `desc` | `desc` \| `asc` |
| `status` | (無) | 精確比對 (`running`、`paused`…) |
| `config_type` | (無) | 精確比對 (`agent`、`terrarium`) |
| `node_id` | (無) | 精確比對，依執行該工作階段的 lab 節點篩選 |
| `project` | (無) | [專案](../reference/http.md#專案-projects)的 id；`none` 是沒有專案的工作階段 |
| `refresh` | `false` | 列表前先做增量 reconcile，只重讀 `(mtime, size)` 變過的檔案 |
| `full_rescan` | `false` | 強制重讀每個檔案 (手動改過磁碟上的 `.kohakutr` 之後用) |

`sort=relevance` 只在有 `search` 時有意義；用其他排序時，會先收集符合搜尋的項目，再依指定欄位排序。

索引怎麼自己保持同步：

- **推送。** API 伺服器執行期間，它持有的每個 `SessionStore` 會把更新推進索引（每 20 個事件或 5 秒，先到先算），正常使用時索引不會落後。
- **啟動時 reconcile。** 每次伺服器啟動，索引對工作階段目錄做一輪指紋比對，只重讀變過的檔案。第一次啟動會完整讀過每個檔案（bootstrap），並記住已成功。
- **`?refresh=true`。** 需要時做同樣的增量 reconcile，例如剛把備份的 `.kohakutr` 複製進工作階段目錄。掃描期間到達的請求會排在它後面，只有在自己到達*之後*才開始的掃描完成時，才略過自己那一輪；所以一連串的 refresh 最多掃描兩次，而每一次都反映了要求它的那個改動。`?full_rescan=true` 一定重讀，不會略過。

Sidecar 可以放心刪掉：下一次列表會從 `.kohakutr` 檔重建。索引裡沒有任何別處沒有的狀態。

不經 HTTP 層的列表：

```python
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)

index = get_session_index_default()
page = index.list(search="auth bug", sort="relevance", limit=10)
for row in page.rows:
    print(row["name"], row["last_active"], row["preview"])
```

## 歷史搜尋

工作階段也是一個可搜尋的知識庫。建好索引之後：

```bash
kt embedding "fix the login"            # 標題的一部分
kt search "fix the login" "auth bug"
```

agent 自己可以用 `search_history` 工具搜尋。完整走讀：[歷史搜尋](history-search.md)。

## 停用持久化

有時候你只想跑一次性的：

```bash
kt run @kt-biome/creatures/swe --no-session
```

不會建立 `.kohakutr`。這也會讓壓縮無法從磁碟找回先前的輪次 (記憶體內的壓縮照常)。

## 疑難排解

- **聊天裡說檔案損壞了。** 不必做什麼：KT 把損壞的檔案改名為 `<name>.damaged-<n>` 放在一旁，並用還能讀取的全部內容做出新檔，在上面繼續。
- **恢復時說有歷史圖片無法使用。** 應用程式與終端在打開對話前檢查本機 `file://` 參照與工作階段產物參照。放回檔案後重試就能保留圖片；所有回報的參照都能安全替換時，也可以確認換成文字註記。Lab worker 檢查自己的檔案系統。終端腳本可以選 `--missing-images=ignore|warn|error`；Python 呼叫端可以把同樣的 `missing_images=` 傳給 `Terrarium.resume`、`adopt_session` 或 `Studio.resume`。Python 預設是 `warn`：歷史不變，下一次模型請求若需要那張圖仍可能失敗。`ignore` 略過檢查；`error` 在接入工作階段前丟出 `MissingResumeImagesError`，例外帶有 `report`，含數量與每一個參照。`inspect_resume_images(path)` 不啟動代理也能回傳這份報告。兩者都在 `kohakuterrarium.session.resume.images`。
- **恢復之後有圖片不見了。** 在一隻閒置、有持久化工作階段的生物上執行 `/repair-images`，再用 `/repair-images --apply <confirmation>`（或網頁上的確認）確認預覽。它只替換可識別、已完成的較早輪次裡缺少的原圖或工作階段產物。上下文或檔案有變動時需要重新預覽。修復會儲存目前分支的上下文；記錄的事件與其他分支保持完整。被中斷、未完成或無法識別的輪次裡的圖片，請放回或重新附上，不要自動替換。
- **壓縮跑不完 / OOM。** 摘要由生物自己的重模型撰寫。在設定 → **模型**選一個便宜的**壓縮用的模型**。
- **改了生物的設定，恢復的工作階段卻看不到。** 工作階段沿用開始時的設定。要用改過的設定，請開新的工作階段。
- **`kt resume` 找不到我剛剛還看到的工作階段。** KT 在 `~/.kohakuterrarium/sessions/` 裡用標題或檔名找工作階段。檔案搬走的話，傳完整路徑。
- **複製工作階段後產生的圖片不見了。** 旁邊的 `<session>.artifacts/` 目錄也要一起複製，不只 `.kohakutr` 檔。
- **`.kohakutr` 檔很大。** 事件日誌只會附加；長工作階段會長大。封存舊的，或把工作拆成多個工作階段。壓縮會縮小活躍的對話，但完整事件歷史會留著供搜尋。
- **恢復後子代理輸出不見了。** 子代理對話在子代理完成時儲存。如果父代理在子代理進行中被中斷，最新快照就是上一個 checkpoint 存下的內容。

## 另見

- [歷史搜尋](history-search.md)：對工作階段歷史的 FTS、語意與混合搜尋。
- [設定檔](configuration.md)：壓縮設定與工作階段旗標。
- [程式化使用](programmatic-usage.md)：從 Python 驅動 agent 與引擎。
- [參考 / Python API](../reference/python.md#工作階段)：`SessionReader` / `SessionStore` 簽名。
- [概念 / 歷史與壓縮](../concepts/modules/history-and-compaction.md)：壓縮怎麼運作。
