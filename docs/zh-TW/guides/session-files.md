---
title: 給程式用的對話紀錄檔
summary: `.kohakutr` 檔案裡有什麼、恢復時怎麼讀、用 Python 的 `SessionReader` 操作對話，以及 HTTP 的歷史分頁。
tags:
  - guides
  - session
  - python
  - http
---

# 給程式用的對話紀錄檔

給想用程式處理對話、管理伺服器，或想知道檔案裡有什麼的人。平常怎麼用對話，請看[對話](sessions.md)。

## `.kohakutr` 檔案

`.kohakutr` 是一個 SQLite 資料庫，主要的資料表如下：

| 表 | 用途 |
|---|---|
| `meta` | 對話本身的資料、設定、團隊結構 |
| `state` | 每個 agent 的記憶筆記、輪次計數、累積的 token 用量、可以恢復的觸發器 |
| `events` | 發生過的每一件事，只會往後新增：每段文字、每次工具呼叫、觸發、token 用量 |
| `channels` | 每條頻道裡說過的話 |
| `subagents` | sub-agent 的對話 |
| `jobs` | 工具和 sub-agent 的工作紀錄 |
| `messages` | 模型看到的對話，每次改變記一筆，分支之間共用 |
| `conversation` | 舊格式的紀錄把對話存在這裡 |
| `event_paths` | 每個事件屬於哪一條分支 |
| `turn_rollup` | 每一輪的 token 用量和花費 |

圖片、影片這類檔案放在紀錄檔旁邊的 `<session>.artifacts/` 資料夾。備份或搬移的時候要一起帶走。

## 存了什麼

每一輪，KohakuTerrarium 會記下：

- **對話**：完整的訊息（包含工具呼叫、圖片和檔案）。每則訊息只存一次，分支之間共用。
- **發生的事**：每段文字、每次工具呼叫、sub-agent 的輸出、觸發、頻道訊息、壓縮、中斷和錯誤。要查當時發生了什麼，以這裡為準。
- **sub-agent 的對話**：事後可以看它做了什麼。
- **記憶和頻道裡說過的話**。
- **工作紀錄**：跑很久的工具和 sub-agent 的輸出。
- **可以恢復的觸發器**：類別裡寫了 `resumable: True` 的觸發器，恢復時會重新裝上。
- **設定**：當時的完整設定。之後就算改了設定檔，舊對話還是照原本的設定恢復。
- **檔案**：產生的圖片等，放在 `<session>.artifacts/`。

## 最快的恢復

恢復時只讀每段對話最後的樣子，和在那之後的一點紀錄，所以很長的對話也開得很快。工具不會再執行。

有些情況要讀完整段歷史，會慢一點，結果一樣：舊版 KT 留下的對話、有一筆資料壞掉，或被強制結束時正做到另一條分支上的輪次。

## 恢復後的 id

生物的 id 在一個引擎裡是唯一的，名稱則不必。用同一份配方啟動兩個團隊時，兩邊都有叫 `coder` 的生物，它們的 id 分別是 `coder` 和 `coder_2`。恢復的生物依照下面的順序拿 id：

1. 存檔時的 id，只要目前沒有正在跑的生物占用它；
2. 否則拿它以前執行時用過、現在空著的 id；
3. 否則按名稱編一個新的 id（例如 `coder_3`）。

對話是用目前的 id 存檔的，所以關閉之後再恢復還是同一個 id，即使不帶編號的那個 id 已經空出來了。Drive、輸出接線、父子關係和頻道連線都會跟著換到新 id，歷史紀錄也仍然記在它名下。

在它自己的對話裡，用名稱或以前的 id 仍然找得到它。出了這段對話，id 只代表現在正在使用它的那一隻。圖的 id 也是同樣的道理：沒人用就保留原本的，被占走了就換一個，所以分叉或副本可以和來源同時打開。

兩段對話合併過之後，恢復舊的那一段會打開合併後的、最新的那段對話。如果它已經在跑，會直接給你那一個，指令裡另外指定的資料夾或模型不會有作用，要改請在對話裡改。檢視歷史和開分支時，用的仍然是你選的那個檔案。如果找不到合併後的檔案，或無法確定是哪一個，KT 會停下來說明，請你自己選出現在的那段對話。備份合併過的對話時，後來產生的檔案也要一起留著。

## 從 Python 操作對話

### 建立對話：引擎管持久化

讓引擎幫你存就好，只要一個參數：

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

`await engine.shutdown()`（或離開 `async with`）會關閉引擎建立的每一個 store，檔案不會一直停在 `status: "running"`。

### 恢復

- `await Terrarium.resume(store_or_path, *, pwd=None, llm=None, io="none", ...)`：建一個新引擎，接入存下的對話。
- `await engine.adopt_session(store_or_path, *, pwd=None, llm=None, io="none", ...)`：把對話恢復到正在執行的引擎裡，回傳新的 `graph_id`。

兩者也接受 `workspace_overrides` 和 `missing_images`，見 [Python API](../reference/python.md#terrarium-引擎)。

恢復時會把整個團隊建回來，每隻生物用自己的工作資料夾，不會改變你的程式目前所在的資料夾。資料夾不見時怎麼換，看[在命令列恢復](sessions.md#在命令列恢復)。

檔案存不下 Python 物件。如果生物的模型、工具或外掛是直接傳物件進去的（`llm=provider`、`tools=[...]`），重新打開時會改用設定裡的模型，而且沒有那些工具和外掛；`NotRestoredWarning` 會告訴你少了什麼。`resume` 傳 `llm=` 可以重新指定全部生物的模型，其他的用 `creature.agent.add_tool(...)`、`await creature.agent.add_plugin(...)` 加回去。

用物件指定模型的生物，在設定沒有另外指定模型的地方都用這個物件：它自己的每一輪、壓縮、產生標題、sub-agent，以及它在同一台電腦上啟動的生物。物件沒辦法傳到別台電腦；在那邊啟動的生物用那台電腦的預設模型，`group_add_node` 的結果會說明。

用 Python 建立、由舊版存下的團隊，檔案裡可能只有第一隻生物的設定。其他生物會保留對話和最後的系統提示詞，並使用預設的模型和工具。

<!-- kt-docs: not run: needs two saved sessions -->
```python
from kohakuterrarium import Terrarium

# 從存下的對話開新引擎...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...或接進已在跑其他圖的引擎。
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

兩種寫法都可以傳路徑或 `SessionStore`。`llm=` 可以不寫；寫了就用這個模型，蓋掉之前用 `/model` 選的。團隊裡每隻生物記著自己的工作資料夾，恢復之前會先檢查這些資料夾是不是都還在。如果有不見的，你要給它新的資料夾、改成只檢視，或取消；KT 不會自己換。

`workspace_overrides={"creature-id": "/new/path"}` 只更換你寫出的那幾隻生物。好幾隻生物共用同一個不見的資料夾時，可以用檢查回傳的 `gap_id` 一次換掉。`pwd=` 讓全部生物用同一個資料夾，不能和 `workspace_overrides` 一起用。

換過的資料夾存下來之後，以後都用新的。如果存檔失敗，會改回原本的；如果改回也沒有完全成功，會記成 `partial_dirty`，修好之前不能再恢復。其他電腦上的生物由那台電腦檢查資料夾，全部檢查完才開始恢復。不同電腦上有同樣的生物 ID 時，可以加上成員的對話 ID 來區分。

檔案存在但無法恢復時（不認得的類型、缺少設定路徑、資料夾問題沒有解決），會拋出說明原因的例外。

恢復時做的事：

1. 讀出對話裡的圖：有哪些生物、各自執行時用的設定、頻道和接線。
2. 照這些資料重建生物，並接上同一個 `SessionStore`。
3. 放回對話、記憶、頻道和觸發器的狀態。
4. 啟動控制器；之前講過的內容都在 context 裡。

### 讀：`SessionReader`

`SessionReader` 用來讀 `.kohakutr`。它只讀不寫，也不會改變最近使用時間和 `status`：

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

`turns()` 給的是目前分支，和畫面上看到的一樣，重新產生或編輯之前的版本不在裡面。`search()` 需要先建索引（用 `kt history index`，或呼叫 `reader.index()` 臨時建）。

需要寫入時才用 `SessionStore(path)`。只是列出或查看的話，用 `SessionReader` 或 `SessionStore.open_readonly(path)`：用一般方式打開再關閉會更新最近使用時間，清單的順序就亂了。

## 列表和搜尋對話

紀錄資料夾裡有一個 `.kt-index.kvault`，網頁清單和 `GET /api/sessions` 用它來列表和搜尋，不必每次打開所有檔案。你不需要管它：伺服器重啟，或伺服器關著時用 `kt run` 開了新對話，它都會自己跟上。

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

`sort=relevance` 只在有 `search` 時有意義；用其他排序方式時，會先收集符合搜尋的項目，再按指定欄位排序。

索引是這樣跟上的：

- **執行中**：伺服器正在使用的對話，每 20 件事或 5 秒更新一次。
- **啟動時**：檢查哪些檔案變了，只重讀那些。第一次會全部讀過。
- **`?refresh=true`**：馬上再檢查一次，例如剛複製了一份備份進來。同時只會跑一次掃描：掃描中又來的請求排在後面，等到有一次在它之後才開始的掃描跑完，就不用再掃自己那一次，所以一大串重新整理最多掃兩次，而且每一個都看得到讓它重新整理的那些變更。`?full_rescan=true` 則每個檔案都重讀，不會略過。

這個索引檔可以放心刪掉，下次會重建。

不經過 HTTP 層的列表方式：

```python
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)

index = get_session_index_default()
page = index.list(search="auth bug", sort="relevance", limit=10)
for row in page.rows:
    print(row["name"], row["last_active"], row["preview"])
```

## HTTP 歷史分頁

歷史 endpoint 每次回傳一頁，`limit` 的預設值和上限都是 400 筆。`history_page` 要和紀錄一起保存；單一次回應並不是完整的 log。回應裡不含 `plugin_hook_timing` 紀錄，這類紀錄由追蹤檢視器使用的 `GET /api/sessions/{session_name}/events` 回傳。一筆紀錄彙整一整輪呼叫：`hooks` 按外掛和 hook 列出 `count`、`total_ms`、`longest_ms`；被擋下的呼叫會單獨一筆。

- 正在跑的生物：`GET /api/sessions/{session_id}/creatures/{creature_id}/history`。
- 存下的目標：`GET /api/sessions/{session_name}/history/{target}`。
- `stream=events`（預設）在 `events` 裡回傳事件列；`stream=snapshot` 在 `messages` 裡回傳訊息列。頻道回傳 `stream=channel`，紀錄放在 `messages`。

存下對話的 metadata 和目標清單由 `GET /api/sessions/{session_name}/history` 提供；目標分頁不包含舊的 `meta` 欄位。

第一次請求不帶游標。要讀更舊的紀錄，把最舊那一頁的 `before` 送回來；要追更新的紀錄，把最新那一頁的 `after` 送回來。接續請求要附上回傳的 `history_id` 和 `stream`。游標是不透明的字串，需要做 URL 編碼，不要解析它，也不要換成數字的事件 ID。不要同時送 `before` 和 `after`。`has_older`、`has_newer` 是 true 就代表還有資料可以繼續讀。`reset_required` 是 true 時，丟掉那個 stream 的快取，不帶游標和 history ID 重新開始。history ID 屬於這段對話：正在跑的時候、從檔案讀的時候、重新打開之後，都是同一個。

`paged=false` 和非正數的 limit（包括 `limit=0`）會回傳 400。正在執行中的 endpoint 也不接受 `since_event_id`，請用不透明的 `after`。只有快照的對話，第一頁即使要求事件，也可能回傳 `stream=snapshot`，所以一律以回應裡的 stream 為準。

每個事件的 `parent_branch_path` 會寫出之前各輪走的分支，對話很長時，這個路徑會比事件本身還大。加上 `shared_paths=true`，每一頁只在 `history_page.branch_paths` 裡把每條路徑送一次，事件用 `parent_branch_path_ref` 指向它的位置。每個項目是 `[kept, added]`：取前一個項目的前 `kept` 段，再接上 `added`。因為位元組上限而提早結束的分頁，這樣也能放進更多事件。

重新整理同一段歷史的最新部分時，之前載入的分頁會保留。只讀了一部分時，算出來的 token 總數也只是那一部分。很大的紀錄可能只回傳預覽，帶著 `_history_truncated` 和 `_history_detail`；要展開時，向正在跑的生物的 `history/detail`，或存下歷史的 `{target}/detail`，送出 `stream`、`history_id` 和 `ref=_history_detail`。要離線看全部內容，用下面的 `SessionReader`。

## 壓縮之後還能編輯嗎

可以。壓縮改的是之後送給模型的內容，但它不會抹掉只往後新增的事件紀錄。網頁用存下來的 `event_id`、`turn_index` 和 `branch_id` 認出哪些使用者訊息可以編輯。按「儲存並重跑」或「重新產生」時，KT 從目標那一點的歷史開一條新分支；模型拿到的是當初問那一則時看到的內容，之後才寫的摘要不會用。原本的分支和它之後的每一個事件都留著，可以切回去，也可以從那裡恢復。如果要找的訊息找不到、認不出是哪一則、指到一輪中途插入的輸入，或和目前選的分支衝突，這個操作就失敗，歷史維持不變。

## 有圖片的訊息、編輯和分支

在歷史穩定（沒有正在跑的事）時，編輯或重新產生一則使用者訊息，KT 會從事件紀錄重建原本的文字、圖片和檔案。重新產生沿用這些內容；編輯則用你給的新內容開一條並列的分支。在舊分支上繼續做時，模型看到的是那條分支當時的內容，恢復之後也一樣。在網頁上只改文字時附件會保留；刪掉或換掉附件只影響新分支。

存下的 assistant 訊息和已經有結果的工具呼叫，保留原本的結構和呼叫與結果的對應。失敗的工具也可能回傳診斷用的媒體或做到一半的檔案；存下的輸出仍然保留結構，錯誤和結束狀態另外記錄。重播已經有結果的工具呼叫不會再執行一次工具。每次產生的圖片內容不同，存的路徑也不同，所以新分支不會蓋掉先前產生的圖片。已經完成的背景工作結果，保留那次呼叫的分支看得到，沒有那次呼叫的分支看不到；存下結果本身不會讓沒被選中的分支自己繼續。

直接內嵌的位元組是固定不變的副本：data URL 和直接附上的檔案內容（包括二進位的 `FilePart.data_base64`）都留在存下的歷史裡，所以之後改了從附件解出來、放在工作資料夾裡的副本，重播時不受影響。工具回傳的聲音或影片則存成對話旁邊的檔案。二進位檔案存檔前不會被換成顯示用的佔位文字。準備請求時仍照原本的讀檔方式和供應商的能力處理；位元組有存下來，不代表每一種 MIME 類型模型都讀得懂，顯示用的預覽也照樣不含 base64 內容。指向工作資料夾的路徑（`file://` 之類）是活的，每次準備請求時從磁碟重讀。

產生的檔案放在紀錄檔旁邊的 `<session>.artifacts/`（`generated_images/`、`generated_videos/`、`tool_outputs/`）。用 `--session`、程式裡的 `session=`，或 `Terrarium(session_dir=...)` 指定位置時，這些檔案跟著那個紀錄檔走，即使 `KT_SESSION_DIR` 指向另一個預設資料夾。送給供應商的請求在送出的那一刻，才把存下的檔案網址換成 data URL；存下的對話裡保留的是簡短、相對於對話的參照。本機圖片只在供應商真的要用到時才讀：被現有的請求預算拿掉、或放在供應商不當圖片送的角色裡的圖片，這次請求不需要讀得到。

用 `read` 看圖片時，KT 會把讀的當下驗證過的位元組存下來：有對話儲存時存成對話的檔案，沒有的話直接內嵌。之後刪掉或覆蓋原圖，不影響先前的結果；再讀一次路徑才會拿到新內容。存下的 `file://` 參照則是活的參照。

有這些限制：

- 使用者訊息裡有文字、圖片、檔案以外的部分時，網頁不讓你直接編輯。
- 有好幾段文字的使用者訊息仍然可以重跑，但網頁不會把那幾段併成一格讓你改寫。
- 有一輪或壓縮正在進行，或背景工作還沒結束時，切換歷史分支、編輯、重新產生和倒回都會被拒絕。同一分支上的一般輸入會排隊，那不算切換歷史。
- `/branch <turn> <branch_id>` 和 `/branch latest` 也是切換歷史。選到的分支會跟對話一起存：下一則訊息接在它後面，重新打開時顯示並還原它。`/clear` 清掉的 context 不會回來。
- 恢復還原的是存下的訊息和參照，不是遺失的檔案、process 或外面的副作用。備份時請把紀錄檔和它的 artifacts 資料夾一起帶走。本機圖片不見時，模型還沒回答過的會讓請求失敗，不會悄悄消失；已經回答過的，請求裡換成一句帶檔名的說明，存下的參照不變，檔案回來圖片就回來；網路上的網址不保證一直有效。
- 這些保證只涵蓋框架的文字、圖片、檔案表示方式，和所選供應商做得到的事。不保證摘要能毫無損失地保留畫面內容，也不保證歷史能跨供應商搬移。

## 圖片和壓縮

編輯還沒被壓縮的尾端時，來源內容沒變的摘要可以沿用。編輯已經寫進摘要的某一輪時，KT 會回到當初問那一輪時的內容，不用那份依賴它的摘要。回到較早的分支，用的是那條分支實際的 context，包含保留下來的媒體和呼叫與結果的關係。只做還原不會重跑原本的工具，也不會重寫摘要。

壓縮交給摘要模型的是文字版本，不是把原圖拿去做影像分析。被選中的摘要已經取代掉的媒體，之後的請求不一定會再出現，但原本的事件和現有的檔案仍然留在存下的歷史裡。摘要沒有涵蓋到的後續工具結果，不會只因為它的呼叫來自較早的一輪就算被涵蓋；原本的來源判斷和省略規則照樣適用。

太長的工具輸出送給模型時可能只剩一部分，恢復或回到舊分支之後也一樣。本機媒體只在最後實際送給供應商的內容上檢查，所以被排除的媒體不會擋住接著做，需要的媒體不見了仍會明確失敗。這些規則適用於穩定的歷史，不包括壓縮或背景工作進行中的歷史操作。

## 網頁左側的「執行中」

左側的**執行中**只列出正在跑的對話。每一段對話是下面三種狀態之一：

- **執行中**：出現在左側。
- **休眠**：沒有在跑，也還沒結束。在**歷史**裡可以打開。
- **已結束**：你按過結束。在**歷史**裡仍然可以檢視。

關掉聊天或檢視器的分頁只是不看它，對話會繼續。生物停下或斷線之後，清單下次更新時它就會消失。**歷史**裡的**檢視**只是看，按**繼續**才會重新啟動。

正在啟動、正在恢復，或 KT 重啟後正在回來的對話、生物和 Gems，不用等它完成，不管在本機還是別台電腦，都可以馬上停掉、結束、改名或刪除。第一次啟動時就被停掉的，什麼都不會留下；已經存下的則維持原樣，不會自己回來。

每段對話有一個固定不變的 `conversation_id`，重啟、恢復、搬移或改檔名都不會多出一筆。`GET /api/sessions/open` 用它把正在跑的和存下的合在一起，正在跑的排在前面；網頁只顯示 `is_live: true` 的。有帳號時，每個人只看到自己的。

一般的停止讓對話變成休眠，按了**結束**才算結束，這兩者都記在檔案裡，在別台電腦上也一樣。很舊的對話沒有這筆紀錄，但在歷史裡仍然找得到。

兩個瀏覽器同時按繼續同一段對話，只會打開一次；其中一邊取消不影響另一邊。團隊分散在幾台電腦上時，離線的成員不會拖住其他成員，它可以[之後再加入](laboratory.md#恢復)。其他成員要全部恢復成功才算數：只要有一個失敗，就會停掉其他的、還原原狀，並說明原因。

## 執行中不要動它的檔案

KT 的 process 在跑的時候，放紀錄檔的資料夾和它的上層資料夾請保持原位。執行中刪除、改名或搬移它們，行為沒有定義，後果由動手的一方負責，不管是用網頁的檔案管理、Lab、編輯器、shell 指令還是外部程式。框架不會為了強制這件事加上檔案監看或權限關卡。

同樣地，用一般的檔案 API、write/edit 工具或直接存取資料庫，去修改、替換、刪除或改名 `.kohakutr` 資料庫和相關的 SQLite 檔（例如 `-wal`、`-shm`），不是受支援的維護方式。平常的記錄、記憶更新、轉換、分叉和刪除對話，請用對話的 API。和對話無關的專案檔案照常編輯不受影響。

下面講的 metadata 讀取協調，只涵蓋同一台電腦、同一個 process 裡受支援的框架操作。它不協調外部 process，也不協調繞過這些操作的自訂程式碼，也沒有重新設計舊版讀寫者之間的並行行為。

## 用腳本檢查沒在跑的對話

在原始碼資料夾裡執行：

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

這支腳本用自己的 `SessionStore.open_readonly()` 開檔，也只關這一個，輸出失敗或被中斷時也一樣。它不改變對話的狀態和最近使用時間，關閉時也不把重建的事件計數寫回去。它登記在 Store 的資源管理裡：同一個 process 裡有快速讀取者時會延後打開，無法確定來源已放開時就不打開。

這是**業務上的唯讀**，不是 SQLite 的 `mode=ro`：原生的資料表初始化和 SQLite 的協調仍可能改到 schema 或檔案的位元組。請只用在沒有在跑的對話上，不要和另一個正在寫那個檔的 process 一起用。它不借用、也不代為收尾某個擁有者正在用的 Store，不增加跨 process 的協調。

摘要的筆數只數 key，不解讀事件、頻道、sub-agent 的內容；指定要詳細資料或搜尋時才讀內容。沒有存事件計數的舊對話，在建立 Store 時仍可能掃過事件的值；只看 key 的摘要最佳化省不掉這個舊版的啟動成本。

## 網頁恢復前的檢查

`POST /api/sessions/{name}/resume/preflight` 會自動嘗試用挑選欄位、唯讀的方式查詢本機紀錄檔裡需要的 metadata，不需要任何設定或請求參數。這個查詢看得到已提交的 SQLite WAL 資料，把 metadata 列讀出來，先放開來源檔案，再在自己的記憶體解碼器裡解讀。它不在來源檔上做轉換、checkpoint 或更新任何業務狀態。

「盡量」指的是**有准入控管的最佳化**，不是默默地從錯誤中恢復：

- 相關的舊版資源（例如正在使用的 Store 或記憶索引）占著來源，或另一個快速讀取者先拿到准入時，本機讀取改走複製一份的方式。更早的路徑解析階段本身可能就要等正在跑的快速讀取者，之後才到這個決定。
- 一旦開始對來源下 SQL，讀取或解碼失敗會直接回報，不會改用複製的方式重試。本機的 SQL 或解碼失敗回 HTTP 500，`detail.code = session_metadata_read_failed`。
- 無法確定來源已經放開時，同一個 process 裡對那個檔案的相關存取會一直被擋下。預檢的資源錯誤回 HTTP 503，`detail.code = session_metadata_resource_unavailable`，之後的請求在解析路徑時遇到這個狀態也一樣。這不是可以無腦重試的忙碌回應：停掉相關的工作，讓 worker 做完，乾淨地關閉再啟動 process；重新啟動不是修資料庫。來源的 handle 或 worker 還可能活著時，不要手動清掉占用。
- 確認來源已放開之後，私有解碼器才失敗的，不會隔離來源檔案。

這個最佳化不涵蓋共用的分類或版本探測讀取、遠端或叢集的預檢、歷史瀏覽、其他使用 metadata 的地方，也不涵蓋真正的恢復操作。它不提供跨 process 的安全保證。上面[執行中不要動它的檔案](#執行中不要動它的檔案)那些邊界，是它受支援的使用條件的一部分。

## 檢視對話時不算統計

打開或重新整理存下對話的檢視器**對話**分頁時，只載入歷史索引、分支樹和歷史分頁，不計算統計摘要。索引的 `viewer_agents` 列出主要和附加的 agent，順序和**同一個檔案**的未過濾摘要預設順序一樣，不是整個叢集合併的摘要。歷史索引仍然只對應一個檔案；`targets` 照舊是可以打開對話的目標（包括頻道）。發現附加的 agent 不會讓它的命名空間變成新的目標。

切到**軌跡**、**總覽**或**費用**時，需要的話才要求目前的摘要；同一次資料重新整理裡，已經成功或正在算的摘要會沿用。軌跡仍然等未過濾摘要決定預設的 agent，除非使用者自己指定。即時檢視器的摘要和頂端的總計會持續更新，停在對話分頁時也一樣。只數 key 列出 agent，省不掉持久化計數不存在時舊版 Store 初始化的掃描。
