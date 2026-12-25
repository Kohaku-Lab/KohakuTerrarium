---
title: 自定义模块
summary: 自己写输入、触发器、工具、输出和子代理，并在生物的设置里使用它们。
tags:
 - guides
 - extending
 - module
---

# 自定义模块

这一页给想自己写工具、输入、输出、触发器或子代理的人。

这五种东西都是照着一个 Python 界面写的类。写好之后在设置里指到它，KT 就会使用，不必改 KT 的原始码。

先读概念：[模块](../concepts/modules/README.md)，以及 `../concepts/modules/` 下面每种模块各自的一页。

<a id="自定义模块长什么样"></a>

## 长什么样子

一个模块就是一个 Python 文件，放在哪里都可以，通常在生物的文件夹或包里。设置里用 `module: ./path/to/file.py` 加 `class: YourClass` 指到它。（每一种都写 `class`。插件另外也接受旧的写法 `class_name`，见[插件](plugins.md)。）

五种模块的接法都一样，差别只在要实现哪些方法。

## 工具

要写的东西（`kohakuterrarium.modules.tool.base`）：

- 继承 `BaseTool`
- 实现 `tool_name`、`description` 与 `_execute(args, **kwargs) -> ToolResult`
- 在 `parameters` 用 JSON schema 向模型说明参数 (或由 `get_parameters_schema()` 返回)
- 需要 `context=ToolContext` 时设 `needs_context = True`
- 要跑好几分钟的工作设 `execution_mode = ExecutionMode.BACKGROUND`；没有设置时，轮次会等结果
- 选用：以 `prompt_contribution()` 提供简短的提示词提示
- 选用：工具的调用必须与同一次回答里其他不安全的工具保持顺序时，标记 `is_concurrency_safe = False`
- 选用：以 `media_policy = MediaPolicy(...)` 说明结果里的图片、视频、音频如何存放与显示
- 选用：覆盖 `get_full_documentation()`（由 `info` 框架命令加载）
- 如果调用只读取、与用户或队伍对话、或只记 Agent 自己的笔记，设 `changes_nothing = True`；审批（开了 `skip_unchanging` 的 `permgate`）便不会询问它。工具只有一部分调用如此时，覆盖 `only_reads(args)`，对那些调用返回 `True`。`@kt.tool` 的函数写成 `@kt.tool(changes_nothing=True)`，或给一个以参数为输入的函数
- 选用：参数只有模型看得懂时，覆盖 `explained(args, context)`，调用前的询问会显示它的返回值（`browser_act` 会在 ref 后面加上控件的名称）。工作与工作文件夹无关时，设 `runs_in_folder = False`
- 选用：几个工具属于同一组时，为它们设置 `allowed_as = "myfamily_*"`；用户对其中一个选了“这个会话都允许”，就等于允许符合这个样式的每个工具（浏览器工具都是 `browser_*`）
- 设 `shows_draft = True` 并实现 `draft(arguments)`，客户端便能在模型还在写调用时显示已写出的内容（例如 `canvas`）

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

`class` 也可以写上面有 `@kohakuterrarium.tool` 的函数（适合没有选项的工具），或模块里已经做好的对象，例如 `MY_TOOL = MyTool(limit=3)`。每只生物会得到自己的一份。插件、触发器、输入、输出和命令也一样，写在这里或 `kohaku.yaml` 都行。见 [`@kt.tool`](../reference/python.md#kttool--functiontool)。

工具运行模式（以 `BaseTool.execution_mode` 设置）：

- **direct** (默认)：在同一轮 await，结果变成 `tool_complete` 事件。
- **background**：发送后返回 job id，结果晚点再到。
- **stateful**：做一段、给一段结果，可以跨好几轮。

并发是另一个设置：工具会不安全地改动共享状态时（破坏性的 shell 命令、写入同一个资源等），设 `is_concurrency_safe = False`。executor 会按回答里的顺序运行这类工具的直接调用；转到后台的不会挡住其他调用。

还有一种工具由供应商自己运行。要做这种工具，设 `is_provider_native = True` 与 `provider_support = frozenset({...})`；executor 会略过它，由供应商在连接的另一端处理。

### 文件路径参数

会读写文件的工具，在 `path_arguments` 里指明那些参数，把每个参数对应到 `"read"` 或 `"write"`：

```python
class UploadTool(BaseTool):
    path_arguments = {"media": "read", "save_to": "write"}
```

内置的 `sandbox` 插件会在工具运行前，对每个声明的参数应用 `fs_read` / `fs_write` / `fs_deny` 策略。值可以是一个路径或路径列表；相对路径以 Agent 的工作文件夹解析，与 `ToolContext.resolve_path` 相同。没有声明时沙盒看不到路径，所以会碰文件的包工具都应该声明。插件会在 `pre_tool_execute` 的 `tool` 关键字参数收到工具实例。

### 声明网络使用

会连网的工具要声明连网方式，`sandbox` 插件的 `network` /
`network_allowlist` 政策才会套用到它（与声明文件路径的
`path_arguments` 同一种做法）：

```python
class MirrorTool(BaseTool):
    url_arguments = ("source",)          # 存放要抓取 URL 的参数
    network_hosts = ("api.example.com",)  # 不论参数为何都会连的主机
    network_access = False                # True：目的主机由别处决定
```

- `url_arguments`：值可以是一个 URL 或 URL 列表。值会先去掉前后的空白与
  控制字符；不以 `http://` 或 `https://`（不分大小写）开头的值以
  `https://` 检查。每个主机都要通过白名单，`network=deny` 时拒绝调用。
  设有白名单时，无法解析出主机的值（例如 `http://[::1`，或路径前出现
  反斜线）也会拒绝调用；没有白名单时 sandbox 不验证 URL。主机比对不分
  大小写，其余按原样：
  `münchen.de` 与 `xn--mnchen-3ya.de` 是不同条目，`example.com` 与
  `example.com.` 也是。
- `network_hosts`：每个主机以 `https://<host>/` 检查；无法解析的主机同样
  拒绝。
- `network_access`：声明工具在执行时才决定要连的主机。`network=deny` 时
  拒绝调用；白名单无法在调用前判断，hook 会放行。这类工具必须在每次连接
  前调用 `context.runtime_services["network_policy"].check(host, port)`，
  返回理由时拒绝该连接。没有启用 sandbox 时该服务不存在。

这些声明会加到 sandbox 内建的工具名称表上，该表依名称管制 `web_fetch`
与 `web_search`。其他三者都没声明的工具不受网络轴管制。`@kt.tool`
函数以同名关键字参数声明：
`@kt.tool(url_arguments=["url"])`。

其他取决于参数的情形，由 `touches` 对每次调用说明：

```python
class ReportTool(BaseTool):
    def touches(self, args, context=None):
        yield "read", args["template"]           # 或 "write"
        yield "url", f"https://{args['site']}/"
        yield "command", ["pandoc", args["template"]]
```

`"command"` 是工具不经 `subprocess_runner` 服务、直接在这台电脑上启动的程序；`"program"` 是在容器里或另一台电脑上启动的程序。经由 `subprocess_runner` 启动的不用说明。工具没说的，没有规则管得到；什么都没声明的工具，设置页会列在 sandbox 的开关下方。

### 受限账户的使用

启用账号的服务器可以有[受限账号](authentication.md)，其生物不能运行命令。来自软件包的工具、
插件、触发器、输入、输出或命令对它们会被略去，除非其类声明自己不启动程序，也不运行传入的代码：

```python
class LookupTool(BaseTool):
    runs_code = False
```

这样的类只通过 `ToolContext.resolve_path` 访问文件，并在 `path_arguments` 中声明。子类需要自己声明。

### 需要 UI 渲染器的工具

只有在客户端能画出它的界面时才有意义的工具（`kt.app` 这类组件渲染器，或包自己的 renderer id），用 `requires_renderers` 声明：

```python
class ShowBoardTool(BaseTool):
    requires_renderers = frozenset({"mypkg.board"})
```

没有任何连着的输出报告全部列出的 renderer 时，模型看不到这个工具：原生工具 schema 与提示词里所有列出工具的区段（`## Available Functions`、`## Function Documentation`、`## Tool guidance`、`{{ tools }}`）都不含它。客户端连上或离开而使可见的工具改变时，系统提示词会重建；一轮进行中时等到下一次 LLM 请求才重建。工具一直保持注册，所以恰好在离开时发送的调用仍会到达它；那时请返回文字内容。

没有界面也有用、只是 `prompt_contribution()` 讲的是怎么画的工具，改为声明 `guidance_renderers`：工具一直可见，列出的 renderer 一个都没有连着时，只省去这段指引。

### 工具结果里的媒体

`ImagePart` 让模型看到图片。`FilePart` 带着声音或视频的 `path`，或把内容放在 `data_base64` 并写上 `mime`，就会直接给听得懂、看得懂的模型；其他模型收到长度、响度和图片：声音是频谱图，视频是从中截取的几张。`start` 与 `seconds` 可以只选一段。

返回 `ImagePart` / `FilePart` 媒体的工具，可用
`media_policy = MediaPolicy(...)` (`kohakuterrarium.modules.tool.media_policy`)
声明三个独立开关：

- `persist` (默认 `True`)：内嵌的 `data:` 图片，以及声音和视频的内容会复制进会话的 artifact
  store，并列在“已保存的 artifacts”里。`persist=False` 则什么都不写，part 原样传递。
- `pinned` (默认 `True`)：预览常驻在工具块下方。`pinned=False` 则把预览折进
  块的展开内容里。
- `inline_fallback` (默认 `False`)：没有存储或保存失败时，保留内嵌的图片字节。否则保存失败会变成文字占位。

```python
from kohakuterrarium.modules.tool.media_policy import MediaPolicy


class ScreenshotViewer(BaseTool):
    media_policy = MediaPolicy(persist=True, pinned=False, inline_fallback=True)
```

单一结果可通过 `ToolResult(metadata={"media_policy": {"persist": True}})`
覆盖类默认值，只改它点名的键。内置的 `read` 工具以上面的策略返回已验证的图片字节快照。
可以时 executor 会把它存成会话的 artifact，否则保持内嵌。删除或覆盖来源文件不会改变先前的工具结果。
预览仍会收合。

想让人看到文件当前内容的工具，可以返回 `file://` URL（`Path(...).resolve().as_uri()`）。供应商在发送时重新读取，
网页界面则通过 `GET /api/files/raw?path=…` 提供；文件是否存在、内容是什么，由工具负责。

测试：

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

## 输入

要写的东西（`kohakuterrarium.modules.input.base`）：

- `async start()` / `async stop()`
- `async get_input() -> TriggerEvent | None`

返回 `None` 表示目前没有输入，Agent 会再问一次。之后不会再有输入时，先设置
`self.exit_requested = True` 再返回：Agent 会做完手上的事并停止。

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

## 输出

要写的东西（`kohakuterrarium.modules.output.base`）：

- `async start()`、`async stop()`
- `async write(content: str)`：一条完整的文字
- `async write_stream(chunk: str)`：正在写的文字，一次一小段
- `async flush()`
- `async on_processing_start()`、`async on_processing_end()`
- `def on_activity(activity_type: str, detail: str)`：工具/子代理事件
- 选用：`async on_user_input(text)`、`async on_resume(events)`
- 类别属性 `supports_interactive`：有人能在这个输出上回答问题（审批、`ask`）时设为
  `True`；问题等待回答期间，时间限制暂停计时。`False` 表示没有人能回答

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

也可以当成另外一条有名字的输出：主要的输出还是 stdout，工具可以指定送到这里：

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

## 触发器

要写的东西（`kohakuterrarium.modules.trigger.base`）：

- `async wait_for_trigger() -> TriggerEvent | None`
- 选用：`async _on_start()`、`async _on_stop()`
- 选用类属性：`resumable`、`universal`
- 若 `resumable`：`to_resume_dict()` / `from_resume_dict()`

最简单的计时器：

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

每个注册的触发器都通过 `bind_host(creature_id, agent_name, agent)` 得知它的宿主。触发器管理器在加入触发器时（来自设置、运行时、setup 工具或恢复）调用它，宿主身份改变时再调用一次。默认实现会存下 `self.host_creature_id`、`self.host_agent_name` 与对 Agent 的弱引用，可由 `self.host_agent` 读取（Agent 消失后为 `None`）。由 Terrarium 托管时，`host_creature_id` 是引擎的生物 id；单独的 Agent 则是它的设置名称；由同一份设置创建的两只生物有不同的 id。游标等各生物专属的键请用它。覆盖时应调用 `super().bind_host(...)`。

`universal: True` 表示 Agent 可以自己装这种触发器。在类上写好 `setup_tool_name`、`setup_description`、`setup_param_schema`（`setup_full_doc` 可以不写），再在生物设置的 `tools:` 加上 `type: trigger` 和 `name: <setup_tool_name>`。生物就会多一个叫这个名字的工具，调用它就会在后台装上触发器。

## 聊天应用

聊天应用让人从 KT 之外和生物说话：Discord、Telegram 或公司自己的聊天软件。
目前可以这样联系的是 [Gems](gems.md)。你的类只负责说该应用的协议，其余由 KT 处理：听谁的话、
把相隔很近的消息合并、什么内容发到哪里，以及断线或 KT 重启时不丢失、不重复发送。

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

`steps` 是页面给还没有机器人的人看的步骤，一项一句，可以用 Markdown 写链接和粗体。`steps_i18n` 按语言（例如 `zh-TW`）放同样的句子；没有用户的语言时，页面显示 `steps`。

`ChatRefused` 也可以用用户的语言说话：`key` 指到 `errors_i18n` 里的句子（先按语言，再按 key），`{名称}` 换成 `values` 里的值；没有那个语言或 key 时，页面显示英文的那一句。

```python
class MyChat(ChatApp):
    errors_i18n = {"zh-CN": {"token": "不认得这个 token。[在这里]({page})再复制一次。"}}

    async def check(self):
        page = "https://chat.example.com/bots"
        raise ChatRefused("The token is wrong.", "Copy it again.", key="token", values={"page": page})
```

- `receive()` 建立连接并产出消息。每次新连接后先产出 `Connected()`，KT 会用 `history()`
  读回错过的消息。也可以产出 `Typing(place, author_id)`，让 KT 等还在输入的人；地点换了
  id 时产出 `Moved(place, to)`。
- `send()` 返回消息的 id。需要用户处理时抛出 `ChatRefused(message, fix)`；应用永远不收这一条
  消息时抛出 `MessageRefused(message)`；应用暂时不收消息时抛出 `NotNow(again_in=...)`，不给
  时间的话，那个地点下次有消息时 KT 再试。其他错误都表示消息可能已经送达：KT 会先用
  `history()` 查找，再决定是否重发。同一条消息的 `key` 不变。
- `history()` 可以不写。这样的话，不确定是否送达的消息会再发一次；如果也没有 `confirms`，用户会看到
  KT 关着时写的话会丢失。
- `confirms = True` 用于机器人确认之前会一直保留消息的应用：KT 存好上一个事件之后，才向
  `receive()` 要下一个，所以请在 `yield` 之后继续执行时确认。
- 应用不告诉机器人属于谁时，`owner_id` 留空。第一个把 KT 显示的代码发给机器人的人就是
  所有者。`pair_url` 是能做到这件事的链接，里面写 `{code}`；链接要由应用生成时，就写
  `pair_link(code)`。
- 由几个部分组成的 token：`token_parts = ("App ID", "Secret")`。KT 会一个一个问，再用 `:` 连起来
  交给你。
- `ids_differ = True` 用在同一个人在每个群里编号都不同的应用。所有者在群里把 KT 的短代码写给
  机器人，就连上那个群。
- `message.last` 和 `message.last_at` 是那里会被听到的人的最后一条消息和它的时间，给只在一段时间内
  接受回复的应用使用。有些应用在那之后还收一条：`message.interim` 表示真正的回答还没来，
  `message.if_last` 是 KT 里还有东西在等时，要加在文字下面的话。
- `message.speaker` 有值时，内容是用户在 KT 里写的话。应用无法显示时设
  `shows_user = False`。
- `private_place(owner_id)` 打开只有所有者的聊天，用于机器人可以先开口的应用。机器人连上时
  KT 会在那里打招呼。
- 可选：`describe(place)`（名称；只有所有者能读到时 `alone=True`）、`fetch(file)`、
  `portrait()`（机器人的头像，让生物看得到自己在那里的样子）、`typing(place)`、`file_limit`、`files_limit`、`upload_limit`，以及 `caption_limit`
  （带文件的消息里文字最长多少）。
- 令牌存在 KT 的密钥库里。不要写进日志或文件。

### 表情、贴纸与反应

把表情、贴纸或选出的 GIF 的名字写进 `text`，本体放进 `symbols`。KT 用 `picture(symbol)`
把每张图读一次、缩小，对话里还没有时才给生物看；没有图片（`ref=None`）时只有名字也可以。

```python
from kohakuterrarium.modules.chat_app import ChatSymbol, replace_tokens

wave = ChatSymbol(":wave:", key="emoji/7", ref={"url": "https://chat.example.com/e/7"})
ChatMessage(
    id="8", place="garden", author_id="u1", author="Eve",
    text="hi :wave:", at=time.time(), symbols=(wave,),
)
```

- `picture(symbol)` 只从该应用自己的服务器读取。没有写的话 KT 会调用 `fetch()`。
  `explain(symbol)` 用文字说明画的是什么，给看不了图片的模型。
- `symbols(place, seen)` 返回机器人在那里能写的符号；还不知道时返回 `None`。生物会得到它们的
  名字。在 `send()` 里把名字换成应用的代码：`replace_tokens(text, {":wave:": "<wave:7>"})`
  不会动代码块与链接。符号有变化时产出 `SymbolsChanged()`。
- `react(place, message, emoji)` 在消息上加一个表情或符号名。有人这样做时产出
  `Reacted(place, message, author_id, text)`，生物会和下一条消息一起读到。

### 你的应用能做什么

生物从你的应用收到第一条消息时，会读到一行短字，说明在那里能做什么；用户一直在那里时，之后不再
多说。这一行来自类的声明：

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

- `can` 放的是每个应用都用同一个名字的能力：`FILES`（没有它时只写出文件名）、`REACT` 对应
  `react()`、`REPLY` 是回复某一条消息：在 `send()` 里，那条消息的 id 是 `message.reply_to`。
  那条消息已经不在时，请照样发送文字。
- `STREAM` 给能在回答还在写时就显示的应用：KT 大约每半秒用目前的文字调用一次
  `write(place, message, draft)`。请返回它的 id，下一次调用时就是 `draft`；那个地点做不到时返回
  `""`。每一次的文字都以上一次的开头。带有 `message.draft` 的 `send()` 表示回答完成；回答中断时
  KT 也会调用它。
- `actions` 是你的应用自己的动作。第二段文字用半句话说什么时候用；参数等生物查阅这个动作时才会
  读到。`optional` 列出可以省略的参数。KT 会先检查名字和参数再调用 `act()`，生物会读到它的
  返回值。

`kohakuterrarium.testing.chat_app` 提供一个内存中的聊天应用，供测试使用。

## 子代理

子代理由 `SubAgentConfig` 描述，很少需要自己继承 `SubAgent`。通常是写一个 Python 模块，里面放一个设置对象：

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

很多子代理连 Python 模块都不需要。不写 `module` 和 `config`，直接把同样的设置写在 YAML 里：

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

要把工作交给别的框架或你自己写的 Agent 时，写一个执行它的工具，或把它加成[外部生物](external-creatures.md)。见 [子代理](../concepts/modules/sub-agent.md)。

## 打包自定义模块

放进一个包里：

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

其他设置就能用 `type: package` 使用它，KT 会从 `my_pack.tools.my_tool:MyTool` 加载类。

见 [包指南](packages.md)。

## 测试自定义模块

建一只真的 Agent，模型换成一份脚本，把你的模块交给它，就像上面[工具的测试](#工具)。`Agent.build` 接受 `tools=[...]`、`plugins=[...]`、`subagents=[...]`、`outputs={"name": ...}` 与 `input_module=`；触发器单独测，用 `await trigger.wait_for_trigger()`。

`ScriptedLLM`、`OutputRecorder` 与其他工具见[测试](../dev/testing.md)。

## 让别人也有机会运行

同一个进程里的生物共用一个事件循环。耗时的工作要放在 `await` 后面；会卡住的函数放进线程：

```python
async def _execute(self, args, **kwargs):
    found = await asyncio.to_thread(self.index.search, args["query"])
    return ToolResult(output=found)
```

模块或插件拖累别人时，KT 会照常继续，并指出是谁、来自哪个包：

| 代码做了什么 | 会怎样 |
|---|---|
| 一直运行或睡眠，没有 `await` | 一分钟内超过 3 秒，对话会说是谁让大家等。60 秒后那次调用会被[结束](serving.md#服务器停止响应时)；停在同一个调用里的则是 10 分钟后。 |
| 输入每次都马上返回 | 会问得慢一点，下一个事件也会等前一个做完。日志会指出它。 |
| 输出抛出错误 | 对话会说一次；其他输出照样收到全部内容。 |
| `pre_llm_call` 每次请求都加上同一段文字 | 对话会说一次。模型应该一直有的文字，请用 [`get_prompt_content`](plugins.md)。 |

## 疑难排解

- **找不到模块。** `module:` 的路径从生物的文件夹算起。不确定时就写绝对路径。
- **模型看不到工具。** 运行 `kt info path/to/creature`。多半是 `class:` 的名称和文件里的类对不上。（要写 `class`，不是 `class_name`；只有插件两种都接受。）
- **触发器恢复之后不见了。** 在类上设 `resumable = True`，并实现 `to_resume_dict()`。

## 延伸阅读

- [插件](plugins.md)：在模块*之间*加上行为。
- [包](packages.md)：把模块打包，给别的生物或别人使用。
- [Reference / Python API 参考](../reference/python.md)：`BaseTool`、`BaseInputModule`、`BaseOutputModule`、`BaseTrigger`、`SubAgentConfig`。
- [概念 / 模块](../concepts/modules/README.md)：每个模块一页。
