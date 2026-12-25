---
title: 开发指南
summary: 给一起开发 KT 的人：内部结构、模块之间的依赖、前端和测试。
tags:
  - dev
  - overview
---

# 开发指南

给想改 KT 本身的人。只是想使用的话，看[使用指南](../guides/README.md)。

<a id="章节"></a>

## 有哪些文档

- [内部结构](internals.md)：运行时各部分怎么接在一起：事件队列、控制器、工具、子代理和插件。
- [依赖图](dependency-graph.md)：哪个模块可以导入哪个，以及检查它的测试。
- [前端](frontend.md)：Vue 3 网页界面怎么分、状态放在哪里、怎么连 WebSocket。
- [什么在等用户](what-waits.md)：页面、ktui 和外面每一个“有问题没回答”的标记背后的同一份状态。
- [各语言的用词](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/dev/languages.md)（英文）：每种语言用哪些词、文字放在哪里。
- [测试](testing.md)：三种测试（unit、integration、e2e）各测什么，以及 `ScriptedLLM` 等工具怎么用。
- [Tauri 原始码开发模式](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/packaging/desktop/DEVELOPMENT.md)（英文）：在真正的桌面窗口里试你的修改。

<a id="项目治理"></a>

## 参与项目

- 行为准则和贡献方式在保存库的根目录。
- 做完了什么、接下来做什么，见 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

<a id="什么时候读什么"></a>

## 先看哪个

- 第一次来：先看 [CONTRIBUTING.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CONTRIBUTING.md)，再把[内部结构](internals.md)看过一遍。
- 要加工具、触发器或别的模块：先看[模块的概念](../concepts/modules/README.md)，知道为什么这样设计，再看这里说代码在哪里。
- 要改 Agent 怎么启动、运行和停止：看[内部结构](internals.md)，以及[非阻塞压缩](../concepts/impl-notes/non-blocking-compaction.md)和[串流剖析器](../concepts/impl-notes/stream-parser.md)。
- 要改存档：先看[会话持久化](../concepts/impl-notes/session-persistence.md)。

## 代码旁边的文档

`src/kohakuterrarium/` 下的每个文件夹都有 `README.md`，说明里面的文件，那是最准确的。
