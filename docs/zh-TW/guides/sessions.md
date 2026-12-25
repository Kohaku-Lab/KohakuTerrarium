---
title: 對話與恢復
summary: 生物為什麼停了、對話存在哪、怎麼接著舊對話、編輯和分支、搬到別處，以及太長時的壓縮。
tags:
  - guides
  - session
  - persistence
---

# 對話

這一頁講對話怎麼存、怎麼接著做、怎麼備份。

一段對話存成一個 `.kohakutr` 檔（紀錄檔），裡面有對話、發生過的事、sub-agent 的對話、頻道裡的話、記憶、背景工作紀錄、能恢復的觸發器和設定。恢復時 KT 照這些紀錄把生物重建。它不是把整個程式凍起來，生物在外面做過的事（例如改過的檔案）也不會還原。

概念入門：[歷史與壓縮](../concepts/modules/history-and-compaction.md)、[對話與環境](../concepts/modules/session-and-environment.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 接著舊對話 | **歷史** → 那段對話 → **繼續** | `/resume`，或啟動畫面（`kt`） | `kt resume`、`kt resume --last` |
| 用講過的話找對話 | **歷史**：搜尋打一個字詞，或選月份、生物、專案；也能用 Ctrl+K | `/resume` | |
| 在一段對話裡搜尋 | **歷史** → **檢視** → **搜尋** | | `kt search <session> <文字>` |
| 釘在最上面，或收起來 | 對話的選單（**歷史**裡的 `···`、側邊欄右鍵、手機長按）→ **釘選**、**隱藏** | 啟動畫面，或 `/sessions` | |
| 從中間開新對話繼續 | 回答下面的分支按鈕，聊天和**歷史** → **檢視**都有 | `/fork` | |
| 比較兩段 | **歷史** → **檢視** → **比較** | | |
| 交給別人或存成檔案 | **歷史** → 對話選單（`···`）→ **匯出成紀錄檔**、**網頁**或 **Markdown** | `/export` | |
| 送副本給同伺服器另一個帳號 | **歷史** → 對話選單（`···`）→ **把副本送給…**；見[把副本送給別人](give-a-copy.md) | `/give` | `kt admin users give` |
| 打開別人給你的 | **歷史** → **開啟紀錄檔** | | `kt resume <檔案>` |
| 刪除 | **歷史** → 對話選單（`···`）→ **刪除**；勾那裡的方塊連圖片影片一起刪 | 啟動畫面，或 `/sessions` | |
| 一次刪很多 | **歷史** → **選取多個**；手機在搜尋旁的面板 | | |
| 把紀錄放別的資料夾 | | | `KT_SESSION_DIR`，或這次加 `--session <檔案>` |
| 這次不存 | | | `--no-session` |
| 選那一行摘要誰寫 | 設定 → **行為** → **進階** → **對話摘要** | | |

分支出去的是那一刻的整個團隊。之後才移掉的生物也在裡面，連同它的對話、頻道和接線；之後才加入的生物不在裡面。`/fork` 沒有指定事件時，複製的是現在的團隊。團隊分散在幾台電腦上時，不管在哪一台下指令，複製的都是整個團隊，新對話會存在主機上。舊版 KT 留下的對話，對已經離開的生物可能記得不夠完整，這時新對話裡會列出少了哪幾隻。[由另一個程式執行的生物](external-creatures.md)會接著用那個程式裡對話的副本；那個程式沒辦法複製時，之前講過的內容會用純文字交給生物，聊天裡會說明。

## 生物為什麼停了

它聊天最後會說是哪一種：

| 你看到的 | 為什麼停 | 怎麼辦 |
|---|---|---|
| 它回答完了 | 這一輪結束；沒工作時生物不會自己繼續 | 再寫給它，或給它一個一直做的 [Drive](goal.md) |
| 有按鈕的問題 | 它[改東西前先問你](asking-before-changes.md)，或有事問你 | 回答它 |
| 「…再試一次」和時間 | 模型服務沒回應 | [什麼都不用做，它自己接著](models-and-keys.md#模型沒有回答時) |
| 紅色錯誤 | 模型拒絕：金鑰錯、額度用完、沒有這模型 | 修好或換模型再傳一次 |
| **已停止**和原因 | 到[上限](cost.md#在上限停下來)，或一直重複同一呼叫沒進展 | 寫給它說換做法；或改上限 |
| 輸入框上面有**繼續** | 它還在做時 KT 結束了 | 按**繼續**或寫給它 |
| 對話只在**歷史**裡 | 被結束或 KT 關掉 | **繼續** |

問 Gems 或管理 KT 的外部 agent，它們看到同樣原因。

## 關掉視窗以後

生物在 KT 裡工作，不在視窗裡。只要所在的 KT 還在跑它就繼續：

| 你關掉 | 生物會怎樣 |
|---|---|
| KT 裡的分頁、瀏覽器、手機頁面 | 繼續做。再打開就看得到做了什麼 |
| 安裝版桌面應用程式的視窗 | 跟著停並存好。開了設定 → **桌面應用程式** → **在系統匣中持續執行**，或裡面住著 [Gems](gems.md) 時繼續 |
| `kt app` 視窗 | 跟著停並存好，除非住著 Gems |
| 跑 `kt web` 的終端機 | 停下並存好 |
| 跑過 `kt serve start` 的終端機 | 繼續做到 `kt serve stop` |
| ktui 或 `kt run` | 停下存好。跑在 KT 伺服器裡的留那繼續 |
| VS Code | 繼續做 |
| 電腦蓋上、睡眠 | 停在原地，醒來接著做。設定 → **桌面應用程式** → **保持電腦喚醒** 可避免 |

同一 KT 再啟動時，原本在跑的對話自己回來，做到一半的生物接著做完。KT 不是正常結束（當掉、停電、process 被強制結束）時沒人知道那輪做了什麼，所以標成中斷，按**繼續**或傳訊息才接著，在那之前列在**等你決定**。Gems、目標、計時器照自己時間繼續。你暫停或停的保持原樣。每隻生物被告知一次：哪些工作隨 KT 結束，以及別人寫給它還沒讀的話。其他的從**歷史** → **繼續**打開。

## 刪掉的對話救得回來嗎

不行，刪了救不回：KT 不留副本、沒資源回收筒，其他電腦上的副本一起刪。它是由幾段併成的話那幾段也一起刪，確認前會列出。還在的是：

- **它在你資料夾裡改過的東西。** 刪對話不動這些。
- **它的圖片、影片和其他檔案**，除非你勾了一起刪：設定 → **檔案**裡列得出。
- **你之前另外留的**：從中間開的新對話、匯出的紀錄檔或網頁，或整個 KT 資料夾的[備份](back-up-and-move.md)。
- **外掛寫在自己檔案的內容**，到那外掛下次跑。外掛來問時 KT 告訴它你刪了這段，它就能[忘掉](../reference/plugin-hooks.md#外掛記著的對話)。為此紀錄資料夾有個檔案只留對話 id 指紋。

只是關掉的沒被刪，在**歷史**裡。

## `.kohakutr` 檔案

`.kohakutr` 是 SQLite 資料庫。主要的表：

| 表 | 用途 |
|---|---|
| `meta` | 對話本身資料、設定、團隊結構 |
| `state` | 各 agent 的記憶筆記、輪次計數、累積 token、能恢復的觸發器 |
| `events` | 發生的每件事，只往後加：每段文字、工具呼叫、觸發、token 用量 |
| `channels` | 每條頻道講過的話 |
| `subagents` | sub-agent 對話 |
| `jobs` | 工具和 sub-agent 工作紀錄 |
| `messages` | 對話內容，切小段、分支共用，所以恢復快 |
| `conversation` | 每個 agent 最新存的對話由哪些訊息組成 |
| `event_paths` | 每事件所在分支 |
| `turn_rollup` | 每輪 token 和花費 |

圖片影片等在旁邊 `<session>.artifacts/`。備份或搬走要一起帶。

### 損壞的紀錄檔

檔案壞的對話連名稱留在每個清單並說檔案壞了。還有內容讀得到時恢復會救回、壞檔留在新檔旁；什麼都讀不到就打不開。兩種都能在**歷史**原樣下載（**下載檔案**）和刪除。最新變更還在旁邊 `-wal` 時下載的是含兩者的 zip；兩檔要放一起。KohakuTerrarium 不會自己刪壞的對話。

### 這台電腦說不的時候

磁碟滿、檔案被防毒或 OneDrive 之類佔用、資料夾唯讀、磁碟機不在：KT 在網頁、ktui、終端機說哪個檔、為什麼。磁碟滿時頁面頂端會說（那時才啟動的也一樣）：對話、歷史、珍珠能看；要存的事（例如新對話）說為什麼不行。一有空間自己繼續存。

- **對話進行中**：對話一行說存不了。KT 留在記憶體自己重試，全寫進檔後拿掉那行。之前關對話或 KT，最近訊息寫到 KT 資料夾或暫存資料夾；下次啟動或打開時放回。終端機和 `kt serve stop` 說哪段、放哪。兩處都沒空間才丟。
- **設定**：舊檔原樣。能寫後再存一次。
- **新對話**：檔案建不了就不開。讓資料夾可寫或用 `KT_SESSION_DIR` 換。
- **工作資料夾不見**：回答前對話一行說明。生物繼續但指令失敗，直到資料夾回來或換一個。
- **電腦睡過**：醒來這輪繼續。某指令時限在睡眠中用完時生物知道電腦睡過。
- **`kt run --task`** 這些訊息印在 stderr、不混進回答。

### 舊格式的對話

打開舊格式對話接著做時，旁邊寫新檔 `<name>.kohakutr-v4` 在新檔上繼續。舊檔原樣，所以兩份多占空間。很長的要幾秒轉換、只這一次。在「歷史」檢視舊對話、搜尋、分支都不改它的檔。搜尋索引是旁邊 `.kt-search` 裡獨立檔，能刪：文字部分下次搜尋重建，向量要 `kt embedding` 重建，付費模型再收費。KohakuTerrarium 2.x 在舊檔繼續，舊檔是轉換前的對話；在那寫的等新版打開或列出時變另一段。2.2 拒絕旁邊還有 `.kohakutr.v3` 的對話，先移走那檔。新版建的只能新版打開。

「設定 > 檔案」顯示對話占磁碟多少、舊檔、索引、媒體各多少；列舊檔和占用空間、能在那刪。刪後 2.x 打不開這些對話，KohakuTerrarium 也不能用舊檔修壞掉的。舊檔後來又被寫過的對話不在清單。

有些舊版寫的檔內容已是新格式只是沒標。轉換時原樣保留、不再轉。

一個檔新舊內容混雜、或有重複無效事件 ID 時，KT 建新檔前就拒絕轉換、原檔不動。它不猜、也不自己修以前轉過的。

<a id="壓縮後的編輯與重新產生"></a>

### 壓縮之後還能編輯嗎

能。壓縮只改之後送給模型的，發生過的事都在檔案。編輯或重新產生時 KT 從那則開新分支；壓縮寫的摘要只有沒受這次修改影響的才再用。舊分支都在、能切回。KT 找不到你指的那則會說原因、不改對話。

<a id="多模態編輯重新產生與分支"></a>

### 有圖片的訊息、編輯和分支

編輯或重新產生時原文字、圖片、檔案都帶著。重新產生用同樣內容；編輯用改過的開新分支。網頁上只改文字時附件留著；拿掉或換附件只影響新分支。

回答和工具結果照原樣存。切分支或恢復不再跑一次工具。每次產生的圖是不同檔案，新分支不蓋舊圖。

直接貼進來的圖和檔案存當時內容，之後改工作資料夾的檔也不變。用路徑指的檔（`file://`）相反，每次送模型才讀、讀到現在內容。存下來不代表每個模型都看得懂。

產生的圖、影片、工具輸出放對話旁 `<session>.artifacts/` 的 `generated_images/`、`generated_videos/`、`tool_outputs/`。用 `--session`、`session=` 或 `Terrarium(session_dir=...)` 指了別處時它們跟著放，不受 `KT_SESSION_DIR` 影響。送模型時才讀，這次用不到的圖不見了也沒關係。

生物用 `read` 看圖時把當時看到的存下。之後圖刪改不影響之前結果；再讀一次才看到新的。

有這些限制：

- 訊息裡有文字、圖片、檔案以外的東西時網頁不能直接編輯。
- 訊息有好幾段分開文字時能重跑、不能併成一格編。
- 生物在忙、壓縮或背景工作沒完時不能切分支、編輯、重新產生、倒回。平常寫給它的話排隊。
- `/branch <turn> <branch_id>`、`/branch latest` 也算切分支。選的分支記住：下句接那、下次打開也在那。`/clear` 清掉的不回來。
- 恢復的是對話、不是檔案和程式。請連旁邊資料夾一起備份。要的圖不見會直接說、不悄悄略過；網路圖不保證還在。
- 換別家模型時圖能不能繼續看要看那模型。

<a id="穩定多模態歷程與壓縮checkpoint"></a>

### 圖片和壓縮

編輯壓縮之後的部分時摘要能繼續用。編輯已寫進摘要的部分時 KT 用原對話重新準備、不用那摘要。回舊分支用那分支自己的內容和圖。都不重跑工具、不重寫摘要。

寫摘要的模型只看文字、不看圖。寫進摘要的圖之後不再送模型，但仍在檔案、看得到。

太長的工具輸出送模型時可能只剩部分；從原對話重新準備時又看得到全部是正常的。這次不需要的圖不見不影響聊天；需要的不見會直接說。

<a id="從乾淨的文字-checkpoint-直接繼續"></a>

### 最快的恢復

只有一隻生物、全文字、正常結束關好的對話，恢復能直接接最後對話、不用重讀歷史。工具不重跑。

其他走一般恢復：壓縮過、有圖、有外掛、有觸發器、用 MCP、是團隊、或舊版寫的。結果一樣只是慢一點。

能不能走這條 route KT 關閉時寫的一小筆紀錄決定。之後有新內容、改過歷史或打開寫過，這紀錄就不用、下次走一般恢復。只檢視不影響。

這條路不讀歷史**內容**，但打開檔案本身可能仍花時間、也不讓歷史顯示更快。新舊版本輪流寫同一檔不保證能用。

## 對話存在哪

```
~/.kohakuterrarium/sessions/<name>.kohakutr
```

`<name>` 由 KT 產生，例如 `graph_1a2b3c4d5e6f_7a8b9c0d`，不代表內容：找對話用標題。`kt run`、`kt resume` 結束時印這名稱。`KT_SESSION_DIR` 統一改 CLI、Studio、web API 的根目錄；單次明確指定的 `--session <path>` 優先。產生的媒體放在所屬紀錄檔旁，含自訂 `session=` 路徑或 `Terrarium(session_dir=...)` 指的目錄；兩者不同時不改存全域 `KT_SESSION_DIR`。目錄名固定：供應商產圖 `generated_images/`、影片 `generated_videos/`、一般工具二進位 `tool_outputs/`。刪對話不刪產出物，除非你選：確認框有圖片影片其他檔案的選項、預設不勾並顯示數量大小。勾了，另一段存下對話可能還要顯示的（分叉、併或拆出的、同團隊的）仍保留。珍珠隨對話刪；分叉保有自己的。留在跑 KT 電腦上的檔案連大小列在設定 → **檔案**、能刪：單一對話直接刪、全部刪前先問。`--no-session` 不存對話。

什麼都沒發生的 `kt run` 不留紀錄檔。只要有過一輪、頻道有訊息、有 Drive、取了名、改過圖，或還有訊息在等，檔案就留。`--session <path>` 指的一律留，讀不了的也是。

送出但沒進任何輪次的訊息恢復後標**未傳送**、停輸入框上。網頁和 ktui 能在那傳或收回；`--mode cli`、`--mode tui` 開始時一行說明：`/unsent` 列出、`/unsent send` 傳、`/unsent drop` 丟。

<a id="執行期儲存邊界"></a>

### 執行中不要動它的檔案

KT 跑著時不要刪、改名、移放紀錄的資料夾和上層（網頁檔案管理、編輯器、指令都一樣）。KT 不擋你，但結果不保證。

也不要直接改刪 `.kohakutr` 和旁邊 `-wal`、`-shm`。要刪、分支、轉換用 KT 功能。其他檔案隨你。

下面的讀取方式只照顧同台、同程式的情況，管不到別的程式。

<a id="從原始碼-checkout-檢查離線工作階段"></a>

### 用腳本檢查沒在跑的對話

在原始碼資料夾跑：

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

這腳本只讀、不改對話狀態和最近使用時間，結束或中斷都關好檔。KT 正在用那檔時它等或拒絕打開。

SQLite 打開檔案本身仍可能動到一些位元組，請只對沒在跑的對話用，不要和另一個在寫的程式一起。

摘要只數筆數不讀內容；看詳細或搜尋才讀。很舊的檔沒存筆數、打開慢一點。

<a id="已儲存-conversation-的統計按需載入"></a>

### 檢視對話時不算統計

檢視器打開**對話**只載對話、不算統計。`viewer_agents` 只列這一個檔裡的 agent；`targets` 是能打開的對話和頻道。

切到**軌跡**、**總覽**或**費用**才算，同一次重整只算一次。看執行中對話時統計一直更新。

## 存了什麼

每一輪 KohakuTerrarium 記下：

- **對話**：完整訊息（含工具呼叫、圖和檔案），分段存、分支共用。
- **發生的事**：每段文字、每次工具呼叫、sub-agent 輸出、觸發、頻道訊息、壓縮、中斷、錯誤。查當時發生什麼以這為準。
- **sub-agent 對話**：事後能看它做什麼。
- **記憶和頻道裡的話**。
- **工作紀錄**：跑很久的工具和 sub-agent 輸出。
- **能恢復的觸發器**：類別寫 `resumable: True` 的，恢復時再裝。
- **設定**：當時完整設定。之後改檔，舊對話照原來的恢復。
- **檔案**：產生的圖等，在 `<session>.artifacts/`。

## 恢復

<a id="web-恢復預檢的-metadata-讀取"></a>

### 網頁恢復前的檢查

`POST /api/sessions/{name}/resume/preflight` 先看能不能恢復，只讀不寫、讀完馬上放開、不用任何設定。

盡量快，但出錯一定說：

- 檔案被用時改先複製一份再讀，可能等一下。
- 開始讀後出錯直接回報、不再用複製重試：HTTP 500，`detail.code = session_metadata_read_failed`。
- 不確定檔案放開沒時，同程式對它的使用一直擋：HTTP 503，`detail.code = session_metadata_resource_unavailable`。重試沒用，停相關工作、正常關再啟 KT。
- 放開後才出的錯不影響檔。

只用在本機檢查，不含其他電腦、檢視歷史和真正恢復。[執行中不要動它的檔案](#執行中不要動它的檔案)這裡同樣適用。

<a id="cli-恢復"></a>

### 在命令列恢復

```bash
kt resume --last            # 最近的對話
kt resume                   # 最近 10 個；按 Enter 選最新
kt resume 購物清單         # 用標題或一部分
kt resume graph_1a2b        # 用檔名或一部分
kt resume "retry timeout"   # 沒符合名稱時用裡面講過的話
kt resume ~/backup/run.kohakutr
```

[worker](laboratory.md) 上的對話透過本機跑著的 KT 在那台繼續；清單寫它的電腦。加 `--here` 就在本機繼續。

本機 KT 已在跑的對話直接接上，和 `kt attach` 一樣。用 `--task` 或從標準輸入給幾行字時由那個 KT 做、答案印這裡。

生物、頻道、接線一起回來。沒寫 `--mode` 在 ktui 打開。

選項和 `kt run` 一樣：`--mode`（`cli`、`plain`、`tui`、`ktui`）、`--llm`、`--log-level`、`--log-stderr`。`--pwd <dir>` 改資料夾；原資料夾不見又沒 `--pwd` 時 `kt resume` 問你。`--missing-images` 決定[圖片不見](#疑難排解)怎麼辦，`--all-parts` 用[從別處來的對話](#從別處來的對話)提到的全部。

兩段併過後恢復舊那段會打開併後的對話和最新的。已在跑就直接給那個，請求裡寫的別資料夾或模型沒作用，要改在裡面改。檢視歷史和開分支用的仍是你選的檔。找不到併後檔或不確定哪個時停下說明，請自己選現在的對話。備份併過的對話時後來的檔也要留。

程式恢復是同一套（見[從 Python 操作對話](#從-python-操作對話)）：

<!-- kt-docs: not run: needs two saved sessions -->
```python
from kohakuterrarium import Terrarium

# 從存下的對話開新引擎...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...或接進已在跑其他圖的引擎。
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

兩種都可給路徑或 `SessionStore`。`llm=` 可不寫；寫了用這模型、蓋掉之前 `/model` 選的。團隊裡每隻記自己的工作資料夾，恢復前先查都在不在。不在的要給新資料夾、改只檢視，或取消；KT 不自己換。

`workspace_overrides={"creature-id": "/new/path"}` 只換寫出的生物。好幾隻共用同一不見資料夾時用檢查回傳的 `gap_id` 一次換。`pwd=` 讓全部用同一資料夾，不能和 `workspace_overrides` 併用。

換過的資料夾存下之後都用新的。存失敗改回原的；改回也沒完全成功時記 `partial_dirty`，修好前不能再恢復。其他電腦上的生物由那台查資料夾、全部查完才開始。不同電腦同生物 ID 時可加成員的對話 ID 區分。

檔在卻不能恢復（不認得類型、缺設定路徑、資料夾沒解決）時丟說原因的例外。

恢復做的事：

1. 讀對話的圖：有哪些生物、各自執行用的設定、頻道和接線。
2. 照它重建生物、掛同一 `SessionStore`。
3. 放回對話、記憶、頻道和觸發器狀態。
4. 啟動控制器；之前講的都在 context。

對話沿用自己的設定。改生物 `config.yaml`、提示詞或 `terrarium.yaml`，之後新開的用到、已存的不會。在對話裡切的東西（模型、外掛、工具）跟著它存。

### 恢復後的 id

生物 id 在一個引擎裡唯一、名稱不必。同配方啟動的兩個團隊都有叫 `coder` 的，id 分別 `coder` 和 `coder_2`。恢復的生物依序拿：

1. 存時的 id，只要沒跑中生物在用；
2. 否則拿它以前跑時用過、現在空的；
3. 否則按名稱編的新 id（`coder_3`）。

對話用目前 id 存，關閉後再恢復仍同 id，就算不帶號的 id 已空出。Drive、輸出接線、父子關係和頻道連線跟著到新 id，歷史仍記在它名下。

在自己對話裡用名稱或以前 id 仍找得到。對話外 id 只代表正在用它那隻。圖 id 同理：空著保留、被占換，所以分叉或副本能和來源同時開。

<a id="web-ui-中的開放工作階段"></a>

## 網頁左側的「執行中」

左側**執行中**只列跑中的對話。每段對話是三種之一：

- **執行中：**在左側。
- **休眠：**沒在跑也沒結束。**歷史**能打開。
- **已結束：**你按了結束。**歷史**仍能檢視。

關聊天或檢視器分頁只是不看、對話繼續。生物停或斷線後下次更新清單消失。**歷史**的**檢視**只看、**繼續**才重新啟動。

啟動中、恢復中、或重啟 KT 後正回來的對話、生物、Gems 不用等，本機或別台都能馬上停、結束、改名、刪。第一次啟動就被停的什麼都不留；存下的保持原樣、不自己回來。

每段對話有不變的 `conversation_id`，重啟、恢復、移、改檔名不多出一筆。`GET /api/sessions/open` 用它合併跑中和存下的、跑中在前；網頁只顯示 `is_live: true`。有帳號時各看自己的。

一般停變休眠、按**結束**才算結束，都記在檔案、別台也一樣。很舊的對話沒這紀錄但歷史仍找得到。

兩個瀏覽器同時繼續同段只開一次；一個取消不影響另一個。跨幾台的團隊離線成員不拖其他、[之後再加入](laboratory.md#恢復)。其他成員要全恢復才算成功：一個失敗就停其他、還原並說原因。

<a id="在-studio-中找到已儲存的工作階段"></a>

## 在網頁上找對話

**歷史**每列先寫標題或名稱，下面摘要和摘要從哪來（例如**取自第一則提問**），再下面生物、輪數、工作資料夾。列上小箭頭打開最近一次問與答。

在別的 KT 開著的對話（例如終端機的 `kt run`）那列會寫。

那頁能搜尋、選專案、月份或生物，按**最近活動**或**最新建立**排、搜尋時還能按**最符合**。搜尋含所有存下對話：標題、摘要、資料夾、生物、誰給你的、你和生物講過的話。工具回的內容用對話裡的搜尋找。因講過的話找到的列顯示那處，**檢視**打開**搜尋**分頁已搜好同字。點結果打開那處；結果上小按鈕打開**軌跡**裡那一輪。

每段講過的話只讀一次。更新後 KT 背景讀完，有生物工作時放慢。之前搜尋先顯示找到的並說還剩幾段。

**釘選**、**隱藏**在對話選單，多個用**選取多個**。釘選的在專案和**歷史**排最前、最近用在上。隱藏的不再出現在側邊欄和手機首頁；**歷史**裡搜尋旁的眼睛顯示、搜尋也找得到並註明。隱藏對話在跑或問你時回原位。兩者按使用者存在伺服器，每個瀏覽器、手機、終端機看到一樣，`kt resume` 清單和 Gems 看的也是。釘選對話併到另一段時釘選跟過去。

Studio [養生物](raising-creatures.md)的對話不在這些清單、搜尋也不列；**歷史**同一眼睛顯示。

## 從中間繼續

回答下面的分支按鈕把對話到那回答為止複製成新對話並打開。原的不變。新的帶到那裡的檔案、輪次和 token。**檢視** → **比較**對照兩者，旁邊**對話樹**顯示誰從誰來。新對話在原電腦跑。跨幾台的團隊整個複製：各部分留自己電腦、到同一時刻。那回答之後加入的不在。某台離線時、Gems 自己住的對話沒這按鈕。

想在同一段從某回答繼續、讓兩隻在同一團隊，就讓生物[分化成兩隻](become-two.md)。

## 專案

專案就是一個工作資料夾。側邊欄**專案**列出它們、下面各自跑中和存下的對話，一個 repository 的歷史集中一處。**歷史**頁列全部、最近用的在前；**依專案分組**按專案排，篩選只看一個。

- 每個不同對話資料夾（`pwd`）是一個專案、不另外存。在已知專案子資料夾的對話屬那專案；巢狀時最深的優先。安裝套件的資料夾不算。
- **新對話**先給你在那台最近工作的資料夾。
- **專案**旁 `＋`（**加入資料夾**）、改名、釘選、隱藏會存，放設定目錄 `projects.json`（開多使用者驗證時每人 `users/<id>/projects.json`）。
- 同名專案旁顯示上層資料夾，例如 **src** 旁是 *shop* 或 *blog*。
- **從清單移除**只刪紀錄。對話留著；仍有對話的資料夾繼續列。
- **順序：**釘選在前、接著最近用。把專案拖到要的位置；之後新專案排最前。裡面的對話也能拖。
- **把對話移到另一專案：**拖過去，生物從此在那資料夾工作。跑中的等這輪完才移。別台的在那台連著時能移到同台專案。跨幾台團隊、有[外部生物](external-creatures.md)、生物在不同資料夾、沙盒鎖住資料夾的不能移。
- 沒資料夾的（舊對話、各生物不同資料夾的生態瓶）列在**無專案**。

別台電腦的資料夾路徑一樣也是另一專案。用 API 看 [HTTP API：專案](../reference/http.md#專案-projects)。

## HTTP 歷史分頁

歷史 endpoint 每次回一頁，`limit` 預設和上限 400 筆。請 `history_page` 和紀錄一起存；一次回應不是完整 log。不含 `plugin_hook_timing` 紀錄，追蹤檢視器用的 `GET /api/sessions/{session_name}/events` 回。一筆彙整一整輪呼叫：`hooks` 按外掛和 hook 列 `count`、`total_ms`、`longest_ms`；被擋的單獨一筆。

- 跑中生物：`GET /api/sessions/{session_id}/creatures/{creature_id}/history`。
- 存下目標：`GET /api/sessions/{session_name}/history/{target}`。
- `stream=events`（預設）`events` 回事件列；`stream=snapshot` `messages` 回訊息列。頻道回 `stream=channel`、紀錄在 `messages`。

存下對話的 metadata 和目標清單來自 `GET /api/sessions/{session_name}/history`；目標頁不含舊 `meta` 欄位。

第一次不帶游標。讀舊紀錄把最舊頁的 `before` 送回；追新的把最新頁 `after` 送回。接續附回傳的 `history_id` 和 `stream`。游標不透明、要 URL 編碼、別解析、別換成數字事件 ID。不要同時送 `before` 和 `after`。`has_older`、`has_newer` 為 true 就繼續。`reset_required` 為 true 時丟掉那 stream 快取、不帶游標和 history ID 重來。

`paged=false` 和非正數 limit（含 `limit=0`）回 400。執行中 endpoint 也拒 `since_event_id`；用不透明 `after`。只有快照的對話第一頁要事件也可能回 `stream=snapshot`；一律看回應的 stream。

每事件在 `parent_branch_path` 寫之前各輪分支，長對話路徑比事件大。`shared_paths=true` 時一頁把每路徑只在 `history_page.branch_paths` 送一次，事件用 `parent_branch_path_ref` 指位置。條目 `[kept, added]`：前條目前 `kept` 對接 `added`。因位元組上限結束時也能放更多事件。

重整同段歷史最新處時保留先前頁。只讀一部分時算出的 token 總數也只是部分。很大的紀錄可能是帶 `_history_truncated`、`_history_detail` 的預覽；向跑中生物的 `history/detail` 或存下歷史的 `{target}/detail` 送 `stream`、`history_id`、`ref=_history_detail` 展開。離線看全部用下面的 `SessionReader`。

<a id="中斷與恢復的工作流"></a>

## 中途離開、之後再繼續

```bash
kt ui @kt-biome/creatures/swe
# 工作中... 輸入 /exit，或在沒有東西執行時按兩次 Ctrl+C
# 之後：
kt resume --last
```

在 [ktui](ktui.md) 按兩次 Esc 停正在跑的一輪，按一次 Ctrl+C 也是。離開時存對話並印恢復指令。被強制結束（SIGKILL）跳過最後一次存，但事件發生時就寫了、幾乎都在磁碟。

## 複製或封存對話

整個 KT（含專案、Gems、設定）：[備份與搬家](back-up-and-move.md)。

對話選單的**匯出成紀錄檔**給你一個標題命名的檔：`.kohakutr`，有圖或其他檔時是連它們的 zip。裡面是整段對話含工具回的內容。拿到的人用**開啟紀錄檔**打開就能讀、搜、接著做。網頁格式只供閱讀、任何瀏覽器能開。有帳號的伺服器上 [**把副本送給…**](give-a-copy.md) 不用檔案就行。

```bash
# 備份
cp ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr* ~/backups/   # with its Drives (.drives)
cp -r ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.artifacts ~/backups/   # 若存在

# 從移過去的位置恢復
kt resume ~/backups/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr
```

不恢復只看用下面的 `SessionReader`，唯讀開檔、不動 `status`、`last_active`。

### 對話裡的金鑰和密碼

紀錄檔不存生物金鑰，可以放心複製、匯出、附在問題回報。生物設定裡有金鑰、密碼、帶登入資訊網址、MCP server `env`、`headers` 值時檔裡寫 `[kept out of this file]`。重開時：

- 生物設定檔有的值從那讀、以現在內容為準；
- 其他值（程式或網頁給的）從存對話那台的[金鑰儲存](models-and-keys.md)拿回。

兩處都沒有的電腦照樣能開。生物沒那值工作，對話一行寫哪個值、去哪填：設定檔、用那行名稱 `kt config key set`，或外掛選項。

刪對話時它的值也從金鑰儲存刪，除非 KT 列的資料夾還有別的要用。你自己放別處的副本（例如備份）之後沒這值、開時照上面說。

更早 KT 存的檔可能還有值。KT 畫面和匯出都不帶出；接著用時清乾淨。舊格式原檔和你之前自己複製的裡面仍有。你或生物寫在對話裡的不動。

### 從別處來的對話

紀錄檔也記生物怎麼組成：啟動哪些程式、載哪些程式碼、連哪些位址、在哪工作。對話來自另一台電腦或另一人時 KT 只用其中這裡已有的：

- KT 本身和裝好套件帶的；
- 你設定已有的 MCP server（指令或位址一樣）和模型供應商（位址和金鑰一樣），叫什麼都行；
- KT 自己給的語意搜尋模型。

其他都不用，含問模型附的額外設定和只寫在檔裡的搜尋模型。照樣打開，上面一列寫少了什麼和完整指令、模組或位址。按**全部使用**帶全部重載；之後這段都如此，在這複製備份也是。生物知道少了什麼、需要時告訴你。之前除非開時選了資料夾，它在 KT 資料夾 `work/` 底下自己的資料夾工作。

舊版存的可能只寫配方路徑。配方在網路上另一台時 KT 不自己讀，因為 Windows 會用你的名字登入那台。生物帶對話、最後指示和新生物工具打開；按**全部使用**後和配方寫的一樣。

保護生物的東西也是，例如沙盒和[改東西前先問你](asking-before-changes.md)。檔裡關掉某個、放寬選項或說某工具從不問，不自己生效：按按鈕前和本機用同設定新建的生物一樣。清單用文字寫（例如**關掉沙盒**）。更嚴的直接用；你自己在這段改的算你的。

- ktui 輸入框上面說：`/parts` 顯示清單問一次。
- `kt resume` 列出問一次。沒終端機或 `--task` 時不用它們繼續並說明；加 `--all-parts` 就用。
- Python 裡 `Terrarium.resume(...)` 發 `LeftOutWarning`；`use_all_parts=True` 就用。`guard_defaults={"permgate": {"enabled": True}}` 指定保護外掛起始狀態；不寫照設定。

自己的對話不問。KT 跑過的每個這類部分、你關掉或放寬的保護，都用 KT 資料夾金鑰（`own_sessions.json`）留封印，檔案沒法自稱是你的。封印在備份和整個 KT 資料夾[搬新電腦](back-up-and-move.md)後都有效。伺服器有帳號時封印只對一個帳號有效：[別人給的副本](give-a-copy.md)對你是別處來的。舊 KT 留在紀錄資料夾的檔也算你的。只帶紀錄檔到新電腦，每段問一次；KT 第一次跑前放進去的也是。[worker](laboratory.md) 上的對話也是你的：主機存的副本替那台認得的一切留封印，在別台繼續不問、worker 離線也是。

## 從 Python 操作對話

### 建立對話：引擎管持久化

讓引擎幫你存就好，一個參數：

```python
from kohakuterrarium import Terrarium

# Autosession：每張圖在 session_dir 一個檔。單獨加的生物用自己 id 命名，
# 配方、併和分的圖用圖命名。
engine = Terrarium(session_dir="runs/")

# 用 session= 逐生物控制：
c = await engine.add_creature(
    "@kt-biome/creatures/general",
    session="runs/student-42.kohakutr",   # 在這精確路徑建 store
)
# session=True   -> 在預設 session 目錄建
# session=False  -> 不持久化，就算 autosession 開
# session=<SessionStore> -> 直接掛現有 store
# session=None (預設) -> 跟引擎（autosession / 圖既有 store / 不存）

# 配方：整張圖一個 terrarium 型 store。
await engine.apply_recipe("@kt-biome/terrariums/swe_team", session="runs/team.kohakutr")
```

`await engine.shutdown()`（或離開 `async with`）關掉引擎建的每個 store，檔案不會卡在 `status: "running"`。

### 恢復

- `await Terrarium.resume(store_or_path, *, pwd=None, llm=None, io="none", ...)`：建新引擎接入存下對話。
- `await engine.adopt_session(store_or_path, *, pwd=None, llm=None, io="none", ...)`：恢復進執行中引擎；回新 `graph_id`。

兩者也收 `workspace_overrides`、`missing_images`，見 [Python API](../reference/python.md#terrarium-引擎)。

恢復把整個團隊建回、每隻用自己工作資料夾、不改你程式目前資料夾。資料夾不見怎麼換看[在命令列恢復](#在命令列恢復)。

檔案存不下 Python 物件。生物模型、工具、外掛是傳物件的（`llm=provider`、`tools=[...]`）重開用設定裡模型、沒那些工具外掛；`NotRestoredWarning` 說少什麼。`resume` 傳 `llm=` 重給全部模型，其他用 `creature.agent.add_tool(...)`、`await creature.agent.add_plugin(...)` 加回。

傳物件模型的生物，設定沒另指模型處都用這物件：自己輪次、壓縮、標題、sub-agent、同台啟動的生物。物件送不到別台；那邊啟動的用那台預設模型，`group_add_node` 結果會說。

Python 建、舊版存的團隊檔可能只有第一隻設定。其他保留對話和最後系統提示詞、用預設模型和工具。

### 讀：`SessionReader`

`SessionReader` 讀 `.kohakutr`。只讀、不改最近使用時間和 `status`：

```python
from kohakuterrarium import SessionReader

with SessionReader("runs/student-42.kohakutr") as r:
    print(r.meta["status"], r.agents)

    for turn in r.turns():               # 目前分支的輪次、重組好
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"[{turn.source}] {turn.user_text!r} -> "
              f"{turn.assistant_text[:60]!r} tools={tools}")

    events = r.events()                  # 原始只增紀錄
    convo = r.conversation()             # 最後快照（訊息 dict）
    chan = r.channel_messages("tasks")   # 一個頻道歷史

    r.index()                            # 先建 FTS 索引，再：
    hits = r.search("score.json", k=5)
```

`turns()` 給現在分支、和畫面一樣，重新產生或編輯前的不在。`search()` 要先建索引（`kt embedding` 或 `reader.index()` 臨時建）。

要寫才用 `SessionStore(path)`。只列或看用 `SessionReader` 或 `SessionStore.open_readonly(path)`：一般開再關會改最近使用時間、順序亂。

## 壓縮

對話快放不下時 KT 把前面寫成摘要。每隻生物可自己設：

```yaml
compact:
  enabled: true
  threshold: 0.8              # context 到視窗 80% 時壓縮
  target: 0.5                 # 壓縮後目標 50%
  keep_recent_turns: 5        # 永遠原樣保留最後 N 輪
  compact_model: openai/gpt-6-luna  # 摘要用便宜模型
```

壓縮在背景跑、生物照常工作、摘要寫好再換（見[歷史與壓縮](../concepts/modules/history-and-compaction.md)）。

生物自己的模型用兩種方式中較便宜的寫摘要，每次 KT 算：

- **在對話裡直接問。** 只在後面加一則。供應商幾乎整個請求從快取讀、價格十分之一或更低，模型看得到每個工具結果全文。
- **從文字寫。** 較舊部分按全價當新請求送，超過 500 字元的工具結果先縮短。對話大多是長工具結果時較便宜；快取過期只能這樣。對話裡得到的不是摘要時也改用這個，兩個請求都算。

用 Claude Haiku 5.5 對 63,000 和 67,000 token 兩段做小型試驗，兩種摘要對後續一樣好用。第一種每次 0.0022 美元；第二種在很多短訊息那段 0.0041、大多是讀長檔那段 0.0015。

也能替所有生物另選便宜模型、它一律讀文字：設定 → **模型** → **壓縮用的模型**，或 ktui 設定頁同項。試過的例子 DeepSeek V4.1 Flash（preset `openrouter/deepseek-v4.1-flash-1214`，不是較貴的 `openrouter/deepseek-v4.1-flash`）：三段長對話小試驗裡靠它摘要繼續和靠 Claude Sonnet 5.6 的一樣順、每次 0.003 到 0.014 美元、一到三分鐘。下次壓縮起生效、跑中生物和 worker 上的也一樣。生物自己的 `compact_model` 優先；寫 `inherit` 是用自己的模型。選定模型失敗時由自己的模型寫、聊天那行寫兩者。它視窗比生物小也行：文字分段摘要。

### 閒置時壓縮

供應商只讓對話在快取一段時間：Claude 五分鐘、KT 要求較久時一小時；GPT-5.6 及之後 30 分鐘，模型 `extra_body` 寫 `prompt_cache_options: {ttl: 12h}` 是 12 小時（寫快取貴一倍，輸入價 2.5 倍而非 1.25 倍）。之後回來的人重付整段。**閒置時壓縮**在到期前約一分鐘、摘要還能從快取讀時把長對話摘要一次。一開始關著：摘要少細節，而且沒人在時花錢。

- **在哪：** 網頁和手機設定 → **模型** → **閒置時壓縮**、ktui 設定頁同項、`kt config compaction set when_idle <tokens|on|off>`，或某生物 `compact:` 下 `when_idle: 150000`（`0` = 這隻從不）。多少 token 起你定；`on` 是 100,000。
- **省多少：** Claude Opus 5.6 200,000 token 對話為例（每百萬 token 輸入 4 美元、寫快取 5、讀快取 0.20、輸出 20）。回到整段 1.00。摘要約 0.30（讀對話占 0.04）；回剩下 50,000 token 0.25，合 0.55。根本沒回來這 0.30 就白花。
- **什麼時候不做：** KT 用知道的價格算兩種。省不到一成、不知價格、有東西在跑或等（一輪、背景工作、問你的問題、中斷的模型服務）、快取消失前就有東西叫醒生物（計時器、排程、暫停或等時間的 Drive、`/persistent` 排的喚醒、Gems），或電腦睡到快取沒了，都不動。每段閒置只做一次。
- **哪些模型可用：** 只限供應商說明快取多久的：Anthropic（API 金鑰）和 OpenRouter 的 Claude，以及用 OpenAI API 金鑰或 OpenRouter 的 GPT-5.6 及之後。Claude Code 也行，要 0.4.10 之後的 `kt-claude-code`：回答說快取多久，訂閱額度內一小時、超出五分鐘。這時省方案用量。Anthropic 沒公布快取 token 怎麼計用量，KT 同樣按公布價比。ChatGPT 登入、Gemini、DeepSeek、Grok 不行；會思考的舊 Claude 也不行，快取遇下則訊息本來就失效。
- **誰寫：** 生物自己的模型、直接在這段問，幾乎全從快取讀。選了**壓縮用的模型**由它寫；它快取沒這段、KT 按全價算。

聊天那行說是在你離開時發生、點開就是摘要。對話保留每則；編輯或重跑較早訊息就回摘要之前，和每次壓縮後一樣。

手動壓縮：

```
/compact
```

終端機輸入框就能用。把很長的對話交人或留到下次前先壓一下很有用。

## 列表和搜尋對話

紀錄資料夾有 `.kt-index.kvault`，網頁清單和 `GET /api/sessions` 用它、不用每次打開所有檔、也用它搜。不用管它：伺服器重啟或伺服器關著時 `kt run` 開新對話它都自己跟上。

`GET /api/sessions` 的查詢參數：

| 參數 | 預設 | 備註 |
|---|---|---|
| `limit` | `20` | 頁面大小，最多 `500` |
| `offset` | `0` | 頁面位移 |
| `search` | `""` | 標題、摘要、路徑、生物和說過的話裡的字；每個詞都要有，打出開頭就夠 |
| `read` | `false` | 搭配 `search`：花大約一秒，讀還沒有搜尋過的對話裡說過的話；回應的 `unread` 是還剩幾個 |
| `after`、`before` | (無) | ISO 時間：最後活動在 `after` 當時或之後、`before` 之前 |
| `creature` | (無) | 只列有這個名字的生物的對話 |
| `gems` | `true` | `false` 會略過 Gems 自己住的對話 |
| `sort` | `last_active` | `last_active` \| `created_at` \| `name` \| `status` \| `relevance` |
| `order` | `desc` | `desc` \| `asc` |
| `status` | (無) | 精確比對 (`running`、`paused`…) |
| `config_type` | (無) | 精確比對 (`agent`、`terrarium`) |
| `node_id` | (無) | 精確比對，依執行該對話的 lab 節點篩選 |
| `project` | (無) | [專案](../reference/http.md#專案-projects)的 id；`none` 是沒有專案的對話 |
| `refresh` | `false` | 列表前先做增量 reconcile，只重讀 `(mtime, size)` 變過的檔案 |
| `full_rescan` | `false` | 強制重讀每個檔案 (手動改過磁碟上的 `.kohakutr` 之後用) |

`sort=relevance` 只在有 `search` 時有意義；用其他排序先收符合搜尋的項目、再按指定欄排。

它怎麼跟上：

- **執行中**：伺服器在用的對話每 20 件事或 5 秒更新一次。
- **啟動時**：看哪些檔變了只重讀那些。第一次全讀。
- **`?refresh=true`**：馬上再看一次，例如剛複製備份進來。`?full_rescan=true` 每檔重讀。

這檔能放心刪、下次重建。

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

建好索引後就能搜講過的話：

```bash
kt embedding "fix the login"            # 標題的一部分
kt search "fix the login" "auth bug"
```

agent 自己能用 `search_history` 工具搜。完整走讀：[歷史搜尋](history-search.md)。

## 停用持久化

有時只想跑一次性的：

```bash
kt run @kt-biome/creatures/swe --no-session
```

這樣不會有 `.kohakutr`。壓縮後前面對話也找不回來。

## 疑難排解

- **聊天裡說檔案損壞。** 不用做什麼：KT 把壞檔改名 `<name>.damaged-<n>` 放旁邊，用還讀得到的全部做出新檔、在上面繼續。
- **恢復時說有歷史圖片無法使用。** 應用程式和終端機打開對話前檢查本機 `file://` 參照和對話產出物參照。放回檔案重試就保住圖；回報的參照都能安全替換時也能確認換文字註記。Lab worker 查自己的檔案系統。終端腳本能選 `--missing-images=ignore|warn|error`；Python 同樣 `missing_images=` 傳給 `Terrarium.resume`、`adopt_session`、`Studio.resume`。Python 預設 `warn`：歷史不變，下次模型請求需要那圖仍可能失敗。`ignore` 略過；`error` 接入前丟 `MissingResumeImagesError`（帶 `report`：數量和每個參照）。`inspect_resume_images(path)` 不啟動 agent 也回這報告。兩者在 `kohakuterrarium.session.resume.images`。
- **恢復後圖片不見。** 在閒置、有持久化對話的生物上跑 `/repair-images`，再 `/repair-images --apply <confirmation>`（或網頁確認）。只換可識別、已完成較早輪次裡缺的原圖或產出物。context 或檔案有變要重新預覽。修復存目前分支 context；記錄的事件和其他分支完整。中斷、未完、認不出輪次的圖請放回或重附、不要自動換。
- **壓縮跑不完 / OOM。** 摘要由生物自己的重模型寫。設定 → **模型**選便宜的**壓縮用的模型**。
- **改了生物設定、恢復的對話看不到。** 對話沿用開始時設定。要用改過的開新對話。
- **`kt resume` 找不到剛看到的對話。** KT 在 `~/.kohakuterrarium/sessions/` 用標題或檔名找。檔搬走傳完整路徑。
- **複製對話後圖不見。** 旁邊 `<session>.artifacts/` 也要一起複製。
- **`.kohakutr` 很大。** 事件只往後加、越長越大。壓縮只縮小送模型的部分，檔裡還是全部。舊的備份後刪，或把工作分幾段。
- **恢復後少了 sub-agent 輸出。** sub-agent 開始時、工作中最多每 15 秒、結束時存檔。KT 期間被強制結束就留最後一次存前做完的部分。

## 延伸閱讀

- [歷史搜尋](history-search.md)：怎麼搜講過的話。
- [設定檔](configuration.md)：壓縮和對話設定。
- [從 Python 使用](programmatic-usage.md)：在程式裡用 agent 和引擎。
- [Python API](../reference/python.md#對話)：`SessionReader`、`SessionStore`。
- [概念：歷史與壓縮](../concepts/modules/history-and-compaction.md)：壓縮怎麼運作。
