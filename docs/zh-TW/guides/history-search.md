---
title: 歷史搜尋
summary: 對工作階段歷史做關鍵字與向量搜尋、選擇 embedding 供應商，以及常見檢索模式。
tags:
  - guides
  - history
  - embedding
---

# 歷史搜尋

給想要搜尋過去工作階段事件的讀者：無論是從 CLI、從 Python，還是讓 agent 在執行時自己查。

工作階段的事件日誌，同時也是一個小型的本機知識庫。替它建立搜尋索引後，你會得到 FTS 關鍵字搜尋（免費、快速）、語意搜尋（需要 embedder），以及融合關鍵字與語意排名的混合搜尋。Agent 也可以透過內建的 `search_history` 工具，查詢目前工作階段的歷史。

概念先讀：[歷史與壓縮](../concepts/modules/history-and-compaction.md)、[工作階段](sessions.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 搜尋已保存的工作階段 | **歷史** → **檢視** → **搜尋** | | `kt search <session> <query>` |
| 建立依意思搜尋用的索引 | **歷史** → **檢視** → **搜尋** → **建立嵌入向量** | | `kt embedding <session>` |
| 選擇生物用的嵌入模型 | **Studio** → 該生物 → **歷史搜尋 / 嵌入** | | 生物設定的 `history.embedding` |
| 讓生物自己搜尋 | 直接請它找；它的工具是 `search_history` | 相同 | |

## 哪些內容可搜尋

目前選中分支的使用者輸入、assistant 文字、工具呼叫、工具結果、trigger 內容、子代理的任務與輸出、頻道訊息，都是可搜尋的「區塊」。區塊會依輪次分組。

搜尋會回傳 `SearchResult` 紀錄，包含：

- `content`：命中的文字
- `agent`：由哪隻生物產生
- `block_type`：`user` / `text` / `tool_call` / `tool_result` / `trigger` / `channel` / `subagent`
- `round_num`, `block_num`：在工作階段中的位置
- `score`：命中品質
- `ts`：時間戳記

## Embedding 供應商

共有三種供應商，選一個符合你環境的：

| Provider | 需要什麼 | 說明 |
|---|---|---|
| `model2vec` | 不需要 torch、純 NumPy | 極快，安裝最精簡。對接近關鍵字的檢索品質不錯，但長文本語意搜尋較弱。 |
| `sentence-transformer` | `torch` | 較慢，但語意品質強很多。也適合 GPU。 |
| `api` | 網路 + API key | 相容 OpenAI 的遠端 embedder。品質最好，但按次計費。 |
| `auto`（預設） |（無）| `model2vec`，它隨 KT 一起安裝；沒有它就用 `sentence-transformer`，兩者都沒有就只用關鍵字。不會用到付費服務。 |

預設集的模型名稱。每個名稱屬於一個 provider，provider 沒有的名稱會出錯：

- `model2vec`：`@tiny`（約 2 MB）、`@base`（8 MB）、`@retrieval`（為搜尋而做）、`@best`、
  `@multilingual`（101 種語言）、`@multilingual-best`（51 種語言，沒有選擇時用它）、`@science`（論文）。
- `sentence-transformer`：`@tiny`、`@small`、`@base`（沒有選擇時用它）、`@nomic`、`@gemma`、
  `@multilingual`（70 多種語言）。
- `api`：服務自己的模型名稱；沒有選擇時用 `text-embedding-3-small`。

你也可以直接傳入 Hugging Face 路徑。

## 建立索引

```bash
kt embedding "fix the login"
```

指定明確選項：

```bash
kt embedding "fix the login" \
  --provider sentence-transformer \
  --model @nomic \
  --dimensions 384
```

`--dimensions` 是 Matryoshka truncation：如果模型支援，可用它在執行時直接縮小向量維度。

增量建立：再次執行 `kt embedding` 時，只會索引新增事件。

向量寫在工作階段檔案裡。舊格式的工作階段會先轉換，舊檔保持原樣。一般搜尋已儲存的工作階段時
不會寫入工作階段檔案，索引是工作階段旁邊 `.kt-search` 裡單獨的檔案。

## 重建工作階段的搜尋索引

先關閉使用這個工作階段的**所有讀寫程序**，包括外部程序。重建的是整個工作階段，不是
個別 agent：

```bash
kt history rebuild SESSION
kt history rebuild SESSION --dry-run
kt history rebuild SESSION --vectors drop
kt history rebuild SESSION --vectors rebuild --provider sentence-transformer --model @base
```

已有向量時必須明確選擇（參數或互動提示）：重新計算 embedding，可能會下載模型或產生 API
費用；或捨棄舊向量，在重新建立之前沒有語意檢索。沒有向量時預設只重建關鍵字索引，並保留
embedding 設定。

重建會補回事件的實際位置，以及舊規則漏掉的內容。它沿用目前選取的分支，所以舊的全分支
索引範圍可能變小。原始事件、分支譜系與外部 artifacts 都不會改變。來源缺失、事件無法讀取
或不支援的封存格式，會在換掉索引之前就被拒絕。

指令會先建立驗證過的 SQLite 備份，包含舊索引與已提交的 WAL 資料，再在原檔案裡重建。若更新
開始後失敗，索引與 embedding 設定可能不一致。**在重建成功或還原備份之前，不要開啟這個工作
階段。** 恢復與一般搜尋不保證能發現或修復只重建了一半的索引；程序中斷而來不及回報錯誤時也
一樣。請保留備份，不要手動刪除 WAL/SHM 檔案。

一般搜尋不需要這些步驟。舊版本的索引會在第一次搜尋時自動替換：先從事件建立新索引，再在
背景移除舊索引。舊文字的空間會用於新資料，但檔案不會自行變小，舊向量的部分空間也仍被佔用；
重建會全部收回。切換分支不需要改動索引。

## 從 CLI 搜尋

```bash
kt search "fix the login" "auth bug"                # auto 模式（若已有向量則 hybrid，否則 fts）
kt search "fix the login" "auth bug" --mode fts     # 僅關鍵字
kt search "fix the login" "auth bug" --mode semantic
kt search "fix the login" "auth bug" --mode hybrid
kt search "fix the login" "auth bug" --agent swe -k 5
kt search "fix the login" "auth bug" --type tool_result --tool bash
```

模式：

- **`fts`**：在 FTS5 上跑 BM25。不需要 embedding。最快。先列出包含所有詞的區塊，再列出包含部分詞的區塊；引號讓詞保持相連。中日韓句子的一部分也能命中。
- **`semantic`**：純向量相似度。需要索引。適合同義改寫。
- **`hybrid`**：融合關鍵字與向量檢索的排名（Reciprocal Rank Fusion）。
- **`auto`**：自動選擇該工作階段支援的最完整模式。

`-k` 用來限制結果數量。`--agent` 可把搜尋範圍限制在生態瓶工作階段中的單一生物，`--type`（可重複）限制事件類型，`--tool` 限制為某個工具的呼叫與結果。

## 從 agent 搜尋

內建的 `search_history` 工具，把同一套搜尋引擎暴露給 controller：

```yaml
# creatures/my-agent/config.yaml
tools:
  - read
  - write
  - search_history
history:
  embedding:
    provider: model2vec
    model: "@base"
```

當 LLM 呼叫 `search_history` 時，工具會對 *目前* 工作階段的索引執行搜尋。Agent 不需要額外搭 RAG 架構，就能查出自己（或隊友）在前幾輪說過什麼。

`search_memory` 是這個工具的舊名。使用舊名的設定、權限清單和已錄製的工作階段
都繼續有效；模型只會看到新名稱。

搜尋最多等待索引 30 秒，然後用已索引的部分回答並說明比例。索引在背景繼續，
搜尋被取消時也一樣，重啟後從中斷處接著做。`fts` 從不載入模型。模型失敗或太慢時，`auto` 和
`hybrid` 改用關鍵字並說明；明確指定 `semantic` 時則回傳錯誤，網頁上的搜尋則改用關鍵字並附上
`warning`。還在執行的模型呼叫不會重複：在它結束之前，後面的搜尋都用關鍵字。

工具參數（形狀；實際語法取決於你的 `tool_format`，下面以 bracket 格式示範）：

```
[/search_history]
@@query=auth bug
@@mode=hybrid
@@k=5
@@agent=swe
[search_history/]
```

每個命中都顯示在前後事件之間（`before` 和 `after`，預設各 1 個，最多 10 個）；`k` 預設 5，最多 50。工具呼叫或
結果只佔一行：工具、主要參數、狀態、長度和命中的文字；`full` 顯示全部。
`types`、`tool` 和 `rounds`（`7`、`5-9`、`5-`、`-9`）縮小搜尋範圍，並先於排名生效。

### 從搜尋結果往前後讀

把結果中的 anchor 傳給 `search_history(anchor=..., before=3, after=3)`。用相鄰
事件的 anchor 繼續往前後讀；長事件則用同一個 anchor、scope 和回傳的
`next_offset` 分段讀取。

- `scope="selected"`（預設）沿著 anchor 保存的分支讀取。
- `scope="raw"` 讀取同一 agent 實際相鄰的事件，包括其他分支。

先前的搜尋及其結果不會成為命中。只搜尋了部分歷史時會有提示。

如果你要對 *外部* 資料源做 RAG，請自己做一個 custom tool，或做一個會呼叫向量資料庫的 [plugin](plugins.md)。

## 在生物裡設定歷史搜尋

```yaml
history:
  embedding:
    provider: model2vec       # 或 sentence-transformer、api、auto
    model: "@retrieval"      # preset 或 HF 路徑
```

寫在 `memory:` 底下的 `embedding` 是這些設定的舊位置，讀法相同。

搜尋會視需要更新目前 agent 的索引；FTS 不需要 embedding 供應商。

## 用程式檢查

```python
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.source_events import sourced_events

store = SessionStore("~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr")
index = HistoryIndex(store.path, store=store)

index.index_events("swe", sourced_events(store, "swe"))
results = index.search("refactor", mode="fts", k=5)
for r in results:
    print(r.agent, r.source_ref, r.content[:120])

index.close()
store.close()
```

## 疑難排解

- **`No vectors in index`。** 你用了 `--mode semantic`，但還沒先執行 `kt embedding`。請先建立索引，或改用 `--mode fts`。
- **`kt embedding` 很慢。** `sentence-transformer` 預設是 CPU-bound。請安裝支援 CUDA 的 torch，或改用 `model2vec`。
- **Provider 安裝失敗。** `kt embedding --provider model2vec` 沒有 native 依賴，在哪裡都能跑。`sentence-transformer` 需要 `torch`；`api` 只需要相容 OpenAI 的位址與金鑰（`base_url`、`api_key_env`）。
- **Hybrid 模式結果很多雜訊。** 把 `-k` 調低；如果查詢很多改寫語句，偏向用 `semantic` 而不是 `hybrid`；如果查的是精確片語，偏向用 `fts`。
- **缺少命中。** 查看是否提示索引尚未完成，並檢查選中的分支：不會搜尋其他分支。工具結果只搜尋前 50,000 個字元。

## 延伸閱讀

- [生物的記憶](../concepts/modules/history-and-compaction.md#生物的記憶)：生物自己保存的筆記，不需要搜尋。
- [工作階段](sessions.md)：歷史搜尋建立在 `.kohakutr` 格式之上。
- [外掛](plugins.md)：seamless-memory 外掛模式（`pre_llm_call` 檢索）。
- [參考 / CLI](../reference/cli.md)：`kt embedding`、`kt search`、`kt history rebuild` 的旗標。
- [概念 / 歷史與壓縮](../concepts/modules/history-and-compaction.md)：背後的設計理由。
