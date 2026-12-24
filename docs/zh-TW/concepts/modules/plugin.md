---
title: Plugin
summary: 在不 fork 模組的前提下修改模組之間的連接方式。只有一個 BasePlugin 類別：lifecycle hook 加可選的 prompt 貢獻。
tags:
  - concepts
  - module
  - plugin
---

# Plugin

## 它是什麼

**plugin** 改的是 *模組之間的連接*，不是模組本身。模組是積木；plugin 則是跑在接縫上的東西。

plugin 是一個 `BasePlugin` subclass，可以做其中一件或兩件事：

- **掛進執行期事件**，例如 LLM 呼叫前後、工具呼叫前後、子代理產生前後。
- **貢獻 prompt 文字**：控制器建構 system prompt 時，聚合器把它放進去。

plugin 是在 *不 fork 任何模組* 的前提下加行為的主要方式。

## 為什麼它存在

大多數實用的 agent 行為，既不是新工具，也不是新 LLM，而是一條跑在它們之間的規則。例如：

- 「每次 bash 呼叫前，都先用安全政策檢查一次。」
- 「每次 LLM 呼叫後，都統計 token 方便計費。」
- 「每次 LLM 呼叫前，都把相關的歷史事件撈出來注入訊息裡。」
- 「永遠在 system prompt 前面加上一段專案專屬指示。」

這些事情都可以靠 subclass 某個模組來做，但那樣既侵入又脆弱：你 fork 了、上游改了、你就得 rebase。plugin 讓你可以碰接縫，不必動積木。

## 我們怎麼定義它

### Prompt 貢獻

一個 `BasePlugin` subclass，具備：

- `name` 與 `priority`（數值越低，在外掛貢獻中越靠前）
- `get_prompt_content(context) → str | None`，回傳一段 prompt 文字（若回傳 `None`，代表不提供任何內容）
- 可選的 `presentation_contribution(context)`，貢獻 `## Presenting your answer` 區段

聚合器（`prompt/aggregator.py`）向 plugin manager 依 priority 取得這些貢獻，放進 system prompt。工具清單、工具指引、skills 與 group 區塊是框架區段，不是 plugin。

### Lifecycle hook

一個 `BasePlugin` subclass，可以實作以下任意 hook：

- `on_load(context)`、`on_unload()`、`on_disable()`（執行期間被停用後呼叫；釋放外掛持有的資源）
- `should_apply(context) → bool`，或宣告式的 `applies_to = {agent_names, model_patterns}`
- `contribute_commands()`：自訂的 `##command##` 處理函式
- `contribute_termination_check()`：可插拔的停止條件
- `pre_llm_call(messages, **kwargs) → list[dict] | None`
- `post_llm_call(messages, response, usage, **kwargs) → str | None`
- `pre_tool_dispatch(call, context) → ToolCallEvent | None`
- `pre_tool_execute(args, **kwargs) → dict | None`
- `post_tool_execute(result, **kwargs) → ToolResult | None`
- `pre_subagent_run(task, **kwargs) → str | None`
- `post_subagent_run(result, **kwargs) → Any | None`
- 只通知、不等結果的 callback，例如 `on_agent_start`、`on_agent_stop`、`on_event`、`on_interrupt`、`on_task_promoted`、`on_compact_start`、`on_compact_end`。

`pre_*` hook 可以丟出 `PluginBlockError("message")` 來中止操作，那段訊息會成為該呼叫的結果，該輪會繼續。`post_llm_call` 的改寫比較特別：外掛改了最終的助理文字時，執行期會發出 `assistant_message_edited` activity 標記，讓介面能顯示這段文字在產生之後被修改過。

## 我們怎麼實作它

`PluginManager` 在每次呼叫 hook 之前，依啟用狀態與 `should_apply(context)` 篩選外掛。`bootstrap/plugins.py` 會在 agent 啟動時載入 config 宣告的外掛；套件宣告的外掛可透過 `kohaku.yaml` 被發現。

hook 之外還有兩個擴充點：

- **控制器指令。** 外掛與套件可以在控制器的命名空間註冊自訂的 `##name##` 指令。
- **終止投票者。** 外掛可以提供一個接收 `TerminationContext` 的檢查函式；任何一個檢查函式都能停止執行。

## 因此你可以做什麼

- **安全護欄。** 用 `pre_tool_execute` plugin 拒絕危險指令。
- **Token 記帳。** 用 `post_llm_call` 統計 token 並寫進外部儲存。
- **無縫記憶。** 用 `pre_llm_call` 對歷史事件做 embedding lookup，把相關上下文加在最後，本質上就是不透過工具呼叫，直接對 session history 做 RAG。
- **智慧護欄。** 用 `pre_tool_execute` plugin 跑一個小型的 *nested agent*，判斷某個動作能不能做。plugin 是 Python，agent 也是 Python，所以這是合法的。參見 [patterns](../patterns.md)。
- **Prompt 組合。** 用 plugin 的 `get_prompt_content` 注入由生物的記憶或 session metadata 動態推導出的指示。指示改變時，模型會在最新訊息旁讀到新的。

## 不要被邊界綁住

plugin 是可選的。沒有 plugin 的生物也能正常運作。但當你開始覺得「我需要一種遍佈整個迴圈的新行為」，答案幾乎總是 plugin，而不是新模組。

## 延伸閱讀

- [Controller](controller.md)：hooks 在哪裡觸發。
- [Prompt aggregation](../impl-notes/prompt-aggregation.md)：plugin 貢獻怎麼插進去。
- [Patterns：smart guard, seamless memory](../patterns.md)：plugin 裡包 agent。
- [reference/plugin-hooks.md](../../reference/plugin-hooks.md)：每個 hook 的簽章。
