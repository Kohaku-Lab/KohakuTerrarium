---
title: 外掛
summary: 不改生物就能改它的行為：改東西前先問、設上限、沙盒、記憶；KT 附了哪些，以及怎麼自己寫。
tags:
  - guides
  - plugin
  - extending
---

# 外掛

外掛改變生物做事的方式，生物本身不用動：指令執行前先問你、把花費限在幾美元內、把它關在一個資料夾裡、替它記事，或給它一個瀏覽器。生物跑著的時候就能開關外掛、改它的選項。

你可以用 KT 和套件附的外掛，也可以自己寫：一個 Python 類別，站在模型、工具和 sub-agent 中間，能看、能改、能擋掉經過的東西，也能帶自己的工具、指令和提示詞文字。

先看概念：[外掛](../concepts/modules/plugin.md)、[用法模式](../concepts/patterns.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 對執行中的某隻生物開關外掛、改選項 | 對話的**設定** → **工具與外掛** | `/plugin` | |
| 每段新對話、每隻你加進對話的生物的預設 | 設定 → **工具與外掛** | | |
| 對執行中的某隻生物關掉某個工具 | 對話的**設定** → **工具與外掛** | `/module` | |
| 寫進生物本身 | **Studio** → 該生物 → **外掛** | | 生物設定的 `plugins:` |
| 裝套件裡的外掛 | **資源庫** → **瀏覽** | | `kt install @<name>` |

## 內建執行期外掛

它們用的 hook 跟你自己寫的外掛一樣。每個選項看[內建外掛參考](../reference/builtin-plugins.md)。

| 名稱 | 類型 | Hook | 用途 |
|---|---|---|---|
| `sandbox` | 外掛 | `pre_tool_execute`、`runtime_services` | 硬性能力限制：檔案讀寫範圍、網路允許清單、子程序 syscall 等級。能力設定檔（`PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL`）加各軸覆寫。執行中能重新設定。 |
| `budget` | 外掛 | `pre_llm_call`、`post_llm_call`、`pre_tool_execute`、`post_tool_execute`、`pre_subagent_run`、`get_prompt_content` | 限制生物的模型呼叫次數、工具呼叫次數和時間；`cost_budget` 用美元限制它、它的 sub-agent 和它開出來的每一隻生物。 |
| `repeat_guard` | 外掛 | `pre_tool_execute`、`post_tool_execute`、`on_call_end`、`on_event` | 預設開。同一呼叫被拒 10 次後結束這輪（`repeat_refusals`）。同一工具呼叫同參數同錯誤連失敗 3 次後（`repeat_failures`）擋它，直到參數改或新一輪。 |
| `persistent` | 外掛 | `contribute_tools`、`contribute_user_commands`、`get_prompt_content`、`on_turn_end` | 預設開。`/persistent on` 讓 agent 做到完成為止：模型用 `wake_later` 安排自己何時醒；背景工作在跑又沒安排時由外掛叫醒。見[參考](../reference/builtin-plugins.md#persistent)。 |
| `permgate` | 外掛 | `pre_tool_execute`、`on_load` | 工具呼叫由使用者核准：把確認送輸出匯流排等回覆。 |
| `compact.auto` | 外掛 | `post_llm_call`、`on_load` | 模型呼叫 token 用量高時觸發 context 壓縮。 |
| `ui.apps` | 外掛 | `contribute_tools`、`presentation_contribution` | 預設開。加 `canvas`：聊天旁的網頁、文件、程式碼和圖片。見[聊天小工具](chat-widgets.md)。 |
| `ui.declarative` | 外掛 | `presentation_contribution`、`pre_llm_call` | 預設開。行內 UI：agent 在回答裡寫表格、圖表、示意圖和控制項。見[聊天小工具](chat-widgets.md#行內-ui)。 |
| `ui.view` | 外掛 | `contribute_tools` | 預設開啟。你說想看什麼，生物就在你的視窗裡打開分頁、聊天旁邊的關係圖或只看錯誤，可以復原。見[參考](../reference/builtin-plugins.md#uiview)。 |
| `computer` | 外掛 | `contribute_tools`、`contribute_user_commands`、`get_tool_visibility`、`runtime_services`、`get_prompt_content`、`pre_llm_call` | 預設開；在設定開一個位置前什麼都不顯示。給生物工作用的桌面。見[電腦操作](computer-use.md)。 |
| `browser` | 外掛 | `contribute_tools`、`runtime_services`、`pre_tool_execute`、`get_prompt_content` | 給生物用的瀏覽器。見[瀏覽器](browser.md)。 |
| `goal` | 外掛 | `contribute_user_commands` | `/goal`：跨很多輪的任務。KT 自己會加。見[目標](goal.md)。 |
| `gems` | 外掛 | `contribute_tools`、`get_tool_visibility`、`get_prompt_content` | 讓生物成為 [Gems](gems.md) 的部分。KT 自己會加。 |
| `auto-compact` | 外掛包 |（無）| 展開成 `compact.auto`。唯一內建執行期外掛包。 |

在生物裡使用：

```yaml
default_plugins: ["auto-compact"]
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      backend: auto                # 或 "audit"：只記錄，不阻擋
      network_allowlist: ["api.example.com"]
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      # walltime_budget: [300, 600]
```

或在每個 sub-agent 上使用：

```yaml
subagents:
  - name: reviewer
    type: custom
    system_prompt: "Review the change."
    tools: [read, grep]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

套件 `kt-biome` 帶了更多：`context_files`（讀 `AGENTS.md`、`CLAUDE.md` 和 `.cursorrules`）、`agentic_memory`（第二個 agent 記住發生過的事，用得上的時候開口提醒）、`project_commands` 和 `project_agents`（`.claude` 和 `.codex` 裡的那些）、`todo`（工作計畫加提醒）、`family_guidance`（某一系列模型的規則）、`injection_scanner`、`multimodal_guard`、`event_logger` 和 `otel_metrics`。其他的在**資源庫**裡。

內建 sub-agent 已有 `budget`：`explore`、`critic`、`fork` 收到收尾提醒，其他用上面的選項和 `auto-compact`。完整說明看 [sub-agent 指南](sub-agents.md)。

<a id="什麼時候該寫-plugintool-或-module"></a>

## 該寫外掛、工具還是模組

- *工具*是模型叫名字就能用的東西。
- *模組*（輸入、輸出、觸發器、sub-agent）是一整塊執行期介面。
- *外掛*是在它們*之間*跑的規則，例如擋危險呼叫、算用量、加提示詞、找相關記憶。

需求是「每次在 X 前後都做 Y」的話，答案幾乎都是外掛。

<a id="prompt-貢獻"></a>

## 給提示詞加東西

做法：

- 繼承 `BasePlugin`。
- 設 `name`、`priority`（數字越小在外掛貢獻裡越前面）。
- 實作 `get_prompt_content(context) -> str | None`。

```python
# plugins/project_header.py
from kohakuterrarium.modules.plugin.base import BasePlugin


class ProjectHeaderPlugin(BasePlugin):
    name = "project_header"
    priority = 35

    def __init__(self, text: str = ""):
        super().__init__()
        self.text = text

    def get_prompt_content(self, context) -> str | None:
        if not self.text:
            return None
        return f"## Project Header\n\n{self.text}"
```

文字可以在生物跑著時改。KT 每次請求前問，模型在最新訊息旁讀到新版；外掛不用通知任何人。每次請求都不同的文字（例如時間）改用 `context.inject_message_before_llm("user", text)`。

提示詞聚合器按 priority 收這些，放在系統提示詞的 `## Plugin contributions`，父 agent 和 sub-agent 都一樣。工具清單、工具指引、skills、團隊、執行方式這些段落是框架的，不是外掛，見[提示詞聚合](../concepts/impl-notes/prompt-aggregation.md)。

教模型一種回答形式的外掛（行內元件、整頁應用）改實作 `presentation_contribution(context) -> str | None`。內容按 priority 收進 `## Presenting your answer`，緊接生物基礎提示詞；沒有外掛回內容就沒這段。內容取決於連著的 client 能畫什麼時，把 renderer id 列在類別屬性 `prompt_renderers`（`frozenset({"kt.ui"})`）：其中一個出現或離開時 KT 重問，跟用 `requires_renderers` 限制的工具一樣，並在最新訊息旁告訴模型差異。

工具本身也能用 `prompt_contribution()` 加短提示詞指引，彙整進 `## Tool guidance`，和外掛無關。

`priority` 越小越早跑，用它把外掛排到對的位置。

## Lifecycle hook

繼承 `BasePlugin`，實作下面任意 hook。`pre_*`、`post_*`、`on_*` 除非另註明都是 async，其他不是。

| Hook | 寫法 | 效果 |
|---|---|---|
| `on_load(context)` | agent 啟動時初始化 |（無）|
| `on_unload()` | 停止時清理 |（無）|
| `on_disable()` | 同步；執行中停用生效後呼叫 | 在這放掉外掛占的東西。KT 不等你清完：之後重新啟用的 `on_load` 可能更早開始，順序自己處理，在 `on_unload` 裡等它做完 |
| `keeps_awake()` | 同步；回 `bool` | [閒置的 process](serving.md#讓生物在自己的-process-裡執行) 現在結束會不會錯過或弄丟外掛的東西。它的 task 和觸發器自動算；thread、程式、連線由它說 |
| `should_apply(context)` | 回 `bool` | 按 agent 或模型動態決定是否適用 |
| `pre_llm_call(messages, **kwargs)` | 回 `list[dict] \| None` | 取代送給模型的訊息。請加在最後、[不要加開頭](../reference/plugin-hooks.md#llm-hooks) |
| `post_llm_call(messages, response, usage, **kwargs)` | 回 `str \| None` | 改寫助理最後的文字 |
| `pre_tool_dispatch(call, context)` | 回改寫後呼叫，或 raise `PluginBlockError` | 交給 executor 前改寫或否決解析出的工具呼叫 |
| `pre_tool_execute(args, **kwargs)` | 回 `dict \| None`；或 raise `PluginBlockError` | 換參數或擋呼叫 |
| `post_tool_execute(result, **kwargs)` | 回 `ToolResult \| None` | 換工具結果 |
| `pre_subagent_run(task, **kwargs)` | 回 `str \| None` | 換 sub-agent 任務文字 |
| `post_subagent_run(result, **kwargs)` | 回結果或 `None` | 換 sub-agent 結果 |
| `contribute_commands()` | 回 `dict[name, BaseCommand]` | 加控制器 `##command##` 處理器 |
| `contribute_termination_check()` | 回 callable 或 `None` | 參與決定這次執行該不該停 |
| `get_tool_visibility(context)` | 回 `ToolVisibility \| None` | 限制模型看到的工具目錄（原生 schema 和提示詞）（`allowed_tools` / `allowed_subagents`，`None` 不限制；`hidden_tools` 只藏指定工具） |
| `contribute_tools()` | 回 `list[BaseTool]` | 加外掛啟用期間存在的工具 |
| `contribute_subagents(folders)` | 回 `list[SubAgentConfig]` | 加 sub-agent，也能依 agent 工作的專案決定 |
| `contribute_user_commands()` | 回 `dict[name, UserCommand]` | 加給使用者的斜線指令 |
| `runtime_services(context)` | 回 `dict[str, Any]` | 透過 `ToolContext` 給工具能用的東西 |
| `get_prompt_content(context)`、`presentation_contribution(context)` | 回 `str \| None` | [提示詞貢獻](#給提示詞加東西) |
| `doc_topics(context)`、`doc_topic(topic, context)` | 回 `list[str]`；`str \| None` | [文件主題](#文件主題infoprefixtopic) |
| `on_call_end(call)` | 回 `StopTurn \| None` | 每次工具或 sub-agent 呼叫後；`StopTurn(reason)` 結束這一輪 |
| `on_request()` | 回 `StopTurn \| None` | 每次請求模型前（sub-agent 也是）；`StopTurn(reason)` 改結束這一輪 |
| `on_compact_start(context_length)` | 回 `bool \| None` | 壓縮前；`False` 擋下這次 |

`pre_tool_execute` / `post_tool_execute` 收到的關鍵字參數有 `tool_name`、`tool`（工具實例），主 agent 另有 `job_id`、`context`。請一律收 `**kwargs`；之後可能加新的。

只通知的回呼（不看回傳值、改不了內容）：

- `on_agent_start`、`on_agent_stop`
- `on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`
- `on_session_attach`
- `on_compact_end`

只想用在某些 agent 或模型時寫 `applies_to = {agent_names: [...], model_patterns: [...]}` 就好，不用寫程式判斷。

### 外掛的設定

設定檔的 `options:` 變成 `__init__` 參數。要讓 KT 檢查這些值、顯示在對話的**設定** → **工具與外掛**和 Studio 裡生物的**外掛**，就在 `option_schema()` 列出：

```python
class ToolGuard(BasePlugin):
    name = "tool_guard"

    @classmethod
    def option_schema(cls) -> dict:
        return {
            "most": {"type": "int", "default": 5, "min": 1, "doc": "Calls per turn."},
            "mode": {"type": "enum", "values": ["block", "log"], "default": "block"},
        }

    def __init__(self, most: int = 5, mode: str = "block"):
        super().__init__()
        self.set_options({"most": most, "mode": mode})
```

- `type` 可以是 `string`、`int`、`float`、`bool`、`enum`（加 `values`）、`list`（加 `item_type`）或 `dict`；`min`、`max` 是數字範圍，`label` 是給人看的名稱，`doc` 是旁邊說明。套件能帶[其他語言](packages.md#其他語言的選項)。
- 清空的選項回 `default`。一段文字（清單裡的也是）最多 256 字元，除非寫了 `max_length`。
- hook 裡讀 `self.options["most"]`，執行中改的值下次呼叫就生效。由選項算出來的東西放 `refresh_options()`，每次修改後跑。
- 設定檔值不對時建立生物就出錯：`'most' must be an integer`。

### 清單裡怎麼顯示外掛

`listed` 決定外掛在每個列出或開關外掛的地方怎麼出現：設定、聊天右欄、Studio、手機、ktui、`/plugin`。

| `listed` | 顯示成 |
|---|---|
| `True`（預設） | 自己一項 |
| 一個名稱，例如 `"Weather"` | 寫同名的外掛合成這名稱一項，裡面各有開關 |
| `False` | 不顯示：沒有要使用者決定的東西 |

```python
class Forecast(BasePlugin):
    name = "forecast"
    listed = "Weather"
    group_order = 1
    settings_at = "ext:my-weather/stations"
```

- `group_order` 決定這項裡開關順序，小的前。
- `settings_at` 寫設定頁裡有這外掛所需東西的那一節（KT 的或套件加的，也可寫 `section/card`）；這項會有打開它的按鈕。
- 不列出只是不顯示。設定檔、`/plugin enable <name>`、`/module show <name>` 和 API 照認；生物設定寫到的外掛 Studio 都顯示。
- 套件能在 `kohaku.yaml` 項目寫同樣三個 key，以那裡為準。那裡有 `gone` 或 `replaced_by` 的外掛不列。manifest 不列的，Library 和 `kt extension` 也不顯示。
- `standing()` 回一個字，說外掛現在替生物做什麼。KT 有對應文字時顯示。外掛用 `get_tool_visibility()` 對模型藏的工具上方也是這段字；沒列出的外掛藏的工具不顯示。

KT 自己的外掛裡 `computer` 和 `browser` 一項，`sandbox`、`budget` 各一項。`permgate`、`compact.auto`、`repeat_guard`、`goal`、`persistent`、`gems`、`ui.apps`、`ui.declarative`、`ui.view` 不列。

### 外掛的持久狀態

`context.get_session_state(key)` / `set_session_state(key, value)` 存對話裡所有生物共用的狀態。團隊分在幾台電腦時每台各存一份；使用者一律允許的工具（`permgate`）由 KT 保持一致。

要在之後接著做時還在的狀態，用 `context.get_state(key)`、`context.set_state(key, value)`。寫入只屬於這隻生物的這個外掛，就算好幾隻共用一段對話紀錄，或以前有過同名的生物。沒接 store 時讀回 `None`、寫入沒作用。

值要是單純資料：文字、數字、清單、字典，也可以是集合、日期、路徑、numpy 陣列。自己類別的物件讀不回來，請存欄位。

對話在另一台電腦打開時這些狀態一起過去。裡面的路徑或 PID 在那可能沒意義或指到別的東西：用前先確認是你的。

對話分支會拿到狀態副本。`not-in-forks:` 開頭的 key 只留原對話，適合指向只有一份的東西。

舊對話對整個 store 只有一份依外掛和 key 的紀錄。沒有屬於這隻的紀錄時讀仍回舊值。寫入不動舊紀錄；明確存的 `None` 也蓋過它。舊紀錄沒寫原本是誰的，所以被別隻蓋掉的值無法自動找回。

### 貢獻工具

`contribute_tools()` 回傳屬於這外掛的工具實例，每個外掛實例只呼叫一次。外掛載入或啟用時工具加入 registry、executor 和系統提示詞；停用或移除時離開；再啟用恢復同一批。

```python
from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class ShowAppTool(BaseTool):
    tool_name = "show_app"
    description = "Show a web app to the user."
    parameters = {
        "type": "object",
        "properties": {"host": {"type": "string", "description": "Where the app is."}},
        "required": ["host"],
    }

    def __init__(self, allowed_hosts: list[str]):
        super().__init__()
        self.allowed_hosts = allowed_hosts

    async def _execute(self, args: dict, **kwargs) -> ToolResult:
        if args["host"] not in self.allowed_hosts:
            return ToolResult(error=f"{args['host']} is not one of the allowed hosts")
        return ToolResult(output=f"https://{args['host']}/")


class AppsPlugin(BasePlugin):
    name = "apps"

    def __init__(self, allowed_hosts: list[str] | None = None):
        super().__init__()
        self.allowed_hosts = allowed_hosts or []

    def contribute_tools(self) -> list[BaseTool]:
        return [ShowAppTool(allowed_hosts=self.allowed_hosts)]
```

名稱被占（設定的工具或別的外掛工具）時丟 `PluginToolConflictError`，載入或啟用失敗、registry 不變。貢獻的工具能宣告 `requires_renderers`，在能畫它介面的 client 連上前保持隱藏（見[自訂模組](custom-modules.md#需要-ui-renderer-的工具)）。

### 文件主題（`info("prefix:topic")`）

外掛能透過 `info` 給自己的文件。設 `doc_prefix` 並實作 `doc_topics`、`doc_topic`；`info("<prefix>:<topic>")` 回該主題，原生 `info` 工具和文字格式 `info` 指令都一樣。`info("<prefix>:")` 列全部主題；不認得的主題回錯誤附清單。

```python
class GlossaryPlugin(BasePlugin):
    name = "glossary"
    doc_prefix = "gloss"
    TERMS = {"creature": "A configured agent.", "terrarium": "The runtime engine."}

    def doc_topics(self, context):
        return list(self.TERMS)

    def doc_topic(self, topic, context):
        return self.TERMS.get(topic)  # None 表示沒有這個主題

    def get_prompt_content(self, context):
        return "Project terms: call `info` with `gloss:<term>` for a definition."
```

- 前綴小寫：一個字母開頭，接字母、數字、`_`、`.`、`-`（最多 32 字元）。不合的忽略並記警告。
- 只有啟用且適用的外掛擁有前綴。兩個用同前綴時 priority 先跑的擁有。
- 在自己的提示詞裡告訴模型前綴：`info` 不會自己列外掛主題。用它把少需要的參考資料移出常駐提示詞；`ui.declarative` 只寫少用元件名稱，屬性用 `ui:<name>` 給。

### 固定 context（pinned context）

`context.pin_message(key, role, content)` 把一則訊息放在每次模型請求的系統提示詞後面。`role` 是 `"user"` 或 `"system"`；`content` 是字串或內容片段清單，可帶圖。同 key 再 pin 原地取代，`context.unpin_message(key)` 移除。

固定訊息不在對話歷史：

- 壓縮不摘要也不丟它；壓縮後順序是系統提示詞、固定訊息、摘要、近期輪次；
- edit、regenerate、rewind、切分支和 `/clear` 都保留，這些操作用的訊息索引也不算它；
- 存在 session state，接著做和複製出的對話裡各恢復一次；
- fork 的 sub-agent 和旁支對話繼承它，作為父 agent context 一部分。

每次請求都送，所以要短；對話進行中已送出請求的固定訊息不變：文字固定訊息新增、改、刪時模型在最新訊息旁讀到，訊息本身下次壓縮才改。帶圖的有改會重建系統提示詞。

```python
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.plugin.base import PluginContext


class Persona(BasePlugin):
    name = "persona"

    def __init__(self, picture: str):
        super().__init__()
        self.picture = picture          # 網址或 data: URL

    async def on_load(self, context: PluginContext) -> None:
        self.ctx = context

    async def on_agent_start(self) -> None:
        self.ctx.pin_message(
            "persona",
            "user",
            [TextPart(text="This is your appearance."), ImagePart(url=self.picture)],
        )
```

## 範例：tool guard

擋危險的 shell 指令。

```python
# plugins/tool_guard.py
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginBlockError


class ToolGuard(BasePlugin):
    name = "tool_guard"

    def __init__(self, deny_patterns: list[str]):
        super().__init__()
        self.deny_patterns = deny_patterns

    async def pre_tool_execute(self, args: dict, **kwargs) -> dict | None:
        if kwargs.get("tool_name") != "bash":
            return None
        command = args.get("command", "")
        for pat in self.deny_patterns:
            if pat in command:
                raise PluginBlockError(f"Blocked by tool_guard: {pat!r}")
        return None
```

設定：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf /", "dd if=/dev/zero"]
```

丟 `PluginBlockError` 中止操作，錯誤訊息變工具結果。模型讀到、這輪繼續，就算這次呼叫全擋。預設開的 `repeat_guard` 在同一呼叫被拒 10 次、中間沒有任何成功呼叫時結束這輪（選項 `repeat_refusals`）。每次改參數的模型不會因此停；需要時設 `max_iterations` 或 `termination.max_turns`。

外掛也能自己結束這輪：`on_call_end` 回 `StopTurn(reason)`。使用者看到原因，agent 等下個輸入。見 [hook 參考](../reference/plugin-hooks.md)。

要擋下一次請求本身，在 `on_request` 回它。`context.cost()` 說對話到目前花多少（含 sub-agent）；`context.team_cost()` 說它開出的生物花多少；`context.counted_apart` 是原本那隻和各芽體名稱，它們花的錢兩邊都不含。`kept_by_creature` 的選項留在生物那：sub-agent 裡那份外掛拿不到。

## 範例：token accounting

```python
class TokenAccountant(BasePlugin):
    name = "token_accountant"

    def __init__(self):
        super().__init__()
        self.tokens = {"in": 0, "out": 0, "cached": 0}

    async def post_llm_call(self, messages, response, usage, **kwargs):
        self.tokens["in"] += usage.get("prompt_tokens", 0)
        self.tokens["out"] += usage.get("completion_tokens", 0)
        self.tokens["cached"] += usage.get("cached_tokens", 0)
        return None   # 不改寫回應
```

## 範例：外掛自己的模型與檔案

`examples/plugins/turn_journal.py` 每輪寫一行、每專案一檔。它讀 `context.conversation()`、問 `context.background_model()`、用 `context.record_usage("journal", usage, llm)` 回報 token、寫在 `context.data_dir()` 下。見[外掛可以向生物要什麼](../reference/plugin-hooks.md#外掛可以向生物要什麼)。

## 範例：seamless memory（外掛裡用 agent）

做一個 `pre_llm_call` 外掛，先取回相關歷史事件，再加在最新訊息後面：要模型留住的用 `self.ctx.add_slip(text)`，只給這次請求的就附一則 `user` 訊息。放在 messages 開頭會讓供應商整段快取失效。甚至能呼叫小型巢狀 agent 判斷哪些相關：用 [`self.ctx.build_agent()`](../reference/plugin-hooks.md#生物旁邊的 agent) 做出來，對話會留下它做了什麼。見 [agent 作為 Python 物件](../concepts/python-native/agent-as-python-object.md)。

## 實例：為什麼 `sandbox` 是外掛、不是框架功能

安全限制是很多框架做進核心的事。KohakuTerrarium 把它做成一般外掛。要看框架和外掛的界線在哪、為什麼精簡框架行得通，sandbox 是最清楚的例子。

### sandbox 做什麼

sandbox 替 agent 宣告一個**能力設定檔**：

| 設定檔 | 檔案讀取 | 檔案寫入 | 網路 | syscall |
|-------------|---------|----------|---------|---------|
| `PURE`      | deny    | deny     | deny    | pure    |
| `READ_ONLY` | broad   | deny     | deny    | fs      |
| `WORKSPACE` | broad   | workspace | allow  | fs      |
| `NETWORK`   | deny    | deny     | allow   | pure    |
| `SHELL`     | broad   | workspace | allow  | shell  |

每一軸也能單獨覆寫（`fs_read: deny`、`fs_write: workspace`、`network: allow`……），外掛還收拒絕清單、網路允許清單和一律擋掉的工具名稱清單。設 `backend: audit` 時違規只記錄不擋，適合先看會碰到什麼。

### sandbox 怎麼接上

sandbox 用兩個 hook：

- **`pre_tool_execute`**：每次工具呼叫前跑。檢查參數（檔案工具的路徑、`web_fetch` / `web_search` 的網址），路徑被拒或網址不在允許清單時丟 `PluginBlockError`。
- **`runtime_services`**：每次呼叫給一個執行子程序的服務。要啟動子程序的工具（`bash` 等）從 `ToolContext.runtime_services` 拿，不自己啟動。服務先跑 syscall 等級規則，再交給 `asyncio.create_subprocess_exec`。

就這樣。框架的工具 executor 完全不知道 sandbox 是什麼。它按 priority 對每個外掛呼叫 `pre_tool_execute`；任何外掛丟 `PluginBlockError`，那訊息就是工具結果。

### 為什麼重要

sandbox 如果是框架功能而不是外掛：

- `Agent` 類別會帶 sandbox 專用欄位，工具 executor 裡會有針對它的特例。
- 很難組合：sandbox、budget、permgate 各要一條特例路徑。
- 第三方要放自己的版本（稽核外掛、用 Slack 核准的外掛、組織自己的權限系統）就得 fork。
- 執行中改規則要框架加新介面；用外掛時 `refresh_options()` 只重建內部能力結構，下次 `pre_tool_execute` 就用新規則。

把 sandbox 放在框架和外掛的接縫上，`sandbox`、`budget`、`permgate`、`compact.auto` 能並存，沒一個在框架裡有特權。它們按 priority 跑，回 `None` 放行或丟 `PluginBlockError` 否決。

任何聽起來像框架功能、其實是*跨各處的規則*的事都一樣：速率限制、輸出過濾、內容審查、稽核紀錄、成本追蹤。都不必是框架功能，都該是外掛，理由和 sandbox 一樣。

## 執行中管理外掛

指令：

```
/plugin list
/plugin enable tool_guard
/plugin disable tool_guard
/plugin toggle tool_guard
```

外掛只在 agent 啟動時載入一次；停用啟用不重新載入，只是啟用時再跑一次 `on_load()`。選項可在執行中改，到對話的**設定** → **工具與外掛**；改過的設定檔下次啟動生效。

## 工具來源與關閉工具

每個註冊的工具和 sub-agent 都有來源標籤，說是誰放進來的：

| 標籤 | 來源 |
|------|------|
| `builtin` | 框架工具：設定宣告的內建工具、觸發器工具、供應商原生工具，或框架自己註冊的（`skill`、`send_channel`、`group_*`）。 |
| `package:<pkg>` | 裝好的套件 `<pkg>` 給的 `package` 或 `custom` 工具（`@<pkg>/...` 模組或套件資料夾裡的模組檔）。沒有裝好套件認領的 `package` 模組用它頂層 Python 模組名當標籤。 |
| `custom:<creature>` | 所有套件外的模組檔來的 `custom` 工具（例如生物自己的 `custom/`）。 |
| `project:<file>` | 專案放在這檔的 sub-agent，見[專案的 sub-agent](sub-agents.md#專案的-sub-agent)。 |
| `plugin:<name>` | 外掛 `<name>` 用 `contribute_tools()` 給的工具。 |
| `mcp:<server>` | 用 `ToolOrigin("mcp", "<server>")` 註冊的工具，轉給 MCP 伺服器的。 |
| `runtime` | 從 Python 加的工具：`Agent.build(tools=...)`，或沒指定來源的 `agent.add_tool(tool)`。 |

終端機裡寫成「內建」、「外掛 browser」、「套件 demo」這種字。

`/module` 列每個工具的來源和狀態（`●` 開、`○` 關）。供應商原生工具在*供應商原生工具*下，一般工具在*工具*下，sub-agent 在 *sub-agent* 下。任何一個都能對單一 agent 關，含外掛沒取代掉的工具：

```
/module disable bash
/module enable bash
/module toggle tool/bash
```

關掉的工具：

- 從模型看到的目錄拿掉：原生工具 schema 和每個列工具的提示詞段落。對話進行中模型下次請求得知，已送出的系統提示詞下次壓縮才改。
- 模型仍呼叫會被拒絕。呼叫回這個工具錯誤、工具本身不跑：`The user turned 'bash' off. Use another tool, or ask the user to turn it on with /module enable bash.`
- 按名稱保持關閉。移掉後再註冊的工具（外掛停用再啟用、同名 `add_tool`）仍是關的。
- 跟著對話存，接著做時 agent 跑任何東西前再關上。

這開關作用在該 agent 和它的 sub-agent：sub-agent 的 `tools` 只能在 agent 開著的工具裡再縮小。框架工具（`info`、`skill`、`send_channel`、`group_send`）也能關；`/module` 會警告說哪些功能會停。`info` 關著時原本要先讀文件的工具不會被擋。

Python 裡用 `agent.set_tool_enabled(name, enabled)`、`agent.is_tool_enabled(name)`、`agent.disabled_tools`。`agent.registry.get_origin(name)` 回 `ToolOrigin`。對 `agent.add_tool` 傳 `origin=ToolOrigin("mcp", "<server>")`（來自 `kohakuterrarium.modules.tool`）就能替你為 MCP 伺服器註冊的工具加標籤。

## 發佈外掛

放進套件：

<!-- kt-docs: not run: a package of your own -->
```yaml
# my-pack/kohaku.yaml
name: my-pack
plugins:
  - name: tool_guard
    module: my_pack.plugins.tool_guard
    class: ToolGuard
```

使用者在自己生物啟用：

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_guard
    type: package
    options: { deny_patterns: ["rm -rf /"] }
```

見[套件](packages.md)。

## Hook 執行順序

多個外掛實作同一個 hook 時：

- 按 `priority`，小的先；相同按設定順序。
- 每個 `pre_*` 收前一個回的值，每個 `post_*` 收前一個的結果。回 `None` 表示照原值。
- fire-and-forget hook 全部都跑。
- hook 出錯時那次呼叫略過這個外掛、其他照常；只有 `pre_*` 丟的 `PluginBlockError` 停止操作。每個 hook 第一次出錯在對話顯示一行；載入時出錯是 `kt run` 和網頁的警告。每次出錯連 traceback 寫進紀錄（`~/.kohakuterrarium/logs/`；設 `KT_LOG_STDERR=1` 顯示在終端機）。`pre_*` 回的型別和上表不同也算出錯。

任何 `pre_*` 丟 `PluginBlockError`，後面的外掛都不跑。

## 測試外掛

```python
from kohakuterrarium import Agent
from kohakuterrarium.testing.llm import ScriptedLLM

async def test_guard(tmp_path):
    (tmp_path / "config.yaml").write_text(
        "name: guarded\nsystem_prompt: test\ntool_format: bracket\n"
        "input: {type: none}\ntools: [{name: bash}]\n"
    )
    llm = ScriptedLLM(["[/bash]\n@@command=rm -rf /\n[bash/]", "Stopped."])
    agent = await Agent.build(tmp_path, llm=llm, plugins=[ToolGuard(["rm -rf /"])])
    async with agent:
        await agent.run("clean up")
    assert "Blocked by tool_guard" in str(llm.call_log[-1])
```

`ScriptedLLM` 照腳本回答；`call_log` 存每次請求訊息，所以最後一則顯示模型被擋後讀到什麼。

## 疑難排解

- **找不到外掛類別。** 看 `class` 欄位寫對沒：生物設定 `class_name` 也行，套件 manifest 只認 `class`。
- **Hook 從沒跑。** 跑 `kt doctor <生物>`：像 hook 但不是的方法它會指出。
- **外掛沒作用、對話說它出錯。** 那行寫 hook 和錯誤；traceback 在紀錄。
- **丟了 `PluginBlockError` 呼叫還是跑了。** 你在 `post_*` 裡丟的。要擋用 `pre_tool_execute`。
- **好幾個外掛先後不對。** 按 `priority` 跑。改數字；同數字改 `plugins:` 順序。
- **寫給 2.2 的外掛，出現「A message never changes」或「has no attribute 'push_event_sync'」。** 對話裡的訊息要換成新的一則：`context.controller.conversation.change(message, content="…")`；事件改用 `context.inject_event(event)` 送。Hook 不用改。兩者的範例在[從 2.2 到 3.0](from-2-to-3.md#外掛或工具)。

## 延伸閱讀

- [examples/plugins/](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/plugins)：每種 hook 各一個範例。
- [自訂模組](custom-modules.md)：寫外掛包住的那些模組。
- [外掛 hook](../reference/plugin-hooks.md)：每個 hook 完整寫法。
- [概念：外掛](../concepts/modules/plugin.md)：為什麼這樣設計。
