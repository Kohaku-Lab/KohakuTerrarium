---
title: Python 原生
summary: Agent 是一等的 async Python 值，可以用一套代数把它们串成流水线。
tags:
  - concepts
  - python
  - overview
---

# Python 原生

KohakuTerrarium 里，生物的每个模块都是一个 Python 类。Agent 是一个异步的 Python 对象，生态瓶是一个 Python 运行时，插件是 Python 类，工具也是 Python 类，组合代数是一套 Python API。

这不是碰巧，是框架有意保留的特性：正因为全都是 Python，Agent 和它的零件可以当作值，放进**别的**零件里用。插件里可以嵌一个 Agent，触发器里可以嵌，工具里也可以嵌。很多有意思的用法（会思考的拦截器、自适应监视器、无感的记忆）就这样变成了几十行组合代码，用不着另起一个框架。

这一节有两篇：

- [Agent 作为 Python 对象](agent-as-python-object.md)：Agent 是一等值意味着什么，“Agent 就是 Python”能带来哪些可能。
- [组合代数](composition-algebra.md)：把 Agent 串成流水线的顺手 API（`>>`、`&`、`|`、`*`、`.iterate`）。

第一篇讲原理，建议读。第二篇只有打算用 Python 写 Agent 流水线时才需要；如果你只是写生物配置，可以跳过。
