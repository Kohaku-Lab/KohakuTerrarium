---
title: 有期限的关闭
summary: Agent.stop 如何用一个共享期限限制调用方的等待、让一般取消保持幂等，并如实报告被强制或被放弃的工作。
tags:
  - concepts
  - impl-notes
  - lifecycle
---

# 有期限的关闭

## 这要解决的问题

一般取消是幂等的：一次中断发送一个 `Task.cancel()`，之后的 `stop()` 会并入那个请求，而不会再次打断清理。这保护了工具历史，但工具或清理的 coroutine 可能压下取消，或永远等待，没有期限的 `stop()` 就永远不会返回。再送一次 `cancel()` 不是出路：它可能弄丢结果、打断资源释放，而且仍然停不下不配合的工作。

## 考虑过的方案

- **一律取消两次。** 不采用：它悄悄把「请停止」变成「强制停止」，并丢掉已结清的结果。
- **每个阶段都包一层 `asyncio.wait_for()`。** 不采用：`wait_for` 取消内层的 awaitable 之后，会等那个取消结束，所以可能超过自己的期限。每阶段各自的超时加起来，总时间也没有上限。
- **一个共享期限，加上明确的升级（采用）。**

## 我们怎么做

`await agent.stop(grace=None, force=False)` 返回一份 `ShutdownReport`。

- **没有 `grace`：** 无限期等待协作式的结清。这是默认。清理阶段直接在原处等待，所以进行中的回合在被取消之前不会再往前走。
- **`grace=<秒数>`：** 设置一个单调时钟的期限，由所有阶段共享（插件、处理中的 task、回合锁、消费者、MCP、工具 job、子代理、中断的收尾函数、触发器、输入、压缩、输出、provider）。后来的请求可以把它提前，但不会重设或延后。等待使用 `asyncio.wait(timeout=...)`，到期就返回，不取消任何东西。
- **期限到了：** 未结清的工作是被*放弃*，而不是再取消一次。后面的每个清理阶段仍会开始，让资源可以释放，但不等待它们。调用会抛出带着报告的 `ShutdownIncompleteError`（一种 `TimeoutError`）。
- **`force=True`：** 明确、具破坏性的升级。期限到时仍在运行的工作（不含清理阶段）会再收到一次 `cancel()`，并多得一段时间（`FORCE_SETTLE_SECONDS`，1 秒）。`force` 需要有期限。强制关闭永远不会报告为已结清，即使每个 task 都已结束。
- **重复或同时的调用**会并入进行中的关闭。一般的重复调用不会升级。第二个调用方的 `stop(grace=g)` 会为没有期限的进行中关闭加上期限。关闭不完整之后的 `stop(force=True)` 会对被放弃的工作升级。

### 报告字段

| 字段 | 含义 |
|-------|---------|
| `settled` | 每个追踪中的 task 都通过一般的协作式取消结束。 |
| `terminated` | 每个追踪中的 task 都已结束，不论怎么结束的。 |
| `timed_out` / `expired_stage` | 期限已过，以及在哪个阶段。 |
| `forced` | 使用了升级的取消。 |
| `abandoned` | 关闭不再等待的项目标签（`processing`、`job:<id>`、`subagent:<id>`、`finalizer:<name>`、`stage:<name>`）。 |
| `errors` | 结清与关闭 provider 时的失败。 |

`settled=False, terminated=True` 表示强制关闭已完成。`terminated=False` 表示调用已返回，但工作可能还在运行。在期限内返回不代表工作已经结束。

### 迟来的写入

期限第一次到期时，agent 在返回之前撤销它的出口：`OutputRouter.revoke()` 丢弃之后的事件（也涵盖作为路由器次要输出的会话输出），`Conversation.seal()` 让每次改动都抛出 `ConversationSealedError`。被放弃的工作之后才完成时，不能改变历史或输出。它的失败会写入日志。

被放弃的工作还活着时，`start()` 拒绝重启（`ConflictError`）。全部结束之后，`start()` 会重新打开这些出口。

### 错误的优先顺序

1. 只要有工作被强制或放弃，就是 `ShutdownIncompleteError`；第一个结清或 provider 错误是它的 `__cause__`。
2. 否则是被中断 job 的结清失败（`RuntimeError`）。
3. 否则是第一个 provider 关闭失败。只因此失败的已结清关闭可以重试，会再次关闭失败的 provider。

## 维持不变的条件

- 一般取消保持幂等；只有 `force=True` 会重复取消。
- 正常结清保留实际的结果，每个终结事件只发布一次。撤销只在期限到期之后发生。
- 超时绝不报告为已结清的取消。

## 限制

只有事件循环还在运转时，期限才成立。挡住循环的 coroutine（同步 I/O、忙循环）无法从循环内部打断，线程也永远不会被杀掉。要强制结束这种工作需要子进程的边界，这个设计不提供。还原外部副作用与恰好一次的效果不在范围内。被强制或放弃的关闭可能遗失输出、略过清理，并留下已经发生的副作用。

## 代码中的位置

- `src/kohakuterrarium/core/agent/shutdown.py`: `ShutdownDeadline`,
  `ShutdownState`, `ShutdownReport`.
- `src/kohakuterrarium/core/agent/lifecycle.py`: `stop()` 与它的各个阶段。
- `src/kohakuterrarium/modules/output/router/router.py`: `revoke` / `restore`.
- `src/kohakuterrarium/core/conversation/conversation.py`: `seal` / `unseal`.
- `src/kohakuterrarium/modules/subagent/manager.py`: `request_cancel_all`.
