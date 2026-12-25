---
title: 开发指南
summary: 给贡献者的文档：框架内部机制、依赖规则、前端和测试策略。
tags:
  - dev
  - overview
---

# 开发指南

给参与开发框架本身的人，不是给使用者的。

<a id="项目治理"></a>

## 参与项目

环境搭建、分支约定和 PR 流程见仓库根目录的 [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md)。改代码之前先读 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)：架构规则（生物和生态瓶、把活派出去的控制器、模型还在写时就开跑的工具）和代码风格约定（现代类型注解、函数里不写 import、用日志而不是 `print`）都在里面。

<a id="章节"></a>

## 有哪些文档

- [框架内部机制](internals.md)：运行时各条流程在实现层面的地图。对照 `src/kohakuterrarium/` 一起看。
- [测试](testing.md)：三层测试规则（unit / integration / e2e）、审查循环、`ScriptedLLM` / `TestAgentBuilder` 这套 harness，以及多节点测试的写法（`RealLabWorker`）。
- [依赖规则](dependency-graph.md)：从底层往上的导入纪律，以及怎么用 `scripts/dep_graph.py` 验证。
- [前端架构](frontend.md)：Vue 3 网页界面、面板怎么登记、WebSocket 约定。
- [等用户处理的事](what-waits.md)：页面、ktui 和外部所有“有问题还没回答”的标记背后的同一份状态。
- [各语言的用词](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/dev/languages.md)（英文）：每种语言用哪些词，文字放在哪里。
- [从源码开发 Tauri 桌面版](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/packaging/desktop/DEVELOPMENT.md)（英文）：在真正的桌面窗口里检查本地的 Python 和 Vite 改动。

<a id="什么时候读什么"></a>

## 先看哪个

- 刚来？先看 [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md)，再把[框架内部机制](internals.md)从头到尾扫一遍。
- 要加工具、触发器或别的模块？先读[模块](../concepts/modules/README.md)下对应的概念文档。概念文档讲**为什么**，这一组讲**在哪里**。
- 要改 Agent 生命周期或控制器循环？读[框架内部机制的 Agent 运行时一节](internals.md#1-agent-runtime)和实现笔记，特别是[非阻塞压缩](../concepts/impl-notes/non-blocking-compaction.md)和[流式解析器](../concepts/impl-notes/stream-parser.md)。
- 要动持久化？看代码之前先读[对话记录持久化](../concepts/impl-notes/session-persistence.md)。

## 代码旁边的文档

`src/kohakuterrarium/` 下的每个包都有自己的 `README.md`，说明里面有什么。“这里到底放了什么”，以它们最准。和这一组文档配合着看。
