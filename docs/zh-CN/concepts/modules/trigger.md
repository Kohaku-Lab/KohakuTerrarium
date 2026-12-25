---
title: 触发器 (Trigger)
summary: 任何在没有明确用户输入时唤醒控制器的东西：计时器、上下文更新、频道，以及自定义 watcher。
tags:
  - concepts
  - module
  - trigger
---

# 触发器

## 它是什么

**触发器 (trigger)** 是任何在没有明确用户输入时唤醒控制器的东西。计时器、上下文更新 watcher、频道监听器，以及自定义监看条件，全部都属于触发器。每个触发器都会作为后台任务执行，并在触发条件成立时把 `TriggerEvent` 推进事件队列。

## 为什么它存在

纯粹由输入驱动的 Agent，只有在用户出现时才能工作。但真实的 Agent 需要：

- 在没人盯着时执行 `/loop` 风格的周期性计画；
- 响应另一只生物送来的频道消息；
- 在共享上下文变化后醒来；
- 由 Agent 自己在运行时安装未来的调度唤醒；
- 轮询某个资源，并在条件翻转时触发。

你可以把这些各自用临时代码硬接上去。这个框架的看法是：它们其实全都是同一种东西（事件来源），所以值得共享同一个抽象。

## 我们怎么定义它

一个触发器会实现：

- 异步方法 `wait_for_trigger()`：等到有事时返回下一个 `TriggerEvent`，没有事要说时返回 `None`；
- `to_resume_dict()` / `from_resume_dict()`：让触发器能存进会话，恢复时再建回来。

trigger manager 用 `trigger_id` 认每个触发器（配置里有 `name` 就用它），所以可以列出或取消它。

trigger manager 会为每个已注册触发器启动一个后台任务。每个任务一次又一次调用 `wait_for_trigger()`，拿到事件就立刻放进队列，一轮进行中也一样。设了 `waits_for_turn = True` 的触发器类别（`timer`、`scheduler`、`context`）会等回应上一次触发的轮次结束后，才开始下一次等待，所以缓慢的轮次不会积压触发。

## 我们怎么实现它

内建触发器类型：

- **`timer`**：每 N 秒触发一次。
- **`schedule`**：按钟点触发：每天、每小时，或每 N 分钟；可以每天都触发，也可以只在每周或每月的某几天。
- **`context`**：在 debounced 的上下文更新后触发。
- **`channel`**：监听具名频道；收到消息时触发。
- **`custom` / `package`**：从模块加载你自己的触发器类别。

`schedule` 背后的类 `SchedulerTrigger` 同时也是 setup tool `add_schedule`，让生物自己定时间。

接收端常见的 `TriggerEvent` 类型有：`user_input`（来自输入模块）、`timer`、`channel_message`（来自 channel trigger）、`tool_complete`（工具和子代理的结果）、`creature_output`（另一只生物通过 `output_wiring` 在一轮结束时送出的输出；这是框架自动发出的，不是由模块触发），以及 `error`。

`TriggerManager`（`core/trigger_manager.py`）拥有这些执行中的任务，会把完成结果接回 Agent 的事件 callback，并把触发器状态持久化到会话保存中，让 `kt resume` 可以重新建立它们。

配置期的触发器宣告在 `config.triggers[]`。运行时触发器也可以由 Agent 自己安装：每个通用触发器类别（`universal = True` + `setup_*` metadata）都会被包成它自己的工具（`add_timer`、`watch_channel`、`add_schedule`），生物可在 `tools: [{ name: add_timer, type: trigger }]` 下列出它；也能通过 `agent.add_trigger(...)` 以编程方式安装。

## 因此你可以做什么

- **周期性 Agent**。 每小时触发一次的 `timer`，可以让某只生物定期刷新它对文件系统或某组指标的观察。
- **跨生物接线**。 `channel` 触发器是让以频道为基础的生态瓶通讯成立的机制。对于确定性的 pipeline 边，框架也会在生物宣告 `output_wiring` 时，于轮次结束发出 `creature_output` 事件，见 [生态瓶](../multi-agent/terrarium.md)。
- **由上下文驱动的摘要**。 `context` 触发器可以对快速更新做 debounce，等共享状态稳定后再派遣 `summarize` 子代理。
- **运行时调度**。 `add_schedule` setup tool 让 Agent 能在运行时安装时钟对齐的重复唤醒，而不必把它硬编码进 `triggers:`。
- **自适应监控器**。 在自定义触发器的 `wait_for_trigger()` 里跑一只小 Agent，就能靠判断而不是固定规则决定*何时*唤醒外层的生物。参见 [patterns](../patterns.md)。

## 不要被它框住

一只生物可以没有任何触发器。也可以只有触发器（没有输入）。框架不替这些配置排高低，只是全部都支持。而且因为触发器本身就是一个 Python 对象，你完全可以把一只 Agent 塞进去，做出一个会*思考*是否该触发，而不是照手写规则执行的 watcher。这种模式让“具 Agent 特性的环境式行为”变得很便宜。

## 另见

- [输入](input.md)：用户内容这个特殊案例的触发器。
- [频道](channel.md)：支撑多 Agent 通讯的那种触发器。
- [reference/builtins.md 的触发器参考](../../reference/builtins.md)：完整清单。
- [patterns.md 的 adaptive watcher](../patterns.md)：Agent-inside-trigger。
