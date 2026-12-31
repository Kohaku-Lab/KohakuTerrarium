---
title: 外部生物
summary: 把外部的 Agent harness 当一只生物来跑：绑定到扩展包里的后端，挑选它用 KT 的哪些接口。
tags:
  - guides
  - creature
  - packages
---

# 外部生物

外部生物的控制器（推理循环和模型）是一个外部的 Agent harness，也就是自己跑循环的程序或服务。扩展包要实现这样一只生物，就继承 `kohakuterrarium.external.ExternalCreature` 写一个子类。

`ExternalCreature` 继承 KT 的生物运行时类（`Agent`）。引擎、Studio、HTTP/WS API、网页界面、TUI、频道、输出转发和对话记录，用它和用任何别的生物完全一样。只有一步不同：普通生物跑 KT 的控制器循环，外部生物调用子类的 `run_turn`。

有两个扩展包带着现成能用的外部生物，前提是对应的程序已经在这台电脑上装好并登录：[`@kt-claude-code`](https://github.com/Kohaku-Lab/kt-claude-code) 对应 Claude Code，[`@kt-agy`](https://github.com/Kohaku-Lab/kt-agy) 对应 Google Antigravity（先 `kt install @kt-agy`，再 `kt run @kt-agy/creatures/agy`）。[连接 Claude Code、Codex、agy 等](connect-agents.md)会替你安装并启动它们。这一页剩下的内容讲怎么自己写一个。

**循环归 harness 管。** KT 从不一步步驱动 harness，也从不把 harness 或它的后端当模型用。KT 给 harness 提供的东西（工具、子代理、策略、确认、输出）都是服务，由 harness 来调用。

## 写一个子类

```python
from kohakuterrarium.external import ExternalCreature


class MyHarnessCreature(ExternalCreature):
    interfaces = frozenset({"converse", "tools", "steer", "interrupt", "usage"})

    async def open_harness(self):
        self.client = await connect_to_harness(
            model=self.llm.model,
            system_prompt=self.host.system_prompt(),
            tools=self.host.tools(),
        )

    async def close_harness(self):
        await self.client.close()

    async def run_turn(self, inputs):
        async for event in self.client.turn([item.text for item in inputs]):
            if event.kind == "text":
                await self.host.emit_text(event.text)
            elif event.kind == "tool_call":
                result = await self.host.execute_tool(event.name, event.args, event.id)
                await self.client.send_tool_result(event.id, result.text, result.is_error)
            elif event.kind == "usage":
                await self.host.emit_usage({"context_used": event.used, "context_size": event.size})

    async def steer(self, inputs):
        await self.client.add_input([item.text for item in inputs])

    async def interrupt_turn(self):
        await self.client.cancel()
```

harness 的一轮结束时，`run_turn` 返回。harness 说的话、做的事都通过 `self.host` 上报；KT 把它们变成普通轮次产生的那种输出事件、活动和对话记录。

## 子类的 hook

| Hook | 接口 | 什么时候调用 |
| --- | --- | --- |
| `async open_harness()` | 总是 | Agent 启动之后（失败的话下一轮重试） |
| `async close_harness()` | 总是 | Agent 停止之后 |
| `async run_turn(inputs)` | `converse` | 每轮一次，参数是一组 `ExternalInput` |
| `async steer(inputs)` | `steer` | 一轮运行中又来了输入；用户的消息开头带 KT 的一句说明：手上的任务仍然算数 |
| `async interrupt_turn()` | `interrupt` | 用户中断正在运行的一轮 |
| `harness_state() -> dict` | `resume` | 每轮之后和停止时；返回值保存在对话记录里 |
| `async restore_harness(state)` | `resume` | 继续对话后的第一轮之前，在保存状态的那台机器上调用；接不下去就抛异常 |
| `harness_place() -> str` | `fork` | 和 `harness_state()` 一起调用：这一轮之后，harness 那边的对话停在哪里；说不出来就返回 `""` |
| `async fork_harness(state, place)` | `fork` | 对话的副本（回答下面的分支按钮、`/fork`）第一次打开时，代替 `restore_harness`：把 `state` 对应的对话复制到 `place` 为止，在副本里继续，原来的对话不动；复制不了就抛异常 |
| `async set_model(model, options)` | `model` | 切换模型后，下一轮之前 |
| `async system_prompt_changed(prompt)` | `system_prompt` | `host.system_prompt()` 换了新文本时：第一轮之前、harness 压缩之后（`compact_done`）、`update_system_prompt(replace=True)` 之后、换了模型、没有恢复到保存的状态，以及一天没有轮次之后又有变化 |

声明了某个接口却没实现对应的 hook，定义类时就抛 `TypeError`；接口名不认识、缺了 `converse` 也一样。

`ExternalInput` 带有 `text`、`kind`（KT 的事件类型：`user_input`、`channel_message`、`trigger` 等）、`images`（图片部分，内容是 `data:` URL）、`source`、`channel`、`sender`、原始事件的 `metadata`，还有 `files`：`text` 里写出名称和本机位置的那些文件，没有声明 `images` 时也包括图片。

## 接口和默认行为

`ExternalCreature.interfaces` 是子类实现了的那部分接口。每个接口都可以不写；KT 就用下面的默认行为，其他部分照常工作，不用改。

| 接口 | 声明了 | 没声明（默认） |
| --- | --- | --- |
| `converse` | 必须声明 | — |
| `system_prompt` | harness 采用 `host.system_prompt()`；之后有变化，以文字形式放在下一条输入前面 | harness 用自己的提示词 |
| `tools` | `host.tools()` / `host.execute_tool()` | harness 拿不到 KT 的工具 |
| `subagents` | `host.subagents()` / `host.run_subagent()` | 不提供子代理 |
| `triggers` | 输入里是消息原文；来源看 `kind`、`channel`、`sender` | 触发器和频道事件仍作为对话输入送达，格式和 KT 控制器用的一样 |
| `steer` | 一轮中途的输入交给 `steer()` | 中途的输入排队，成为下一轮 |
| `plugin_hooks` | harness 的内置工具走 `host.pre_tool_hook()` | 内置工具不经过 KT 插件的判定（经 `execute_tool` 运行的 KT 工具总会走插件链） |
| `approvals` | `host.request_approval()` | 没有来回确认 |
| `interrupt` | `interrupt_turn()` 让 harness 停下 | 中断只给这一轮打标记，并取消它在等的 KT 工具调用；harness 结束时这一轮才结束 |
| `resume` | 保存并恢复 harness 的状态；换了机器，或 `restore_harness` 抛异常时，开一个新对话，聊天里会说明（类上写 `resumes_anywhere = True`：状态在任何机器上都有效） | 继续对话时启动一个全新的 harness；对话历史照样显示 |
| `fork` | 对话的副本会得到 harness 对话的副本，切在副本开始的地方 | 副本开一个新的 harness 对话，之前说过的内容以文本交给它，聊天里会说明。不知道该切在哪里、在另一台机器上，或 `fork_harness` 抛异常时也一样 |
| `model` | 允许的切换交给 `set_model()` | 拒绝切换模型，并给出清楚的提示 |
| `usage` | `host.emit_usage()` 更新 Token 和上下文占用；带 `cost_usd` 时还更新 Agent 报上来的美元金额。`prompt_tokens` 是这一轮的全部输入，缓存部分也算；`context_used` 是上下文用了多少 | 不更新用量 |
| `activity` | `host.emit_activity()` 显示内置工具调用 | 不显示内置工具调用 |
| `thoughts` | `host.emit_thought()` 显示思考过程 | 思考过程丢掉 |
| `images` | 输入的图片会传过去；`host.emit_image()` 显示图片 | `text` 写出每张输入图片的文件路径；输出的图片丢掉 |
| `compaction` | `emit_activity("compact_start" / "compact_done")` 显示 harness 的压缩 | 不显示 |
| `history_edit` | 子类重写 `regenerate_last_response`、`edit_and_rerun`、`rewind_to` | 重新生成、编辑、回退、接着别的分支做，都回复 “not supported by this creature”；切换 `/branch` 还要重写 `select_branch` |

外部生物一律是这样：KT 的压缩关闭（`/compact` 回复“未配置上下文压缩。”），LLM 层的插件 hook（`pre_llm_call`、`post_llm_call`）从不触发，因为根本没有 KT 的模型调用。它也不能[分化成两只](become-two.md)，因为 KT 手里只有它对话的一部分。界面上也不提供这个操作。

<a id="host-服务"></a>

## 宿主服务

`self.host` 是一个 `ExternalHost`。

- **`system_prompt()`**：渲染好的生物 `system.md`（或用 `update_system_prompt(replace=True)` 设的提示词），插件提供时还有 “Presenting your answer” 一节，生物声明了 `tools` 时还有团队和 MCP 两节，以及每一次 `update_system_prompt` 追加的内容。KT 的工具清单、工具文档、调用语法、输出格式和执行模型这几节永远不包含在内。只要 harness 的对话还在继续，它返回的文本就不变，harness 的提示词缓存因此一直有效；打开或继续对话时原样传过去。
- **`begins_anew()`**：生物运行中 harness 丢了它的对话、要开一个新对话时调用它，要在为新对话取 `system_prompt()` 之前调用。聊天会说明这只生物不知道之前说过什么，提示词和记忆里的笔记会再给它一次。继续对话时发现对话丢了，则由 `restore_harness` 抛异常来告知。
- **`tools()`** 为生物看得见、且开着的工具返回 `ExternalTool(name, description, parameters)`（工具开关和插件的可见性都生效）。**`execute_tool(name, args, call_id)`** 经过 `pre_tool_dispatch`、执行器和它的 `pre/post_tool_execute` 链（sandbox、permgate、repeat guard、budget 等）运行真正的 KT 工具，像模型发起的工具调用一样记录下来，返回 `ExternalToolResult(text, images, is_error, job_id, metadata)`。调用总是跑完才返回；中断会取消它们。
- **`subagents()`** / **`run_subagent(name, task, call_id)`** 运行普通的 KT 子代理。子代理要有自己的模型：要继承父级模型的子代理会报一个清楚的错误；上下文分叉类的子代理不提供。
- **`pre_tool_hook(name, args, *, call_id="", call_name="")`** 为 harness 的内置工具跑一遍 `pre_tool_execute` 插件链，但什么都不执行，返回 `HookDecision`（`allow`，带新 `args` 的 `modify`，或带 `message` 的 `deny`）。内置工具按它像哪个 KT 工具来命名（`bash`、`read`、`write` 等），这样认路径、认命令的插件才能套用规则。`agreed` 为 true 表示用户已经就这一次调用被问过并且允许了：让 harness 直接运行，别再自己问。`call_id` 和 `call_name` 就是这次调用在 `emit_activity` 里的 `id` 和 `name`；它那一行会显示用户怎么回答的。
- **`request_approval(title, details, options, *, default=None, timeout_s=None, tool="", args=None, call_id="", call_name="")`** 问用户，返回选中项的 id（没人回答时返回默认值）。问的是某个工具调用时，像 `pre_tool_hook` 那样给 `tool` 和 `args`，选项带上 ACP 里的 `kind`：`allow_once` 和 `reject_once` 各一个。这时用户看到的是 KT 自己在工具调用前的询问，用用户的语言显示，还带“这个对话里一律允许 …”和“全部允许，以后不再问”。用户以前选过这两项之一时就不再问，直接返回 `allow_once` 的 id。`allow_always` 类的选项不显示，由 KT 的“这个对话里一律允许 …”代替。`call_id` 和 `call_name` 同 `pre_tool_hook`。不给 `tool` 时，你的 `title`、`details` 和选项文字原样显示。
- **输出接收端**：`emit_text`、`emit_thought`、`emit_activity(kind, payload)`（`tool_start` / `tool_update` / `tool_done` / `tool_error`，带 `id`、`name`、`args`、`output`、`error`）、`emit_usage`、`emit_image` 和 `end_turn(reason, error=None)`。没声明对应接口时，接收端直接丢掉收到的内容。`end_turn` 之后的输出也丢掉。
- **20 秒什么都没来**时，聊天会像对模型那样提示：服务收到了请求，还没开始回答。这个时间从一轮开始和最后一个工具调用结束时算起，直到出现文字或下一个调用。有思考内容就说明模型在思考。在 `run_turn` 里，`tell_sign(Sign.THINKS)` 不带文字也能表达“在思考”，`tell_sign(Sign.WORKS)` 表示还活着（`kohakuterrarium.llm.stream.signs`）。在里面调用 `tell_again(attempt, of)` 表示某个服务没响应、harness 正在重新请求，聊天会立刻显示。没声明 `activity` 的 harness 不会有这种提示行：KT 不知道它有没有在调工具。
- **`session_store`**：生物的对话记录存储，或 `None`。

## 把后端绑定到生物类

扩展包的 `llm_backends:` 条目多了一个 `creature_class`：

```yaml
llm_backends:
  - name: my-harness
    module: my_pkg.harness
    class: HarnessProvider        # optional when creature_class is set
    creature_class: MyHarnessCreature   # or "other.module:Class"
    credentials: external

llm_presets:
  - {name: fast, provider: my-harness, model: fast-model}
  - {name: deep, provider: my-harness, model: deep-model}
```

- 选了绑定后端的模型（`llm=`、`llm_profile:`、默认模型、配方、继续的对话），构建出来的就是绑定的那个类，而不是普通生物。所有构建路径都经过 `Agent(...)`，由它做这个选择。
- 外部生物的 `agent.llm` 只是一个身份句柄（模型名、标识符、上下文大小），给状态显示用。任何把它当模型来用的尝试都抛 `ExternalBackendBindingError`。写了供应商 `class` 的话，它用来列模型（`model_discovery`）和供 `kt doctor` 使用；KT 从不把它构建成模型。
- 在别的任何地方，KT 都拒绝把绑定后端当模型用：普通生物的模型、压缩或摘要模型、子代理模型、`validate.ping`。`validate.llm` / `kt doctor` 改为检查生物类能不能导入。

<a id="模型选择标志"></a>

### 模型选择开关

绑定条目上有两个可选的布尔值，限制生物能选哪些模型。两个默认都是 `false`，都要求有 `creature_class`：

```yaml
llm_backends:
  - name: my-harness
    creature_class: my_pkg.harness:MyHarnessCreature
    exclusive_models: true   # only MyHarnessCreature creatures may select these models
    locked_creature: true    # MyHarnessCreature creatures may select only these models
```

| 开关 | 作用 | 拒绝时的提示 |
| --- | --- | --- |
| `exclusive_models` | 只有本条目 `creature_class` 的生物能选这个后端的模型。 | `Models of backend 'X' can only be used by <class> creatures` |
| `locked_creature` | 本条目 `creature_class` 的生物只能选这个后端的模型。 | `This creature ('name') can only use models of backend 'X'` |

- 每一次切换模型都检查这两个开关：`agent.switch_model()`、CLI 和 TUI 里的 `/model`、Studio，以及 HTTP 的切换路由（返回 `400`）。拒绝时抛 `ModelSelectionRestrictedError`（一种 `ValueError`），当前模型保持不变。
- 模型选择器用同一条规则。模型列表（`/api/settings/models`、`/api/configs/models`、profile、后端记录和类型、发现到的条目）带 `exclusive_to`：值是 `creature_class` 的 id，或 `null`。生物状态带 `creature_class`（有后端绑定了这只生物的类时是那个 id）和 `locked_backend`（后端名，或 `null`）。网页的模型切换器会藏起 `exclusive_to` 和生物的类对不上的后端；设了 `locked_backend` 时只显示它。`/model` 和 TUI 的选择器只列可以选的模型。
- 两个开关都关着时，KT 不加任何选择规则。普通生物选了某个绑定后端的模型，仍会走到供应商构建这一步，那里拒绝绑定后端（`ExternalBackendBindingError`）。声明了 `model` 的外部生物，每次选择都在下一轮之前从 `set_model()` 收到（别的后端的模型也一样），可以在里面拒绝；失败时恢复旧模型。没声明 `model` 时，所有切换都以 `ExternalCreatureUnsupportedError` 拒绝。

## 测试一个扩展包

`kohakuterrarium.testing.external.ScriptedExternalCreature` 通过 host 按轮次脚本演出，并记录 KT 交给它的东西。想测某个默认行为，就写一个 `interfaces` 更少的子类；想端到端测一个扩展包的绑定，就把它绑到一个测试后端上。
