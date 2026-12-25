---
title: 自訂模組
summary: 自己寫輸入、觸發器、工具、輸出和 sub-agent，並在生物的設定裡使用它們。
tags:
  - guides
  - extending
  - module
---

# 自訂模組

這一頁給想自己寫工具、輸入、輸出、觸發器或 sub-agent 的人。

這五種東西都是照著一個 Python 介面寫的類別。寫好之後在設定裡指到它，KT 就會使用，不必改 KT 的原始碼。

先讀概念：[模組](../concepts/modules/README.md)，以及 `../concepts/modules/` 底下每種模組各自的一頁。

<a id="自訂模組長什麼樣"></a>

## 長什麼樣子

一個模組就是一個 Python 檔案，放在哪裡都可以，通常在生物的資料夾或套件裡。設定裡用 `module: ./path/to/file.py` 加 `class: YourClass` 指到它。（每一種都寫 `class`。外掛另外也接受舊的寫法 `class_name`，見[外掛](plugins.md)。）

五種模組的接法都一樣，差別只在要實作哪些方法。

## 工具

要寫的東西（`kohakuterrarium.modules.tool.base`）：

- 繼承 `BaseTool`
- 實作 `tool_name`、`description` 與 `_execute(args, **kwargs) -> ToolResult`
- 在 `parameters` 用 JSON schema 向模型說明參數 (或由 `get_parameters_schema()` 回傳)
- 需要 `context=ToolContext` 時設 `needs_context = True`
- 要跑好幾分鐘的工作設 `execution_mode = ExecutionMode.BACKGROUND`；沒有設定時，輪次會等結果
- 選用：以 `prompt_contribution()` 提供簡短的提示詞提示
- 選用：工具的呼叫必須與同一次回答裡其他不安全的工具保持順序時，標記 `is_concurrency_safe = False`
- 選用：以 `media_policy = MediaPolicy(...)` 說明結果裡的圖片、影片、音訊如何存放與顯示
- 選用：覆寫 `get_full_documentation()`（由 `info` 框架指令載入）
- 如果呼叫只讀取、與使用者或隊伍對話、或只記 agent 自己的筆記，設 `changes_nothing = True`；審批（開了 `skip_unchanging` 的 `permgate`）便不會詢問它。工具只有一部分呼叫如此時，覆寫 `only_reads(args)`，對那些呼叫回傳 `True`。`@kt.tool` 的函式寫成 `@kt.tool(changes_nothing=True)`，或給一個以參數為輸入的函式
- 選用：參數只有模型看得懂時，覆寫 `explained(args, context)`，呼叫前的詢問會顯示它的回傳值（`browser_act` 會在 ref 後面加上控制項的名稱）。工作與工作資料夾無關時，設 `runs_in_folder = False`
- 選用：幾個工具屬於同一組時，為它們設定 `allowed_as = "myfamily_*"`；使用者對其中一個選了「這段對話都允許」，就等於允許符合這個樣式的每個工具（瀏覽器工具都是 `browser_*`）
- 設 `shows_draft = True` 並實作 `draft(arguments)`，client 便能在模型還在寫呼叫時顯示已寫出的內容（例如 `canvas`）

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

`class` 也可以寫上面有 `@kohakuterrarium.tool` 的函式（適合沒有選項的工具），或模組裡已經做好的物件，例如 `MY_TOOL = MyTool(limit=3)`。每隻生物會得到自己的一份。外掛、觸發器、輸入、輸出和指令也一樣，寫在這裡或 `kohaku.yaml` 都行。見 [`@kt.tool`](../reference/python.md#kttool--functiontool)。

工具執行模式（以 `BaseTool.execution_mode` 設定）：

- **direct** (預設)：在同一輪 await，結果變成 `tool_complete` 事件。
- **background**：送出後回傳 job id，結果晚點再到。
- **stateful**：做一段、給一段結果，可以跨好幾輪。

並行是另一個設定：工具會不安全地改動共用狀態時（破壞性的 shell 指令、寫入同一個資源等），設 `is_concurrency_safe = False`。executor 會按回答裡的順序執行這類工具的直接呼叫；轉到背景的不會擋住其他呼叫。

還有一種工具由供應商自己執行。要做這種工具，設 `is_provider_native = True` 與 `provider_support = frozenset({...})`；executor 會略過它，由供應商在連線的另一端處理。

### 檔案路徑參數

會讀寫檔案的工具，在 `path_arguments` 裡指明那些參數，把每個參數對應到 `"read"` 或 `"write"`：

```python
class UploadTool(BaseTool):
    path_arguments = {"media": "read", "save_to": "write"}
```

內建的 `sandbox` 外掛會在工具執行前，對每個宣告的參數套用 `fs_read` / `fs_write` / `fs_deny` 策略。值可以是一個路徑或路徑清單；相對路徑以 agent 的工作資料夾解析，與 `ToolContext.resolve_path` 相同。沒有宣告時沙盒看不到路徑，所以會碰檔案的套件工具都應該宣告。外掛會在 `pre_tool_execute` 的 `tool` 關鍵字參數收到工具實例。

### 宣告網路使用

會連網的工具要宣告連網方式，`sandbox` 外掛的 `network` /
`network_allowlist` 政策才會套用到它（與宣告檔案路徑的
`path_arguments` 同一種做法）：

```python
class MirrorTool(BaseTool):
    url_arguments = ("source",)          # 存放要抓取 URL 的參數
    network_hosts = ("api.example.com",)  # 不論參數為何都會連的主機
    network_access = False                # True：目的主機由別處決定
```

- `url_arguments`：值可以是一個 URL 或 URL 列表。值會先去掉前後的空白與
  控制字元；不以 `http://` 或 `https://`（不分大小寫）開頭的值以
  `https://` 檢查。每個主機都要通過白名單，`network=deny` 時拒絕呼叫。
  設有白名單時，無法解析出主機的值（例如 `http://[::1`，或路徑前出現
  反斜線）也會拒絕呼叫；沒有白名單時 sandbox 不驗證 URL。主機比對不分
  大小寫，其餘按原樣：
  `münchen.de` 與 `xn--mnchen-3ya.de` 是不同條目，`example.com` 與
  `example.com.` 也是。
- `network_hosts`：每個主機以 `https://<host>/` 檢查；無法解析的主機同樣
  拒絕。
- `network_access`：宣告工具在執行時才決定要連的主機。`network=deny` 時
  拒絕呼叫；白名單無法在呼叫前判斷，hook 會放行。這類工具必須在每次連線
  前呼叫 `context.runtime_services["network_policy"].check(host, port)`，
  回傳理由時拒絕該連線。沒有啟用 sandbox 時該服務不存在。

這些宣告會加到 sandbox 內建的工具名稱表上，該表依名稱管制 `web_fetch`
與 `web_search`。其他三者都沒宣告的工具不受網路軸管制。`@kt.tool`
函式以同名關鍵字參數宣告：
`@kt.tool(url_arguments=["url"])`。

其他取決於參數的情形，由 `touches` 對每次呼叫說明：

```python
class ReportTool(BaseTool):
    def touches(self, args, context=None):
        yield "read", args["template"]           # 或 "write"
        yield "url", f"https://{args['site']}/"
        yield "command", ["pandoc", args["template"]]
```

`"command"` 是工具不經 `subprocess_runner` 服務、直接在這台電腦上啟動的程式；`"program"` 是在 container 裡或另一台電腦上啟動的程式。經由 `subprocess_runner` 啟動的不用說明。工具沒說的，沒有規則管得到；什麼都沒宣告的工具，設定頁會列在 sandbox 的開關下方。

### 受限帳戶的使用

啟用帳號的伺服器可以有[受限帳號](authentication.md)，其生物不能執行指令。來自套件的工具、
外掛、觸發器、輸入、輸出或指令對它們會被略去，除非其類別宣告自己不啟動程式，也不執行傳入的程式碼：

```python
class LookupTool(BaseTool):
    runs_code = False
```

這樣的類別只透過 `ToolContext.resolve_path` 存取檔案，並在 `path_arguments` 中宣告。子類別需要自己宣告。

### 需要 UI 渲染器的工具

只有在 client 能畫出它的介面時才有意義的工具（`kt.app` 這類元件渲染器，或套件自己的 renderer id），用 `requires_renderers` 宣告：

```python
class ShowBoardTool(BaseTool):
    requires_renderers = frozenset({"mypkg.board"})
```

沒有任何連著的輸出回報全部列出的 renderer 時，模型看不到這個工具：原生工具 schema 與提示詞裡所有列出工具的區段（`## Available Functions`、`## Function Documentation`、`## Tool guidance`、`{{ tools }}`）都不含它。client 連上或離開而使可見的工具改變時，系統提示詞會重建；一輪進行中時等到下一次 LLM 請求才重建。工具一直保持註冊，所以恰好在離開時送出的呼叫仍會到達它；那時請回傳文字內容。

沒有介面也有用、只是 `prompt_contribution()` 講的是怎麼畫的工具，改為宣告 `guidance_renderers`：工具一直可見，列出的 renderer 一個都沒有連著時，只省去這段指引。

### 工具結果裡的媒體

`ImagePart` 讓模型看到圖片。`FilePart` 帶著聲音或影片的 `path`，或把內容放在 `data_base64` 並寫上 `mime`，就會直接給聽得懂、看得懂的模型；其他模型收到長度、響度和圖片：聲音是頻譜圖，影片是從中擷取的幾張。`start` 與 `seconds` 可以只選一段。

回傳 `ImagePart` / `FilePart` 媒體的工具，可用
`media_policy = MediaPolicy(...)` (`kohakuterrarium.modules.tool.media_policy`)
宣告三個獨立開關：

- `persist` (預設 `True`)：內嵌的 `data:` 圖片，以及聲音和影片的內容會複製進對話的 artifact
  store，並列在「已儲存的 artifacts」裡。`persist=False` 則什麼都不寫，part 原樣傳遞。
- `pinned` (預設 `True`)：預覽常駐在工具區塊下方。`pinned=False` 則把預覽摺進
  區塊的展開內容裡。
- `inline_fallback` (預設 `False`)：沒有儲存空間或儲存失敗時，保留內嵌的圖片位元組。否則儲存失敗會變成文字佔位。

```python
from kohakuterrarium.modules.tool.media_policy import MediaPolicy


class ScreenshotViewer(BaseTool):
    media_policy = MediaPolicy(persist=True, pinned=False, inline_fallback=True)
```

單一結果可透過 `ToolResult(metadata={"media_policy": {"persist": True}})`
覆寫類別預設值，只改它點名的鍵。內建的 `read` 工具以上面的策略回傳已驗證的圖片位元組快照。
可以時 executor 會把它存成對話的 artifact，否則保持內嵌。刪除或覆寫來源檔案不會改變先前的工具結果。
預覽仍會收起。

想讓人看到檔案目前內容的工具，可以回傳 `file://` URL（`Path(...).resolve().as_uri()`）。供應商在送出時重新讀取，
網頁介面則透過 `GET /api/files/raw?path=…` 提供；檔案是否存在、內容是什麼，由工具負責。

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

要寫的東西（`kohakuterrarium.modules.input.base`）：

- `async start()` / `async stop()`
- `async get_input() -> TriggerEvent | None`

回傳 `None` 表示目前沒有輸入，agent 會再問一次。之後不會再有輸入時，先設定
`self.exit_requested = True` 再回傳：agent 會做完手上的事並停止。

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

要寫的東西（`kohakuterrarium.modules.output.base`）：

- `async start()`、`async stop()`
- `async write(content: str)`：一則完整的文字
- `async write_stream(chunk: str)`：正在寫的文字，一次一小段
- `async flush()`
- `async on_processing_start()`、`async on_processing_end()`
- `def on_activity(activity_type: str, detail: str)`：工具/sub-agent 事件
- 選用：`async on_user_input(text)`、`async on_resume(events)`
- 類別屬性 `supports_interactive`：有人能在這個輸出上回答問題（審批、`ask`）時設為
  `True`；問題等待回答期間，時間限制暫停計時。`False` 表示沒有人能回答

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

也可以當成另外一條有名字的輸出：主要的輸出還是 stdout，工具可以指定送到這裡：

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

要寫的東西（`kohakuterrarium.modules.trigger.base`）：

- `async wait_for_trigger() -> TriggerEvent | None`
- 選用：`async _on_start()`、`async _on_stop()`
- 選用類別屬性：`resumable`、`universal`
- 若 `resumable`：`to_resume_dict()` / `from_resume_dict()`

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

每個註冊的觸發器都透過 `bind_host(creature_id, agent_name, agent)` 得知它的宿主。觸發器管理員在加入觸發器時（來自設定、執行期、setup 工具或恢復）呼叫它，宿主身分改變時再呼叫一次。預設實作會存下 `self.host_creature_id`、`self.host_agent_name` 與對 agent 的弱參照，可由 `self.host_agent` 讀取（agent 消失後為 `None`）。由 Terrarium 托管時，`host_creature_id` 是引擎的生物 id；單獨的 agent 則是它的設定名稱；由同一份設定建立的兩隻生物有不同的 id。游標等各生物專屬的鍵請用它。覆寫時應呼叫 `super().bind_host(...)`。

`universal: True` 表示 agent 可以自己裝這種觸發器。在類別上寫好 `setup_tool_name`、`setup_description`、`setup_param_schema`（`setup_full_doc` 可以不寫），再在生物設定的 `tools:` 加上 `type: trigger` 和 `name: <setup_tool_name>`。生物就會多一個叫這個名字的工具，呼叫它就會在背景裝上觸發器。

## 聊天應用

聊天應用讓人從 KT 之外和生物說話：Discord、Telegram 或公司自己的聊天軟體。
目前可以這樣聯絡的是 [Gems](gems.md)。你的類別只負責說該應用的協定，其餘由 KT 處理：聽誰的話、
把相隔很近的訊息合併、什麼內容發到哪裡，以及斷線或 KT 重啟時不遺失、不重複傳送。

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

`steps` 是頁面給還沒有機器人的人看的步驟，一項一句，可以用 Markdown 寫連結和粗體。`steps_i18n` 依語言（例如 `zh-TW`）放同樣的句子；沒有使用者的語言時，頁面顯示 `steps`。

`ChatRefused` 也可以用使用者的語言說話：`key` 指到 `errors_i18n` 裡的句子（先依語言，再依 key），`{名稱}` 換成 `values` 裡的值；沒有那個語言或 key 時，頁面顯示英文的那一句。

```python
class MyChat(ChatApp):
    errors_i18n = {"zh-TW": {"token": "不認得這個 token。[在這裡]({page})再複製一次。"}}

    async def check(self):
        page = "https://chat.example.com/bots"
        raise ChatRefused("The token is wrong.", "Copy it again.", key="token", values={"page": page})
```

- `receive()` 建立連線並產出訊息。每次新連線後先產出 `Connected()`，KT 會用 `history()`
  讀回錯過的訊息。也可以產出 `Typing(place, author_id)`，讓 KT 等還在輸入的人；地點換了
  id 時產出 `Moved(place, to)`。
- `send()` 回傳訊息的 id。需要使用者處理時拋出 `ChatRefused(message, fix)`；應用永遠不收這一則
  訊息時拋出 `MessageRefused(message)`；應用暫時不收訊息時拋出 `NotNow(again_in=...)`，不給
  時間的話，那個地點下次有訊息時 KT 再試。其他錯誤都表示訊息可能已經送達：KT 會先用
  `history()` 尋找，再決定是否重送。同一則訊息的 `key` 不變。
- `history()` 可以不寫。這樣的話，不確定是否送達的訊息會再送一次；如果也沒有 `confirms`，使用者會看到
  KT 關著時寫的話會遺失。
- `confirms = True` 用於機器人確認之前會一直保留訊息的應用：KT 存好上一個事件之後，才向
  `receive()` 要下一個，所以請在 `yield` 之後繼續執行時確認。
- 應用不告訴機器人屬於誰時，`owner_id` 留空。第一個把 KT 顯示的代碼傳給機器人的人就是
  擁有者。`pair_url` 是能做到這件事的連結，裡面寫 `{code}`；連結要由應用產生時，就寫
  `pair_link(code)`。
- 由幾個部分組成的 token：`token_parts = ("App ID", "Secret")`。KT 會一個一個問，再用 `:` 連起來
  交給你。
- `ids_differ = True` 用在同一個人在每個群組裡編號都不同的應用。擁有者在群組裡把 KT 的短代碼寫給
  機器人，就連上那個群組。
- `message.last` 和 `message.last_at` 是那裡會被聽到的人的最後一則訊息和它的時間，給只在一段時間內
  接受回覆的應用使用。有些應用在那之後還收一則：`message.interim` 表示真正的回答還沒來，
  `message.if_last` 是 KT 裡還有東西在等時，要加在文字下面的話。
- `message.speaker` 有值時，內容是使用者在 KT 裡寫的話。應用無法顯示時設
  `shows_user = False`。
- `private_place(owner_id)` 開啟只有擁有者的聊天，用於機器人可以先開口的應用。機器人連上時
  KT 會在那裡打招呼。
- 可選：`describe(place)`（名稱；只有擁有者讀得到時 `alone=True`）、`fetch(file)`、
  `portrait()`（機器人的頭像，讓生物看得到自己在那裡的樣子）、`typing(place)`、`file_limit`、`files_limit`、`upload_limit`，以及 `caption_limit`
  （帶檔案的訊息裡文字最長多少）。
- token 存在 KT 的金鑰庫裡。不要寫進 log 或檔案。

### 表情、貼圖與反應

把表情、貼圖或選出的 GIF 的名字寫進 `text`，本體放進 `symbols`。KT 用 `picture(symbol)`
把每張圖讀一次、縮小，對話裡還沒有時才給生物看；沒有圖片（`ref=None`）時只有名字也可以。

```python
from kohakuterrarium.modules.chat_app import ChatSymbol, replace_tokens

wave = ChatSymbol(":wave:", key="emoji/7", ref={"url": "https://chat.example.com/e/7"})
ChatMessage(
    id="8", place="garden", author_id="u1", author="Eve",
    text="hi :wave:", at=time.time(), symbols=(wave,),
)
```

- `picture(symbol)` 只從該應用自己的伺服器讀取。沒有寫的話 KT 會呼叫 `fetch()`。
  `explain(symbol)` 用文字說明畫的是什麼，給看不了圖片的模型。
- `symbols(place, seen)` 回傳機器人在那裡能寫的符號；還不知道時回傳 `None`。生物會得到它們的
  名字。在 `send()` 裡把名字換成應用的代碼：`replace_tokens(text, {":wave:": "<wave:7>"})`
  不會動程式碼區塊與連結。符號有變化時產出 `SymbolsChanged()`。
- `react(place, message, emoji)` 在訊息上加一個表情或符號名。有人這樣做時產出
  `Reacted(place, message, author_id, text)`，生物會和下一則訊息一起讀到。

### 你的應用能做什麼

生物從你的應用收到第一則訊息時，會讀到一行短字，說明在那裡能做什麼；使用者一直在那裡時，之後不再
多說。這一行來自類別的宣告：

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

- `can` 放的是每個應用都用同一個名字的能力：`FILES`（沒有它時只寫出檔名）、`REACT` 對應
  `react()`、`REPLY` 是回覆某一則訊息：在 `send()` 裡，那則訊息的 id 是 `message.reply_to`。
  那則訊息已經不在時，請照樣送出文字。
- `STREAM` 給能在回答還在寫時就顯示的應用：KT 大約每半秒用目前的文字呼叫一次
  `write(place, message, draft)`。請回傳它的 id，下一次呼叫時就是 `draft`；那個地點做不到時回傳
  `""`。每一次的文字都以上一次的開頭。帶有 `message.draft` 的 `send()` 表示回答完成；回答中斷時
  KT 也會呼叫它。
- `actions` 是你的應用自己的動作。第二段文字用半句話說什麼時候用；參數等生物查閱這個動作時才會
  讀到。`optional` 列出可以省略的參數。KT 會先檢查名字和參數再呼叫 `act()`，生物會讀到它的
  回傳值。

`kohakuterrarium.testing.chat_app` 提供一個記憶體中的聊天應用，供測試使用。

## sub-agent

sub-agent 由 `SubAgentConfig` 描述，很少需要自己繼承 `SubAgent`。通常是寫一個 Python 模組，裡面放一個設定物件：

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

很多 sub-agent 連 Python 模組都不需要。不寫 `module` 和 `config`，直接把同樣的設定寫在 YAML 裡：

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

放進一個套件裡：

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

其他設定就能用 `type: package` 使用它，KT 會從 `my_pack.tools.my_tool:MyTool` 載入類別。

見 [套件](packages.md)。

## 測試自訂模組

建一隻真的 agent，模型換成一份腳本，把你的模組交給它，就像上面[工具的測試](#工具)。`Agent.build` 接受 `tools=[...]`、`plugins=[...]`、`subagents=[...]`、`outputs={"name": ...}` 與 `input_module=`；觸發器單獨測，用 `await trigger.wait_for_trigger()`。

`ScriptedLLM`、`OutputRecorder` 與其他工具見[測試](../dev/testing.md)。

## 讓別人也有機會執行

同一個程序裡的生物共用一個事件迴圈。耗時的工作要放在 `await` 後面；會卡住的函式放進執行緒：

```python
async def _execute(self, args, **kwargs):
    found = await asyncio.to_thread(self.index.search, args["query"])
    return ToolResult(output=found)
```

模組或外掛拖累別人時，KT 會照常繼續，並指出是誰、來自哪個套件：

| 程式碼做了什麼 | 會怎樣 |
|---|---|
| 一直執行或睡眠，沒有 `await` | 一分鐘內超過 3 秒，對話會說是誰讓大家等。60 秒後那次呼叫會被[結束](serving.md#伺服器停止回應時)；停在同一個呼叫裡的則是 10 分鐘後。 |
| 輸入每次都馬上返回 | 會問得慢一點，下一個事件也會等前一個做完。log 會指出它。 |
| 輸出丟出錯誤 | 對話會說一次；其他輸出照樣收到全部內容。 |
| `pre_llm_call` 每次請求都加上同一段文字 | 對話會說一次。模型應該一直有的文字，請用 [`get_prompt_content`](plugins.md)。 |

## 疑難排解

- **找不到模組。** `module:` 的路徑從生物的資料夾算起。不確定時就寫絕對路徑。
- **模型看不到工具。** 執行 `kt info path/to/creature`。多半是 `class:` 的名稱和檔案裡的類別對不上。（要寫 `class`，不是 `class_name`；只有外掛兩種都接受。）
- **觸發器恢復之後不見了。** 在類別上設 `resumable = True`，並實作 `to_resume_dict()`。

## 延伸閱讀

- [外掛](plugins.md)：在模組*之間*加上行為。
- [套件](packages.md)：把模組打包，給別的生物或別人使用。
- [Python API](../reference/python.md)：`BaseTool`、`BaseInputModule`、`BaseOutputModule`、`BaseTrigger`、`SubAgentConfig`。
- [概念 / 模組](../concepts/modules/README.md)：每個模組一頁。
