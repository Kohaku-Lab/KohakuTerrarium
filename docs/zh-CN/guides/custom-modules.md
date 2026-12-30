---
title: 自定义模块
summary: 自己写工具、输入、输出、触发器、子代理、聊天应用和语音服务，不接模型就能测试。
tags:
  - guides
  - extending
  - module
---

# 自定义模块

组成一只生物的每一样东西都可以是你自己的：查你数据库的工具、读你队列的输入、等你传感器的触发器、发进你聊天软件的输出。写一个小小的 Python 类，在配置里指到它就行，KT 本身不用动。

| 你想让生物 | 要写的是 |
|---|---|
| 在模型决定时做一件事 | [工具](#工具)，最简单时就是一个函数 |
| 接收人或程序发来的东西 | [输入](#输入) |
| 有事发生时醒过来 | [触发器](#触发器) |
| 把文字发到别处 | [输出](#输出) |
| 有个专做某类活的帮手 | [子代理](#子代理)，很多时候一行代码都不用写 |
| 在另一个聊天应用里能找到它 | [聊天应用](#聊天应用) |
| 用你自己的服务听和说 | [语音服务](#语音服务) |
| 在每一步之前或之后做点事 | [插件](plugins.md) |

也可以不自己动手：在 [Studio](raising-creatures.md) 里说出生物要做什么，饲育员会把这个部件写出来并试一试。

概念先看[模块](../concepts/modules/README.md)，以及 `../concepts/modules/` 下面各种模块单独的页面。

<a id="自定义模块长什么样"></a>

## 一个自定义模块长什么样

每个模块写在一个 Python 文件里（放哪都行，一般放在生物的文件夹下面，或者某个扩展包里）。配置里用 `module: ./path/to/file.py` 加 `class: YourClass` 指到它。（不管哪种模块，YAML 的键都是 `class`。插件为了兼容旧写法还接受 `class_name`，见[插件](plugins.md)。）

模块可以导入放在它旁边的文件，或者生物 `custom/` 文件夹里的文件：写 `import helper`，旁边的文件也可以写 `from .helper import price`，放在文件开头或函数里面都行。每个文件夹有自己的辅助文件，所以两个生物可以各有一个 `helper.py`。同一个文件夹里的模块共用那里的辅助文件。辅助文件改过之后才启动的生物，拿到的是新版本。和已安装的库重名时，用的是库；`custom/` 里的文件则优先于库。

所有模块接入的方式都一样，区别只是类里有哪些方法。

## 工具

最简单的工具就是一个函数。它的 docstring 是模型读到的说明，它的参数由模型来填：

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

用类能做得更多：选项、工作目录、进度、图片，还能参与审批。

接口约定（`kohakuterrarium.modules.tool.base`）：

- 继承 `BaseTool`
- 实现 `tool_name`、`description` 和 `_execute(args, **kwargs) -> ToolResult`
- 用 `parameters` 写一份 JSON schema，向模型说明参数（或者从 `get_parameters_schema()` 返回）
- 需要拿到 `context=ToolContext` 时，设 `needs_context = True`
- 要跑几分钟的活，设 `execution_mode = ExecutionMode.BACKGROUND`；不设的话，这一轮会一直等结果
- 可选：用 `prompt_contribution()` 给提示词加一句简短的提示
- 可选：如果它的调用要和同一次回答里其他不安全工具的调用保持先后顺序，标记 `is_concurrency_safe = False`
- 一次调用只读取、只跟用户或团队说话、或者只记 Agent 自己的笔记时，设 `changes_nothing = True`，这样审批（开了 `skip_unchanging` 的 `permgate`）会不问直接放行。只有部分调用是这样时，覆盖 `only_reads(args)`，对那些调用返回 `True`。用 `@kt.tool` 写的函数写成 `@kt.tool(changes_nothing=True)`，或者给它一个接收参数的函数
- 可选：参数只有模型看得懂时，覆盖 `explained(args, context)`，调用前问用户时显示它返回的内容（`browser_act` 就在 ref 后面补上控件名）。活跟工作目录没关系时，设 `runs_in_folder = False`
- 可选：几个工具是一组时，给它们设 `allowed_as = "myfamily_*"`：用户对其中一个点了“一律允许”，匹配这个模式的工具就都放行（浏览器工具都是 `browser_*`）
- 设 `shows_draft = True` 并覆盖 `draft(arguments)`，模型还在写这次调用时，客户端就能显示写出来的内容（`canvas` 就是这么做的）
- 可选：设 `media_policy = MediaPolicy(...)`，规定结果里的图片、视频、音频怎么存、怎么显示
- 可选：覆盖 `get_full_documentation()`（框架命令 `info` 加载它）

最小的工具：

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

配置：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

`class` 也可以指向一个上面加了 `@kohakuterrarium.tool` 的函数（没有选项的工具适合这样写），或者模块里现成的对象，比如 `MY_TOOL = MyTool(limit=3)`。每只生物拿到自己的一份副本。插件、触发器、输入、输出、命令也一样，写在这里或 `kohaku.yaml` 里都行。见 [`@kt.tool`](../reference/python.md#kttool--functiontool)。

工具的执行模式（用 `BaseTool.execution_mode` 设置）：

- **direct**（默认）：在这一轮里 await，结果变成一个 `tool_complete` 事件。
- **background**：提交后立刻返回 job id，结果之后送到。
- **stateful**：像生成器，跨多轮陆续给出中间结果。

并发是单独的开关：会不安全地改动共享状态的工具（破坏性的 shell 命令、往同一个资源里写，等等）设 `is_concurrency_safe = False`。执行器按回答里的顺序跑这类工具的 direct 调用；转到后台的调用不会卡住其他调用。

供应商原生工具又是另一类。要做这种工具，设 `is_provider_native = True` 和 `provider_support = frozenset({...})`；执行器会跳过它，由供应商在服务端处理。

### 文件路径参数

读写文件的工具在 `path_arguments` 里列出这些参数，每个参数对应 `"read"` 或 `"write"`：

```python
class UploadTool(BaseTool):
    path_arguments = {"media": "read", "save_to": "write"}
```

这样内置的 `sandbox` 插件会在工具运行前，对每个声明过的参数套用 `fs_read` / `fs_write` / `fs_deny` 策略。值可以是一个路径，也可以是路径列表；相对路径按 Agent 的工作目录解析，和 `ToolContext.resolve_path` 一样。不声明的话沙箱看不到路径，所以扩展包里会碰文件的工具一定要声明。插件在 `pre_tool_execute` 里通过 `tool` 关键字参数拿到工具实例。

### 声明网络使用

要联网的工具要声明怎么联网，`sandbox` 插件的 `network` / `network_allowlist` 策略才管得到它：

```python
class MirrorTool(BaseTool):
    url_arguments = ("source",)          # arguments holding a URL it fetches
    network_hosts = ("api.example.com",)  # hosts it contacts whatever its arguments
    network_access = False                # True: hosts are decided elsewhere
```

- `url_arguments`：值可以是一个 URL，也可以是 URL 列表。首尾的空格和控制字符会先去掉；不以 `http://` 或 `https://`（大小写不限）开头的，按 `https://` 检查。每个主机都要过白名单，`network=deny` 时直接拒绝调用。设了白名单时，解析不出主机的值（比如 `http://[::1`，或者路径前面有反斜杠）也会导致拒绝；没设白名单时，沙箱不校验 URL。主机比较不分大小写，其余按原样：`münchen.de` 和 `xn--mnchen-3ya.de` 是两个条目，`example.com` 和 `example.com.` 也是。
- `network_hosts`：每个主机按 `https://<host>/` 检查，解析不了的同样拒绝。
- `network_access`：声明工具运行时才决定连哪些主机。`network=deny` 时调用被拒；白名单没法在调用前判断，所以 hook 放行。这类工具必须在每次连接前调用 `context.runtime_services["network_policy"].check(host, port)`，返回了原因就拒绝连接。没启用沙箱时没有这个服务。

用别的方式取决于参数的情况，用 `touches` 按每次调用说明：

```python
class ReportTool(BaseTool):
    def touches(self, args, context=None):
        yield "read", args["template"]           # or "write"
        yield "url", f"https://{args['site']}/"
        yield "command", ["pandoc", args["template"]]
```

`"command"` 指工具不经 `subprocess_runner` 服务、直接在这台电脑上启动的程序，`"program"` 指在容器或另一台电脑上启动的程序。通过 `subprocess_runner` 启动的程序不用写。工具没说的部分，任何规则都管不到；什么都不声明的工具，设置页会列在沙箱开关下面。

这些声明是在沙箱内置的工具名单之外额外起作用的，内置名单按名称管 `web_fetch` 和 `web_search`。其他工具如果一项都没声明，网络这一维就不拦它。`@kt.tool` 函数用同名的关键字参数声明：`@kt.tool(url_arguments=["url"])`，`touches=` 传一个接收参数的函数。

### 受限账号能用什么

开了账号的服务器可以有[受限账号](authentication.md)，他们的生物不能执行命令。来自扩展包的工具、插件、触发器、输入、输出、命令默认不给他们用，除非类里声明自己不启动程序，也不运行传给它的代码：

```python
class LookupTool(BaseTool):
    runs_code = False
```

这样的类只能通过 `ToolContext.resolve_path` 访问文件，并在 `path_arguments` 里声明。子类要自己再声明一次。

### 工具在哪里工作

生物可以[在另一台电脑上工作](work-elsewhere.md)，KT 留在这里。工具用 `works` 说明这时它在哪里运行：

| `works` | 意思 |
|---|---|
| `"there"` | 代码发过去，在那台电脑上运行。 |
| `"here"` | 不需要电脑：它去问某个服务，或只处理生物自己的东西。 |
| `"here_with_files"` | 在这里运行，用的是 `path_arguments` 所列文件的副本：要读的先取过来，要写的再送回去。 |
| `"off"` | 它处理的就是 KT 所在的电脑，因此不提供。 |

```python
class CountLinesTool(BaseTool):
    works = "there"
    path_arguments = {"path": "read"}
```

没有说明的工具，这种生物不能用，直到用户打开**也使用我的扩展包里的工具**；打开后它在这里运行。继承内置工具的类要自己写出这个词。

`"there"` 适合纯 Python 的类：只导入标准库、内置文件工具用到的 KT 模块，以及自己扩展包里的模块。它拿到的 `ToolContext` 有那台电脑的 `working_dir`、`resolve_path` 和 `path_guard`，没有 agent 也没有 session。它在那边用和这里一样的 `options` 创建，所以**里面的密钥或密码也会发到那台电脑**。需要密钥的工具，写 `"here"` 或 `"here_with_files"` 更好。

在这里运行的工具只拿得到这里的文件：把那台电脑上的路径传给 `context.resolve_path`，它会抛出 `ValueError`。改成 `"here_with_files"` 并声明参数，工具就会拿到副本。

在这里运行的工具从 `context.hands` 得知地点；生物在这台电脑上工作时，它是 `None`：

| | |
|---|---|
| `hands.place.label` | 给人看的名称 |
| `hands.folder` | 那边的工作文件夹，是文本 |
| `await hands.brought(path)` | 那边某个文件在这里的副本 |
| `await hands.put_given(path)` | 把这里的文件送过去，得到它在那边的路径 |

这时 `context.working_dir` 是 KT 自己的一个空文件夹，不会是项目。

### 需要 UI 渲染器的工具

有些工具只有客户端画得出它的界面时才有意义（比如 `kt.app` 这样的组件渲染器，或者某个扩展包自己的渲染器 id），在 `requires_renderers` 里声明：

```python
class ShowBoardTool(BaseTool):
    requires_renderers = frozenset({"mypkg.board"})
```

只要没有一个连着的输出能报告出列表里的全部渲染器，模型就看不到这个工具：原生工具 schema 里没有它，所有列工具名的提示词小节（`## Available Functions`、`## Function Documentation`、`## Tool guidance`、`{{ tools }}`）里也没有。客户端连上或断开、可见工具有变化时，模型会在下一次请求时，从最新那条消息旁边得知。工具始终是注册着的，所以和断开撞在一起的调用仍然会到达它，这种情况下返回一段文字兜底。

如果工具没有界面也有用，只是 `prompt_contribution()` 讲的是怎么画，就让工具一直可见，改为声明 `guidance_renderers`：列出的渲染器一个都没连着时，只省掉那段指引。

### 工具结果里的媒体

`ImagePart` 给模型看图片。带声音或视频 `path` 的 `FilePart`，或者把内容放在 `data_base64` 并写上 `mime`，支持的模型会直接听到、看到它；不支持的模型拿到时长、响度和图片：声音给频谱图，视频给抽出来的几帧。用 `start` 和 `seconds` 可以只取一段。

返回 `ImagePart` / `FilePart` 媒体的工具要声明一个 `MediaPolicy`（`kohakuterrarium.modules.tool.media_policy`），里面三个开关互相独立：

- `persist`（默认 `True`）：内联的 `data:` 图片以及声音、视频内容会复制到对话记录的 artifact 存储里，列在“已保存的文件”下面。`persist=False` 时什么都不写，part 原样传下去。
- `pinned`（默认 `True`）：预览一直显示在工具块下面。`pinned=False` 把预览收进工具块可展开的正文里。
- `inline_fallback`（默认 `False`）：没有存储或保存失败时，保留内联的图片字节。否则保存失败会换成文字占位。

```python
from kohakuterrarium.modules.tool.media_policy import MediaPolicy


class ScreenshotViewer(BaseTool):
    media_policy = MediaPolicy(persist=True, pinned=False, inline_fallback=True)
```

单次结果可以用 `ToolResult(metadata={"media_policy": {"persist": True}})` 覆盖类上的默认值，只改写到的键。内置的 `read` 工具按上面的策略返回一份校验过的图片字节快照。能存的话，执行器把它存成对话记录里的 artifact，存不了就保持内联。之后删掉或覆盖源文件，之前的工具结果不变。预览照样可以收起来。

如果工具就是要展示实时的文件，可以返回 `file://` URL（`Path(...).resolve().as_uri()`）。供应商在发送时重新读取它，网页界面通过 `GET /api/files/raw?path=…` 提供；文件还在不在、内容是什么，由工具负责。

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

接口约定（`kohakuterrarium.modules.input.base`）：

- `async start()` / `async stop()`
- `async get_input() -> TriggerEvent | None`

返回 `None` 表示暂时没有输入，Agent 会再来问。以后也不会再有输入时，返回之前先设 `self.exit_requested = True`：Agent 做完手上的事就停止。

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

配置：

```yaml
input:
  type: custom
  module: ./inputs/line_file.py
  class: LineFileInput
  options:
    path: ./tasks.txt
```

## 输出

接口约定（`kohakuterrarium.modules.output.base`）：

- `async start()`、`async stop()`
- `async write(content: str)`：一条完整消息
- `async write_stream(chunk: str)`：流式的一小段
- `async flush()`
- `async on_processing_start()`、`async on_processing_end()`
- `def on_activity(activity_type: str, detail: str)`：工具和子代理的事件
- 可选：`async on_user_input(text)`、`async on_resume(events)`
- 类属性 `supports_interactive`：这个输出背后有人能回答问题（审批、`ask`）时设为 `True`，这样问题挂着的时候时间限制暂停计时。`False` 表示没人能回答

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

配置：

```yaml
output:
  type: custom
  module: ./outputs/discord.py
  class: DiscordWebhookOutput
  options:
    webhook_url: "${DISCORD_WEBHOOK}"
```

也可以配成一个有名字的旁路输出（主输出还是 stdout，工具可以把内容发到这里）：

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

接口约定（`kohakuterrarium.modules.trigger.base`）：

- `async wait_for_trigger() -> TriggerEvent | None`
- 可选：`async _on_start()`、`async _on_stop()`
- 可选的类属性：`resumable`、`universal`
- 设了 `resumable` 时：`to_resume_dict()` / `from_resume_dict()`

最简单的定时器：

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

配置：

```yaml
triggers:
  - type: custom
    module: ./triggers/timer.py
    class: TimerTrigger
    options: { interval: 60 }
    prompt: "Check the dashboard."
```

每个注册的触发器都通过 `bind_host(creature_id, agent_name, agent)` 知道自己的宿主是谁。触发器管理器添加触发器时调用它（不管触发器来自配置、运行时添加、setup 工具还是继续对话），宿主身份变了再调一次。默认实现保存 `self.host_creature_id`、`self.host_agent_name` 和 Agent 的弱引用，用 `self.host_agent` 读（Agent 没了就是 `None`）。Agent 由生态瓶托管时，`host_creature_id` 是引擎里的生物 id；单独运行的 Agent 则是它配置里的名称；同一份配置建出的两只生物 id 不同。游标这类每只生物各一份的键就用它。覆盖这个方法时要调用 `super().bind_host(...)`。

`universal: True` 表示 Agent 可以自己安装这种触发器。在类上填好 `setup_tool_name`、`setup_description`、`setup_param_schema`（`setup_full_doc` 可选）；在生物配置的 `tools:` 下加一项，`type: trigger`、`name: <setup_tool_name>`。框架会把这个类包装成一个名为 `setup_tool_name` 的工具，调用它就通过 Agent 的 `TriggerManager` 在后台装上触发器。

## 聊天应用

聊天应用让人在 KT 外面跟生物说话：从 Discord、Telegram 或者公司的聊天软件。目前这样能联系到的是 [Gems](gems.md)。你的类负责对接那个应用的协议，其余的 KT 来做：决定听谁的、合并挨得很近的消息、什么内容发到哪儿，以及断线或 KT 重启时不丢消息、不重发。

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

`steps` 是页面给还没有机器人的人看的步骤，每项一句话，链接和粗体用 Markdown 写。`steps_i18n` 放同样几句话的其他语言版本，按语言区分（如 `zh-TW`）；没有用户的语言时，页面显示 `steps`。

`ChatRefused` 也可以说用户的语言：`key` 指向 `errors_i18n` 里的一句话，先按语言、再按 key 查，`{name}` 代表 `values` 里的某个值。没有那个语言或那个 key 时，页面显示英文原句。

```python
class MyChat(ChatApp):
    errors_i18n = {"zh-TW": {"token": "不認得這個 token。[在這裡]({page})再複製一次。"}}

    async def check(self):
        page = "https://chat.example.com/bots"
        raise ChatRefused("The token is wrong.", "Copy it again.", key="token", values={"page": page})
```

- `receive()` 负责连接并 yield 消息。每次新建连接后先 yield `Connected()`，KT 随后用 `history()` 补读错过的消息。它还可以 yield `Typing(place, author_id)`，让 KT 等正在输入的人打完；某个地方换了 id 时 yield `Moved(place, to)`。
- `send()` 返回消息的 id。需要用户动手处理时抛 `ChatRefused(message, fix)`；应用永远不会接收这一条时抛 `MessageRefused(message)`；应用暂时什么都不收时抛 `NotNow(message, again_in=...)`，不给时间的话，KT 在那个地方下次来消息、或者你 yield `Reachable(place)` 之后再试。等着发的内容会保留，重启也不丢：页面显示有多少在等、以及你的 `message`（和上面一样可以带 `key`），生物也会被告知，排队的几条短文字会合成一条发出。其他任何异常都表示消息可能已经送达：KT 重发之前先用 `history()` 查。同一条消息的 `key` 保持不变。
- `message.last` 和 `message.last_at` 是那里会被理会的某个人的最后一条消息和它的时间，给只在一段时间内接受回复的应用用。如果应用在那之后还允许机器人再发最后一条：`message.interim` 表示真正的回答还没到，`message.if_last` 是要附在正文下面的话，因为 KT 里还有内容在等。
- `history()` 可以不实现。不实现时，不确定是否送到的消息会再发一次；如果也没设 `confirms`，用户会被告知 KT 关着期间写的话会丢失。
- `confirms = True` 用于消息要等机器人确认才丢弃的应用：KT 把上一条存好之后才向 `receive()` 要下一个事件，所以在生成器从 `yield` 继续往下走时确认消息。
- 应用说不出机器人归谁时，`owner_id` 留空。第一个把 KT 显示的代码发给机器人的人就是主人。`pair_url` 是能完成这一步的链接，里面带 `{code}`；需要你的应用来生成链接时，写 `pair_link(code)`。
- token 分成几段的：`token_parts = ("App ID", "Secret")`。KT 逐个向用户要，再用 `:` 连起来交给你。
- `ids_differ = True` 用于同一个人在每个群里 id 都不同的应用。主人在群里把 KT 给的一小段代码发给机器人，就把这个群关联上了。
- `message.speaker` 有值时，内容是用户在 KT 里写的话。应用没法展示这种话时，设 `shows_user = False`。
- `private_place(owner_id)` 打开只有主人的私聊，用于机器人可以主动开口的应用。机器人连上时 KT 在那里跟主人打招呼。
- 可选实现：`describe(place)`（地方的名称；只有主人能看到时 `alone=True`）、`fetch(file)`、`portrait()`（机器人的头像，让生物看到自己在那边的样子）、`typing(place)`、`file_limit`、`files_limit`、`upload_limit`，以及 `caption_limit`（带文件的一条消息里文字最长多少）。
- token 存在 KT 的密钥库里。绝不要写进日志或文件。

### 表情、贴纸和回应

把表情、贴纸或选中的 GIF 的名字写进 `text`，实体放进 `symbols`。KT 用 `picture(symbol)` 每张图只加载一次，缩小后，在上下文里还没有它时给生物看；没有图片（`ref=None`）时只有名字也行。

```python
from kohakuterrarium.modules.chat_app import ChatSymbol, replace_tokens

wave = ChatSymbol(":wave:", key="emoji/7", ref={"url": "https://chat.example.com/e/7"})
ChatMessage(
    id="8", place="garden", author_id="u1", author="Eve",
    text="hi :wave:", at=time.time(), symbols=(wave,),
)
```

- `picture(symbol)` 只从应用自己的服务器加载。没有它时 KT 调用 `fetch()`。`explain(symbol)` 用文字说明图上是什么，给看不了图的模型。
- `symbols(place, seen)` 返回机器人在那里能发的符号；还不知道时返回 `None`。生物拿到的是它们的名字。在 `send()` 里把名字换成应用的代码：`replace_tokens(text, {":wave:": "<wave:7>"})` 不会动代码和链接。符号有变化时 yield `SymbolsChanged()`。
- `react(place, message, emoji)` 给一条消息加表情，或者某个符号的名字。有人这么做时 yield `Reacted(place, message, author_id, text)`，生物会跟下一条消息一起读到。

### 你的应用能做什么

生物从你的应用收到第一条消息时，会知道在那里能做什么：只有短短一行，用户一直待在那里就不再重复。这一行根据类里的声明生成：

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

- `can` 里放各个应用通用、名称一致的能力：`FILES`（没有它时文件只报个名字）、`REACT`（对应 `react()`）、`REPLY`（回复某一条消息：`send()` 里被回复消息的 id 是 `message.reply_to`）。那条消息已经不在了的话，不带回复关系照样把文字发出去。
- `STREAM` 给能边写边显示回答的应用：KT 大约每半秒用目前写出的文字调用一次 `write(place, message, draft)`。返回一个 id，下次调用时它就是 `draft`；那个地方做不到就返回 `""`。每次的文字都以前一次的开头。带 `message.draft` 的 `send()` 把回答写完整；回答中途断掉时 KT 也会调用它。
- `actions` 是你的应用独有的动作。第二段文字用半句话说什么时候用它；参数等生物查这个动作时才读到。`optional` 列出可以省略的参数。KT 先检查名称和参数再调用 `act()`，生物读到它的返回值。

测试时可以用 `kohakuterrarium.testing.chat_app`：`FakeChatApp` 是一个完整的内存版聊天应用，`FakeChat` 是里面的人和地方。

## 语音服务

语音服务负责把用户说的话转成文字、把文字朗读出来，或两者兼做。麦克风、设置里的菜单、要一起发送的名称、过长录音的切分、朗读排队都由 KT 处理；你的类只需调用自己的服务。用户看到的样子：[语音](voice.md)。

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

| `heard` 的字段 | 是什么 |
|---|---|
| `sound.data` | 录音的 WAV 文件：16 kHz、单声道、16 bit。`sound.samples` 是里面的数值，`sound.seconds` 是长度。 |
| `model` | 选中的模型的 `id`。 |
| `words` | 可能会说到的名字，最可能的排前面，最多 200 个。服务接受什么格式就按那个格式给：名字写得对不对就看它。 |
| `language` | 说的语言，例如 `zh-TW`；空字符串表示要服务自己判断。每种语言里都可能夹英文。 |
| `caller` | 是谁的 KT，给每个账号各有密钥的服务用：`caller.user_id`。 |

- 超过 `longest_s` 的录音会切成几段送来，切在没人说话的地方。
- 用户自己能解决的问题，用 `VoiceError(文字, 代码)` 抛出：`no_key`、`bad_key`、`too_many`、`too_long`、`unreachable`。录音会留着，可以再试一次。
- 服务给出什么文字就原样返回：中英文之间的空格、按页面语言转繁体或简体，都由 KT 处理。
- `models` 和 `voices` 在线程里运行，可以读文件，但不要在里面发送请求。

## 子代理

子代理由 `SubAgentConfig`（一个配置 dataclass）定义，很少需要直接继承 `SubAgent`。常见做法是写一个 Python 模块，导出一个配置对象：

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

配置：

```yaml
subagents:
  - name: specialist
    type: custom
    module: ./subagents/specialist.py
    config: SPECIALIST_CONFIG
```

很多专用子代理根本不需要 Python 模块。去掉 `module` 和 `config`，把同样的配置直接写在 YAML 里：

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

要把活交给别的框架，或者你自己的某个 Agent，就写一个工具去运行它，或者把它加成[外部生物](external-creatures.md)。见[概念：子代理](../concepts/modules/sub-agent.md)。

## 打包自定义模块

放进一个扩展包里：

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

之后其他配置就可以用 `type: package` 引用它，框架从 `my_pack.tools.my_tool:MyTool` 取出这个类。

见[扩展包](packages.md)。

## 测试自定义模块

构建一个真的 Agent，模型换成脚本，把你的模块传进去，就像上面[工具的测试](#工具)那样。`Agent.build` 接受 `tools=[...]`、`plugins=[...]`、`subagents=[...]`、`outputs={"name": ...}` 和 `input_module=`；触发器单独测，直接 `await trigger.wait_for_trigger()`。

[测试辅助工具](../reference/python.md#testing)里有按脚本回答的模型、输出和事件的记录器、手动拨动的时钟、内存版聊天应用，以及照脚本行事的外部 Agent。

## 别让别的生物干等

一个进程里的所有生物共用一个事件循环。耗时的活要放到 `await` 后面；会阻塞的函数丢到线程里：

```python
async def _execute(self, args, **kwargs):
    found = await asyncio.to_thread(self.index.search, args["query"])
    return ToolResult(output=found)
```

某个模块或插件让别人跟着遭殃时，KT 会绕开它继续运行，并指出它的名称和所在的扩展包：

| 代码做了什么 | 会怎样 |
|---|---|
| 一直运行或睡眠，中间没有 `await` | 一分钟内累计超过 3 秒，对话里会说明是谁在拖住大家。超过 60 秒，这次调用会被[强行结束](serving.md#服务器停止响应时)；如果卡在单个调用里，则是 10 分钟后。 |
| 某个输入每次都立刻返回 | 问它的频率会降低，下一个事件等前一个处理完。日志里会点名。 |
| 某个输出抛异常 | 对话里提示一次；其他输出照常收到全部内容。 |
| `pre_llm_call` 在每次请求里都加同一段文字 | 对话里提示一次。模型应该一直带着的文字，用 [`get_prompt_content`](plugins.md#提供提示词)。 |

## 疑难排解

- **找不到模块。** `module:` 的路径相对生物文件夹。拿不准就写绝对路径。
- **提示词里没有你的工具。** 运行 `kt info path/to/creature` 看看。多半是工具被悄悄拒绝了；确认 YAML 里 `class:` 的值和模块里实际的类名一致。（YAML 的键是 `class`，不是 `class_name`；插件为了兼容还接受 `class_name`，工具、输入、输出、触发器、子代理必须写 `class`。）
- **继续对话后触发器没回来。** 在类上设 `resumable = True`，并实现 `to_resume_dict()`。

## 延伸阅读

- [插件](plugins.md)：在模块之间的*衔接处*加行为（pre/post hook）。
- [扩展包](packages.md)：把模块打包复用。
- [参考 / Python API](../reference/python.md)：`BaseTool`、`BaseInputModule`、`BaseOutputModule`、`BaseTrigger`、`SubAgentConfig`。
- [概念 / 模块](../concepts/modules/README.md)：每种模块一页。
