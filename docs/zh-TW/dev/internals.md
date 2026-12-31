---
title: 內部結構
summary: 執行期怎麼組裝起來：事件佇列、控制器迴圈、executor、sub-agent 管理、外掛包裝。
tags:
  - dev
  - internals
---

# 框架內部結構

執行期的實作地圖，分成三層。這份文件假設你會把 `src/kohakuterrarium/` 開著一起看。`../concepts/` 下的概念文件講的是「為什麼」；這裡講的是「在哪裡」。

下面的流程分成三組：

1. **agent 執行期**：生命週期、控制器迴圈、工具管線、sub-agent、觸發器、提示詞組裝、外掛、等待模型服務。
2. **持久化與記憶**：對話持久化、壓縮。
3. **多 agent 與 serving**：生態瓶執行期、頻道、environment 與對話、serving 層、compose 代數、套件系統、MCP、電腦與 process、伺服器、保留登入的瀏覽器。

最後一節 [跨層不變條件](#跨層不變條件) 把適用於整個系統的規則整理在一起。

---

## 1. agent 執行期

### 1.1 agent 生命週期 (單隻生物)

CLI 入口在 `cli/run/run.py:run_agent_cli()`。它會驗證設定檔路徑、挑一種 I/O 模式 (`cli` / TUI)，然後一切都走 Terrarium 引擎：`Terrarium(pwd=…)` 加 `engine.add_creature(…)` (配方則用 `engine.apply_recipe(…)`)，再把引擎交給 `run_engine_with_rich_cli()` / `run_engine_with_tui()`。在程式裡嵌入時則直接用 `await Agent.build(…)` 建構 agent。

`Agent.__init__` (`src/kohakuterrarium/core/agent/assembly.py`) 會依固定順序跑一連串 bootstrap：`_init_llm`、`_init_registry`、`_init_executor`、`_init_plugins`、`_init_subagents`、`_init_output`、`_init_skills`、`_init_controller`、`_init_input`、`_init_user_commands`、`_init_triggers`。這個類別由每個主題一個 mixin 組成，各自的用途見 `core/agent/README.md`。

Registry 初始化有三個階段：接上生物宣告的工具、丟掉當前供應商不支援的 provider-native 工具，再自動注入該供應商宣告的 provider-native 工具 (除非生物明確退出)。

`await agent.start()` (`core/agent/startup.py`) 會啟動輸入與輸出模組、在需要時接上 TUI callback、啟動 trigger manager、接完成事件的 callback、開始在旁邊連線 MCP server (`core/agent/mcp_start.py`)、初始化 `CompactManager`、載入外掛、發布 session info，最後啟動終止條件檢查器。

`await agent.run_forever()` (`core/agent/turn/drive.py`) 是自主主迴圈：如果是恢復，就先重播對話事件、還原觸發器、發出 startup trigger，然後進入迴圈：`event = await input.get_input()` → `_process_event(event)`。(`agent.run(content)` 不是主迴圈，而是有型別的單輪驅動，回傳 `TurnResult`；`run_stream` 是它的串流版本。) `stop()` 會反向拆掉每個東西。agent 擁有這些欄位：`llm`、`registry`、`executor`、`session`、`environment`、`subagent_manager`、`output_router`、`controller`、`input`、`trigger_manager`、`compact_manager`、`plugins`。

觀念層面的說明請看 [concepts/foundations/composing-an-agent.md](../concepts/foundations/composing-an-agent.md)。

### 1.2 控制器迴圈與事件模型

一切都走 `TriggerEvent` (`core/events.py`)。欄位：`type, content, context, timestamp, job_id?, prompt_override?, stackable`。型別包含 `user_input`、`idle`、`timer`、`context_update`、`tool_complete`、`channel_message`、`monitor`、`error`、`startup`、`shutdown`。

每個產生事件的地方都呼叫 `agent.post_event(event)`，它在返回之前就把事件放進 agent 的 `EventInbox` (`core/incoming/inbox.py`)。一個 agent 的迴圈 (`core/loop/host.py`) 以最前面的事件開啟輪次；一個輪次取哪些事件由 `core/agent/turn/choosing.py` 決定，`core/agent/turn/mid_turn.py` 在兩次請求之間寫下加入輪次的訊息。可堆疊事件合併成同一則 user message；不可堆疊事件與被等待的 `run()` 有自己的輪次，只會擋住同一個發送者後來的事件。有一個待處理的工作區搬移時，在提出搬移之後才到的事件會留給新的資料夾。

事件在 client 的顯示內容放在 `event.notice` (`EventNotice`)，輪次取走事件時才發出。在那之前它屬於 `agent.waiting_events`，每次變動都以 `event_queue` activity 發布。每則不是使用者送來的訊息，在對話記錄裡只有一列 `inbound_message`：模型讀到的完整文字，加上顯示內容；`session/history/inbound.py:as_shown` 把它轉成 client 要畫的那一列。等待清單不寫入記錄，所以重播的順序與當時看到的一致。

輪次中下一步做什麼，由函式庫 `karyo` 的核心決定，它沒有時鐘也沒有 task。`Loop` (`core/loop/host.py`) 站在它外面，讓生物做每一步；sub-agent 也用同一個迴圈（見 `core/loop/README.md`）。每一輪：

1. 選出事件、記錄並顯示，寫成訊息 (`core/agent/turn/steps/opening.py`)。
2. 問模型 (`core/agent/turn/steps/rounds.py`)，串流進來時就邊剖析工具 / sub-agent / command 區塊。
3. 每個呼叫各開一個 `asyncio` task：native 呼叫等回答寫完後一起啟動，文字格式的呼叫在自己的區塊結束時就啟動。
4. 回答完整、direct 呼叫都結束後，按呼叫的順序寫下結果，以及佇列裡等待的事件。
5. 還有東西要讀就再問一次，否則結束這一輪 (`core/agent/turn/steps/closing.py`)。

細節參考 [concepts/modules/controller.md](../concepts/modules/controller.md) 與 [串流 parser 實作筆記](../concepts/impl-notes/stream-parser.md)。

### 1.3 工具執行管線

串流 parser (`parsing/`) 在偵測到設定 `tool_format` 裡的工具區塊時就會發出事件：native (預設：LLM provider 自己的 function-calling 包裝)、bracket (`[/bash]@@command=ls\n[bash/]`)、或 XML (`<bash command="ls"></bash>`)。每個偵測到的工具都會透過 `executor.submit_from_event()` 變成一個 executor task。

Executor (`core/jobs/executor.py`) 把 `{job_id: asyncio.Task}` 存起來，並為每次呼叫建一個 `ToolContext`，裡面有 `working_dir`、`session`、`environment`、file guards、檔案讀取狀態表、job store、agent 名稱。

三種模式：

- **Direct**：在同一輪 await 完成；沒有寫 `execution_mode` 的工具就是這種。結果會批次塞進下一個控制器回饋事件。
- **Background**：呼叫時設 `run_in_background=true`。Task 繼續跑，完成時發出未來的 `tool_complete` 事件。指令（`moves_to_background`）會先在輪次裡停留 `Executor.start_seconds`，讓模型讀到它怎麼啟動的。
- **Stateful**：跨好幾輪保持開啟的工具。它結束時不會自己開始新的一輪。

不變條件 (在 `core/agent/tools/dispatch.py` 與 `core/jobs/executor.py` 裡強制)：

- native 呼叫在回答寫完時啟動。用文字格式時，工具的區塊一解析完就啟動，LLM 同時繼續寫。
- 同一次回答裡的工具會平行跑。
- 標記 `is_concurrency_safe = False` 的工具，其直接呼叫按同一次回答裡的順序執行（`core/jobs/call_order.py`），安全的工具仍然平行。背景的呼叫會等寫在它前面的，但不會擋住任何呼叫。
- Provider-native 工具會告知供應商，但絕不經由工具執行器執行。
- LLM 串流從不會因為工具執行而被卡住。

細節參考 [concepts/modules/tool.md](../concepts/modules/tool.md) 與 [impl-notes/stream-parser.md](../concepts/impl-notes/stream-parser.md)。

### 1.4 sub-agent 派發

sub-agent 由 `modules/subagent/manager.py:spawn` 產生。sub-agent 不能再產生 sub-agent，因此沒有深度設定。新的 `SubAgent` (`modules/subagent/base.py`) 使用父 agent 的工具、LLM 和工具格式，並有自己的 `Controller` 和 `Executor`。每一步做什麼、在那一步被停止時會怎樣，見 `modules/subagent/README.md`。

在背景執行的 sub-agent，結果和工具一樣以 `tool_complete` 事件送到父 agent。

共用的迭代預算由 `SubAgentManager._resolve_child_budget` 決定：`budget_allocation` 建立 sub-agent 自己的新預算；否則父 agent 有預算物件時，`budget_inherit` 重用它。

細節參考 [concepts/modules/sub-agent.md](../concepts/modules/sub-agent.md)。

### 1.5 觸發器系統

`modules/trigger/base.py` 定義 `BaseTrigger`：一個產生 `TriggerEvent` 的 async generator。`to_resume_dict()` / `from_resume_dict()` 負責持久化。

內建的有 `TimerTrigger`、`SchedulerTrigger`、`ChannelTrigger` 與 `ContextUpdateTrigger`。`TriggerManager` (`core/trigger_manager.py`) 拿一個 dict 存每個觸發器與它的背景 task。啟動時，它為每個觸發器開一個 task，不斷呼叫 `wait_for_trigger()` 並把事件推進 agent 的佇列。`CallableTriggerTool` (`modules/trigger/callable.py`) 把每個通用觸發器類別包起來，這樣 agent 就可以在執行期熱插拔觸發器。

恢復時，觸發器的狀態會從對話儲存的 `state[agent:triggers]`重新建回來。

細節參考 [concepts/modules/trigger.md](../concepts/modules/trigger.md)。

### 1.6 提示詞組裝

`prompt/aggregator.py:aggregate_system_prompt` 組出最終的系統提示詞：先是 `system.md`，用 `render_template_safe` 渲染（未定義的變數變成空字串），再加上這隻生物真的用得到的框架段落。關於頻道與團隊的文字來自 `terrarium/runtime_prompt.py`，圖變更時重新組合；已讀過提示詞的模型會得知差異。

各段之間以雙換行串接。`system.md` **絕不**能放工具清單、工具呼叫語法、或完整工具說明：那些要嘛是自動組進來，要嘛用 `info` 工具按需載入。

細節參考 [impl-notes/prompt-aggregation.md](../concepts/impl-notes/prompt-aggregation.md)。

### 1.7 外掛系統

只有一個外掛類別 `BasePlugin`（`modules/plugin/base.py`），由 `bootstrap/plugins.py` 載入，manager 在 `modules/plugin/`。

**提示詞貢獻** (`get_prompt_content`、`presentation_contribution`) 由 manager 依 priority 收集，aggregate 時由 aggregator 放入；工具清單、工具指引、skills 與 group 區塊是框架區段，不是外掛。

**Lifecycle hook** 掛進 agent 的事件流。manager 在每次呼叫 hook 之前評估 `should_apply` / `applies_to`，支援外掛提供的控制器指令與終止檢查函式，並把 `pre_*` hook 丟出的 `PluginBlockError` 當作否決。

LLM 之後的路徑是一條改寫鏈：外掛可以改寫最終的助理文字，之後執行期會發出 `assistant_message_edited` activity 事件，供稽核使用。

套件在 `kohaku.yaml` 宣告外掛；列在 `config.plugins[]` 裡的外掛會在 agent 啟動時載入。

細節參考 [concepts/modules/plugin.md](../concepts/modules/plugin.md)。

### 1.8 等待模型服務

`llm/recovery/outage.py` 分辨哪些錯誤會自己過去（連不上、服務過載、有明確結束時間的頻率限制），哪些需要人處理（沒有額度、金鑰錯誤）。遇到會自己過去的錯誤時，這一輪不會失敗：生物的 `OutageDesk` (`core/recovery/outage.py`) 會留住它，每次等得更久一點再問一次；同一個 process 裡等同一個服務的生物會輪流問。sub-agent 在它所屬生物的 `OutageDesk` 等。client 從 `service_outage` activity 讀到狀態，也可以結束等待或立刻再問。等待期間，工作的時間限制會停住 (`utils/timing/work_clock.py`)。每個供應商要等多久是一項設定 (`llm/profiles/outage.py`)。

請求已經送出、還沒有回答，是另一回事：沒有任何東西出錯。生物的 `SilenceDesk` (`core/recovery/silence.py`) 在 20 秒後以 `service_silence` activity 說明，並不改變請求本身。`chat_with_recovery` 在那裡登記生物或 sub-agent 的每個請求，在第一個字或工具呼叫時結束。在那之前服務在做什麼，由供應商經 `llm/stream/signs.py` 告知：請求送出了、有資料進來、模型在思考。前兩項由 `sign_hooks` 的 hook 從連線上讀到，因為 SDK 會丟掉 keep-alive。供應商自行再問一次出錯的服務時，以 `tell_again` 說明，會立刻顯示。外部生物不經 KT 發出請求；它的 `ExternalHost` (`external/host/waiting.py`) 在一輪開始時、以及最後一個執行中的呼叫結束後登記一個。

---

## 2. 持久化與記憶

### 2.1 對話持久化

一段對話是一個 `.kohakutr` 檔案，底下是 KohakuVault (SQLite)，格式版本是 4 (`session/store/lifecycle/version.py`)。較舊格式的檔案會在旁邊轉換成一個新檔 (`session/migrations/`)，原來的檔案不變。資料表 (`session/store/lifecycle/tables.py`)：`meta`、`state`、`events` (append-only)、`channels` (訊息歷史)、`subagents` (銷毀前的快照)、`jobs`、`messages` (模型看到的內容，每次改變一列)。搜尋索引是 `.kt-search` 裡單獨的檔案 (`session/search/beside.py`)。二進位 artifact 放在資料庫旁邊的 `<session>.artifacts/`，由 `llm/media/stored.py` 管理。

寫入發生的時機：

- 每次工具呼叫、文字 chunk、觸發器觸發、token 用量發出 (事件 log)，
- 對話每次改變時 (一列，記下留下哪些、新增哪些)，
- 記憶改變時，
- 頻道 send。

Resume (`session/resume/resume.py`)：載入 `meta`、每個 agent 最新的對話、還原記憶/state、還原觸發器、把事件重播給輸出模組 (拿來當 scrollback)、把 sub-agent 的對話再接回來。不可恢復的狀態 (開著的檔案、LLM 連線、TUI、asyncio task) 從 config 重建。

`session/search/index.py` + `session/search/models/embedding.py` 在事件 log 上提供 FTS5 與向量搜尋。Embedding 供應商：`model2vec`、`sentence-transformer`、`api`。向量跟事件區塊並排存，以便做混合搜尋。

細節參考 [impl-notes/session-persistence.md](../concepts/impl-notes/session-persistence.md)。

### 2.2 context 壓縮

`core/compact/manager.py:CompactManager` 在每次回答之後和每一輪結束時都會被詢問。`should_compact()` 判斷下一次請求有沒有超過 `max_context` 的 80% (可由 `compact.threshold` 與 `compact.max_tokens` 設定)。觸發時 `CompactRound` (`core/compact/round.py`) 會發一個 `compact_start` activity 事件、開一個背景 task 跑 summariser LLM (`core/compact/writing.py`：先用為壓縮選定的模型，沒有選或它失敗時用生物自己的模型)，然後原子地把摘要塞進對話。活動區（最後 `keep_recent_turns` 個輪次）永遠不會被摘要掉。

期間若有人編輯了被摘要的訊息，就放棄這份摘要；期間新增的訊息會留在它後面。完整的理由看 [impl-notes/non-blocking-compaction.md](../concepts/impl-notes/non-blocking-compaction.md)。

---

## 3. 多 agent 與 serving

### 3.1 生態瓶引擎

`terrarium/engine/engine.py:Terrarium` 是執行期引擎：每 process 一個，托管所有生物。引擎擁有：

- `_topology: TopologyState`：只有資料的圖模型 (`terrarium/graph/topology.py`)，記錄哪些生物共用哪個圖、哪些頻道存在、誰 listen / send。
- `_creatures: dict[str, Creature]`：執行中的 wrapper (`terrarium/creature/host.py`)。
- `_environments: dict[str, Environment]`：每個圖一份；持有 `shared_channels`。
- `_session_stores: dict[str, SessionStore]`：每個掛著 store 的圖一份。
- `_subscribers: list[_Subscriber]`：`EngineEvent` 發布訂閱。

獨立 agent 是只有一隻生物的圖；recipe 是用頻道連起來的 connected graph。`Terrarium.with_creature(config)` 是獨立 agent 的捷徑；`Terrarium.from_recipe(recipe)` 透過 `terrarium/recipe/loader.py:apply_recipe` 走完一份 `TerrariumConfig` (宣告頻道、為每隻生物加一條 direct channel、若有 root 加 `report_to_root`、接 listen / send 邊、啟動一切)。生物除了透過頻道和 (選擇性的) 嵌進系統提示詞的拓樸提示外，不會知道自己處於生態瓶中。

**頻道注入**。當一隻生物加入了一個有它要 listen 的頻道的圖，`terrarium/channels/channels.py:inject_channel_trigger` 會往它的 `trigger_manager` 加一個 `ChannelTrigger`。這是分層裡唯一允許由上往下塞東西的地方：在圖裡的生物 *會* 知道自己有同伴 (它得知道)，但只透過引擎給它的 handle。獨立生物不會有任何注入。

**熱插拔**。拓樸可以在執行期變更。`Terrarium.connect(a, b, channel=...)` 可能合併兩個 graph (environment 取聯集，頻道彙集，掛著的對話儲存透過 `terrarium/session/coord.py:apply_merge` 合成一份)。`Terrarium.disconnect` 可能拆 graph (parent session 透過 `apply_split` 複製到兩邊)。`terrarium/graph/topology.py` 裡只改資料的圖函式回傳 `TopologyDelta`，其 `kind in {"nothing", "merge", "split"}` 驅動這些 live 更新。

**對話合併 / 分裂**。對話的單位是圖的連通分量。不影響圖成員的拓樸變更會沿用既有的 store。`terrarium/session/coord.py` 實作兩條分支並發出 `TOPOLOGY_CHANGED` 事件。

**事件 bus**。`terrarium/events.py:EngineEvent` 說明結構發生了什麼事：拓樸與接線的變更、生物生命週期、頻道訊息、Drive，以及生物是否正在一個輪次裡。單一生物的文字、工具活動與錯誤則走 `Creature.run_stream` / `Creature.attach`。`Terrarium.subscribe(filter)` 回傳與 `EventFilter` 匹配的事件 async iterator。每個訂閱者各有一個 queue；取消 iterator 會自動撤銷訂閱。

HTTP route 走 `api/deps.py:get_service()` 與 Studio 的 route 和對話模組。

細節參考 [concepts/multi-agent/terrarium.md](../concepts/multi-agent/terrarium.md) 與 [concepts/multi-agent/privileged-node.md](../concepts/multi-agent/privileged-node.md)。

### 3.2 頻道

`core/channel.py` 定義兩種頻道：

- `SubAgentChannel`：queue 結構，每則訊息一個消費者，FIFO。支援 `send` / `receive` / `try_receive`。
- `AgentChannel`：broadcast。每個訂閱者透過 `ChannelSubscription` 持有自己的 queue。晚來的訂閱者拿不到舊訊息。生物在接上監聽的那一刻就訂閱，即使之後才啟動；啟動後會讀到這段期間的訊息。

頻道存在 `ChannelRegistry` 裡，位置是 `environment.shared_channels` (生態瓶全域) 或 `session.channels` (生物私有)。自動建出來的頻道：每隻生物一條廣播頻道、以及 `report_to_root`。`ChannelTrigger` 把一條頻道接到 agent 的事件流，把進來的訊息轉成 `channel_message` 事件。

細節參考 [concepts/modules/channel.md](../concepts/modules/channel.md)。

### 3.3 Environment 與 Session

- `Environment` (`core/environment.py`) 持有生態瓶全域的狀態：`shared_channels`、選用的共享 context dict、對話記帳。
- `Session` (`core/session.py`) 持有每隻生物自己的狀態：私有頻道 registry (或 alias 到 environment 的)、`scratchpad`、`tui` 參照、`extra` dict。

每隻 agent 一段對話。在生態瓶裡，environment 是全部生物共享的；對話是私有的。生物永遠不碰別人的對話，共享狀態一律走 `environment.shared_channels`。

細節參考 [concepts/modules/session-and-environment.md](../concepts/modules/session-and-environment.md)。

### 3.4 Studio 與 adapter 層

`studio/` 是 Terrarium 引擎上面的管理層。目錄、身分和設定、進行中的對話、存下對話的保存、attach 方式和編輯器流程都歸它管。`api/` 的 route 和命令列指令應該呼叫 Studio 的命名空間，不要各寫一份。

`api/deps.py:get_service()` 給 route handler 發出請求的帳號的 `TerrariumService`；需要這台電腦的執行期圖時使用它的引擎。對話的聊天 / 控制 route 走 Studio 的對話模組與背後由引擎支撐的 `Creature.chat()`。

`serving/` 放啟動輔助 (`web.py`、`desktop/`)；`hosting/` 放 tunnel (`tunnel/`) 和整個 process 的指標彙整 (`process_metrics.py`)。


### 3.5 Compose 代數內部

`compose/core.py` 定義 `BaseRunnable.run(input)` 與 `__call__(input)`。運算子 overload 包成 composition：

- `__rshift__` (`>>`) → `Sequence`；`>>` 右邊是 dict 時會變成 `Router`。
- `__and__` (`&`) → `Product` (平行跑)。
- `__or__` (`|`) → `Fallback`。
- `__mul__` (`*`) → `Retry`。

純 callable 會自動包成 `Pure`。`agent()` 建一個持久的 `AgentRunnable` (跨呼叫共用對話)；`factory()` 建一個 `AgentFactory`，每次呼叫都產生新的 agent；`step()` 借用執行中引擎裡的生物。三者每問一次就跑一個 `Creature.run_stream` 的輪次。`iterate(x)` 一次又一次跑整條管線，每次的輸出就是下一次的輸入。

一個 context variable 記著值是不是呼叫者交進來的：只有這時生物才會把它當成斜線指令。另一個放著正在記錄的執行，每個函式和生物步驟會自己登記進去。

細節參考 [concepts/python-native/composition-algebra.md](../concepts/python-native/composition-algebra.md)。

### 3.6 套件 / extension 系統

安裝：`packages/install.py:install_package(source, editable=False)`。三種模式：git clone、本地複製、或用 `.link` 指標做 editable。落點：`~/.kohakuterrarium/packages/<name>/`。

解析：`packages/resolve.py:resolve_package_path("@<pkg>/<sub>")` 會跟 `.link` 指標走、或沿資料夾走。設定載入器 (例如 `base_config: "@pkg/creatures/…"`) 與 CLI 指令都用這個。

`kohaku.yaml` manifest 宣告一個套件的 `creatures`、`terrariums`、`tools`、`plugins`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts` / `templates`、`framework_hints`、`llm_presets`、`python_dependencies`。

術語：

- **Extension**：套件提供的一個 Python 模組 (工具 / 外掛 / LLM preset)。
- **外掛**：一個 lifecycle-hook 實作。
- **Package**：可安裝的單位，裡面可以裝上面任何東西加上 config。

### 3.7 MCP 整合

`mcp/client.py:MCPClientManager.connect(cfg)` 開一個 stdio 或 HTTP MCP session、呼叫 `session.initialize()`、透過 `list_tools` 探索工具、結果快取到 `self._servers[name]`。`disconnect(name)` 清理。

每台設定好的 server 連上後，會註冊 meta 工具並重新整理提示詞區塊；第一輪會等這些 server（`McpStart.wait`）。預設（`mcp_tool_listing: compact`）會建一段有界的「Available MCP Tools」區塊，只包含每台已連線 server 的名稱、instructions 第一個非空行與探索指引；設為 `full` 則列出每個 server、工具與參數。執行時的 `mcp_connect` / `mcp_disconnect` 會同步重新整理同一區塊。agent 透過內建的 `mcp_call(server, tool, args)` meta 工具呼叫 MCP 工具，加上 `mcp_list` / `mcp_connect` / `mcp_disconnect`。`mcp_list_resources(server)` 與 `mcp_read_resource(server, uri)` 經由同一段對話按需讀取資源。

Transport：`stdio` (子程序走 stdin/stdout) 與 `streamable_http`、`http` / `sse`。

### 3.8 電腦與 process

`HostNode` (`machines/node/host.py`) 是一個帳號 (或沒有帳號的伺服器) 的引擎，以及服務它的 worker 的部分。預設情況下，這個引擎在網頁伺服器旁邊自己的 process 裡跑 (`machines/node/apart/`)，死掉時會被重新啟動；兩者之間的連線，與 host 和另一台電腦上的 worker 之間的相同。

要對生物做任何事，都是問 `TerrariumService` (`terrarium/service/`)，由它找到生物所在的電腦。在那裡執行的是 `studio/node/` 的一個操作，用 `@node_op` 以名稱註冊。worker 記錄自己的對話，host 保留每一份的副本 (`session/sync/`、`session/mirror/`)，所以 worker 離線時仍然可以讀取與恢復。

細節參考 [concepts/laboratory.md](../concepts/laboratory.md)。

### 3.9 伺服器

`api/lifespan.py` 對每種模式都用同一個順序啟動和停止伺服器的各部分。`api/account_mode.py` 管理取決於帳號的部分，並在伺服器執行中開啟或關閉帳號。`api/routes/` 的模組宣告的是 `api/routing.py` 的 `Router`：FastAPI 在第一次請求時才分析它的 route，好幾百條 route 因此不會拖慢啟動。

每個主控台指令都從 `doors.py` 開始，它只需要標準函式庫：安裝不完整時，會用句子說明。

### 3.10 保留登入的瀏覽器

一個帳號的登入狀態放在一個瀏覽器裡 (`browser/kept/`)，由它的生物的 session 共用。每個 session 拿到一份租約，只看得到自己的分頁。最後一個 session 結束時，瀏覽器也結束；有自己網路規則的 session 會用自己的瀏覽器。

細節參考 `browser/README.md`。

---

## 跨層不變條件

下面這些規則跨越上面的流程都適用。違反任何一條都會弄壞某個東西。

- **一隻 agent 一次一個輪次。** 同時只會跑一個 LLM 輪次。由迴圈 (`core/loop/host.py`) 強制。
- **工具平行派送。** 同一次回答裡的工具會同時跑，只有下一點說的不安全工具例外。一個一個派送是 bug。
- **不安全工具的順序。** 標記為不可並行的工具，其直接呼叫必須保持同一次回答裡的順序，否則編輯會與寫在它後面的測試互相競爭。
- **略過 provider-native 工具。** Provider-native 工具絕不能進入 executor 執行。
- **非阻塞壓縮。** 對話的替換是原子的，而且只發生在輪次之間。控制器絕對不會在 LLM 呼叫中間看到訊息消失。
- **事件可堆疊性。** 一連串同類的可堆疊事件會合併成一則 user message；不可堆疊事件永遠會切斷批次。
- **不丟事件。** agent 的收件匣沒有上限；等待中的事件看得到，在 `agent.waiting_events`。
- **生態瓶的對話隔離。** 生物絕不碰別人的對話。共享狀態一律走 `environment.shared_channels`，沒有例外。
- **執行緒讀的是副本。** 對話列表在執行緒裡產生，事件迴圈同時在新增、移除生物、工作、頻道和機器。執行緒要走訪的東西，先用一個步驟複製下來 (`list(self._jobs.values())`)；可能已經不在的東西用 `.get` 取。
- **建立 creature 時，要讀的都已經讀好。** 建立 creature 在事件迴圈上一步做完。它的模組和檔案
  會先在執行緒裡查好（`bootstrap/ahead.py`），因為在網路磁碟上，每次存取都可能要來回一趟。
  開著的聊天紀錄知道自己屬於誰；封印用的金鑰和使用者給的密鑰，每一步都重新查，從不留著。

如果你改了上面任何一條流程，請回頭檢查這些不變條件。
