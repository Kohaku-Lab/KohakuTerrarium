---
title: 插件
summary: 不改生物本身，用插件改变它做事的方式。改东西前先问、额度、沙箱、记忆；KT 自带哪些插件，怎么自己写。
tags:
  - guides
  - plugin
  - extending
---

# 插件

插件改变生物做事的方式，生物本身一个字都不用动：命令执行前先问你，给它定一个美元额度，把它关在一个文件夹里，替它记东西，或者给它一个浏览器。生物运行中就能开关插件、改插件的选项。

你可以用 KT 和各种扩展包自带的插件，也可以自己写：一个 Python 类，站在模型、工具和子代理中间，经过的东西它可以看、改、拒绝，还可以带上自己的工具、命令和提示词文字。

概念入门：[插件](../concepts/modules/plugin.md)、[用法模式](../concepts/patterns.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行、文件 |
|---|---|---|---|
| 给运行中的生物开关插件、改插件选项 | 对话的**设置** → **工具与插件** | `/plugin` | |
| 每个新对话、每个你加进对话的生物的默认值 | 设置 → **工具与插件** | | |
| 给运行中的生物关掉某个工具 | 对话的**设置** → **工具与插件** | `/module` | |
| 写进生物本身 | **Studio** → 该生物 → **插件** | | 生物配置里的 `plugins:` |
| 装包里的插件 | **资源库** → **浏览** | | `kt install @<name>` |

## 内置运行时插件

它们用的 hook 和你自己的插件一样。每个选项见[参考](../reference/builtin-plugins.md)。

| 名称 | 类型 | Hook | 用途 |
|---|---|---|---|
| `sandbox` | 插件 | `pre_tool_execute`、`runtime_services` | 硬性能力限制：文件读写范围、网络白名单、子进程 syscall 级别。能力档位（`PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL`），每个维度还能单独覆盖。可热改配置。 |
| `budget` | 插件 | `pre_llm_call`、`post_llm_call`、`pre_tool_execute`、`post_tool_execute`、`pre_subagent_run`、`get_prompt_content` | 按多个维度记账并执行预算限制（轮次、工具调用、耗时）。各维度写在 `options` 下。 |
| `repeat_guard` | 插件 | `pre_tool_execute`、`post_tool_execute`、`on_call_end`、`on_event` | 默认开启。同一个调用被拒绝 10 次后结束这一轮（选项 `repeat_refusals`）。同一个工具调用以相同参数、相同错误连续失败 3 次后拦下（选项 `repeat_failures`），直到参数改变或开始新一轮。 |
| `persistent` | 插件 | `contribute_tools`、`contribute_user_commands`、`get_prompt_content`、`on_turn_end` | 默认开启。`/persistent on` 让 Agent 一直做到任务完成：模型用 `wake_later` 安排自己下次醒来；有后台工作在跑而没安排任何唤醒时，插件会唤醒它。见[参考](../reference/builtin-plugins.md#persistent)。 |
| `permgate` | 插件 | `pre_tool_execute`、`on_load` | 工具调用前让用户当场确认：把确认请求发到输出总线，等回复。 |
| `compact.auto` | 插件 | `post_llm_call`、`on_load` | LLM 调用的 Token 用量偏高后触发上下文压缩。 |
| `ui.apps` | 插件 | `contribute_tools`、`presentation_contribution` | 默认开启。提供 `canvas`：在聊天旁边放网页、文档、代码和图片。见[聊天小组件](chat-widgets.md)。 |
| `ui.declarative` | 插件 | `presentation_contribution`、`pre_llm_call` | 默认开启。行内 UI：Agent 在回答里直接写表格、图表、示意图和控件。见[聊天小组件](chat-widgets.md#行内-ui)。 |
| `ui.view` | 插件 | `contribute_tools` | 默认打开。你说想看什么，生物就在你的窗口里打开标签页、聊天旁边的关系图或只看错误，可以撤销。见[参考](../reference/builtin-plugins.md#uiview)。 |
| `computer` | 插件 | `contribute_tools`、`contribute_user_commands`、`get_tool_visibility`、`runtime_services`、`get_prompt_content`、`pre_llm_call` | 默认开启；在设置里开启某个位置之前什么都不显示。给生物一个可以干活的桌面。见[电脑操作](computer-use.md)。 |
| `browser` | 插件 | `contribute_tools`、`runtime_services`、`pre_tool_execute`、`get_prompt_content` | 给生物用的浏览器。见[浏览器](browser.md)。 |
| `goal` | 插件 | `contribute_user_commands` | `/goal`：跨很多轮持续进行的任务。KT 自动添加。见[目标](goal.md)。 |
| `gems` | 插件 | `contribute_tools`、`get_tool_visibility`、`get_prompt_content` | 让一只生物成为 [Gems](gems.md) 的那部分功能。KT 自动添加。 |
| `auto-compact` | 插件包 |（无）| 展开成 `compact.auto`。唯一的内置运行时插件包。 |

在生物里使用：

```yaml
default_plugins: ["auto-compact"]
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      backend: auto                # or "audit" to log without blocking
      network_allowlist: ["api.example.com"]
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      # walltime_budget: [300, 600]
```

也可以按子代理配置：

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

`kt-biome` 扩展包里还有更多：`context_files`（读取 `AGENTS.md`、`CLAUDE.md` 和 `.cursorrules`）、`agentic_memory`（另一个 Agent 记住发生过的事，用得上的时候开口提醒）、`project_commands` 和 `project_agents`（`.claude`、`.codex` 里的命令和代理）、`todo`（带提醒的工作计划）、`family_guidance`（针对某一系列模型的规则）、`injection_scanner`、`multimodal_guard`、`event_logger` 和 `otel_metrics`。其他的在**资源库**里。

内置子代理已经带了 `budget`。`explore`、`critic` 和 `fork` 会收到提醒让它们收尾；其他的用上面这套选项加 `auto-compact`。完整说明见[子代理指南](sub-agents.md)。

<a id="什么时候该写-plugintool-或-module"></a>

## 该写插件、工具还是模块

- *工具*是 LLM 按名字就能调用的东西。
- *模块*（输入、输出、触发器、子代理）是一整块运行时接口。
- *插件*是在它们*之间*运行的规则：把关、记账、注入提示词、检索记忆。

如果你的需求是“每次 X 之前或之后做 Y”，答案几乎总是插件。

<a id="prompt-贡献"></a>

## 提供提示词

约定：

- 继承 `BasePlugin`。
- 设置 `name` 和 `priority`（数字越小，在插件提供的内容里越靠前）。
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

生物运行时这段文字可以变。KT 在每次请求前都来取，模型会在最新一条消息旁边读到新版本，插件不用通知任何人。每次请求都不一样的文字（比如时间），改用 `context.inject_message_before_llm("user", text)`。

提示词聚合器按 priority 收集这些内容，放在系统提示词的 `## Plugin contributions` 位置，父代理和子代理都一样。框架自己的部分（工具清单、工具指引、技能、团队说明、运行方式）是框架块，不是插件，见[提示词聚合](../concepts/impl-notes/prompt-aggregation.md)。

如果插件要教模型回答可以用某种形式（行内组件、整页应用），改为实现 `presentation_contribution(context) -> str | None`。这些部分按 priority 收集到 `## Presenting your answer`，紧跟在生物的基础提示词后面；没有插件返回内容时，这一节不出现。如果某一部分取决于连着的客户端能画什么，把那些渲染器 id 列在类属性 `prompt_renderers`（`frozenset({"kt.ui"})`）里：其中某个渲染器上线或下线时，KT 会重新来取这一部分（用 `requires_renderers` 限定的工具也是这样处理的），并在最新一条消息旁边把变化告诉模型。

除插件之外，工具自己也可以通过 `prompt_contribution()` 提供简短的提示词指引，汇总到 `## Tool guidance` 一节。

priority 小的先运行。按你的需要挑数字，把插件排到正确的位置。

## 生命周期 hook

继承 `BasePlugin`，实现下面任意几个 hook。`pre_*`、`post_*` 和 `on_*` hook 除非另有说明都是 async，其他不是。

| Hook | 签名 | 效果 |
|---|---|---|
| `on_load(context)` | Agent 启动时初始化 |（无）|
| `on_unload()` | 停止时清理 |（无）|
| `on_disable()` | 同步；运行时停用生效之后调用 | 只是通知，不会等清理完：在这里释放插件占用的东西；之后重新启用时的 `on_load` 可能先跑起来，顺序要自己安排，并在 `on_unload` 里 await 清理结束 |
| `keeps_awake()` | 同步；返回 `bool` | 如果[空闲进程](serving.md#让生物在自己的进程里运行)现在结束，插件会不会漏掉或丢失什么。它的任务和触发器会自动算进去；线程、程序和连接要由它说明 |
| `should_apply(context)` | 返回 `bool` | 按 Agent 或模型动态决定是否生效 |
| `pre_llm_call(messages, **kwargs)` | 返回 `list[dict] \| None` | 替换发给 LLM 的消息。内容加在末尾，[绝不要加在开头](../reference/plugin-hooks.md#llm-hooks) |
| `post_llm_call(messages, response, usage, **kwargs)` | 返回 `str \| None` | 改写助手的最终文字 |
| `pre_tool_dispatch(call, context)` | 返回改写后的调用，或 raise `PluginBlockError` | 解析出的工具调用提交给执行器之前，改写或否决它 |
| `pre_tool_execute(args, **kwargs)` | 返回 `dict \| None`，或 raise `PluginBlockError` | 替换参数或拦下调用 |
| `post_tool_execute(result, **kwargs)` | 返回 `ToolResult \| None` | 替换工具结果 |
| `pre_subagent_run(task, **kwargs)` | 返回 `str \| None` | 替换子代理的任务文字 |
| `post_subagent_run(result, **kwargs)` | 返回结果或 `None` | 替换子代理的结果 |
| `contribute_commands()` | 返回 `dict[name, BaseCommand]` | 添加控制器的 `##command##` 处理器 |
| `contribute_termination_check()` | 返回 callable 或 `None` | 对这次运行该不该停投一票 |
| `get_tool_visibility(context)` | 返回 `ToolVisibility \| None` | 限制模型看到的工具目录，原生 schema 和提示词里都算（`allowed_tools` / `allowed_subagents`，`None` 表示不限；`hidden_tools` 只隐藏点名的那几个） |
| `contribute_tools()` | 返回 `list[BaseTool]` | 添加插件启用期间才存在的工具 |
| `contribute_subagents(folders)` | 返回 `list[SubAgentConfig]` | 添加子代理，也可以是随 Agent 所在项目而定的 |
| `contribute_user_commands()` | 返回 `dict[name, UserCommand]` | 给用户添加斜杠命令 |
| `runtime_services(context)` | 返回 `dict[str, Any]` | 通过 `ToolContext` 给工具提供可用的东西 |
| `get_prompt_content(context)`、`presentation_contribution(context)` | 返回 `str \| None` | [提供提示词](#提供提示词) |
| `doc_topics(context)`、`doc_topic(topic, context)` | 返回 `list[str]`；`str \| None` | [文档主题](#文档主题infoprefixtopic) |
| `on_call_end(call)` | 返回 `StopTurn \| None` | 每次工具或子代理调用之后；`StopTurn(reason)` 结束这一轮 |
| `on_request()` | 返回 `StopTurn \| None` | 每次请求模型之前，子代理的请求也算；`StopTurn(reason)` 让这一轮直接结束 |
| `on_compact_start(context_length)` | 返回 `bool \| None` | 压缩之前；返回 `False` 阻止这一次 |

`pre_tool_execute` / `post_tool_execute` 收到的关键字参数里有 `tool_name`、`tool`（工具实例），主 Agent 里还有 `job_id` 和 `context`。一定要接收 `**kwargs`，以后可能会加新的关键字。

只通知、不管返回值也改不了内容的回调：

- `on_agent_start`、`on_agent_stop`
- `on_event`、`on_turn_end`、`on_interrupt`、`on_task_promoted`
- `on_session_attach`
- `on_compact_end`

还可以用 `applies_to = {agent_names: [...], model_patterns: [...]}` 声明一个开销很低的静态过滤条件。

### 插件的设置

配置项里的 `options:` 会作为参数传给 `__init__`。要让 KT 校验它们，并显示在对话的**设置** → **工具与插件**和 Studio 里该生物的**插件**部分，就在 `option_schema()` 里列出来：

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

- `type` 可以是 `string`、`int`、`float`、`bool`、`enum`（配 `values`）、`list`（配 `item_type`）或 `dict`；`min` 和 `max` 限定数字范围。`label` 是用户看到的名称，`doc` 是旁边的说明文字，两者都可以提供[其他语言的版本](packages.md#其他语言的选项)。
- 清空某个选项就回到它的 `default`。文本（包括列表里的文本）最多 256 个字符，除非 `max_length` 另有规定。
- hook 里读 `self.options["most"]`，这样生物运行时改了值，下一次调用就生效。凡是根据选项算出来的东西，放进 `refresh_options()`，每次修改后它都会运行。
- 配置里的值不对，创建生物时就报错：`'most' must be an integer`。

### 插件在列表里怎么显示

`listed` 决定插件在所有列出或开关插件的地方怎么出现：设置、聊天的右栏、Studio、手机、ktui 和 `/plugin`。

| `listed` | 显示方式 |
|---|---|
| `True`（默认） | 单独一项 |
| 一个名字，比如 `"Weather"` | 所有写这个名字的插件合成一项，里面每个各有一个开关 |
| `False` | 完全不显示：适合没有任何事需要用户决定的插件 |

```python
class Forecast(BasePlugin):
    name = "forecast"
    listed = "Weather"
    group_order = 1
    settings_at = "ext:my-weather/stations"
```

- `group_order` 给这种合并项里的开关排序，小的在前。
- `settings_at` 指向设置页里放着该插件所需内容的那一节，可以是 KT 自带的，也可以是扩展包添加的，还可以写成 `section/card`；该项会多一个跳转过去的按钮。
- 不列出只是不显示。配置文件、`/plugin enable <name>`、`/module show <name>` 和 API 照样认得它；生物自己配置里点名的插件，Studio 都会显示。
- 扩展包里 `kohaku.yaml` 的条目也可以写这三个 key，并以它为准。那里标了 `gone` 或 `replaced_by` 的插件不会列出。manifest 里不列出的，资源库和 `kt extension` 也不显示。
- `standing()` 返回一个词，说明插件此刻在为它的生物做什么。KT 有对应文字时会显示出来。插件用 `get_tool_visibility()` 对模型隐藏的工具，上方也显示同一段文字；未列出的插件隐藏的工具则不显示。

在 KT 自带的插件里，`computer` 和 `browser` 合为一项，`sandbox` 和 `budget` 各占一项。`permgate`、`compact.auto`、`repeat_guard`、`goal`、`persistent`、`gems`、`ui.apps`、`ui.declarative` 和 `ui.view` 不列出。

### 持久化的插件状态

`context.get_session_state(key)` / `set_session_state(key, value)` 保存同一对话里所有生物共享的状态。团队分布在多台机器上时，每台机器各存一份；用户设为始终允许的内容（`permgate`）由 KT 汇总到一起。

需要在继续对话后还在的状态，用 `context.get_state(key)` 和 `context.set_state(key, value)`。新写入的数据只属于这只生物的这个插件，即使多只生物共用一份记录，或者以前有过同名的生物。没有挂上记录时，读取返回 `None`，写入什么都不做。

值只能是纯数据：文本、数字、列表、字典，也可以是集合、日期、路径和 numpy 数组。你自己定义的类的对象读不回来，请保存它的字段。

对话换到另一台机器打开时，状态跟着过去。里面的路径或进程号在那边可能毫无意义，或者指向别的东西：用之前先确认它是你的。

对话开分支时，分支会得到一份状态副本。以 `not-in-forks:` 开头的 key 只留在原对话，适合记录只存在一份的东西。

旧版本的对话里，整份记录中每个插件的每个 key 只有一条数据。如果没有按生物区分的记录，读取仍返回那个旧值。新写入不会改旧记录；显式保存的 `None` 同样会盖住它。旧记录不标原来属于谁，所以已经被另一只生物覆盖的值没法自动找回。

### 提供工具

`contribute_tools()` 返回属于这个插件的工具实例。每个插件实例只调用一次。插件加载或启用时，这些工具进入注册表、执行器和系统提示词；插件停用或移除时退出；重新启用时恢复同一批实例。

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

提供的名字已经被占用（配置里的工具或另一个插件的工具）时，抛出 `PluginToolConflictError`，加载或启用失败，注册表不变。提供的工具可以声明 `requires_renderers`，在能画出它界面的客户端连上之前一直隐藏（见[自定义模块](custom-modules.md#需要-ui-渲染器的工具)）。

### 文档主题（`info("prefix:topic")`）

插件可以通过 `info` 提供自己的文档。设置 `doc_prefix`，实现 `doc_topics` 和 `doc_topic`；`info("<prefix>:<topic>")` 返回该主题，原生的 `info` 工具和文本格式的 `info` 命令都可以。`info("<prefix>:")` 列出所有主题，未知主题返回错误并附上主题列表。

```python
class GlossaryPlugin(BasePlugin):
    name = "glossary"
    doc_prefix = "gloss"
    TERMS = {"creature": "A configured agent.", "terrarium": "The runtime engine."}

    def doc_topics(self, context):
        return list(self.TERMS)

    def doc_topic(self, topic, context):
        return self.TERMS.get(topic)  # None means "no such topic"

    def get_prompt_content(self, context):
        return "Project terms: call `info` with `gloss:<term>` for a definition."
```

- 前缀用小写：一个字母开头，后面可以是字母、数字、`_`、`.` 或 `-`（最多 32 个字符）。不合规的前缀会被忽略并打警告。
- 只有启用且适用的插件才占有前缀。两个插件认领同一个前缀时，按 priority 先运行的那个拥有它。
- 要在你自己的提示词内容里告诉模型这个前缀：`info` 不会自己列出插件主题。可以用它把很少用到的参考资料移出常驻提示词；`ui.declarative` 就只点名较少见的组件，它们的 props 以 `ui:<name>` 提供。

### 固定上下文

`context.pin_message(key, role, content)` 在每次模型请求里，把一条消息放在系统提示词后面。`role` 是 `"user"` 或 `"system"`；`content` 是字符串或内容片段列表，所以固定消息可以带图片。用已有的 key 再固定一次会原地替换；`context.unpin_message(key)` 移除它。

固定消息不在聊天记录里：

- 压缩从不总结或丢掉它们；压缩后的请求依次是系统提示词、固定消息、摘要、最近几轮；
- 编辑、重新生成、回退、切换分支和 `/clear` 都保留它们，这些操作用的消息序号也不把它们算进去；
- 它们存在对话状态里，继续对话和分支出的对话会恢复它们，且只恢复一次；
- fork 出来的子代理和“顺便问”会把它们作为父代理上下文的一部分继承。

固定消息每次请求都发送，所以要小。对话进行中，已经发出去的请求里固定消息保持原样：新增、改动或删除的文本固定消息，模型在最新一条消息旁边读到，固定消息本身到下一次压缩时才变。带图片的固定消息有改动时，会重新构建系统提示词。

```python
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.modules.plugin.base import PluginContext


class Persona(BasePlugin):
    name = "persona"

    def __init__(self, picture: str):
        super().__init__()
        self.picture = picture          # an address or a data: URL

    async def on_load(self, context: PluginContext) -> None:
        self.ctx = context

    async def on_agent_start(self) -> None:
        self.ctx.pin_message(
            "persona",
            "user",
            [TextPart(text="This is your appearance."), ImagePart(url=self.picture)],
        )
```

## 示例：拦截工具调用

拦下危险的 shell 命令。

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

配置：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf /", "dd if=/dev/zero"]
```

抛出 `PluginBlockError` 会中止这次操作，错误消息变成工具结果。模型读到它，这一轮继续，哪怕这次的调用全被拦下。默认开启的 `repeat_guard` 会在同一个调用被拒绝 10 次、中间没有任何成功调用时结束这一轮（选项 `repeat_refusals`）。每次都换参数的模型不会因此停下；要限制请设置 `max_iterations` 或 `termination.max_turns`。

插件也可以自己结束一轮：在 `on_call_end` 返回 `StopTurn(reason)`。用户会读到原因，Agent 等下一条输入。见 [hook 参考](../reference/plugin-hooks.md#工具-hooks)。

要拦住的是下一次请求本身时，从 `on_request` 返回它。`context.cost()` 给出这个对话到现在花了多少（含子代理），`context.team_cost()` 给出它创建的帮手花了多少；`context.counted_apart` 列出原来那只和各芽体，它们的花费两边都不算。写在 `kept_by_creature` 里的选项只留给生物本身：子代理里的那份插件拿不到。

## 示例：统计 Token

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
        return None   # don't rewrite the response
```

## 示例：插件用自己的模型和文件

`examples/plugins/turn_journal.py` 把每一轮写一行到文件里，每个项目一个文件。它读 `context.conversation()`，向 `context.background_model()` 提问，用 `context.record_usage("journal", usage, llm)` 上报 Token，并写到 `context.data_dir()` 下。见[插件可以向生物要什么](../reference/plugin-hooks.md#插件可以向生物要什么)。

## 示例：无感记忆（插件里跑一个 Agent）

写一个 `pre_llm_call` 插件，检索相关的历史事件，加在最新一条消息后面：想让模型一直留着的，用 `self.ctx.add_slip(text)`；只给这次请求的，追加一条 `user` 消息。加在消息开头会让供应商对整段对话的缓存失效。你可以调一个小型嵌套 Agent 来判断哪些内容相关：用 [`self.ctx.build_agent()`](../reference/plugin-hooks.md#生物旁边的-agent) 建，它做过什么会记录在对话里。见 [concepts/python-native/agent-as-python-object](../concepts/python-native/agent-as-python-object.md)。

## 实例：为什么 `sandbox` 是插件，不是框架功能

安全限制这类事，很多框架会直接做进核心。KohakuTerrarium 把它做成普通插件。要看清框架和插件的边界在哪里、为什么保持框架精简行得通，sandbox 是最清楚的例子。

### sandbox 具体做什么

sandbox 给一个 Agent 声明一个**能力配置档**：

| 档位     | 文件读 | 文件写 | 网络 | syscall |
|-------------|---------|----------|---------|---------|
| `PURE`      | deny    | deny     | deny    | pure    |
| `READ_ONLY` | broad   | deny     | deny    | fs      |
| `WORKSPACE` | broad   | workspace | allow  | fs      |
| `NETWORK`   | deny    | deny     | allow   | pure    |
| `SHELL`     | broad   | workspace | allow  | shell  |

每个维度也能单独覆盖（`fs_read: deny`、`fs_write: workspace`、`network: allow`……），插件还接受拒绝列表、网络白名单，以及一份一律拦截的工具名列表。设置 `backend: audit` 时违规只记日志、不拦截，适合第一次先摸清情况。

### sandbox 怎么接进来

sandbox 用两个 hook：

- **`pre_tool_execute`**：每次工具调用前运行。它检查参数（文件类工具的路径，`web_fetch` / `web_search` 的网址），路径被拒绝或网址不在白名单时抛出 `PluginBlockError`。
- **`runtime_services`**：为每次调用发布一个子进程运行服务。需要启动子进程的工具（`bash` 等）从 `ToolContext.runtime_services` 里取它来用，而不是自己直接启动。运行器先执行 syscall 级别的策略，再交给 `asyncio.create_subprocess_exec`。

就这些。框架的工具执行器对 sandbox 的语义一无所知。它按 priority 依次调用每个插件的 `pre_tool_execute`；任何插件抛出 `PluginBlockError`，那条消息就成为工具结果。

### 这为什么重要

如果 sandbox 是框架功能而不是插件：

- `Agent` 类会带上 sandbox 专用的字段，工具执行器里会有 sandbox 的特判。
- 很难组合：sandbox、budget、permgate 各自都要一条专用路径。
- 第三方想换成自己的版本（合规审计插件、用 Slack 审批的插件、公司自己的权限系统），只能 fork。
- 运行中改策略需要框架暴露新的接口；做成插件时，`refresh_options()` 只重建内部的能力结构体，下一次 `pre_tool_execute` 就按新策略来。

把 sandbox 放在框架和插件的接缝处，`sandbox`、`budget`、`permgate`、`compact.auto` 这四个内置插件就能并存，谁在框架里都没有特权。它们按 priority 运行，各自返回 `None` 放行，或抛出 `PluginBlockError` 否决。

听起来像框架功能、实际上是*横切策略*的事情都是一个道理：限流、输出过滤、内容审核、审计记录、成本跟踪。它们都不必做成框架功能，和 sandbox 一样，适合做插件。

## 运行时管理插件

斜杠命令：

```
/plugin list
/plugin enable tool_guard
/plugin disable tool_guard
/plugin toggle tool_guard
```

插件在 Agent 启动时加载一次；启用和停用只是运行时开关，不会重新加载。重新启用时，管理器走待加载流程再运行一次 `on_load()`。选项可以在生物运行时改，位置在对话的**设置** → **工具与插件**；改配置文件要到下次启动才生效。

## 工具来源与关闭工具

每个已注册的工具和子代理都带一个来源标签，说明是谁放进来的：

| 标签 | 来源 |
|-------|--------|
| `builtin` | 框架工具：配置里声明的内置工具、触发器工具、供应商原生工具，或框架自己注册的工具（`skill`、`send_channel`、`group_*`）。 |
| `package:<pkg>` | 已安装包 `<pkg>` 提供的 `package` 或 `custom` 工具（`@<pkg>/...` 模块，或放在该扩展包目录内的模块文件）。没有任何已安装包认领的 `package` 模块，用它顶层的 Python 模块名做标签。 |
| `custom:<creature>` | 来自所有已安装包之外的模块文件的 `custom` 工具（比如生物自己的 `custom/` 目录）。 |
| `project:<file>` | 项目存在这个文件里的子代理，见[项目的子代理](sub-agents.md#项目的子代理)。 |
| `plugin:<name>` | 插件 `<name>` 通过 `contribute_tools()` 提供的工具。 |
| `mcp:<server>` | 用 `ToolOrigin("mcp", "<server>")` 注册的工具，用于转发到 MCP 服务器的工具。 |
| `runtime` | 从 Python 添加的工具：`Agent.build(tools=...)`，或没带来源的 `agent.add_tool(tool)`。 |

中文界面的终端里，这些标签会显示成“内置”“插件 browser”“扩展包 demo”这样的字样。

`/module` 列出每个工具及其来源和状态（`●` 开，`○` 关）。供应商原生工具列在*供应商原生工具*下，普通工具列在*工具*下，子代理列在*子代理*下。任何一个都可以只对某一个 Agent 关掉，包括插件没有替换掉的工具：

```
/module disable bash
/module enable bash
/module toggle tool/bash
```

关掉的工具：

- 从模型看到的目录里消失：原生工具 schema 和每个点名工具的提示词部分都不再有它。对话进行中时，模型在下一次请求里得知这件事，已经发出的系统提示词到下一次压缩时才改。
- 模型硬要调用时会被拒绝。调用返回下面这个工具错误，工具不执行：`The user turned 'bash' off. Use another tool, or ask the user to turn it on with /module enable bash.`
- 按名字保持关闭。被移除后又重新注册的工具（插件停用再启用、用同名调用 `add_tool`）仍然是关的。
- 随对话一起保存，继续对话时在 Agent 做任何事之前重新关掉。

这个开关作用于该 Agent 和它的子代理：子代理的 `tools` 只能在 Agent 开着的工具里再缩小范围。框架工具（`info`、`skill`、`send_channel`、`group_send`）也能关；`/module` 会打印一条警告，说明哪些功能会失效。`info` 关掉期间，原本要求先读文档的工具不会被拦。

在 Python 里用 `agent.set_tool_enabled(name, enabled)`、`agent.is_tool_enabled(name)` 和 `agent.disabled_tools`。`agent.registry.get_origin(name)` 返回工具的 `ToolOrigin`。给 `agent.add_tool` 传 `origin=ToolOrigin("mcp", "<server>")`（来自 `kohakuterrarium.modules.tool`），就能给你为 MCP 服务器注册的工具打上标签。

## 分发插件

打进扩展包里：

<!-- kt-docs: not run: a package of your own -->
```yaml
# my-pack/kohaku.yaml
name: my-pack
plugins:
  - name: tool_guard
    module: my_pack.plugins.tool_guard
    class: ToolGuard
```

使用者在自己的生物里启用它：

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_guard
    type: package
    options: { deny_patterns: ["rm -rf /"] }
```

见[扩展包](packages.md)。

## Hook 的运行顺序

多个插件实现同一个 hook 时：

- 按 `priority` 运行，小的先；priority 相同时按配置里的顺序。
- 每个 `pre_*` hook 拿到的是前一个插件返回的值，每个 `post_*` hook 拿到前一个插件的结果。返回 `None` 表示保持原值。
- 只通知的 hook 全部运行。
- 某个 hook 出错时，这次调用跳过该插件，调用照常进行；只有 `pre_*` hook 抛出的 `PluginBlockError` 能让它停下。每个 hook 第一次出错会在聊天里显示一行；插件加载时出错，则是 `kt run` 和网页上的一条警告。每次出错都会带 traceback 记进日志（`~/.kohakuterrarium/logs/`；设 `KT_LOG_STDERR=1` 可以在终端看到）。`pre_*` hook 返回的类型和上面表里写的不一样，也算出错。

任何 `pre_*` hook 抛出 `PluginBlockError`，后面的插件都不再执行这次操作。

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

`ScriptedLLM` 照脚本回答；`call_log` 保存每次请求的消息，所以最后一条能看到模型被拦下后读到了什么。

## 故障排查

- **找不到插件类。** 检查写的是 `class`（不是 `class_name`；插件用 `class`）。配置加载器两种都接受，但扩展包的 manifest 用 `class`。
- **hook 从来不触发。** 运行 `kt doctor <creature>`：它会点名那些看着像 hook、其实不是的方法。
- **插件什么都没做，聊天里说它出错了。** 那一行写着是哪个 hook、什么错误；traceback 在日志里。
- **抛了 `PluginBlockError`，调用还是执行了。** 错误是从 `post_*` hook 里抛的。要拦截请用 `pre_tool_execute`。
- **有顺序依赖的插件叠在一起表现不对。** hook 按 `priority` 运行；改 priority，数字相同时改 `plugins:` 列表的顺序。
- **为 2.2 写的插件报 “A message never changes” 或 “has no attribute 'push_event_sync'”。** 对话里的消息要换成新的一条：`context.controller.conversation.change(message, content="…")`；事件改用 `context.inject_event(event)` 发送。hook 不用改。两者的例子见[从 2.2 到 3.0](from-2-to-3.md#插件或工具)。

## 延伸阅读

- [examples/plugins/](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/plugins)：每类 hook 一个示例。
- [自定义模块](custom-modules.md)：编写插件所包裹的那些模块。
- [插件 hook](../reference/plugin-hooks.md)：每个 hook 的完整签名。
- [概念：插件](../concepts/modules/plugin.md)：设计理由。
