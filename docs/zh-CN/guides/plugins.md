---
title: 插件
summary: 插件既挂在运行时事件上，也能贡献提示词文本：各自挂在哪里、怎么组合，以及什么时候该用。
tags:
 - guides
 - plugin
 - extending
---

# 插件

这一页给想在模块*之间*加上行为、又不想改动任何模块的人看。

插件修改的是控制器、工具、子代理与 LLM 之间的连接方式，而不是模块本身。插件是一个类 `BasePlugin`：它挂在运行时事件上（LLM 调用前后、工具分派与运行前后、子代理运行、压缩、中断等），也可以往系统提示词贡献文字。

概念先读：[插件](../concepts/modules/plugin.md)、[用法模式](../concepts/patterns.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 为运行中的一只生物开关插件、改它的选项 | 会话的 **设置** → **工具与插件** | `/plugin` | |
| 每个新会话的默认 | 设置 → **工具与插件** | | |
| 为运行中的一只生物关掉某个工具 | 会话的 **设置** → **工具与插件** | `/module` | |
| 写进生物本身 | **Studio** → 该生物 → **习惯** | | 生物设置的 `plugins:` |
| 安装包里的插件 | **资源库** → **浏览** | | `kt install @<name>` |

<a id="什么时候该写-plugintool-或-module"></a>

## 该写插件、工具还是模块

- *工具*是模型叫名字就能用的东西。
- *模块*（输入、输出、触发器、子代理）是一整块运行期的界面。
- *插件*是在它们*之间*运行的规则，例如拦下危险的调用、计算用量、加上提示词、找出相关的记忆。

如果你的需求是“每次在 X 前后，都做 Y”，答案几乎总是插件。

<a id="prompt-贡献"></a>

## 提供提示词

做法：

- 继承 `BasePlugin`。
- 设置 `name`、`priority`（数字越小，在插件贡献中越靠前）。
- 实现 `get_prompt_content(context) -> str | None`。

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

文字可以在生物运行时改变。KT 在每次请求前询问，模型会在最新消息旁读到新的版本；插件不必通知任何人。每次请求都不同的文字，例如时间，请改用 `context.inject_message_before_llm("user", text)`。

提示词聚合器依 priority 收集这些贡献，放进系统提示词的 `## Plugin contributions` 位置，父代理和子代理都一样。工具列表、工具指引、skills、团队和运行方式这些区段属于框架，不是插件，见 [提示词聚合](../concepts/impl-notes/prompt-aggregation.md)。

教模型一种回答形式的插件（行内组件、整页应用），改为实现 `presentation_contribution(context) -> str | None`。这些内容依 priority 收集进 `## Presenting your answer`，紧接在生物的基础提示词之后；没有插件返回内容时，这个区段不存在。内容取决于连着的客户端能画什么时，把那些 renderer id 列在类属性 `prompt_renderers`（`frozenset({"kt.ui"})`）：其中一个出现或离开时，KT 会重新询问，和用 `requires_renderers` 限制的工具一样，并在最新消息旁把差异告诉模型。

工具本身也可以通过 `prompt_contribution()` 贡献短的提示词指引，汇整进 `## Tool guidance` 区段，和插件无关。

`priority` 越小越早运行，用它把插件排到正确的位置。

## Lifecycle hook

继承 `BasePlugin`，并实现以下任意 hook。`pre_*`、`post_*` 与 `on_*` 除非另外注明都是 async，其他不是。

| Hook | 写法 | 效果 |
|---|---|---|
| `on_load(context)` | Agent 启动时初始化 |（无）|
| `on_unload()` | 停止时清理 |（无）|
| `on_disable()` | 同步；运行期停用生效后调用 | 在这里放掉插件占用的东西。KT 不会等你清理完：之后重新启用时的 `on_load` 可能更早开始，顺序要自己处理，并在 `on_unload` 里等它做完 |
| `keeps_awake()` | 同步；返回 `bool` | [闲置的进程](serving.md#让生物在自己的进程里运行)现在结束的话，是否会错过或失去插件的什么。它的 task 与触发器会自动算进去；线程、程序和连接由它说明 |
| `should_apply(context)` | 返回 `bool` | 依 Agent 或模型动态决定是否适用 |
| `pre_llm_call(messages, **kwargs)` | 返回 `list[dict] \| None` | 取代送往 LLM 的消息。请加在最后，[不要加在开头](../reference/plugin-hooks.md#llm-hooks) |
| `post_llm_call(messages, response, usage, **kwargs)` | 返回 `str \| None` | 改写助手最后的文字 |
| `pre_tool_dispatch(call, context)` | 返回改写后的调用，或 raise `PluginBlockError` | 在交给 executor 之前，改写或否决解析出的工具调用 |
| `pre_tool_execute(args, **kwargs)` | 返回 `dict \| None`；或 raise `PluginBlockError` | 取代参数或阻挡调用 |
| `post_tool_execute(result, **kwargs)` | 返回 `ToolResult \| None` | 取代工具结果 |
| `pre_subagent_run(task, **kwargs)` | 返回 `str \| None` | 取代子代理的任务文字 |
| `post_subagent_run(result, **kwargs)` | 返回结果或 `None` | 取代子代理结果 |
| `contribute_commands()` | 返回 `dict[name, BaseCommand]` | 加入控制器的 `##command##` 处理器 |
| `contribute_termination_check()` | 返回 callable 或 `None` | 参与决定这次运行是否该停止 |
| `get_tool_visibility(context)` | 返回 `ToolVisibility \| None` | 限制模型看到的工具目录，包括原生 schema 与提示词（`allowed_tools` / `allowed_subagents`，`None` 表示不限制；`hidden_tools` 只隐藏指定的工具） |
| `contribute_tools()` | 返回 `list[BaseTool]` | 加入插件启用期间存在的工具 |
| `contribute_subagents(folders)` | 返回 `list[SubAgentConfig]` | 加入子代理，也可以依 Agent 工作的项目而定 |
| `contribute_user_commands()` | 返回 `dict[name, UserCommand]` | 加入给用户的斜线命令 |
| `runtime_services(context)` | 返回 `dict[str, Any]` | 通过 `ToolContext` 提供工具可以使用的东西 |
| `get_prompt_content(context)`、`presentation_contribution(context)` | 返回 `str \| None` | [提示词贡献](#提供提示词) |
| `doc_topics(context)`、`doc_topic(topic, context)` | 返回 `list[str]`；`str \| None` | [文档主题](#文档主题infoprefixtopic) |
| `on_call_end(call)` | 返回 `StopTurn \| None` | 每次工具或子代理调用之后；`StopTurn(reason)` 结束这一轮 |
| `on_request()` | 返回 `StopTurn \| None` | 每次请求模型之前，子代理的也一样；`StopTurn(reason)` 改为结束这一轮 |
| `on_compact_start(context_length)` | 返回 `bool \| None` | 压缩之前；`False` 阻止这一次 |

`pre_tool_execute` / `post_tool_execute` 收到的关键字参数包含 `tool_name`、`tool`（工具实例），在主代理中还有 `job_id` 与 `context`。请一律接受 `**kwargs`；之后可能加入新的关键字。

只是通知的回调（不看返回值，也改不了内容）：

- `on_agent_start`、`on_agent_stop`
- `on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`
- `on_session_attach`
- `on_compact_end`

只想在某些 Agent 或模型上使用时，写 `applies_to = {agent_names: [...], model_patterns: [...]}` 就好，不必写程序判断。

### 插件的设置

配置里的 `options:` 会成为 `__init__` 的参数。要让 KT 检查这些值，并显示在会话的**设置** → **工具与插件**和 Studio 里生物的**习惯**中，就在 `option_schema()` 里列出来：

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

- `type` 可以是 `string`、`int`、`float`、`bool`、`enum`（加上 `values`）、`list`（加上 `item_type`）或 `dict`；`min`、`max` 是数字的范围，`label` 是给用户看的名称，`doc` 是旁边的说明文字。包可以带上它们的[其他语言](packages.md#其他语言的选项)。
- 清空的选项会回到它的 `default`。一段文字（列表里的也一样）最多 256 个字符，除非写了 `max_length`。
- hook 里读 `self.options["most"]`，生物运行中改的值就会从下一次调用生效。由选项计算出来的东西放进 `refresh_options()`，每次修改后都会运行。
- 配置里的值不对时，构建生物就会出错：`'most' must be an integer`。

### 列表里怎么显示插件

`listed` 决定插件在列出或开关插件的每个地方怎么出现：设置、聊天的右栏、Studio、手机、ktui 与 `/plugin`。

| `listed` | 显示成 |
|---|---|
| `True`（默认） | 自己一项 |
| 一个名称，例如 `"Weather"` | 写同一个名称的插件合成这个名称的一项，里面各有一个开关 |
| `False` | 不显示：没有东西要用户决定的插件 |

```python
class Forecast(BasePlugin):
    name = "forecast"
    listed = "Weather"
    group_order = 1
    settings_at = "ext:my-weather/stations"
```

- `group_order` 决定这一项里开关的顺序，小的在前。
- `settings_at` 写设置页里有这个插件所需东西的那一节，KT 的或包加上的都可以，也可写成 `section/card`；这一项会有一个打开它的按钮。
- 不列出只是不显示。配置、`/plugin enable <name>`、`/module show <name>` 和 API 照样认得它；生物自己的配置写到的插件，Studio 都会显示。
- 包可以在 `kohaku.yaml` 的条目写同样三个 key，以那里写的为准。那里有 `gone` 或 `replaced_by` 的插件不会列出。manifest 里不列出的，Library 与 `kt extension` 也不显示。
- `standing()` 返回一个词，说明插件现在为它的生物做什么。KT 有对应文字时就会显示。
  插件用 `get_tool_visibility()` 对模型隐藏的工具，上方也是这段文字；没列出的插件，它隐藏的工具不显示。

KT 自己的插件里，`computer` 与 `browser` 是一项，`sandbox` 与 `budget` 各一项。`permgate`、`compact.auto`、`repeat_guard`、`goal`、`persistent`、`gems`、`ui.apps`、`ui.declarative` 与 `ui.view` 不列出。

### 插件的持久状态

`context.get_session_state(key)` / `set_session_state(key, value)` 保存会话里所有生物共享的状态。团队分布在几台机器上时，每台机器各存一份；用户始终允许的工具（`permgate`）由 KT 保持一致。

要在恢复会话后仍然存在的状态，用 `context.get_state(key)` 与 `context.set_state(key, value)`。写入的内容只属于这个生物名称与这个插件名称，即使多只生物共享一个会话存储。没有连上 store 时，读取返回 `None`，写入不做任何事。

值必须是单纯的数据：文字、数字、列表、字典，也可以是集合、日期、路径与 numpy 数组。自己的类的对象无法读回，请存它的字段。

会话在另一台机器上打开时，这些状态会一起过去。其中的路径或进程编号在那里可能没有意义，或者指向别的东西：使用之前先确认它是你的。

会话的分支会得到这些状态的副本。以 `not-in-forks:` 开头的 key 只留在原本的会话，适合用来指向只有一份的东西。

较旧的会话对整个 store 只有一份依插件与 key 的记录。没有属于这只生物的记录时，读取仍会返回那个旧值。写入不会动到旧记录；明确存下的 `None` 也会盖过它。旧记录没有写明原本属于谁，所以已被另一只生物覆盖的值无法自动找回。

### 贡献工具

`contribute_tools()` 返回属于这个插件的工具实例，每个插件实例只调用一次。插件加载或启用时，这些工具加入 registry、executor 与系统提示词；停用或删除时离开；再次启用会恢复同一批实例。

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

名称已被占用（设置里的工具，或另一个插件的工具）时会抛出 `PluginToolConflictError`，加载或启用失败，registry 不变。贡献的工具可以声明 `requires_renderers`，在能画出它界面的客户端连上之前保持隐藏（见[自定义模块](custom-modules.md#需要-ui-渲染器的工具)）。

### 文档主题（`info("prefix:topic")`）

插件可以通过 `info` 提供自己的文档。设置 `doc_prefix`，并实现 `doc_topics` 与 `doc_topic`；`info("<prefix>:<topic>")` 会返回该主题，原生的 `info` 工具与文字格式的 `info` 命令都一样。`info("<prefix>:")` 列出所有主题；不认识的主题会返回错误，并附上列表。

```python
class GlossaryPlugin(BasePlugin):
    name = "glossary"
    doc_prefix = "gloss"
    TERMS = {"creature": "A configured agent.", "terrarium": "The runtime engine."}

    def doc_topics(self, context):
        return list(self.TERMS)

    def doc_topic(self, topic, context):
        return self.TERMS.get(topic)  # None 表示没有这个主题

    def get_prompt_content(self, context):
        return "Project terms: call `info` with `gloss:<term>` for a definition."
```

- 前缀是小写：一个字母，接着是字母、数字、`_`、`.` 或 `-`（最多 32 个字符）。不合规则的前缀会被忽略并记录警告。
- 只有启用且适用的插件拥有前缀。两个插件用同一个前缀时，依 priority 先运行的那个拥有它。
- 在你自己的提示词内容里告诉模型这个前缀：`info` 不会自己列出插件主题。用它把很少需要的参考资料移出一直加载的提示词；`ui.declarative` 就只写出较少用的组件名称，属性则以 `ui:<name>` 提供。

### 固定上下文（pinned context）

`context.pin_message(key, role, content)` 把一条消息放在每次模型请求的系统提示词之后。`role` 是 `"user"` 或 `"system"`；`content` 是字符串或内容片段的列表，所以可以带图片。同一个 key 再次 pin 会原地取代，`context.unpin_message(key)` 删除它。

固定消息不在对话历史里：

- 压缩不会摘要或丢弃它们；压缩后的顺序是系统提示词、固定消息、摘要、近期轮次；
- edit、regenerate、rewind、切换分支与 `/clear` 都会保留它们，这些操作使用的消息索引也不计入它们；
- 它们存在 session state 中，恢复时与在复制出的会话里各恢复一次；
- fork 出来的子代理与旁支对话会继承它们，作为父代理上下文的一部分。

每次请求都会发送固定消息，所以内容要短；对话进行中时，已发送请求的固定消息保持原样：文字的固定消息新增、改变或删除时，模型在最新一条消息旁边读到，固定消息本身在下一次压缩时才改变。带图片的固定消息有改变时会重新构建系统提示词。

```python
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.plugin.base import PluginContext


class Persona(BasePlugin):
    name = "persona"

    def __init__(self, picture: str):
        super().__init__()
        self.picture = picture          # 网址或 data: URL

    async def on_load(self, context: PluginContext) -> None:
        self.ctx = context

    async def on_agent_start(self) -> None:
        self.ctx.pin_message(
            "persona",
            "user",
            [TextPart(text="This is your appearance."), ImagePart(url=self.picture)],
        )
```

## 示例：tool guard

阻挡危险的 shell 命令。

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

设置：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf /", "dd if=/dev/zero"]
```

抛出 `PluginBlockError` 会中止该操作，错误消息会成为工具结果。
模型会读到它，该轮会继续，即使这一次的调用全部被阻挡。
默认开启的 `repeat_guard` 会在同一个调用被拒绝 10 次、且其间没有任何成功的调用时结束
该轮（选项 `repeat_refusals`）。每次都改变参数的模型不会因此停下；需要时请设置
`max_iterations` 或 `termination.max_turns`。

插件也可以自己结束该轮：在 `on_call_end` 返回 `StopTurn(reason)`。用户会看到原因，Agent
等待下一个输入。请见 [hook 参考](../reference/plugin-hooks.md)。

要拦下的是下一次请求本身时，在 `on_request` 返回它。`context.cost()` 会说会话到目前花了多少，含子代理；`context.team_cost()` 会说它生出的生物花了多少；`context.counted_apart` 是原来那只和各芽体的名字，它们花的钱两边都不含。写在 `kept_by_creature` 里的选项留在生物那里：子代理里的那份插件拿不到。

## 示例：token accounting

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
        return None   # 不改写回应
```

## 示例：插件自己的模型与文件

`examples/plugins/turn_journal.py` 为每一轮写一行，每个项目一个文件。它读 `context.conversation()`，问 `context.background_model()`，用 `context.record_usage("journal", usage, llm)` 报告 Token，并写在 `context.data_dir()` 下面。见[插件可以向生物要什么](../reference/plugin-hooks.md#插件可以向生物要什么)。

## 示例：seamless memory（在插件里用 agent）

做一个 `pre_llm_call` 插件，先取回相关的历史事件，再把它们加在最新消息后面：要让模型留着的用 `self.ctx.add_slip(text)`，只给这次请求的就附加一条 `user` 消息。放在 messages 开头会让供应商对整个对话的缓存失效。你甚至可以调用一个小型嵌套 Agent 来判断哪些内容相关：用 [`self.ctx.build_agent()`](../reference/plugin-hooks.md#生物旁边的代理) 做出来，会话就会留下它做了什么。可参考 [concepts/python-native/agent-as-python-object 概念](../concepts/python-native/agent-as-python-object.md)。

## 内置运行时插件

跨越各模块的事项都做成普通插件。它们在框架里没有特殊地位，用的是和你的插件相同的 hook。完整参考：[内置插件](../reference/builtin-plugins.md)。

| 名称 | 类型 | Hook | 用途 |
|---|---|---|---|
| `sandbox` | 插件 | `pre_tool_execute`、`runtime_services` | 硬性的能力限制：文件读写范围、网络允许列表、子进程的 syscall 等级。能力配置文件（`PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL`）加上各轴的覆盖。运行中就能重新设置。 |
| `budget` | 插件 | `pre_llm_call`、`post_llm_call`、`pre_tool_execute`、`post_tool_execute`、`pre_subagent_run`、`get_prompt_content` | 多轴的预算计数与运行（轮次、工具调用、时间）。各轴写在 `options` 下。 |
| `repeat_guard` | 插件 | `pre_tool_execute`、`post_tool_execute`、`on_call_end`、`on_event` | 默认打开。同一个调用被拒绝 10 次后结束这一轮（选项 `repeat_refusals`）。同一个工具调用以相同参数、相同错误连续失败 3 次后（选项 `repeat_failures`）阻挡它，直到参数改变或新的一轮开始。 |
| `persistent` | 插件 | `contribute_tools`、`contribute_user_commands`、`get_prompt_content`、`on_turn_end` | 默认打开。`/persistent on` 让 Agent 做到任务完成为止：模型用 `wake_later` 安排自己何时醒来；后台工作在运行而没有安排时，由插件唤醒它。见[参考](../reference/builtin-plugins.md#persistent)。 |
| `permgate` | 插件 | `pre_tool_execute`、`on_load` | 工具调用由用户审批：把确认送到输出汇流排并等待回复。 |
| `compact.auto` | 插件 | `post_llm_call`、`on_load` | LLM 调用的 Token 用量高时触发上下文压缩。 |
| `ui.apps` | 插件 | `contribute_tools`、`presentation_contribution` | 默认打开。加入 `canvas`：聊天旁边的网页、文档、代码与图片。见[聊天小工具](chat-widgets.md)。 |
| `ui.declarative` | 插件 | `presentation_contribution`、`pre_llm_call` | 默认打开。行内 UI：Agent 在回答里写出表格、图表、示意图与控件。见[聊天小工具](chat-widgets.md#行内-ui)。 |
| `ui.view` | 插件 | `contribute_tools` | Agent 提出对网页某个视图的修改，由你应用。见[参考](../reference/builtin-plugins.md#uiview)。 |
| `computer` | 插件 | `contribute_tools`、`contribute_user_commands`、`get_tool_visibility`、`runtime_services`、`get_prompt_content`、`pre_llm_call` | 默认打开；在设置里打开一个地方之前什么都不显示。给生物工作用的桌面。见[电脑操作](computer-use.md)。 |
| `browser` | 插件 | `contribute_tools`、`runtime_services`、`pre_tool_execute`、`get_prompt_content` | 给生物用的浏览器。见[浏览器](browser.md)。 |
| `goal` | 插件 | `contribute_user_commands` | `/goal`：跨越许多轮的任务。KT 会自己加入。见 [驱力与 /goal](goal.md)。 |
| `gems` | 插件 | `contribute_tools`、`get_tool_visibility`、`get_prompt_content` | 让生物成为 [Gems](gems.md) 的部分。KT 会自己加入。 |
| `auto-compact` | 插件包 |（无）| 展开为 `compact.auto`。唯一的内置运行时插件包。 |

在生物里使用：

```yaml
default_plugins: ["auto-compact"]
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      backend: auto                # 或 "audit"：只记录，不阻挡
      network_allowlist: ["api.example.com"]
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      # walltime_budget: [300, 600]
```

或在每个子代理上使用：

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

内置子代理已经有 `budget`：`explore`、`critic` 与 `fork` 会收到收尾的提醒，其他的使用上面的选项和 `auto-compact`。完整说明见[子代理指南](sub-agents.md)。

## 实例：为什么 `sandbox` 是插件，不是框架功能

安全限制是许多框架会做进核心的事。KohakuTerrarium 把它做成普通插件。要看框架与插件的界线在哪里、为什么精简的框架行得通，sandbox 是最清楚的例子。

### sandbox 做了什么

Sandbox 为 Agent 声明一个**能力配置文件**：

| 配置文件 | 文件读取 | 文件写入 | 网络 | syscall |
|-------------|---------|----------|---------|---------|
| `PURE`      | deny    | deny     | deny    | pure    |
| `READ_ONLY` | broad   | deny     | deny    | fs      |
| `WORKSPACE` | broad   | workspace | allow  | fs      |
| `NETWORK`   | deny    | deny     | allow   | pure    |
| `SHELL`     | broad   | workspace | allow  | shell  |

每一轴也可以单独覆盖（`fs_read: deny`、`fs_write: workspace`、`network: allow`……），插件还接受拒绝列表、网络允许列表，以及一律阻挡的工具名称列表。设置 `backend: audit` 时，违规只记录、不阻挡，适合先看看会碰到什么。

### sandbox 怎么接上

Sandbox 用两个 hook：

- **`pre_tool_execute`**：在每次工具调用之前运行。它检查参数（文件工具的路径，`web_fetch` / `web_search` 的网址），路径被拒绝或网址不在允许列表时抛出 `PluginBlockError`。
- **`runtime_services`**：为每次调用提供一个运行子进程的服务。需要启动子进程的工具（`bash` 等）从 `ToolContext.runtime_services` 取得它，不自己启动。这个服务先运行 syscall 等级的规则，再交给 `asyncio.create_subprocess_exec`。

就这些。框架的工具 executor 完全不认识 sandbox 的意义。它依 priority 对每个插件调用 `pre_tool_execute`；任何插件抛出 `PluginBlockError`，那条消息就成为工具结果。

### 为什么重要

如果 sandbox 是框架功能而不是插件：

- `Agent` 类会带着 sandbox 专用的字段，工具 executor 里会有针对 sandbox 的特例。
- 组合会很困难：sandbox、budget、permgate 各自需要一条特例路径。
- 第三方要放进自己的版本（稽核插件、用 Slack 审批的插件、组织自己的权限系统），就得 fork。
- 运行中重新设置规则需要框架增加新的界面；用插件时，`refresh_options()` 只重建内部的能力结构，下一次 `pre_tool_execute` 就用新的规则。

把 sandbox 放在框架与插件的接缝上，`sandbox`、`budget`、`permgate`、`compact.auto` 就能并存，没有一个在框架里享有特权。它们依 priority 运行，各自返回 `None` 放行，或抛出 `PluginBlockError` 否决。

任何听起来像框架功能、其实是*跨越各处的规则*的事都一样：速率限制、输出过滤、内容审查、稽核记录、成本追踪。它们都不必是框架功能，都该是插件，理由和 sandbox 相同。

## 在运行时管理插件

命令：

```
/plugin list
/plugin enable tool_guard
/plugin disable tool_guard
/plugin toggle tool_guard
```

插件只在 Agent 启动时加载一次；停用和启用不会重新加载它，只是启用时再运行一次 `on_load()`。选项可以在生物运行时更改，在会话的**设置** → **工具与插件**；改过的配置文件从下次启动起生效。

## 工具来源与关闭工具

每个已注册的工具和子代理都带有来源标签，说明是谁把它放进来的：

| 标签 | 来源 |
|------|------|
| `builtin` | 框架工具：配置中声明的内置工具、触发器工具、供应商原生工具，或框架自行注册的工具（`skill`、`send_channel`、`group_*`）。 |
| `package:<pkg>` | 由已安装包 `<pkg>` 提供的 `package` 或 `custom` 工具（`@<pkg>/...` 模块，或位于该包文件夹内的模块文件）。没有任何已安装包认领的 `package` 模块，以其顶层 Python 模块名称作为标签。 |
| `custom:<creature>` | 来自所有已安装包之外的模块文件的 `custom` 工具（例如生物自己的 `custom/` 文件夹）。 |
| `project:<file>` | 项目放在这个文件里的子代理，见[项目的子代理](sub-agents.md#项目的子代理)。 |
| `plugin:<name>` | 插件 `<name>` 通过 `contribute_tools()` 提供的工具。 |
| `mcp:<server>` | 以 `ToolOrigin("mcp", "<server>")` 注册的工具，用于转发到 MCP 服务器的工具。 |
| `runtime` | 从 Python 加入的工具：`Agent.build(tools=...)`，或未指定来源的 `agent.add_tool(tool)`。 |

终端里写成“内置”“插件 browser”“包 demo”这样的字。

`/module` 列出每个工具的来源与状态（`●` 开启，`○` 关闭）。供应商原生工具栏在
*供应商原生工具* 下，一般工具列在 *工具* 下，子代理列在 *子代理* 下。任何一个都可以针对单一 Agent 关闭，
包括插件没有替换掉的工具：

```
/module disable bash
/module enable bash
/module toggle tool/bash
```

被关闭的工具：

- 从模型看到的目录中移除：原生工具 schema 以及每个列出工具的提示词段落。对话进行中时，模型在下一次请求得知，已发送的系统提示词在下一次压缩时改变。
- 模型仍然调用时会被拒绝。调用会返回下列工具错误，工具本身不会执行：
  `The user turned 'bash' off. Use another tool, or ask the user to turn it on with /module enable bash.`
- 以名称保持关闭。被移除后再次注册的工具（插件停用后再启用、以相同名称调用 `add_tool`）仍然是关闭的。
- 会随会话保存，恢复（resume）时在 Agent 执行任何东西之前再次关闭。

这个开关作用于该 Agent 和它的子代理：子代理的 `tools` 只能在 Agent 已开启的工具中再缩小范围。
框架工具（`info`、`skill`、`send_channel`、`group_send`）也可以关闭；`/module`
会显示警告，说明哪些功能会停止运作。`info` 关闭期间，原本需要先读取文档的工具不会被阻挡。

在 Python 中使用 `agent.set_tool_enabled(name, enabled)`、`agent.is_tool_enabled(name)`
与 `agent.disabled_tools`。`agent.registry.get_origin(name)` 返回工具的 `ToolOrigin`。
对 `agent.add_tool` 传入 `origin=ToolOrigin("mcp", "<server>")`（来自
`kohakuterrarium.modules.tool`），即可为你为 MCP 服务器注册的工具加上标签。

## 发布插件

放进包：

<!-- kt-docs: not run: a package of your own -->
```yaml
# my-pack/kohaku.yaml
name: my-pack
plugins:
  - name: tool_guard
    module: my_pack.plugins.tool_guard
    class: ToolGuard
```

用户在自己的生物中启用它：

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_guard
    type: package
    options: { deny_patterns: ["rm -rf /"] }
```

详见 [包指南](packages.md)。

## Hook 的运行顺序

多个插件实现同一个 hook 时：

- 依 `priority` 运行，数字小的先；相同时依设置里的顺序。
- 每个 `pre_*` hook 收到前一个插件返回的值，每个 `post_*` hook 收到前一个插件的结果。返回 `None` 表示保持原值。
- Fire-and-forget hook 全都会运行。
- hook 出错时，那次调用略过这个插件，其他照常；只有 `pre_*` hook 抛出的 `PluginBlockError` 会停止操作。每个 hook 第一次出错会在对话里显示一行；插件加载时出错则是 `kt run` 和网页的警告。每次出错都连同 traceback 写进记录（`~/.kohakuterrarium/logs/`；设 `KT_LOG_STDERR=1` 会显示在终端）。`pre_*` hook 返回的类型和上面的表不同，也算出错。

任何 `pre_*` hook 抛出 `PluginBlockError`，后面的插件都不再运行。

## 测试插件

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

`ScriptedLLM` 照脚本回答；`call_log` 保存每次请求的消息，所以最后一条显示模型在被阻挡之后读到了什么。

## 疑难排解

- **找不到插件的类。** 看 `class` 字段有没有写对：生物设置里 `class_name` 也可以，包的 manifest 只认 `class`。
- **Hook 从来没有运行。** 运行 `kt doctor <生物>`：看起来像 hook 但不是的方法，它会指出来。
- **插件没有作用，对话说它出错了。** 那一行写着 hook 和错误；traceback 在日志里。
- **`PluginBlockError` 抛出了，但调用还是运行了。** 你是在 `post_*` hook 里抛出的。要阻挡，请用 `pre_tool_execute`。
- **好几个插件的先后不对。** Hook 依 `priority` 运行。改它的数字；数字相同时，改 `plugins:` 列表里的顺序。

## 延伸阅读

- [examples/plugins/](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/plugins)：每种 hook 类型各有一个示例。
- [自定义模块指南](custom-modules.md)：编写插件所包围的那些模块。
- [插件 hook](../reference/plugin-hooks.md)：每个 hook 完整的写法。
- [概念：插件](../concepts/modules/plugin.md)：为什么这样设计。
