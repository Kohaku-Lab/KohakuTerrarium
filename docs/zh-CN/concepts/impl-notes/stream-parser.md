---
title: 流式解析器
summary: 用状态机把模型输出解析成文字、工具调用、子代理分派和框架命令。
tags:
  - concepts
  - impl-notes
  - parser
---

<a id="串流剖析器"></a>

# 流式解析器

## 这要解决的问题

模型的一个回答里可以有好几个工具调用，前后还有文字。框架什么时候开始执行这些工具？

这取决于 `tool_format`：

- **native**（默认）：回答写完时，框架从模型供应商那里读到所有调用，然后一起启动。
- **bracket 和 XML**：调用就写在文字里。每个调用的块一闭合就启动，和回答剩下的部分同时进行；模型写完时，有些工具已经跑完了。

无论哪种格式，同一个回答里的工具都并行执行，只有不支持并发的工具（`bash`、`edit`、`write`）按顺序来。没写完的调用绝不会执行。

<a id="曾考虑的方案"></a>

## 考虑过的方案

- **回答写完再分派。** native 调用就是这样。回答中途断掉时还没有启动任何工具，重新请求一次也不会有事情做两遍。
- **投机分派。** 调用还没写完就开跑，发现不完整再取消。太容易出错。
- **块闭合时，由确定性的状态机分派。** 文本格式就是这样：这段文本一解析完就启动工具，绝不拿残缺的输入去执行。

<a id="我们实际怎么做"></a>

## 实际怎么做

用 native 调用时，文字一到就送到输出。回答写完后，控制器从模型供应商那里取得调用，每个调用变成一个 `ToolCallEvent` 或 `SubAgentCallEvent`。

用文本格式时，模型的输出流被一块一块喂给解析器状态机。解析器跟踪三种嵌套的块：

- **工具调用**：方括号格式是 `[/bash]@@command=ls\n[bash/]`，XML 格式是 `<bash command="ls"></bash>`。
- **子代理分派**：同一套格式，只是用 Agent 标签。
- **框架命令**：`info`、`jobs`、`wait`（以及解析器 `DEFAULT_COMMANDS` 集合里的 `read_job`）。它们和工具调用用同样的方括号 / XML 外壳。格式怎么配置，见[工具模块](../modules/tool.md)里讲格式的部分和[插件模块](../modules/plugin.md)。

一个块闭合时，解析器从它的输出生成器发出一个事件。从这里开始，两种方式都一样，事件这样处理：

- `TextEvent` → 流式送到输出。
- `ToolCallEvent` → `Executor.submit_from_event(event, is_direct=True)` → `asyncio.create_task(tool.execute(...))`。立即返回。
- `SubAgentCallEvent` → 类似，走 `SubAgentManager.spawn`。
- `CommandEvent` → 就地执行（读任务输出、加载文档等）；这些操作很快，结果是确定的。

回答写完、调用都启动之后，这一轮会等 `direct` 的调用跑完，再把所有结果随下一次请求一起交给模型。

<a id="维持不变的条件"></a>

## 始终成立的保证

- **每个完整的调用只分派一次。** 不完整的调用永远不会执行。
- **同一轮里的多个工具并行执行。** 对它们的任务做 `gather`，不是一个接一个跑。不支持并发的工具（`bash`、`edit`、`write`）按回答里写的顺序执行。
- **工具执行不阻塞模型的流式输出。** 用文本格式时，模型接着写，工具在旁边同时跑。
- **后台工具不会拖住这一轮。** 标记为后台的工具先返回任务 ID 占位，控制器继续往下走，结果以后作为事件送达。

## 代码中的位置

- `src/kohakuterrarium/parsing/`：解析器状态机和几种工具调用格式。
- `src/kohakuterrarium/core/controller/controller.py`：消费解析器事件。
- `src/kohakuterrarium/core/jobs/executor.py`：把工具执行包成任务。
- `src/kohakuterrarium/core/agent/tools/dispatch.py`：`submit_from_event` 这条路径，把解析器输出接到执行器上。

<a id="另请参阅"></a>

<a id="另见"></a>

## 延伸阅读

- [组合一个 Agent](../foundations/composing-an-agent.md)：整个轮次的全景，本页放大的就是其中一段。
- [工具](../modules/tool.md)：执行模式（direct / background / stateful）。
