---
title: 外部生物
summary: 把外部 Agent harness 作为生物运行，绑定到包提供的后端，并选择它使用哪些 KT 接口。
tags:
  - guides
  - creature
  - packages
---

# 外部生物

外部生物是控制器（思考的循环和模型）由别的 Agent 程序提供的生物。这种自己跑完整个循环的程序或服务，这里叫 harness。包通过继承 `kohakuterrarium.external.ExternalCreature` 来实现它。

`ExternalCreature` 继承 KT 的生物运行期类（`Agent`）。引擎、Studio、HTTP/WS API、Web UI、TUI、频道、输出接线与会话都像对待其他生物一样使用它。不同的只有一步：一般生物运行 KT 的控制器循环，外部生物改为调用你写的 `run_turn`。

有两个包带来可以直接使用的外部生物，只要那个程序已在这台电脑上安装并登录：[`@kt-claude-code`](https://github.com/Kohaku-Lab/kt-claude-code)（Claude Code）和 [`@kt-agy`](https://github.com/Kohaku-Lab/kt-agy)（Google Antigravity；先 `kt install @kt-agy`，再 `kt run @kt-agy/creatures/agy`）。[连接 Claude Code、Codex、agy 等](connect-agents.md)会替你安装并启动它们。本页其余部分说明如何自己写一个。

**循环是 harness 的。** KT 不会一步一步指挥它，也不会把它当成模型来用。KT 提供的工具、子代理、规则、批准和输出，都由 harness 在需要时来调用。

## 编写子类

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

`run_turn` 在 harness 的一轮结束时返回。harness 的所有输出和动作都通过 `self.host` 报告；KT 把它们转成与普通轮次相同的输出事件、活动和会话记录。

## 子类钩子

| 钩子 | 接口 | 调用时机 |
| --- | --- | --- |
| `async open_harness()` | 始终 | Agent 启动之后（失败时在下一轮重试） |
| `async close_harness()` | 始终 | Agent 停止之后 |
| `async run_turn(inputs)` | `converse` | 每一轮一次，参数是 `ExternalInput` 列表 |
| `async steer(inputs)` | `steer` | 轮次运行中到达的输入；用户的消息以 KT 的附注开头，说明手上的任务依然有效 |
| `async interrupt_turn()` | `interrupt` | 用户中断正在运行的轮次 |
| `harness_state() -> dict` | `resume` | 每一轮之后和停止时；保存在会话中 |
| `async restore_harness(state)` | `resume` | 恢复的会话的第一轮之前，且在保存状态的那台机器上；无法用它继续时抛出异常 |
| `harness_place() -> str` | `fork` | 和 `harness_state()` 一起调用：这一轮之后，harness 的对话停在哪里；说不出来就返回 `""` |
| `async fork_harness(state, place)` | `fork` | 会话的副本（“从这里开个新对话继续”、`/fork`）第一次打开时，代替 `restore_harness`：复制 `state` 的对话到 `place` 为止，在副本里继续，原来的对话不动；没办法复制就抛出异常 |
| `async set_model(model, options)` | `model` | 切换模型后的下一轮之前 |
| `async system_prompt_changed(prompt)` | `system_prompt` | `host.system_prompt()` 换成新的文字时：第一轮之前、harness 压缩之后（`compact_done`）、`update_system_prompt(replace=True)` 之后、换了模型、没有恢复保存的状态，以及一天没有轮次之后又有改变 |

声明了接口却没有实现对应钩子、使用未知接口名、或缺少 `converse`，都会在定义类时抛出 `TypeError`。

`ExternalInput` 包含 `text`、`kind`（KT 事件类型：`user_input`、`channel_message`、`trigger` 等）、`images`（图片部分）、`source`、`channel`、`sender` 以及原始事件 `metadata`。

## 接口与默认处理

`ExternalCreature.interfaces` 是子类实现的接口子集。每个接口都可以不声明；KT 会使用下面的默认处理，KT 的其他部分无需任何修改即可正常工作。

| 接口 | 声明时 | 未声明时（默认） |
| --- | --- | --- |
| `converse` | 必需 | — |
| `system_prompt` | harness 使用 `host.system_prompt()`；之后的改变以文字放在下一个输入之前 | harness 使用自己的提示词 |
| `tools` | `host.tools()` / `host.execute_tool()` | harness 不获得 KT 工具 |
| `subagents` | `host.subagents()` / `host.run_subagent()` | 不提供子代理 |
| `triggers` | 输入携带原始消息文本；`kind`、`channel`、`sender` 说明来源 | 触发器和频道事件仍作为对话输入送达，格式与 KT 控制器相同 |
| `steer` | 轮次中的输入交给 `steer()` | 轮次中的输入排队，当前这一轮结束后作为下一轮送达 |
| `plugin_hooks` | 对 harness 内置工具使用 `host.pre_tool_hook()` | 内置工具不经过 KT 插件判定（通过 `execute_tool` 执行的 KT 工具始终经过插件链） |
| `approvals` | `host.request_approval()` | 没有审批往返 |
| `interrupt` | `interrupt_turn()` 请求 harness 停止 | 中断只标记轮次并取消它正在等待的 KT 工具调用；轮次在 harness 结束时结束 |
| `resume` | 保存并恢复 harness 状态；在另一台机器上，或 `restore_harness` 抛出异常时，会开始新的对话，聊天里会说明（类上的 `resumes_anywhere = True`：状态在每台机器上都有效） | 恢复的会话启动新的 harness；会话历史仍然可见 |
| `fork` | 会话的副本会得到 harness 对话的副本，切在副本开始的地方 | 副本会开始新的 harness 对话，并以文本得到之前说过的内容，聊天里会说明。不知道切在哪里、在另一台机器上，或 `fork_harness` 抛出异常时也一样 |
| `model` | 允许的切换会调用 `set_model()` | 拒绝切换模型并给出明确信息 |
| `usage` | `host.emit_usage()` 更新 Token 和上下文占用；带 `cost_usd` 时也更新代理程序报告的金额。`prompt_tokens` 是这一轮的全部输入，包括缓存的部分；`context_used` 是上下文目前的占用量 | 没有用量更新 |
| `activity` | `host.emit_activity()` 显示内置工具调用 | 不显示内置工具调用 |
| `thoughts` | `host.emit_thought()` 显示推理内容 | 丢弃推理内容 |
| `images` | 传入输入图片；`host.emit_image()` 显示图片 | 图片替换为简短说明；输出图片被丢弃 |
| `compaction` | `emit_activity("compact_start" / "compact_done")` 显示 harness 的压缩 | 不显示 |
| `history_edit` | 子类覆盖 `regenerate_last_response`、`edit_and_rerun`、`rewind_to` | 重新生成 / 编辑 / 回退 / 从其他分支继续都回答“此生物不支持”；`/branch` 切换还需要覆盖 `select_branch` |

外部生物始终如此：KT 压缩关闭（`/compact` 回答 "Compaction not configured."），LLM 级插件钩子（`pre_llm_call`、`post_llm_call`）从不触发，因为不会发生 KT 模型调用。它也不能[分化成两只](become-two.md)，因为 KT 只有它对话的一部分。

## Host 服务

`self.host` 是一个 `ExternalHost`。

- **`system_prompt()`**：渲染后的 `system.md`（或用 `update_system_prompt(replace=True)` 设置的提示词）、插件提供时的“Presenting your answer”段、生物声明 `tools` 时的群组和 MCP 段，以及所有 `update_system_prompt` 追加内容。从不包含 KT 的工具清单、工具文档、调用语法、输出格式和执行模型段。harness 的对话持续期间它一直返回同样的文字，harness 的提示词缓存因此保持有效；打开或恢复对话时原样传入。
- **`begins_anew()`**：harness 在生物运行中失去了对话、要开始新的对话时调用，并且要在为新对话取用 `system_prompt()` 之前。聊天会说这只生物不知道之前说过什么，提示词与记忆里的笔记也会再给一次。恢复会话时失去的对话，由 `restore_harness` 抛出异常来表示。
- **`tools()`** 返回生物可见且已开启的工具的 `ExternalTool(name, description, parameters)`（工具开关和插件可见性生效）。**`execute_tool(name, args, call_id)`** 通过 `pre_tool_dispatch`、执行器及其 `pre/post_tool_execute` 链（sandbox、permgate、repeat guard、budget 等）运行真正的 KT 工具，像模型工具调用一样记录，并返回 `ExternalToolResult(text, images, is_error, job_id, metadata)`。调用总是运行完成后才返回；中断会取消它们。
- **`subagents()`** / **`run_subagent(name, task, call_id)`** 运行普通的 KT 子代理。子代理需要自己的模型：继承父模型的子代理会以明确的错误失败，上下文分叉类子代理不会提供。
- **`pre_tool_hook(name, args, *, call_id="", call_name="")`** 为 harness 内置工具运行 `pre_tool_execute` 插件链但不执行任何东西，返回 `HookDecision`（`allow`、带新 `args` 的 `modify`、或带 `message` 的 `deny`）。请按相近的 KT 工具命名内置工具（`bash`、`read`、`write` 等），以便感知路径和命令的插件应用其规则。`agreed` 为真时，用户已经被问过这一次调用并且允许了：harness 不要再问一次。`call_id` 和 `call_name` 是这次调用在 `emit_activity` 里的 `id` 和 `name`；用户的回答会显示在它那一行。
- **`request_approval(title, details, options, *, default=None, timeout_s=None, tool="", args=None, call_id="", call_name="")`** 询问用户，返回所选选项 id（无人回答时返回默认值）。问的是工具调用时，像 `pre_tool_hook` 那样给出 `tool` 和 `args`，选项要带 ACP 的 `kind`：`allow_once` 和 `reject_once` 各一个。用户看到的就是 KT 自己在工具调用前的询问，用他们的语言，并有“这个会话都允许”和“全部允许，以后不再问”。以前选过其中之一时不会再问，直接返回 `allow_once` 的 id。`allow_always` 的选项不会显示，由 KT 的“这个会话都允许”代替。`call_id` 和 `call_name` 同 `pre_tool_hook`。没有 `tool` 时，照原样显示你的 `title`、`details` 和选项文字。
- **输出接收器**：`emit_text`、`emit_thought`、`emit_activity(kind, payload)`（`tool_start` / `tool_update` / `tool_done` / `tool_error`，payload 含 `id`、`name`、`args`、`output`、`error`）、`emit_usage`、`emit_image` 和 `end_turn(reason, error=None)`。未声明接口的接收器会丢弃输入；`end_turn` 之后的输出被丢弃。
- **什么都没来**的时间到了 20 秒，聊天会像对模型一样，说服务收到了请求，还没有开始回答。时间从这一轮开始、以及最后一个工具调用结束时算起，到有文字或下一个调用为止。有推理内容时改说模型在思考。在 `run_turn` 里，`tell_sign(Sign.THINKS)` 不带文字也能告知这件事，`tell_sign(Sign.WORKS)` 表示有动静（`kohakuterrarium.llm.stream.signs`）。`tell_again(attempt, of)` 表示服务没有回答、harness 正在再问一次，聊天会立刻显示。没有声明 `activity` 的 harness 不会有这一行，因为 KT 不知道它的工具调用。
- **`session_store`**：生物的会话存储，或 `None`。

## 将后端绑定到生物类

包的 `llm_backends:` 条目新增 `creature_class`：

```yaml
llm_backends:
  - name: my-harness
    module: my_pkg.harness
    class: HarnessProvider        # 设置 creature_class 时可省略
    creature_class: MyHarnessCreature   # 或 "other.module:Class"
    credentials: external

llm_presets:
  - {name: fast, provider: my-harness, model: fast-model}
  - {name: deep, provider: my-harness, model: deep-model}
```

- 选择绑定后端的模型（`llm=`、`llm_profile:`、默认模型、recipe、恢复的会话）时，构建的是绑定的类而不是普通生物。所有构建路径都经过 `Agent(...)`，由它做出选择。
- 外部生物的 `agent.llm` 是一个身份句柄（模型名、标识符、上下文大小），供状态显示使用。任何把它当作模型使用的尝试都会抛出 `ExternalBackendBindingError`。存在时，供应商 `class` 用于模型列表（`model_discovery`）和 `kt doctor`；KT 从不把它构建为模型。
- KT 在其他地方都拒绝把绑定后端当作模型：普通生物的模型、压缩或摘要模型、子代理模型、`validate.ping`。`validate.llm` / `kt doctor` 改为检查生物类能否导入。

<a id="模型选择标志"></a>

### 选择模型的选项

已绑定条目可以设置两个可选布尔值，限制生物可以选择的模型。两者默认都是 `false`，且都需要 `creature_class`：

```yaml
llm_backends:
  - name: my-harness
    creature_class: my_pkg.harness:MyHarnessCreature
    exclusive_models: true   # 只有 MyHarnessCreature Creature 可以选择这些模型
    locked_creature: true    # MyHarnessCreature Creature 只能选择这些模型
```

| 标志 | 效果 | 拒绝信息 |
| --- | --- | --- |
| `exclusive_models` | 只有该条目 `creature_class` 的生物可以选择此后端的模型。 | `Models of backend 'X' can only be used by <class> creatures` |
| `locked_creature` | 该条目 `creature_class` 的生物只能选择此后端的模型。 | `This creature ('name') can only use models of backend 'X'` |

- 每次切换模型都会检查标志：`agent.switch_model()`、CLI 与 TUI 中的 `/model`、Studio，以及 HTTP 切换路由（返回 `400`）。拒绝时抛出 `ModelSelectionRestrictedError`（一种 `ValueError`），当前模型保持不变。
- 选择器使用同一规则。模型列表（`/api/settings/models`、`/api/configs/models`、profiles、后端记录与类型、发现结果行）带有 `exclusive_to`：`creature_class` 的 id，或 `null`。生物状态带有 `creature_class`（后端绑定了该生物的类时为其 id）和 `locked_backend`（后端名称，或 `null`）。Web 模型切换器隐藏 `exclusive_to` 与当前生物类不同的后端；设置了 `locked_backend` 时只显示该后端。`/model` 与 TUI 选择器只列出可选择的模型。
- 两个标志都关闭时，KT 不添加任何选择规则。普通生物选择已绑定后端的模型时仍会进入供应商构建流程，该流程拒绝已绑定的后端（`ExternalBackendBindingError`）。声明了 `model` 的外部生物会在下一轮之前通过 `set_model()` 收到每次选择（包括其他后端的模型），并可以在其中拒绝；失败时恢复旧模型。未声明 `model` 时，所有切换都会以 `ExternalCreatureUnsupportedError` 拒绝。

## 测试包

`kohakuterrarium.testing.external.ScriptedExternalCreature` 通过 host 播放轮次脚本，并记录 KT 交给它的内容。用更窄的 `interfaces` 子类化它即可测试默认处理，或把它绑定到测试后端来端到端测试包的绑定。
