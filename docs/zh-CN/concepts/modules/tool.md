---
title: 工具 (Tool)
summary: LLM 可调用的具名能力：shell 命令、文件编辑、网页搜寻等等。
tags:
  - concepts
  - module
  - tool
---

# 工具

## 它是什么

**工具 (tool)** 是 Agent *做事* 的方式。它是一种向控制器注册的可执行能力，LLM 可以用名称加上参数来调用它。

在多数人的心智模型里，工具就是「LLM 可以调用的函数」：`bash`、`read`、`write`、`grep`、`web_search`。这样说没错，但还不完整。工具也可以是通往另一个 Agent 的消息总线、状态机控制柄、嵌套生物、权限闸门，或同时兼具这些身分。

## 为什么它存在

聊天机器人只有嘴。工具让 Agent 长出手。没有工具时，LLM 只能说话；有了工具，它就能在世界里做各种工作。

这个框架的工作，是让工具执行变成 **容易使用，也容易撰写**：感知串流的派发、平行执行、上下文传播、背景作业，以及型别化中继数据。每个既有 Agent 产品几乎都会重做其中某个子集；把它一次做好放进底层，就不用一直重复造轮子。

## 我们怎么定义它

一个工具会实现：

- 一个 **名称** 与简短描述（自动插入 system prompt）
- 一份 **args schema**（`parameters`），相容于 JSON Schema
- 一个非同步 **`execute(args, context)` → `ToolResult`**
- 一种 **执行模式**：`direct`（默认）、`background` 或 `stateful`
- 可选的 **完整文件**（`get_full_documentation()`），透过 `info` 框架命令按需加载
- 可选的 **prompt 贡献**：一小段提示，在组合好的 system prompt 里出现一次
- 可选的 **并行信息**：这个工具能不能和其他会改动东西的工具同时执行

工具分成两大类：

- **由 executor 执行的工具**：一般情况，executor 调用工具的 Python 实现。
- **Provider-native 工具**：由 provider 自己执行。它仍出现在 registry 与 prompt 里，但 executor 不会执行它；LLM provider 把它转成自己的工具声明，并把结构化的内容带回来。典型例子是 Codex 托管的工具与 Codex 上的 `web_search`。

执行模式：

- **Direct**：在同一轮中等待工具完成；结果会作为 `tool_complete` 事件回馈。
- **Background**：提交后立即返回；结果会在之后的事件中送达。
- **Stateful**：跨多轮互动；像 generator 一样的工具，可产出中间结果供 Agent 响应。

### 取消与结清

对 executor 拥有的工具，`await executor.cancel(job_id)` 返回是否发出了取消请求。它不会等工具结束，也不会等结果到达控制器。未知或已完成的任务返回 `False`。

有三个不同的界线：

1. **已请求取消。** 任务已被要求停止。在它运行或做异步清理期间，job 仍是 `RUNNING`；它仍出现在运行中 job 的查询里，并挡住切换分支、修改与重新生成。
2. **运行已结清。** 工具已返回，或取消已展开完毕。executor 记录它的终结状态与结果。取消生效时得到 `CANCELLED` 与 `JobResult.cancelled=True`，包括任务第一次运行之前的取消。压下取消的工具则保留它实际的成功或错误结果。
3. **完成交接已结清。** 要送达的结果已经过它的完成所有者，而且 agent 等待中或进行中的输入处理已经结束。交接期间仍不能切换历史分支、修改或重新生成。当前分支上的一般输入，依平常的规则仍可接受。

声明为后台的工具，与运行中转为后台的直接工具，有相同的取消结果。前者由 executor 拥有完成的送达，后者由转后台的 handle 拥有；两者只会有其一，不会为同一个结果各通知一次。关闭控制器通知的工具不需要反馈回合。

`executor.wait_for(job_id)` 等待的是运行，不是控制器取用结果。取消是协作式的，不会还原外部的副作用。因此，不返回或不结束取消的工具会一直挡住那些历史操作。直接工具调用被中断之后，下一回合也会等到它的结果能与该调用配对，最多五秒：到时还没结束的工具，会先替它回答（“可能还在运行”），生物继续工作，只有这个 job 还列为运行中。单独停止一个调用也一样：回合不等它，继续下去。这种 job 之后才返回的内容留在 job 上，不会再告诉生物一次。再一次中断可以撤回那个等待中的回合。这份契约不保证崩溃安全的运行，也不保证外部副作用恰好发生一次。

## 我们怎么实现它

工具会注册到 `Registry`（`core/registry.py`）。控制器的 stream parser 会在工具块结束时检测到它，并立刻调用 `Executor.submit_from_event(...)`。executor 会创建 `asyncio.Task`；多个工具可并行运行。

在原生工具调用模式下，provider 还会收到每个已注册工具的结构化 schema。Provider-native 工具不经 executor 运行，而是作为原生能力交给 provider。

每次工具运行都会收到一个 `ToolContext`，其中带有：

- 生物的工作目录；
- 会话（记忆、私有频道）；
- 环境（共享频道，如果有的话）；
- 文件防护（先读后写、路径安全）；
- 文件读取状态（用于去重）；
- agent 名称；
- job store（让 `wait` / `read_job` 框架命令能找到这个工具的作业）。

内置工具包含 shell（`bash`）、Python（`python`）、文件操作（`read`、`write`、`edit`、`multi_edit`）、搜索（`glob`、`grep`、`tree`）、Web（`web_fetch`、`web_search`）、通讯（`send_message`）、记忆（`memory`、`search_history`）、内省（`info`、`stop_task`）、provider-native 媒体（使用 Codex 登录时的 `image_gen`），以及图管理（`group_add_node`、`group_channel`、`group_wire`、…；注册在生态瓶的每只生物上）。

## 因此你可以做什么

- **把工具当成消息总线**。 `send_channel` 会写入某个频道；每个监听者身上的 `ChannelTrigger` 都会收到。一个工具加上一个 trigger，就是[群聊](../patterns.md)，不需要新增任何原语。
- **把工具当成状态控制柄**。 `context.session.scratchpad` 就是典型的 KV API；任何协作中的工具都可以透过它会合。
- **会安装 trigger 的工具**。 任何通用 trigger 类别（默认为 `TimerTrigger`、`ChannelTrigger`、`SchedulerTrigger`）都能以工具形式暴露：在 `tools:` 下列出 `type: trigger`，就会让 `add_timer` / `watch_channel` / `add_schedule` 出现在工具清单中，而调用它就会把该 trigger 安装到活跃的 `TriggerManager` 上。`group_add_node` 则会把一只新的生物生成到呼叫者的图里。
- **自带指引的工具**。 工具可以贡献一小段 prompt，说明怎么安全、有效地使用它。这些提示会以固定的顺序放在工具清单与框架提示之间。
- **其实是 provider 能力的工具**。 对模型来说是工具，对运行时来说不是：provider-native 工具照常注册，由 provider 执行，框架再把它返回的产物存进会话。`image_gen` 则是普通工具，它调用 Codex 的 Images 端点，所以用其他模型时也能用。
- **包装子代理的工具**。 任何子代理调用本身就是工具形状，因为 LLM 仍然是用名称加参数去调用它。
- **会执行 Agent 的工具**。 因为工具就是普通 Python，某个工具可以内含一个 Agent，例如先用一个小型判断 Agent 检查参数，再派发真正动作的 guard 工具。参见 [patterns](../patterns.md)。

## 不要被它框住

工具不必是「纯函数」。它们可以改变状态、启动长时间工作、和其他生物协调，或编排整个生态瓶。它们也不必很直观：一个唯一效果只是把会话标记成「准备好压缩了」的工具，也完全合理。抽象的重点只是「LLM 可以调用的某个东西」；至于调用背后发生什么，框架不会替你设限。

## 另见

- [impl-notes/stream-parser](../impl-notes/stream-parser.md)：为什么工具会在 LLM 停止前就开始执行。
- [子代理](sub-agent.md)：那个「它也是一种工具」的兄弟概念。
- [频道](channel.md)：把工具当消息总线的另一半。
- [模式](../patterns.md)：工具的各种非常规用法。
- [reference/builtins.md 的 Tools 参考](../../reference/builtins.md)：完整目录。
