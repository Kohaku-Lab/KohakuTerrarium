---
title: 對話持久化
summary: 說明 .kohakutr 檔案格式、每隻生物會儲存哪些內容，以及恢復如何重建對話狀態。
tags:
  - concepts
  - impl-notes
  - persistence
---

# 對話持久化

## 這要解決的問題

一隻生物的歷史資料有三個消費者，而且需求各不相同：

1. **恢復。** 發生崩潰後（或執行 `kt resume --last` 時），我們需要快速重建 agent 狀態。因此我們希望序列化的內容盡可能精簡。
2. **人類搜尋。** 使用者執行 `kt search <session> <query>` 時，會期待能針對所有細節進行關鍵字 + 語意搜尋。
3. **agent 端 RAG。** 執行中的 agent 在一個輪次內呼叫 `search_history` 時，也會期待同樣的能力。

單一儲存層必須同時服務這三種用途。若資料形狀選錯，至少其中一種就會變得昂貴，甚至不可行。

## 曾考慮的方案

- **僅儲存對話記錄。** 恢復很便宜；搜尋很糟糕（沒有工具活動、沒有觸發器觸發、沒有 sub-agent 輸出）。
- **只有完整事件 log，沒有快照。** 搜尋很好；恢復很慢（必須重播所有事件）。
- **只有快照。** 恢復很快；但沒有可搜尋的歷史。
- **雙重儲存：append-only 事件 log + 對話每次改變寫一列。** 這就是我們的做法。

## 我們實際怎麼做

`.kohakutr` 檔案是一個 SQLite 資料庫（透過 KohakuVault 管理），其中包含下列表格：

- `events`：每個事件的 append-only log（文字區塊、工具呼叫、工具結果、觸發器觸發、頻道訊息、token 使用量）。永不改寫。
- `messages`：每個 agent 的模型看到的內容，每次改變一列（透過 msgpack，可保留 tool-call 結構）。
- `state`：記憶裡的筆記（方便快速啟動）與各 agent 的計數器。以 `memory_changed` 事件的 log 為準。為以後的對話保留的筆記是對話以外的檔案，這裡只記錄生物讀過哪些。團隊筆記每則一列，鍵是 `team_note:<name>`，並記下它接在哪些改動之後，所以兩個關係圖不論先後都能合併。
- `channels`：頻道訊息歷史。
- `subagents`：每個 sub-agent 的基本資料：任務、狀態、花費和標題。它說過的話和生物的一樣，在 `messages` 裡逐筆儲存；`/btw` 從生物的那幾筆接下去，不另存一份。
- `jobs`：工具／sub-agent 執行紀錄（狀態、參數、結果）。
- `meta`：對話中繼資料、設定檔路徑、執行識別資訊。
- `.kt-search/<session>.kohakutr.search`：對話旁邊單獨的檔案，是搜尋索引。執行中的和存下的對話都用它，在新格式的檔案裡繼續後也還是同一個。紀錄檔只會被讀取。
  - `history_blocks`：建立在事件上的 SQLite FTS5 索引（關鍵字搜尋）。
  - `history_vectors`：同一批區塊的向量（選用），以及產生它們的模型。
  - `memory_state`：兩者各建立到哪裡。
- `*.artifacts/`：對話旁邊的資料夾，放產生的圖片這類二進位輸出；它們不存進 SQLite，而是放在 `.kohakutr` 檔案旁邊。

### Resume 路徑

1. 載入 `meta` → 取得 session id、config path、生物清單。
2. 載入該 agent 儲存的對話 → 重建 agent 的 `Conversation` 物件。
3. 載入 `state[agent]:*` → 還原記憶。
4. 載入 `state[agent:triggers]` → 透過 `from_resume_dict` 重新建立觸發器。
5. 將事件重播給 output module 的 `on_resume` → 為 TTY 使用者重繪 scrollback。
6. 載入 `subagents[parent:name:run]` → 重新接回 sub-agent 對話。
7. 關閉上一個 process 留下、還沒回答的問題與核准：記錄一筆原因為 `cancelled` 的 `widget_close`。它不屬於任何輪次，所以在每個顯示這張卡片的分支都有效。

### KT 結束之後，生物會被告知什麼

每個生物都照原來的樣子回來：已停止、已暫停或執行中。它失去的東西只告訴它一次，寫成一段說明，由模型隨下一則訊息讀到；在那之前 KT 再結束幾次都一樣：

- 它啟動的、隨 KT 一起結束的工作；
- 其他生物和頻道的訊息，以及觸發器，在等它的輪而它還沒讀到的（在那之前存於 `state["mail:<agent>"]`）。

使用者輸入而還沒有輪取走的內容，照輸入時的樣子繼續等待。伺服器啟動後，輪做到一半的生物會自己接著做，已寫出的部分留在它的對話裡，條件是執行它的 process 是收到通知才結束，並且把對話關好了（`meta["lifecycle"]` 的 `stop_reason: shutdown`）。當掉之後，那一輪會等使用者決定，因為使用者把 KT 強制結束，可能就是為了停掉那件事。只有伺服器被強制結束時也一樣要等：執行生物的 process 發現 pipe 關了，卻沒有收到要它結束的通知，它還是會把對話關好，並在 `stop_reason` 旁邊記下 `left_alone`。正在處理 Drive 的生物則不用等，會重新拿到那個 Drive。自己開啟的對話，被中斷的輪由你決定；`kt resume` 還會結束暫停，並啟動已停止的生物。

重新啟動伺服器時，如果舊的生物 process 還在關閉對話，新的伺服器會等它：清單會這麼寫，檔案一放開，對話就回來。45 秒內還沒放開的，會顯示為沒能恢復，可以按**重試**。這段時間被別的程式打開的對話，就留給那個程式。

### 重新回答的輪

重試會為那一輪開一條新分支，而每條分支都單獨讀取。因此新分支會在紀錄中重複對話所保留的內容：問題、先前的回答及其工具、widget 與 pearl，以及中途加入的訊息。重複的列帶有 `carried: true`，不帶 token 數。token 與工具計數、時間軸、連接的聊天應用程式以及未完成的工作都會略過它們。

### 磁碟上的分支路徑

每個事件都屬於一條譜系：它所繼承的 `(turn, branch)` 序列。每個不同的譜系節點只寫一次，存進 `event_paths` 表，事件只帶節點 id。節點 id 由它代表的內容算出，所以兩個寫入者記錄同一條譜系時會得到相同的 id。讀取時事件仍然帶著 `parent_branch_path`，儲存層以上看不到差異。

### 磁碟上的對話

模型看到的內容每改變一次，`messages` 表就多一列：從哪一列接下去、那一列的訊息留下哪些、新增了哪些，都照當時送出的樣子。回答只加很短的一列，編輯只記下留到哪裡，壓縮則寫下摘要。一則訊息不管有幾條分支用到，都只存一次；寫好的列不會再改。如果 KT 被強制結束，log 比最後一列還新，多出來的內容會接在它的訊息後面。

切換分支、編輯問題、分叉和恢復讀的都是這些列，所以模型拿到的和當時一字不差。事件 log 仍是第二份來源：某一列讀不出來時，就從事件重新整理出對話。舊版 KT 的對話沒有這些列，會在轉換時，或第一次打開來繼續時補上一次。

### 什麼時候寫進磁碟

SQLite 每次提交都會把動到的頁整頁寫出，所以寫入量取決於提交次數和頁的大小。紀錄檔的頁是 1 KB，靠得很近的寫入共用一次提交：

- 使用者或其他生物的訊息、對提問的回答、珍珠的版本、工具或 sub-agent 的結果、輪次結束和生物的停止，在記錄的當下就已寫進磁碟，連同之前記錄的一切。
- 其他事件在 0.1 秒內跟上。
- 還在輸出的文字每 0.8 秒或每 512 個字元儲存一次。長文字分片儲存，只有結尾會重寫。

因此當機最多遺失那段本來就被打斷的回答的最後一小截。

不論 KT 怎麼結束，提交過的內容都還在。系統稍後才真正寫到硬碟上，所以斷電可能丟掉最後幾秒。使用者輸入的內容例外：訊息、對它的修改或收回，以及房間裡的訊息，都要等硬碟確實寫好了（連同之前記錄的一切）才顯示為已送出。在 SSD 上每次約一毫秒，在傳統硬碟上約磁碟轉一圈的時間。主機對等著離線電腦的訊息也這麼做。其他生物傳來的訊息，在某一輪讀到之前都存在接收者的紀錄檔裡，存好之後才告訴傳送者已送達。在 macOS 上，硬碟自己的快取裡可能還留著這些內容。

### 對話格式

新對話使用格式 4。格式 2（每個事件帶完整分支路徑）和格式 3（分支路徑存成節點）都把每份對話整段儲存。舊格式的對話不會被原地改寫：開啟並繼續時，會在旁邊寫出一份 `.kohakutr-v4` 檔案，連同 Drive 和產物，並在新檔上繼續。新檔先在看不見的地方建好，完整之後才得到正式的檔名。對話會讀回來比對；不論結果如何對話都會開啟，聊天裡會有一行說明哪些部分無法讀取，以及未更動的原檔在哪裡。損壞的資料列也是這樣處理。

開啟對話並繼續時，會檢查紀錄檔是否損壞。損壞的檔案會改名為 `<name>.damaged-<n>` 保留下來，再用還能讀取的全部內容建立新檔。只是被鎖住或暫時無法存取的檔案不會被更動。

檔案無法寫入時（磁碟已滿，或被別的程式鎖住），對話會在記憶體裡繼續：訊息照常顯示和回答，聊天裡有一行說明原因。KT 每秒重試一次，成功後寫入全部內容；只有在那之前關閉這段對話或 KT，這段時間說的話才會遺失。檔案被鎖住時，第一則訊息會等大約五秒，之後的不必等。

使用預寫 log 的資料庫，SQLite 要透過旁邊一個共享記憶體的小檔案讀取，磁碟滿了就建不了。這時，沒有人開啟的資料庫會當作不變的檔案讀取（`immutable=1`），不需要那個小檔案。帳號也這樣讀取；還缺遷移時，由記憶體裡的副本補上。對話的索引和開啟中的清單留在記憶體裡繼續，一有空間就回到各自的檔案。

對話資料夾所在的磁碟被拔掉或斷線時也一樣：對話會繼續，磁碟回來後就全部寫入。如果 KT 啟動時磁碟還沒接上，先前在執行的對話會先等著並說明原因，磁碟接上後就自己回來。

原檔留給 KohakuTerrarium 2.x 使用。檔名因此以 `-v4` 結尾而不是 `.v4`：2.2 會拒絕旁邊有它不認得的 `.vN` 檔案的對話。新檔記下每個舊檔當時的狀態；之後 2.x 在舊檔裡加上的內容，會成為另一段對話。

正在執行的對話（不論在本 process 還是別的 process）保持原來的格式，下次開啟時才轉換。

開啟對話時，網頁和終端機都會顯示進行到哪一步；終端機只用一行顯示，而且超過一秒才出現。

檔案開啟來寫入之前會先讀它的格式。比這個版本新的格式，或讀不出格式的檔案會被拒絕，並保持原樣；沒有標記的視為格式 1。只讀取（`read_only=True`）不受此限。

### 搜尋路徑

索引只追加，並包含所有分支。每個區塊帶有它所在分支點的編號，因此切換分支只會改變查詢接受哪些編號，不會改動任何一列。文字只在 `history_blocks` 存一份。

- FTS 模式：對區塊做 BM25。先列出包含所有詞的區塊，再列出包含任一詞的區塊。連續的中日韓文字會拆成單字，因此句子的一部分也能命中。
- 語意模式：向量以每維一個位元組、每包最多 512 個區塊保存，並做精確比較。過濾先於排名。每個 embedding 模型各有一組向量。
- 混合模式：以 reciprocal-rank fusion 融合兩者。
- 自動模式：向量可用時用混合，否則用 FTS。

索引以短步驟進行。每一步的區塊和進度一起提交，中斷後從停下的地方繼續。向量有自己的進度，因此關鍵字搜尋不需要等待模型。

裡面有索引（`memory_fts`、`memory_vec_<n>d`）的紀錄檔照常開啟。第一次搜尋會從事件在旁邊建立索引；檔案裡由同一模型產生的向量會被沿用，檔案裡的內容不會被移除。轉換成新格式的檔案會帶上這些向量，不帶文字。要讓檔案變小，需要 `kt history rebuild`。

### agent 端 RAG

內建工具 `search_history` 會呼叫與 CLI 相同的搜尋層，並為每個命中加上前後的事件和一個 anchor，供 agent 繼續往前後讀。工具事件只顯示一行，除非要求完整內容。

## 維持不變的條件

- **事件不可變。** 它們只會被追加。
- **模型看到過的內容不會重算。** 恢復和切換分支讀的是它的列，不是整段歷史；寫好的列也不會再改。
- **不可序列化的狀態會從 config 重建。** 像 sockets、pywebview handles、LLM provider sessions，這些都是重新建立，而不是還原。
- **一段對話是一組東西。** 主體是那個 SQLite 檔案，二進位產物可能放在旁邊的 `<session>.artifacts/` 資料夾；複製或搬移時兩者要一起。
- **恢復可選擇停用。** `--no-session` 會完全停用這個 store。

## 編輯、重新執行與切換分支怎麼改動歷史

這三種操作都先在一份副本（`PreparedHistorySource`）上進行，內容包括訊息、輪次、分支與它的上層分支、context 的起點，以及壓縮的狀態。框架在副本上找到那則訊息，補上之後才到的工具結果，並重建受影響的摘要。完成之後，agent 才一次換上整份副本。

- **準備失敗時什麼都不變。** 訊息不存在或不能編輯時，對話和選定的分支都維持原樣。
- **期間歷史有變動就重新準備。** 副本在事件迴圈之外製作。如果這時 agent 的歷史已經不同，就再準備一次；第三次直接在事件迴圈上進行，期間不會有任何變動。
- **這不是交易。** 換上副本之後，如果寫入事件失敗，記憶體中的對話已經是改動後的內容。

## 列表用的 sidecar

`.kohakutr` 檔案是資料的來源，但不適合拿來列清單：當 `GET /api/sessions` 面對 1000 個對話時，不應該為了渲染側邊欄就打開 1000 個 SQLite 檔案。我們在上層加了一個 write-through cache：

```
<session_dir>/.kt-index.kvault   ← 單一 SQLite 檔案，三張表：
    entries  (KVault)    filename → 打包後的 SessionIndexEntry
    search   (TextVault) 針對 name / preview / config_path /
                         agents / pwd 的 FTS5（用 BM25 排名）
    meta     (KVault)    schema_version、bootstrap_completed 等
```

一筆 `SessionIndexEntry` 是列表形狀的扁平 dict（`name`、`last_active`、`status`、`config_type`、`node_id`、`terrarium_name`、`preview`、`agents`、`parent_session_id`、`forked_children`…），再加上從 `stat()` 拿到的 `(mtime, size)` 指紋。一隻對話一列。現在冷啟動列清單只要開一個檔、掃一次表格，跟對話有多少段無關；搜尋則是單一 FTS5 查詢。

### 索引怎麼和磁碟保持一致

有三條各自獨立的路讓索引和磁碟上的檔案保持一致，任何一條壞掉都還有別條：

1. **Push hook**（`studio/persistence/session_index/hooks.py`）。當 API server 自身擁有一個 `SessionStore` 時，`SessionIndexHook` 會訂閱其事件流，每 20 個事件或 5 秒（先到先發）就 upsert 一次條目。同一個 store 既寫事件也更新索引，不會落後。

2. **Pull reconcile**（`studio/persistence/session_index/reconcile.py`）。走訪對話目錄，把每個檔案做指紋比對，只打開 `(mtime, size)` 和索引不同（或索引中尚未存在）的檔案，重新讀取它們的 meta 與 preview。已刪除的檔案會從索引剔除。這就是 API 在 `?refresh=true` 時觸發的路徑。`?full_rescan=true` 則強制重新讀取所有檔案，用在手動修改 `.kohakutr` 之後。

   正在跑的對話會一直改自己的檔案。看它一次，只花上次之後新增內容的工夫：它那一列記著對話裡有誰、紀錄已經看到哪裡。如果這樣仍要占用處理器超過四分之一秒（幾十 MB 的對話、有成員離開過），就隔這段時間的 20 倍再讀，或等到沒有人再寫它時讀。hook 也照這個節奏。用量也是這樣算的（`studio/usage/recorded.py`）：索引記著每個成員的合計和算到的最後一個事件，之後只讀更新的事件。

   在另一台電腦上跑的對話，這裡的副本沒有整理好的對話內容，最後說了什麼要從整份紀錄算出來。清單不等這一步：標題和狀態立刻是新的，最後幾句先顯示已知的。一個執行緒（`studio/persistence/session_index/late_talk.py`）一份一份讀這些副本；同一份要隔上次讀取所花時間的 20 倍才會再讀，一輪結束或有人打開這個對話時則不必等。

3. **Startup reconcile**。`get_session_index_default` 這個 singleton 在每個 process 第一次打開時跑 reconcile。第一次開啟時跑 full reconcile（bootstrap）並設定 `bootstrap_completed` 標記；之後的每次開啟（server 重啟）跑增量路徑，於是另一個 process 在 server 關閉期間產出的對話（例如另一個終端機跑的 `kt run`）會被自動接進來。這裡失敗的話會在 log 裡寫得很清楚，但不會擋住伺服器啟動；給舊資料總比完全不能用好。KT 更新後若索引的版本不同，新的 sidecar 會先接收舊的條目（`sidecar.py`），列表立刻可以用；檔案則在背景重新讀取，最新的先讀。舊版 KT 還開著時，可能佔用舊的 sidecar，而 Windows 無法刪除開啟中的檔案；這時新的會先建在旁邊（`.kt-index.<版本>.kvault`），之後第一次啟動時位置空出來了，就搬過去。sidecar 能不能用，看的是裡面的表格，不只看它寫的版本號。

### 為什麼要用 sidecar（而不是只放在記憶體）

- **重啟撐得過。** 跑很久的伺服器即使在列清單中途當掉，下次啟動只要比對指紋，幾毫秒就恢復，不用重開一堆檔案。
- **搬家撐得過。** `mv ~/.kohakuterrarium/sessions /backup` 會把 sidecar 一起帶過去；之後在 `/backup` 列清單一下就好。
- **一次打開、一次查詢。** 列出 1000 個對話是一次 SQLite 打開
  + 一次 `ORDER BY last_active LIMIT 20`（或一次 FTS5 match）。沒有 sidecar 之前的路徑，光是渲染首頁都要打開 1000 個檔案。

Sidecar 是可以直接刪除的；下次呼叫 `get_session_index_default` 就會重建。它沒有遷移路徑，因為裡面沒有任何不存在於 `.kohakutr` 來源檔案中的狀態。

## 程式碼中的位置

- `src/kohakuterrarium/session/store/`：`SessionStore` API。
- `src/kohakuterrarium/session/output/output.py`：`SessionOutput` 透過 `OutputModule` 協定記錄事件，因此控制器層不需要特別處理。
- `src/kohakuterrarium/llm/media/stored.py`：決定產物的路徑，並安全地寫入二進位檔。
- `src/kohakuterrarium/session/resume/resume.py`：重建路徑。
- `src/kohakuterrarium/session/search/index.py`：FTS 與向量查詢。
- `src/kohakuterrarium/session/search/models/embedding.py`：embedding providers。
- `src/kohakuterrarium/studio/persistence/session_index/`：列表用 sidecar：`entry.py`（列結構）、`store.py`（KVault + TextVault 包裝）、`reconcile.py`（指紋差異 + 並行重讀）、`hooks.py`（來自執行中 SessionStore 的 live push）、`__init__.py`（process 內 singleton + 啟動 reconcile）。
- `src/kohakuterrarium/api/routes/persistence/saved.py`：HTTP 介面（`GET /api/sessions`、`DELETE /api/sessions/{name}`）。

## 延伸閱讀

- [歷史與壓縮](../modules/history-and-compaction.md)：概念層面的說明。
- [圖與對話](graph-and-sessions.md)：生態瓶的圖合併和分開時，對話紀錄怎麼重建，以及恢復時為什麼以存下的清單為準、不是配方。
- [命令列參考：kt resume, kt search, kt embedding](../../reference/cli.md)：使用者可見介面。
