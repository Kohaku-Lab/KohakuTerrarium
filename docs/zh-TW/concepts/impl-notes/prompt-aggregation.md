---
title: 提示詞聚合
summary: 框架在一輪裡加入什麼、依什麼順序，以及在什麼條件下加入。
tags:
  - concepts
  - impl-notes
  - prompt
---

# 提示詞聚合

## 這要解決的問題

agent 的「系統提示詞」不是一個字串，甚至不只是一份內容。每一輪有兩樣東西會送到模型：

1. 組裝好的系統提示詞，以及
2. 原生工具 schema，由供應商另外傳送。

對有 20 個可呼叫項目的生物來說，schema 是比較大的那一半。只看提示詞的計算，量到的是比較小的那一半。

兩者都由框架負責。它加入的是生物作者無從得知的一切：工具如何派發、背景工作代表什麼、現在有哪些頻道、送達的訊息如何標記。生物自己負責的是「它是誰」。

## 主導的規則

**框架的每個區段都有條件，主題不存在的區塊就不輸出。** 不適用的區塊比缺少的區塊更糟，因為它教給模型錯的東西：對使用原生函式呼叫的生物講呼叫語法，或對沒有頻道的生物講頻道禮儀。

## 曾考慮的方案

- **手寫提示詞。** 很脆弱，每加一個工具就會壞。
- **永遠附上完整文件。** 完整但負擔不起：光是工具文件就有數萬 token。
- **按需載入。** 只附名稱與描述，其餘讓 agent 用 `info` 取得。這是業界「逐步揭露」的做法，也就是 `standard` 模式。
- **每個工具各自選擇。** 取捨並非對每個工具都相同：有三個互相影響的策略標記的工具值得內嵌，讀檔工具則不必。

## 實際的做法

### 三個層級，依生物與工具選擇

`tool_doc_mode` 決定預設，`tools:` 的項目可以覆寫。

| 模式 | 描述 | 用法層 | 參數 schema |
| --- | --- | --- | --- |
| `brief` | 有 | 無 | 有，去掉說明文字；第一次使用前要先讀 `info` |
| `standard`（預設） | 有 | 無 | 有，完整 |
| `full` | 有 | **內嵌** | 有，完整 |

層級直接對應到文件檔案。`builtin_skills/` 裡的每個檔案以 `## Reference` 分開：上面是 `full` 會內嵌的**用法**層，下面在任何模式都只能透過 `info` 取得。

```yaml
tool_doc_mode: standard          # creature default

tools:
  - { name: read,       type: builtin }
  - { name: multi_edit, type: builtin, doc_mode: full }
```

### 區段的順序與條件

`prompt/aggregator.py:prompt_sections` 依固定順序輸出這些區段，讓供應商端的提示詞快取看到穩定的前綴：

| # | 區段 | 輸出條件 |
| --- | --- | --- |
| 1 | 生物的基礎提示詞 | 一律 |
| 2 | `## Presenting your answer` | 有外掛透過 `presentation_contribution()` 回傳內容 |
| 3 | `## Execution model` | `include_hints_in_prompt`，且有可見的工具或 sub-agent；見下文 |
| 4 | `## Untrusted content` | `include_hints_in_prompt` |
| 5 | `## Available Functions` | `tool_format != "native"` |
| 6 | `## Function Documentation` | 有工具的層級為 `full` |
| 7 | `## Tool guidance` | 有工具回傳 `prompt_contribution()` |
| 8 | 外掛貢獻 | 已註冊的外掛回傳內容 |
| 9 | `## Skills` | skill registry 不是空的 |
| 10 | `## Calling functions` | `tool_format != "native"` |
| 11 | `## Output format` | `include_hints_in_prompt` 且 `tool_format != "native"` |
| 12 | 工作資料夾與作業系統，一行 | `include_hints_in_prompt`，且有在資料夾裡工作的可見工具；基礎提示詞已寫出資料夾時略去資料夾，工具在別的地點工作時略去作業系統 |
| 13 | 另一個地點 | 生物的工具在另一台電腦上工作 |
| 14 | `## The graph` | 生物能呼叫 `group_add_node`，或同 15 |
| 15 | `## Working with the group` | 生物與其他生物同在一張圖，或有頻道或 wire |
| 16 | `## Your place in the group` | 同 15：它的名字、頻道與輸出 wire |
| 17 | `## Your team` | 生物與其他生物同在一張圖 |

順序由一般到特殊：這隻生物是誰、怎麼回答、每次呼叫都適用什麼、它能做什麼，最後是屬於這段對話的部分。最後這部分每段對話都不同，所以前面的文字保持一樣，供應商的快取用得上。

每件事只在需要的地方說一次：每次呼叫都適用的寫在區段裡，某一種呼叫才需要的寫在工具上，少見的情況寫在 `## Reference` 以下。

第 14 至第 17 區段由 `terrarium/runtime_prompt.py` 產生，放在有標記包圍的區塊裡，並在每次拓樸改變時重新組合，因此不會過時。`## The graph` 說明團隊是什麼（一張成員彼此平等的圖，沒有唯一的上層），以及什麼時候用訊息、頻道或輸出 wire。單獨的生物只要能開別的生物就有這一段，因為它在有團隊之前就要決定要不要組團隊；開不了生物的，單獨時在這幾段花費零位元組。一接上線，另外三段就出現在旁邊。這些區段不重複群組工具的描述已經說明的內容；隨每個頻道或 wire 改變的部分自成一個區段，所以告知這種改變時不必重述其餘部分。

### 對話進行中的改變

供應商從對話的開頭開始快取：先是工具，再是系統提示詞，然後是訊息。所以請求一旦送出，KT 就讓那次請求的系統提示詞、固定訊息與工具清單保持原樣。每次請求之前，`core/agent/prompt/` 會詢問外掛的 `get_prompt_content`，逐個區段比較模型已經知道的內容與現在成立的內容，把差異放在最新一則訊息旁邊，使用者看不到這段文字：

- 新的或改變的區段給出全文；結束的、或恢復原樣的區段只用一行；
- 關掉、隱藏或已移除的工具用一行說明。它的 schema 留在清單裡，但呼叫它不會執行；
- schema 改變的工具，給出不同的參數；
- 新的工具在供應商支援時以附加方式給出：Anthropic 自己的 API（Claude Opus 4.8、Sonnet 5.5、Haiku 5.5、Fable 5 及以後），以及 OpenAI 的 Responses WebSocket（GPT-5.4 及以後）。供應商仍拒絕這個請求時，KT 立刻把工具放進工具清單重新送出；直到 KT 結束為止，對這個供應商與模型都直接這樣做。

兩次請求之間的多個改變合成一段附加；改了又改回來的不會產生附加。

以下情況會重新建立系統提示詞，附加內容隨之離開 context：壓縮或清除之後、`update_system_prompt(..., replace=True)`、換了模型或供應商、供應商無法附加的新工具、在供應商那裡執行的工具有改變、帶圖片的固定訊息有改變，以及間隔超過供應商的快取時間而又有改變要告知時（`llm/cache_lifetime.py`：Claude 是 5 分鐘或 1 小時，GPT-5.6 起是 30 分鐘或 12 小時，更早的 GPT 與沒有說明的供應商是 24 小時）。恢復的對話沿用儲存時的提示詞。`agent.get_system_prompt()` 與 `/system_prompt` 給出現在成立的內容；`agent.prompt_changes()` 列出已送出的提示詞還沒有的部分。

### schema 的建構

`core/tools/schemas.py` 只陳述一次框架語意，而不是每個工具各說一次：

- `run_in_background` 只出現在宣告了 `supports_background` 的工具上。直接呼叫後才發現很慢的情況，由執行中的轉背景（`core/agent/tools/dispatch.py`）處理；為背景啟動的指令也走這條路，啟動後才轉，所以模型讀得到它最初的輸出。
- sub-agent 的 context 隔離寫在 `## Execution model`，不在每個 `task` 參數裡重複。
- 工具的 `description` 上限是 160 個字元；有容易混淆的相近工具時，帶有「Not for …」一句。它是永遠載入的一層，也是模型據以選擇的欄位。

### 框架提示

`prompt/framework_hints.py` 裡有六個標準、可覆寫的區塊：`framework.execution_model`、`framework.call_syntax`、`framework.output_model`、`framework.untrusted_content`、`framework.group_model`、`framework.group_growth`。`kohaku.yaml` 的套件層級 `framework_hints:` 會併在生物層級的 `framework_hint_overrides` 之下；空字串會完全省略該區塊。

覆寫只取代區塊的文字，不取代它的條件：主題存在時區塊才會出現。`framework.group_model` 的一份覆寫同時代表 `## The graph` 和 `## Working with the group`。`## Execution model` 由幾個部分組成，每個部分只在它的主題可見時保留（已扣除外掛可見性、缺少的 renderer 與關掉的工具）：

| 部分 | 保留條件 |
| --- | --- |
| 工具結果在下一次呼叫模型時送達 | 一律（只要該區段存在） |
| 寫呼叫時只寫呼叫本身，旁邊不加別的 | `tool_format != "native"` |
| sub-agent 預設在背景執行 | 有可見的 sub-agent |
| 接受 `run_in_background` 的工具 | 有宣告 `supports_background` 的可見工具 |
| 背景工作只回報一次；說明啟動了什麼，不要輪詢或重複做 | 上面兩者之一 |
| 伺服器、監看程式與常駐程式可能永遠不會結束；要在背景啟動 | 有可在背景執行的可見工具 |
| sub-agent 呼叫的 context 是隔離的 | 有可見的 sub-agent |

`framework.execution_model` 的覆寫是原樣的文字。它取代以上所有部分，也不會再依各部分的條件拆開。

呼叫語法的範例由使用中的格式定義**產生**，不是手寫的，所以不會與 parser 接受的內容脫節。

## 維持不變的條件

- **送出過的開頭不變。** 送過一次的內容會逐位元組照樣再送，直到提示詞重新建立（`tests/integration/creature/test_sent_prompt.py`）。
- **具確定性。** 相同的設定、registry 與外掛集合，產生逐位元組穩定的提示詞。
- **兩份內容不重複。** 供應商已經以 schema 傳送的東西，不在文字裡再說一次。
- **條件是雙向的。** 每個區段的出現*與*不出現，都在 `tests/unit/prompt/test_aggregator.py` 中斷言。
- **有預算。** 參考生物的框架內容超過目標時，`tests/integration/creature/test_prompt_budget.py` 會讓建置失敗。
- **文件不會脫節。** `tests/unit/test_tool_doc_shape.py` 斷言每個工具類別的描述等於它檔案裡的描述，並且每個有 schema 的工具都有文件檔案，反之亦然。

## 程式碼中的位置

- `src/kohakuterrarium/prompt/aggregator.py`：組合函式。
- `src/kohakuterrarium/prompt/framework_hints.py`：標準區塊。
- `src/kohakuterrarium/prompt/tool_contributions.py`：`## Tool guidance`。
- `src/kohakuterrarium/core/tools/schemas.py`：建構原生 schema。
- `src/kohakuterrarium/modules/tool/doc_mode.py`：決定層級。
- `src/kohakuterrarium/terrarium/runtime_prompt.py`：即時的圖區塊。
- `src/kohakuterrarium/builtin_skills/`：分層的文件。

## 延伸閱讀

- [外掛](../modules/plugin.md)：在執行時貢獻提示詞區段。
- [工具](../modules/tool.md)：工具文件如何註冊。
- [設定檔參考：tool_doc_mode, tool_format, include_*](../../reference/configuration.md)
