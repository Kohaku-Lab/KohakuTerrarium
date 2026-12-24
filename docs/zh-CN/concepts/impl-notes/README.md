---
title: 实现笔记
summary: 某些部分是怎么写出来的，给想改 KT 或想知道细节的人。
tags:
  - concepts
  - impl-notes
  - internals
---

# 实现笔记

只是使用 KT 的话，不需要看这些。它们说明**某些部分是怎么写出来的**，以及为什么这样写。

- [提示词聚合](prompt-aggregation.md)：系统提示词由哪些部分组成，什么时候放进去。
- [串流剖析器](stream-parser.md)：模型还在写的时候，怎么认出文字、工具调用和命令。
- [非阻塞压缩](non-blocking-compaction.md)：生物继续工作，同时在后台写摘要，在两轮之间换过去。
- [会话持久化](session-persistence.md)：`.kohakutr` 文件里有什么，恢复时怎么重建对话。
- [图与会话](graph-and-sessions.md)：团队合并和分开时，会话怎么跟着合并和分开。
- [有期限的关闭](bounded-shutdown.md)：停止生物时最多等多久，时间到了还在运行的怎么回报。
