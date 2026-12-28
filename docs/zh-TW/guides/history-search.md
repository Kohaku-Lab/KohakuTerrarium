---
title: 歷史搜尋
summary: "用關鍵字或意思找出任何一段對話裡說過的話：在網頁、命令列，或讓生物自己找。"
tags:
  - guides
  - history
  - embedding
---

# 歷史搜尋

「上禮拜那個檔案叫什麼？」一段對話裡說過和做過的，全都搜得到。

- **所有對話**：**歷史**頁上的搜尋，或 `Ctrl+K`。搜標題、摘要，以及你和生物說過的話。
- **一段對話**：**歷史** → **檢視** → [**搜尋**](inspector.md#find)。還會搜工具回傳的內容，也能依意思搜。
- **讓生物找**：直接請它找。它的工具 `search_history` 找得到壓縮之前它自己或隊友講過的話。

<img class="when-light" src="../pictures/history-search-light.webp#gh-light-mode-only" alt="在歷史裡搜「3 a.m.」：用說過的話找到那段對話，旁邊有檢視和繼續" width="536">
<img class="when-dark" src="../pictures/history-search-dark.webp#gh-dark-mode-only" alt="在歷史裡搜「3 a.m.」：用說過的話找到那段對話，旁邊有檢視和繼續" width="536">

用關鍵字搜馬上就能用。依意思搜要用一個小模型建索引，KT 已經附了。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 搜尋存下的對話 | **歷史** → **檢視** → **搜尋** | | `kt history search <session> <query>` |
| 建依意思搜尋用的索引 | **歷史** → **檢視** → **搜尋** → **建立向量索引** | | `kt history index <session>` |
| 選生物用的嵌入模型 | **Studio** → 該生物 → **更多設定** → **找以前說過的話** | | 生物設定的 `history.embedding` |
| 讓生物自己搜 | 直接請它找；它的工具是 `search_history` | 相同 | |

<a id="從-cli-搜尋"></a>

## 在命令列搜尋

```bash
kt history search "fix the login" "auth bug"                # 自動選擇（有向量時兩種一起用，否則用關鍵字）
kt history search "fix the login" "auth bug" --mode fts     # 只用關鍵字
kt history search "fix the login" "auth bug" --mode semantic
kt history search "fix the login" "auth bug" --mode hybrid
kt history search "fix the login" "auth bug" --agent swe -k 5
kt history search "fix the login" "auth bug" --type tool_result --tool bash
```

搜尋方式：

- **`fts`**：關鍵字，最快，不用向量。每個詞都有的排前面，只中一部分的排後面。引號讓幾個詞連在一起。中日韓文只寫句子一部分也行。
- **`semantic`**：依意思搜，要先建向量。適合換過說法的內容。
- **`hybrid`**：兩種一起、合併排名。
- **`auto`**：能用什麼就用什麼。

`-k` 設結果上限。`--agent` 只搜一隻生物，`--type`（可重複）只搜某種事件，`--tool` 只搜某個工具的呼叫和結果。

<a id="從-agent-搜尋"></a>

## 讓生物自己搜尋

內建工具 `search_history` 用同一套搜尋：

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

生物用它搜**目前這段**對話，找自己或隊友講過什麼，不用另外架東西。

`search_memory` 是舊名字。用舊名寫的設定、權限和以前的對話都還能用；模型只看得到新名字。

索引沒做完時，搜尋最多等 30 秒，先用做好的部分回答並說做了多少。其餘在背景繼續，重啟後接著做。`fts` 從不用載模型。模型失敗或太慢時，`auto` 和 `hybrid` 改用關鍵字並說明；指定 `semantic` 時回錯誤，網頁上則改用關鍵字並附 `warning`。還沒跑完的模型呼叫不會重複叫，在它結束前之後的搜尋都用關鍵字。模型再慢也不會卡住讀紀錄、寫紀錄和關掉團隊。

工具參數（實際寫法看 `tool_format`，這裡用 bracket 格式）：

```
[/search_history]
@@query=auth bug
@@mode=hybrid
@@k=5
@@agent=swe
[search_history/]
```

每個結果會附前後事件（`before`、`after`，預設各 1、最多 10）；`k` 預設 5、最多 50。工具呼叫和結果只佔一行：工具、主要參數、狀態、長度和找到的文字；`full` 顯示全部。`types`、`tool`、`rounds`（`7`、`5-9`、`5-`、`-9`）先縮小範圍，再排名。

### 從搜尋結果往前後讀

把結果裡的 anchor 交給 `search_history(anchor=..., before=3, after=3)` 就能看前後。再用旁邊事件的 anchor 往前往後；很長的事件用同一個 anchor 和回傳的 `next_offset` 分段讀。

- `scope="selected"`（預設）：沿著那個結果所在的分支。不知道屬於哪個分支的事件會跳過；要看這種事件本身，得用 `raw`。
- `scope="raw"`：按實際發生順序讀同一隻生物的事件，含其他分支，並附上當時的輪次和分支。用關鍵字或意思搜尋時仍然只搜目前分支。

以前的搜尋動作和結果不會出現在結果裡。只搜了一部分時會說。

要搜對話以外的資料，自己寫工具，或寫會查資料庫的[外掛](plugins.md)。

<a id="embedding-供應商"></a>

## 嵌入向量從哪裡來

有三種，選合適的：

| 供應商 | 需要什麼 | 說明 |
|---|---|---|
| `model2vec` | 只要 NumPy | 很快、最好裝。適合用詞相近的搜尋，長文比較弱。 |
| `sentence-transformer` | `torch` | 比較慢，但更懂意思，能用 GPU。 |
| `api` | 網路和金鑰 | 用相容 OpenAI 的線上服務。最準，但每次要錢。 |
| `auto`（預設） |（無）| 用隨 KT 裝的 `model2vec`；沒有就用 `sentence-transformer`，都沒有就只用關鍵字。不會用付費服務。 |

可用的簡短模型名稱如下。供應商沒有的名稱會出錯：

- `model2vec`：`@tiny`（約 2 MB）、`@base`（8 MB）、`@retrieval`（為搜尋而做）、`@best`、`@multilingual`（101 種語言）、`@multilingual-best`（51 種語言，沒有選擇時用它）、`@science`（論文）。
- `sentence-transformer`：`@tiny`、`@small`、`@base`（沒有選擇時用它）、`@nomic`、`@gemma`、`@multilingual`（70 多種語言）。
- `api`：服務自己的模型名稱；沒有選擇時用 `text-embedding-3-small`。

也可以寫 Hugging Face 上的模型路徑。

## 建立索引

```bash
kt history index "fix the login"
```

自己選：

```bash
kt history index "fix the login" \
  --provider sentence-transformer \
  --model @nomic \
  --dimensions 384
```

有些模型可以用 `--dimensions` 把向量縮短，索引就會比較小。

再跑一次 `kt history index` 只處理新內容。

建向量和搜尋都不寫進紀錄檔，執行中也一樣：索引是對話旁 `.kt-search` 裡的獨立檔案。舊格式的對話不會因此轉換，在新檔裡繼續後也沿用同一個索引。舊版寫在紀錄檔裡的向量會沿用。

## 在生物裡設定歷史搜尋

```yaml
history:
  embedding:
    provider: model2vec       # 或 sentence-transformer、api、auto
    model: "@retrieval"      # 上面的簡短名稱，或 Hugging Face 路徑
```

以前寫在 `memory:` 底下的 `embedding` 也還能用。

搜尋時順便更新這隻生物的索引；關鍵字搜尋不需要嵌入模型。

<a id="哪些內容可搜尋"></a>

## 搜得到什麼

目前這個分支裡的（跟接著做時看到的分支一樣）：你講的話、AI 的回答、工具呼叫和結果、觸發器的內容、sub-agent 的任務和輸出、頻道裡的話。背景工作晚到的結果也會收進去。每一項是一個「區塊」，按輪分組。

每個結果（`SearchResult`）有：

- `content`：找到的文字
- `agent`：哪隻生物的
- `block_type`：`user` / `text` / `tool_call` / `tool_result` / `trigger` / `channel` / `subagent`
- `round_num`、`block_num`：大致在對話的哪裡（只是分組編號，不是精確的位置）
- `score`：有多符合
- `ts`：時間

## 重建對話的搜尋索引

先關掉所有在用這段對話的程式。重建的是整段對話，不能只重建一隻生物：

```bash
kt history rebuild SESSION
kt history rebuild SESSION --dry-run
kt history rebuild SESSION --vectors drop
kt history rebuild SESSION --vectors rebuild --provider sentence-transformer --model @base
```

已經有向量時，它會問你（或用參數指定）：重算（可能要下載模型或花錢），或丟掉舊的（重建前不能依意思搜尋）。沒有向量時只重建關鍵字索引，嵌入設定保留。

重建後結果位置會正確，以前漏掉的也找得到。只包含目前分支，所以可能比舊索引小。對話、分支和檔案都不變。對話讀不出來或格式不支援時，在動索引前就停。

它先備份並檢查，再重建；備份裡有原本的索引，對話旁的索引另外複製成旁邊的 `.search` 檔。舊格式對話會先轉換：舊檔原樣當備份，之後用新檔，指令會講它的名稱。中途失敗的話，**在重建成功或還原備份前不要打開這段對話**：索引可能只做一半，打開和搜尋時不一定看得出來。程式中途被關掉也一樣。請留著備份，不要自己刪 WAL 和 SHM 檔。

平常不用重建。第一次搜尋會自動在對話旁建索引。舊版寫在紀錄檔裡的索引留著，也佔空間；重建才收回。切分支不用動索引。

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

- **`No vectors in index`。** 你用了 `--mode semantic` 但還沒建向量。先跑 `kt history index`，或改用 `--mode fts`。
- **`kt history index` 很慢。** `sentence-transformer` 預設用 CPU。裝支援 CUDA 的 torch，或改用 `model2vec`。
- **裝不起來。** `model2vec` 哪裡都能用。`sentence-transformer` 需要 `torch`；`api` 只要服務位址和金鑰（`base_url`、`api_key_env`）。
- **`hybrid` 結果太雜。** 把 `-k` 調小；找換過說法的用 `semantic`，找一字不差的用 `fts`。
- **該有的找不到。** 看有沒有提示索引沒做完，也看是不是在別的分支：只搜目前分支。工具結果只搜前 50,000 字。

## 延伸閱讀

- [生物的記憶](../concepts/modules/history-and-compaction.md#生物的記憶)：生物自己記下的東西，不用搜尋。
- [對話](sessions.md)：對話存在哪、怎麼接著做。
- [外掛](plugins.md)：每次叫模型前自動查資料（`pre_llm_call`）。
- [命令列參考](../reference/cli.md)：`kt history index`、`kt history search`、`kt history rebuild` 的選項。
- [概念：歷史與壓縮](../concepts/modules/history-and-compaction.md)：為什麼這樣設計。
