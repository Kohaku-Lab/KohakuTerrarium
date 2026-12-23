---
title: 非阻塞压缩
summary: 说明当摘要器在背景重建压缩后的对话时，控制器如何持续运作。
tags:
  - concepts
  - impl-notes
  - compaction
---

# 非阻塞压缩

## 这要解决的问题

一个连续执行数小时的生物，会不断累积对话内容。最终，
prompt 会超出模型的上下文预算。标准解法是进行压缩：
把较早的轮次摘要成一段精简笔记，近期轮次则保留原始内容。
但压缩本身也是一次 LLM 调用：如果控制器在摘要器工作时
被阻塞，一个常驻型代理就会在重写 50k tokens 的期间冻结
数十秒。

对于偏向程序编写代理风格的生物，这或许还能接受；但对于
监控型或对话型生物，这就是产品缺陷。

## 曾考虑的方案

- **同步暂停**。 停止控制器、做摘要、再恢复。
  很简单，但会造成长时间冻结。
- **交给独立代理**。 对本质上只是
  「把旧轮次改写成一段文字」这件事来说太过头。
- **背景任务 + 原子拼接**。 在控制器运作的同时并行做摘要；
  并在轮次之间替换对话。这就是框架实际采用的做法。

## 我们实际怎么做

对话在概念上会被分成两个区域：

```
  [ ----- 压缩区 ----- ][ --- 即时区（keep_recent_turns）--- ]
  可处理  原始内容，永不摘要
```

流程如下：

1. 每一轮结束后，compact manager 会检查
  `prompt_tokens >= threshold * max_tokens`。
2. 如果成立，就发出 `compact_start` 活动事件，并启动一个
  背景 `asyncio.Task`。
3. 这个任务会：
  - 对压缩区建立快照，
  - 执行摘要用的 LLM（主控制器的 LLM，或是若有配置则使用
  专用且更便宜的 `compact_model`），
  - 产生一份摘要，并原样保留决策、文件路径、错误字串，以及
  其他高讯号 token。
4. 与此同时，控制器会持续处理事件：工具照常执行、
  子 Agent 照常生成、用户也可以继续输入。
5. 当摘要完成后，manager 会等待目前轮次结束，然后 **以原子方式** 重写对话：
  - 将旧的压缩区替换为 `{system prompt, 先前摘要,
  新摘要, 即时区原始消息}`，
  - 并发出 `compact_complete` 事件。

## 维持不变的条件

- **不在轮次中途替换**。 对话只会在轮次之间被替换，
  因此控制器在一次 LLM 调用期间，不会看到消息突然消失。
- **压缩期间即时区不会缩小**。 在摘要进行中，新轮次会继续累积到
  即时区；而拼接时会把这点计算进去。
- **摘要会层层累积**。 下一次压缩会用前一份摘要和之后的消息写成一份新摘要，
  提示中要求保留每一项事实，并说明可用的字数。接着由一个不用模型的检查比对
  两份摘要：前一份里带有确切值（数字、代码、日期、地址、路径、引用的代码）
  而新的一份没有的事实，会逐字附在后面的 `### Carried Over` 之下。这份清单最多
  占摘要空间的四分之一；与较新的文字不同时，以较新的为准。某个值如果在第一次
  摘要时就被漏掉，这个检查救不回来；这种值要靠笔记。
- **摘要模型读到什么**。 超过 500 个字符的工具结果会先缩短
  （`core/compact/excerpt.py`）。重复性高的文本（例如日志）会列出与其他行不同的行，
  最多 1,000 个字符；其他文本则保留开头和结尾。如果改变的值所在的行看起来和其他行
  一样，就不会被看到。消息后面会说明对话仍在继续，并附上同一轮接下来的开头，
  这样已经回答的问题就不会被写成尚未回答。
- **可针对个别生物停用自动压缩**。`compact.enabled: false` 会关闭自动
  触发，但显式 `/compact` 命令仍可使用。

## 取消与终结事件

设置了输出路由器时，每次派发的尝试都会发出 `compact_start`，接着恰好一个终结事件：`compact_complete` 或 `compact_skipped`。任务第一次运行之前就被取消时，仍会发出 `compact_skipped` 并释放该任务的 single-flight 租约。`compact_complete` 一旦发出，之后的取消或写入失败都不得再发出第二个终结事件，也不得把已应用的摘要改标为略过。任务在完成后的收尾期间仍算运行中。

`CompactManager.cancel()` 取消它看到的那个任务并等待它结束。它的清理不能释放后继任务的租约。它不会回滚已应用的摘要，也不保证完成被中断的 checkpoint。

`round` 字段是成功压缩的序号，不是每次尝试的唯一 ID：略过的尝试不会让计数增加，所以重试可能使用同一个号码。「恰好一个终结事件」的规则以每次派发的尝试计算。`too_short` 的事前检查可以只报告 `compact_skipped`，不派发新任务，也不发出 `compact_start`。

## 代码中的位置

- `src/kohakuterrarium/core/compact/manager.py`：带有
  start/pending/done 状态机的 `CompactManager`。
- `src/kohakuterrarium/core/agent/assembly.py`：`_init_compact_manager()` 会在
  `start()` 时把 manager 接到 Agent 上。
- `src/kohakuterrarium/core/controller/controller.py`：每轮结束后的 hook，
  会请 manager 评估是否需要压缩。
- `src/kohakuterrarium/builtins/user_commands/compact.py`：手动触发的
  `/compact`。

## 另请参阅

- [历史与压缩](../modules/history-and-compaction.md)：概念层面的说明。
- [reference/configuration.md 的 `compact` 参考](../../reference/configuration.md)：
  各生物可调整的配置项目。
