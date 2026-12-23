---
title: 外掛 hooks
summary: 外掛可註冊的所有生命週期 hook、觸發時機，以及會收到的 payload。
tags:
  - reference
  - plugin
  - hooks
---

# 外掛 hooks

這份文件整理所有暴露給外掛的生命週期、LLM、工具、子代理與 callback hook。這些 hook 由 `kohakuterrarium.modules.plugin` 裡的 `Plugin` protocol 定義；`BasePlugin` 提供預設的 no-op 實作。實際接線點在 `bootstrap/plugins.py`。

心智模型請先讀 [concepts/modules/plugin](../concepts/modules/plugin.md)。任務導向說明請看 [guides/plugins](../guides/plugins.md) 與 [guides/custom-modules](../guides/custom-modules.md)。

## 回傳值語意

- **轉換型 hooks**（`pre_*`、`post_*`）：回傳 `None` 代表保持原值不變；回傳新值則會取代傳入下一個外掛或框架的值。
- **Callback hooks**（`on_*`）：回傳值會被忽略；屬於 fire-and-forget。

## 阻擋

任何 `pre_*` hook 都可以丟出 `PluginBlockError` 來短路該操作。框架會把錯誤往外呈現，請求不再繼續，且對應的 `post_*` hook **不會** 觸發。Callback hooks 不能阻擋。

---

## 生命週期 hooks

| Hook | 簽章 | 觸發時機 | 回傳值 |
|---|---|---|---|
| `on_load` | `async on_load(ctx: PluginContext) -> None` | 外掛被載入到 agent 時。 | 忽略 |
| `on_unload` | `async on_unload() -> None` | 外掛被卸載，或 agent 停止時。 | 忽略 |
| `on_disable` | `def on_disable() -> None` | 執行時 `PluginManager.disable()` 生效後（狀態確實改變、清單已刷新）；此時不會呼叫 `on_unload`。每次實際生效的停用只呼叫一次：未改變狀態的停用與卸載時都不會呼叫。同步執行（`async def` 的 hook不會被執行，只記錄警告）且必須盡快返回。它只是生命週期通知，不是拆除屏障：管理器不會等待在此啟動的清理，已在進行中的 hook 呼叫也可能仍在執行。重新啟用會再次呼叫 `on_load`，此時清理可能尚未完成，因此持有資源的外掛需自行安排清理與之後 `on_load` 的先後順序，並在 `on_unload` 中等待清理完成。拋出的例外只記錄日誌，不會撤銷停用。 | 忽略 |

`PluginContext` 讓外掛能存取 agent、其設定、記憶（`context.scratchpad`）與 logger。詳細結構請看 `kohakuterrarium.modules.plugin.base`。

`add_slip(text, key=None, in_summary=False, meta=None)` 讓模型在下一次請求時讀到一段文字，使用者看到的對話裡不會出現；回傳的 id 可以交給 `withdraw_slip(id)`，在放進對話之前收回。它不會開始新的回合。同一個 `key` 還在等待的紙條會被取代，離開分支時那個分支的紙條會丟掉。紙條隨工作階段記錄，下次壓縮時離開上下文；`in_summary=True` 讓摘要可以使用它。文字本身要說明它從哪裡來。

在 hook 中讀取 `context.model_identity` 可取得宿主 Controller 目前選用的唯讀 `ModelIdentity`，包括只切換變體的情況。它包含 `provider`（設定識別碼）、`provider_name`（設定的名稱）、`preset`（預設名稱）、`model`（請求的模型名稱）和 `selected_variations`（正規化的變體選擇）。未知值為 `None`；空映射表示已知預設未選擇變體。切換後請重新讀取，先前取得的物件不會改變。此屬性不代表獨立子代理或壓縮請求所用的模型。

沒有預設設定的用戶端可能只提供模型名稱。對於外部 Creature，即使外部執行器尚未確認切換，此屬性也會反映 KT 目前的選擇。若執行器拒絕切換，再次讀取時會得到還原後的選擇。

---

## 外掛可以向生物要什麼

`PluginContext` 也提供自帶模型或檔案的外掛所需的東西。型別由 `kohakuterrarium.modules.plugin` 匯出。

| 成員 | 給什麼 |
|---|---|
| `await conversation()` | `list[ConversationRecord]`：生物目前分支上發生的事，由舊到新。session 沒有儲存時為空。 |
| `creature` | `CreatureInfo`：`name`（建立時的名字，改名不會變）、`config_ref`（建立時用的引用，沒有就是設定的名字）、`project_key`、`working_dir`。 |
| `data_dir()` | 外掛放檔案的資料夾，比 session 活得久：`<帳號資料>/plugins/<外掛名>`，不存在就建立。沒有帳號時在設定目錄裡。UI owner 用 `context.data_dir` 拿到同一個資料夾。 |
| `background_model(selector="")` | `BackgroundModel`：`llm`、`name`、`is_own`、`parallel`；生物沒有可用的模型時為 `None`。由呼叫者關閉 `llm`。 |
| `record_usage(role, usage)` | 把一次請求的 `prompt_tokens`、`completion_tokens`、`cached_tokens`、`total_tokens` 以 `role` 的名義算進 session 總量，不算作生物的上下文。 |

`ConversationRecord` 的欄位：

| 欄位 | 意思 |
|---|---|
| `event_id`、`time`、`turn` | 在 session 中的位置。 |
| `kind` | `message`、`tool`、`slip`、`memory` 或 `compaction`。 |
| `sender` | `user`、`creature` 或另一隻生物的名字。不是誰寫的（例如計時器）則為空。 |
| `text` | 訊息、工具的主要參數，或記憶條目的新內容。絕不含工具輸出。 |
| `name` | 工具、記憶條目，或 slip 的 key。 |
| `source` | slip 是誰加的：外掛或 KT 某部分的名字。記憶項目則是它的位置：`session`、`team`（整個 graph 共用的筆記）或 `kept`（以後的工作階段也有的筆記）；各處可以各有一則同名的。生物的記錄裡只有它自己或它的使用者改過的團隊筆記。使用者的訊息則是從哪裡來：`chat`、`cli`、`mcp`、`programmatic`，或其他前端給的名字。沒有記錄的 session 為 `unknown`。 |
| `ok` | 呼叫失敗或被停止時為 `False`。 |
| `visible` | 生物的上下文裡是否還有它：沒有被壓縮掉，也沒有被清除。 |

其他生物的訊息就是這隻生物讀到的原文。KT 3.0 之前記錄的 session 只有縮短過的內容。

同一個專案的所有子資料夾與 Git worktree 的 `project_key` 都相同，可以當資料夾名。

把使用者在選項裡選的 `provider/model` 交給 `background_model()`，它就用那一個，不能用時會拋出錯誤。沒有給的時候只用生物自己的供應商，所以內容不會送給還沒看過它的人。順序是：你標了 `background: true` 的模型（[設定](configuration.md)）、KT 所知該供應商與廠商的小模型、生物自己的模型並用最少的推理（`is_own`）。`parallel` 為 `False` 表示伺服器不該同時收到另一個請求，請等回合結束。

`examples/plugins/turn_journal.py` 用到全部五項。

---

## LLM hooks

| Hook | 簽章 | 觸發時機 | 回傳語意 |
|---|---|---|---|
| `pre_llm_call` | `async pre_llm_call(messages: list[dict], **kwargs) -> list[dict] \| None` | 每次 LLM 請求前（controller、sub-agent、compact 都會走）。 | `None` 保留原訊息；回傳新 list 則取代。可丟出 `PluginBlockError`。 |
| `post_llm_call` | `async post_llm_call(response: ChatResponse) -> ChatResponse \| None` | LLM 回應組裝完成後。 | `None` 保留原回應；回傳新 `ChatResponse` 則取代。 |

---

## 工具可見性貢獻

外掛可以在不修改 registry 的前提下，按請求裁切暴露給模型的原生工具目錄。多個外掛的限制會依類別取交集。

| Hook | 簽章 | 觸發時機 | 回傳語意 |
|---|---|---|---|
| `get_tool_visibility` | `def get_tool_visibility(context: PluginContext) -> ToolVisibility \| None` | 每次建構原生請求的 tool schemas 與 provider-native tools 之前。 | `None` 不限制；回傳 `ToolVisibility(allowed_tools=..., allowed_subagents=...)` 只保留指定名稱，空 `frozenset` 隱藏整個類別。 |

---

## 工具 hooks

| Hook | 簽章 | 觸發時機 | 回傳語意 |
|---|---|---|---|
| `pre_tool_execute` | `async pre_tool_execute(name: str, args: dict) -> dict \| None` | 工具送進 executor 前。 | `None` 保留 `args`；回傳新 dict 則取代。可丟出 `PluginBlockError`。 |
| `post_tool_execute` | `async post_tool_execute(name: str, result: ToolResult) -> ToolResult \| None` | 工具完成後（包含錯誤結果）。 | `None` 保留結果；回傳新 `ToolResult` 則取代。 |
| `on_call_end` | `async on_call_end(call: CallEnd) -> StopTurn \| None` | 工具或子代理呼叫結束後（包含被拒絕的呼叫），在下一次請求模型之前。 | `None` 不改變任何東西；`StopTurn(reason)` 結束該輪：不再請求模型，使用者會看到 `Stopped: <reason>`，agent 等待下一個輸入。 |

`CallEnd` 與 `StopTurn` 來自 `kohakuterrarium.modules.plugin`。`CallEnd` 包含
`kind`（`"tool"` 或 `"subagent"`）、`name`、`args`、`ran`（呼叫被拒絕或無法啟動時為
false）、`success` 與 `error`。被取消的呼叫不會通知。有外部新輸入加入該輪時會忽略
`StopTurn`，讓該輸入得到回答。在子代理中，這個 hook 會結束該次執行，父代理會在結果中
讀到原因。`StopTurn(reason, parts={"code": ..., ...})` 會一併送出組成原因的各部分：網頁有該
`code` 的文字時，會以使用者的語言顯示，否則顯示 `reason`。

---

## 子代理 hooks

| Hook | 簽章 | 觸發時機 | 回傳語意 |
|---|---|---|---|
| `pre_subagent_run` | `async pre_subagent_run(name: str, ctx: SubAgentContext) -> dict \| None` | 子代理被建立並啟動前。 | `None` 保留啟動上下文；回傳 dict 會 merge 成覆寫值。可丟出 `PluginBlockError`。 |
| `post_subagent_run` | `async post_subagent_run(name: str, output: str) -> str \| None` | 子代理完成後（其輸出即將以 `subagent_output` 事件送回）。 | `None` 保留輸出；回傳新字串則取代。 |

---

### 子代理的授權策略

父代理的外掛不會自動成為子代理的外掛。外掛設 `inherit_fork_policy = True`（預設 `False`），就會為每個子代理提供一個工具呼叫前的授權檢查。`fork_tool_policy() -> Callable[..., Any]` 回傳某一次子代理執行所用的檢查，預設回傳 `self.pre_tool_execute`；有狀態的策略應覆寫它，為該次執行配置私有狀態。檢查會收到 `args`、`tool_name`、`subagent`（子代理名稱）與執行參數；回傳 `None` 或未改動的參數表示放行，丟出 `PluginBlockError` 表示拒絕，改動參數會使呼叫被阻擋。

`copied_to_subagents = False`（預設 `True`）讓父代理 `default_plugins` 裡的外掛不在每個子代理中再建一份。`permgate` 設了它，因為只有父代理有可以提問的輸出。

用 `group_add_node` 衍生的 creature 有自己的外掛。`options_for_child(configured, working_dir, *, active) -> dict | None` 回傳它執行此外掛時必須使用的選項，在它啟動前套用並存進它的 session；`configured` 是子 creature 設定裡的項目，`active` 表示該設定是否啟用此外掛。預設的 `None` 不傳遞任何設定。`sandbox` 與 `permgate` 實作了它。

---

## Callback hooks

所有 callback 都是 fire-and-forget。回傳值會被忽略。它們由 plugin scheduler 並行執行；慢速 callback 不會阻塞 agent。

| Hook | 簽章 | 觸發時機 |
|---|---|---|
| `on_tool_start` | `async on_tool_start(name: str, args: dict) -> None` | 工具執行即將開始。 |
| `on_tool_end` | `async on_tool_end(name: str, result: ToolResult) -> None` | 工具執行完成。 |
| `on_llm_start` | `async on_llm_start(messages: list[dict]) -> None` | LLM 請求送出。 |
| `on_llm_end` | `async on_llm_end(response: ChatResponse) -> None` | LLM 回應收到。 |
| `on_processing_start` | `async on_processing_start() -> None` | Agent 進入處理回合。 |
| `on_processing_end` | `async on_processing_end() -> None` | Agent 離開處理回合。 |
| `on_startup` | `async on_startup() -> None` | Agent `start()` 完成。 |
| `on_shutdown` | `async on_shutdown() -> None` | Agent `stop()` 執行中。 |
| `on_compact_start` | `async on_compact_start(reason: str) -> None` | 開始 compact。 |
| `on_compact_complete` | `async on_compact_complete(summary: str) -> None` | compact 完成。 |
| `on_event` | `async on_event(event: TriggerEvent) -> None` | 任意事件被注入 controller。 |

---

## Prompt 貢獻

`BasePlugin`（位於 `kohakuterrarium.modules.plugin.base`）也可以向 `prompt/aggregator.py` 組裝的 system prompt 貢獻文字：

```python
priority: int       # 越小越早
name: str
prompt_renderers: frozenset[str]   # 其附加/移除會改變文字的 renderer id
def get_prompt_content(self, context: PluginContext) -> str | None
def presentation_contribution(self, context: PluginContext) -> str | None
```

- `get_prompt_content(context) -> str | None`：回傳要插入的文字區塊；回傳 `None` 代表不提供內容。
- `presentation_contribution(context) -> str | None`：回傳此外掛在 `## Presenting your answer` 中的部分，或 `None`。
- `priority`：外掛貢獻之間的排序鍵。

框架自己的區段請看 [builtins.md：Prompt 區段](builtins.md#prompt-區段)。自訂外掛一樣透過 creature config 的 `plugins` 欄位註冊。

---

## 撰寫外掛

最小的 lifecycle plugin 範例：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginBlockError

class GuardPlugin(BasePlugin):
    async def pre_tool_execute(self, args, **kwargs):
        if kwargs.get("tool_name") == "bash" and "rm -rf" in args.get("command", ""):
            raise PluginBlockError("unsafe command")
        return None  # 保持 args 不變
```

在 creature config 中註冊：

```yaml
plugins:
  - name: guard
    type: custom
    module: ./plugins/guard.py
    class: GuardPlugin
```

執行時可透過 `/plugin toggle guard`（見 [builtins.md：User commands](builtins.md#使用者命令)）或 HTTP 的外掛切換端點啟用／停用。

---

## 延伸閱讀

- Concepts: [plugin](../concepts/modules/plugin.md)、[patterns](../concepts/patterns.md)
- Guides: [plugins](../guides/plugins.md)、[custom modules](../guides/custom-modules.md)
- Reference: [python](python.md)、[configuration](configuration.md)、[builtins](builtins.md)
