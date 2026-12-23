---
title: 核心概念
summary: 生物、生态瓶、频道、触发器、插件与 compose 代数的心智模型。
tags:
  - concepts
  - overview
---

# 核心概念

概念文件教的是心智模型。它不是参考：字段名称、函数签名和指令都放在 [参考](../reference/README.md)里。
它也不是使用指南：分步骤的操作说明放在 [使用指南](../guides/README.md)里。

概念文件的目的是让你理解 **这个框架为何会设计成现在这样**。读完之后，你应该能够看着一份从来没看过的配置文件，大致猜到它想做什么，而不必先回头查所有字段。

## 读的顺序

这些文档不必依序读。挑一条符合你来意的路。

### 评估的人（20 分钟）

你想知道这个框架是什么、适不适合你。

1. [为什么是 KohakuTerrarium](foundations/why-kohakuterrarium.md)
2. [什么是 agent](foundations/what-is-an-agent.md)
3. [组合一个 agent](foundations/composing-an-agent.md)
4. [边界](boundaries.md)

### 建造的人（1 小时）

你想做一只 `kt-biome` 里没有的生物。

1. 上面那条路
2. [模块总览](modules/README.md)，再视需要读各模块的文档
3. [Agent 作为 Python 对象](python-native/agent-as-python-object.md)
4. [模式](patterns.md)
5. [组合代数](python-native/composition-algebra.md)（想用程序把 agent 串起来时）

### 使用多只生物的人

你想让一组生物一起工作。

1. 从建造的那条路开始。
2. [多代理总览](multi-agent/README.md)
3. [生态瓶](multi-agent/terrarium.md)
4. [特权节点](multi-agent/privileged-node.md)
5. [动态图](multi-agent/dynamic-graph.md)（团队的形状在运行中会变时）
6. [频道](modules/channel.md)（它们所依靠的基本组件）
7. [Drive](multi-agent/drive.md)（选用的持久承诺，由引擎以事件送达）

### 嵌入或做界面的人

你想在自己的 Python 进程、服务或界面里托管 KohakuTerrarium。

1. [生态瓶](multi-agent/terrarium.md)：运行时引擎与图模型。
2. [Studio](studio.md)：引擎之上的管理层。
3. [Agent 作为 Python 对象](python-native/agent-as-python-object.md)：较底层的生物内部。
4. [会话与环境](modules/session-and-environment.md)：生物的私有状态与图共享的状态。

### 跨机器部署

你想让生物运行在和网页界面不同的机器上（GPU 服务器、sandbox VM、云端节点）。

1. [生态瓶](multi-agent/terrarium.md)：Lab 包覆的引擎。
2. [Studio](studio.md)：Lab 在单机与多节点之间保持一致的管理表面。
3. [Laboratory](laboratory.md)：线路协议、session 同步、resume、identity 模型。
4. 操作手册：[guides/laboratory.md](../guides/laboratory.md)。

### 贡献者 / 深入阅读

你想改框架本身。

1. 基础里的全部文档。
2. 每一份模块文档。
3. [实现笔记](impl-notes/README.md)里的每一篇。
4. 接着是开发区的 [`dev/internals.md`](../dev/internals.md)。

## 章节结构

```
concepts/
├── foundations/         为什么存在；什么是 Agent；如何组合一个。
├── modules/             每个 Creature 模块一篇。
├── python-native/       Agent 作为 Python 值；compose 代数。
├── multi-agent/         Terrarium 引擎 + 特权节点 + 动态图。
├── studio.md            Terrarium 之上的管理层。
├── laboratory.md        跨多台机器的网络层。
├── impl-notes/          值得专门讲的特定实现选择。
├── patterns.md          组合模块所产生的典型用法。
├── boundaries.md        抽象是默认值，不是铁律。
└── glossary.md          白话定义。
```

读到一半被某个词卡住时，[词汇表](glossary.md)查得最快。

## 概念文档尽量做到的事

- **推导，而不是列清单。** 每个模块都有它存在的理由。
- **没有哪个模块是必要的。** 每份文档最后都有「不要被它框住」。
- **对粗糙的地方诚实。** 框架还在实验的地方，文档会说明并连到 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。
- **教学，而不是编目。** 目录见[参考](../reference/README.md)。

## 另见

- [使用指南](../guides/README.md)：任务导向的做法。
- [参考](../reference/README.md)：命令、API、字段的完整查询。
- [开发](../dev/README.md)：给贡献者的内部说明。
