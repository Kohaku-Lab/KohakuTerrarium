---
title: 歷史搜尋
summary: 用關鍵字或意思搜尋以前的對話：在網頁、命令列、Python，或讓生物自己找。
tags:
  - guides
  - history
  - embedding
---

# 歷史搜尋

這一頁說明怎麼搜尋以前的對話：在網頁、命令列、Python 裡，或讓生物自己找。

工作階段裡說過和做過的事都可以搜尋。用關鍵字搜尋不需要設定，又快又免費；用意思搜尋要先建立嵌入向量；也可以兩種一起用。生物用內建的 `search_history` 工具搜尋它自己這個工作階段。

相關的概念：[歷史與壓縮](../concepts/modules/history-and-compaction.md)、[工作階段](sessions.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 搜尋已保存的工作階段 | **歷史** → **檢視** → **搜尋** | | `kt search <session> <query>` |
| 建立依意思搜尋用的索引 | **歷史** → **檢視** → **搜尋** → **建立向量索引** | | `kt embedding <session>` |
| 選擇生物用的嵌入模型 | **Studio** → 該生物 → **記得什麼** → **歷史搜尋 / 向量索引** | | 生物設定的 `history.embedding` |
| 讓生物自己搜尋 | 直接請它找；它的工具是 `search_history` | 相同 | |

<a id="哪些內容可搜尋"></a>

## 搜尋得到什麼

目前這個分支裡的這些內容：你說的話、AI 的回答、工具呼叫和結果、觸發器的內容、子代理的任務和輸出、頻道裡的話。每一項是一個「區塊」，依輪次分組。

每個結果（`SearchResult`）有：

- `content`：找到的文字
- `agent`：哪隻生物的
- `block_type`：`user` / `text` / `tool_call` / `tool_result` / `trigger` / `channel` / `subagent`
- `round_num`、`block_num`：在工作階段裡的位置
- `score`：有多符合
- `ts`：時間

<a id="embedding-供應商"></a>

## 嵌入向量從哪裡來

有三種，選適合你的：

| 供應商 | 需要什麼 | 說明 |
|---|---|---|
| `model2vec` | 只要 NumPy | 非常快，也最容易安裝。適合用詞相近的搜尋，很長的文字比較弱。 |
| `sentence-transformer` | `torch` | 比較慢，但更懂意思，也能用 GPU。 |
| `api` | 網路和金鑰 | 用相容 OpenAI 的線上服務。最準，但每次都要付費。 |
| `auto`（預設） |（無）| 用隨 KT 安裝的 `model2vec`；沒有就用 `sentence-transformer`，都沒有就只用關鍵字。不會用到付費服務。 |

可以用的簡短模型名稱如下。供應商沒有的名稱會出錯：

- `model2vec`：`@tiny`（約 2 MB）、`@base`（8 MB）、`@retrieval`（為搜尋而做）、`@best`、
  `@multilingual`（101 種語言）、`@multilingual-best`（51 種語言，沒有選擇時用它）、`@science`（論文）。
- `sentence-transformer`：`@tiny`、`@small`、`@base`（沒有選擇時用它）、`@nomic`、`@gemma`、
  `@multilingual`（70 多種語言）。
- `api`：服務自己的模型名稱；沒有選擇時用 `text-embedding-3-small`。

也可以寫 Hugging Face 上的模型路徑。

## 建立索引

```bash
kt embedding "fix the login"
```

自己選擇：

```bash
kt embedding "fix the login" \
  --provider sentence-transformer \
  --model @nomic \
  --dimensions 384
```

有些模型可以用 `--dimensions` 把向量縮短，索引就會比較小。

再執行一次 `kt embedding` 時，只處理新的內容。

建立向量和搜尋都不會寫入工作階段檔案，執行中也一樣：索引是工作階段旁邊 `.kt-search` 裡
單獨的檔案。舊格式的工作階段不會因此轉換，在新檔裡繼續後也沿用同一個索引。舊版寫在工作
階段檔案裡的向量會被沿用。

## 重建工作階段的搜尋索引

先關掉所有正在用這個工作階段的程式。重建的是整個工作階段，不能只重建一隻生物：

```bash
kt history rebuild SESSION
kt history rebuild SESSION --dry-run
kt history rebuild SESSION --vectors drop
kt history rebuild SESSION --vectors rebuild --provider sentence-transformer --model @base
```

已經有向量時，它會問你（或用參數指定）：重新計算，可能要下載模型或付費；或丟掉舊的，重新建立之前不能用意思搜尋。沒有向量時，只重建關鍵字索引，嵌入的設定會留著。

重建之後，結果的位置會正確，以前漏掉的內容也找得到。它只包含目前的分支，所以可能比舊的索引小。對話、分支和檔案都不會變。工作階段讀不出來或格式不支援時，會在動到索引之前就停下。

它會先備份並檢查，再重建。舊格式的工作階段會先轉換：舊檔保持原樣，就是備份，之後用新檔，命令會說出它的名字。如果中途失敗，**在重建成功或還原備份之前，不要打開這個工作階段**：索引可能只做了一半，打開和搜尋時不一定看得出來。程式中途被關掉時也一樣。請留著備份，不要自己刪除 WAL 和 SHM 檔案。

平常不需要重建。第一次搜尋會自動在工作階段旁邊建立索引。舊版寫在工作階段檔案裡的索引會留著，也會佔空間；重建才會收回。切換分支不需要動索引。

<a id="從-cli-搜尋"></a>

## 在命令列搜尋

```bash
kt search "fix the login" "auth bug"                # 自動選擇（有向量時兩種一起用，否則用關鍵字）
kt search "fix the login" "auth bug" --mode fts     # 只用關鍵字
kt search "fix the login" "auth bug" --mode semantic
kt search "fix the login" "auth bug" --mode hybrid
kt search "fix the login" "auth bug" --agent swe -k 5
kt search "fix the login" "auth bug" --type tool_result --tool bash
```

搜尋方式：

- **`fts`**：關鍵字，最快，不需要向量。每個詞都有的排前面，只有一部分的排後面。用引號讓幾個詞連在一起。中日韓文字可以只寫句子的一部分。
- **`semantic`**：依意思搜尋，需要先建立向量。適合換了說法的內容。
- **`hybrid`**：兩種一起用，合併排名。
- **`auto`**：能用什麼就用什麼。

`-k` 設定最多幾個結果。`--agent` 只搜尋一隻生物，`--type`（可以寫好幾次）只搜尋某種事件，`--tool` 只搜尋某個工具的呼叫和結果。

<a id="從-agent-搜尋"></a>

## 讓生物自己搜尋

內建的工具 `search_history` 用的是同一套搜尋：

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

生物用它搜尋**現在這個**工作階段，找出自己或隊友以前說過什麼，不需要另外架設什麼。

`search_memory` 是它的舊名稱。用舊名稱寫的設定、權限和以前的工作階段都還能用；模型只看得到新的名稱。

索引還沒做完時，搜尋最多等 30 秒，然後先用做好的部分回答，並說明做了多少。其餘的在背景繼續做，重新啟動後從中斷的地方接著做。`fts` 從來不用載入模型。模型失敗或太慢時，`auto` 和 `hybrid` 改用關鍵字並說明；指定 `semantic` 時會回傳錯誤，網頁上則改用關鍵字，並附上 `warning`。

工具的參數（實際寫法看 `tool_format`，這裡用 bracket 格式）：

```
[/search_history]
@@query=auth bug
@@mode=hybrid
@@k=5
@@agent=swe
[search_history/]
```

每個結果會連同前後的事件一起顯示（`before` 和 `after`，預設各 1 個，最多 10 個）；`k` 預設 5，最多 50。工具呼叫和結果只佔一行：工具、主要參數、狀態、長度和找到的文字；`full` 顯示全部。`types`、`tool` 和 `rounds`（`7`、`5-9`、`5-`、`-9`）縮小搜尋的範圍。

### 從搜尋結果往前後讀

把結果裡的 anchor 交給 `search_history(anchor=..., before=3, after=3)`，就能看前後的內容。再用旁邊事件的 anchor 繼續往前或往後；很長的事件用同一個 anchor 和回傳的 `next_offset` 分段讀。

- `scope="selected"`（預設）：沿著那個結果所在的分支。
- `scope="raw"`：依實際發生的順序，其他分支也包括在內。

以前搜尋的動作和結果不會出現在結果裡。只搜尋了一部分時會說明。

要搜尋工作階段以外的資料，請自己寫一個工具，或寫一個會查資料庫的[外掛](plugins.md)。

## 在生物裡設定歷史搜尋

```yaml
history:
  embedding:
    provider: model2vec       # 或 sentence-transformer、api、auto
    model: "@retrieval"      # 上面的簡短名稱，或 Hugging Face 路徑
```

以前寫在 `memory:` 底下的 `embedding` 也還能用。

搜尋時會順便更新這隻生物的索引；用關鍵字搜尋不需要嵌入模型。

<a id="用程式檢查"></a>

## 在 Python 裡搜尋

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

- **`No vectors in index`。** 你用了 `--mode semantic`，但還沒有建立向量。先執行 `kt embedding`，或改用 `--mode fts`。
- **`kt embedding` 很慢。** `sentence-transformer` 預設用 CPU。安裝支援 CUDA 的 torch，或改用 `model2vec`。
- **裝不起來。** `model2vec` 在哪裡都能用。`sentence-transformer` 需要 `torch`；`api` 只需要服務的位址和金鑰（`base_url`、`api_key_env`）。
- **`hybrid` 的結果太雜。** 把 `-k` 調小；要找換了說法的內容用 `semantic`，要找一字不差的用 `fts`。
- **該有的找不到。** 看看有沒有提示索引還沒做完，也確認是不是在別的分支：搜尋只看目前的分支。工具結果只搜尋前 50,000 個字。

## 延伸閱讀

- [生物的記憶](../concepts/modules/history-and-compaction.md#生物的記憶)：生物自己記下的東西，不需要搜尋。
- [工作階段](sessions.md)：對話存在哪裡、怎麼恢復。
- [外掛](plugins.md)：在每次呼叫模型之前自動查資料（`pre_llm_call`）。
- [命令列參考](../reference/cli.md)：`kt embedding`、`kt search`、`kt history rebuild` 的選項。
- [概念：歷史與壓縮](../concepts/modules/history-and-compaction.md)：為什麼這樣設計。
