---
title: 核心概念
summary: 生物、生态瓶、频道、触发器和插件是什么，为什么这样设计。
tags:
  - concepts
  - overview
---

# 核心概念

这里说明 KT 的各个部分是什么、为什么**是这个样子**。要查字段和命令，看[参考](../reference/README.md)；要照着步骤做，看[使用指南](../guides/README.md)。

读完之后，你看到一份没见过的配置文件，也能大致猜到它要做什么。

<a id="读的顺序"></a>

## 先看哪些

不用从头读到尾，选一条适合你的。

<a id="评估的人20-分钟"></a>

### 想知道这是什么（20 分钟）

KT 是什么，适不适合你。

1. [为什么是 KohakuTerrarium](foundations/why-kohakuterrarium.md)
2. [什么是 Agent](foundations/what-is-an-agent.md)
3. [组合 Agent](foundations/composing-an-agent.md)
4. [适用范围](boundaries.md)

<a id="建造的人1-小时"></a>

### 想自己做一只生物（1 小时）

`kt-biome` 里没有你要的。

1. 上面那几篇
2. [模块](modules/README.md)，用到哪个再看哪个
3. [Agent 作为 Python 对象](python-native/agent-as-python-object.md)
4. [用法模式](patterns.md)
5. [组合代数](python-native/composition-algebra.md)（想用程序把 Agent 串起来时）

<a id="使用多只生物的人"></a>

### 想让好几只生物一起工作

让一组生物合作。

1. 先看上面“想自己做一只生物”的几篇。
2. [多代理系统](multi-agent/README.md)
3. [生态瓶](multi-agent/terrarium.md)
4. [特权节点](multi-agent/privileged-node.md)
5. [动态图](multi-agent/dynamic-graph.md)（运行中会增加或减少成员时）
6. [频道](modules/channel.md)（它们怎么互相说话）
7. [驱力](multi-agent/drive.md)（要做好几轮的事）

<a id="嵌入或做界面的人"></a>

### 想放进自己的程序或界面

在自己的 Python 程序、服务或界面里运行 KT。

1. [生态瓶](multi-agent/terrarium.md)：运行生物的引擎。
2. [Studio](studio.md)：引擎上面的管理层。
3. [Agent 作为 Python 对象](python-native/agent-as-python-object.md)：一只生物在程序里是什么。
4. [会话与环境](modules/session-and-environment.md)：哪些是自己的，哪些是大家共用的。

<a id="跨机器部署"></a>

### 想用好几台机器

网页在一台，生物在另一台（GPU 服务器、虚拟机、云端）。

1. [生态瓶](multi-agent/terrarium.md)：每台机器上运行生物的引擎。
2. [Studio](studio.md)：一台或好几台，管理方式都一样。
3. [多台机器怎么连在一起](laboratory.md)：机器之间怎么连接、怎么同步和恢复会话。
4. 怎么设置：[使用多台机器](../guides/laboratory.md)。

<a id="贡献者--深入阅读"></a>

### 想改 KT 本身

或想知道得更深。

1. “基础”里的全部文档。
2. 每一份模块文档。
3. [实现笔记](impl-notes/README.md)里的每一篇。
4. 再看开发文档的[内部结构](../dev/internals.md)。

<a id="章节结构"></a>

## 有哪些文档

```
concepts/
├── foundations/         为什么有这个框架；什么是 Agent；怎么组成一只。
├── modules/             每个部分一篇。
├── python-native/       Agent 就是 Python 对象；组合代数。
├── multi-agent/         生态瓶、特权节点、会变动的图。
├── studio.md            引擎上面的管理层。
├── laboratory.md        怎么用好几台机器。
├── impl-notes/          某些部分是怎么写出来的。
├── patterns.md          把各部分组合起来的常见用法。
├── boundaries.md        什么时候不必照这套做法。
└── glossary.md          每个词用一段话说明。
```

遇到不懂的词，查[词汇表](glossary.md)最快。

<a id="概念文档尽量做到的事"></a>

## 这些文档怎么写

- **说明理由。** 每个部分为什么需要，都会说清楚。
- **没有哪个部分是一定要的。** 每篇最后都说明什么时候可以不用它。
- **还不成熟的地方直接说。** 并连到 [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)。
- **不列列表。** 列表在[参考](../reference/README.md)。

<a id="另见"></a>

## 延伸阅读

- [使用指南](../guides/README.md)：怎么完成某件事。
- [参考](../reference/README.md)：命令、API 和字段。
- [开发](../dev/README.md)：给一起开发的人。
