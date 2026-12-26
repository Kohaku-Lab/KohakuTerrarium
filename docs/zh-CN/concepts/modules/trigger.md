---
title: 触发器 (Trigger)
summary: 不靠用户输入也能叫醒控制器的东西：定时器、上下文更新、频道，以及你自己写的监视器。
tags:
  - concepts
  - module
  - trigger
---

# 触发器

## 它是什么

**触发器**（trigger）就是不需要用户明确输入也能叫醒控制器的东西。定时器、盯着上下文更新的监视器、频道监听器、自定义的监视条件，都是触发器。每个触发器作为一个后台任务运行，触发条件一满足，就往事件队列里推 `TriggerEvent`。

<a id="为什么它存在"></a>

## 为什么需要它

纯靠输入驱动的 Agent，只有用户在的时候才能干活。可真正的 Agent 需要：

- 没人看着的时候，照 `/loop` 那样反复执行计划；
- 收到别的生物发来的频道消息时做出反应；
- 共享上下文一变就醒过来；
- 自己给自己定一个将来的唤醒时间；
- 轮询某个资源，条件一翻转就触发。

这些你都可以一个个写临时代码接上去。框架的看法是：它们本质上是同一种东西（事件来源），应该用同一个抽象。

## 我们怎么定义它

一个触发器要实现：

- 异步方法 `wait_for_trigger()`：有事时返回下一个 `TriggerEvent`，没什么可说时返回 `None`；
- `to_resume_dict()` / `from_resume_dict()`：让触发器能存进对话记录，以后继续时再重建出来。

每个触发器都有一个 `trigger_id` 用来指名（配置里写了 `name` 就用它），所以工具可以列出它、取消它。

触发器管理器给每个注册的触发器开一个后台任务。任务循环调用 `wait_for_trigger()`，拿到事件马上排进队列，哪怕当前这一轮还没结束。设了 `waits_for_turn = True` 的触发器类（`timer`、`scheduler`、`context`）要等响应上一次触发的那一轮结束后，才开始下一次等待，所以某一轮跑得慢也不会积压一堆触发。

## 我们怎么实现它

内置的触发器类型：

- **`timer`**：每 N 秒触发一次。
- **`schedule`**：按钟点触发：每天、每小时或每 N 分钟；可以天天触发，也可以只在每周的某几天或每月的某几号触发。
- **`context`**：上下文更新经过去抖（debounce）后触发。
- **`channel`**：监听某个指定名字的频道，有消息就触发。
- **`custom` / `package`**：从模块加载你自己写的触发器类。

`schedule` 背后的类是 `SchedulerTrigger`，它同时也是设置工具 `add_schedule`，生物可以用它给自己定时间。`happening` 背后的类是 `HappeningTrigger`，设备向 KT 上报某件事（比如手机开始充电）时触发。

接收端常见的 `TriggerEvent` 类型有：`user_input`（来自输入模块）、`timer`、`channel_message`（来自频道触发器）、`tool_complete`（工具和子代理完成时）、`creature_output`（另一只生物在一轮结束时通过 `output_wiring` 发来的内容，由框架直接发出，不经模块触发），以及 `error`。

正在运行的任务归 `TriggerManager`（`core/trigger_manager.py`）管。它把完成结果接回 Agent 的事件回调，并把触发器状态存进对话记录，`kt resume` 才能把它们重新建起来。

启动前就定好的触发器写在 `config.triggers[]` 里。运行中的触发器也可以由 Agent 自己装上：每个通用触发器类（`universal = True` 加上 `setup_*` 元数据）都会被包装成一个单独的工具（`add_timer`、`watch_channel`、`add_schedule`），生物在 `tools: [{ name: add_timer, type: trigger }]` 下列出它即可。在代码里则用 `agent.add_trigger(...)` 安装。

<a id="因此你可以做什么"></a>

## 所以你能做什么

- **让 Agent 定期干活。** 一个每小时触发的 `timer`，能让生物定期刷新它对某个文件系统或一组指标的了解。
- **把生物连起来。** 生态瓶里基于频道的通信，靠的就是 `channel` 触发器。流水线里固定的环节另有办法：生物声明了 `output_wiring` 时，框架会在每轮结束时发出 `creature_output` 事件，见[生态瓶](../multi-agent/terrarium.md)。
- **按上下文变化做摘要。** `context` 触发器可以把一连串快速更新合并掉，等共享状态稳定下来，再派一个 `summarize` 子代理。
- **运行中定日程。** 有了设置工具 `add_schedule`，Agent 可以自己装一个对齐钟点的周期唤醒，不用把日程写死在 `triggers:` 里。
- **会判断的监视器。** 自定义触发器的 `wait_for_trigger()` 里可以跑一个小 Agent，让它凭判断而不是固定规则决定**什么时候**叫醒外层生物。见[用法模式](../patterns.md)。

## 不要被它框住

生物可以一个触发器都没有，也可以只有触发器、没有输入。框架不给这些配置排高低，全都支持。触发器本身是个 Python 对象，所以你可以往里面塞一个 Agent：一个会**思考**该不该触发、而不是照着手写规则走的监视器。有了这种做法，让 Agent 在后台自己留意事情就很便宜了。

<a id="另见"></a>

## 延伸阅读

- [输入](input.md)：专门接收用户内容的那种触发器。
- [频道](channel.md)：频道触发器监听的就是它，多只生物之间靠这个通信。
- [内置功能里的触发器](../../reference/builtins.md)：完整清单。
- [用法模式里的自适应监视器](../patterns.md)：在触发器里放一个 Agent。
