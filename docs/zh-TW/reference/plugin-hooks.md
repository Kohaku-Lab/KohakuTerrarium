---
title: 外掛 hook
summary: 外掛可註冊的所有生命週期 hook、觸發時機，以及會收到的 payload。
tags:
  - reference
  - plugin
  - hooks
---

# 外掛 hooks

外掛能掛的 hook、能帶來的東西、能向生物要的東西、能宣告的自己，全在這一頁。繼承 `kohakuterrarium.modules.plugin` 的 `BasePlugin`，只寫需要的 hook 就好；其他的什麼都不做。

| 外掛能做到 | 看哪裡 |
|---|---|
| 改掉或拒絕送給模型的請求、工具呼叫、sub-agent 執行 | [LLM hooks](#llm-hooks)、[工具 hooks](#工具-hooks)、[sub-agent hooks](#sub-agent-hooks) |
| 得知一輪、一個事件、一次停止、一次壓縮 | [Callback hooks](#callback-hooks) |
| 帶來工具、sub-agent、指令、提示詞文字、說明頁 | [外掛帶來什麼](#外掛帶來什麼) |
| 讀對話、筆記、花費和 Drive，問模型，在生物旁邊跑一個 agent | [外掛可以向生物要什麼](#外掛可以向生物要什麼) |
| 把關呼叫，連 sub-agent 和開出來的生物也管 | [授權策略](#sub-agent-的授權策略) |
| 說自己怎麼顯示、有哪些選項 | [外掛怎麼介紹自己](#外掛怎麼介紹自己) |

先了解[外掛的概念](../concepts/modules/plugin.md)會更容易懂。怎麼寫，見[外掛](../guides/plugins.md)和[自訂模組](../guides/custom-modules.md)。

## 回傳值的意思

- **轉換型 hooks**（`pre_*`、`post_*`）：回傳 `None` 代表保持原值不變；回傳新值則會取代傳入下一個外掛或框架的值。
- **Callback hooks**（`on_*`）：只是通知，除了下面表格寫明的以外，回傳值會被忽略。

Hook 丟出例外，或回傳的型別和表格所列不同，就算失敗：結果不採用，輪次照常進行，對話會說一次是哪個外掛的哪個 hook 失敗、原因是什麼（`kind` 為 `file_note` 的 `Activity`）。sub-agent 裡的失敗會在父 agent 的對話裡說。表格裡是普通 `def` 的 hook 寫成 `async def`，也算失敗。

## 阻擋

任何 `pre_*` hook 都可以丟出 `PluginBlockError` 來短路該操作。框架會把錯誤往外呈現，請求不再繼續，且對應的 `post_*` hook **不會** 觸發。Callback hooks 不能阻擋。

---

## 生命週期 hooks

| Hook | 簽章 | 觸發時機 | 回傳值 |
|---|---|---|---|
| `on_load` | `async on_load(ctx: PluginContext) -> None` | 外掛被載入到 agent 時。 | 忽略 |
| `on_unload` | `async on_unload() -> None` | 外掛被卸載，或 agent 停止時。 | 忽略 |
| `on_disable` | `def on_disable() -> None` | 執行時 `PluginManager.disable()` 生效後（狀態確實改變、清單已刷新）；此時不會呼叫 `on_unload`。每次實際生效的停用只呼叫一次：未改變狀態的停用與卸載時都不會呼叫。同步執行（`async def` 的 hook 不會被執行，只記錄警告）且必須盡快返回。它只是生命週期通知，不是拆除屏障：管理器不會等待在此啟動的清理，已在進行中的 hook 呼叫也可能仍在執行。重新啟用會再次呼叫 `on_load`，此時清理可能尚未完成，因此持有資源的外掛需自行安排清理與之後 `on_load` 的先後順序，並在 `on_unload` 中等待清理完成。拋出的例外只記錄 log，不會撤銷停用。 | 忽略 |
| `should_apply` | `def should_apply(ctx: PluginContext) -> bool` | 每次呼叫 hook 之前。 | `False` 表示在這個 context 略過此外掛。 |
| `refresh_options` | `def refresh_options() -> None` | 選項設定或改過之後，生物跑著時也一樣。 | 忽略 |
| `turned_on_by_hand`、`turned_off_by_hand` | `def turned_on_by_hand() -> None` | 使用者在跑著的生物上打開或關掉這個外掛。 | 忽略 |
| `keeps_awake` | `def keeps_awake() -> bool` | KT 要結束一個[閒置的生物 process](../guides/serving.md#讓生物在自己的-process-裡執行) 之前。 | 外掛有東西會因此錯過或弄丟時回 `True`：thread、程式、連線。它的 task 和觸發器本來就算在內。 |

`context.working_dir`、`context.model` 與 `context.session_id` 是讀取當下的值，切換之後也一樣。`PluginContext` 讓外掛能存取所在的 agent、對話儲存、記憶（`context.scratchpad`）、registry、控制器、sub-agent 管理器，以及 `switch_model(...)`、`inject_event(...)`、`inject_message_before_llm(...)` 等輔助方法。`inject_event(...)` 在回傳前就把事件排進佇列：執行中的輪次在下一個輪次邊界取用，閒置的 agent 則開始一輪。`inject_message_before_llm(...)` 只在下一次請求中，把一則訊息放在最新一則旁邊；請用 `user` 角色，因為多數供應商把 `system` 當作系統提示詞的一部分，快取就認不出它。外掛也可以用 `applies_to = {agent_names, model_patterns}` 宣告固定的篩選條件。

`add_slip(text, key=None, in_summary=False, meta=None)` 讓模型在下一次請求時讀到一段文字，使用者看到的對話裡不會出現；回傳的 id 可以交給 `withdraw_slip(id)`，在放進對話之前收回。它不會開始新的輪次。同一個 `key` 還在等待的紙條會被取代，離開分支時那個分支的紙條會丟掉。紙條隨對話記錄，下次壓縮時離開 context；`in_summary=True` 讓摘要可以使用它。文字本身要說明它從哪裡來。

在 hook 中讀取 `context.model_identity` 可取得宿主控制器目前選用的唯讀 `ModelIdentity`，包括只切換變體的情況。它包含 `provider`（設定識別碼）、`provider_name`（設定的名稱）、`preset`（預設集名稱）、`model`（請求的模型名稱）和 `selected_variations`（正規化的變體選擇）。未知值為 `None`；空映射表示已知預設集未選擇變體。切換後請重新讀取，先前取得的物件不會改變。此屬性不代表獨立 sub-agent 或壓縮請求所用的模型。

沒有預設集設定的 client 可能只提供模型名稱。對於外部生物，即使外部執行器尚未確認切換，此屬性也會反映 KT 目前的選擇。若執行器拒絕切換，再次讀取時會得到還原後的選擇。

`context.room` 是同一個模型的 context。少於 100,000 個 token 時 `room.small` 為真，`room.tokens` 是大小（不知道時為 0），`room.of(limit)` 是你自己的上限按比例縮小後的值。會在提示裡加入很多內容的外掛應該照著它做。

---

## 外掛可以向生物要什麼

`PluginContext` 也提供自帶模型或檔案的外掛所需的東西。型別由 `kohakuterrarium.modules.plugin` 匯出。

| 成員 | 給什麼 |
|---|---|
| `await conversation()` | `list[ConversationRecord]`：生物目前分支上發生的事，由舊到新。對話沒有儲存時為空。 |
| `creature` | `CreatureInfo`：`name`（建立時的名字，改名不會變）、`config_ref`（建立時用的引用；路徑會寫成完整的，KT 知道資料夾搬過家時也不變；沒有就是設定的名字）、`project_key`、`working_dir`、`called`（現在的名字）。 |
| `agent_name`、`record_name` | 前者是生物建立時的名字，用來比較或顯示；後者是它在這段對話紀錄裡存資料用的名字，從 `session_store` 讀它的資料時用。同一段對話以前有過同名的生物時，兩者不同。 |
| `await memory()` | `list[MemoryNote]`：生物現在有的筆記，包括對話的、團隊的和保留的，各有 `name`、`text`、`where`、`changed`、`whole`。`whole` 為 `False` 表示在對話開始和壓縮之後，生物只拿到筆記的名字或開頭。KT 另外擺在它面前、不算記憶的東西（像 Gems 的清單和記得你的那本冊子），`where` 是 `elsewhere`。 |
| `await sessions(ids)` | `dict[str, SessionInfo]`：外掛記著的那些對話後來怎麼樣了，每個 id 一項。見[下文](#外掛記著的對話)。 |
| `await drives()` | `list[DriveInfo]`：生物正在做的目標與其他 Drive，由舊到新，已結束的也在內。各有 `drive_id`、`kind`（目標為 `goal`）、`title`、`status`、`objective`（目標要達成什麼）、`stopped`（進行中或受阻的為什麼沒有下一輪，否則為空）、`created`、`changed`。 |
| `data_dir()` | 外掛放檔案的資料夾，比對話活得久：`<帳號資料>/plugins/<外掛名>`，不存在就建立。沒有帳號時在設定目錄裡。UI owner 用 `context.data_dir` 拿到同一個資料夾。 |
| `await cost()` | 這隻生物和它的 sub-agent 在這段對話到目前花了多少，格式同 `kohakuterrarium.llm.cost`。在 sub-agent 裡是它這次執行花的。 |
| `await team_cost()`、`await team_costs()` | 它開出來的生物和它們底下的生物花的：一個是合計，一個是帶名字的清單，已移除的也在內。 |
| `counted_apart` | 這隻是[芽體](../guides/become-two.md)時，原本那隻，以及它自己的芽體：它們花的錢上面兩項都不含。 |
| `uncounted` | 算不出費用的模型和原因；都算得出來時是兩段空字串。 |
| `background_model(selector="")` | `BackgroundModel`：`llm`、`name`、`is_own`、`parallel`；生物沒有可用的模型時為 `None`。由呼叫者關閉 `llm`。 |
| `await build_agent(config, role="child", ...)` | 外掛在生物旁邊跑的 `Agent`，還沒啟動。參數與 `Agent.build` 相同。對話會留下[它的紀錄](#生物旁邊的 agent)。 |
| `spawn_child_agent(config, role="child")` | 一樣的東西，但不用 await，參數是路徑或 dict：回傳記在生物對話裡的 `Agent`。建議用 `build_agent`，它還能指定模型和工具。 |
| `emit(event)`、`await emit_and_wait(event, timeout_s=None)` | 把輸出事件送給正在看的人；第二個會等卡片或問題的回答。 |
| `widgets` | 畫生物的區塊和網頁的服務；沒有生物掛著時是 `None`。 |
| `tell_user(note)` | 在對話裡顯示一行，例如某個檔案寫不進去。`note` 是 `kohakuterrarium.session.file_note` 裡的一種。 |
| `history_index` | 這段對話的搜尋索引，沒有時是 `None`。 |
| `record_usage(role, usage, llm=None)` | 把一次請求的 `prompt_tokens`、`completion_tokens`、`cached_tokens`、`total_tokens` 以 `role` 的名義算進對話總量，不算作生物的 context。`llm` 是所問的模型：給了它，這些 token 才有費用。 |

`ConversationRecord` 的欄位：

| 欄位 | 意思 |
|---|---|
| `event_id`、`time`、`turn` | 在對話中的位置。 |
| `kind` | `message`、`tool`、`slip`、`memory` 或 `compaction`。 |
| `sender` | `user`、`creature` 或另一隻生物的名字。不是誰寫的（例如計時器）則為空。 |
| `text` | 訊息、工具的主要參數，或記憶條目的新內容。絕不含工具輸出。 |
| `name` | 工具、記憶條目，或 slip 的 key。 |
| `source` | slip 是誰加的：外掛或 KT 某部分的名字。記憶項目則是它的位置：`session`、`team`（整個圖共用的筆記）或 `kept`（以後的對話也有的筆記）；各處可以各有一則同名的。生物的記錄裡只有它自己或它的使用者改過的團隊筆記。使用者的訊息則是從哪裡來：`chat`、`cli`、`mcp`、`programmatic`，或其他前端給的名字。沒有記錄的對話為 `unknown`。 |
| `ok` | 呼叫失敗或被停止時為 `False`。 |
| `visible` | 生物的 context 裡是否還有它：沒有被壓縮掉，也沒有被清除。 |
| `written_by` | `sender` 為 `user` 的訊息：寫的人不是這裡的使用者，而是把對話送給他的人時，是那個人的名字；否則為空。 |
| `pearls` | 一次工具呼叫做出或修改的珍珠，各是一個 `PearlRef`：`pearl_id`、`number`（版本，和頁面上顯示的一樣）、`kind`、`title`。使用者刪掉的不在內。KT 3.0 之前記錄的呼叫只有當時顯示的圖片。 |

其他生物的訊息就是這隻生物讀到的原文。KT 3.0 之前記錄的對話只有縮短過的內容。

### 生物旁邊的 agent

要分好幾步做的事，用 `build_agent()` 做一個外掛自己的 agent：

```python
async def watch(context, llm):
    agent = await context.build_agent(
        AgentConfig(name="watcher", system_prompt=PROMPT, tool_format="native"),
        role="watcher",
        llm=llm,
        tools=[look_up],
        io="headless",
    )
    async with agent:
        result = await agent.run("What matters in this?")
```

- 從第一輪起，它看到、想到、呼叫和回答的一切都記在生物的對話裡。使用者在頁面的 Debug > 軌跡，或已儲存對話的軌跡分頁裡讀；在終端機則是 Debug 頁按 `w`。生物什麼都不會察覺，`conversation()` 裡也沒有。
- 每做一個 agent 就有一份自己的紀錄，同一個 `role` 依序編號。屬於同一件事的工作請留用同一個 agent。
- 它和它的 sub-agent 用掉的，以外掛的名字算進對話。不要再用 `record_usage()` 回報一次。
- 恢復對話時不會再啟動它：請做一個新的。分叉會帶走到那裡為止的紀錄。送給別人或下載的對話裡沒有這些紀錄，搜尋也找不到。
- 只有內容屬於這段對話的工作才放在這裡。其他的請用不留紀錄的 `Agent.build()`，並自己回報 token。
- 對話沒有儲存時什麼都不記。不在執行中的生物裡呼叫會拋出 `RuntimeError`。

### 外掛記著的對話

在 `data_dir()` 裡有檔案的外掛，可能比使用者更久地記得一段對話。引用之前先問：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginContext

class Diary(BasePlugin):
    name = "diary"

    def __init__(self, options=None):
        super().__init__()
        self.notes = {}                 # 它記下的 id，按對話

    async def on_load(self, context: PluginContext) -> None:
        for session_id, info in (await context.sessions(self.notes)).items():
            if info.state == "deleted":
                del self.notes[session_id]
```

生物所在對話的 id 是 `context.session_store.load_meta()["session_id"]`。`SessionInfo` 的欄位：

| 欄位 | 意思 |
|---|---|
| `session_id` | 你問的 id。 |
| `state` | `saved`；`deleted`：使用者刪掉了，請忘掉從它知道的一切；或 `unknown`。 |
| `hidden` | 使用者是否把它封存了，或刪掉了但還能復原。這時不要主動提起它；使用者可能再把它放回來，所以你知道的事先別丟。 |
| `given_by` | 把副本送給使用者的人的名字，否則為空。那個人寫的訊息在對話裡有 `written_by`。 |

`unknown` 不代表已刪除。以下情況 KT 都會這樣回答：對話是在檔案管理員裡或 KT 3.0 之前刪掉的、放在 KT 不列出的資料夾裡，以及 worker 連不到主機時的每一段對話。與別的對話合併過或拆分過的，只要還有一個帶著它內容的對話在，就是 `saved`。分叉是獨立的對話：分叉還是 `saved` 時，原本的可以是 `deleted`。在 worker 上由主機回答，因為列表在主機上。從別的電腦拿來、不是透過 KT 贈送的紀錄檔，不會說明是誰寫的。

同一個專案的所有子資料夾與 Git worktree 的 `project_key` 都相同，可以當資料夾名。

把使用者在選項裡選的 `provider/model` 交給 `background_model()`，它就用那一個，不能用時會拋出錯誤。沒有給的時候只用生物自己的供應商，所以內容不會送給還沒看過它的人。順序是：你標了 `background: true` 的模型（[設定](configuration.md)）、KT 所知該供應商與廠商的小模型、生物自己的模型（`is_own`）。後兩種用最少的推理；你標了的，或改過推理強度的，就照你的設定。`parallel` 為 `False` 表示伺服器不該同時收到另一個請求，請等輪次結束。

生物[分化成兩隻](../guides/become-two.md)時，新的那隻一開始就有外掛用 `set_state` 存在對話裡的資料副本。只屬於原本那隻的 key（例如它花了多少），寫在類別屬性 `not_for_buds = frozenset({"spent"})` 裡。

`examples/plugins/turn_journal.py` 用到 `build_agent()`、`memory()`、`sessions()`、`drives()` 以外的全部。

---

## LLM hooks

| Hook | 簽章 | 觸發時機 | 回傳值代表 |
|---|---|---|---|
| `pre_llm_call` | `async pre_llm_call(messages: list[dict], **kwargs) -> list[dict] \| None` | 每次 LLM 請求前（控制器、sub-agent、compact 都會走）。 | `None` 保留原訊息；回傳新 list 則取代。可丟出 `PluginBlockError`。 |
| `post_llm_call` | `async post_llm_call(messages: list[dict], response: str, usage: dict, **kwargs) -> str \| None` | 最後的 assistant 訊息組裝完成後。 | `None` 保留文字；回傳的字串會改寫它，再交給下一個外掛或最終輸出。 |

`pre_llm_call` 把文字加在哪裡，決定這次請求的費用。供應商從對話的開頭開始快取，所以加在前面或寫進較早訊息裡的文字，每次一變，它後面的全部內容就都沒有快取。請加在最後：寫進最後一則訊息，或在它後面加一則 `user` 訊息。多數情況有比這個 hook 更簡單的做法：

| 文字 | 用什麼給 |
|---|---|
| 一直有效，偶爾改變 | `get_prompt_content(context)`：KT 在每次請求前詢問，把差異放在最新訊息旁告訴模型 |
| 說一次，留在對話裡 | `context.add_slip(text)` |
| 每次請求都不同，例如時間 | `context.inject_message_before_llm("user", text)`：只在下一次請求中 |

`post_llm_call` 改變最後的 assistant 文字時，執行期會送出 `assistant_message_edited` 活動標記，讓 UI 能查核這次改寫。

---

## 工具可見性貢獻

外掛可以在不動 registry 的前提下，縮小提供給模型的工具目錄。`PluginManager` 會依類別取各貢獻的交集，所以每個外掛只能讓目錄變小。

| Hook | 簽章 | 觸發時機 | 回傳值代表 |
|---|---|---|---|
| `get_tool_visibility` | `def get_tool_visibility(context: PluginContext) -> ToolVisibility \| None` | 每次建構原生請求的 tool schemas 與 provider-native tools 之前，以及組裝系統提示詞時。 | `None` 不限制。`ToolVisibility(allowed_tools=..., allowed_subagents=...)` 只保留指定名稱；空的 `frozenset` 隱藏整個類別。 |

`ToolVisibility` 的欄位：

- `allowed_tools: frozenset[str] | None`：`None` 表示不限制。
- `allowed_subagents: frozenset[str] | None`：`None` 表示不限制。
- `hidden_tools: frozenset[str]`：依名稱隱藏的工具。它和 `allowed_tools` 不同，不影響其他工具，適合用來隱藏外掛自己的工具。

得到的目錄還會與 renderer 的可用性取交集：宣告了 `requires_renderers` 的工具，在沒有任何已接上的輸出回報那些 renderer 時會隱藏。它同時決定原生 schema，以及每個會提到工具的提示詞區段：`## Available Functions`、`## Function Documentation`、`## Tool guidance`、呼叫範例與 `{{ tools }}` 範本變數。提示詞在建構時與刷新時組裝，所以每次請求都不同的貢獻，要等下一次刷新才會反映在提示詞裡。

## 外掛帶來什麼

<a id="工具貢獻"></a>

| Hook | 簽章 | 觸發時機 | 回傳值代表 |
|---|---|---|---|
| `contribute_user_commands` | `def contribute_user_commands() -> dict[str, UserCommand]` | 外掛載入或啟用時。 | 依名稱給使用者的斜線指令，外掛走了它們也走。兩個指令同名是錯誤，除非其中剛好一個設了 `override = True`。 |
| `contribute_commands` | `def contribute_commands() -> dict[str, BaseCommand]` | 載入之後，接上控制器時。 | 依名稱給文字格式模型用的指令。 |
| `runtime_services` | `def runtime_services(context: ToolContext) -> dict[str, Any]` | 每次工具呼叫時。 | 工具從 `context.runtime_services` 依名稱拿到的服務。`sandbox` 用它給 process runner 和 `network_policy`。 |
| `doc_topics`、`doc_topic` | `def doc_topics(context) -> list[str]`、`def doc_topic(topic, context) -> str \| None` | 模型呼叫 `info("<doc_prefix>:<topic>")` 時。 | 主題名稱，以及某一篇的內文；沒有的主題回 `None`。 |
| `contribute_termination_check` | `def contribute_termination_check() -> Callable[[TerminationContext], TerminationDecision \| None] \| None` | 接上終止條件時。 | 檢查函式，或 `None`。 |
| `contribute_tools` | `def contribute_tools() -> list[BaseTool]` | 每個外掛實例一次：建構 agent 時，或外掛被加入、啟用或載入時。 | 外掛啟用期間工具保持註冊，停用或取消註冊時移除。名稱已被使用時丟出 `PluginToolConflictError`。 |
| `contribute_subagents` | `def contribute_subagents(folders: list[Path]) -> list[SubAgentConfig]` | 建構 agent 時、工作資料夾改變時，以及每次問模型之前（這時在執行緒裡）。 | 只要有回傳而且外掛啟用，這些 sub-agent 就存在。`folders` 是專案的資料夾，repository 根目錄在最前、工作資料夾在最後；`project_subagents: false` 時是空的。名稱相同時，設定裡和 `.kt/subagents` 的 sub-agent 優先；agent 沒有的工具會略過。 |

---

## 工具 hooks

| Hook | 簽章 | 觸發時機 | 回傳值代表 |
|---|---|---|---|
| `pre_tool_dispatch` | `async pre_tool_dispatch(call: ToolCallEvent, context: PluginContext) -> ToolCallEvent \| None` | 解析之後、交給 executor 之前。 | `None` 保留呼叫；回傳的事件會改寫工具名稱或參數。可丟出 `PluginBlockError`。 |
| `pre_tool_execute` | `async pre_tool_execute(args: dict, **kwargs) -> dict \| None` | 即將執行工具時。 | `None` 保留 `args`；回傳新 dict 則取代。可丟出 `PluginBlockError`。`kwargs` 包含 `tool_name`、`job_id`。 |
| `post_tool_execute` | `async post_tool_execute(result: ToolResult, **kwargs) -> ToolResult \| None` | 工具完成後（包含錯誤結果）。 | `None` 保留結果；回傳新 `ToolResult` 則取代。`kwargs` 包含 `tool_name`、`job_id`、`args`。 |
| `on_call_end` | `async on_call_end(call: CallEnd) -> StopTurn \| None` | 工具或 sub-agent 呼叫結束後（包含被拒絕的呼叫），在下一次請求模型之前。 | `None` 不改變任何東西；`StopTurn(reason)` 結束該輪：不再請求模型，使用者會看到 `Stopped: <reason>`，agent 等待下一個輸入。 |
| `on_request` | `async on_request() -> StopTurn \| None` | 每次請求模型之前，sub-agent 的也一樣；外部 agent 則在每一輪之前。生物的 Drive 等著下一輪時，兩輪之間也會問：在回傳 `None` 之前 Drive 都停著。 | `None` 放行；`StopTurn(reason)` 改為結束該輪，即使使用者寫了新的內容。 |
| `allow_more` | `allow_more() -> bool` | 使用者讓生物超過結束該輪的上限繼續做。`StopTurn` 的 `parts` 裡有 `more` 時才會提供。 | 這個外掛有這樣的上限並且提高了，就回傳 `True`；生物接著做下去。 |
| `money_limit` | `money_limit() -> dict \| None` | 每當這隻生物生出的生物要請求模型時，以及組成它的系統提示時。 | `{"hard": 美元, "soft": 美元}`，包含使用者提高的部分：這隻生物和它生出的合計到 `hard` 時，那些生物的這一輪也結束。沒有上限時回傳 `None`。 |

`CallEnd` 與 `StopTurn` 來自 `kohakuterrarium.modules.plugin`。`CallEnd` 包含 `kind`（`"tool"` 或 `"subagent"`）、`name`、`args`、`ran`（呼叫被拒絕或無法啟動時為 false）、`success` 與 `error`。被取消的呼叫不會通知。有外部新輸入加入該輪時會忽略 `StopTurn`，讓該輸入得到回答。在 sub-agent 中，這個 hook 會結束該次執行，父 agent 會在結果中讀到原因。`StopTurn(reason, parts={"code": ..., ...})` 會一併送出組成原因的各部分：網頁有該 `code` 的文字時，會以使用者的語言顯示，否則顯示 `reason`。

---

## sub-agent hooks

| Hook | 簽章 | 觸發時機 | 回傳值代表 |
|---|---|---|---|
| `pre_subagent_run` | `async pre_subagent_run(task: str, **kwargs) -> str \| None` | sub-agent 被建立並啟動前。 | `None` 保留任務；回傳字串則取代。可丟出 `PluginBlockError`。`kwargs` 包含 `name`、`job_id`、`is_background`。 |
| `post_subagent_run` | `async post_subagent_run(result: Any, **kwargs) -> Any \| None` | sub-agent 完成後（其結果即將送到父生物），或被取消後：使用者取消時 `result.cancelled` 為真，agent 停止時 `result.interrupted` 為真。 | `None` 保留結果；回傳值則取代，但已取消的結果不會被取代。`kwargs` 包含 `name`、`job_id`。 |

---

### sub-agent 的授權策略

父 agent 的外掛不會自動成為 sub-agent 的外掛。外掛設 `inherit_fork_policy = True`（預設 `False`），就會為每個 sub-agent 提供一個工具呼叫前的授權檢查。`fork_tool_policy() -> Callable[..., Any]` 回傳某一次 sub-agent 執行所用的檢查，預設回傳 `self.pre_tool_execute`；有狀態的策略應覆寫它，為該次執行設定私有狀態。檢查會收到 `args`、`tool_name`、`subagent`（sub-agent 名稱）與執行參數；回傳 `None` 或未改動的參數表示放行，丟出 `PluginBlockError` 表示拒絕。

執行期會在每次 sub-agent 的工具呼叫時，於 sub-agent 自己的參數轉換之後，依父 agent 當下啟用且適用的外掛檢查。檢查可以是同步或非同步。改動參數、改寫回傳值與未預期的例外都會阻擋該次呼叫：繼承來的檢查只負責授權，不負責轉換。非同步核准還在等待時，如果適用的父 agent 策略或其選項改變，該次呼叫會以要求重試的錯誤被阻擋，不會依過時的核准執行。父 agent 的預算計算、context hook 與生命週期 hook 不會繼承。

負責檢查的外掛設 `guards_calls = True`，`sandbox` 與 `permgate` 都設了。它丟出 `PluginBlockError` 以外的例外時，呼叫會怎樣由 `refuses_unchecked` 決定：

- `False`（預設，`permgate` 也是）：生物自己的呼叫會繼續，而每一次這樣的呼叫，使用者都會讀到它沒有經過檢查。sub-agent 的呼叫會被拒絕。
- `True`（會阻擋呼叫的 `sandbox`）：所有呼叫都以 `GuardFailedError` 拒絕。生物會讀到是檢查本身出錯，再試也沒有用；使用者會看到生物的警告，直到它恢復正常或被關掉。KT 每隔幾秒會再問一次出錯的檢查。

其他外掛在 hook 裡丟出例外時，使用者會被告知，呼叫照常繼續。

內建的 `sandbox` 與 `permgate` 採用這個機制。`permgate` 遵守父 agent 當下的策略，「這段對話都允許」對整個對話有效：父 agent、sub-agent，以及同一張圖裡的其他生物。

`copied_to_subagents = False`（預設 `True`）讓父 agent `default_plugins` 裡的外掛不在每個 sub-agent 中再建一份。`permgate` 設了它，因為只有父 agent 有可以提問的輸出。

用 `group_add_node` 開出來的生物有自己的外掛。`options_for_child(configured, working_dir, *, active) -> dict | None` 回傳它執行此外掛時必須使用的選項，在它啟動前套用並存進它的對話；`configured` 是子生物設定裡的項目，`active` 表示該設定是否啟用此外掛。預設的 `None` 不傳遞任何設定。`sandbox` 與 `permgate` 實作了它。`refuses_child_workspace(path)` 回傳在那個資料夾不能開生物的理由，可以的話回 `None`。

把關用的其他成員：

| 成員 | 回答什麼 |
|---|---|
| `lets_more_through(options) -> bool` | 換成這組選項後，會不會比現在放過更多呼叫。預設任何改動都算是。生物要放寬自己的把關時，先問使用者。 |
| `gaps() -> list[dict]` | 把關範圍裡擋不住的部分。每項有 `what`（網頁有對應文字的 key）和 `names`；`first: True` 不用人問就顯示。 |
| `refuses_disable() -> bool`、`pins_working_dir() -> bool` | 生物跑著時，能不能拒絕把它關掉，或改工作資料夾。 |
| `is_kept_on_by_hand() -> bool` | 使用者打開了它時，這隻生物開出來的生物是否也開著它。 |

這是針對檢查函式所理解的工具的授權約定，不是作業系統層級的沙盒，也不會自動限制任意的自訂工具程式碼。

---

## Callback hooks

callback 只是通知。除了表格寫明的以外，回傳值會被忽略。

| Hook | 簽章 | 觸發時機 |
|---|---|---|
| `on_agent_start` | `async on_agent_start() -> None` | `agent.start()` 完成。 |
| `on_agent_stop` | `async on_agent_stop() -> None` | `agent.stop()` 已經結束正在進行的輪（它的 `on_turn_end` 在此之前）和背景 sub-agent。接著是 `on_unload`。 |
| `on_event` | `async on_event(event: TriggerEvent) -> None` | 任何事件被注入控制器。沒有人說新的話時，例如 Gems 自己到點醒來，`event.context["routine"]` 為真。 |
| `on_turn_end` | `async on_turn_end(event: TriggerEvent, interrupted: bool) -> None` | `event` 開始的輪次已結束，在送出 `processing_end` 之前。使用者提前中斷時 `interrupted` 為 true。 |
| `on_interrupt` | `async on_interrupt() -> None` | 使用者中斷 agent。 |
| `on_session_attach` | `async on_session_attach() -> None` | 事件迴圈執行期間接上對話儲存（引擎可能在 `start()` 之後才接上）。 |
| `on_task_promoted` | `async on_task_promoted(job_id: str, tool_name: str) -> None` | 直接執行的任務轉為背景。 |
| `on_compact_start` | `async on_compact_start(context_length: int) -> bool \| None` | 壓縮之前；sub-agent 自己的外掛也會收到 sub-agent 的壓縮。回傳 `False` 會否決這一次壓縮。 |
| `on_compact_end` | `async on_compact_end(summary: str, messages_removed: int) -> None` | 壓縮完成之後。 |

---

## Prompt 貢獻

`BasePlugin`（位於 `kohakuterrarium.modules.plugin.base`）也可以向 `prompt/aggregator.py` 組裝的系統提示詞貢獻文字：

```python
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext

class HouseRules(BasePlugin):
    name = "house_rules"
    priority = 50                      # 越小越前面
    prompt_renderers = frozenset()     # 這些 renderer 出現或離開時，文字會變

    def get_prompt_content(self, context: PluginContext) -> str | dict[str, str] | None:
        return "Answer in short sentences."

    def presentation_contribution(self, context: PluginContext) -> str | None:
        return None
```

- `get_prompt_content(context) -> str | dict[str, str] | None`：回傳要插入的文字區塊；回傳 `None` 代表不提供內容。KT 在生物的每次請求前詢問；與模型手上的不同時，新文字放在最新訊息旁告訴它，系統提示詞則從下一次重建起包含它。沒有改變時請回傳相同的文字，並且要快：這個 hook 不是 async。`dict` 是好幾個有名稱的部分，哪個改變就只告訴模型那一個；每個部分的開頭請寫自己的標題。
- `presentation_contribution(context) -> str | None`：回傳此外掛在 `## Presenting your answer` 中的部分，或 `None`。
- `priority`：外掛貢獻之間的排序鍵。

框架自己的區段請看 [內建功能參考：提示詞區段](builtins.md#prompt-區段)。自訂外掛一樣透過生物 config 的 `plugins` 欄位註冊。

---

## 外掛怎麼介紹自己

類別屬性，除了 `name` 都可以不寫：

| 屬性 | 意思 |
|---|---|
| `name`、`description` | 設定和指令怎麼叫它，以及清單裡的一句說明。 |
| `priority` | 在外掛之間的順序，數字小的先；不寫是 50。 |
| `applies_to` | `{"agent_names": [...], "model_patterns": [...]}`：只套用在這些生物或模型上。 |
| `listed`、`group_order`、`settings_at` | [清單裡怎麼顯示](../guides/plugins.md#清單裡怎麼顯示外掛)。 |
| `doc_prefix` | 它在 `info` 裡說明頁的前綴。 |
| `prompt_renderers` | 哪些 renderer 出現或離開時，它的提示詞文字會變。 |
| `inherit_fork_policy`、`guards_calls`、`refuses_unchecked`、`copied_to_subagents` | 把關用的，見[上面](#sub-agent-的授權策略)。 |
| `kept_by_creature` | 留在生物那邊的選項：sub-agent 裡那份外掛拿不到，因為生物那一個實例兩邊一起算。 |
| `joins_services` | 在 sub-agent 裡，它的 `runtime_services` 優先於生物的。 |
| `not_for_buds` | [芽體](../guides/become-two.md)開始時不帶的 state key。 |
| `runs_code` | 它會不會啟動程式或執行程式碼，給安全檢查用。 |

| 方法 | 回答什麼 |
|---|---|
| `option_schema()`（class method） | [選項](../guides/plugins.md#外掛的設定)，含型別、預設值、上下限和說明文字。 |
| `current_options(values)`（class method） | 把改過名的選項，換成現在的名字。 |
| `standing()` | 用一個字說它現在的狀態；網頁有對應文字時顯示在旁邊。 |

外掛也能帶網頁上的元件和給它們用的函式，看[UI 擴充](../guides/ui-extensions.md)。

---

## 撰寫外掛

最小的外掛：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginBlockError

class GuardPlugin(BasePlugin):
    async def pre_tool_execute(self, args, **kwargs):
        if kwargs.get("tool_name") == "bash" and "rm -rf" in args.get("command", ""):
            raise PluginBlockError("unsafe command")
        return None  # 保持 args 不變
```

在生物 config 中註冊：

```yaml
plugins:
  - name: guard
    type: custom
    module: ./plugins/guard.py
    class: GuardPlugin
```

執行時可透過 `/plugin toggle guard`（見 [內建功能參考：User commands](builtins.md#使用者命令)）或 HTTP 的外掛切換 endpoint 啟用／停用。

---

## 延伸閱讀

- 概念：[外掛](../concepts/modules/plugin.md)、[用法模式](../concepts/patterns.md)
- 指南：[外掛](../guides/plugins.md)、[自訂模組](../guides/custom-modules.md)
- 參考：[Python API](python.md)、[設定檔](configuration.md)、[內建功能](builtins.md)
