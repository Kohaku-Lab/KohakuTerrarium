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

模型在流式输出中途发出一个工具调用，框架应该什么时候开始执行？

有两个选择：

1. **等这一轮结束。** 把工具调用收齐，一批发出去，拿结果，可能再调一次模型。
2. **调用的那一块一闭合就发出去。** 每个工具和模型后续的输出并行执行；等模型说完，有些工具已经跑完了。

第二种响应快得多，尤其是输出很长、又带好几个工具调用的轮次。框架用的就是它。

<a id="曾考虑的方案"></a>

## 考虑过的方案

- **轮次结束后再分派。** 简单，但白白浪费了流式输出的这段时间，工具只能排在模型后面。
- **投机分派。** 模型还在输出时就开跑，发现这一块不完整再取消。太容易出错。
- **块闭合时，由确定性的状态机分派。** 实际采用的做法：这段文本一解析完就启动工具，绝不拿残缺的输入去执行。

<a id="我们实际怎么做"></a>

## 实际怎么做

模型的输出流被一块一块喂给解析器状态机。解析器按当前配置的 `tool_format`，跟踪三种嵌套的块：

- **工具调用**：比如方括号格式是 `[/bash]@@command=ls\n[bash/]`，XML 格式是 `<bash command="ls"></bash>`，默认的 native 格式则是模型供应商自己的 function calling 结构。
- **子代理分派**：同一套格式，只是用 Agent 标签。
- **框架命令**：`info`、`jobs`、`wait`（以及解析器 `DEFAULT_COMMANDS` 集合里的 `read_job`）。它们和工具调用用同样的方括号 / XML 外壳。格式怎么配置，见[工具模块](../modules/tool.md)里讲格式的部分和[插件模块](../modules/plugin.md)。

一个块闭合时，解析器从它的输出生成器发出一个事件，控制器据此行动：

- `TextEvent` → 流式送到输出。
- `ToolCallEvent` → `Executor.submit_from_event(event, is_direct=True)` → `asyncio.create_task(tool.execute(...))`。立即返回。
- `SubAgentCallEvent` → 类似，走 `SubAgentManager.spawn`。
- `CommandEvent` → 就地执行（读任务输出、加载文档等）；这些操作很快，结果是确定的。

流结束时，控制器等待流式期间启动的所有 `direct` 任务，把结果收集成 `tool_complete` 事件，下一轮喂回给模型。

<a id="维持不变的条件"></a>

## 始终成立的保证

- **每个闭合的块只分派一次。** 不完整的块永远不会执行。
- **同一轮里的多个工具并行执行。** 对它们的任务做 `gather`，不是一个接一个跑。不支持并发的工具（`bash`、`edit`、`write`）按回答里写的顺序执行。
- **工具执行不阻塞模型的流式输出。** 模型接着说，工具在旁边跑。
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
