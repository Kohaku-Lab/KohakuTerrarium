---
title: 外部生物
summary: 把外部 agent harness 當生物跑、綁到套件提供的後端，並選它用哪些 KT 介面。
tags:
  - guides
  - creature
  - packages
---

# 外部生物

外部生物是控制器（思考的迴圈和模型）由別的 agent 程式提供的生物。這種自己跑完整個迴圈的程式或服務，這裡叫 harness。套件繼承 `kohakuterrarium.external.ExternalCreature` 來實作它。

`ExternalCreature` 繼承 KT 的生物執行期類別（`Agent`）。引擎、Studio、HTTP/WS API、網頁、TUI、頻道、輸出接線和對話都像對其他生物一樣用它。不同只有一步：一般生物跑 KT 的控制器迴圈，外部生物改叫你寫的 `run_turn`。

有兩個套件帶現成的外部生物，只要那個程式已經裝在這台電腦並登入：[`@kt-claude-code`](https://github.com/Kohaku-Lab/kt-claude-code)（Claude Code）和 [`@kt-agy`](https://github.com/Kohaku-Lab/kt-agy)（Google Antigravity；先 `kt install @kt-agy`，再 `kt run @kt-agy/creatures/agy`）。[連接 Claude Code、Codex、agy 等](connect-agents.md)會幫你裝好並啟動。本頁其他部分講怎麼自己寫一個。

**迴圈是 harness 的。** KT 不一步一步指揮它，也不把它當模型用。KT 給的工具、sub-agent、規則、核准和輸出，都由 harness 需要時來叫。

## 寫子類別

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

`run_turn` 在 harness 的一輪結束時回傳。harness 的所有輸出和動作都透過 `self.host` 回報；KT 轉成跟一般輪次一樣的輸出事件、活動和對話紀錄。

## 子類別 hook

| hook | 介面 | 呼叫時機 |
| --- | --- | --- |
| `async open_harness()` | 一律 | agent 啟動之後（失敗時於下一輪重試） |
| `async close_harness()` | 一律 | agent 停止之後 |
| `async run_turn(inputs)` | `converse` | 每一輪一次，參數是 `ExternalInput` 列表 |
| `async steer(inputs)` | `steer` | 輪次執行中到達的輸入；使用者的訊息以 KT 的附註開頭，說明手上的任務依然有效 |
| `async interrupt_turn()` | `interrupt` | 使用者中斷正在執行的輪次 |
| `harness_state() -> dict` | `resume` | 每一輪之後與停止時；儲存在對話中 |
| `async restore_harness(state)` | `resume` | 恢復的對話的第一輪之前，且在儲存狀態的那台電腦上；無法用它繼續時拋出例外 |
| `harness_place() -> str` | `fork` | 和 `harness_state()` 一起呼叫：這一輪之後，harness 的對話停在哪裡；說不出來就回傳 `""` |
| `async fork_harness(state, place)` | `fork` | 對話的副本（「從這裡開新的對話繼續」、`/fork`）第一次打開時呼叫，取代 `restore_harness`：把 `state` 的對話複製到 `place` 為止，在副本裡繼續，原本的對話不動；沒辦法複製就拋出例外 |
| `async set_model(model, options)` | `model` | 切換模型後的下一輪之前 |
| `async system_prompt_changed(prompt)` | `system_prompt` | `host.system_prompt()` 換成新的文字時：第一輪之前、harness 壓縮之後（`compact_done`）、`update_system_prompt(replace=True)` 之後、換了模型、沒有恢復儲存的狀態，以及一天沒有輪次之後又有改變 |

宣告了介面卻沒有實作對應 hook、使用未知介面名稱、或缺少 `converse`，都會在定義類別時拋出 `TypeError`。

`ExternalInput` 包含 `text`、`kind`（KT 事件類型：`user_input`、`channel_message`、`trigger` 等）、`images`（圖片部分，內容是 `data:` URL）、`source`、`channel`、`sender`、原始事件 `metadata`，以及 `files`：`text` 寫出名稱和本機位置的那些檔案，沒有宣告 `images` 時也包含圖片。

## 介面和預設處理

`ExternalCreature.interfaces` 是子類別實作的介面子集。每個都可以不宣告；KT 用下面的預設處理，KT 其他部分不用改就能正常運作。

| 介面 | 宣告時 | 未宣告時（預設） |
| --- | --- | --- |
| `converse` | 必要 | — |
| `system_prompt` | harness 使用 `host.system_prompt()`；之後的改變以文字放在下一個輸入之前 | harness 使用自己的提示詞 |
| `tools` | `host.tools()` / `host.execute_tool()` | harness 不取得 KT 工具 |
| `subagents` | `host.subagents()` / `host.run_subagent()` | 不提供 sub-agent |
| `triggers` | 輸入攜帶原始訊息文字；`kind`、`channel`、`sender` 說明來源 | 觸發器與頻道事件仍作為對話輸入送達，格式與 KT 控制器相同 |
| `steer` | 輪次中的輸入交給 `steer()` | 輪次中的輸入排隊，目前這一輪結束後作為下一輪送達 |
| `plugin_hooks` | 對 harness 內建工具使用 `host.pre_tool_hook()` | 內建工具不經過 KT 外掛判定（透過 `execute_tool` 執行的 KT 工具一律經過外掛鏈） |
| `approvals` | `host.request_approval()` | 沒有審核往返 |
| `interrupt` | `interrupt_turn()` 要求 harness 停止 | 中斷只標記輪次並取消它正在等待的 KT 工具呼叫；輪次在 harness 結束時結束 |
| `resume` | 儲存並恢復 harness 狀態；在另一台電腦上，或 `restore_harness` 拋出例外時，會開始新的對話，聊天裡會說明（類別上的 `resumes_anywhere = True`：狀態在每台電腦上都有效） | 恢復的對話啟動新的 harness；對話歷史仍可見 |
| `fork` | 對話的副本會拿到 harness 對話的副本，切在副本開始的地方 | 副本會開新的 harness 對話，之前講過的內容用文字給它，聊天裡會說明。不知道切在哪裡、狀態在另一台電腦上，或 `fork_harness` 拋出例外時也一樣 |
| `model` | 允許的切換會呼叫 `set_model()` | 拒絕切換模型並給出明確訊息 |
| `usage` | `host.emit_usage()` 更新 token 與 context 佔用；帶 `cost_usd` 時也更新外部程式回報的金額。`prompt_tokens` 是這一輪的全部輸入，包括快取的部分；`context_used` 是 context 目前的佔用量 | 沒有用量更新 |
| `activity` | `host.emit_activity()` 顯示內建工具呼叫 | 不顯示內建工具呼叫 |
| `thoughts` | `host.emit_thought()` 顯示推理內容 | 捨棄推理內容 |
| `images` | 傳入輸入圖片；`host.emit_image()` 顯示圖片 | `text` 寫出每張輸入圖片的檔案路徑；輸出圖片被捨棄 |
| `compaction` | `emit_activity("compact_start" / "compact_done")` 顯示 harness 的壓縮 | 不顯示 |
| `history_edit` | 子類別覆寫 `regenerate_last_response`、`edit_and_rerun`、`rewind_to` | 重新產生 / 編輯 / 回退 / 從其他分支繼續都回答「此生物不支援」；`/branch` 切換還需要覆寫 `select_branch` |

外部生物一律如此：KT 壓縮關閉（`/compact` 回「Compaction not configured.」），LLM 層級的外掛 hook（`pre_llm_call`、`post_llm_call`）從不觸發，因為不會有 KT 模型呼叫。它也不能[分化成兩隻](become-two.md)，因為 KT 只有它對話的一部分。

## Host 服務

`self.host` 是一個 `ExternalHost`。

- **`system_prompt()`**：渲染過的 `system.md`（或用 `update_system_prompt(replace=True)` 設的提示詞）、外掛提供時的「Presenting your answer」段落、生物宣告 `tools` 時的群組和 MCP 段落，以及所有 `update_system_prompt` 附加內容。永遠不含 KT 的工具清單、工具文件、呼叫語法、輸出格式和執行模型段落。harness 的對話持續期間它一直回同樣的文字，harness 的提示詞快取才有效；開啟或恢復對話時原樣傳入。
- **`begins_anew()`**：harness 在生物執行中弄丟對話、要開新對話時呼叫，而且要在替新對話取 `system_prompt()` 之前。聊天會說這隻不知道之前講過什麼，提示詞和記憶裡的筆記會再給一次。恢復對話時弄丟的，由 `restore_harness` 丟例外表示。
- **`tools()`** 回傳生物看得到且開著的工具的 `ExternalTool(name, description, parameters)`（工具開關和外掛可見性生效）。**`execute_tool(name, args, call_id)`** 經過 `pre_tool_dispatch`、執行器和它的 `pre/post_tool_execute` 鏈（sandbox、permgate、repeat guard、budget 等）執行真的 KT 工具，像模型的工具呼叫一樣記錄，回傳 `ExternalToolResult(text, images, is_error, job_id, metadata)`。呼叫一定跑完才回傳；中斷會取消它們。
- **`subagents()`** / **`run_subagent(name, task, call_id)`** 跑一般 KT sub-agent。sub-agent 需要自己的模型：繼承父模型的會用明確的錯誤失敗，context 分叉類的不提供。
- **`pre_tool_hook(name, args, *, call_id="", call_name="")`** 替 harness 內建工具跑 `pre_tool_execute` 外掛鏈但不執行任何東西，回傳 `HookDecision`（`allow`、帶新 `args` 的 `modify`、或帶 `message` 的 `deny`）。請把內建工具照相近的 KT 工具命名（`bash`、`read`、`write` 等），認得路徑和指令的外掛才套得上規則。`agreed` 為真表示使用者已經被問過這次呼叫並允許：harness 不要再問。`call_id` 和 `call_name` 是這次呼叫在 `emit_activity` 裡的 `id` 和 `name`；使用者的回答顯示在它那一行。
- **`request_approval(title, details, options, *, default=None, timeout_s=None, tool="", args=None, call_id="", call_name="")`** 問使用者，回傳選到的選項 id（沒人回時回預設值）。問的是工具呼叫時，像 `pre_tool_hook` 那樣給 `tool` 和 `args`，選項要帶 ACP 的 `kind`：`allow_once` 和 `reject_once` 各一個。使用者看到的是 KT 自己工具呼叫前的詢問，用他的語言，有「這段對話裡都允許」和「全部允許，之後不再問」。以前選過其中之一就不再問，直接回 `allow_once` 的 id。`allow_always` 的選項不顯示，由 KT 的「這段對話裡都允許」代替。`call_id` 和 `call_name` 同 `pre_tool_hook`。沒有 `tool` 時照原樣顯示你的 `title`、`details` 和選項文字。
- **輸出接收器**：`emit_text`、`emit_thought`、`emit_activity(kind, payload)`（`tool_start` / `tool_update` / `tool_done` / `tool_error`，payload 含 `id`、`name`、`args`、`output`、`error`）、`emit_usage`、`emit_image`、`end_turn(reason, error=None)`。沒宣告介面的接收器丟掉輸入；`end_turn` 之後的輸出也丟掉。
- **什麼都沒來**到 20 秒時，聊天會像對模型一樣說服務收到請求了、還沒開始回答。從這一輪開始、以及最後一個工具呼叫結束時起算，到有文字或下一個呼叫為止。有推理內容時改說模型在思考。`run_turn` 裡 `tell_sign(Sign.THINKS)` 不帶文字也能告知，`tell_sign(Sign.WORKS)` 表示有動靜（`kohakuterrarium.llm.stream.signs`）。`tell_again(attempt, of)` 表示服務沒回答、harness 正在再問一次，聊天立刻顯示。沒宣告 `activity` 的 harness 沒有這一行，因為 KT 不知道它的工具呼叫。
- **`session_store`**：生物的對話紀錄，或 `None`。
## 把後端綁到生物類別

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

- 選到綁定後端的模型（`llm=`、`llm_profile:`、預設模型、recipe、恢復的對話）時，建的是綁定的類別而不是一般生物。所有建構路徑都經過 `Agent(...)`，由它決定。
- 外部生物的 `agent.llm` 是身分用的代碼（模型名稱、識別碼、context 大小），給狀態顯示用。任何把它當模型用的嘗試都丟 `ExternalBackendBindingError`。有的話，供應商 `class` 用在模型清單（`model_discovery`）和 `kt doctor`；KT 永遠不把它建成模型。
- KT 其他地方都不准把綁定後端當模型：一般生物的模型、壓縮或摘要模型、sub-agent 模型、`validate.ping`。`validate.llm` / `kt doctor` 改查生物類別能不能 import。

<a id="模型選擇旗標"></a>

### 限制能選的模型

已綁定的條目可以設兩個選填布林值，限制生物能選的模型。兩個預設都是 `false`，都需要 `creature_class`：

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

- 每次切換模型都檢查：`agent.switch_model()`、CLI 和 TUI 的 `/model`、Studio，以及 HTTP 切換 route（回 `400`）。拒絕時丟 `ModelSelectionRestrictedError`（一種 `ValueError`），目前模型不變。
- 選單用同一套規則。模型清單（`/api/settings/models`、`/api/configs/models`、profiles、後端紀錄和類型、探索結果列）帶 `exclusive_to`：`creature_class` 的 id 或 `null`。生物狀態帶 `creature_class`（後端綁了這隻的類別時是它的 id）和 `locked_backend`（後端名稱或 `null`）。網頁模型切換器把 `exclusive_to` 和目前生物類別不同的後端藏起來；設了 `locked_backend` 就只顯示那個。`/model` 和 TUI 選單只列能選的。
- 兩個旗標都關時 KT 不加任何選擇規則。一般生物選已綁定後端的模型仍會進供應商建構流程，它會拒絕已綁定後端（`ExternalBackendBindingError`）。宣告了 `model` 的外部生物在下一輪前透過 `set_model()` 收到每次選擇（含別的後端的模型），可以在裡面拒絕；失敗就回到舊模型。沒宣告 `model` 時所有切換都以 `ExternalCreatureUnsupportedError` 拒絕。

## 測試套件

`kohakuterrarium.testing.external.ScriptedExternalCreature` 透過 host 照腳本播一輪，並記下 KT 給它的內容。用比較窄的 `interfaces` 繼承它就能測預設處理，或綁到測試後端端到端測套件的綁定。
