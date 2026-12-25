---
title: 外部生物
summary: 把外部 agent harness 當作生物執行，綁定到套件提供的後端，並選擇它使用哪些 KT 介面。
tags:
  - guides
  - creature
  - packages
---

# 外部生物

外部生物是控制器（思考的迴圈和模型）由別的 agent 程式提供的生物。這種自己跑完整個迴圈的程式或服務，這裡叫 harness。套件透過繼承 `kohakuterrarium.external.ExternalCreature` 來實作它。

`ExternalCreature` 繼承 KT 的生物執行期類別（`Agent`）。引擎、Studio、HTTP/WS API、Web UI、TUI、頻道、輸出接線與工作階段都像對待其他生物一樣使用它。不同的只有一步：一般生物執行 KT 的控制器迴圈，外部生物改為呼叫你寫的 `run_turn`。

有兩個套件帶來可以直接使用的外部生物，只要那個程式已在這台電腦上安裝並登入：[`@kt-claude-code`](https://github.com/Kohaku-Lab/kt-claude-code)（Claude Code）與 [`@kt-agy`](https://github.com/Kohaku-Lab/kt-agy)（Google Antigravity；先 `kt install @kt-agy`，再 `kt run @kt-agy/creatures/agy`）。[連接 Claude Code、Codex、agy 等](connect-agents.md)會替你安裝並啟動它們。本頁其餘部分說明如何自己寫一個。

**迴圈是 harness 的。** KT 不會一步一步指揮它，也不會把它當成模型來用。KT 提供的工具、子代理、規則、核准和輸出，都由 harness 在需要時來呼叫。

## 撰寫子類別

```python
from kohakuterrarium.external import ExternalCreature


class MyHarnessCreature(ExternalCreature):
    interfaces = frozenset({"converse", "tools", "steer", "interrupt", "usage"})

    async def open_harness(self):
        self.client = await connect_to_harness(
            model=self.llm.model,
            system_prompt=self.host.system_prompt(),
            tools=self.host.tools(),
        )

    async def close_harness(self):
        await self.client.close()

    async def run_turn(self, inputs):
        async for event in self.client.turn([item.text for item in inputs]):
            if event.kind == "text":
                await self.host.emit_text(event.text)
            elif event.kind == "tool_call":
                result = await self.host.execute_tool(event.name, event.args, event.id)
                await self.client.send_tool_result(event.id, result.text, result.is_error)
            elif event.kind == "usage":
                await self.host.emit_usage({"context_used": event.used, "context_size": event.size})

    async def steer(self, inputs):
        await self.client.add_input([item.text for item in inputs])

    async def interrupt_turn(self):
        await self.client.cancel()
```

`run_turn` 在 harness 的一輪結束時返回。harness 的所有輸出與動作都透過 `self.host` 回報；KT 把它們轉成與一般輪次相同的輸出事件、活動與工作階段紀錄。

## 子類別鉤子

| 鉤子 | 介面 | 呼叫時機 |
| --- | --- | --- |
| `async open_harness()` | 一律 | Agent 啟動之後（失敗時於下一輪重試） |
| `async close_harness()` | 一律 | Agent 停止之後 |
| `async run_turn(inputs)` | `converse` | 每一輪一次，參數是 `ExternalInput` 列表 |
| `async steer(inputs)` | `steer` | 輪次執行中到達的輸入；使用者的訊息以 KT 的附註開頭，說明手上的任務依然有效 |
| `async interrupt_turn()` | `interrupt` | 使用者中斷正在執行的輪次 |
| `harness_state() -> dict` | `resume` | 每一輪之後與停止時；儲存在工作階段中 |
| `async restore_harness(state)` | `resume` | 恢復的工作階段的第一輪之前，且在儲存狀態的那台機器上；無法用它繼續時拋出例外 |
| `harness_place() -> str` | `fork` | 和 `harness_state()` 一起呼叫：這一輪之後，harness 的對話停在哪裡；說不出來就回傳 `""` |
| `async fork_harness(state, place)` | `fork` | 對話的副本（「從這裡開新的對話繼續」、`/fork`）第一次打開時，取代 `restore_harness`：複製 `state` 的對話到 `place` 為止，在副本裡繼續，原本的對話不動；沒辦法複製就拋出例外 |
| `async set_model(model, options)` | `model` | 切換模型後的下一輪之前 |
| `async system_prompt_changed(prompt)` | `system_prompt` | `host.system_prompt()` 換成新的文字時：第一輪之前、harness 壓縮之後（`compact_done`）、`update_system_prompt(replace=True)` 之後、換了模型、沒有恢復儲存的狀態，以及一天沒有輪次之後又有改變 |

宣告了介面卻沒有實作對應鉤子、使用未知介面名稱、或缺少 `converse`，都會在定義類別時拋出 `TypeError`。

`ExternalInput` 包含 `text`、`kind`（KT 事件類型：`user_input`、`channel_message`、`trigger` 等）、`images`（圖片部分）、`source`、`channel`、`sender` 以及原始事件 `metadata`。

## 介面與預設處理

`ExternalCreature.interfaces` 是子類別實作的介面子集。每個介面都可以不宣告；KT 會使用下列預設處理，KT 的其他部分不需修改即可正常運作。

| 介面 | 宣告時 | 未宣告時（預設） |
| --- | --- | --- |
| `converse` | 必要 | — |
| `system_prompt` | harness 使用 `host.system_prompt()`；之後的改變以文字放在下一個輸入之前 | harness 使用自己的提示詞 |
| `tools` | `host.tools()` / `host.execute_tool()` | harness 不取得 KT 工具 |
| `subagents` | `host.subagents()` / `host.run_subagent()` | 不提供子代理 |
| `triggers` | 輸入攜帶原始訊息文字；`kind`、`channel`、`sender` 說明來源 | 觸發器與頻道事件仍作為對話輸入送達，格式與 KT 控制器相同 |
| `steer` | 輪次中的輸入交給 `steer()` | 輪次中的輸入排隊，目前這一輪結束後作為下一輪送達 |
| `plugin_hooks` | 對 harness 內建工具使用 `host.pre_tool_hook()` | 內建工具不經過 KT 外掛判定（透過 `execute_tool` 執行的 KT 工具一律經過外掛鏈） |
| `approvals` | `host.request_approval()` | 沒有審核往返 |
| `interrupt` | `interrupt_turn()` 要求 harness 停止 | 中斷只標記輪次並取消它正在等待的 KT 工具呼叫；輪次在 harness 結束時結束 |
| `resume` | 儲存並恢復 harness 狀態；在另一台機器上，或 `restore_harness` 拋出例外時，會開始新的對話，聊天裡會說明（類別上的 `resumes_anywhere = True`：狀態在每台機器上都有效） | 恢復的工作階段啟動新的 harness；工作階段歷史仍可見 |
| `fork` | 對話的副本會拿到 harness 對話的副本，切在副本開始的地方 | 副本會開始新的 harness 對話，並以文字拿到之前說過的內容，聊天裡會說明。不知道切在哪裡、在另一台電腦上，或 `fork_harness` 拋出例外時也一樣 |
| `model` | 允許的切換會呼叫 `set_model()` | 拒絕切換模型並給出明確訊息 |
| `usage` | `host.emit_usage()` 更新 Token 與上下文佔用；帶 `cost_usd` 時也更新代理程式回報的金額。`prompt_tokens` 是這一輪的全部輸入，包括快取的部分；`context_used` 是上下文目前的佔用量 | 沒有用量更新 |
| `activity` | `host.emit_activity()` 顯示內建工具呼叫 | 不顯示內建工具呼叫 |
| `thoughts` | `host.emit_thought()` 顯示推理內容 | 捨棄推理內容 |
| `images` | 傳入輸入圖片；`host.emit_image()` 顯示圖片 | 圖片以簡短說明取代；輸出圖片被捨棄 |
| `compaction` | `emit_activity("compact_start" / "compact_done")` 顯示 harness 的壓縮 | 不顯示 |
| `history_edit` | 子類別覆寫 `regenerate_last_response`、`edit_and_rerun`、`rewind_to` | 重新產生 / 編輯 / 回退 / 從其他分支繼續都回答「此生物不支援」；`/branch` 切換還需要覆寫 `select_branch` |

外部生物一律如此：KT 壓縮關閉（`/compact` 回答 "Compaction not configured."），LLM 層級外掛鉤子（`pre_llm_call`、`post_llm_call`）從不觸發，因為不會發生 KT 模型呼叫。它也不能[分化成兩隻](become-two.md)，因為 KT 只有它對話的一部分。

## Host 服務

`self.host` 是一個 `ExternalHost`。

- **`system_prompt()`**：渲染後的 `system.md`（或以 `update_system_prompt(replace=True)` 設定的提示詞）、外掛提供時的「Presenting your answer」段落、生物宣告 `tools` 時的群組與 MCP 段落，以及所有 `update_system_prompt` 附加內容。從不包含 KT 的工具清單、工具文件、呼叫語法、輸出格式與執行模型段落。harness 的對話持續期間它一直回傳同樣的文字，harness 的提示詞快取因此保持有效；開啟或恢復對話時原樣傳入。
- **`begins_anew()`**：harness 在生物執行中失去了對話、要開始新的對話時呼叫，並且要在為新對話取用 `system_prompt()` 之前。聊天會說這隻生物不知道之前說過什麼，提示詞與記憶裡的筆記也會再給一次。恢復工作階段時失去的對話，由 `restore_harness` 拋出例外來表示。
- **`tools()`** 回傳生物可見且已開啟之工具的 `ExternalTool(name, description, parameters)`（工具開關與外掛可見性生效）。**`execute_tool(name, args, call_id)`** 透過 `pre_tool_dispatch`、執行器及其 `pre/post_tool_execute` 鏈（sandbox、permgate、repeat guard、budget 等）執行真正的 KT 工具，像模型工具呼叫一樣記錄，並回傳 `ExternalToolResult(text, images, is_error, job_id, metadata)`。呼叫一律執行完成才返回；中斷會取消它們。
- **`subagents()`** / **`run_subagent(name, task, call_id)`** 執行一般的 KT 子代理。子代理需要自己的模型：繼承父模型的子代理會以明確的錯誤失敗，上下文分叉類子代理不會提供。
- **`pre_tool_hook(name, args, *, call_id="", call_name="")`** 為 harness 內建工具執行 `pre_tool_execute` 外掛鏈但不執行任何東西，回傳 `HookDecision`（`allow`、帶新 `args` 的 `modify`、或帶 `message` 的 `deny`）。請依相近的 KT 工具命名內建工具（`bash`、`read`、`write` 等），讓感知路徑與指令的外掛套用其規則。`agreed` 為真時，使用者已經被問過這一次呼叫並且允許了：harness 不要再問一次。`call_id` 和 `call_name` 是這次呼叫在 `emit_activity` 裡的 `id` 和 `name`；使用者的回答會顯示在它那一行。
- **`request_approval(title, details, options, *, default=None, timeout_s=None, tool="", args=None, call_id="", call_name="")`** 詢問使用者，回傳所選選項 id（無人回答時回傳預設值）。問的是工具呼叫時，像 `pre_tool_hook` 那樣給出 `tool` 和 `args`，選項要帶 ACP 的 `kind`：`allow_once` 和 `reject_once` 各一個。使用者看到的就是 KT 自己在工具呼叫前的詢問，用他們的語言，並有「這個工作階段都允許」和「全部允許，之後不再問」。以前選過其中之一時不會再問，直接回傳 `allow_once` 的 id。`allow_always` 的選項不會顯示，由 KT 的「這個工作階段都允許」代替。`call_id` 和 `call_name` 同 `pre_tool_hook`。沒有 `tool` 時，照原樣顯示你的 `title`、`details` 和選項文字。
- **輸出接收器**：`emit_text`、`emit_thought`、`emit_activity(kind, payload)`（`tool_start` / `tool_update` / `tool_done` / `tool_error`，payload 含 `id`、`name`、`args`、`output`、`error`）、`emit_usage`、`emit_image` 與 `end_turn(reason, error=None)`。未宣告介面的接收器會捨棄輸入；`end_turn` 之後的輸出被捨棄。
- **什麼都沒來**的時間到了 20 秒，聊天會像對模型一樣，說服務收到了請求，還沒有開始回答。時間從這一輪開始、以及最後一個工具呼叫結束時算起，到有文字或下一個呼叫為止。有推理內容時改說模型在思考。在 `run_turn` 裡，`tell_sign(Sign.THINKS)` 不帶文字也能告知這件事，`tell_sign(Sign.WORKS)` 表示有動靜（`kohakuterrarium.llm.stream.signs`）。`tell_again(attempt, of)` 表示服務沒有回答、harness 正在再問一次，聊天會立刻顯示。沒有宣告 `activity` 的 harness 不會有這一行，因為 KT 不知道它的工具呼叫。
- **`session_store`**：生物的工作階段儲存，或 `None`。

## 將後端綁定到生物類別

套件的 `llm_backends:` 條目新增 `creature_class`：

```yaml
llm_backends:
  - name: my-harness
    module: my_pkg.harness
    class: HarnessProvider        # 設定 creature_class 時可省略
    creature_class: MyHarnessCreature   # 或 "other.module:Class"
    credentials: external

llm_presets:
  - {name: fast, provider: my-harness, model: fast-model}
  - {name: deep, provider: my-harness, model: deep-model}
```

- 選擇綁定後端的模型（`llm=`、`llm_profile:`、預設模型、recipe、恢復的工作階段）時，建構的是綁定的類別而不是一般生物。所有建構路徑都經過 `Agent(...)`，由它做出選擇。
- 外部生物的 `agent.llm` 是一個身分控制代碼（模型名稱、識別碼、上下文大小），供狀態顯示使用。任何把它當作模型使用的嘗試都會拋出 `ExternalBackendBindingError`。存在時，供應商 `class` 用於模型列表（`model_discovery`）與 `kt doctor`；KT 從不把它建構為模型。
- KT 在其他地方都拒絕把綁定後端當作模型：一般生物的模型、壓縮或摘要模型、子代理模型、`validate.ping`。`validate.llm` / `kt doctor` 改為檢查生物類別能否匯入。

<a id="模型選擇旗標"></a>

### 選擇模型的選項

已綁定條目可以設定兩個可選布林值，限制生物可以選擇的模型。兩者預設都是 `false`，且都需要 `creature_class`：

```yaml
llm_backends:
  - name: my-harness
    creature_class: my_pkg.harness:MyHarnessCreature
    exclusive_models: true   # 只有 MyHarnessCreature 生物可以選擇這些模型
    locked_creature: true    # MyHarnessCreature 生物只能選擇這些模型
```

| 標記 | 效果 | 拒絕訊息 |
| --- | --- | --- |
| `exclusive_models` | 只有該條目 `creature_class` 的生物可以選擇此後端的模型。 | `Models of backend 'X' can only be used by <class> creatures` |
| `locked_creature` | 該條目 `creature_class` 的生物只能選擇此後端的模型。 | `This creature ('name') can only use models of backend 'X'` |

- 每次切換模型都會檢查選項：`agent.switch_model()`、CLI 與 TUI 中的 `/model`、Studio，以及 HTTP 切換路由（回傳 `400`）。拒絕時拋出 `ModelSelectionRestrictedError`（一種 `ValueError`），目前模型保持不變。
- 選擇器使用同一規則。模型列表（`/api/settings/models`、`/api/configs/models`、profiles、後端記錄與類型、探索結果列）帶有 `exclusive_to`：`creature_class` 的 id，或 `null`。生物狀態帶有 `creature_class`（後端綁定了該生物的類別時為其 id）和 `locked_backend`（後端名稱，或 `null`）。Web 模型切換器隱藏 `exclusive_to` 與目前生物類別不同的後端；設定了 `locked_backend` 時只顯示該後端。`/model` 與 TUI 選擇器只列出可選擇的模型。
- 兩個標記都關閉時，KT 不加入任何選擇規則。一般生物選擇已綁定後端的模型時仍會進入供應商建構流程，該流程拒絕已綁定的後端（`ExternalBackendBindingError`）。宣告了 `model` 的外部生物會在下一輪之前透過 `set_model()` 收到每次選擇（包括其他後端的模型），並可以在其中拒絕；失敗時恢復舊模型。未宣告 `model` 時，所有切換都會以 `ExternalCreatureUnsupportedError` 拒絕。

## 測試套件

`kohakuterrarium.testing.external.ScriptedExternalCreature` 透過 host 播放輪次腳本，並記錄 KT 交給它的內容。以較窄的 `interfaces` 子類別化它即可測試預設處理，或把它綁定到測試後端以端到端測試套件的綁定。
