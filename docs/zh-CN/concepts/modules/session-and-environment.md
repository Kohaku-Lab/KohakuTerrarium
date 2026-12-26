---
title: Session 与 Environment
summary: 每只生物的私有状态（Session）和整个生态瓶的共享状态（Environment），以及两者怎么配合。
tags:
  - concepts
  - module
  - session
  - environment
---

<a id="会话与环境"></a>

# Session 与 Environment

## 它是什么

状态分两层：

- **Session**：一只生物私有。里面放着这只生物的记忆、私有频道、TUI 引用、任务存储，以及任何自定义的附加内容。
- **Environment**：整次运行共享（确切地说，是整个生态瓶）。里面放着共享频道注册表和一个小小的自定义上下文字典。

单独运行的生物有一个 Session。生态瓶有一个 Environment，每只生物再各有一个 Session。

<a id="为什么会有它"></a>

## 为什么需要它

多 Agent 系统里，最糟的默认做法是“什么都共享”。要是每只生物都能改别的生物的记忆，你不过是绕了一圈造出了全局可变状态，根本没法调试。

框架的默认正好相反：**默认私有，要共享得自己开**。生物的状态留在自己手里，除非它明确发到共享频道。只有生态瓶看得到所有生物；生物只看得到自己的 Session，以及它主动要求收听的共享频道。

<a id="我们如何定义它"></a>

## 我们怎么定义它

```
Environment (optional, one per terrarium)
├── shared_channels  (ChannelRegistry)
├── context          (dict, user-defined)
└── <no private state here>

Session (one per creature)
├── scratchpad       (the memory: named notes, private)
├── channels         (private ChannelRegistry; may be aliased to shared)
├── tui              (TUI reference, when applicable)
├── extra            (dict, user-defined)
└── key              (session identifier)
```

规则：

- 一只生物只有一个 Session。
- Environment 由多只生物共享。单独运行的生物可以不要它。
- 共享频道放在 Environment 上。生物要收听某个频道，就给这个频道名加一个 `ChannelTrigger`。
- 记忆只属于这只生物自己，它交给团队的笔记除外。

<a id="我们如何实现它"></a>

## 我们怎么实现它

`core/session.py` 定义了 `Session`，还有按 key 取得或创建它的辅助函数。`core/environment.py` 定义了 `Environment`。`Terrarium` 引擎给每张图创建一个 Environment，并给它承载的每只生物挂上对应的记录文件。

内置工具 `memory` 读写当前生物的笔记，这些笔记存在 `session.scratchpad` 里。`send_message` 工具负责挑对频道注册表：先找私有的，再找共享的。

<a id="因此你可以做什么"></a>

## 所以你能做什么

- **跨轮次的私有记忆。** 每只生物都把记忆当工作笔记本用，内容不会漏出去。
- **在共享频道碰头。** 两只生物收听同一个共享频道，就能协作，不用知道对方内部怎么实现。
- **在一只生物内部传状态。** 同一只生物里互相配合的工具，可以通过 `session.scratchpad` 这个键值存储交换数据。
- **挂在 Environment 上的自定义上下文。** 驱动生态瓶的 HTTP 应用，可以把用户身份、请求 ID 放进 Environment 的 `context` 字典，让插件自己去取。

<a id="不要被框住"></a>

## 不要被它框住

单独运行的生物不需要 Environment。只靠触发器的生物也未必需要记忆。框架只在要紧的地方强制区分私有和共享；如果只有一只生物，把它的 Session 当成唯一的状态完全没问题。

<a id="另请参考"></a>

<a id="另见"></a>

## 延伸阅读

- [频道](channel.md)：想共享时用的基本构件。
- [Drive](../multi-agent/drive.md)：长期任务这种运行时资源，和对话记录并存，存在自己的附属文件里。
- [多只生物 / 生态瓶](../multi-agent/terrarium.md)：Environment 真正起作用的地方。
- [对话记录的持久化](../impl-notes/session-persistence.md)：这些状态实际怎么落到磁盘上。
