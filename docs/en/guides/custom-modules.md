---
title: Custom modules
summary: Write your own tools, inputs, outputs, triggers, sub-agents, chat apps and voice services, and test them without a model.
tags:
  - guides
  - extending
  - module
---

# Custom Modules

Everything a creature is made of can be your own: a tool that asks your database, an input that reads your queue,
a trigger that waits for your sensor, an output into your chat. You write a small Python class and name it in the
config; KT is not changed for it.

| You want the creature to | Write |
|---|---|
| do something when the model decides so | a [tool](#tools), in the simplest case one function |
| take in what people or programs send | an [input](#inputs) |
| wake when something happens | a [trigger](#triggers) |
| send its text somewhere else | an [output](#outputs) |
| have a helper for one kind of task | a [sub-agent](#sub-agents), often without any code |
| be reached from another chat app | a [chat app](#chat-apps) |
| hear or speak with your own service | a [voice service](#voice-services) |
| do something before or after every step | a [plugin](plugins.md) |

You need not write it by hand: say in [Studio](raising-creatures.md) what the creature is to do, and its keeper writes and
tries the part.

Concept primer: [modules](../concepts/modules/README.md), and the per-module pages under `../concepts/modules/`.

## Shape of a custom module

Each module lives in a Python file (anywhere you like; usually under your creature folder or inside a package). The config points at `module: ./path/to/file.py` + `class: YourClass`. (The YAML key is `class` for every module kind. Plugins also accept `class_name` for back-compat; see [Plugins](plugins.md).)

A module may import what lies beside it, or in the creature's `custom/` folder: `import helper`, or `from .helper import price`
for a file beside it, at the top or inside a function. Each folder has its own helpers, so two creatures may both have a
`helper.py`. Modules from one folder share its helpers. A creature that starts after a helper changed gets the new one. An
installed library goes before a file of the same name, except in `custom/`.

All of them are wired in the same way. They differ only in the methods their class has.

## Tools

The simplest tool is a function. Its docstring is what the model reads, its arguments are what the model fills in:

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

A class can do more: options, the working folder, progress, pictures, a say in approvals.

Contract (`kohakuterrarium.modules.tool.base`):

- subclass `BaseTool`
- implement `tool_name`, `description`, and `_execute(args, **kwargs) -> ToolResult`
- describe the arguments for the model in `parameters`, a JSON schema (or return it from `get_parameters_schema()`)
- set `needs_context = True` if you want `context=ToolContext`
- set `execution_mode = ExecutionMode.BACKGROUND` for work of minutes; without it the turn waits for the result
- optionally provide `prompt_contribution()` for a short prompt hint
- optionally mark `is_concurrency_safe = False` if its calls must keep their order with those of other unsafe tools in the same answer
- set `changes_nothing = True` when a call only reads, talks to the user or the team, or keeps the agent's own notes; approvals (`permgate` with `skip_unchanging`) then let it run without asking. When only some calls of the tool do, override `only_reads(args)` and return `True` for those. A function with `@kt.tool` says it as `@kt.tool(changes_nothing=True)`, or with a function of the arguments
- optionally override `explained(args, context)` when arguments mean something to the model only: the question before the call shows what it returns (`browser_act` adds the name of a control behind its ref). Set `runs_in_folder = False` when the work has nothing to do with the working directory
- optionally set `allowed_as = "myfamily_*"` on tools that belong together: an "Always allow" for one of them then covers every tool of that pattern (all browser tools have `browser_*`)
- set `shows_draft = True` and override `draft(arguments)` to let clients show what a call writes while the model still writes it (`canvas` does)
- optionally set `media_policy = MediaPolicy(...)` to say how images / video / audio in results are stored and shown
- optionally override `get_full_documentation()` (loaded by the `info` framework command)

Minimal tool:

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

Config:

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

`class` also takes a function with `@kohakuterrarium.tool` above it, for a tool without
options, and any object that the module has ready, such as `MY_TOOL = MyTool(limit=3)`. Each
creature gets a copy of its own. The same goes for plugins, triggers, inputs, outputs and commands,
here and in a `kohaku.yaml`. See [`@kt.tool`](../reference/python.md#kttool--functiontool).

Tool execution modes (set via `BaseTool.execution_mode`):

- **direct** (the default): awaited within the turn, result becomes a `tool_complete` event.
- **background**: submitted, returns a job id; result arrives later.
- **stateful**: generator-like, yields intermediate results over multiple turns.

Concurrency is a separate knob: set `is_concurrency_safe = False` on tools
that mutate shared state unsafely (destructive shell commands, writes to the
same resource, etc.). The executor runs the direct calls of such tools in the order of the answer; what
goes to the background holds back no other call.

Provider-native tools are a different category again. If you build one, set
`is_provider_native = True` and `provider_support = frozenset({...})`; the
executor will skip it and the provider will handle it on the wire.

### File-path arguments

A tool that reads or writes files names those arguments in
`path_arguments`, mapping each argument to `"read"` or `"write"`:

```python
class UploadTool(BaseTool):
    path_arguments = {"media": "read", "save_to": "write"}
```

The built-in `sandbox` plugin then applies its `fs_read` / `fs_write` /
`fs_deny` policy to every declared argument before the tool runs. A value
may be one path or a list of paths; relative paths resolve against the
agent's working directory, as `ToolContext.resolve_path` does. Without
the declaration the sandbox cannot see the path, so a package tool that
touches files should always declare it. Plugins receive the tool
instance as the `tool` keyword of `pre_tool_execute`.

### Network use

A tool that reaches the network declares how, so the `sandbox` plugin's
`network` / `network_allowlist` policy applies to it:

```python
class MirrorTool(BaseTool):
    url_arguments = ("source",)          # arguments holding a URL it fetches
    network_hosts = ("api.example.com",)  # hosts it contacts whatever its arguments
    network_access = False                # True: hosts are decided elsewhere
```

- `url_arguments`: a value may be one URL or a list of URLs. It is
  trimmed of surrounding spaces and control characters; one that does
  not start with `http://` or `https://` (in any letter case) is checked
  as `https://`. Each host must pass the allowlist, and `network=deny`
  refuses the call. Under an allowlist, a value whose host cannot be
  parsed (such as `http://[::1`, or a backslash before the path) refuses
  it too; with no allowlist the sandbox does not validate the URL. Hosts
  are compared ignoring letter case but otherwise as written:
  `münchen.de` and `xn--mnchen-3ya.de` are different entries, and so are
  `example.com` and `example.com.`.
- `network_hosts`: each host is checked as `https://<host>/`, with the
  same refusal for one that cannot be parsed.
- `network_access`: declares that the tool picks hosts at run time. The
  call is refused under `network=deny`; an allowlist cannot judge it
  before the call, so the hook lets it through. Such a tool must call
  `context.runtime_services["network_policy"].check(host, port)` before
  each connection and refuse it when that returns a reason. The service
  is absent while no sandbox is enabled.

What depends on the arguments in another way is said by `touches`, for each call:

```python
class ReportTool(BaseTool):
    def touches(self, args, context=None):
        yield "read", args["template"]           # or "write"
        yield "url", f"https://{args['site']}/"
        yield "command", ["pandoc", args["template"]]
```

`"command"` is a program the tool starts on this computer without the
`subprocess_runner` service, `"program"` one it starts in a container or on another
computer. A tool that starts programs through `subprocess_runner` need not name them. What a
tool leaves out, no rule holds; the settings list tools that declare nothing below the
switch of the sandbox.

The declarations add to the sandbox's built-in name tables, which gate
`web_fetch` and `web_search` by name. Any other tool that declares none
of them is not gated on the network axis. A
`@kt.tool` function takes the same names as keyword arguments:
`@kt.tool(url_arguments=["url"])`, and `touches=` as a function of the arguments.

### Use by limited accounts

A server with accounts can hold [limited accounts](authentication.md), whose
creatures run no commands. A tool, plugin, trigger, input, output or command from
a package is left out for them unless its class says that it starts no program and
runs no code it is given:

```python
class LookupTool(BaseTool):
    runs_code = False
```

Such a class reaches files only through `ToolContext.resolve_path` and declares
them in `path_arguments`. A subclass has to say it for itself.

### Where a tool works

A creature can [work on another computer](work-elsewhere.md) while KT stays here. A tool says in
`works` where it runs then:

| `works` | Meaning |
|---|---|
| `"there"` | Its code is sent over and runs on the other computer. |
| `"here"` | It needs no computer: it asks a service, or works on the creature's own things. |
| `"here_with_files"` | It runs here on copies of the files that `path_arguments` names: those to read are brought first, those to write are taken back. |
| `"off"` | It is about the computer KT runs on, and is not offered. |

```python
class CountLinesTool(BaseTool):
    works = "there"
    path_arguments = {"path": "read"}
```

A tool that says nothing is off for such a creature until the user turns on **Also use the tools of
my packages**; then it runs here. A subclass of a built-in tool has to say the word itself.

`"there"` is for a class in plain Python that imports the standard library, modules of KT that the
built-in file tools use, and modules of its own package. It gets a `ToolContext` with
`working_dir`, `resolve_path` and `path_guard` of the other computer, and no agent or session. It is
made there with the same `options` as here: **a key or password in them goes to that computer.** A tool that
needs one is better `"here"` or `"here_with_files"`.

A tool that runs here gets only files of here: `context.resolve_path` raises `ValueError` for a path of the other
computer. Say `"here_with_files"` and declare the argument, and it gets a copy.

A tool that runs here finds the place in `context.hands`, which is `None` for a creature that works
on this computer:

| | |
|---|---|
| `hands.place.label` | The name people see |
| `hands.folder` | The working folder there, as text |
| `await hands.brought(path)` | A copy here of a file there |
| `await hands.put_given(path)` | Where a file of here lies there after it was taken over |

`context.working_dir` is then an empty folder of KT's own, never the project.

### Tools that need a UI renderer

A tool that only makes sense while a client can draw its UI (a widget
renderer such as `kt.app` or a package's own renderer id) declares it in
`requires_renderers`:

```python
class ShowBoardTool(BaseTool):
    requires_renderers = frozenset({"mypkg.board"})
```

While no attached output reports every listed renderer, the tool is hidden
from the model: it is left out of the native tool schemas and of every
prompt section that names tools (`## Available Functions`, `## Function
Documentation`, `## Tool guidance`, `{{ tools }}`). When a client attaches
or detaches and the visible tool set changes, the model hears of it beside its newest
message, with the next request. The tool stays
registered, so a call that races a detach still reaches it; return a text
fallback in that case.

A tool that is useful without the UI, but whose `prompt_contribution()` is
about drawing, stays visible and declares `guidance_renderers` instead: only
the guidance is left out while none of the listed renderers is attached.

### Media in tool results

An `ImagePart` shows the model a picture. A `FilePart` with the `path` of a sound or a video, or with its bytes in
`data_base64` and its `mime`, plays it to a model that takes it, and gives others its length, loudness and
pictures: a spectrogram of the sound, or some from the video. `start` and `seconds` choose a part.

A tool that returns `ImagePart` / `FilePart` media declares a
`MediaPolicy` (`kohakuterrarium.modules.tool.media_policy`) with three
independent switches:

- `persist` (default `True`): inline `data:` images and the bytes of sounds and videos are copied into the
  session's artifact store and listed under "Saved artifacts". With
  `persist=False`, nothing is written and the part travels through as-is.
- `pinned` (default `True`): the preview stays visible under the tool
  block. `pinned=False` folds the preview into the block's expandable body.
- `inline_fallback` (default `False`): retain inline image bytes when storage
  is absent or fails. Otherwise, persistence failures produce text placeholders.

```python
from kohakuterrarium.modules.tool.media_policy import MediaPolicy


class ScreenshotViewer(BaseTool):
    media_policy = MediaPolicy(persist=True, pinned=False, inline_fallback=True)
```

A single result can override the class default through
`ToolResult(metadata={"media_policy": {"persist": True}})`; only the keys
it names change. The built-in `read` tool returns a snapshot of the validated
image bytes using the policy above. The executor stores it as a session artifact
when possible; otherwise, it stays inline. Deleting or overwriting the source
file does not change the earlier tool result. The preview still folds away.

Tools that intentionally expose live files can return a `file://` URL
(`Path(...).resolve().as_uri()`). The provider rereads it at send time, and the
web UI serves it through `GET /api/files/raw?path=…`; its availability and content
remain the tool's responsibility.

Testing:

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

## Inputs

Contract (`kohakuterrarium.modules.input.base`):

- `async start()` / `async stop()`
- `async get_input() -> TriggerEvent | None`

`None` means that there is nothing at the moment, and the agent asks again. When nothing
more will come, set `self.exit_requested = True` before returning it: the agent finishes
and stops.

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

Config:

```yaml
input:
  type: custom
  module: ./inputs/line_file.py
  class: LineFileInput
  options:
    path: ./tasks.txt
```

## Outputs

Contract (`kohakuterrarium.modules.output.base`):

- `async start()`, `async stop()`
- `async write(content: str)`: complete message
- `async write_stream(chunk: str)`: streaming chunk
- `async flush()`
- `async on_processing_start()`, `async on_processing_end()`
- `def on_activity(activity_type: str, detail: str)`: tool/subagent events
- optional `async on_user_input(text)`, `async on_resume(events)`
- class attribute `supports_interactive`: `True` when a person at this output can
  answer questions (approvals, `ask`). Time limits then stand still while a
  question is open. `False` means nobody can answer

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

Config:

```yaml
output:
  type: custom
  module: ./outputs/discord.py
  class: DiscordWebhookOutput
  options:
    webhook_url: "${DISCORD_WEBHOOK}"
```

Or as a named side-channel (main output stays stdout, tools can route here):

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

## Triggers

Contract (`kohakuterrarium.modules.trigger.base`):

- `async wait_for_trigger() -> TriggerEvent | None`
- optional `async _on_start()`, `async _on_stop()`
- optional class attrs: `resumable`, `universal`
- if `resumable`: `to_resume_dict()` / `from_resume_dict()`

Minimal timer:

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

Config:

```yaml
triggers:
  - type: custom
    module: ./triggers/timer.py
    class: TimerTrigger
    options: { interval: 60 }
    prompt: "Check the dashboard."
```

Every registered trigger learns its host through
`bind_host(creature_id, agent_name, agent)`. The trigger manager calls it
when the trigger is added (from config, at runtime, by a setup tool, or on
resume) and again whenever the host identity changes. The default stores
`self.host_creature_id`, `self.host_agent_name` and a weak reference to
the agent, readable as `self.host_agent` (`None` once the agent is gone).
`host_creature_id` is the engine creature id when a Terrarium hosts the
agent, and the agent's config name for a solo agent; two creatures built
from the same config get different ids. Use it for per-creature keys such
as cursors. An override should call `super().bind_host(...)`.

`universal: True` marks the class as setup-able by the agent. Fill in `setup_tool_name`, `setup_description`, `setup_param_schema`, and (optionally) `setup_full_doc` on the class; declare an entry under `tools:` with `type: trigger` and `name: <setup_tool_name>` in the creature config. The framework wraps the class as a tool named after `setup_tool_name`, and calling it installs the trigger in the background via the agent's `TriggerManager`.

## Chat apps

A chat app lets people talk to a creature from outside KT: from
Discord, Telegram or your company's chat. At present a [Gems](gems.md) can be reached
this way. Your class speaks the protocol of the app; KT does the rest: who is heard,
messages that come close together, what goes to which place, and that nothing is lost
or sent twice when the connection breaks or KT restarts.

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

`steps` is what the page shows to somebody who has no bot yet, one sentence
each, with links and bold text in Markdown. `steps_i18n` holds the same
sentences in other languages, by locale (`zh-TW`); without the user's language
the page shows `steps`.

A `ChatRefused` can speak the user's language too: `key` names a sentence in `errors_i18n`, by
locale and then by key, where `{name}` stands for one of its `values`. Without that language or
key the page shows the English sentence.

```python
class MyChat(ChatApp):
    errors_i18n = {"zh-TW": {"token": "不認得這個 token。[在這裡]({page})再複製一次。"}}

    async def check(self):
        page = "https://chat.example.com/bots"
        raise ChatRefused("The token is wrong.", "Copy it again.", key="token", values={"page": page})
```

- `receive()` connects and yields messages. Yield `Connected()` after every new
  connection: KT then reads with `history()` what it missed. It may also yield
  `Typing(place, author_id)`, so that KT waits for somebody who is still writing, and
  `Moved(place, to)` when a place has got another id.
- `send()` returns the id of the message. Raise `ChatRefused(message, fix)` when the
  user has to do something, `MessageRefused(message)` when the app will never take this
  one message, and `NotNow(message, again_in=...)` when it takes nothing at present; without
  a time KT tries again after the next message from that place, or when you yield
  `Reachable(place)`. What waits is kept, also over a restart: the page shows how much and
  your `message` (with `key` as above), the creature is told, and short texts that waited go
  out as one. Any other error means that
  the message may have arrived: KT looks for it with `history()` before it sends it
  again. `key` stays the same for the same message.
- `message.last` and `message.last_at` are the last message of somebody who is heard there and
  its time, for an app that takes answers only for a while. For one that takes a last message
  from the bot there: `message.interim` says that the answer is still to come, and
  `message.if_last` holds words to put below the text, because more waits in KT.
- `history()` is optional. Without it a message whose arrival is unclear is sent again, and
  without `confirms` as well the user is told that what is written while KT is off is lost.
- `confirms = True` is for apps that keep a message until the bot confirms it: KT asks
  `receive()` for the next event only when it has stored the last one, so confirm a
  message when your generator goes on after its `yield`.
- An app that does not tell who owns the bot leaves `owner_id` empty. The owner is then
  the first one who sends the bot the code that KT shows. `pair_url` is a link that does
  so, with `{code}` in it; write `pair_link(code)` when your app has to make that link.
- A token of several parts: `token_parts = ("App ID", "Secret")`. KT asks for each and gives
  you them joined with `:`.
- `ids_differ = True` is for an app in which a person has another id in every group. The owner
  then links a group by writing a short code of KT to the bot there.
- `message.speaker` is set when the words are the user's, written in KT. Set
  `shows_user = False` when your app cannot show them.
- `private_place(owner_id)` opens the chat with the owner alone, for an app in which a
  bot may write first. KT greets the owner there when the bot is linked.
- Optional: `describe(place)` (its name, and `alone=True` when only the owner reads
  it), `fetch(file)`, `portrait()` (the bot's picture, so that the creature can see how it
  looks there), `typing(place)`, `file_limit`, `files_limit`, `upload_limit`, and
  `caption_limit`, the longest text in one message with files.
- The token is in KT's key store. Never write it to a log or a file.

### Emoji, stickers and reactions

Put the name of an emoji, sticker or picked GIF into `text` and the thing itself into
`symbols`. KT loads each picture once with `picture(symbol)`, makes it small and shows it
to the creature when it is not in the conversation already; a name alone is enough when
there is no picture (`ref=None`).

```python
from kohakuterrarium.modules.chat_app import ChatSymbol, replace_tokens

wave = ChatSymbol(":wave:", key="emoji/7", ref={"url": "https://chat.example.com/e/7"})
ChatMessage(
    id="8", place="garden", author_id="u1", author="Eve",
    text="hi :wave:", at=time.time(), symbols=(wave,),
)
```

- `picture(symbol)` loads from the servers of the app only. Without it KT calls `fetch()`.
  `explain(symbol)` says what a symbol shows, for a model that sees no pictures.
- `symbols(place, seen)` returns those the bot can write there, or `None` as long as you
  do not know. The creature gets their names. In `send()` turn the names into the codes of
  the app: `replace_tokens(text, {":wave:": "<wave:7>"})` leaves code and links alone.
  Yield `SymbolsChanged()` when there are others.
- `react(place, message, emoji)` puts an emoji, or the name of a symbol, on a message.
  Yield `Reacted(place, message, author_id, text)` when somebody does it; the creature
  reads it with the next message.

### What is possible in your app

A creature learns with the first message from your app what can be done there, in one
short line, and nothing more as long as the user stays there. The line is made from what
your class declares:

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

- `can` holds the abilities that have the same name in every app: `FILES` (without it a
  file is only named), `REACT` for `react()`, and `REPLY`, a message that answers another
  one: its id is `message.reply_to` in `send()`. Send the words without it when that
  message is gone.
- `STREAM` is for an app that can show an answer while it is written: KT calls
  `write(place, message, draft)` with the text so far, about every half second. Return an id
  for it, which is `draft` in the next call, or `""` when that place cannot do it. Every text
  begins with the one before. `send()` with `message.draft` completes the answer; KT calls it
  also when the answer breaks off.
- `actions` are your app's own. The second text says when to use it, in half a sentence;
  the creature reads the arguments when it looks the action up. `optional` names those
  that may be left out. KT checks names and arguments before it calls `act()`, whose
  answer the creature reads.

For tests, `kohakuterrarium.testing.chat_app` has `FakeChatApp`, a whole chat app in memory, and `FakeChat`, the
people and places in it.

## Voice services

A service that writes down what the user says, that reads aloud, or both. KT has the microphone,
the choice in Settings, the names, the cutting of long recordings and the queue of what is read;
your class only asks its service. How it looks for the user: [Voice](voice.md).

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

| Of `heard` | What it is |
|---|---|
| `sound.data` | The recording as a WAV file: 16 kHz, one channel, 16 bit. `sound.samples` are its numbers, `sound.seconds` its length. |
| `model` | The `id` of the model that was chosen. |
| `words` | Names that may be said, the likeliest first, at most 200. Give them to the service in whatever way it takes them: they decide whether a name is written right. |
| `language` | The spoken one, such as `zh-TW`; empty when the service has to find out. English words may stand in every language. |
| `caller` | Whose KT it is, for a service with a key of each account: `caller.user_id`. |

- A recording longer than `longest_s` comes in parts, cut where nobody speaks.
- Raise `VoiceError(text, code)` for what the user can repair: `no_key`, `bad_key`, `too_many`,
  `too_long`, `unreachable`. The recording stays, and the user can try again.
- Give the text as the service wrote it: KT sets the gaps between Chinese and Latin letters and
  turns simplified into traditional characters, or the other way, as the page is.
- `models` and `voices` run in a thread and may read files. Make no request there.

## Sub-agents

Sub-agents are defined by `SubAgentConfig` (a config dataclass); you rarely subclass `SubAgent` directly. The usual pattern is to ship a Python module exporting a config object:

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

Config:

```yaml
subagents:
  - name: specialist
    type: custom
    module: ./subagents/specialist.py
    config: SPECIALIST_CONFIG
```

For many specialists, a Python module is unnecessary. Inline the same config in
YAML by omitting `module` and `config`:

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

To hand work to a different framework or to an agent of your own, write a tool that runs it, or add it as an [external creature](external-creatures.md). See [concepts/modules/sub-agent](../concepts/modules/sub-agent.md).

## Packaging custom modules

Drop them inside a package:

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

`kohaku.yaml`:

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

Now other configs can reference `type: package` and the framework pulls the class from `my_pack.tools.my_tool:MyTool`.

See [Packages](packages.md).

## Testing custom modules

Build a real agent whose model is a script, and hand your module in, as in the [test of the tool](#tools) above. `Agent.build` takes `tools=[...]`, `plugins=[...]`, `subagents=[...]`, `outputs={"name": ...}` and `input_module=`; a trigger you test alone, with `await trigger.wait_for_trigger()`.

The [testing helpers](../reference/python.md#testing) have a model that answers from a script, a recorder of outputs and
of events, a clock you move by hand, a chat app in memory and an outside agent that follows a script.

## Leave the others their turn

All creatures of a process share one event loop. Long work belongs behind an `await`; a function
that blocks goes into a thread:

```python
async def _execute(self, args, **kwargs):
    found = await asyncio.to_thread(self.index.search, args["query"])
    return ToolResult(output=found)
```

When a module or plugin does something that costs the others, KT goes on without it and names it
with its package:

| What the code does | What happens |
|---|---|
| Runs or sleeps without an `await` | After 3 seconds within a minute the conversation says who holds everything up. After 60 seconds the call is [ended](serving.md#when-the-server-stops-responding), after 10 minutes if it waits in one call. |
| An input that returns at once every time | It is asked more slowly, and the next event waits for the one before. The log names it. |
| An output that raises | The conversation says so once; the other outputs get everything. |
| `pre_llm_call` that adds the same text with every request | The conversation says so once. For text the model should always have, use [`get_prompt_content`](plugins.md#prompt-contributions). |

## Troubleshooting

- **Module not found.** `module:` paths are relative to the creature folder. Use absolute paths if that's ambiguous.
- **Tool isn't in the prompt.** Check `kt info path/to/creature`. The tool is probably silently rejected; confirm the YAML `class:` value matches the actual class name in the module. (The YAML key is `class`, not `class_name`; plugins also accept `class_name` for back-compat, but tools/inputs/outputs/triggers/sub-agents require `class`.)
- **Trigger doesn't resume.** Set `resumable = True` on the class and implement `to_resume_dict()`.

## See also

- [Plugins](plugins.md): for behaviour at the *seams* between modules (pre/post hooks).
- [Packages](packages.md): shipping modules for reuse.
- [Reference / Python API](../reference/python.md): `BaseTool`, `BaseInputModule`, `BaseOutputModule`, `BaseTrigger`, `SubAgentConfig`.
- [Concepts / modules](../concepts/modules/README.md): one page per module.
