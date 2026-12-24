---
title: 开发指南
summary: 面向贡献者的文档，介绍内部结构、依赖图、前端架构和测试策略。
tags:
  - dev
  - overview
---

# 开发指南

这部分文档面向框架贡献者，而不是普通用户。如果你只是想使用 KohakuTerrarium 运行 Agent，请返回 [使用指南](../guides/README.md)。

## 章节

- [框架内部机制](internals.md)：介绍运行时的整体装配方式，包括事件队列、控制器循环、executor、子代理管理和插件封装。
- [依赖图](dependency-graph.md)：说明模块 import 方向的不变量，以及用于强制校验这些规则的测试。
- [前端架构](frontend.md)：介绍 Vue 3 网页界面的布局、状态 store、WebSocket 连接方式，以及如何贡献 UI 变更。
- [测试](testing.md)：三层纪律（unit / integration / e2e）、审计循环、`ScriptedLLM` / `TestAgentBuilder` harness，以及多节点测试 pattern（`RealLabWorker`）。
- [Tauri 源码开发模式](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/packaging/desktop/DEVELOPMENT.md)：在真实桌面窗口中用本地 Python 与 Vite 验证修改（英文）。

## 项目治理

- 贡献流程：Code of Conduct 和 CONTRIBUTING 指南都在仓库根目录。
- 发布节奏：参见 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)，了解已完成和正在探索的方向。

## 什么时候读什么

- 刚到？从 [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md) 开始，再把[内部结构](internals.md)从头到尾浏览一遍。
- 要加工具、触发器或模块？先读 [../concepts/modules/](../concepts/modules/README.md) 里对应的概念文档。概念文档说明为什么，这一区说明在哪里。
- 要改 Agent 的生命周期或控制器循环？读[内部结构](internals.md)与实现笔记，尤其是[非阻塞压缩](../concepts/impl-notes/non-blocking-compaction.md)与[流式解析](../concepts/impl-notes/stream-parser.md)。
- 要动持久化？先读[会话持久化](../concepts/impl-notes/session-persistence.md)，再看代码。

## 代码旁边的文档

`src/kohakuterrarium/` 下每个子包都有自己的 `README.md`，说明里面的文件。那是“这里实际放了什么”最准确的描述，请和这一区一起使用。
