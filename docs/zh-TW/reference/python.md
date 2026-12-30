---
title: Python API
summary: kohakuterrarium 的公開介面：errors、agent、輪次結果、Terrarium 引擎、生物、對話、packages、browser、compose、validate 與 testing。
tags:
  - reference
  - python
  - api
---

# Python API

公開 Python 介面的參考。`tests/unit/test_docs_python_reference.py` 會拿本頁大部分的名稱與參數對照原始碼。

平常需要的東西都可以從套件根目錄 import：

```python
import kohakuterrarium as kt

kt.Agent          # single-agent runtime
kt.Terrarium      # multi-agent engine
kt.Creature       # running-agent handle inside the engine
kt.Studio         # management facade (catalog / sessions / persistence)
kt.tool           # @kt.tool: plain function -> agent tool
kt.FunctionTool   # the class @kt.tool produces
kt.SessionReader  # read-only .kohakutr inspection
kt.SessionStore   # raw session persistence
kt.TurnResult, kt.TextChunk, kt.Activity, kt.TurnEnded   # turn surface
kt.EngineEvent, kt.EventKind, kt.EventFilter             # engine events
kt.ConnectionResult, kt.DisconnectionResult              # topology results
kt.errors         # typed exception hierarchy
kt.validate       # pre-flight validation helpers
kt.ContextSnapshot                                       # a copy of a conversation
kt.__version__    # the version of KT
```

`compose`、`packages`、`browser` 與 `testing` 是子套件，要自己 import (`from kohakuterrarium import packages`、`from kohakuterrarium.compose import agent, factory, pure`、`from kohakuterrarium.testing.llm import ScriptedLLM`)。

一步步的說明在：[從 Python 使用](../guides/programmatic-usage.md)、[用 Python 寫流程](../guides/composition.md)、[對話](../guides/sessions.md)、[套件](../guides/packages.md)。`Studio` 的說明在 [Studio](../guides/studio.md) 與 [Studio](../concepts/studio.md)。

---

## 錯誤與嚴格模式

模組：`kohakuterrarium.errors`。框架在程式化介面上拋出的每個錯誤都繼承自 `KTError`，所以一個 `except` 就能全部接住。許多子類別同時也繼承同一種失敗過去拋出的內建例外 (`FileNotFoundError` / `ValueError` / `TimeoutError`)，既有的 `except` 寫法不用改。

- `KTError`：所有 KohakuTerrarium 錯誤的基底類別。
- `InstallNotWholeError(KTError, ImportError)`：KT 需要的函式庫缺少或版本不合；訊息會寫出是哪一個，以及修復安裝的指令。從 `kohakuterrarium` 本身取用名稱時（`from kohakuterrarium import Agent`）才會拋出。
- 設定：
  - `ConfigError(KTError, ValueError)`：agent / 生態瓶設定內容無效。
  - `ConfigNotFoundError(ConfigError, FileNotFoundError)`：設定路徑或 `@pkg` 參照找不到。
  - `ClosedPathError(ConfigError, PermissionError)`：設定或它指到的檔案位在不對生物開放的資料夾。
- 套件：
  - `PackageError(KTError, RuntimeError)`：套件系統錯誤的基底。
  - `PackageRefError(PackageError, ValueError)`：`@` 參照格式錯誤。
  - `PackageNotInstalledError(PackageError, FileNotFoundError)`：`@<pkg>/...` 指到未安裝的套件。
  - `PackagePathNotFoundError(PackageError, FileNotFoundError)`：套件存在，但子路徑不存在。
- LLM：
  - `LLMError(KTError)`：供應商建構或呼叫失敗。
  - `LLMNotConfiguredError(LLMError, ValueError)`：解析不出可用的 LLM (缺金鑰、profile 不存在)。
  - `ProviderMissingError(LLMNotConfiguredError)`：模型指明的供應商沒有設定。
  - `NoModelYetError(LLMNotConfiguredError)`：還沒有連接任何模型，也沒有指明模型。
  - `UnusableResponseError(LLMError)`：供應商拒絕了請求，或回傳了該輪無法使用的回應（始終不符合 schema，或在輸出上限內沒有寫出回答）；帶有 `reason`、`category`、`declined` 與 `keep_text`。
  - `CutCallError(UnusableResponseError)`：回答寫到工具呼叫中途時被輸出上限截斷；`tool` 是呼叫的名稱，`size` 是參數的字元數，`start` 與 `end` 是參數的開頭與結尾。
  - `CutThoughtError(UnusableResponseError)`：還沒寫出任何文字或呼叫，整個輸出上限就全用在 thinking 上了。
  - `ResponseStreamError(LLMError)`：回應失敗，或沒有確認完成就結束；`code` 是 `response_unconfirmed`、`response_failed` 或 `response_incomplete`。
  - `ForeignAnswerError(LLMError)`：那個位址回答的不是模型服務；帶有 `address`、`body` 與 `status_code`。
  - `MediaReferenceError(LLMError)`：請求需要的圖片或檔案無法讀取。
- 對話：
  - `SessionError(KTError)`：持久化 / 恢復失敗。
  - `SessionNotResumableError(SessionError, ValueError)`：檔案存在但無法恢復。
  - `SessionNotFoundError(SessionError, NotFoundError, FileNotFoundError)`：指名的對話不存在。
  - `SessionDamagedError(SessionNotResumableError, ConflictError)`：檔案損壞；恢復時還能救回內容時 `damage` 是 `repairable`，否則是 `unreadable`。
  - `SessionLockedError(SessionError, ConflictError, RuntimeError)`：另一個寫入者開著這個檔案；知道是誰時有 `holder_pid`。
  - `GraphManifestError(SessionNotResumableError)`：儲存的圖無法使用。底下有 `GraphManifestVersionError` 與 `GraphManifestPersistenceError`。
- 輪次執行：
  - `TurnError(KTError)`：輪次失敗 (供應商錯誤、工具無法復原的崩潰)。
  - `TurnTimeoutError(TurnError, TimeoutError)`：輪次超出 `timeout=` 預算並被取消。
  - `HeldUpError(KTError, RuntimeError)`：套件的程式碼一直執行而沒有 `await`，直到 KT [結束它](../guides/serving.md#伺服器停止回應時)；有 `seconds` 與它所在的那一行 `place`。
  - `FlowStoppedError(TurnError)`：有人停下了 [pipeline](#compose) 其中一步的生物，整條 pipeline 也跟著停。
  - `NotDoneError(TurnError)`：`.until()` 跑滿了輪數；`last` 是最後一次的輸出。
  - `AgentNotRunningError(KTError, RuntimeError)`：操作需要已啟動的 agent。
  - `WrongLoopError(KTError, RuntimeError)`：在另一個 event loop 裡要求 agent 做一輪。
  - `ShutdownIncompleteError(KTError, TimeoutError)`：`stop` 在所有 task 結束之前就回傳；`report` 是 `ShutdownReport`。
  - `ConversationSealedError(KTError, RuntimeError)`：這樣停止之後還有東西要寫進對話。
  - `HistoryMutationConflictError(ConflictError)`：現在不能編輯、重新產生或切換分支，例如輪次正在進行；帶有 `code` 與 `data`。
- MCP：
  - `MCPError(KTError)`：MCP 伺服器條目與連線錯誤的基底類別。
  - `MCPConfigError(MCPError, ConfigError)`：條目無效（未知 transport、未設定的 `${VAR}`）。
  - `MCPConnectionError(MCPError, ConnectionError)`：伺服器無法連上或拒絕握手；帶有 `server`、`url`、`status`。
  - `MCPCommandNotFoundError(MCPConnectionError, FileNotFoundError)`：stdio 伺服器的指令無法啟動。
  - `MCPTimeoutError(MCPConnectionError, TimeoutError)`：握手沒有在 `connect_timeout` 內完成。
- 和請求有關的 (給 studio 層用；HTTP adapter 會對應到狀態碼)：`NotFoundError(KTError, KeyError)`、`InvalidRequestError(KTError, ValueError)`、`ConflictError(KTError)`。更細的有 `ArtifactDeletedError(NotFoundError)`、帶有 `code` 的 `ChannelRenameError(ConflictError)` 與 `WorkspaceMoveError(ConflictError)`、帶有 `code` 的 `WorkspaceFileError(KTError)`、`ProjectsFileError(KTError, RuntimeError)`，以及電腦沒有回答時的 `UnansweredError(KTError, ConnectionError)` (`machine`、`code`)。
- 外掛：`PluginToolConflictError(ConflictError, ValueError)`：外掛貢獻的工具名稱已被註冊。
- 外部生物 (由另一個程式執行的生物)：`ExternalCreatureError(KTError)`；底下有 `ExternalCreatureUnsupportedError` (它做不到這件事)、`ExternalBackendBindingError(ExternalCreatureError, LLMNotConfiguredError)` (它的供應商被拿去當別的生物的模型) 與 `ModelSelectionRestrictedError` (它不允許這個模型)。
- 輸出：`RendererUnavailable(KTError, RuntimeError)`：沒有任何接上的輸出能畫出要求的 renderer。
- 外掛用來拒絕呼叫的 `PluginBlockError` 在 `kohakuterrarium.modules.plugin`。

**預設嚴格。** 程式化建構子 (`Agent.build`、`Agent.from_path`、`Terrarium.add_creature`、`Terrarium.apply_recipe`) 都帶 `strict: bool = True`：解析不出的 LLM、不認識的工具、壞掉的外掛，以及無法載入的觸發器或 sub-agent 條目會直接拋錯，不會悄悄降級。互動式前端會傳 `strict=False`。`Agent.run` / `Creature.run` 失敗時預設拋出 `TurnError` / `TurnTimeoutError`，除非你傳 `raise_on_error=False`。

```python
import kohakuterrarium as kt

try:
    agent = await kt.Agent.build("@kt-biome/creatures/general")
except kt.errors.KTError as e:
    print(f"setup failed: {e}")
```

---

## agent

模組：`kohakuterrarium.core.agent` (re-export 為 `kohakuterrarium.Agent`)。單 agent 執行期：LLM 控制器、工具、觸發器、sub-agent、I/O。

建構：

- `await Agent.build(config, *, llm=None, pwd=None, works_at=None, package_tools_here=None, io="config", strict=True, tools=None, plugins=None, subagents=None, outputs=None, user_commands=None, input_module=None, output_module=None, session=None, environment=None) -> Agent`：標準的程式化建構子。
  - `config`：設定資料夾路徑、`@pkg/...` 參照，或一個 `AgentConfig` 實例。
  - `llm`：供應商實例 (例如 `ScriptedLLM`)、選擇器字串 (profile / preset 名稱、`provider/model[@variations]`，或代表使用者預設模型的 `default`)、`LLMProfile`，或 `None` (從設定解析)。
  - `works_at`、`package_tools_here`：讓工具[在另一個地方工作](../guides/work-elsewhere.md)，和 config 的同名欄位一樣。
  - `io`：`"config"` (依宣告啟動 I/O)、`"none"` (停用輸入)、`"headless"` (停用輸入且靜音預設輸出；批次任務的預設)。明確指定的 `input_module` / `output_module` 優先於 `io`。
  - `pwd`：生物工作的資料夾；沒有給就用 process 目前的資料夾。資料夾不存在時生物照樣啟動，`MissingFolderWarning` 會說出是哪個資料夾。
  - `tools` / `plugins` / `subagents`：在系統提示詞聚合之前註冊的實例 (`kt.tool` adapter、`BasePlugin` 物件、`SubAgentConfig`)。
  - `outputs`：額外的具名輸出 `{name: OutputModule}`；`user_commands`：額外的 slash 指令 `{name: UserCommand}`。
  - 回傳已設定好、但**尚未啟動**的 agent。
- `Agent.from_path(config_path, *, input_module=None, output_module=None, session=None, environment=None, llm=None, pwd=None, strict=True, tools=None, plugins=None) -> Agent`：同步的低階建構子；新程式碼請優先用 `build`。

生命週期：

- `async with agent:` 會啟動它並在最後停止；也可以自己成對呼叫 `await agent.start()` / `await agent.stop()`。
- `await agent.run_forever()`：自主主迴圈 (由輸入模組 + 觸發器驅動 agent，直到輸入結束)。`kt run` 走的就是這條路；一次性腳本請改用 `run`。
- `await agent.stop(*, grace=None, force=False) -> ShutdownReport`：沒有 `grace` 時等到一切結束。有 `grace` (秒) 時，時間到就取消還在執行的；`force=True` 立刻取消。被迫取消了什麼，或有東西沒有結束時，拋出 `ShutdownIncompleteError`。
- `agent.interrupt()`：取消進行中的輪次 (非阻塞)。加上 `send_now=True` 時，模型會隨使用者的下一則訊息得知哪些請求被打斷，以便回到那裡。`send_now="<pending_id>"` 只送出那一則排隊的訊息，其他繼續排隊。
- `await agent.interrupt_and_wait(*, timeout=10.0, send_now=False)`：同上，並等到輪次結束。
- `agent.pause()` / `agent.resume()`，以 `agent.paused` 讀取：暫停的 agent 不開始任何輪次；收到的東西在佇列裡等。

輪次驅動 (見[輪次結果與事件](#輪次結果與事件))：

- `await agent.run(content, *, timeout=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`：`commands=True` 會把 `/` 開頭的文字當成斜線指令。不需要輪次的指令得到空的結果。
- `agent.run_stream(content, *, timeout=None, source="programmatic", commands=False) -> AsyncIterator[TurnEvent]`
- `await agent.run_until_settled(content, *, timeout=None, idle_timeout=None, on_wait=None, wait_notice_every=None, enough=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`：這一輪，以及它的背景工作之後帶回來的每一輪。`text` 是最後一段回覆；有結果、訊息或計時器加入這一輪時，前一段回覆就結束。`await agent.wait_until_settled(...)` 只等待、不送出內容；`agent.settled` 表示是否沒有剩下的事。只剩背景工作時，每隔幾秒會呼叫一次 `enough`，回傳 `True` 就不再等。
- `await agent.run_event(event, *, timeout=None, raise_on_error=False) -> TurnResult`：由一個 `TriggerEvent` 開始的輪次。

執行期擴充 (模型從下一次請求起知道每一項)：

- `agent.add_tool(tool, origin=None)`：registry + executor + 提示詞一次搞定；對 `tool_name` 冪等（重新加入會取代工具及其來源）。`origin` 是 `ToolOrigin`，預設為 `runtime`。
- `agent.set_tool_enabled(name, enabled) -> bool`：為此 agent 關閉或開啟工具（對模型隱藏、呼叫時拒絕、隨對話儲存）；回傳狀態是否改變。未註冊的名稱會拋出 `NotFoundError`。以 `agent.is_tool_enabled(name)` 與 `agent.disabled_tools` 讀取。
- `await agent.add_plugin(plugin, *, enabled=True)`：即使在 `start()` 之後加入，也會觸發外掛的 `on_load`。
- `agent.add_subagent(config)`：註冊一個 `SubAgentConfig`；模型從下一輪起就可以呼叫。同名設定會被取代。
- `agent.remove_subagent(name) -> bool`：移除一個 sub-agent；執行中的任務會繼續完成。回傳該 sub-agent 先前是否已註冊。
- `await agent.add_trigger(trigger, trigger_id=None) -> str` / `await agent.remove_trigger(id_or_trigger) -> bool`：加入並啟動一個觸發器，或停止並移除它。
- `agent.set_system_prompt_section(owner, content)`：由 `owner` 管理的一段提示詞；`content` 為空就移除。`agent.update_system_prompt(content, replace=False)` 加進提示詞，或取代全部。
- `agent.add_slip(text, *, source, key=None, in_summary=False, meta=None, lasting=False, any_branch=False) -> str`：隨下一次請求給模型一段文字，使用者在對話裡看不到；還在等待時可用 `agent.withdraw_slip(id)` 收回。
- `agent.refresh_system_prompt()`：依現在成立的內容組合提示詞。提示詞已隨請求送出過時，模型在最新一則訊息旁邊讀到差異，提示詞本身在下一次壓縮時改變。
- `agent.get_system_prompt() -> str`：現在成立的提示詞。`agent.prompt_changes() -> list[str]` 列出已送出的提示詞還沒有的部分。

其他執行期控制：

- `agent.post_event(event) -> asyncio.Future | None`：立刻把一個 `TriggerEvent` 排進佇列，可從 agent 事件迴圈中的任何 task 呼叫。取用該事件的一輪結束時，future 隨之完成；agent 不再接受事件時為 `None`。
- `agent.controller.conversation.change(message, **fields) -> Message`：把 `message` 換成欄位改過的一則（例如 `content`），並傳回新的那則。`Message` 本身不會變，直接設定欄位會丟出 `FrozenInstanceError`。`get_messages()` 列出目前有哪些訊息。
- `agent.waiting_events -> list[dict]`：正在等待執行中（或已暫停）agent 的事件，由舊到新：`id`、`kind`、`from`、`channel`、`preview`、`editable`；帶檔案的使用者訊息還有 `files`（檔名）和 `text`（文字）。
- `await agent.inject_input(content, source="programmatic", pending_id=None) -> bool`：推入輸入但不消費輸出。由執行中的輪次一併帶走、沒有自己的輪次時為 `False`。
- `agent.edit_pending(pending_id, content) -> bool` / `agent.cancel_pending(pending_id) -> bool`：修改或丟棄還在等待的訊息。
- `await agent.regenerate_last_response(...)`、`await agent.edit_and_rerun(message_idx, new_content, ...) -> bool`、`await agent.rewind_to(message_idx)`、`await agent.select_branch(turn_index=None, branch_id=None) -> int`：在新分支上重新回答、改一則訊息再重跑、丟掉之後的內容、從記錄過的分支繼續。agent 忙碌時會拋出 `HistoryMutationConflictError`。
- `await agent.conversation_records() -> list[ConversationRecord]`：目前分支上發生的事，由舊到新（[欄位](plugin-hooks.md#外掛可以向生物要什麼)）。
- `agent.turn_input_ids -> tuple[str, ...]`：目前這一輪已領取的新使用者輸入的 pending id，由舊到新排列；輪次中途併入的輸入從被領取起就列出，即使它最後是空的。沒有輪次在執行時為 `()`。重跑（regenerate / edit）與沒有字串 id 的輸入不計入。
- `agent.switch_model(profile_name) -> str` / `agent.llm_identifier() -> str`
- `agent.attach_session_store(store, *, capture_activity=True)`：接上一個 `SessionStore` sink。
- `agent.set_output_handler(handler, replace_default=False)`
- 屬性：`is_running`、`tools`、`subagents`、`conversation_history`。

```python
import kohakuterrarium as kt

agent = await kt.Agent.build("@kt-biome/creatures/general", io="headless")
await agent.start()
try:
    result = await agent.run("Summarize ./README.md", timeout=300)
    print(result.text)
finally:
    await agent.stop()
```

### context 快照

- `agent.capture_context() -> ContextSnapshot` 是**同步**的，不要 await。它擷取有效對話分支的獨立、不可變快照，不改變父 agent。未完成的原生工具呼叫組會排除在外，讓擷取的前綴對供應商有效。
- `creature.capture_context() -> ContextSnapshot` 與 `engine.capture_context(creature) -> ContextSnapshot` 同步轉交給該生物的 agent。
- `ContextSnapshot` 由 `kohakuterrarium` 匯出。`messages` 與 `provenance` 回傳新解碼的 container，改動它們不會影響快照或父 agent。`to_dict()` / `ContextSnapshot.from_dict(data)` 提供可序列化的往返。`conversation()` 建立另一個獨立的 `Conversation`。
- provenance 記錄來源 agent、分支路徑與檢視、輪次與分支 ID、事件水位、對話路徑，以及可取得時的模型。它說明 context 從哪裡來，不是指向來源分支的即時參照。

```python
from kohakuterrarium import ContextSnapshot

snapshot = agent.capture_context()
serialized = snapshot.to_dict()
restored = ContextSnapshot.from_dict(serialized)
side_context = restored.conversation()
```

擷取快照本身不呼叫 LLM。預設啟用的 `fork` sub-agent 在派發時使用一份快照，並要求隔離的供應商（沿用的模型以 `fork()` 回傳不同實例）；沒有這種隔離的供應商會被拒絕，不會重用。`/btw` 開啟一個保留下來、給使用者看的旁支對話；問題與回答都不會進入父 agent 的 LLM 輸入。限制、接續、持久化與 `fork_enabled: false` 見[sub-agent 指南](../guides/sub-agents.md#fork-和-btw)。

### `@kt.tool` / `FunctionTool`

模組：`kohakuterrarium.modules.tool.function` (re-export 為 `kohakuterrarium.tool` / `kohakuterrarium.FunctionTool`)。把普通的同步或非同步函式變成 agent 工具：名稱取自函式名，描述取自 docstring 第一行，JSON-schema 參數從型別註記產生。同步函式透過 `asyncio.to_thread` 執行。`context` 參數會收到 `ToolContext`。函式的回傳值會變成文字。要讓模型看到圖片，回傳一個 `ImagePart`，或一個含有它的 list (`["Here it is:", ImagePart(url=...)]`)。

- `tool(fn=None, *, name=None, description=None, execution_mode=ExecutionMode.DIRECT, url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False) -> FunctionTool | decorator`：可寫成 `@tool`、`@tool(name=..., description=...)`，或直接呼叫 `tool(existing_fn)`。網路關鍵字設定 sandbox 外掛據以管制的同名 `BaseTool` 屬性（見 [自訂模組](../guides/custom-modules.md#宣告網路使用)）。`changes_nothing` 是 `True`，或以參數為輸入的函式，表示哪些呼叫不需要詢問。
- `FunctionTool(fn, *, name=None, description=None, execution_mode=..., url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False)`：背後的類別。

```python
import kohakuterrarium as kt

@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    return f"{item}: 3 in stock"

agent = await kt.Agent.build("@kt-biome/creatures/general", tools=[check_stock])
```

---

## 輪次結果與事件

模組：`kohakuterrarium.core.turn` (四個型別都從套件根目錄 re-export)。`run`、`run_stream`、`attach` 回傳 / 產出的有型別觀察介面。

- `TurnResult`：一個完整輪次的結果：
  - `status: str`：`"ok"` | `"error"` | `"timeout"` | `"interrupted"` | `"stopped"`（外掛結束了該輪；`error` 寫明原因）| `"rejected"`（這一輪沒有執行：agent 已停止或暫停）。
  - `ok: bool`：property，等於 `status == "ok"`。
  - `text: str`：生物說的全部文字，工具呼叫前後的話之間空一行。串流裡的 `TextChunk` 則是模型寫出來的原樣。
  - `error: str | None`：`status` 不是 ok 時，出了什麼錯。
  - `tool_calls: list[Activity]`：`tool_start` / `tool_done` / `tool_error` 活動。
  - `activities: list[Activity]`：該輪次的所有非文字事件。
  - `usage: dict | None`：供應商有回報時的 token 用量。
  - `duration_s: float`
  - `error_details: dict`：失敗時除了 `error` 之外知道的事。`refusal` 是模型的服務拒絕了什麼：`kind`（`key`、`credit`、`model`、`context` 等）與它的原話 `said`。
  - `interrupted_by_user: bool`：輪次是不是由人打斷的。
  - `correlation_id: str | None`：這一輪回答的是哪個事件。
- `TextChunk`：`text: str`；一段串流出來的 assistant 文字。
- `Activity`：`kind: str`、`detail: str`、`metadata: dict`；非文字事件 (`tool_start`、`tool_done`、`tool_error`、`subagent_start`、`subagent_done`、`processing_start`、`processing_end`、`processing_error`、`session_info`、`ask_text`、帶有 `url` 的 `assistant_image`、對話在回答之外要說的 `file_note`，例如某個外掛失敗了…)。
- `TurnEnded`：`result: TurnResult`；`run_stream` 的終結事件。
- `TurnEvent = TextChunk | Activity | TurnEnded`：串流產出的 union。
- `AgentEventStream`：`Creature.attach()` 背後的觀察者：async context manager + `TurnEvent` 的 async iterator；非破壞性、可多消費者。生物停止時它就結束。

值得知道的行為：

- `run` 在 `"timeout"` 時拋出 `TurnTimeoutError`，在 `"error"` 時拋出 `TurnError`；其他結果會回傳。傳 `raise_on_error=False` 可以永遠拿到 `TurnResult`，自己依 `result.status` 分支。
- `timeout=` 真的會**中斷**輪次 (控制器迴圈被取消並收尾)，不是放任一個還在燒的輪次不管。它從呼叫時開始算，包括排在執行中輪次後面的時間；收尾最多可能再花十秒。等待有人能回答的問題的時間不計入。
- `run_stream` 迭代過程中永遠不拋錯：錯誤會以 `Activity(kind="processing_error")` 浮現，並出現在最後的 `TurnEnded(result)`。要提早離開迴圈，請用 `contextlib.aclosing` 包住它，輪次才會立刻中斷。

```python
async with await kt.Agent.build("@kt-biome/creatures/general", io="headless") as agent:
    async for ev in agent.run_stream("Refactor utils.py"):
        match ev:
            case kt.TextChunk(text=t):
                print(t, end="", flush=True)
            case kt.Activity(kind="tool_start", detail=d):
                print(f"\n[tool] {d}")
            case kt.TurnEnded(result=r):
                print(f"\n[done: {r.status}]")
```

---

## Terrarium 引擎

模組：`kohakuterrarium.terrarium.engine.engine` (re-export 為 `kohakuterrarium.Terrarium`)。多 agent 執行期引擎：托管 process 內所有執行中的生物 (creature)；獨立 agent 就是一張單生物圖。

建構：

- `Terrarium(*, pwd=None, session_dir=None, drive_config=None, drive_registrations=None, drive_store=None, host_resources=True, data_dir=None, limits=None, served=False)`：空的引擎。
  - `session_dir` 會開啟 **autosession**：每張新圖在那裡得到一個 `.kohakutr` 檔案。單獨加入的生物以自己的 id 命名 (`<creature_id>.kohakutr`)；配方的圖，以及合併或分割產生的圖，以圖命名 (`<graph_id>.kohakutr`)。
  - `data_dir`：其中生物的外掛存放檔案的地方，這些檔案比對話活得久；沒有時使用設定目錄。
  - `drive_config`、`drive_registrations`、`drive_store`：見[在 Python 裡使用 Drive](../guides/programmatic-drive.md)。`from_recipe`、`resume` 與 `with_creature` 也接受它們。
  - `host_resources=False`：其中的生物不能使用屬於整台電腦的東西，例如已安裝的瀏覽器 (見 [UI 擴充](../guides/ui-extensions.md))。
  - `limits`：一個 `kohakuterrarium.utils.limits.Limits`，也就是帳號可以做什麼。`None` 表示沒有限制。
  - `served=True`：有人看得到生物的提問，所以問題會等人回答。
- `await Terrarium.from_recipe(recipe, *, pwd=None, llm=None, io="config", session=None) -> Terrarium`：套用配方的引擎 (`TerrariumConfig` 或 YAML 路徑 / `@pkg` 參照)；參數與 `apply_recipe` 相同。
- `await Terrarium.resume(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False) -> Terrarium`：新引擎 + 認領一個存下的對話 (`SessionStore` 或路徑；`llm` 是選擇器字串或供應商)。`io` 與 `add_creature` 相同；預設不啟動已儲存設定裡的輸入。`workspace_overrides` 給個別生物另一個資料夾，不能和 `pwd` 一起用 (見[對話](../guides/sessions.md))。圖片檔案不見時的做法由 `missing_images` 決定：`"warn"`、`"ignore"` 或 `"error"`。`use_all_parts=True` 會使用只有[從別處來的對話](../guides/sessions.md#從別處來的對話)的檔案提到的內容；不寫時不使用它們，並發出 `LeftOutWarning`。
- `await Terrarium.with_creature(config, *, pwd=None, io=None) -> tuple[Terrarium, Creature]`：一次建好引擎 + 一隻生物；`io` 與 `add_creature` 相同。
- `async with Terrarium() as engine: ...`：`__aexit__` 會呼叫 `shutdown()`。

生物的 CRUD：

- `await engine.add_creature(config, *, graph=None, creature_id=None, llm=None, pwd=None, works_at=None, package_tools_here=None, start=True, is_privileged=None, parent_creature_id=None, spawn_limit=None, io=None, strict=True, session=None, name=None, tools=None, plugins=None) -> Creature`
  - `config`：路徑 / `@pkg/...` 參照、`AgentConfig`、`CreatureConfig`，或一個已建好的 `Creature` (對已建好的生物傳建構期 kwargs 會拋錯)。
  - `session`：持久化控制：傳路徑就在那個檔案建立 store；`True` 在預設對話目錄建立 (`session_dir`，否則 `KT_SESSION_DIR`，否則設定目錄裡的 `sessions`)；`False` 即使在 autosession 下也停用持久化；傳 `SessionStore` 直接掛上；`None` (預設) 跟隨引擎 (autosession / 圖既有的 store / 不持久化)。
  - `is_privileged`：這隻生物用 `group_*` 工具變更整張圖，而不只是自己的團隊。`None` (預設) 表示是，除非 `parent_creature_id` 指明了生成它的生物。不會把已建好的生物降權。
  - `spawn_limit`：它最多能開多少隻活著的生物；只能降低它在這條線的位置與設定給它的數字。
  - `io`：路徑或 `AgentConfig` 預設為 `"config"` (執行宣告的輸入與輸出)，`CreatureConfig` 預設為 `"none"`，傳 `io="config"` 才使用它宣告的輸入。`"hosted"` 等於 `"none"`，但不把內容印到終端機：`Studio` 與伺服器用的就是它。
  - `llm` / `strict` / `tools` / `plugins`：契約同 `Agent.build`。
  - `works_at`、`package_tools_here`：讓工具[在另一個地方工作](../guides/work-elsewhere.md)，和 config 的同名欄位一樣。
  - `name`：生成時的顯示名稱覆寫。
- `await engine.remove_creature(creature, *, split=True, subtree=False)`：停止 + 移除；可能觸發圖的自動分割 (`split=False` 讓它保持一張圖)。它開出來的生物和頻道交給開它的那隻；`subtree=True` 會把它開出來的全部一起移除。
- `await engine.bud(creature, *, name="", turn=None, branch=None, folder="", task="", word="") -> Creature`：在同一張圖裡分化出第二隻生物，對話、設定和筆記都一樣；原本那隻不會被打斷。需要有對話。從 `turn` 之後開始，不給就是到現在為止的一切。`folder` 是 `"own"`（Git 專案的 worktree）、`"same"`，或空字串（能有副本就用副本）。`task` 對新的那隻說，`word` 對原本那隻說。見[一隻生物分化成兩隻](../guides/become-two.md)。
- `await engine.give_back(bud) -> Creature`：它寫下原本那隻該知道的事，然後離開。回傳原本那隻，不等那一輪結束。
- `await engine.set_spawn_budget(creature, *, limit=..., first=..., ratio=...)`：變更它最多能開多少隻活著的生物 (`limit`)，或整條線每一隻的規則 (`first`、`ratio`)。`"unlimited"` 表示不限，`"default"` 清除設定。
- `engine.get_creature(creature_id) -> Creature` / `engine.list_creatures() -> list[Creature]`
- Pythonic 存取：`engine[id]`、`id in engine`、`for c in engine`、`len(engine)`。

頻道與拓樸 (圖層的所有頻道都是廣播，每個監聽者都收到每一則訊息)：

- `await engine.add_channel(graph, name, description="", *, direct=False, creator=None, closed=None) -> ChannelInfo`
- `await engine.update_channel(graph, name, *, description=None, closed=None) -> ChannelInfo`：`None` 表示不變。關閉的頻道只有建立者那一方與特權生物能加入成員。
- `await engine.rename_channel(graph, old, new) -> str`
- `await engine.remove_channel(graph, name) -> TopologyDelta`：可能觸發自動分割。
- `await engine.connect(sender, receiver, *, channel=None) -> ConnectionResult`：跨圖連接會自動合併 (環境取聯集、對話儲存合併)。
- `await engine.join_channel_graph(creature, graph_id, channel) -> str`：把一隻生物的圖併進某個頻道的圖，好在那裡接線；回傳那張圖的 id。
- `await engine.enroll_members(graph) -> str`：讓圖裡現有的成員一直待在一起，沒有共用的頻道也一樣，直到有人被移除。
- `await engine.disconnect(sender, receiver, *, channel=None) -> DisconnectionResult`：接收方不再聽；沒有別的聽眾時，傳送方也離開頻道。可能觸發自動分割 (兩側各拿到一份 store 副本)。
- `engine.environment(graph) -> Environment`：圖的即時環境公開 handle (不認識的圖會拋 `KeyError`)。
- `engine.channel(graph, name)`：即時的廣播頻道 handle (或 `None`)：`await ch.send(ChannelMessage(...))` 可以替一張圖播種，`ch.history` 可以觀察流量。
- `engine.get_graph(graph_id) -> GraphTopology` / `engine.list_graphs() -> list[GraphTopology]`
- `await engine.assign_root(creature, *, report_channel="report_to_root") -> RootAssignment`：把一隻生物升為其所屬圖的特權節點，並接好回報頻道。

配方與恢復進引擎：

- `await engine.apply_recipe(recipe, *, graph=None, pwd=None, llm=None, strict=True, start=True, session=None, session_name="", creature_builder=None, created_ids=None, io="config", on_applied=None) -> GraphTopology`：`io` 取 `"config"` (每隻生物宣告的輸入都會執行，讀終端機的除外)、`"none"`、`"hosted"` 或 `"headless"`，意義同 `add_creature`。`session` 遵循 `add_creature` 的契約，但會替整張圖建立一個生態瓶型的 store；`session_name` 不為空時，它從第一筆紀錄起就叫這個名字。
- `await engine.adopt_session(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False, graph_id=None, closed_members=()) -> str`：把存下的對話恢復進這個執行中的引擎；回傳 `graph_id`。儲存的 id 只要沒被執行中的生物或圖占用就會保留，見[恢復後的 id](../guides/session-files.md#恢復後的-id)。
- `await engine.attach_session(graph, store)`：把一個 `SessionStore` 掛到圖上 (傳路徑則就地建立)。
- `engine.successor_of(graph_id) -> str | None`：被合併的圖現在屬於哪張執行中的圖。
- `await engine.checkpoint_graph(graph) -> bool`：儲存圖現在的樣子。

生命週期與輸出接線：

- `await engine.start(creature)` / `await engine.stop(creature)` / `await engine.stop_graph(graph)`
- `await engine.wake(creature) -> bool`：生物沒在執行時啟動它（開始關閉之後不做任何事）；有啟動時回傳 True。來自網頁聊天的使用者輸入（WebSocket、HTTP、laboratory worker）以及 `TerrariumService.inject_input` / `chat` 都經過它，所以傳訊息給已停止（未移除）的生物會讓它重新執行。
- `await engine.shutdown()`：停止一切、關閉引擎建立的每個 store、終結所有訂閱者；冪等。
- `await engine.wire_output(creature, target) -> str` / `await engine.unwire_output(creature, edge_id) -> bool`
- `engine.list_output_wiring(creature) -> list[dict]`
- `engine.set_limits(limits)` / `engine.set_host_resources(allowed)`：變更建構時的設定。
- `engine.drives`：它的 [在 Python 裡使用 Drive](../guides/programmatic-drive.md)；Drive 關閉時為 `None`。
- `await engine.wire_output_sink(creature, sink) -> str` / `await engine.unwire_output_sink(creature, sink_id) -> bool`

可觀測性：

- `engine.subscribe(filter=None) -> AsyncIterator[EngineEvent]`：訂閱者在呼叫當下就註冊 (`subscribe()` 到第一次 `await` 之間的事件會被緩衝)；跳出迴圈即解除註冊；`shutdown()` 會終結它。
- `engine.status()` (整體) / `engine.status(creature)` (單生物 dict)。

凡是接受 `CreatureRef` / `GraphRef` 的地方，傳物件本身或其字串 id 都行。

### 引擎事件

模組：`kohakuterrarium.terrarium.events` (從根目錄 re-export)。引擎匯流排只承載**結構**事件；各生物的內容 (文字、工具活動) 走有型別的輪次介面。

- `EventKind` (`str` enum)：`CHANNEL_MESSAGE`、`TOPOLOGY_CHANGED`、`SESSION_KIND_CHANGED`、`CREATURE_ADDED`、`CREATURE_STARTED`、`CREATURE_STOPPED`、`CREATURE_TURN`（輪次開始或結束；`payload` 有 `is_processing` 與 `turn`）、`CREATURE_LOOK`、`CREATURE_PLACE`（換到別的地方工作，或和那裡的連線中斷、恢復）、`OUTPUT_WIRE_ADDED`、`OUTPUT_WIRE_REMOVED`、`PARENT_LINK_CHANGED`；Drive 有 `DRIVE_CREATED`、`DRIVE_UPDATED`、`DRIVE_ASSIGNED`、`DRIVE_UNASSIGNED`、`DRIVE_STATUS_CHANGED`、`DRIVE_PROPOSAL_PENDING`、`DRIVE_PROGRESS`、`DRIVE_READY`、`DRIVE_DELIVERY_ADMITTED`、`DRIVE_DELIVERY_ACKNOWLEDGED`、`DRIVE_DELIVERY_RETRYING`、`DRIVE_DELIVERY_DEAD_LETTERED`、`DRIVE_REGISTRATION_CHANGED`、`DRIVE_RUNTIME_RECONFIGURE_REQUIRED`、`DRIVE_ORPHANED`、`DRIVE_RETIRED`。
- `EngineEvent`：`kind`、`creature_id`、`graph_id`、`channel`、`payload: dict`、`ts: float`。
- `EventFilter(kinds=None, creature_ids=None, graph_ids=None, channels=None)`：欄位以 AND 結合；`None` 表示「任意」；`matches(ev) -> bool`。
- `ConnectionResult`：`channel`、`trigger_id`、`delta_kind` (`"nothing"` | `"merge"`)、`graph_id`。
- `DisconnectionResult`：`channels: list[str]`、`delta_kind` (`"nothing"` | `"split"`)。

```python
import kohakuterrarium as kt

async with kt.Terrarium(session_dir="runs/") as engine:
    alice = await engine.add_creature("@kt-biome/creatures/general", name="alice")
    bob = await engine.add_creature("@kt-biome/creatures/general", name="bob")

    # 先訂閱再改動：subscribe() 到第一個 await 之間的事件會先存著，
    # 不會漏掉。
    events = engine.subscribe(kt.EventFilter(kinds={kt.EventKind.TOPOLOGY_CHANGED}))
    result = await engine.connect(alice, bob, channel="alice_to_bob")
    assert result.delta_kind == "merge"   # 兩張圖合而為一
    ev = await anext(events)
    print(ev.kind, ev.payload)
```

---

## Creature

模組：`kohakuterrarium.terrarium.creature.host` (re-export 為 `kohakuterrarium.Creature`)。引擎對一隻執行中 agent 的 handle。由 `add_creature` / `with_creature` 回傳；不直接建構。

屬性：`creature_id`、`name`、`agent: Agent`、`graph_id`、`listen_channels`、`send_channels`、`is_privileged`、`parent_creature_id`、`is_running`、`status` (`"not_started"`、`"error"`、`"busy"`、`"idle"`、`"stopped"` 之一)。

輪次驅動 (委派給底層的 `Agent`)：

- `await creature.run(content, **kwargs) -> TurnResult`：`timeout=` / `raise_on_error=` 意思和 `Agent.run` 一樣。
- `creature.run_stream(content, **kwargs) -> AsyncIterator[TurnEvent]`
- `creature.attach() -> AgentEventStream`：非破壞性、可多消費者的觀察者；連帶外 (out-of-band) 的輪次 (觸發器、頻道訊息) 也會捕捉到：

  ```python
  async def listen(creature):
      async with creature.attach() as stream:
          async for ev in stream:
              print(ev)
  ```

- `creature.chat(message) -> AsyncIterator[str]`：只有文字 (`async for piece in creature.chat("...")`)；新程式碼請優先用 `run` / `run_stream`。
- `await creature.inject_event(event, *, correlation_id=None, timeout=None, raise_on_error=False) -> TurnResult`：由一個 `TriggerEvent` 開始的輪次；輪次開始之前可用 `creature.withdraw_event(correlation_id) -> bool` 收回。
- `await creature.inject_input(message, *, source="chat")`：推入輸入但不消費輸出。

生命週期 / 內省：

- `await creature.start()` / `await creature.stop()`：冪等。
- `creature.pause()` / `creature.resume()`：同它的 agent。
- `creature.get_status() -> dict`：model、provider、session_id、tools、subagents、pwd、channels、privilege。
- `creature.get_log_entries(last_n=20)` / `creature.get_log_text(last_n=10)`：配方裡寫了 [`output_log: true`](configuration.md) 的成員最近的項目（`timestamp`、`content`、`entry_type`、`metadata`）與最近的文字；其他生物是空的。

---

## 對話

### `SessionReader`：唯讀檢視

模組：`kohakuterrarium.session.readonly.reader` (re-export 為 `kohakuterrarium.SessionReader`)。針對 `.kohakutr` 檔案的一站式唯讀介面。透過 `SessionStore.open_readonly` 開啟，讀取永遠不會更新 `last_active` 或改動 `status`。支援 context manager。

- `SessionReader(path)`：檔案不存在拋 `FileNotFoundError`；`~` 會展開。
- 屬性：`path: Path`、`meta: dict` (session_id、config_type / config_path、status…)、`agents: list[str]`。
- `reader.events(agent=None) -> list[dict]`：append-only 事件 log；`None` 會串接所有 agent 的事件。
- `reader.conversation(agent=None) -> list[dict]`：最終的對話快照 (OpenAI message dict)；`None` 表示第一個 agent 的。
- `reader.channel_messages(channel) -> list[dict]`：一條生態瓶頻道的歷史。
- `reader.turns(agent=None) -> list[TurnView]`：從事件 log 重組出來的 live-branch 輪次。`TurnView`：`index`、`user_text`、`assistant_text`、`tool_calls: list[dict]`、`source`、`ts`。
- `reader.search(query, *, mode="fts", k=10, agent=None) -> list[SearchResult]`：`mode` 是 `"fts"` (文字)、`"semantic"` (向量，建過才有)、`"hybrid"` (兩者) 或 `"auto"`；沒有索引的對話不會有結果。
- `reader.index() -> int`：臨時替 `search` 建 FTS 索引，寫在對話旁邊 `.kt-search` 裡單獨的檔案。
- `reader.close()`：或用 `with SessionReader(...) as r:`。

```python
import kohakuterrarium as kt

async with kt.Terrarium() as engine:
    creature = await engine.add_creature(
        "@kt-biome/creatures/general", session="runs/student-42.kohakutr", io="headless"
    )
    await creature.run("Hello")

with kt.SessionReader("runs/student-42.kohakutr") as r:
    print(r.meta["status"], r.agents)
    for turn in r.turns():
        print(turn.user_text, "->", turn.assistant_text[:80])
```

### 引擎持有的持久化與恢復

持久化是引擎的功能，不需要手動的 `SessionStore` + `init_meta` + `attach_session` 儀式：

- `Terrarium(session_dir="runs/")`：每張圖自動 autosession。
- `engine.add_creature(..., session="runs/x.kohakutr")`：單生物 store (路徑 | `True` | `False` | `SessionStore` | `None`)。
- `engine.apply_recipe(..., session=...)`：整張配方圖一個 store。
- `await Terrarium.resume(store_or_path, ...)`：從存下的對話建一個新引擎。
- `await engine.adopt_session(store_or_path, ...) -> str`：恢復進執行中的引擎。
- `await engine.shutdown()` 會關閉引擎建立的每個 store (檔案不會再卡在 `status: "running"`)。

`SessionStore` (模組 `kohakuterrarium.session.store`，從根目錄 re-export) 仍是底層原語：

- `SessionStore(path, *, flush_every_n_events=None, flush_every_n_seconds=None, writer_lock=False, read_only=False)`：以讀寫模式開啟。事件累積到這麼多個或這麼多秒後一起寫入磁碟；`None` 採用一般的數字。`writer_lock=True` 會以 `SessionLockedError` 拒絕第二個寫入者。
- `SessionStore.open_readonly(path)`：`close()` 永不改動 meta；所有列表 / 預覽消費者都該用這個。
- `store.close(update_status=True)`：冪等；`update_status=True` 會把對話標為 paused 並更新 `last_active` (唯讀 store 上忽略)。
- 事件 / 對話 / 狀態 / 頻道 / job 的存取器，見[對話使用指南](../guides/sessions.md)。

---

## Packages

模組：`kohakuterrarium.packages`，延遲載入的入口 (PEP 562)：名稱在第一次屬性存取時才解析，import 本身很便宜。

安裝生命週期：

- `ensure(spec, *, deps="auto") -> str`：冪等安裝；已安裝就直接回傳套件名稱 (不做版本檢查，連鎖定版本的 spec 也一樣)。批次腳本開頭就該呼叫這個。
- `install_package_spec(spec, editable=False, name_override=None, *, deps="auto") -> str`：`@name` / `@name@version` / `@source/name` 透過市集解析；git URL 與本地路徑直接放行。
- `install_package(source, editable=False, name_override=None, ref=None, *, deps="auto") -> str`：git URL 或本地目錄。
- `update_package(name, *, deps="auto") -> str`：從市集安裝且沒有指定版本的套件會換成最新版；一般的 git clone 會快轉更新。鎖定版本的、可編輯安裝的，以及不是 git clone 的都會被拒絕。
- `untried_note(name) -> str | None`：安裝的版本沒有在這個 KT 上試過時，要顯示的那句話。
- `uninstall_package(name) -> bool`

`deps` 是 Python 依賴政策：`"auto"` 用 `sys.executable -m pip` 安裝 manifest 的 `python_dependencies` + `requirements.txt`；`"never"` 跳過。不認識的政策或安裝失敗會拋 `PackageError`。

參照解析與佈局：

- `is_package_ref(path) -> bool`：是不是 `@pkg/...` 路徑參照？
- `resolve_package_path(ref) -> Path` / `resolve_any_path(path) -> Path`
- `packages_dir() -> Path`：作用中的套件目錄；尊重 `KT_CONFIG_DIR` (預設 `~/.kohakuterrarium/packages`)。
- `get_package_root(name) -> Path | None` / `find_package_root_for_path(path) -> Path | None`
- `list_packages()` / `get_package_modules(...)`

Manifest 槽位解析器：`resolve_package_tool`、`resolve_package_io`、`resolve_package_trigger`、`resolve_package_command`、`resolve_package_user_command`、`resolve_package_prompt`、`resolve_package_skills`、`get_package_framework_hints`、`resolve_package_drive_registration`、`list_package_drive_registrations`。

re-export 的型別化錯誤：`PackageError`、`PackageRefError`、`PackageNotInstalledError`、`PackagePathNotFoundError`。

```python
from kohakuterrarium import packages

packages.ensure("@kt-biome")                  # 冪等安裝
path = packages.resolve_package_path("@kt-biome/creatures/swe")
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

---

## Browser

模組：`kohakuterrarium.browser`，延遲載入的入口 (PEP 562)：import 它不會載入任何子模組，也絕不會 import Playwright。它是 `browser` 外掛背後的執行環境，可以單獨使用；見[瀏覽器](../guides/browser.md#在你自己的工具或程式碼裡使用瀏覽器)。

對話與讀取：

- `BrowserSession(options, *, downloads_dir=None, driver=None, external_check=None, ...)`：一個延遲啟動、位在過濾 proxy 之後的 Chromium。操作逐一執行；閒置 `options.idle_close_s` 後關閉瀏覽器，下次呼叫時重新啟動；`await session.close()` 之後不能再用。`async with BrowserSession(...) as session:` 在離開時關閉它。沒有 `downloads_dir` 時下載會被取消。每個連線都會詢問 `external_check(host, port) -> str | None`（回傳原因即拒絕）。`reach() -> Reach` 說明網頁以外還能打開什麼；不給時全部可以。
- `await session.read_page(url, *, max_chars=1_000_000) -> PageRead`：在一段對話其他操作看不到的暫時分頁中載入 `url`，以資料形式回傳。URL 檢查、proxy 與網路政策都與 `navigate` 相同。這不是隔離的讀取：這個分頁與對話共用 cookie、儲存空間、快取與 service worker。
- `await read_page(url, options=None, *, external_check=None, max_chars=1_000_000, driver=None) -> PageRead`：同上，但用自己的瀏覽器，並在回傳前關閉它。和 `BrowserSession` 一樣，除了 `external_check` 以外不套用任何框架政策。
- `await read_page_for(context, url, options=None, *, max_chars=1_000_000, driver=None) -> PageRead`（模組 `kohakuterrarium.builtins.plugins.browser.reading`，不在這個入口裡）：給框架工具用的讀取。它接收工具的 `ToolContext`，不論外掛是否載入，都套用瀏覽器外掛對自身呼叫所做的檢查：sandbox 要求 OS 層級隔離，或 `options` 要求該生物不能使用的主機資源時，在啟動任何東西之前丟出 `BrowserUnavailableError`；這樣的生物只用內附的 Chromium；每個連線都依 sandbox 的網路規則判斷；不寫入任何下載。所用的 sandbox 是呼叫開始時 context 的 runtime services 裡的那個：它的 options 變更在讀取期間生效，之後才加入或移除的服務不生效。
- `PageRead`：凍結的 dataclass。`url`（跟隨重新導向後的最終 URL）、`status`（`int | None`）、`title`、`html`（腳本執行後序列化的 DOM）、`text`（`document.body.innerText`）、`html_truncated`、`text_truncated`。`options.secrets` 中設定的密鑰以及頁面密碼欄位的值會從每一項中遮蔽；除此之外內容都是不受信任的頁面文字。
- `BrowserOptions`：外掛 options 的凍結 dataclass；`BrowserOptions.from_mapping(dict)` 驗證一般資料。
- `BrowserResult`：給 agent 用的操作（`navigate`、`snapshot`、`act`、`screenshot`、`evaluate`、`tab_*`）的回傳值；`text` 是替模型排好的文字。

agent 共用的對話：

- `BROWSER_SERVICE`：外掛發布時用的 `runtime_services` 鍵（`"browser"`）。
- `BrowserAccess`：具有 `session` 與 `await prepare(context) -> BrowserSession` 的協定，`prepare` 會執行發布者的逐次呼叫檢查。
- `browser_access(context) -> BrowserAccess | None`
- `await agent_session(context) -> BrowserSession | None`：一次工具呼叫所用的 agent 對話；沒有載入 browser 外掛時為 `None`。

型別化錯誤（都是 `BrowserError(KTError)`）：`BrowserUnavailableError`（缺少 Playwright 或 Chromium）、`BrowserLaunchError`、`BrowserClosedError`、`BrowserTimeoutError`（同時是 `TimeoutError`）、`BrowserStateLostError`、`NavigationBlockedError`（同時是 `PermissionError`）、`NavigationError`、`PageNavigatingError`。

<!-- kt-docs: not run: opens example.com -->
```python
from kohakuterrarium import browser

page = await browser.read_page(
    "https://example.com/",
    browser.BrowserOptions(allow_hosts=("example.com",)),
)
print(page.status, page.title, len(page.html))
```

---

## Compose

模組：`kohakuterrarium.compose`。建在 agent 與普通 callable 之上的 pipeline 代數。匯出：`agent`、`factory`、`step`、`AgentRunnable`、`AgentFactory`、`ResidentStep`、`CreatureStep`、`BaseRunnable`、`Runnable`、`Pure`、`pure`、`Sequence`、`Product`、`Fallback`、`FailsWhen`、`Retry`、`Router`、`Each`、`Until`、`First`、`first`、`Within`、`PipelineIterator`、`Trace`、`StepRecord`、`StepEvent`、`FlowEnded`。

agent 包裝器：

- `await agent(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentRunnable`：持久 agent (對話跨呼叫累積)；是 async context manager。`config` 可以是 `AgentConfig`、路徑或 `@pkg/...` 參照；`llm` 遵循標準的選擇器文法。`io` 與 `add_creature` 相同，預設為 `"none"`：管線中的一環不讀鍵盤。`engine=None` 時會建立一個私有的 `Terrarium`，並隨 runnable 一起收掉；傳入共用引擎可以攤平啟動成本 (此時關閉只會移除該生物)。
- `factory(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentFactory`：短命版：每次呼叫一個全新的 agent，用完即毀。兩者也接受 `Terrarium` 的 `drive_*` 參數，用於私有的引擎。
- `step(creature) -> ResidentStep`：生態瓶裡的一隻生物。不會被關閉，保有自己的對話和對話。
- `.returns(kind, *, tries=3)`：這三種和以它們結尾的 sequence 都有。答案讀成 `kind`，也就是 pydantic 模型或 pydantic 能檢查的型別。格式不對時請生物重答；答了 `tries` 次還不行就拋 `TurnError`。

生物讀到的文字照原樣，tuple 和 list 變成分段的文字，模型、dataclass 和 dict 變成 JSON。`/` 開頭的文字只有在 pipeline 的呼叫者自己交進去時才是指令。

運算子 (都回傳 `BaseRunnable`)：

- `a >> b`：sequence；把輸出餵給下一個輸入。普通 callable 自動包成 `Pure`；右邊放 dict 會變成 `Router`。
- `a & b`：平行 product；回傳 tuple。第一個失敗發生時，其餘還活著的兄弟會被**取消並等待完成**，例外才往上傳。
- `a | b`：fallback；發生例外時用原始輸入跑 `b`。連 fallback 也失敗時，主要例外會以 `__cause__` 鏈上去。
- `a * N`：最多重試 `N` 次 (立即重試)。`FlowStoppedError` 會穿過 `|` 與 `*`：人停下的事不會再試。
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`：指數退避的重試 (每次睡眠加倍，有上限)。
- `.iterate(initial_input)`：async iterator，把輸出回灌成下一次的輸入 (`it.feed(value)` 可覆寫下一次輸入)。
- `.map(fn)` / `.contramap(fn)`：後置 / 前置轉換。
- `.fails_when(predicate)`：輸出符合 predicate 時拋 `ValueError` (把「錯誤的成功」變成 fallback 的觸發點)。
- `.each(limit=None)`：吃 list 或 async iterable，回傳 list；第一個失敗會停下其他的。
- `.until(done, limit=None)`：至少跑一輪；`done` 可以是 async。
- `first(*steps)`：最先出來的結果；全部失敗時拋最後一個失敗。
- `.within(seconds)`：拋 `TurnTimeoutError`；等人回答的時間不算。

帶紀錄的執行：

- `await flow.trace(x) -> Trace`：`value` (失敗時拋出原因)、`ok`、`error`、`steps`、`tokens`、`usage` (token 與花費，含 sub-agent)、`duration_s`；`str(trace)` 每一步一行。
- `flow.stream(x)`：產出 `StepEvent(step, event)`，`event` 是 `TurnEvent`，最後是 `FlowEnded(trace)`。
- `StepRecord`：`name`、`input`、`output`、`error`、`turns` (每個輪次一個 `TurnResult`；函式則是空的)、`usage`、`duration_s`。

```python
from kohakuterrarium.compose import agent, factory, pure

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    pipeline = swe >> pure(str.strip) >> (lambda t: f"Review:\n{t}")
    result = await (pipeline.retry(3, backoff=1.0))("Implement the feature")
```

---

## Validate

模組：`kohakuterrarium.validate` (re-export 為 `kohakuterrarium.validate`)。事前檢查，遇到第一個問題就拋出型別化錯誤；`kt doctor` 是它的 CLI 包裝。

- `validate.config(path) -> AgentConfig`：agent 設定資料夾 / `@pkg` 參照能以完全嚴格模式解析。
- `validate.terrarium_config(path) -> TerrariumConfig`：terrarium 配方能解析。
- `validate.llm(selector=None) -> str`：選擇器能解析且供應商能建構 (檢查憑證，不碰網路)；回傳標準的 `provider/name[@variations]` 識別字。會拋 `LLMNotConfiguredError` / `ValueError`。
- `validate.creature(path, *, llm_binding=None) -> ValidationReport`：完整的 dry-run 建構 (`strict=True`、headless IO、不啟動)。`ValidationReport`：`name`、`config_path`、`model_identifier`、`tools`、`plugins`、`subagents`、`warnings`（設定裡寫了但 KT 不會用到的內容）。
- `await validate.terrarium(path, *, llm_binding=None) -> TeamReport`：對配方的整個團隊做同樣的檢查，接線與實際執行時相同。`TeamReport`：`name`、`config_path`、`creatures`（每個成員一份 `ValidationReport`）、`channels`、`warnings`。
- `validate.package(path=".") -> Checked`：套件資料夾，連同它列出的每個部分、生物和配方；不必先安裝，程式碼會被匯入。有錯誤時拋出 `PackageError`，每個錯誤一行。`Checked`：`name`、`parts`（每種各有幾個）、`faults`、`warnings`（各有 `file`、`line`、`text`）。
- `await validate.ping(selector_or_provider=None, *, timeout=30.0) -> str`：跑一次最小的 LLM 來回；回傳回覆文字。
- `await validate.answers(selector, *, timeout=20.0) -> str`：送出一個短請求，回傳最先收到的文字；比 `ping` 快。會碰網路的就是這兩個。

```python
import kohakuterrarium as kt

kt.validate.config("@kt-biome/creatures/general")
kt.validate.llm("openai/gpt-6.2-sol@reasoning=high")
report = kt.validate.creature("@kt-biome/creatures/general")
await kt.validate.ping("openai/gpt-6.2-sol")
```

---

## Testing

模組：`kohakuterrarium.testing`。

- `ScriptedLLM(script: list[ScriptEntry] | list[str] | None = None)` (模組 `kohakuterrarium.testing.llm`)，確定性的供應商。**優先直接注入**：每個建構入口都接受實例的 `llm=`：`Agent.build(cfg, llm=ScriptedLLM([...]))`、`engine.add_creature(path, llm=...)`、`compose.agent(cfg, llm=...)`。斷言介面：`call_count`、`call_log`、`last_messages`、`last_user_message`。`ScriptEntry(response="", match=None, delay_per_chunk=0, chunk_size=10, usage=None, breaks=False, find=None, calls=())`。
- `OutputRecorder` (`testing.output`)：捕捉 `writes` (整段文字)、`streams` (串流的片段) 與 `activities`；`all_text` 與 `stream_text` 把它們接起來。`reset()` / `clear_all()`、`assert_text_contains(...)`、`assert_no_text()`、`assert_activity_count(...)`。
- `EventRecorder` (`testing.events`)：`record`、`events`、`of_type`、`of_source`、`types_in_order`、`sources_in_order`、`count`、`clear`、`assert_order`、`assert_before`。
- `TestAgentBuilder` (`testing.agent`)：流暢式的單元測試 harness (`with_llm_script`、`with_llm`、`with_builtin_tools`、`with_tool`、`with_system_prompt`、`with_session`、`with_output`、`with_named_output`、`with_ephemeral`、`build()`)。`TestTerrariumBuilder` 對引擎做同樣的事。
- `install_llm_seam`、`real_llm_providers`、`LLM_FACTORY_TARGETS`、`RealProviderBlocked`：把測試裡的每個供應商換成 `ScriptedLLM`。

`bootstrap.llm.create_llm_provider` + `bootstrap.agent_init.create_llm_provider` 這個 monkeypatch 縫只剩框架內部建構 agent 的路徑會用到 (設定檔、恢復、配方)。

```python
import kohakuterrarium as kt
from kohakuterrarium.testing.llm import ScriptedLLM

agent = await kt.Agent.build(
    "@kt-biome/creatures/general", llm=ScriptedLLM(["Hello!"]), io="headless"
)
await agent.start()
result = await agent.run("hi")
assert result.text == "Hello!"
await agent.stop()
```

---

## 延伸閱讀

- 使用指南：[從 Python 使用](../guides/programmatic-usage.md)、[用 Python 寫流程](../guides/composition.md)、[對話](../guides/sessions.md)、[套件](../guides/packages.md)、[Studio](../guides/studio.md)、[自訂模組](../guides/custom-modules.md)、[外掛](../guides/plugins.md)。
- 教學：[第一次從 Python 使用](../tutorials/first-python-embedding.md)。
- 參考：[命令列參考](cli.md)、[HTTP API](http.md)、[設定檔](configuration.md)、[內建模組](builtins.md)、[外掛 hook](plugin-hooks.md)。
- 可執行腳本：[`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code)，`batch_grading.py` 是批次模式的標準範例。
