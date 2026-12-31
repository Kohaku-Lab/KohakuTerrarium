---
title: 自訂模組
summary: 自己寫工具、輸入、輸出、觸發器、sub-agent、聊天應用程式和語音服務，不用模型就能測。
tags:
  - guides
  - extending
  - module
---

# 自訂模組

組成生物的每一樣東西都可以自己做：查你資料庫的工具、讀你佇列的輸入、等你感測器的觸發器、送到你聊天室的輸出。寫一個小小的 Python 類別，在設定裡寫它的名字就好，KT 本身一行都不用改。

| 想讓生物 | 就寫 |
|---|---|
| 在模型決定時做某件事 | 一個[工具](#工具)，最簡單就是一個函式 |
| 收人或程式送來的東西 | 一個[輸入](#輸入) |
| 有事發生就醒來 | 一個[觸發器](#觸發器) |
| 把文字送到別的地方 | 一個[輸出](#輸出) |
| 有個專做某一類事的幫手 | 一個 [sub-agent](#sub-agent)，常常一行程式都不用 |
| 能從另一個聊天軟體找到 | 一個[聊天應用程式](#聊天應用程式) |
| 用你自己的服務聽和講 | 一個[語音服務](#語音服務) |
| 在每一步前後做點事 | 一個[外掛](plugins.md) |

不想自己寫也行：在 [Studio](raising-creatures.md) 說出生物要做什麼，飼育員會寫好那個元件並試過。

先看概念：[模組](../concepts/modules/README.md)，以及 `../concepts/modules/` 底下每種模組各一頁。

<a id="自訂模組長什麼樣"></a>

## 長什麼樣

一個模組就是一個 Python 檔，放哪都行，通常在生物資料夾或套件裡。設定裡用 `module: ./path/to/file.py` 加 `class: YourClass` 指它。（每種都寫 `class`。外掛另外也收舊寫法 `class_name`，見[外掛](plugins.md)。）

模組可以匯入放在它旁邊的檔案，或生物 `custom/` 資料夾裡的檔案：寫 `import helper`，旁邊的檔案也可以寫 `from .helper import price`，放在檔案開頭或函式裡都行。每個資料夾有自己的輔助檔，所以兩個生物可以各有一個 `helper.py`。同一個資料夾的模組共用那裡的輔助檔。輔助檔改過之後才啟動的生物，拿到的是新版。和已安裝的函式庫同名時，用的是函式庫；`custom/` 裡的檔案則優先於函式庫。

全部的接法都一樣，差在類別要有哪些方法。

## 工具

最簡單的工具就是一個函式。模型讀它的 docstring，填它的參數：

```python
# tools/stock.py
import kohakuterrarium as kt


@kt.tool
async def in_stock(article: str) -> str:
    """How many pieces of an article are in the store. Use it before you promise a delivery."""
    return f"{article}: 12"
```

```yaml
tools:
  - name: in_stock
    type: custom
    module: ./tools/stock.py
    class: in_stock
```

寫成類別能做更多事：選項、工作資料夾、進度、圖片，還能影響要不要先問你。

要寫的（`kohakuterrarium.modules.tool.base`）：

- 繼承 `BaseTool`
- 實作 `tool_name`、`description`、`_execute(args, **kwargs) -> ToolResult`
- 在 `parameters` 用 JSON schema 跟模型說明參數（或由 `get_parameters_schema()` 回傳）
- 需要 `context=ToolContext` 時設 `needs_context = True`
- 要跑好幾分鐘的工作設 `execution_mode = ExecutionMode.BACKGROUND`；沒設的話輪次會等結果
- 選填：用 `prompt_contribution()` 給一段簡短提示詞提示
- 選填：呼叫要和同一次回答裡其他不安全工具保持順序時，標 `is_concurrency_safe = False`
- 選填：用 `media_policy = MediaPolicy(...)` 說明結果裡的圖片、影片、音訊怎麼存和顯示
- 選填：覆寫 `get_full_documentation()`（由 `info` 框架指令載入）
- 呼叫只讀取、和使用者或團隊講話、或只記 agent 自己的筆記時，設 `changes_nothing = True`；審批（開 `skip_unchanging` 的 `permgate`）就不問它。只有部分呼叫如此時覆寫 `only_reads(args)`，對那些呼叫回 `True`。`@kt.tool` 函式寫 `@kt.tool(changes_nothing=True)`，或給一個以參數為輸入的函式
- 選填：參數只有模型看得懂時覆寫 `explained(args, context)`，呼叫前的詢問顯示它回的值（`browser_act` 在 ref 後加控制項名稱）。工作和工作資料夾無關時設 `runs_in_folder = False`
- 選填：幾個工具同組時設 `allowed_as = "myfamily_*"`；使用者對其中一個選「這段對話裡都允許」，就等於允許符合樣式的每個工具（瀏覽器工具都是 `browser_*`）
- 設 `shows_draft = True` 並實作 `draft(arguments)`，client 就能在模型還在寫呼叫時顯示寫出的內容（例如 `canvas`）

最小工具：

```python
# tools/my_tool.py
from kohakuterrarium.modules.tool.base import (
    BaseTool, ExecutionMode, ToolContext, ToolResult,
)


class MyTool(BaseTool):
    tool_name = "my_tool"
    description = "Do the thing."
    execution_mode = ExecutionMode.DIRECT
    needs_context = True
    parameters = {
        "type": "object",
        "properties": {"target": {"type": "string", "description": "What to do it to."}},
        "required": ["target"],
    }

    async def _execute(self, args: dict, *, context: ToolContext | None = None) -> ToolResult:
        target = args["target"]
        # context.working_dir, context.session, context.environment, ...
        return ToolResult(output=f"Did the thing to {target}.")
```

Config：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

`class` 也能寫上面掛 `@kohakuterrarium.tool` 的函式（適合沒選項的工具），或模組裡已做好的物件，例如 `MY_TOOL = MyTool(limit=3)`。每隻生物拿自己一份。外掛、觸發器、輸入、輸出、指令也一樣，寫在這裡或 `kohaku.yaml` 都行。見 [`@kt.tool`](../reference/python.md#kttool--functiontool)。

工具執行模式（用 `BaseTool.execution_mode` 設）：

- **direct**（預設）：在同一輪 await，結果變成 `tool_complete` 事件。
- **background**：送出後回 job id，結果晚點到。
- **stateful**：做一段給一段結果，能跨好幾輪。

並行是另一個設定：工具會不安全地改共用狀態時（破壞性 shell 指令、寫同一資源等）設 `is_concurrency_safe = False`。executor 照回答裡順序跑這類工具的直接呼叫；轉背景的不擋其他呼叫。

還有一種工具由供應商自己跑。要做這種設 `is_provider_native = True` 和 `provider_support = frozenset({...})`；executor 略過它，由供應商在連線另一端處理。

### 檔案路徑參數

會讀寫檔案的工具用 `path_arguments` 指那些參數，把每個對到 `"read"` 或 `"write"`：

```python
class UploadTool(BaseTool):
    path_arguments = {"media": "read", "save_to": "write"}
```

內建 `sandbox` 外掛在工具執行前對每個宣告參數套 `fs_read` / `fs_write` / `fs_deny` 策略。值可以是一個路徑或路徑清單；相對路徑按 agent 工作資料夾解析，和 `ToolContext.resolve_path` 一樣。沒宣告沙盒看不到路徑，所以碰檔案的套件工具都該宣告。外掛在 `pre_tool_execute` 的 `tool` 關鍵字參數拿到工具實例。

### 宣告網路使用

會連網的工具要宣告連網方式，`sandbox` 的 `network` / `network_allowlist` 政策才套得上（和宣告檔案路徑的 `path_arguments` 同一做法）：

```python
class MirrorTool(BaseTool):
    url_arguments = ("source",)          # 存放要抓取 URL 的參數
    network_hosts = ("api.example.com",)  # 不論參數為何都會連的主機
    network_access = False                # True：目的主機由別處決定
```

- `url_arguments`：值是一個或一串 URL。值先去掉前後空白和控制字元；不以 `http://` 或 `https://`（不分大小寫）開頭的當 `https://` 檢查。每個主機要過白名單，`network=deny` 拒絕呼叫。有白名單時解析不出主機的值（例如 `http://[::1`，或路徑前出現反斜線）也拒絕；沒白名單時 sandbox 不驗 URL。主機比對不分大小寫、其他照原樣：`münchen.de` 和 `xn--mnchen-3ya.de` 是不同條目，`example.com` 和 `example.com.` 也是。
- `network_hosts`：每個主機用 `https://<host>/` 檢查；解析不出來也拒。
- `network_access`：宣告工具執行時才決定連哪台。`network=deny` 拒絕呼叫；白名單無法事前判斷，hook 放行。這類工具每次連線前必須呼叫 `context.runtime_services["network_policy"].check(host, port)`，回理由就拒那條連線。沒開 sandbox 時沒有這服務。

這些宣告加到 sandbox 內建的工具名稱表，那表按名稱管 `web_fetch`、`web_search`。三者都沒宣告的工具不受網路軸管。`@kt.tool` 函式用同名關鍵字參數宣告：`@kt.tool(url_arguments=["url"])`。

其他取決於參數的情形，由 `touches` 對每次呼叫說明：

```python
class ReportTool(BaseTool):
    def touches(self, args, context=None):
        yield "read", args["template"]           # 或 "write"
        yield "url", f"https://{args['site']}/"
        yield "command", ["pandoc", args["template"]]
```

`"command"` 是工具不經 `subprocess_runner` 服務、直接在這台電腦啟動的程式；`"program"` 是在 container 或別台電腦啟動的。經 `subprocess_runner` 啟動的不用說。工具沒說的規則管不到；什麼都沒宣告的工具，設定頁列在 sandbox 開關下面。

### 受限帳號的使用

開了帳號功能的伺服器可以有[受限帳號](authentication.md)，它的生物不能跑指令。來自套件的工具、外掛、觸發器、輸入、輸出或指令對它們略掉，除非類別宣告自己不啟動程式、也不執行傳入的程式：

```python
class LookupTool(BaseTool):
    runs_code = False
```

這種類別只透過 `ToolContext.resolve_path` 存取檔案，並在 `path_arguments` 宣告。子類別要自己宣告。

### 工具在哪裡工作

生物可以[在另一台電腦上工作](work-elsewhere.md)，KT 留在這裡。工具用 `works` 說明這時它在哪裡執行：

| `works` | 意思 |
|---|---|
| `"there"` | 程式碼送過去，在那台電腦上執行。 |
| `"here"` | 跟電腦無關：它去問某個服務，或只處理生物自己的東西。 |
| `"here_with_files"` | 在這裡執行，用的是 `path_arguments` 所列檔案的副本：要讀的先拿過來，要寫的再送回去。 |
| `"off"` | 它處理的就是 KT 所在的電腦，因此不提供。 |

```python
class CountLinesTool(BaseTool):
    works = "there"
    path_arguments = {"path": "read"}
```

沒有說明的工具，這種生物不能用，直到使用者打開**也使用我的套件裡的工具**；打開後它在這裡執行。繼承內建工具的類別要自己寫出這個字。

`"there"` 適合純 Python 的類別：只 import 標準函式庫、內建檔案工具用到的 KT 模組，以及自己套件裡的模組。它拿到的 `ToolContext` 有那台電腦的 `working_dir`、`resolve_path` 和 `path_guard`，沒有 agent 也沒有 session。它在那邊用和這裡一樣的 `options` 建立，所以**裡面的金鑰或密碼也會送到那台電腦**。需要金鑰的工具，寫 `"here"` 或 `"here_with_files"` 比較好。

在這裡執行的工具只拿得到這裡的檔案：給 `context.resolve_path` 那台電腦的路徑，它會丟出 `ValueError`。改寫成 `"here_with_files"` 並宣告參數，工具就會拿到副本。

在這裡執行的工具從 `context.hands` 得知地點；生物在這台電腦上工作時，它是 `None`：

| | |
|---|---|
| `hands.place.label` | 給人看的名稱 |
| `hands.folder` | 那邊的工作資料夾，是文字 |
| `await hands.brought(path)` | 那邊某個檔案在這裡的副本 |
| `await hands.put_given(path)` | 把這裡的檔案送過去，得到它在那邊的路徑 |

這時 `context.working_dir` 是 KT 自己的一個空資料夾，不會是專案。

### 需要 UI renderer 的工具

只在 client 畫得出介面時才有意義的工具（`kt.app` 這類元件 renderer，或套件自己的 renderer id），用 `requires_renderers` 宣告：

```python
class ShowBoardTool(BaseTool):
    requires_renderers = frozenset({"mypkg.board"})
```

沒有任何連著的輸出回報全部 renderer 時模型看不到這工具：原生工具 schema 和提示詞列工具的段落（`## Available Functions`、`## Function Documentation`、`## Tool guidance`、`{{ tools }}`）都不含。client 連上或離開讓可見工具改變時，模型在下一次請求時從最新訊息旁得知。工具一直保持註冊，所以離開時剛送出的呼叫仍會到；那時請回文字內容。

沒介面也有用、只是 `prompt_contribution()` 講怎麼畫的工具，改宣告 `guidance_renderers`：工具一直看得到，列出的 renderer 都沒連時只省掉指引。

### 工具結果裡的媒體

`ImagePart` 讓模型看圖。`FilePart` 帶聲音或影片的 `path`，或把內容放 `data_base64` 加 `mime`，直接給聽得懂看得懂的模型；其他模型收長度、響度和圖：聲音是頻譜圖，影片是擷幾張。`start`、`seconds` 可只選一段。

回傳 `ImagePart` / `FilePart` 的工具可用 `media_policy = MediaPolicy(...)`（`kohakuterrarium.modules.tool.media_policy`）宣告三個獨立開關：

- `persist`（預設 `True`）：內嵌 `data:` 圖和聲音影片內容複製進對話 artifact store，列在「已儲存的 artifacts」。`persist=False` 什麼都不寫、part 原樣傳。
- `pinned`（預設 `True`）：預覽常駐工具區塊下面。`pinned=False` 把預覽收進展開內容。
- `inline_fallback`（預設 `False`）：沒儲存空間或存失敗時留內嵌圖片位元組。否則存失敗變文字佔位。
```python
from kohakuterrarium.modules.tool.media_policy import MediaPolicy


class ScreenshotViewer(BaseTool):
    media_policy = MediaPolicy(persist=True, pinned=False, inline_fallback=True)
```

單一結果用 `ToolResult(metadata={"media_policy": {"persist": True}})` 覆寫類別預設、只改點名的鍵。內建 `read` 用上面策略回驗證過的圖片位元組快照。可以時 executor 存成對話 artifact，否則保持內嵌。刪或改來源檔不改變之前的工具結果。預覽仍收起。

想讓人看檔案現在內容的工具可以回 `file://` URL（`Path(...).resolve().as_uri()`）。供應商送出時重讀，網頁透過 `GET /api/files/raw?path=…` 提供；檔案在不在、內容是什麼由工具負責。

測試：

```python
from kohakuterrarium import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.testing.llm import ScriptedLLM

llm = ScriptedLLM(["[/my_tool]@@target=x\n[my_tool/]", "Done."])
config = AgentConfig(name="test", tool_format="bracket")
agent = await Agent.build(config, llm=llm, tools=[MyTool()], io="headless")
await agent.start()
result = await agent.run("do it")
await agent.stop()
assert result.text == "Done."
assert "Did the thing to x" in llm.last_user_message
```

## 輸入

要寫的（`kohakuterrarium.modules.input.base`）：

- `async start()` / `async stop()`
- `async get_input() -> TriggerEvent | None`

回 `None` 表示現在沒輸入，agent 會再問。之後不會再有時先設 `self.exit_requested = True` 再回：agent 做完手上事就停。

```python
# inputs/line_file.py
import asyncio
import aiofiles
from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.modules.input.base import BaseInputModule


class LineFileInput(BaseInputModule):
    def __init__(self, path: str):
        super().__init__()
        self.path = path
        self._lines: asyncio.Queue[str] = asyncio.Queue()
        self._task: asyncio.Task | None = None

    async def start(self) -> None:
        self._task = asyncio.create_task(self._read())

    async def _read(self) -> None:
        async with aiofiles.open(self.path) as f:
            async for line in f:
                await self._lines.put(line.strip())
        await self._lines.put(None)  # sentinel

    async def get_input(self) -> TriggerEvent | None:
        line = await self._lines.get()
        if line is None:
            self.exit_requested = True
            return None
        return create_user_input_event(line, source="line_file")

    async def stop(self) -> None:
        if self._task:
            self._task.cancel()
```

Config：

```yaml
input:
  type: custom
  module: ./inputs/line_file.py
  class: LineFileInput
  options:
    path: ./tasks.txt
```

## 輸出

要寫的（`kohakuterrarium.modules.output.base`）：

- `async start()`、`async stop()`
- `async write(content: str)`：一則完整文字
- `async write_stream(chunk: str)`：正在寫的文字，一次一小段
- `async flush()`
- `async on_processing_start()`、`async on_processing_end()`
- `def on_activity(activity_type: str, detail: str)`：工具 / sub-agent 事件
- 選填：`async on_user_input(text)`、`async on_resume(events)`
- 類別屬性 `supports_interactive`：有人能在這輸出上回答（審批、`ask`）時設 `True`；問題等回答期間時間限制暫停。`False` 表示沒人能回答

```python
# outputs/discord.py
import httpx
from kohakuterrarium.modules.output.base import BaseOutputModule


class DiscordWebhookOutput(BaseOutputModule):
    def __init__(self, webhook_url: str):
        super().__init__()
        self.webhook_url = webhook_url
        self._buf: list[str] = []

    async def start(self) -> None:
        self._client = httpx.AsyncClient()

    async def stop(self) -> None:
        await self._client.aclose()

    async def write(self, content: str) -> None:
        await self._client.post(self.webhook_url, json={"content": content})

    async def write_stream(self, chunk: str) -> None:
        self._buf.append(chunk)

    async def flush(self) -> None:
        if self._buf:
            await self.write("".join(self._buf))
            self._buf.clear()

    async def on_processing_start(self) -> None: ...
    async def on_processing_end(self) -> None:
        await self.flush()

    def on_activity(self, activity_type: str, detail: str) -> None:
        pass
```

Config：

```yaml
output:
  type: custom
  module: ./outputs/discord.py
  class: DiscordWebhookOutput
  options:
    webhook_url: "${DISCORD_WEBHOOK}"
```

也能當另一條具名輸出：主輸出還是 stdout，工具指定送這裡：

```yaml
output:
  type: stdout
  named_outputs:
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordWebhookOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

## 觸發器

要寫的（`kohakuterrarium.modules.trigger.base`）：

- `async wait_for_trigger() -> TriggerEvent | None`
- 選填：`async _on_start()`、`async _on_stop()`
- 選填類別屬性：`resumable`、`universal`
- `resumable` 的話：`to_resume_dict()` / `from_resume_dict()`

最簡單的計時器：

```python
# triggers/timer.py
import asyncio
from kohakuterrarium.modules.trigger.base import BaseTrigger
from kohakuterrarium.core.events import TriggerEvent


class TimerTrigger(BaseTrigger):
    resumable = True

    def __init__(self, interval: float, prompt: str | None = None):
        super().__init__(prompt=prompt)
        self.interval = interval

    async def wait_for_trigger(self) -> TriggerEvent | None:
        await asyncio.sleep(self.interval)
        return self._create_event("timer", f"Timer fired after {self.interval}s")

    def to_resume_dict(self) -> dict:
        return {"interval": self.interval, "prompt": self.prompt}
```

Config：

```yaml
triggers:
  - type: custom
    module: ./triggers/timer.py
    class: TimerTrigger
    options: { interval: 60 }
    prompt: "Check the dashboard."
```

每個註冊的觸發器透過 `bind_host(creature_id, agent_name, agent)` 知道宿主。觸發器管理員加入它時（設定、執行中、setup 工具、恢復）呼叫，宿主身分改時再呼叫。預設實作存 `self.host_creature_id`、`self.host_agent_name` 和 agent 弱參照，用 `self.host_agent` 讀（agent 沒了是 `None`）。Terrarium 托管時 `host_creature_id` 是引擎生物 id；單獨 agent 是設定名稱；同設定的兩隻有不同 id。游標等各生物專屬鍵用它。覆寫時呼叫 `super().bind_host(...)`。

`universal: True` 表示 agent 能自己裝這種觸發器。在類別寫好 `setup_tool_name`、`setup_description`、`setup_param_schema`（`setup_full_doc` 可省），再在生物 `tools:` 加 `type: trigger` 和 `name: <setup_tool_name>`。生物就多一個同名工具，呼叫它在背景裝上觸發器。

## 聊天應用程式

聊天應用程式讓人從 KT 外面跟生物講話：Discord、Telegram 或公司自己的聊天軟體。目前能這樣聯絡的是 [Gems](gems.md)。你的類別只負責講那個應用程式的協定，其他由 KT 處理：聽誰的、把相隔很近的訊息合併、什麼內容發哪裡，以及斷線或 KT 重啟時不丟不重送。

```yaml
# kohaku.yaml
chat_apps:
  - name: my-chat
    title: My Chat
    module: my_pack.chat
    class: MyChat
```

```python
# my_pack/chat.py
import time

import httpx

from kohakuterrarium.modules.chat_app import (
    ChatAccount, ChatApp, ChatMessage, ChatRefused, Connected,
)

class MyChat(ChatApp):
    text_limit = 4000
    steps = ("Open Settings > Bots and make a bot.", "Copy its token.")

    def __init__(self, token):
        super().__init__(token)
        self._http = httpx.AsyncClient(
            base_url="https://chat.example.com/api",
            headers={"Authorization": f"Bearer {token}"},
            timeout=60,
        )

    async def check(self):
        answer = await self._http.get("/me")
        if answer.status_code == 401:
            raise ChatRefused("The token is wrong.", "Copy it again.")
        me = answer.json()
        return ChatAccount(id=me["id"], name=me["name"], owner_id=me["owner"])

    async def receive(self):
        yield Connected()
        while True:  # the server answers when there is something new
            for row in (await self._http.get("/new")).json():
                yield self._message(row)

    async def send(self, place, message, key):
        body = {"room": place, "text": message.text, "once": key}
        answer = await self._http.post("/messages", json=body)
        answer.raise_for_status()
        return answer.json()["id"]

    async def history(self, place, after):
        answer = await self._http.get("/messages", params={"room": place, "after": after})
        return [self._message(row) for row in answer.json()]

    async def close(self):
        await self._http.aclose()

    def _message(self, row):
        return ChatMessage(
            id=row["id"], place=row["room"], author_id=row["from"], author=row["name"],
            text=row["text"], at=row.get("at", time.time()),
            own=row["from_me"], automatic=row["is_bot"], to_bot=row["to_me"],
        )
```

`steps` 是頁面給還沒有機器人的人看的步驟，一項一句，可用 Markdown 寫連結粗體。`steps_i18n` 按語言（例如 `zh-TW`）放同樣句子；沒有使用者語言時頁面顯示 `steps`。

`ChatRefused` 也能講使用者的語言：`key` 指 `errors_i18n` 的句子（先語言再 key），`{名稱}` 換 `values` 的值；沒那語言或 key 時顯示英文那句。

```python
class MyChat(ChatApp):
    errors_i18n = {"zh-TW": {"token": "不認得這個 token。[在這裡]({page})再複製一次。"}}

    async def check(self):
        page = "https://chat.example.com/bots"
        raise ChatRefused("The token is wrong.", "Copy it again.", key="token", values={"page": page})
```

- `receive()` 建連線並產出訊息。每次新連線後先產 `Connected()`，KT 用 `history()` 讀回錯過的。也能產 `Typing(place, author_id)` 讓 KT 等還在打字的人；地點換 id 時產 `Moved(place, to)`。
- `send()` 回訊息 id。要使用者處理時丟 `ChatRefused(message, fix)`；應用永遠不收這則丟 `MessageRefused(message)`；暫時什麼都不收丟 `NotNow(message, again_in=...)`；沒給時間時，那地點下次有訊息進來、或你產出 `Reachable(place)` 時 KT 再試。等著的內容會留著，重啟後也在：頁面顯示還有多少和你給的 `message`（`key` 用法同上），生物也會被告知，等著的短文字會合成一則送出。其他錯誤表示訊息可能已送到：KT 先用 `history()` 找再決定重送。同一則的 `key` 不變。
- `history()` 可不寫。那不確定送到沒的會再送一次；也沒 `confirms` 的話使用者會看到 KT 關著時寫的話遺失。
- `confirms = True` 給在機器人確認前一直保留訊息的應用：KT 存好上一事件才向 `receive()` 要下一個，所以在 `yield` 之後繼續執行時確認。
- 應用不告訴機器人屬於誰時 `owner_id` 留空。第一個把 KT 顯示代碼傳給機器人的就是擁有者。`pair_url` 是能做到這事的連結，裡面寫 `{code}`；連結要應用產生時寫 `pair_link(code)`。
- 幾部分組成的 token：`token_parts = ("App ID", "Secret")`。KT 一個個問再用 `:` 連起來給你。
- `ids_differ = True` 給同一人在每個群組編號不同的應用。擁有者在群組把 KT 短代碼寫給機器人就連上那群組。
- `message.last`、`message.last_at` 是那裡會被聽的人最後一則訊息和時間，給只在一段時間內收回覆的應用。有些應用之後還收一則：`message.interim` 表示真回答還沒來，`message.if_last` 是 KT 裡還有東西在等時要加在文字下的話。
- `message.speaker` 有值時內容是使用者在 KT 寫的話。應用顯示不了設 `shows_user = False`。
- `private_place(owner_id)` 開只有擁有者的聊天，給機器人能先開口的應用。機器人連上時 KT 在那打招呼。
- 可選：`describe(place)`（名稱；只有擁有者讀得到時 `alone=True`）、`fetch(file)`、`portrait()`（機器人頭像，讓生物看到自己在那的樣子）、`typing(place)`、`file_limit`、`files_limit`、`upload_limit`、`caption_limit`（帶檔訊息文字最長）。
- token 存 KT 金鑰庫。別寫進 log 或檔案。

### 表情、貼圖和反應

把表情、貼圖或選的 GIF 名稱寫進 `text`，本體放 `symbols`。KT 用 `picture(symbol)` 每張讀一次、縮小，對話裡還沒有才給生物看；沒圖（`ref=None`）時只有名稱也行。

```python
from kohakuterrarium.modules.chat_app import ChatSymbol, replace_tokens

wave = ChatSymbol(":wave:", key="emoji/7", ref={"url": "https://chat.example.com/e/7"})
ChatMessage(
    id="8", place="garden", author_id="u1", author="Eve",
    text="hi :wave:", at=time.time(), symbols=(wave,),
)
```

- `picture(symbol)` 只從該應用自己的伺服器讀。沒寫 KT 呼叫 `fetch()`。`explain(symbol)` 用文字說畫什麼，給看不了圖的模型。
- `symbols(place, seen)` 回機器人在那能寫的符號；還不知道回 `None`。生物拿到它們的名字。在 `send()` 把名字換成應用代碼：`replace_tokens(text, {":wave:": "<wave:7>"})` 不動程式碼區塊和連結。符號變時產 `SymbolsChanged()`。
- `react(place, message, emoji)` 在訊息加表情或符號名。有人這樣時產 `Reacted(place, message, author_id, text)`，生物和下一則一起讀。

### 你的應用程式能做什麼

生物從你的應用收第一則訊息時讀到一行短字說那裡能做什麼；使用者一直在那時之後不再說。這行來自類別宣告：

```python
from kohakuterrarium.modules.chat_app import FILES, REACT, REPLY, ChatAction

class MyChat(ChatApp):
    can = frozenset({FILES, REACT, REPLY})
    actions = (
        ChatAction(
            "poll",
            "to let them choose",
            {"question": "one sentence", "options": "a list of texts"},
        ),
    )

    async def act(self, place, name, arguments):
        await self._http.post("/polls", json={"room": place, **arguments})
        return "The poll is there."
```

- `can` 放各應用用同一名稱的能力：`FILES`（沒它只寫檔名）、`REACT` 對 `react()`、`REPLY` 是回某則：`send()` 裡那則 id 是 `message.reply_to`。那則已不在時照樣送文字。
- `STREAM` 給能邊寫邊顯示的應用：KT 約每半秒用目前文字呼叫 `write(place, message, draft)`。回它的 id，下次呼叫當 `draft`；那地點做不到回 `""`。每次文字都以上次開頭。帶 `message.draft` 的 `send()` 表示回答完成；中斷時 KT 也呼叫。
- `actions` 是你應用自己的動作。第二段用半句說何時用；參數等生物查閱動作時才讀。`optional` 列可省的參數。KT 先查名稱和參數再呼叫 `act()`，生物讀它回的值。

測試時用 `kohakuterrarium.testing.chat_app`：`FakeChatApp` 是一整個在記憶體裡的聊天應用程式，`FakeChat` 是裡面的人和地方。

## 語音服務

把使用者講的話轉成文字的服務、把文字唸出來的服務，或兩者都行。麥克風、設定裡的選單、要一起送的名字、切開太長的錄音、朗讀的排隊，都由 KT 處理；你的類別只要負責呼叫它的服務。使用者看到的樣子：[語音](voice.md)。

```yaml
# kohaku.yaml
voice_services:
  - name: my-voice
    title: My Voice
    module: my_pack.voice
    class: MyVoice
```

```python
# my_pack/voice.py
import httpx

from kohakuterrarium.llm.voice.service import VoiceError, VoiceModel, VoiceService


class MyVoice(VoiceService):
    longest_s = 60.0

    def models(self, caller):
        return [VoiceModel("fast", "My fast model", ready=bool(my_key()), note="needs a key")]

    async def hear(self, heard):
        async with httpx.AsyncClient(timeout=60) as client:
            answer = await client.post(
                "https://voice.example.com/hear",
                headers={"Authorization": f"Bearer {my_key()}"},
                params={"model": heard.model, "language": heard.language},
                files={"file": heard.sound.data},
                data={"words": "\n".join(heard.words)},
            )
        if answer.status_code == 401:
            raise VoiceError("My Voice does not accept the key.", "bad_key")
        return answer.json()["text"]

    def voices(self, caller):
        return [VoiceModel("calm", "Calm", language="en")]

    async def say(self, text, voice, language, caller):
        ...  # the bytes of a WAV, MP3, Ogg or FLAC file
```

| `heard` 的欄位 | 是什麼 |
|---|---|
| `sound.data` | 錄音的 WAV 檔：16 kHz、單聲道、16 bit。`sound.samples` 是裡面的數值，`sound.seconds` 是長度。 |
| `model` | 選中的模型的 `id`。 |
| `words` | 可能會講到的名字，最可能的排前面，最多 200 個。服務收什麼格式就照那個格式給：名字寫得對不對就看它。 |
| `language` | 講的語言，例如 `zh-TW`；空字串表示要服務自己判斷。每種語言裡都可能夾英文。 |
| `caller` | 這是誰的 KT，給每個帳號各用自己金鑰的服務使用：`caller.user_id`。 |

- 超過 `longest_s` 的錄音會切成幾段送來，切在沒人講話的地方。
- 使用者自己能解決的問題，用 `VoiceError(文字, 代碼)` 拋出來：`no_key`、`bad_key`、`too_many`、`too_long`、`unreachable`。錄音會留著，可以再試一次。
- 服務轉出什麼就照樣傳回：中英文之間的空格、照頁面轉繁體或簡體，KT 會處理。
- `models` 和 `voices` 在執行緒裡跑，可以讀檔案，但不要在裡面發送請求。

## sub-agent

sub-agent 用 `SubAgentConfig` 描述，很少要自己繼承 `SubAgent`。通常寫一個 Python 模組放一個設定物件：

```python
# subagents/specialist.py
from kohakuterrarium.modules.subagent.config import SubAgentConfig

SPECIALIST_CONFIG = SubAgentConfig(
    name="specialist",
    description="Does niche analysis.",
    system_prompt="You analyze X. Return a short summary.",
    tools=["read", "grep"],
    can_modify=False,
    model="subagent-default",
    default_plugins=["auto-compact"],
    plugins=[
        {
            "name": "budget",
            "options": {
                "turn_budget": [40, 60],
                "tool_call_budget": [75, 100],
            },
        },
    ],
)
```

Config：

```yaml
subagents:
  - name: specialist
    type: custom
    module: ./subagents/specialist.py
    config: SPECIALIST_CONFIG
```

很多 sub-agent 連 Python 模組都不用。不寫 `module`、`config`，同樣設定直接寫 YAML：

```yaml
subagents:
  - name: specialist
    type: custom
    description: Does niche analysis.
    system_prompt: "You analyze X. Return a short summary."
    tools: [read, grep]
    model: subagent-default
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

要把工作交給別的框架或你自己寫的 agent 時，寫一個執行它的工具，或把它加成[外部生物](external-creatures.md)。見 [sub-agent](../concepts/modules/sub-agent.md)。

## 打包自訂模組

放進一個套件：

```
my-pack/
  kohaku.yaml
  my_pack/
    __init__.py
    tools/my_tool.py
    plugins/my_plugin.py
  creatures/
    my-agent/
      config.yaml
```

`kohaku.yaml`：

```yaml
name: my-pack
version: "0.1.0"
creatures: [{ name: my-agent }]
tools:
  - name: my_tool
    module: my_pack.tools.my_tool
    class: MyTool
python_dependencies:
  - httpx>=0.27
```

其他設定就能用 `type: package` 用它，KT 從 `my_pack.tools.my_tool:MyTool` 載類別。

見[套件](packages.md)。

## 測試自訂模組

建一隻真的 agent、模型換成腳本、把你的模組交給它，就像上面[工具的測試](#工具)。`Agent.build` 收 `tools=[...]`、`plugins=[...]`、`subagents=[...]`、`outputs={"name": ...}`、`input_module=`；觸發器單獨測，用 `await trigger.wait_for_trigger()`。

[測試用的工具](../reference/python.md#testing)裡有照腳本回答的模型、記下輸出和事件的記錄器、用手撥的時鐘、記憶體裡的聊天應用程式，還有照腳本行動的外部 agent。

## 讓別人也有機會跑

同一個 process 的生物共用一個 event loop。耗時工作放在 `await` 後面；會卡住的函式丟進 thread：

```python
async def _execute(self, args, **kwargs):
    found = await asyncio.to_thread(self.index.search, args["query"])
    return ToolResult(output=found)
```

模組或外掛拖累別人時 KT 照常繼續，並指出是誰、哪個套件：

| 程式做了什麼 | 會怎樣 |
|---|---|
| 一直跑或睡、沒 `await` | 一分鐘內超過 3 秒時對話會說是誰讓大家等。60 秒後那次呼叫被[結束](serving.md#伺服器停止回應時)；停在同一呼叫的是 10 分鐘後。 |
| 輸入每次馬上回 | 會問得慢一點，下個事件也等前一個做完。log 指出它。 |
| 輸出丟錯 | 對話說一次；其他輸出照樣收到全部。 |
| `pre_llm_call` 每次請求加同一段文字 | 對話說一次。模型該一直有的文字用 [`get_prompt_content`](plugins.md#給提示詞加東西)。 |

## 疑難排解

- **找不到模組。** `module:` 路徑從生物資料夾算。不確定就寫絕對路徑。
- **模型看不到工具。** 跑 `kt info path/to/creature`。多半是 `class:` 名稱和檔案裡類別對不上。（寫 `class` 不是 `class_name`；只有外掛兩種都收。）
- **觸發器恢復後不見。** 類別設 `resumable = True` 並實作 `to_resume_dict()`。

## 延伸閱讀

- [外掛](plugins.md)：在模組*之間*加行為。
- [套件](packages.md)：把模組打包給別的生物或別人用。
- [Python API](../reference/python.md)：`BaseTool`、`BaseInputModule`、`BaseOutputModule`、`BaseTrigger`、`SubAgentConfig`。
- [概念 / 模組](../concepts/modules/README.md)：每個模組一頁。
