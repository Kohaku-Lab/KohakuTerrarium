---
title: 外掛
summary: 外掛既掛在執行期事件上，也能貢獻提示詞文字：各自掛在哪裡、怎麼組合，以及什麼時候該用。
tags:
  - guides
  - plugin
  - extending
---

# 外掛

這一頁給想在模組*之間*加上行為、又不想改動任何模組的人看。

外掛修改的是控制器、工具、sub-agent 與 LLM 之間的連接方式，而不是模組本身。外掛是一個類別 `BasePlugin`：它掛在執行期事件上（LLM 呼叫前後、工具分派與執行前後、sub-agent 執行、壓縮、中斷等），也可以往系統提示詞貢獻文字。

概念先讀：[外掛](../concepts/modules/plugin.md)、[用法模式](../concepts/patterns.md)。

## 在哪裡設定

| 要做的事 | 網頁、桌面應用程式 | ktui | 命令列、檔案 |
|---|---|---|---|
| 為執行中的一隻生物開關外掛、改它的選項 | 對話的 **設定** → **工具與外掛** | `/plugin` | |
| 每個新對話的預設 | 設定 → **工具與外掛** | | |
| 為執行中的一隻生物關掉某個工具 | 對話的 **設定** → **工具與外掛** | `/module` | |
| 寫進生物本身 | **Studio** → 該生物 → **習慣** | | 生物設定的 `plugins:` |
| 安裝套件裡的外掛 | **資源庫** → **瀏覽** | | `kt install @<name>` |

<a id="什麼時候該寫-plugintool-或-module"></a>

## 該寫外掛、工具還是模組

- *工具*是模型叫名字就能用的東西。
- *模組*（輸入、輸出、觸發器、sub-agent）是一整塊執行期的介面。
- *外掛*是在它們*之間*執行的規則，例如擋下危險的呼叫、計算用量、加上提示詞、找出相關的記憶。

如果你的需求是「每次在 X 前後，都做 Y」，答案幾乎總是外掛。

<a id="prompt-貢獻"></a>

## 提供提示詞

做法：

- 繼承 `BasePlugin`。
- 設定 `name`、`priority`（數字越小，在外掛貢獻中越靠前）。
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

文字可以在生物執行時改變。KT 在每次請求前詢問，模型會在最新訊息旁讀到新的版本；外掛不必通知任何人。每次請求都不同的文字，例如時間，請改用 `context.inject_message_before_llm("user", text)`。

提示詞聚合器依 priority 收集這些貢獻，放進系統提示詞的 `## Plugin contributions` 位置，父代理和 sub-agent 都一樣。工具清單、工具指引、skills、團隊和執行方式這些區段屬於框架，不是外掛，見 [提示詞聚合](../concepts/impl-notes/prompt-aggregation.md)。

教模型一種回答形式的外掛（行內元件、整頁應用），改為實作 `presentation_contribution(context) -> str | None`。這些內容依 priority 收集進 `## Presenting your answer`，緊接在生物的基礎提示詞之後；沒有外掛回傳內容時，這個區段不存在。內容取決於連著的 client 能畫什麼時，把那些 renderer id 列在類別屬性 `prompt_renderers`（`frozenset({"kt.ui"})`）：其中一個出現或離開時，KT 會重新詢問，和用 `requires_renderers` 限制的工具一樣，並在最新訊息旁把差異告訴模型。

工具本身也可以透過 `prompt_contribution()` 貢獻短的提示詞指引，彙整進 `## Tool guidance` 區段，和外掛無關。

`priority` 越小越早執行，用它把外掛排到正確的位置。

## Lifecycle hook

繼承 `BasePlugin`，並實作以下任意 hook。`pre_*`、`post_*` 與 `on_*` 除非另外註明都是 async，其他不是。

| Hook | 寫法 | 效果 |
|---|---|---|
| `on_load(context)` | agent 啟動時初始化 |（無）|
| `on_unload()` | 停止時清理 |（無）|
| `on_disable()` | 同步；執行期停用生效後呼叫 | 在這裡放掉外掛佔用的東西。KT 不會等你清理完：之後重新啟用時的 `on_load` 可能更早開始，順序要自己處理，並在 `on_unload` 裡等它做完 |
| `keeps_awake()` | 同步；回傳 `bool` | [閒置的程序](serving.md#讓生物在自己的-process-裡執行)現在結束的話，是否會錯過或失去外掛的什麼。它的 task 與觸發器會自動算進去；執行緒、程式與連線由它說明 |
| `should_apply(context)` | 回傳 `bool` | 依 agent 或模型動態決定是否適用 |
| `pre_llm_call(messages, **kwargs)` | 回傳 `list[dict] \| None` | 取代送往 LLM 的訊息。請加在最後，[不要加在開頭](../reference/plugin-hooks.md#llm-hooks) |
| `post_llm_call(messages, response, usage, **kwargs)` | 回傳 `str \| None` | 改寫助理最後的文字 |
| `pre_tool_dispatch(call, context)` | 回傳改寫後的呼叫，或 raise `PluginBlockError` | 在交給 executor 之前，改寫或否決解析出的工具呼叫 |
| `pre_tool_execute(args, **kwargs)` | 回傳 `dict \| None`；或 raise `PluginBlockError` | 取代參數或阻擋呼叫 |
| `post_tool_execute(result, **kwargs)` | 回傳 `ToolResult \| None` | 取代工具結果 |
| `pre_subagent_run(task, **kwargs)` | 回傳 `str \| None` | 取代 sub-agent 的任務文字 |
| `post_subagent_run(result, **kwargs)` | 回傳結果或 `None` | 取代 sub-agent 結果 |
| `contribute_commands()` | 回傳 `dict[name, BaseCommand]` | 加入控制器的 `##command##` 處理器 |
| `contribute_termination_check()` | 回傳 callable 或 `None` | 參與決定這次執行是否該停止 |
| `get_tool_visibility(context)` | 回傳 `ToolVisibility \| None` | 限制模型看到的工具目錄，包括原生 schema 與提示詞（`allowed_tools` / `allowed_subagents`，`None` 表示不限制；`hidden_tools` 只隱藏指定的工具） |
| `contribute_tools()` | 回傳 `list[BaseTool]` | 加入外掛啟用期間存在的工具 |
| `contribute_subagents(folders)` | 回傳 `list[SubAgentConfig]` | 加入 sub-agent，也可以依 agent 工作的專案而定 |
| `contribute_user_commands()` | 回傳 `dict[name, UserCommand]` | 加入給使用者的斜線指令 |
| `runtime_services(context)` | 回傳 `dict[str, Any]` | 透過 `ToolContext` 提供工具可以使用的東西 |
| `get_prompt_content(context)`、`presentation_contribution(context)` | 回傳 `str \| None` | [提示詞貢獻](#提供提示詞) |
| `doc_topics(context)`、`doc_topic(topic, context)` | 回傳 `list[str]`；`str \| None` | [文件主題](#文件主題infoprefixtopic) |
| `on_call_end(call)` | 回傳 `StopTurn \| None` | 每次工具或 sub-agent 呼叫之後；`StopTurn(reason)` 結束這一輪 |
| `on_request()` | 回傳 `StopTurn \| None` | 每次請求模型之前，sub-agent 的也一樣；`StopTurn(reason)` 改為結束這一輪 |
| `on_compact_start(context_length)` | 回傳 `bool \| None` | 壓縮之前；`False` 阻止這一次 |

`pre_tool_execute` / `post_tool_execute` 收到的關鍵字參數包含 `tool_name`、`tool`（工具實例），在主代理中還有 `job_id` 與 `context`。請一律接受 `**kwargs`；之後可能加入新的關鍵字。

只是通知的回呼（不看回傳值，也改不了內容）：

- `on_agent_start`、`on_agent_stop`
- `on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`
- `on_session_attach`
- `on_compact_end`

只想在某些 agent 或模型上使用時，寫 `applies_to = {agent_names: [...], model_patterns: [...]}` 就好，不必寫程式判斷。

### 外掛的設定

設定檔裡的 `options:` 會成為 `__init__` 的參數。要讓 KT 檢查這些值，並顯示在對話的**設定** → **工具與外掛**和 Studio 裡生物的**習慣**中，就在 `option_schema()` 裡列出來：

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

- `type` 可以是 `string`、`int`、`float`、`bool`、`enum`（加上 `values`）、`list`（加上 `item_type`）或 `dict`；`min`、`max` 是數字的範圍，`label` 是給使用者看的名稱，`doc` 是旁邊的說明文字。套件可以帶上它們的[其他語言](packages.md#其他語言的選項)。
- 清空的選項會回到它的 `default`。一段文字（清單裡的也一樣）最多 256 個字元，除非寫了 `max_length`。
- hook 裡讀 `self.options["most"]`，生物執行中改的值就會從下一次呼叫生效。由選項計算出來的東西放進 `refresh_options()`，每次修改後都會執行。
- 設定檔裡的值不對時，建立生物就會出錯：`'most' must be an integer`。

### 清單裡怎麼顯示外掛

`listed` 決定外掛在列出或開關外掛的每個地方怎麼出現：設定、聊天的右欄、Studio、手機、ktui 與 `/plugin`。

| `listed` | 顯示成 |
|---|---|
| `True`（預設） | 自己一項 |
| 一個名稱，例如 `"Weather"` | 寫同一個名稱的外掛合成這個名稱的一項，裡面各有一個開關 |
| `False` | 不顯示：沒有東西要使用者決定的外掛 |

```python
class Forecast(BasePlugin):
    name = "forecast"
    listed = "Weather"
    group_order = 1
    settings_at = "ext:my-weather/stations"
```

- `group_order` 決定這一項裡開關的順序，小的在前。
- `settings_at` 寫設定頁裡有這個外掛所需東西的那一節，KT 的或套件加上的都可以，也可寫成 `section/card`；這一項會有一個打開它的按鈕。
- 不列出只是不顯示。設定檔、`/plugin enable <name>`、`/module show <name>` 和 API 照樣認得它；生物自己的設定寫到的外掛，Studio 都會顯示。
- 套件可以在 `kohaku.yaml` 的項目寫同樣三個 key，以那裡寫的為準。那裡有 `gone` 或 `replaced_by` 的外掛不會列出。manifest 裡不列出的，Library 與 `kt extension` 也不顯示。
- `standing()` 回傳一個字，說明外掛現在為它的生物做什麼。KT 有對應文字時就會顯示。
  外掛用 `get_tool_visibility()` 對模型隱藏的工具，上方也是這段文字；沒列出的外掛，它隱藏的工具不顯示。

KT 自己的外掛裡，`computer` 與 `browser` 是一項，`sandbox` 與 `budget` 各一項。`permgate`、`compact.auto`、`repeat_guard`、`goal`、`persistent`、`gems`、`ui.apps`、`ui.declarative` 與 `ui.view` 不列出。

### 外掛的持久狀態

`context.get_session_state(key)` / `set_session_state(key, value)` 保存對話裡所有生物共用的狀態。團隊分布在幾台電腦上時，每台電腦各存一份；使用者一律允許的工具（`permgate`）由 KT 保持一致。

要在恢復對話後仍然存在的狀態，用 `context.get_state(key)` 與 `context.set_state(key, value)`。寫入的內容只屬於這個生物名稱與這個外掛名稱，即使多隻生物共用一段對話儲存。沒有連上 store 時，讀取回傳 `None`，寫入不做任何事。

值必須是單純的資料：文字、數字、列表、字典，也可以是集合、日期、路徑與 numpy 陣列。自己的類別的物件無法讀回，請存它的欄位。

對話在另一台電腦上開啟時，這些狀態會一起過去。其中的路徑或程序編號在那裡可能沒有意義，或者指向別的東西：使用之前先確認它是你的。

對話的分支會得到這些狀態的複本。以 `not-in-forks:` 開頭的 key 只留在原本的對話，適合用來指向只有一份的東西。

較舊的對話對整個 store 只有一份依外掛與 key 的記錄。沒有屬於這隻生物的記錄時，讀取仍會回傳那個舊值。寫入不會動到舊記錄；明確存下的 `None` 也會蓋過它。舊記錄沒有寫明原本屬於誰，所以已被另一隻生物覆蓋的值無法自動找回。

### 貢獻工具

`contribute_tools()` 回傳屬於這個外掛的工具實例，每個外掛實例只呼叫一次。外掛載入或啟用時，這些工具加入 registry、executor 與系統提示詞；停用或移除時離開；再次啟用會恢復同一批實例。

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

名稱已被佔用（設定裡的工具，或另一個外掛的工具）時會丟出 `PluginToolConflictError`，載入或啟用失敗，registry 不變。貢獻的工具可以宣告 `requires_renderers`，在能畫出它介面的 client 連上之前保持隱藏（見[自訂模組](custom-modules.md#需要-ui-渲染器的工具)）。

### 文件主題（`info("prefix:topic")`）

外掛可以透過 `info` 提供自己的文件。設定 `doc_prefix`，並實作 `doc_topics` 與 `doc_topic`；`info("<prefix>:<topic>")` 會回傳該主題，原生的 `info` 工具與文字格式的 `info` 指令都一樣。`info("<prefix>:")` 列出所有主題；不認識的主題會回傳錯誤，並附上列表。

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

- 前綴是小寫：一個字母，接著是字母、數字、`_`、`.` 或 `-`（最多 32 個字元）。不合規則的前綴會被忽略並記錄警告。
- 只有啟用且適用的外掛擁有前綴。兩個外掛用同一個前綴時，依 priority 先執行的那個擁有它。
- 在你自己的提示詞內容裡告訴模型這個前綴：`info` 不會自己列出外掛主題。用它把很少需要的參考資料移出一直載入的提示詞；`ui.declarative` 就只寫出較少用的元件名稱，屬性則以 `ui:<name>` 提供。

### 固定 context（pinned context）

`context.pin_message(key, role, content)` 把一則訊息放在每次模型請求的系統提示詞之後。`role` 是 `"user"` 或 `"system"`；`content` 是字串或內容片段的清單，所以可以帶圖片。同一個 key 再次 pin 會原地取代，`context.unpin_message(key)` 移除它。

固定訊息不在對話歷史裡：

- 壓縮不會摘要或丟棄它們；壓縮後的順序是系統提示詞、固定訊息、摘要、近期輪次；
- edit、regenerate、rewind、切換分支與 `/clear` 都會保留它們，這些操作使用的訊息索引也不計入它們；
- 它們存在 session state 中，恢復時與在複製出的對話裡各恢復一次；
- fork 出來的 sub-agent 與旁支對話會繼承它們，作為父代理 context 的一部分。

每次請求都會送出固定訊息，所以內容要短；對話進行中時，已送出請求的固定訊息保持原樣：文字的固定訊息新增、改變或移除時，模型在最新一則訊息旁邊讀到，固定訊息本身在下一次壓縮時才改變。帶圖片的固定訊息有改變時會重新建立系統提示詞。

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

阻擋危險的 shell 指令。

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

丟出 `PluginBlockError` 會中止該操作，錯誤訊息會成為工具結果。
模型會讀到它，該輪會繼續，即使這一次的呼叫全部被阻擋。
預設開啟的 `repeat_guard` 會在同一個呼叫被拒絕 10 次、且其間沒有任何成功的呼叫時結束
該輪（選項 `repeat_refusals`）。每次都改變參數的模型不會因此停下；需要時請設定
`max_iterations` 或 `termination.max_turns`。

外掛也可以自己結束該輪：在 `on_call_end` 回傳 `StopTurn(reason)`。使用者會看到原因，agent
等待下一個輸入。請見 [hook 參考](../reference/plugin-hooks.md)。

要攔下的是下一次請求本身時，在 `on_request` 回傳它。`context.cost()` 會說對話到目前花了多少，含 sub-agent；`context.team_cost()` 會說它生出的生物花了多少；`context.counted_apart` 是原本那隻和各芽體的名字，它們花的錢兩邊都不含。寫在 `kept_by_creature` 裡的選項留在生物那裡：sub-agent 裡的那份外掛拿不到。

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

`examples/plugins/turn_journal.py` 為每一輪寫一行，每個專案一個檔案。它讀 `context.conversation()`，問 `context.background_model()`，用 `context.record_usage("journal", usage, llm)` 回報 token，並寫在 `context.data_dir()` 底下。見[外掛可以向生物要什麼](../reference/plugin-hooks.md#外掛可以向生物要什麼)。

## 範例：seamless memory（在外掛裡用 agent）

做一個 `pre_llm_call` 外掛，先取回相關的歷史事件，再把它們加在最新訊息後面：要讓模型留著的用 `self.ctx.add_slip(text)`，只給這次請求的就附加一則 `user` 訊息。放在 messages 開頭會讓供應商對整個對話的快取失效。你甚至可以呼叫一個小型巢狀 agent 來判斷哪些內容相關：用 [`self.ctx.build_agent()`](../reference/plugin-hooks.md#生物旁邊的代理) 做出來，對話就會留下它做了什麼。可參考 [agent 作為 Python 物件](../concepts/python-native/agent-as-python-object.md)。

## 內建執行期外掛

跨越各模組的事項都做成普通外掛。它們在框架裡沒有特殊地位，用的是和你的外掛相同的 hook。完整參考：[內建外掛](../reference/builtin-plugins.md)。

| 名稱 | 類型 | Hook | 用途 |
|---|---|---|---|
| `sandbox` | 外掛 | `pre_tool_execute`、`runtime_services` | 硬性的能力限制：檔案讀寫範圍、網路允許清單、子程序的 syscall 等級。能力設定檔（`PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL`）加上各軸的覆寫。執行中就能重新設定。 |
| `budget` | 外掛 | `pre_llm_call`、`post_llm_call`、`pre_tool_execute`、`post_tool_execute`、`pre_subagent_run`、`get_prompt_content` | 多軸的預算計數與執行（輪次、工具呼叫、時間）。各軸寫在 `options` 下。 |
| `repeat_guard` | 外掛 | `pre_tool_execute`、`post_tool_execute`、`on_call_end`、`on_event` | 預設開啟。同一個呼叫被拒絕 10 次後結束這一輪（選項 `repeat_refusals`）。同一個工具呼叫以相同參數、相同錯誤連續失敗 3 次後（選項 `repeat_failures`）阻擋它，直到參數改變或新的一輪開始。 |
| `persistent` | 外掛 | `contribute_tools`、`contribute_user_commands`、`get_prompt_content`、`on_turn_end` | 預設開啟。`/persistent on` 讓 agent 做到任務完成為止：模型用 `wake_later` 安排自己何時醒來；背景工作在執行而沒有安排時，由外掛喚醒它。見[參考](../reference/builtin-plugins.md#persistent)。 |
| `permgate` | 外掛 | `pre_tool_execute`、`on_load` | 工具呼叫由使用者核准：把確認送到輸出匯流排並等待回覆。 |
| `compact.auto` | 外掛 | `post_llm_call`、`on_load` | LLM 呼叫的 token 用量高時觸發 context 壓縮。 |
| `ui.apps` | 外掛 | `contribute_tools`、`presentation_contribution` | 預設開啟。加入 `canvas`：聊天旁邊的網頁、文件、程式碼與圖片。見[聊天小工具](chat-widgets.md)。 |
| `ui.declarative` | 外掛 | `presentation_contribution`、`pre_llm_call` | 預設開啟。行內 UI：agent 在回答裡寫出表格、圖表、示意圖與控制項。見[聊天小工具](chat-widgets.md#行內-ui)。 |
| `ui.view` | 外掛 | `contribute_tools` | agent 提出對網頁某個檢視的修改，由你套用。見[參考](../reference/builtin-plugins.md#uiview)。 |
| `computer` | 外掛 | `contribute_tools`、`contribute_user_commands`、`get_tool_visibility`、`runtime_services`、`get_prompt_content`、`pre_llm_call` | 預設開啟；在設定裡開啟一個地方之前什麼都不顯示。給生物工作用的桌面。見[電腦操作](computer-use.md)。 |
| `browser` | 外掛 | `contribute_tools`、`runtime_services`、`pre_tool_execute`、`get_prompt_content` | 給生物用的瀏覽器。見[瀏覽器](browser.md)。 |
| `goal` | 外掛 | `contribute_user_commands` | `/goal`：跨越許多輪的任務。KT 會自己加入。見 [Drive 與 /goal](goal.md)。 |
| `gems` | 外掛 | `contribute_tools`、`get_tool_visibility`、`get_prompt_content` | 讓生物成為 [Gems](gems.md) 的部分。KT 會自己加入。 |
| `auto-compact` | 外掛包 |（無）| 展開為 `compact.auto`。唯一的內建執行期外掛包。 |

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

內建 sub-agent 已經有 `budget`：`explore`、`critic` 與 `fork` 會收到收尾的提醒，其他的使用上面的選項和 `auto-compact`。完整說明見[sub-agent 指南](sub-agents.md)。

## 實例：為什麼 `sandbox` 是外掛，不是框架功能

安全限制是許多框架會做進核心的事。KohakuTerrarium 把它做成普通外掛。要看框架與外掛的界線在哪裡、為什麼精簡的框架行得通，sandbox 是最清楚的例子。

### sandbox 做了什麼

Sandbox 為 agent 宣告一個**能力設定檔**：

| 設定檔 | 檔案讀取 | 檔案寫入 | 網路 | syscall |
|-------------|---------|----------|---------|---------|
| `PURE`      | deny    | deny     | deny    | pure    |
| `READ_ONLY` | broad   | deny     | deny    | fs      |
| `WORKSPACE` | broad   | workspace | allow  | fs      |
| `NETWORK`   | deny    | deny     | allow   | pure    |
| `SHELL`     | broad   | workspace | allow  | shell  |

每一軸也可以單獨覆寫（`fs_read: deny`、`fs_write: workspace`、`network: allow`……），外掛還接受拒絕清單、網路允許清單，以及一律阻擋的工具名稱清單。設定 `backend: audit` 時，違規只記錄、不阻擋，適合先看看會碰到什麼。

### sandbox 怎麼接上

Sandbox 用兩個 hook：

- **`pre_tool_execute`**：在每次工具呼叫之前執行。它檢查參數（檔案工具的路徑，`web_fetch` / `web_search` 的網址），路徑被拒絕或網址不在允許清單時丟出 `PluginBlockError`。
- **`runtime_services`**：為每次呼叫提供一個執行子程序的服務。需要啟動子程序的工具（`bash` 等）從 `ToolContext.runtime_services` 取得它，不自己啟動。這個服務先執行 syscall 等級的規則，再交給 `asyncio.create_subprocess_exec`。

就這些。框架的工具 executor 完全不認識 sandbox 的意義。它依 priority 對每個外掛呼叫 `pre_tool_execute`；任何外掛丟出 `PluginBlockError`，那則訊息就成為工具結果。

### 為什麼重要

如果 sandbox 是框架功能而不是外掛：

- `Agent` 類別會帶著 sandbox 專用的欄位，工具 executor 裡會有針對 sandbox 的特例。
- 組合會很困難：sandbox、budget、permgate 各自需要一條特例路徑。
- 第三方要放進自己的版本（稽核外掛、用 Slack 核准的外掛、組織自己的權限系統），就得 fork。
- 執行中重新設定規則需要框架增加新的介面；用外掛時，`refresh_options()` 只重建內部的能力結構，下一次 `pre_tool_execute` 就用新的規則。

把 sandbox 放在框架與外掛的接縫上，`sandbox`、`budget`、`permgate`、`compact.auto` 就能並存，沒有一個在框架裡享有特權。它們依 priority 執行，各自回傳 `None` 放行，或丟出 `PluginBlockError` 否決。

任何聽起來像框架功能、其實是*跨越各處的規則*的事都一樣：速率限制、輸出過濾、內容審查、稽核記錄、成本追蹤。它們都不必是框架功能，都該是外掛，理由和 sandbox 相同。

## 在執行時管理外掛

指令：

```
/plugin list
/plugin enable tool_guard
/plugin disable tool_guard
/plugin toggle tool_guard
```

外掛只在 agent 啟動時載入一次；停用和啟用不會重新載入它，只是啟用時再執行一次 `on_load()`。選項可以在生物執行時更改，在對話的**設定** → **工具與外掛**；改過的設定檔從下次啟動起生效。

## 工具來源與關閉工具

每個已註冊的工具和 sub-agent 都帶有來源標籤，說明是誰把它放進來的：

| 標籤 | 來源 |
|------|------|
| `builtin` | 框架工具：設定中宣告的內建工具、觸發器工具、供應商原生工具，或框架自行註冊的工具（`skill`、`send_channel`、`group_*`）。 |
| `package:<pkg>` | 由已安裝套件 `<pkg>` 提供的 `package` 或 `custom` 工具（`@<pkg>/...` 模組，或位於該套件資料夾內的模組檔案）。沒有任何已安裝套件認領的 `package` 模組，以其頂層 Python 模組名稱作為標籤。 |
| `custom:<creature>` | 來自所有已安裝套件之外的模組檔案的 `custom` 工具（例如生物自己的 `custom/` 資料夾）。 |
| `project:<file>` | 專案放在這個檔案裡的 sub-agent，見[專案的 sub-agent](sub-agents.md#專案的-sub-agent)。 |
| `plugin:<name>` | 外掛 `<name>` 透過 `contribute_tools()` 提供的工具。 |
| `mcp:<server>` | 以 `ToolOrigin("mcp", "<server>")` 註冊的工具，用於轉送到 MCP 伺服器的工具。 |
| `runtime` | 從 Python 加入的工具：`Agent.build(tools=...)`，或未指定來源的 `agent.add_tool(tool)`。 |

終端機裡寫成「內建」、「外掛 browser」、「套件 demo」這樣的字。

`/module` 列出每個工具的來源與狀態（`●` 開啟，`○` 關閉）。供應商原生工具列在
*供應商原生工具* 下，一般工具列在 *工具* 下，sub-agent 列在 *sub-agent* 下。任何一個都可以針對單一 agent 關閉，
包括外掛沒有取代掉的工具：

```
/module disable bash
/module enable bash
/module toggle tool/bash
```

被關閉的工具：

- 從模型看到的目錄中移除：原生工具 schema 以及每個列出工具的提示詞段落。對話進行中時，模型在下一次請求得知，已送出的系統提示詞在下一次壓縮時改變。
- 模型仍然呼叫時會被拒絕。呼叫會回傳下列工具錯誤，工具本身不會執行：
  `The user turned 'bash' off. Use another tool, or ask the user to turn it on with /module enable bash.`
- 以名稱保持關閉。被移除後再次註冊的工具（外掛停用後再啟用、以相同名稱呼叫 `add_tool`）仍然是關閉的。
- 會隨對話儲存，恢復（resume）時在 agent 執行任何東西之前再次關閉。

這個開關作用於該 agent 和它的 sub-agent：sub-agent 的 `tools` 只能在 agent 已開啟的工具中再縮小範圍。
框架工具（`info`、`skill`、`send_channel`、`group_send`）也可以關閉；`/module`
會顯示警告，說明哪些功能會停止運作。`info` 關閉期間，原本需要先讀取文件的工具不會被阻擋。

在 Python 中使用 `agent.set_tool_enabled(name, enabled)`、`agent.is_tool_enabled(name)`
與 `agent.disabled_tools`。`agent.registry.get_origin(name)` 回傳工具的 `ToolOrigin`。
對 `agent.add_tool` 傳入 `origin=ToolOrigin("mcp", "<server>")`（來自
`kohakuterrarium.modules.tool`），即可為你為 MCP 伺服器註冊的工具加上標籤。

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

使用者在自己的生物中啟用它：

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_guard
    type: package
    options: { deny_patterns: ["rm -rf /"] }
```

詳見 [套件](packages.md)。

## Hook 的執行順序

多個外掛實作同一個 hook 時：

- 依 `priority` 執行，數字小的先；相同時依設定裡的順序。
- 每個 `pre_*` hook 收到前一個外掛回傳的值，每個 `post_*` hook 收到前一個外掛的結果。回傳 `None` 表示保持原值。
- Fire-and-forget hook 全都會執行。
- hook 出錯時，那次呼叫略過這個外掛，其他照常；只有 `pre_*` hook 丟出的 `PluginBlockError` 會停止操作。每個 hook 第一次出錯會在對話裡顯示一行；外掛載入時出錯則是 `kt run` 和網頁的警告。每次出錯都連同 traceback 寫進紀錄（`~/.kohakuterrarium/logs/`；設 `KT_LOG_STDERR=1` 會顯示在終端機）。`pre_*` hook 回傳的型別和上面的表不同，也算出錯。

任何 `pre_*` hook 丟出 `PluginBlockError`，後面的外掛都不再執行。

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

`ScriptedLLM` 照腳本回答；`call_log` 保存每次請求的訊息，所以最後一則顯示模型在被阻擋之後讀到了什麼。

## 疑難排解

- **找不到外掛的類別。** 看 `class` 欄位有沒有寫對：生物設定裡 `class_name` 也可以，套件的 manifest 只認 `class`。
- **Hook 從來沒有執行。** 執行 `kt doctor <生物>`：看起來像 hook 但不是的方法，它會指出來。
- **外掛沒有作用，對話說它出錯了。** 那一行寫著 hook 和錯誤；traceback 在紀錄裡。
- **`PluginBlockError` 丟出了，但呼叫還是執行了。** 你是在 `post_*` hook 裡丟出的。要阻擋，請用 `pre_tool_execute`。
- **好幾個外掛的先後不對。** Hook 依 `priority` 執行。改它的數字；數字相同時，改 `plugins:` 清單裡的順序。

## 延伸閱讀

- [examples/plugins/](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/plugins)：每種 hook 類型各有一個範例。
- [自訂模組](custom-modules.md)：撰寫外掛所包圍的那些模組。
- [外掛 hook](../reference/plugin-hooks.md)：每個 hook 完整的寫法。
- [概念：外掛](../concepts/modules/plugin.md)：為什麼這樣設計。
