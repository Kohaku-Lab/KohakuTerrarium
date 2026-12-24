---
title: 工作階段與恢復
summary: 生物為什麼停了、對話存在哪裡、怎麼繼續舊的工作階段、編輯和分支、搬到別處，以及太長時的壓縮。
tags:
  - guides
  - session
  - persistence
---

# 工作階段

這一頁說明對話怎麼存、怎麼繼續，以及怎麼備份。

一個工作階段存成一個 `.kohakutr` 檔案，裡面有對話、發生過的事、子代理的對話、頻道裡的話、記憶、背景工作的紀錄、可以恢復的觸發器和設定。恢復時，KT 照這些紀錄把生物重新建起來。它不是把整個程式凍結起來，生物在外面做過的事（例如改過的檔案）也不會還原。

概念入門：[歷史與壓縮](../concepts/modules/history-and-compaction.md)、[工作階段與環境](../concepts/modules/session-and-environment.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列 |
|---|---|---|---|
| 繼續舊的工作階段 | **歷史** → 那個工作階段 → **恢復** | `/resume`，或啟動畫面（`kt-ui`） | `kt resume`、`kt resume --last` |
| 用說過的話找工作階段 | **歷史**：在搜尋打一個字詞，或選月份、生物、專案；也可以用 Ctrl+K | | |
| 在一個工作階段裡搜尋 | **歷史** → **檢視** → **搜尋** | | `kt search <session> <文字>` |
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

`.kohakutr` 是一個 SQLite 資料庫。主要的表：

| 表 | 用途 |
|---|---|
| `meta` | 工作階段本身的資料、設定、團隊的結構 |
| `state` | 各 agent 的記憶筆記、輪次計數、累積 Token 用量、可恢復的觸發器 |
| `events` | 發生過的每一件事，只會往後加：每一段文字、工具呼叫、觸發、Token 用量 |
| `channels` | 每條頻道裡說過的話 |
| `subagents` | 子代理的對話 |
| `jobs` | 工具和子代理的工作紀錄 |
| `messages` | 對話的內容，切成小段，分支之間共用，所以恢復很快 |
| `conversation` | 每個 agent 最新儲存的對話由哪些訊息組成 |
| `event_paths` | 每個事件所在的分支 |
| `turn_rollup` | 每一輪的 Token 與花費 |
| `history_blocks`, `history_vectors` | 給 `kt search` 用的關鍵字索引和向量索引（向量由 `kt embedding` 建立） |

圖片和影片等檔案放在旁邊的 `<session>.artifacts/` 資料夾。要備份或搬走時，兩個要一起帶走。

### 損壞的工作階段檔

檔案損壞的工作階段會連同名稱留在每一份清單裡，並說明檔案已損壞。如果還有內容讀得到，恢復它時會救回那些內容，損壞的檔案保留在新檔案旁邊；如果什麼都讀不到，就無法開啟。兩種都可以在**歷史**裡原樣下載（**下載檔案**）和刪除。最新的變更如果還在旁邊的 `-wal` 檔裡，下載的就是包含兩者的 zip 檔；兩個檔案要放在一起。KohakuTerrarium 不會自行刪除損壞的工作階段。

### 這台電腦說不的時候

磁碟滿了、檔案被防毒軟體或 OneDrive 之類的同步程式佔用、資料夾是唯讀的、磁碟機不在：KT 會在網頁、ktui 和終端機說出是哪個檔案、為什麼。

- **工作階段進行中**：對話裡會有一行說它無法儲存。KT 把內容留在記憶體，自己重試，全部寫進檔案後就拿掉那一行。在那之前關閉工作階段或 KT，會遺失最近的訊息。
- **設定**：舊檔案保持原樣。檔案能寫入之後再儲存一次。
- **新的工作階段**：檔案建立不了就不會開始。讓資料夾可以寫入，或用 `KT_SESSION_DIR` 換一個。
- **工作資料夾不見了**：回答之前，對話裡會有一行說明。生物會繼續，但它的指令會失敗，直到資料夾回來或你換一個。
- **電腦睡眠過**：醒來後這一輪會繼續。如果某個指令的時限在睡眠中用完，生物會知道電腦睡眠過。
- **`kt run --task`** 會把這些訊息印在 stderr，不混進回答。

### 舊格式的工作階段

開啟舊格式的工作階段並繼續時，會在旁邊寫出新檔 `<name>.kohakutr-v4`，並在新檔上繼續。舊檔保持原樣，所以兩份檔案會多佔硬碟空間。很長的工作階段要花幾秒轉換，只有這一次。在「歷史」裡檢視舊工作階段、在裡面搜尋、從它分支，都不會改動它的檔案。已儲存工作階段的搜尋索引是工作階段旁邊 `.kt-search` 裡單獨的檔案，隨時可以刪除。KohakuTerrarium 2.x 會在舊檔上繼續，舊檔裡是轉換前的工作階段；在那裡寫下的內容，等新版開啟或列出這個工作階段時，會成為另一個工作階段。2.2 會拒絕旁邊還有 `.kohakutr.v3` 檔的工作階段，請先把那個檔案移走。用新版建立的工作階段只能用新版開啟。

「設定 > 檔案」會列出這些舊檔和它們佔用的空間，並可以在那裡刪除。刪除後 2.x 就無法再開啟這些工作階段，工作階段損壞時 KohakuTerrarium 也無法再用舊檔修復。舊檔後來又被寫入過的工作階段不在清單裡。

有些舊版寫出的檔案，內容已經是新格式，只是沒有標明。轉換時會原樣保留，不會再轉一次。

如果一個檔案裡新舊兩種內容混在一起，或有重複、無效的事件 ID，KT 會在建立新檔案之前就拒絕轉換，原來的檔案不動。它不會猜，也不會自己去修以前轉換過的檔案。

<a id="壓縮後的編輯與重新產生"></a>

### 壓縮之後還能編輯嗎

可以。壓縮只改變之後送給模型的內容，發生過的事都還在檔案裡。編輯或重新產生時，KT 從那一則訊息開一個新的分支；壓縮時寫的摘要，只有沒受這次修改影響的才會再用。舊的分支都還在，可以切回去。KT 找不到你指的那一則時，會說明原因，不會改動對話。

<a id="多模態編輯重新產生與分支"></a>

### 有圖片的訊息、編輯和分支

編輯或重新產生時，原來的文字、圖片和檔案都會帶著。重新產生用同樣的內容；編輯則用你改過的內容開一個新的分支。在網頁上只改文字時，附件會留著；拿掉或換掉附件，只影響新的分支。

回答和工具結果也照原樣保存。切換分支或恢復時，不會再執行一次工具。每次產生的圖片都是不同的檔案，所以新的分支不會蓋掉舊的圖片。

直接貼進來的圖片和檔案，存的是當時的內容，之後改了工作資料夾裡的檔案也不會變。用路徑指到的檔案（`file://`）則相反，每次送給模型時才讀，讀到的是現在的內容。存下來不表示每個模型都看得懂那種檔案。

產生的圖片、影片和工具輸出放在工作階段旁邊的 `<session>.artifacts/`，分別在 `generated_images/`、`generated_videos/` 和 `tool_outputs/`。用 `--session`、`session=` 或 `Terrarium(session_dir=...)` 指定了別的地方時，它們也跟著放在那裡，不受 `KT_SESSION_DIR` 影響。送給模型時才讀這些檔案，這一次用不到的圖片不見了也沒有關係。

生物用 `read` 看圖片時，會把當時看到的圖存下來。之後圖片刪掉或改掉，先前的結果不會變；再讀一次才會看到新的。

有這些限制：

- 訊息裡有文字、圖片、檔案以外的東西時，網頁上不能直接編輯。
- 訊息裡有好幾段分開的文字時，可以重新執行，但不能合成一格來編輯。
- 生物正在忙、正在壓縮，或背景工作還沒做完時，不能切換分支、編輯、重新產生或倒回。平常寫給它的話會排隊等著。
- `/branch <turn> <branch_id>` 和 `/branch latest` 也算切換分支。選的分支會記住：下一句話接在那裡，下次打開也是那裡。用 `/clear` 清掉的內容不會回來。
- 恢復的是對話，不是檔案和程式。請連同旁邊的資料夾一起備份。需要的圖片不見了時會直接說出來，不會悄悄略過；網路上的圖片則不保證還在。
- 換成別家的模型時，圖片能不能繼續看，要看那個模型。

<a id="穩定多模態歷程與壓縮checkpoint"></a>

### 圖片和壓縮

編輯壓縮之後的部分時，摘要可以繼續用。編輯已經被寫進摘要的部分時，KT 會用原來的對話重新準備內容，不用那份摘要。回到舊的分支時，用的是那個分支自己的內容和圖片。這些都不會重新執行工具，也不會重新寫摘要。

寫摘要的模型只看文字，不看圖片。已經寫進摘要的圖片之後不會再送給模型，但仍然留在檔案裡，看得到。

太長的工具輸出，送給模型時可能只剩一部分；從原來的對話重新準備時，可能又看得到全部，這是正常的。這一次不需要的圖片不見了不會影響你繼續聊；需要的不見了則會直接說出來。

<a id="從乾淨的文字-checkpoint-直接繼續"></a>

### 最快的恢復

只有一隻生物、全是文字、正常結束並關好的工作階段，恢復時可以直接接著最後的對話，不必重讀歷史。工具不會再執行。

其他的都走一般的恢復，例如壓縮過、有圖片、有外掛、有觸發器、用到 MCP 伺服器、是一個團隊，或由較舊的版本寫的。結果一樣，只是慢一點。

能不能走這條路，由 KT 在關閉時寫下的一小筆紀錄決定。之後只要有新的內容、改過歷史，或打開來寫過，這筆紀錄就不再使用，下一次走一般的恢復。只檢視不會影響它。

這條路不讀歷史的**內容**，但打開檔案本身仍可能要花時間，也不會讓歷史顯示得更快。新舊版本輪流寫同一個檔案時，不保證能用。

## 工作階段存在哪

```
~/.kohakuterrarium/sessions/<name>.kohakutr
```

`<name>` 由 KT 產生，例如 `graph_1a2b3c4d5e6f_7a8b9c0d`，不代表內容：要找工作階段就用標題。`kt run` 與 `kt resume` 結束時會印出這個名稱。`KT_SESSION_DIR` 會統一調整 CLI、Studio 與 web API 的根目錄；單次執行明確指定的 `--session <path>` 優先。產生的媒體存放在所屬執行的工作階段檔旁，包含自訂 `session=` 路徑或 `Terrarium(session_dir=...)` 指定的目錄；兩者不同時，不會改存到全域 `KT_SESSION_DIR` 下。目錄名稱固定為：供應商產生圖片使用 `generated_images/`，影片使用 `generated_videos/`，一般工具的二進位輸出仍使用 `tool_outputs/`。刪除工作階段不會刪除其產物，除非你選擇刪除：確認框裡有一個針對圖片、影片與其他檔案的選項，預設不勾選，並顯示數量與大小。即使勾選，如果另一個已儲存的工作階段可能還要顯示它們（分叉、合併或拆分出的工作階段，或同一團隊的工作階段），產物仍會保留。工作階段的珍珠會隨工作階段一起刪除；分叉保有自己的珍珠。留在執行 KT 的電腦上的檔案，連同大小列在「設定 → **檔案**」，可以在那裡刪除：單一工作階段的檔案直接刪除，全部刪除前會先詢問。使用 `--no-session` 可停用工作階段持久化。

什麼都沒發生的 `kt run` 不會留下工作階段檔。只要有過一輪、頻道裡有訊息、有 Drive、取了名稱、改動過圖，或還有訊息在等待，檔案就會保留。用 `--session <path>` 指定的檔案一律保留，無法讀取的檔案也是。

已送出但還沒進入任何輪次的訊息，在恢復工作階段後會標示為**未傳送**，停在輸入框上方。網頁與 ktui 可以在那裡傳送或收回它；`--mode cli` 與 `--mode tui` 會在開始時用一行說明：`/unsent` 列出這些訊息，`/unsent send` 傳送，`/unsent drop` 捨棄。

<a id="執行期儲存邊界"></a>

### 執行中不要動它的檔案

KT 執行時，請不要刪除、改名或移動放工作階段的資料夾和它的上層，用網頁的檔案管理、編輯器或指令都一樣。KT 不會阻止你，但結果無法保證。

也不要直接修改或刪除 `.kohakutr` 和旁邊的 `-wal`、`-shm`。要刪除、分支或轉換，請用 KT 的功能。其他檔案隨你改。

下面說的讀取方式，只照顧同一台電腦、同一個程式裡的情況，管不到其他程式。

<a id="從原始碼-checkout-檢查離線工作階段"></a>

### 用腳本檢查一個沒有在執行的工作階段

在原始碼的資料夾裡執行：

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

這個腳本只讀，不改變工作階段的狀態和最近使用的時間，結束或中斷時都會關好檔案。KT 正在用那個檔案時，它會等或拒絕打開。

SQLite 打開檔案時本身仍可能動到一些位元組，所以請只對沒有在執行的工作階段使用，不要和另一個正在寫它的程式一起用。

摘要只數筆數，不讀內容；要看詳細資料或搜尋時才讀。很舊的檔案沒有存下筆數，打開時會慢一點。

<a id="已儲存-conversation-的統計按需載入"></a>

### 檢視對話時不計算統計

在檢視器打開**對話**時，只載入對話，不計算統計。`viewer_agents` 只列出這一個檔案裡的 agent；`targets` 是可以打開的對話和頻道。

切到追蹤、概覽或花費時才計算，同一次重新整理只算一次。看執行中工作階段的檢查器時，統計會一直更新。

## 存了什麼

每一輪 KohakuTerrarium 會記下：

- **對話**：完整的訊息，包括工具呼叫、圖片和檔案。分段存放，分支之間共用。
- **發生過的事**：每段文字、每次工具呼叫、子代理的輸出、觸發、頻道訊息、壓縮、中斷和錯誤。要查當時發生什麼，以這裡為準。
- **子代理的對話**：事後可以看它做了什麼。
- **記憶和頻道裡的話**。
- **工作紀錄**：執行很久的工具和子代理的輸出。
- **可以恢復的觸發器**：類別上寫了 `resumable: True` 的，恢復時會再裝上。
- **設定**：當時用的完整設定。之後改了檔案，舊的工作階段還是照原來的恢復。
- **檔案**：產生的圖片等，在旁邊的 `<session>.artifacts/`。

## 恢復

<a id="web-恢復預檢的-metadata-讀取"></a>

### 網頁恢復之前的檢查

`POST /api/sessions/{name}/resume/preflight` 先看看能不能恢復，只讀不寫，讀完馬上放開檔案，不需要任何設定。

它會盡量快，但出錯時一定會說：

- 檔案正被使用時，改成先複製一份再讀，可能要等一下。
- 開始讀之後出錯，會直接回報，不會再用複製的方式重試：HTTP 500，`detail.code = session_metadata_read_failed`。
- 不確定檔案是否已經放開時，同一個程式裡對它的使用會一直被擋下：HTTP 503，`detail.code = session_metadata_resource_unavailable`。這時重試沒有用，請停止相關的工作，正常關閉再重新啟動 KT。
- 檔案已經放開之後才出的錯，不會影響這個檔案。

這只用在這台電腦上的檢查，不包括其他機器、檢視歷史和真正的恢復。[執行中不要動它的檔案](#執行中不要動它的檔案)在這裡同樣適用。

<a id="cli-恢復"></a>

### 在命令列恢復

```bash
kt resume --last            # 最近的工作階段
kt resume                   # 最近 10 個；按 Enter 選最新的
kt resume 購物清單         # 用標題，或標題的一部分
kt resume graph_1a2b        # 用檔名，或檔名的一部分
kt resume ~/backup/run.kohakutr
```

[worker](laboratory.md) 上的工作階段會透過這台電腦上執行中的 KT 在那個 worker 上繼續；清單會寫出它的機器。加上 `--here` 就在這台電腦上繼續。

所有生物、頻道和接線會一起回來。沒有寫 `--mode` 時，在 ktui 裡打開。

可以用的選項和 `kt run` 一樣：`--mode`（`cli`、`plain`、`tui`、`ktui`）、`--llm`、`--log-level`、`--log-stderr`。`--pwd <dir>` 改在另一個資料夾工作；原來的資料夾不見又沒有 `--pwd` 時，`kt resume` 會詢問。`--missing-images` 決定怎麼處理[不見的圖片](#疑難排解)。

兩個工作階段合併之後，恢復舊的那一個，會打開合併後的工作階段和最新的對話。它已經在執行時，直接給你那一個，請求裡寫的別的資料夾或模型不會有作用，要改請在它裡面改。檢視歷史和建立分支時，用的還是你選的那個檔案。找不到合併後的檔案，或不確定是哪一個時，會停下並說明，這時請自己選現在的工作階段。備份合併過的工作階段時，後來的檔案也要一起留著。

程式化恢復是同一套 (見[從 Python 操作工作階段](#從-python-操作工作階段))：

```python
from kohakuterrarium import Terrarium

# 從已儲存的工作階段開一個新引擎...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...或接進一個已經在跑其他圖的引擎。
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

兩種都可以給路徑或 `SessionStore`。`llm=` 可以不寫；寫了就用這個模型，蓋過先前用 `/model` 選的。一個團隊裡每隻生物各記著自己的工作資料夾，恢復之前會先檢查都還在不在。有不在的，要給新的資料夾、改成只檢視，或取消；KT 不會自己換成別的資料夾。

`workspace_overrides={"creature-id": "/new/path"}` 只換掉寫出來的生物。好幾隻共用同一個不見的資料夾時，用檢查回傳的 `gap_id` 可以一次換掉。`pwd=` 則讓全部的生物都用同一個資料夾，不能和 `workspace_overrides` 一起用。

換過的資料夾會存下來，之後都用新的。如果存的時候失敗，會改回原來的；連改回來都沒有完全成功時，會記成 `partial_dirty`，在修好之前不能再恢復。在其他機器上的生物，由那台機器檢查資料夾，而且全部檢查完才開始。不同機器上有同樣的生物 ID 時，可以加上成員的工作階段 ID 來區分。

檔案在、卻不能恢復時（不認得的類型、少了設定的路徑、資料夾沒有解決），會丟出說明原因的例外。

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

<a id="web-ui-中的開放工作階段"></a>

## 網頁左側的「執行中」

左側的**執行中**只列出正在執行的工作階段。每個工作階段是這三種之一：

- **執行中：**出現在左側。
- **休眠：**沒有在執行，也沒有結束。在**歷史**裡可以打開。
- **已結束：**你按了結束。在**歷史**裡還能檢視。

關掉聊天或檢查器的分頁，只是不看了，工作階段會繼續。生物停了或斷線之後，下次更新清單時會消失。**歷史**裡的**檢視**只是看，**恢復**才會重新啟動。

每個工作階段有一個不變的 `conversation_id`，重新啟動、恢復、移動或改檔名都不會多出一筆。`GET /api/sessions/open` 用它把執行中的和存下的合在一起，執行中的在前；網頁只顯示 `is_live: true` 的。有帳號時，每個人只看得到自己的。

一般的停止會變成休眠，按**結束**才算結束，都記在檔案裡，其他機器上的也一樣。很舊的工作階段沒有這個紀錄，但在歷史裡還是找得到。

兩個瀏覽器同時恢復同一個工作階段時，只會恢復一次；其中一個取消了，不影響另一個。跨好幾台機器的團隊要全部成功才算恢復：有一個失敗，就把其他的停下、還原，並告訴你原因，不會留下半個團隊。

<a id="在-studio-中找到已儲存的工作階段"></a>

## 在網頁上找工作階段

**歷史**裡先寫生態瓶或主要生物的名稱，下面是標題。

清單裡顯示的是你最後說的那句話，不是 AI 寫的摘要。

在那個頁面可以搜尋、選擇專案、月份或生物，並依最近使用、最新建立排序，搜尋時還能依**最符合**排序。搜尋涵蓋所有已儲存的工作階段，不只是畫面上的：標題、摘要、資料夾、生物，以及你和生物說過的話。工具傳回的內容，用工作階段裡面的搜尋來找。因為說過的話而找到的列會顯示那個地方，**檢視** 會直接打開到那裡。更新後的第一次搜尋會把所有工作階段說過的話讀一遍：頁面先顯示已找到的，並說明還剩幾個。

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
- 同名的專案旁邊會顯示上層資料夾，例如 **src** 旁邊是 *shop* 或 *blog*。
- **忘記**只刪除已存記錄。工作階段保留；仍有工作階段的資料夾會再次以發現的專案出現。
- **順序：**釘選的在前，接著是最近用過的。把專案拖到你要的位置；之後新的專案會排在最前面。
  專案裡的工作階段也可以這樣拖。
- **把工作階段移到另一個專案：**拖過去就好，它的生物從此在那個資料夾工作。執行中的會等這一輪
  結束才移動。其他機器上的、有[外部生物](external-creatures.md)的、生物在不同資料夾的，以及
  沙箱鎖住資料夾的工作階段不能移動。
- 沒有資料夾的工作階段（較舊的工作階段、各生物使用不同資料夾的生態瓶）列為**未分類**。

其他機器上的資料夾，就算路徑一樣，也是另一個專案。用 API 的話，見 [HTTP API：專案](../reference/http.md#專案-projects)。

## HTTP 歷史分頁

歷史端點每次回傳一頁，`limit` 預設與上限都是 400 筆記錄。請把 `history_page` 和記錄一起保存；一次回應不是完整的日誌。頁面不含 `plugin_hook_timing` 記錄，追蹤檢視器用的 `GET /api/sessions/{session_name}/events` 會回傳它們。一筆記錄彙總一整輪的呼叫：`hooks` 依外掛與 hook 列出 `count`、`total_ms` 和 `longest_ms`；被攔下的呼叫單獨成一筆。

- 執行中的生物：`GET /api/sessions/{session_id}/creatures/{creature_id}/history`。
- 已儲存的目標：`GET /api/sessions/{session_name}/history/{target}`。
- `stream=events`（預設）在 `events` 回傳實際的事件列；`stream=snapshot` 在 `messages` 回傳對話訊息列。頻道回傳 `stream=channel`，記錄放在 `messages`。

已儲存工作階段的 metadata 與可用目標清單來自 `GET /api/sessions/{session_name}/history`；目標頁不含舊式的 `meta` 欄位。

第一次不帶游標。要讀較舊的記錄，把最舊那一頁的 `before` 送回；要追上新的記錄，把最新那一頁的 `after` 送回。接續時附上回傳的 `history_id` 與 `stream`。游標是不透明的，必須做 URL 編碼，不要解析，也不要換成數字的事件 ID。不要同時送 `before` 與 `after`。各方向在 `has_older` 或 `has_newer` 為 true 時繼續。`reset_required` 為 true 時，丟掉那個 stream 已快取的範圍，不帶游標與 history ID 重新開始。

`paged=false` 與不是正數的 limit（包括 `limit=0`）回傳 HTTP 400。執行中的端點也拒絕 `since_event_id`；請用不透明的 `after` 游標。只有快照的工作階段，即使第一頁要求的是事件，也可能回傳 `stream=snapshot`；請一律檢查回應的 stream。

每個事件都在 `parent_branch_path` 寫出先前每一輪的分支，所以在長的工作階段裡，路徑比事件還大。`shared_paths=true` 時，一頁把每條路徑只在 `history_page.branch_paths` 送一次，事件用 `parent_branch_path_ref` 以位置指出自己的路徑。一個條目是 `[kept, added]`：前一個條目的前 `kept` 對，接著 `added`。頁面因位元組上限而結束時，這樣也能放進更多事件。

重新整理同一段歷史的最新處時，保留先前載入的頁面。只讀到一部分時，算出的權杖總數也只是一部分。很大的記錄可能是帶有 `_history_truncated` 與 `_history_detail` 的預覽；向執行中生物端點的 `history/detail`，或已儲存歷史端點的 `{target}/detail`，送出 `stream`、`history_id` 與 `ref=_history_detail`，就能展開一筆。要離線檢視全部，用下面的 `SessionReader`。

<a id="中斷與恢復的工作流"></a>

## 中途離開，之後再繼續

```bash
kt-ui @kt-biome/creatures/swe
# 工作中... 輸入 /exit，或在沒有東西執行時按兩次 Ctrl+C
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

讓引擎幫你存就好，只要一個參數：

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

恢復會把整個團隊建回來，每隻生物用自己的工作資料夾，不會改變你的程式的目前資料夾。資料夾不見時怎麼換，見[在命令列恢復](#在命令列恢復)。

檔案存不下 Python 物件。如果生物的模型、工具或外掛是以物件傳入的（`llm=provider`、`tools=[...]`），重新開啟後會用它設定裡的模型，也沒有那些工具和外掛；`NotRestoredWarning` 會說明少了什麼。在 `resume` 傳入 `llm=` 可以重新給所有生物一個模型，其他的用 `creature.agent.add_tool(...)` 和 `await creature.agent.add_plugin(...)` 加回來。

以物件傳入模型的生物，凡是設定裡沒有另外指定模型的地方都用這個物件：它自己的輪次、壓縮、工作階段標題、子代理，以及它在同一台機器上啟動的生物。物件沒辦法送到另一台機器；在那裡啟動的生物會用那台機器的預設模型，`group_add_node` 的結果會說明這一點。

用 Python 建立、由較早版本儲存的團隊，檔案裡可能只有第一隻生物的設定。其他生物會保留對話和最後的系統提示詞，並使用預設的模型和工具。

### 讀取：`SessionReader`

`SessionReader` 用來讀 `.kohakutr` 檔案。它只讀，不會改變最近使用的時間和 `status`：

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

`turns()` 給你現在這個分支，和畫面上看到的一樣，重新產生或編輯之前的不在裡面。`search()` 要先建好索引才有結果（`kt embedding`，或 `reader.index()` 臨時建一個）。

要寫入時才用 `SessionStore(path)`。只是列出或檢視，請用 `SessionReader` 或 `SessionStore.open_readonly(path)`：一般的打開再關閉會改變最近使用的時間，順序就亂了。

## 壓縮

對話快要放不下時，KT 會把前面的部分寫成摘要。每隻生物可以自己設定：

```yaml
compact:
  enabled: true
  threshold: 0.8              # 上下文到視窗的 80% 時壓縮
  target: 0.5                 # 壓縮後目標 50%
  keep_recent_turns: 5        # 永遠原樣保留最後 N 個輪次
  compact_model: openai/gpt-6-luna  # 摘要這一步用便宜的模型
```

壓縮在背景進行，生物照常工作，摘要寫好了再換過去（見[歷史與壓縮](../concepts/modules/history-and-compaction.md)）。

寫摘要要付那個模型的完整輸入價格，所以可以為所有生物另選一個便宜的模型：設定 → **模型** → **壓縮用的模型**，或 ktui 的設定頁上的同一項。試過的例子是 DeepSeek V4.1 Flash (preset `openrouter/deepseek-v4.1-flash-1214`，不是較貴的 `openrouter/deepseek-v4.1-flash`)：在三段長對話的小規模試驗裡，靠它的摘要繼續工作，和靠 Claude Sonnet 5.6 的摘要一樣順利，每次花 0.003 到 0.014 美元、一到三分鐘。從下一次壓縮起生效，執行中的生物與 worker 機器上的也一樣。生物自己的 `compact_model` 優先；在那裡寫 `inherit` 表示用生物自己的模型。選定的模型失敗時，由生物自己的模型撰寫摘要，聊天裡那一行會寫出兩者。它的視窗比生物的小也沒關係：文字會分段摘要。

手動壓縮：

```
/compact
```

在終端機的輸入框裡就能用。要把很長的對話交給別人，或留到下次之前，先壓縮一下很有用。

## 列表與搜尋工作階段

工作階段資料夾裡有一個 `.kt-index.kvault`，網頁的清單和 `GET /api/sessions` 用它，才不必每次都打開所有檔案，也用它來搜尋。你不需要管它：伺服器重新啟動，或在伺服器關著時用 `kt run` 開了新的工作階段，它都會自己跟上。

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

它怎麼跟上：

- **執行中**：伺服器正在用的工作階段，每 20 件事或每 5 秒更新一次。
- **啟動時**：看看哪些檔案變了，只重讀那些。第一次會全部讀過。
- **`?refresh=true`**：馬上再看一次，例如剛把備份複製進來。`?full_rescan=true` 則每個檔案都重讀。

這個檔案可以放心刪掉，下次會重新建立。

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

建好索引之後，就能搜尋說過的話：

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

這樣不會有 `.kohakutr` 檔案。壓縮之後，前面的對話也就找不回來了。

## 疑難排解

- **聊天裡說檔案損壞了。** 不必做什麼：KT 把損壞的檔案改名為 `<name>.damaged-<n>` 放在一旁，並用還能讀取的全部內容做出新檔，在上面繼續。
- **恢復時說有歷史圖片無法使用。** 應用程式與終端在打開對話前檢查本機 `file://` 參照與工作階段產物參照。放回檔案後重試就能保留圖片；所有回報的參照都能安全替換時，也可以確認換成文字註記。Lab worker 檢查自己的檔案系統。終端腳本可以選 `--missing-images=ignore|warn|error`；Python 呼叫端可以把同樣的 `missing_images=` 傳給 `Terrarium.resume`、`adopt_session` 或 `Studio.resume`。Python 預設是 `warn`：歷史不變，下一次模型請求若需要那張圖仍可能失敗。`ignore` 略過檢查；`error` 在接入工作階段前丟出 `MissingResumeImagesError`，例外帶有 `report`，含數量與每一個參照。`inspect_resume_images(path)` 不啟動 agent 也能回傳這份報告。兩者都在 `kohakuterrarium.session.resume.images`。
- **恢復之後有圖片不見了。** 在一隻閒置、有持久化工作階段的生物上執行 `/repair-images`，再用 `/repair-images --apply <confirmation>`（或網頁上的確認）確認預覽。它只替換可識別、已完成的較早輪次裡缺少的原圖或工作階段產物。上下文或檔案有變動時需要重新預覽。修復會儲存目前分支的上下文；記錄的事件與其他分支保持完整。被中斷、未完成或無法識別的輪次裡的圖片，請放回或重新附上，不要自動替換。
- **壓縮跑不完 / OOM。** 摘要由生物自己的重模型撰寫。在設定 → **模型**選一個便宜的**壓縮用的模型**。
- **改了生物的設定，恢復的工作階段卻看不到。** 工作階段沿用開始時的設定。要用改過的設定，請開新的工作階段。
- **`kt resume` 找不到我剛剛還看到的工作階段。** KT 在 `~/.kohakuterrarium/sessions/` 裡用標題或檔名找工作階段。檔案搬走的話，傳完整路徑。
- **複製工作階段後圖片不見了。** 旁邊的 `<session>.artifacts/` 資料夾也要一起複製。
- **`.kohakutr` 檔案很大。** 發生過的事只會往後加，對話越長檔案越大。壓縮只縮小送給模型的部分，檔案裡還是全部。舊的可以備份後刪掉，或把工作分成好幾個工作階段。
- **恢復後少了子代理的輸出。** 子代理做完時才存。它還沒做完就被中斷時，只有上一次存下的內容。

## 另見

- [歷史搜尋](history-search.md)：怎麼搜尋說過的話。
- [設定檔](configuration.md)：壓縮和工作階段的設定。
- [從 Python 使用](programmatic-usage.md)：在程式裡使用 agent 和引擎。
- [Python API](../reference/python.md#工作階段)：`SessionReader`、`SessionStore`。
- [概念：歷史與壓縮](../concepts/modules/history-and-compaction.md)：壓縮怎麼運作。
