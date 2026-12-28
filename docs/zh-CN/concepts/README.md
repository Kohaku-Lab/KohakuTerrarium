---
title: 概念
summary: 理解生物、生态瓶、频道、触发器、插件和组合代数的思路。
tags:
  - concepts
  - overview
---

# 概念

KT 是怎么想的：一只生物由什么组成，几只生物怎么连成一张运行中还会变化的团队图，对话怎么保存，这一切又怎么都是普通的 Python。自己动手做东西时，或者想知道某个行为为什么是那样时，读这里。

要做某件事，看[使用指南](../guides/README.md)；名称、字段和签名在[参考](../reference/README.md)里。

<a id="读的顺序"></a>

## 先看哪些

不用按顺序从头读，按你来这儿的目的挑一条路线。

<a id="评估的人20-分钟"></a>

### 想知道这是什么（20 分钟）

你想弄清这个框架是什么、适不适合自己。

1. [为什么要做这个框架](foundations/why-kohakuterrarium.md)
2. [什么是 Agent](foundations/what-is-an-agent.md)
3. [组合一个 Agent](foundations/composing-an-agent.md)
4. [适用范围](boundaries.md)

<a id="建造的人1-小时"></a>

### 想自己做一只生物（1 小时）

你要的生物 `kt-biome` 里没有。

1. 先走一遍上面那条路线
2. [模块](modules/README.md)，用到哪个读哪个
3. [Agent 作为 Python 对象](python-native/agent-as-python-object.md)
4. [用法模式](patterns.md)
5. [组合代数](python-native/composition-algebra.md)（想用代码把 Agent 串起来时）

<a id="使用多只生物的人"></a>

### 想让好几只生物一起工作

你想运行一个生物团队。

1. 先走一遍“想自己做一只生物”那条路线。
2. [多只生物](multi-agent/README.md)
3. [生态瓶](multi-agent/terrarium.md)
4. [特权生物](multi-agent/privileged-node.md)
5. [动态图](multi-agent/dynamic-graph.md)（团队在运行中会变化时）
6. [频道](modules/channel.md)（它们依靠的基本构件）
7. [Drive](multi-agent/drive.md)（可选：长期任务，由引擎作为事件投递）

<a id="嵌入或做界面的人"></a>

### 想嵌进自己的程序或做控制面板

你想在自己的 Python 进程、服务或界面里承载 KohakuTerrarium。

1. [生态瓶](multi-agent/terrarium.md)：运行时引擎和图模型。
2. [Studio](studio.md)：引擎上面的管理层。
3. [Agent 作为 Python 对象](python-native/agent-as-python-object.md)：更底层的生物内部结构。
4. [Session 与 Environment](modules/session-and-environment.md)：生物的私有状态和团队共享的状态。

<a id="跨机器部署"></a>

### 想用好几台机器

你想让生物跑在控制面板以外的机器上（GPU 服务器、沙箱虚拟机、云节点）。

1. [生态瓶](multi-agent/terrarium.md)：Lab 包在外面的就是这个引擎。
2. [Studio](studio.md)：管理接口，不管单机还是多节点，Lab 都让它保持一致。
3. [Laboratory](laboratory.md)：通信协议、记录同步、继续对话、身份模型。
4. 运维手册：[使用多台机器](../guides/laboratory.md)。

<a id="贡献者--深入阅读"></a>

### 想改框架本身

1. “基础”里的全部内容。
2. 每一篇模块文档。
3. [实现笔记](impl-notes/README.md)里的每一篇。
4. 然后看开发部分的[框架内部机制](../dev/internals.md)。

<a id="章节结构"></a>

## 有哪些文档

```
concepts/
├── foundations/         Why this exists; what an agent is; how one is composed.
├── modules/             One doc per module of a creature.
├── python-native/       Agents as Python values; composition algebra.
├── multi-agent/         Terrarium engine + privileged nodes + dynamic graph.
├── studio.md            The management layer above Terrarium.
├── laboratory.md        The network layer that spans multiple machines.
├── impl-notes/          Specific implementation choices worth teaching.
├── patterns.md          What emerges from combining modules.
├── boundaries.md        The abstraction is a default, not a law.
└── glossary.md          Plain-English one-paragraph definitions.
```

读到一半被某个术语卡住，查[词汇表](glossary.md)最快。

每一篇都从一个需要出发推出它讲的那部分，最后有一节“不要被它框住”：没有哪个模块是必须的。接下来做什么见 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。

<a id="另见"></a>

## 延伸阅读

- [使用指南](../guides/README.md)：按任务讲怎么做。
- [参考](../reference/README.md)：命令、API、字段，查什么都有。
- [开发指南](../dev/README.md)：给贡献者看的内部机制。
