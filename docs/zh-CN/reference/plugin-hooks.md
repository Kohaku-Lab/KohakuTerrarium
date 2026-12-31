---
title: 插件 hook
summary: 插件能注册的全部生命周期 hook：什么时候触发，收到什么数据。
tags:
  - reference
  - plugin
  - hooks
---

# 插件 hook

插件能挂在哪里、能带来什么、能向生物要什么、怎么说明自己，全在这里。继承 `kohakuterrarium.modules.plugin` 里的 `BasePlugin`，只写用得上的 hook，其余的什么都不做。

| 插件能做的事 | 看哪里 |
|---|---|
| 改写或拒绝一次模型请求、工具调用、子代理运行 | [LLM hooks](#llm-hooks)、[工具 hooks](#工具-hooks)、[子代理 hooks](#子代理-hooks) |
| 得知一轮、一个事件、一次停止、一次压缩 | [Callback hooks](#callback-hooks) |
| 带来工具、子代理、命令、提示词文字、手册页 | [插件能带来什么](#插件能带来什么) |
| 读聊天记录、笔记、花费和 Drive，问模型，在生物旁边运行一个 Agent | [插件可以向生物要什么](#插件可以向生物要什么) |
| 把关调用，包括子代理和帮手的 | [授权策略](#子代理的授权策略) |
| 说明自己怎么显示、有哪些选项 | [插件的自我说明](#插件的自我说明) |

想先弄明白插件是怎么回事，看[插件的概念](../concepts/modules/plugin.md)。想照着做，看[插件](../guides/plugins.md)和[自定义模块](../guides/custom-modules.md)。

## 返回值怎么处理

- **转换型 hook**（`pre_*`、`post_*`）：返回 `None` 表示值不变；返回新值，下一个插件或框架拿到的就是新值。
- **回调 hook**（`on_*`）：只做通知；除下面表里写明的以外，返回值一律忽略。

hook 抛了异常，或者返回的类型和表里写的不一样，都算失败：结果丢掉，这一轮照常往下走，对话里会提示一次哪个插件的哪个 hook 失败了、为什么（一个 `kind` 为 `file_note` 的 `Activity`）。子代理里的失败，提示在父级的对话里。表里写的是普通 `def`，你写成 `async def`，也算失败。

## 拦下操作

任何 `pre_*` hook 都可以抛 `PluginBlockError`，直接中止这次操作。框架会把错误报出来，请求不再往下走，对应的 `post_*` hook **不会**触发。回调 hook 拦不了操作。

---

## 生命周期 hooks

| Hook | 签名 | 什么时候触发 | 返回值 |
|---|---|---|---|
| `on_load` | `async on_load(ctx: PluginContext) -> None` | 插件加载进 Agent 时。 | 忽略 |
| `on_unload` | `async on_unload() -> None` | 插件被卸载，或 Agent 停止时。 | 忽略 |
| `on_disable` | `def on_disable() -> None` | 运行中调用 `PluginManager.disable()` 并生效之后（状态已经改了，各种清单也刷新了）；这时不会调用 `on_unload`。每次真正生效的停用调用一次：停用没改变任何状态时不调用，卸载时也不调用。它是同步的（写成 `async def` 不会执行，只记一条警告），而且必须尽快返回。它只是一个生命周期通知，不会拦着等清理做完：管理器不等你在这里发起的清理，正在执行的 hook 调用也可能还没结束。重新启用时会再调用 `on_load`，那时清理可能还没做完，所以持有资源的插件要自己排好清理和后续 `on_load` 的先后，并在 `on_unload` 里 await 清理完成。抛出的异常只记日志，停用照样生效。 | 忽略 |
| `should_apply` | `def should_apply(ctx: PluginContext) -> bool` | 每次调用 hook 之前。 | 返回 `False`，就在这个上下文里跳过本插件。 |
| `refresh_options` | `def refresh_options() -> None` | 选项设好或改了之后，生物运行中也一样。 | 忽略 |
| `turned_on_by_hand`、`turned_off_by_hand` | `def turned_on_by_hand() -> None` | 用户在运行中的生物上开启或关掉了插件。 | 忽略 |
| `keeps_awake` | `def keeps_awake() -> bool` | KT 结束生物的[空闲进程](../guides/serving.md#让生物在自己的进程里运行)之前。 | 插件有东西会因此错过或丢失（线程、程序、连接）时返回 `True`。它的任务和触发器本来就算在内。 |

`context.working_dir`、`context.model` 和 `context.session_id` 读到的都是当前值，切换之后也一样。通过 `PluginContext`，插件可以访问宿主 Agent、session store、记忆（`context.scratchpad`）、registry、控制器、子代理管理器，还有 `switch_model(...)`、`inject_event(...)`、`inject_message_before_llm(...)` 等辅助方法。`inject_event(...)` 返回前就已经把事件排进队列：有轮次在跑，它会在下一个 round 边界取走事件；Agent 空闲，就开一轮。`inject_message_before_llm(...)` 只在下一次请求里，把一条消息放到最新那条旁边；角色请用 `user`，因为多数供应商把 `system` 当成系统提示词的一部分，缓存就认不出它了。插件还可以用 `applies_to = {agent_names, model_patterns}` 声明静态过滤条件。

`add_slip(text, key=None, in_summary=False, meta=None)` 让模型在下一次请求时读到一段文字（纸条，slip），用户在对话里看不到它。它返回一个 id，交给 `withdraw_slip(id)` 可以撤回，前提是纸条还没放进去。它不会开启新的一轮。还在等待的纸条，遇到同一个 `key` 的新纸条会被替换；离开某个分支后，那个分支的纸条会丢掉。纸条随对话一起记录，下一次压缩时移出上下文；设 `in_summary=True`，摘要可以用到它。纸条的文字里要写明它是哪来的。

在 hook 里读 `context.model_identity`，可以拿到宿主控制器当前选的模型，只换了变体（variation）也能反映出来。每次读取返回一个只读的 `ModelIdentity`，包含 `provider`（配置里的键）、`provider_name`（配置的名称）、`preset`、`model` 和 `selected_variations`（归一化后的选择）。不知道的值是 `None`；空映射表示 profile 已知，但一个变体也没选。已经拿到手的 identity 不会随切换而改变。没有 profile 的客户端可能只报模型名。对外部生物，即使外部运行器（harness）还在考虑要不要切换，这里反映的已经是 KT 的选择；如果它拒绝切换，下一次读到的就是恢复后的选择。它描述的是宿主控制器，不是单独的子代理调用或压缩调用。

`context.room` 是同一个模型的上下文空间。不到 100,000 Token 时 `room.small` 为 true，`room.tokens` 是它的大小（不知道时为 0），`room.of(limit)` 是把你自己定的某个上限按上下文大小等比例折算后的值。往提示词里加很多内容的插件应该照着它来。

---

## 插件可以向生物要什么

自带模型或文件的插件需要的东西，`PluginContext` 上也有。相关类型从 `kohakuterrarium.modules.plugin` 导出。

| 成员 | 给你什么 |
|---|---|
| `await conversation()` | `list[ConversationRecord]`：生物当前分支上发生过的事，从旧到新。对话没保存时为空。 |
| `creature` | `CreatureInfo`，含 `name`（创建时的名字，改名不会变）、`config_ref`（构建它时用的引用；路径会写成完整路径，文件夹搬过而且告诉过 KT 的话，它也保持不变；没有引用时是配置名）、`project_key`、`working_dir` 和 `called`（现在的名字）。 |
| `agent_name`、`record_name` | 前者是生物创建时的名字，用来比较或显示；后者是它在这份记录里存数据用的名字，从 `session_store` 读它的数据时用。同一份记录里以前有过同名生物时，两者不同。 |
| `await memory()` | `list[MemoryNote]`：生物现在有的记忆笔记，包括本对话的、团队的和长期保留的，每条有 `name`、`text`、`where`、`changed` 和 `whole`。`whole` 为 `False` 表示在对话开始时和压缩之后，生物只拿到这条笔记的名字或开头。KT 另外放在它面前、不算记忆的东西（比如 Gems 的清单和记得你的那本册子），`where` 是 `elsewhere`。 |
| `await sessions(ids)` | `dict[str, SessionInfo]`：插件记下 id 的那些对话后来怎样了，每个 id 一项。见[下文](#插件记着的对话)。 |
| `await drives()` | `list[DriveInfo]`：生物在做的目标和其他 Drive，从旧到新，结束了的也在内。每个有 `drive_id`、`kind`（目标是 `goal`）、`title`、`status`、`objective`（目标要求做到什么）、`stopped`（处于 active 或 blocked 却没有下一轮的原因，否则为空）、`created` 和 `changed`。 |
| `data_dir()` | 给插件放文件的文件夹，比对话活得久：`<account data>/plugins/<plugin name>`，不存在就创建。没开账号时在配置目录里。提供界面的一方（UI owner）在 `context.data_dir` 能拿到同一个文件夹。 |
| `background_model(selector="")` | `BackgroundModel`，含 `llm`、`name`、`is_own` 和 `parallel`；生物没有可用模型时返回 `None`。`llm` 由调用方关闭。 |
| `await build_agent(config, role="child", ...)` | 一个由插件在生物旁边运行的 `Agent`，还没启动。参数和 `Agent.build` 一样。对话里会留下[它的记录](#生物旁边的-agent)。 |
| `await cost()` | 生物和它的子代理在这个对话里到现在花了多少，格式同 `kohakuterrarium.llm.cost`。在子代理里，是它这次运行花的。 |
| `await team_cost()`、`await team_costs()` | 它创建的帮手以及帮手之下的那些，同样的花费，合计或按每只列出名字，移除掉的也算。 |
| `counted_apart` | 这只生物是哪只的[芽体](../guides/become-two.md)，以及它自己的芽体：这些花的钱不在上面两项里。 |
| `uncounted` | 花费没法计的那个模型和原因；能计时是两个空字符串。 |
| `spawn_child_agent(config, role="child")` | 同上，但不用等待，接受路径或 dict：得到一个记录在生物对话里的 `Agent`。优先用 `build_agent`，它还能传模型和工具。 |
| `emit(event)`、`await emit_and_wait(event, timeout_s=None)` | 向旁观者发一个输出事件；后者会等卡片或提问的回答。 |
| `widgets` | 画生物的内容块和页面的服务；没有哪只生物有它时是 `None`。 |
| `tell_user(note)` | 在聊天里显示一行，比如某个文件写不进去。`note` 是 `kohakuterrarium.session.file_note` 里的某一种。 |
| `history_index` | 这个对话的搜索索引，或 `None`。 |
| `record_usage(role, usage, llm=None)` | 把一次请求的 `prompt_tokens`、`completion_tokens`、`cached_tokens` 和 `total_tokens` 记到对话总量的 `role` 名下。它们不算生物的上下文。`llm` 是实际问的模型：传了它，这些 Token 才能算出费用。 |

`ConversationRecord` 有这些字段：

| 字段 | 含义 |
|---|---|
| `event_id`、`time`、`turn` | 它在对话里的位置。 |
| `kind` | `message`、`tool`、`slip`、`memory` 或 `compaction`。 |
| `sender` | `user`、`creature`，或另一只生物的名字。没人写的内容（比如定时器）为空。 |
| `text` | 消息、工具的主要参数，或记忆条目的新内容。永远不含工具输出。 |
| `name` | 工具、记忆条目，或纸条的 key。 |
| `source` | 纸条是谁加的：某个插件或 KT 某个部分的名字。记忆条目则是它所在的位置：`session`、`team`（整个团队共享的笔记）或 `kept`（以后的对话也有的笔记）；几处可以各有一条同名的。一只生物的记录里，团队笔记只包括它自己或它的用户改过的。用户消息则是从哪里进来的：`chat`、`cli`、`mcp`、`programmatic`，或其他前端给的名字。没记下这一项的对话里是 `unknown`。 |
| `ok` | 调用失败或被停掉时为 `False`。 |
| `visible` | 生物的上下文里是否还有它：没被压缩掉，也没被清除。 |
| `written_by` | 针对 `sender` 为 `user` 的消息：如果写它的不是这里的用户，而是把对话送给用户的那个人，这里是那个人的名字；否则为空。 |
| `pearls` | 这次工具调用做出或改过的珍珠，每个是一个 `PearlRef`：`pearl_id`、`number`（版本号，和页面上显示的一致）、`kind`、`title`。用户删掉的不在其中。KT 3.0 之前记录的调用只有当时显示过的图片。 |

另一只生物发来的消息，记的是这只生物读到的原文。KT 3.0 之前记录的对话里只有缩短版。

<a id="生物旁边的代理"></a>

### 生物旁边的 Agent

`build_agent()` 给插件建一个自己的 Agent，用来做要分好几步的事：

```python
async def watch(context, llm):
    agent = await context.build_agent(
        AgentConfig(name="watcher", system_prompt=PROMPT, tool_format="native"),
        role="watcher",
        llm=llm,
        tools=[look_up],
        io="headless",
    )
    async with agent:
        result = await agent.run("What matters in this?")
```

- 从第一轮起，它看到、想到、调用和回答的内容都记在生物的对话里。用户可以在页面的“调试 > 轨迹”里看，或者在已保存对话的“轨迹”标签页里看；在终端里，到“调试”页按 `w`。生物本身毫无察觉，`conversation()` 里也没有这些内容。
- 你每建一个 Agent，它就有自己的一份记录，同一个 `role` 依次编号。属于同一件事的工作，请一直用同一个 Agent。
- 它和它的子代理用掉的量，以插件的名字记进对话。不要再用 `record_usage()` 重复上报。
- 继续这个对话时不会把它重启：请另建一个。开分支会带走分支点之前的记录。送给别人或下载的对话里没有这些记录，搜索也搜不到。
- 只有文字本来就该进这个对话的工作才放在这里。别的工作用 `Agent.build()`，它什么也不记录，Token 要你自己上报。
- 对话没保存时什么都不记。在运行中的生物之外调用，会抛 `RuntimeError`。

<a id="插件记着的会话"></a>

### 插件记着的对话

在 `data_dir()` 里存了文件的插件，记得某个对话的时间可能比用户保留它的时间长。引用之前先问一下：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginContext

class Diary(BasePlugin):
    name = "diary"

    def __init__(self, options=None):
        super().__init__()
        self.notes = {}                 # the ids it kept, by session

    async def on_load(self, context: PluginContext) -> None:
        for session_id, info in (await context.sessions(self.notes)).items():
            if info.state == "deleted":
                del self.notes[session_id]
```

生物所在对话的 id 是 `context.session_store.load_meta()["session_id"]`。`SessionInfo` 有这些字段：

| 字段 | 含义 |
|---|---|
| `session_id` | 你问的那个 id。 |
| `state` | `saved`；`deleted`：用户把它删了，从它那里知道的东西都要忘掉；或 `unknown`。 |
| `hidden` | 用户是否把它归档了，或删掉了但还能恢复。这时别主动提它；用户可能再把它放出来，所以记下的东西要留着。 |
| `given_by` | 把这个对话的副本送给用户的人的名字，否则为空。那个人写的消息，在聊天记录里带有 `written_by`。 |

`unknown` 不等于删除。下面这些情况 KT 都这么回答：对话是在文件管理器里删的，或者是 KT 3.0 之前删的；对话放在 KT 不列出的文件夹里；以及 worker 连不上主机期间问到的任何对话。和别的对话合并过或拆分过的对话，只要还有带着它内容的对话在，就是 `saved`。分支是独立的对话：分支还是 `saved` 的时候，原对话可能已经是 `deleted`。在 worker 上由主机回答，因为列表在主机那边。从别的电脑拿来、又不是通过 KT 送的记录文件，看不出是谁写的。

同一个项目的所有子文件夹和 Git worktree，`project_key` 都一样，可以直接拿它当文件夹名。

把用户在你的插件选项里选的 `provider/model` 交给 `background_model()`，它就用这一个，用不了就抛错。不给的话，它只在生物自己的供应商里选，所以内容不会发给任何还没见过它的人。它先用你标了 `background: true` 的模型（[配置](configuration.md)）；没有就用 KT 已知的该供应商和厂商的小模型；再没有就用生物自己的模型（`is_own`）。后两种的推理开到最低；你标过的，或改过推理强度的，按你的设置来。`parallel` 为 `False` 表示服务器不该在生物的请求之外同时再收到一个请求，这时等这一轮结束再发。

生物[分化成两只](../guides/become-two.md)时，第二只一开始就带着插件用 `set_state` 存在对话里的数据副本。只对第一只成立的 key（比如它花了多少），写进类属性 `not_for_buds = frozenset({"spent"})`。

`examples/plugins/turn_journal.py` 把上面这些成员都用到了，只有 `build_agent()`、`memory()`、`sessions()` 和 `drives()` 除外。

---

## LLM hooks

| Hook | 签名 | 什么时候触发 | 返回值怎么处理 |
|---|---|---|---|
| `pre_llm_call` | `async pre_llm_call(messages: list[dict], **kwargs) -> list[dict] \| None` | 每次 LLM 请求之前（控制器、子代理、压缩都算）。 | `None` 保持原列表；返回新列表则替换。可以抛 `PluginBlockError`。 |
| `post_llm_call` | `async post_llm_call(messages: list[dict], response: str, usage: dict, **kwargs) -> str \| None` | 最终的 assistant 消息拼好之后。 | `None` 保持原文；返回字符串则改写它，传给下一个插件和最终输出。 |

`pre_llm_call` 把文字加在哪儿，决定这次请求花多少钱。供应商从对话开头往后做缓存，所以插在前面或写进早先消息里的文字，每变一次，它后面的内容就全部缓存失效。要加就加在末尾：写进最后一条消息，或在它后面追加一条 `user` 消息。多数情况下有比写这个 hook 更简单的办法：

| 这段文字 | 用什么给 |
|---|---|
| 一直有效，偶尔会变 | `get_prompt_content(context)`：KT 每次请求前问一次，有变化就放在最新消息旁告诉模型 |
| 只说一次，留在对话里 | `context.add_slip(text)` |
| 每次请求都不一样，比如时间 | `context.inject_message_before_llm("user", text)`：只进下一次请求 |

`post_llm_call` 改了最终的 assistant 文字时，运行时会发一个 `assistant_message_edited` 活动标记，方便界面审查这次改写。

---

## 控制模型能看到的工具

插件不用动 registry，就能缩小给模型看的工具目录。`PluginManager` 按类别对各插件给出的范围取交集，所以每个插件只能让目录变小。

| Hook | 签名 | 什么时候触发 | 返回值怎么处理 |
|---|---|---|---|
| `get_tool_visibility` | `def get_tool_visibility(context: PluginContext) -> ToolVisibility \| None` | 每次为原生请求构建 tool schema 和供应商原生工具之前，以及组装系统提示词时。 | `None` 不做限制。`ToolVisibility(allowed_tools=..., allowed_subagents=...)` 只保留列出的名字；空的 `frozenset` 把整个类别隐藏掉。 |

`ToolVisibility` 的字段：

- `allowed_tools: frozenset[str] | None`：`None` 表示不限制。
- `allowed_subagents: frozenset[str] | None`：`None` 表示不限制。
- `hidden_tools: frozenset[str]`：按名称隐藏的工具。和 `allowed_tools` 不同，它不影响其他工具，所以适合用来藏插件自己的工具。

最终的目录还要和 renderer 的可用情况取交集：声明了 `requires_renderers` 的工具，如果接着的输出里没有一个报告支持这些 renderer，就会隐藏。这份目录同时决定原生 schema 和提示词里所有点名工具的部分：`## Available Functions`、`## Function Documentation`、`## Tool guidance`、调用示例和 `{{ tools }}` 模板变量。提示词只在构建和刷新时组装，所以每次请求都在变的限制，要到下一次刷新才体现在提示词里。

## 插件能带来什么

<a id="tool-contributions"></a>

| Hook | 签名 | 什么时候触发 | 返回值怎么处理 |
|---|---|---|---|
| `contribute_user_commands` | `def contribute_user_commands() -> dict[str, UserCommand]` | 插件被加载或启用时。 | 给用户的斜杠命令，按名称。随插件一起去掉。两个命令重名会报错，除非其中恰好一个设了 `override = True`。 |
| `contribute_commands` | `def contribute_commands() -> dict[str, BaseCommand]` | 加载之后，装配控制器时。 | 文本格式下给模型用的命令，按名称。 |
| `runtime_services` | `def runtime_services(context: ToolContext) -> dict[str, Any]` | 每次工具调用时。 | 工具在 `context.runtime_services` 里按名称找到的服务。`sandbox` 就这样给出它的进程运行器和 `network_policy`。 |
| `doc_topics`、`doc_topic` | `def doc_topics(context) -> list[str]`、`def doc_topic(topic, context) -> str \| None` | 模型请求 `info("<doc_prefix>:<topic>")` 时。 | 主题名列表，和某一篇的文字；没有这个主题时返回 `None`。 |
| `contribute_termination_check` | `def contribute_termination_check() -> Callable[[TerminationContext], TerminationDecision \| None] \| None` | 装配终止条件时。 | 检查函数，或 `None`。 |
| `contribute_tools` | `def contribute_tools() -> list[BaseTool]` | 每个插件实例一次：构建 Agent 时，或插件被添加、启用、加载时。 | 插件启用期间工具保持注册，插件停用或注销时移除。名字已经被占用时抛 `PluginToolConflictError`。 |
| `contribute_subagents` | `def contribute_subagents(folders: list[Path]) -> list[SubAgentConfig]` | 构建 Agent 时、它的工作目录改变时，以及每次请求模型之前（这时在线程里调用）。 | 只要插件还启用、还在返回它们，这些子代理就存在。`folders` 是项目的文件夹，仓库根目录在最前，工作目录在最后；`project_subagents: false` 时为空。配置里或 `.kt/subagents` 里的同名子代理优先；Agent 没有的工具会略掉。 |

---

## 工具 hooks

| Hook | 签名 | 什么时候触发 | 返回值怎么处理 |
|---|---|---|---|
| `pre_tool_dispatch` | `async pre_tool_dispatch(call: ToolCallEvent, context: PluginContext) -> ToolCallEvent \| None` | 解析完、交给 executor 之前。 | `None` 保持原调用；返回事件则改写工具名或参数。可以抛 `PluginBlockError`。 |
| `pre_tool_execute` | `async pre_tool_execute(args: dict, **kwargs) -> dict \| None` | 工具马上要执行时。 | `None` 保留 `args`；返回新 dict 则替换。可以抛 `PluginBlockError`。`kwargs` 里有 `tool_name`、`job_id`。 |
| `post_tool_execute` | `async post_tool_execute(result: ToolResult, **kwargs) -> ToolResult \| None` | 工具执行完之后（出错的结果也算）。 | `None` 保留结果；返回新的 `ToolResult` 则替换。`kwargs` 里有 `tool_name`、`job_id`、`args`。 |
| `on_call_end` | `async on_call_end(call: CallEnd) -> StopTurn \| None` | 一次工具或子代理调用结束时（被拒绝的也算），在下一次请求模型之前。 | `None` 什么都不改。`StopTurn(reason)` 结束这一轮：不再问模型，用户看到 `Stopped: <reason>`，Agent 等下一条输入。 |
| `on_request` | `async on_request() -> StopTurn \| None` | 每次请求模型之前（子代理的请求也算），以及外部 Agent 开始一轮之前。生物有 Drive 在等下一轮时，两轮之间也会问：在返回 `None` 之前，这个 Drive 一直停着。 | `None` 放行。`StopTurn(reason)` 则结束这一轮，即使用户刚写了新内容。 |
| `allow_more` | `allow_more() -> bool` | 用户让生物越过结束了这一轮的上限继续干。只有 `StopTurn` 的 `parts` 里带 `more` 时才提供这个选项。 | 本插件有这样的上限、并且把它调高了，就返回 `True`；生物接着干。 |
| `money_limit` | `money_limit() -> dict \| None` | 这只生物的帮手每次要请求模型时，以及生成它自己的系统提示词时。 | `{"hard": dollars, "soft": dollars}`，用户调高过就按调高后的值：这只生物和它的帮手合计花到 `hard` 时，帮手们的这一轮也结束。没有上限时返回 `None`。 |

`CallEnd` 和 `StopTurn` 来自 `kohakuterrarium.modules.plugin`。`CallEnd` 有 `kind`（`"tool"` 或 `"subagent"`）、`name`、`args`、`ran`（调用被拒绝或没能启动时为 false）、`success` 和 `error`。取消的调用不会通知。如果这一轮里并进了外部的新输入，`StopTurn` 会被忽略，好让这条输入得到回答。在子代理里，这个 hook 结束的是这次子代理运行，父级在结果里读到原因。`StopTurn(reason, parts={"code": ..., ...})` 会把原因的组成部分一起发出去：网页上有这个 `code` 对应的文字时，用用户的语言显示，否则显示 `reason`。

---

### 子代理的授权策略

父级的插件不会自动成为子代理的插件。插件设 `inherit_fork_policy = True`（默认 `False`），就能给每个子代理加一道工具执行前的授权检查。`fork_tool_policy() -> Callable[..., Any]` 返回某一次子代理运行用的检查函数；默认实现返回 `self.pre_tool_execute`。有状态的策略应该覆盖这个工厂方法，给子代理分配它私有的状态，而不是改父级的状态。

子代理每次调用工具，运行时都在子代理自己做完参数转换之后，按父级当前启用且适用的插件来检查。检查函数收到 `args`、`tool_name`、`subagent`（子代理的名字）和执行用的关键字参数，可以是同步或异步的。返回 `None` 或原样返回参数表示放行；抛 `PluginBlockError` 表示拒绝。改动参数、改写返回值、抛出意料之外的异常，都会拦下这次调用。继承来的检查只管授权，不做转换。异步批准还在等的时候，如果适用的父级策略换了，或它们的选项变了，这次调用会被拦下并提示重试，不会按过时的批准执行。父级的预算统计、上下文 hook 和生命周期 hook 不继承。

做检查的插件要设 `guards_calls = True`，`sandbox` 和 `permgate` 都设了。它抛出 `PluginBlockError` 以外的异常时，这次调用怎么处理，看它的 `refuses_unchecked`：

- `False`（默认，`permgate` 也是）：生物自己的调用照常执行，每一次这样的调用，用户都会看到提示：它没经过检查。子代理的调用会被拒绝。
- `True`（开着拦截时的 `sandbox`）：所有调用都以 `GuardFailedError` 拒绝。生物读到的是：检查本身出错了，重试没用。用户会看到这只生物的一条警告，直到检查恢复正常或被关掉。KT 每隔几秒会再问一次出错的检查。

其他插件在 hook 里抛异常时，用户会收到提示，调用照常进行。

内置的 `sandbox` 和 `permgate` 都启用了这个机制。`permgate` 按父级当前的策略执行，“一律允许”对整个对话有效：父级、子代理，以及团队里的其他生物。

`copied_to_subagents = False`（默认 `True`）让写在父级 `default_plugins` 里的插件不在每个子代理里再实例化一份。`permgate` 设了它，因为只有父级有能向人提问的输出。

用 `group_add_node` 创建的帮手有自己的插件。`options_for_child(configured, working_dir, *, active) -> dict | None` 返回它运行本插件时必须用的选项，在它启动前应用，并存进它的对话；`configured` 是帮手配置里写的内容，`active` 表示那份配置是否启用本插件。默认返回 `None`，什么都不传下去。`sandbox` 和 `permgate` 实现了它。`refuses_child_workspace(path)` 在不允许把帮手创建到那个文件夹时返回原因，否则返回 `None`。

做把关的插件还有这些：

| 成员 | 回答什么 |
|---|---|
| `lets_more_through(options) -> bool` | 换成这些选项后，能通过的调用会不会比现在多。默认任何改动都算会。生物要放松自己的关卡之前，会先问用户。 |
| `gaps() -> list[dict]` | 关卡管着、却拦不住的东西。每项有 `what`（页面有对应文字的键）和 `names`；`first: True` 表示不用问就显示。 |
| `refuses_disable() -> bool`、`pins_working_dir() -> bool` | 生物运行中是否拒绝关掉它，或拒绝改工作目录。 |
| `is_kept_on_by_hand() -> bool` | 因为是用户开启的，这只生物创建的帮手是否也带着开启的插件。 |

这个授权约定只管得到检查函数看得懂的工具，它不是操作系统级的沙箱，也不会自动约束任意自定义工具的代码。

---

## 子代理 hooks

| Hook | 签名 | 什么时候触发 | 返回值怎么处理 |
|---|---|---|---|
| `pre_subagent_run` | `async pre_subagent_run(task: str, **kwargs) -> str \| None` | 子代理创建并启动之前。 | `None` 保持原任务；返回字符串则替换。可以抛 `PluginBlockError`。`kwargs` 里有 `name`、`job_id`、`is_background`。 |
| `post_subagent_run` | `async post_subagent_run(result: Any, **kwargs) -> Any \| None` | 子代理跑完之后（结果即将交给父级），或者被取消时：用户取消的，`result.cancelled` 为真；Agent 停止导致的，`result.interrupted` 为真。 | `None` 保留结果；返回值则替换它，被取消的结果除外。`kwargs` 里有 `name`、`job_id`。 |

---

## Callback hooks

回调 hook 全部是发出去就不管了，返回值会被忽略（例外见表）。

| Hook | 签名 | 什么时候触发 |
|---|---|---|
| `on_agent_start` | `async on_agent_start() -> None` | `agent.start()` 完成。 |
| `on_agent_stop` | `async on_agent_stop() -> None` | `agent.stop()` 已经结束了正在跑的那一轮（它的 `on_turn_end` 先发生）和后台子代理。接着是 `on_unload`。 |
| `on_event` | `async on_event(event: TriggerEvent) -> None` | 任何事件注入控制器。没有人说新的话时，比如 Gems 自己到点醒来，`event.context["routine"]` 为真。 |
| `on_turn_end` | `async on_turn_end(event: TriggerEvent, interrupted: bool) -> None` | `event` 开启的那一轮结束了，`processing_end` 还没发出。用户中途打断时 `interrupted` 为 true。 |
| `on_interrupt` | `async on_interrupt() -> None` | 用户打断 Agent。 |
| `on_session_attach` | `async on_session_attach() -> None` | 事件循环运行中接上了 session store（引擎可能在 `start()` 之后才接）。 |
| `on_task_promoted` | `async on_task_promoted(job_id: str, tool_name: str) -> None` | 直接执行的任务转到后台。 |
| `on_compact_start` | `async on_compact_start(context_length: int) -> bool \| None` | 压缩之前；子代理压缩时，它自己的插件也会收到。返回 `False` 否决这一次。 |
| `on_compact_end` | `async on_compact_end(summary: str, messages_removed: int) -> None` | 压缩完成之后。 |

---

## 往系统提示词里加内容

`BasePlugin`（在 `kohakuterrarium.modules.plugin.base`）还可以往 `prompt/aggregator.py` 组装的系统提示词里加说明文字：

```python
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext

class HouseRules(BasePlugin):
    name = "house_rules"
    priority = 50                      # lower = earlier
    prompt_renderers = frozenset()     # renderer ids whose attach/detach changes the text

    def get_prompt_content(self, context: PluginContext) -> str | dict[str, str] | None:
        return "Answer in short sentences."

    def presentation_contribution(self, context: PluginContext) -> str | None:
        return None
```

- `get_prompt_content(context) -> str | dict[str, str] | None`：返回要插入的文字块，不加任何内容就返回 `None`。KT 在生物的每次请求前问一次；和模型手里的版本不一样时，新文字放在最新消息旁告诉模型，系统提示词从下一次重建起包含它。没有变化时要返回完全相同的文字，而且要答得快：这个 hook 不是 async 的。返回 `dict` 可以分成几个有名字的部分，哪部分变了就只告知那一部分；每部分都要以自己的标题开头。
- `presentation_contribution(context) -> str | None`：返回本插件在 `## Presenting your answer` 里的那一段，或 `None`。
- `priority`：各插件内容之间的排序键。

框架自带的部分见[内置功能里的“提示词的组成部分”](builtins.md#提示词的组成部分)。自定义插件和其他插件一样，写在生物配置的 `plugins` 字段里注册。

---

## 插件的自我说明

类属性，除 `name` 外都可以不写：

| 属性 | 含义 |
|---|---|
| `name`、`description` | 配置和命令里怎么叫它，以及列表里用的一句话。 |
| `priority` | 插件之间的顺序，小的在前；不写是 50。 |
| `applies_to` | `{"agent_names": [...], "model_patterns": [...]}`：只对这些生物或模型生效。 |
| `listed`、`group_order`、`settings_at` | [列表里怎么显示它](../guides/plugins.md#插件在列表里怎么显示)。 |
| `doc_prefix` | 它在 `info` 里的手册页前缀。 |
| `prompt_renderers` | 这些 renderer 接上或断开时，它的提示词文字会变。 |
| `inherit_fork_policy`、`guards_calls`、`refuses_unchecked`、`copied_to_subagents` | 给把关插件用，见[上文](#子代理的授权策略)。 |
| `kept_by_creature` | 留在生物上的选项：子代理里那份插件拿不到，因为生物的那个实例同时算两边。 |
| `joins_services` | 在子代理里，它的 `runtime_services` 排在生物的前面。 |
| `not_for_buds` | 它的状态里，[芽体](../guides/become-two.md)开始时不带的键。 |
| `runs_code` | 它是否启动程序或运行代码，供安全检查用。 |

| 方法 | 回答什么 |
|---|---|
| `option_schema()`（类方法） | [选项](../guides/plugins.md#插件的设置)，含类型、默认值、范围和说明文字。 |
| `current_options(values)`（类方法） | 把同样的值换成现在的名字，用于改过名的选项。 |
| `standing()` | 一个词说明它现在的状态，页面有对应文字时显示在它旁边。 |

插件还能带来网页的部件和给这些部件用的函数；见 [UI 扩展](../guides/ui-extensions.md)。

---

## 编写插件

一个最小的生命周期插件：

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginBlockError

class GuardPlugin(BasePlugin):
    async def pre_tool_execute(self, args, **kwargs):
        if kwargs.get("tool_name") == "bash" and "rm -rf" in args.get("command", ""):
            raise PluginBlockError("unsafe command")
        return None  # keep args unchanged
```

在生物配置里注册：

```yaml
plugins:
  - name: guard
    type: custom
    module: ./plugins/guard.py
    class: GuardPlugin
```

运行中用 `/plugin toggle guard` 启用或停用（见[内置功能的用户命令](builtins.md#用户命令)），或者调用 HTTP 的插件开关端点。

---

## 延伸阅读

- 概念：[插件](../concepts/modules/plugin.md)、[用法模式](../concepts/patterns.md)。
- 指南：[插件](../guides/plugins.md)、[自定义模块](../guides/custom-modules.md)。
- 参考：[Python API](python.md)、[配置文件参考](configuration.md)、[内置功能](builtins.md)。
