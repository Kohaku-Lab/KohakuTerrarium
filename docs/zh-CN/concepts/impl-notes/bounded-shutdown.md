---
title: 有期限的关闭
summary: Agent.stop 怎么用一个共享的截止时间限制调用方的等待，让普通取消保持幂等，并如实报告被强制结束或被放弃的工作。
tags:
  - concepts
  - impl-notes
  - lifecycle
---

# 有期限的关闭

## 它解决什么问题

普通取消是幂等的：中断发一次 `Task.cancel()`，之后的 `stop()` 并到这个请求上，不会再次打断清理。这保护了工具历史，但工具或清理用的 coroutine 可能把取消吞掉，或者永远等下去，没有期限的 `stop()` 就永远不返回。再调一次 `cancel()` 解决不了：它可能丢结果、打断资源释放，而且照样停不下不配合的工作。

## 考虑过的方案

- **一律取消两次。** 不采用：它悄悄把“请停下”变成“强制停下”，还丢掉已经结清的结果。
- **每个阶段各包一层 `asyncio.wait_for()`。** 不采用：`wait_for` 取消内层 awaitable 之后，会等这个取消完成，所以可能超过自己的超时。各阶段的超时加起来，总时间也没有上限。
- **一个共享的截止时间，加上明确的升级（采用）。**

## 我们怎么做

`await agent.stop(grace=None, force=False)` 返回一个 `ShutdownReport`。

- **不传 `grace`：** 关闭一直等到协作式结清，没有时限。这是默认行为。各清理阶段在原地直接等待，所以进行中的轮次在被取消之前没法继续往下走。
- **`grace=<seconds>`：** 设一个单调时钟上的截止时间，所有阶段共用（插件、处理中的任务、轮次锁、消费者、MCP、工具 job、子代理、中断收尾函数、触发器、输入、压缩、输出、供应商）。后来的请求可以把它提前，但不会重置或延后。等待用 `asyncio.wait(timeout=...)`，到时间就返回，不取消任何东西。
- **到期：** 没结清的工作会被*放弃*，不会再取消一次。后面的每个清理阶段照样启动，让资源能释放，但不再等它。调用抛出 `ShutdownIncompleteError`（一种 `TimeoutError`），带着这份报告。
- **`force=True`：** 明确的、有破坏性的升级。到期时还在运行的工作（清理阶段除外）再收到一次 `cancel()`，并多给一段时间（`FORCE_SETTLE_SECONDS`，1 秒）。`force` 必须配一个有限的期限。强制关闭永远不会报告为已结清，哪怕所有任务都退出了。
- **重复或并发调用**并到进行中的那次关闭上。普通的重复调用不会升级。第二个调用方的 `stop(grace=g)` 会给进行中的无期限关闭加上期限。关闭没完成之后再调 `stop(force=True)`，会对被放弃的工作做升级。

### 报告字段

| 字段 | 含义 |
|------|------|
| `settled` | 每个跟踪中的任务都是经普通的协作式取消退出的。 |
| `terminated` | 每个跟踪中的任务都已经退出，不管是怎么退出的。 |
| `timed_out` / `expired_stage` | 截止时间过了，以及过期时处于哪个阶段。 |
| `forced` | 用过升级的取消。 |
| `abandoned` | 关闭不再等待的项目标签（`processing`、`job:<id>`、`subagent:<id>`、`finalizer:<name>`、`stage:<name>`）。 |
| `errors` | 关闭供应商时的失败。结清已停止的 job 时出的错写进日志。 |

`settled=False, terminated=True` 表示强制关闭已经完成。`terminated=False` 表示调用已返回，但工作可能还在跑。在期限内返回不代表工作已经结束。

### 迟到的写入

截止时间第一次到期时，Agent 在返回之前先收回自己的写入出口：`OutputRouter.revoke()` 丢掉之后的事件（也包括作为路由器次级输出的对话记录输出），`Conversation.seal()` 让每一次修改都抛出 `ConversationSealedError`。被放弃的工作之后才完成时，改不了历史，也发不出输出。它的失败写进日志。

被放弃的工作还活着时，`start()` 拒绝重启（`ConflictError`）。全部退出后，`start()` 重新打开这些出口。

### 错误的优先级

1. 只要有工作被强制结束或被放弃，就抛 `ShutdownIncompleteError`；第一个供应商错误是它的 `__cause__`。
2. 否则抛第一个关闭供应商失败的错误。只因为这个而失败、但已结清的停止可以重试，会重新关闭失败的供应商。

## 保持的不变条件

- 普通取消保持幂等；只有 `force=True` 会重复取消。
- 正常结清保留实际结果，每个终结事件只发布一次。收回出口只发生在期限到期之后。
- 超时永远不会报告成已结清的取消。

## 限制

只有事件循环还在转，这个上限才成立。把循环卡住的 coroutine（同步 I/O、忙等循环）没法从循环内部打断，线程也永远不会被杀掉。要硬性终止这类工作，需要子进程这道边界，本设计没有加。撤销外部副作用、保证恰好一次的效果，都不在范围内。强制或放弃的关闭可能丢输出、跳过清理，已经发生的副作用会留下。

## 代码在哪

- `src/kohakuterrarium/core/agent/shutdown.py`：`ShutdownDeadline`、`ShutdownState`、`ShutdownReport`。
- `src/kohakuterrarium/core/agent/lifecycle.py`：`stop()` 和它的各个阶段。
- `src/kohakuterrarium/modules/output/router/router.py`：`revoke` / `restore`。
- `src/kohakuterrarium/core/conversation/conversation.py`：`seal` / `unseal`。
- `src/kohakuterrarium/modules/subagent/manager.py`：`request_cancel_all`。
