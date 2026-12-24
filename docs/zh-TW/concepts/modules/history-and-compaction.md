---
title: 歷史與壓縮
summary: 工作階段儲存如何同時成為可搜尋的歷史，以及非阻塞壓縮如何把上下文維持在預算內。
tags:
  - concepts
  - history
  - compaction
---

# 歷史與壓縮

## 它是什麼

這裡其實是兩個彼此相關的系統：

- **歷史。** `.kohakutr` 工作階段檔同時扮演執行期持久化與可搜尋知識庫。
  每個事件都會建立索引，用於全文搜尋（FTS5），也可選擇建立向量搜尋。
  Agent 可以透過 `search_history` 工具，從內部查詢這些內容。
- **壓縮。** 長時間執行的生物終究會撐爆上下文視窗。自動壓縮會在背景
  摘要舊回合，而且不會暫停控制器，因此 agent 能一邊繼續工作，一邊把
  過去內容壓縮得更精簡。

這其實是同一個問題的兩面：*我們要怎麼處理生物累積下來的歷史？*

## 為什麼它存在

### 歷史

多數 agent 框架把歷史當成暫時性的東西：它只服務當前的 LLM 呼叫，
也許會為了「resume」而持久化，其餘情況下就消失了。這會丟掉大量訊號。
同一份事件紀錄其實可以同時支援：

- `kt resume`（在工作中途重建 agent）、
- `kt search`（讓人類查看發生過什麼）、
- agent 對自己歷史做 RAG（`search_history`）。

一個儲存，三個消費者。

### 壓縮

上下文視窗雖然持續變大，但永遠追不上需求增長。沒有壓縮的話，跑了幾小時
的生物最後一定會撞牆。天真的壓縮方式會在摘要期間直接暫停 agent；在
agent 框架裡，這等於「控制器卡住，等待 50k token 被濃縮成 2k」。
對 ambient agents 來說，這是不能接受的。

非阻塞壓縮會在背景 task 裡完成摘要，並在回合與回合之間以原子方式把結果
接回去。控制器本身不會停下來。

## 我們怎麼定義它

### 工作階段儲存的形狀

`.kohakutr` 是一個 SQLite 檔案（透過 KohakuVault），裡面有以下資料表：

- `meta`：工作階段中繼資料、快照、設定
- `events`：append-only 事件日誌
- `state`：記憶的筆記、計數器、每個 agent 的狀態
- `channels`：訊息歷史
- `messages`：供快速 resume 使用的最新快照，切成共用的段
- `subagents`：子代理的對話快照
- `jobs`：工具 / 子代理執行紀錄
- `history_blocks`：事件的全文索引，由第一次搜尋建立
- （向量索引，可選，只有建立 embeddings 時才有）

### 壓縮契約

生物有一個 `compact` 設定區塊，包含：`enabled`、`max_tokens`
（或自動推導）、`threshold`（到達多少預算百分比時開始壓縮）、
`target`（壓縮後降到多少百分比）、`keep_recent_turns`
（永不摘要的活躍區），以及可選的 `compact_model`
（由誰摘要；沒有寫時用設定裡的壓縮模型，再沒有就用生物自己的模型）。

每回合結束時，如果 `prompt_tokens >= threshold * max_tokens`，
compact manager 就會啟動一個背景 task。`at_most` 是一個 token 數，可以讓它
比視窗的這個比例更早開始。如果壓縮後剩下的仍超過 `at_most` 的三分之二，
要等上下文再長一半才會有下一次。

每次請求之前，compact manager 還會檢查上下文是否放得進 `max_tokens`。
編輯、重跑、切換分支、resume 或換用視窗更小的模型之後，重建的歷史可能比
上次測得的 prompt 更大；這時會先壓縮，請求等摘要完成後再送出。如果系統
提示詞、釘選內容和最新的使用者訊息本身就超過視窗，請求會原樣送出，由
provider 的溢位復原處理。`enabled: false` 也會關閉這項檢查。

每次派出的壓縮都有一個結束事件，還沒開始就取消的也有。`compact_complete` 表示記憶體裡已經
換上摘要；存檔在它之後，可能還沒寫完。取消、重試與輪次編號見
[取消與結束事件](../impl-notes/non-blocking-compaction.md)。

### 生物的記憶

摘要會漏掉細節，所以必須一字不差的東西由生物自己寫下來：`memory` 工具保存有名字的短筆記，每次壓縮之後筆記原文跟在摘要後面。大約 2,000 token 以內的筆記整份回來，新的在前；太長的一則只回開頭，其餘列出名字與第一行，用 `read` 取得全文。每則會標明是幾個回合前寫的、幾個回合前改的，也會告訴生物：摘要或訊息裡有更晚的改變時，以更晚的為準。

同一份筆記你可以在網頁的「記憶」面板、`ktui` 的工作頁或用 `/memory` 查看、修改、刪除。你改了什麼，生物在下一次請求時會知道；它要改的筆記若已經被別人改過，會先看到新內容，再接受它的修改。

每次修改都是記錄裡的一個事件，帶著回合與分支：回到較早的分支，筆記也回到當時的樣子。設定檔寫 `memory: false` 就不帶這個工具。

筆記屬於它的工作階段，除非被**保留**：保留的筆記以後的工作階段也有，適合手上的工作結束後仍然成立的事。生物用 `where: kept` 保留；你可以按「記憶」面板的書籤、用 `ktui` 的筆記選單，或輸入 `/memory keep <name>`。保留的筆記是 KT 資料夾裡的 Markdown 檔，預設每個專案一個資料夾（`~/.kohakuterrarium/memory/projects/`），開啟帳號時每個帳號各有一份。`memory: {folder: creature}` 讓它們改為跟著生物走遍所有專案；寫路徑則用你自己的資料夾。「記憶」面板會寫出資料夾在哪裡，這些檔案可以自己打開、編輯、複製或刪除。

- 保留的筆記在工作階段開始時與每次摘要之後出現，排在工作階段自己的筆記後面，最多佔一半空間。你寫的在前，其次是最新的，太長的讓給短的；其餘列出第一行與最後修改的日期，用 `read` 加上 `find` 可以在全部筆記裡找字。
- 生物寫下一則保留的筆記後，會被告知哪些筆記講同一件事，或還留著它剛換掉的名字，好讓它改掉或刪掉過時的。
- 專案的資料夾改名後，筆記還在舊名字底下。新的還沒有筆記時，「記憶」面板與 `/memory` 會提出來，`/memory from <project>` 就接過來用。
- 大於 1 MB 或不是文字的檔案不會讀，面板會寫出是哪個。
- 另一個工作階段或你改了保留的筆記時，執行中的生物會在下一次請求得知。
- 沒有人能蓋掉自己沒看過的內容：兩個工作階段改同一則筆記時，後到的會先看到前一個寫了什麼，再決定怎麼寫。
- 保留的筆記不跟隨分支。重新產生回答時，舊回答保留的筆記還在，新的回答會被告知。

同一個 graph 裡有其他生物時，生物也可以把筆記分享給**團隊**：用 `where: team`、「記憶」面板的按鈕、`ktui` 的筆記選單，或 `/memory share <name>`。這個 graph 裡的每隻生物都能讀、能改，與是不是特權節點無關；沒有分享的筆記只屬於自己的生物。graph 裡只有一隻生物時，它看不到這個選項。

- 團隊筆記存在這個 graph 的工作階段裡，不跟隨分支。
- 有改動時，其他生物在下一次請求會讀到一行「誰改了哪一則」，不附內容，也不會被叫醒。要它馬上做事，請用頻道傳訊息。
- 兩隻生物改同一則筆記時，後到的會先看到新的內容。
- 兩個 graph 合併時全部保留；同名但內容不同的，較晚寫的改名，例如 `api` 變成 `api-2`，知道它的生物會被告知。分開時兩邊各有一份。
- 跨多台機器的 graph，每台都有相同的筆記。離線的機器回來時，兩邊會補上彼此的改動。

## 我們怎麼實作它

- `session/store/`：以 KohakuVault 為後端的持久化儲存。
- `session/output/output.py`：負責寫入事件的 output consumer。
- `session/resume/resume.py`：把資料重播進新建好的 agent。
- `session/search/index.py`：FTS5 查詢與向量搜尋。
- `session/search/embedding.py`：model2vec / sentence-transformer / API
  provider 的 embeddings。
- `core/memory/`：記憶的筆記、它們怎麼回來，以及有改動時怎麼告訴模型；`core/slips/` 與
  `core/conversation/slips.py` 放置只有模型讀得到的文字。
- `core/compact/manager.py`：使用 atomic-splice 技巧的 `CompactManager`。
  見 [impl-notes/non-blocking-compaction](../impl-notes/non-blocking-compaction.md)。

Embedding provider（`kt embedding`）：

- **model2vec**（預設，不需要 torch；預設集包含 `@tiny`、
  `@best`、`@multilingual-best` 等）
- **sentence-transformer**（需要 torch）
- **api**（外部 embedding 端點，例如 jina-v5-nano）

## 因此你可以做什麼

- **從任何地方恢復。** `kt resume` / `kt resume --last` 可以接回數小時前
  被中斷的工作階段。
- **搜尋工作階段。** `kt search <session> <query>`：支援 FTS、語意、
  hybrid 或自動偵測模式。
- **agent 端 RAG。** agent 在回合中呼叫 `search_history`，取回相關過去事件，
  然後帶著這些上下文繼續。
- **長時間 ambient 執行。** 一隻連跑數天的生物不會撞上上下文牆：壓縮會讓
  滾動摘要一直維持在最新 N 個回合之上。
- **跨工作階段歷史。** 更進階的設定可以從 config 拉出 session store 路徑，
  讓相關生物共用同一份儲存。

## 不要被它框住

工作階段持久化是 opt-out（`--no-session`）。embeddings 是 opt-in。
壓縮則是每隻生物各自 opt-out。生物完全可以不使用這些功能：歷史搜尋是方便性，
不是必要條件。

## 另見

- [impl-notes/session-persistence](../impl-notes/session-persistence.md)：雙儲存細節。
- [impl-notes/non-blocking-compaction](../impl-notes/non-blocking-compaction.md)：atomic-splice 演算法。
- [reference/cli.md：kt embedding, kt search, kt resume](../../reference/cli.md)：指令介面。
- [guides/history-search.md](../../guides/history-search.md)：實作指南。
