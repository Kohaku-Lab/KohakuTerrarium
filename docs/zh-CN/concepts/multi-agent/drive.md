---
title: Drive
summary: 一份持久、可指派的运行时承诺，引擎用普通事件把它投递给生物。它是和对话、频道并列的 Terrarium 资源，从来不是一个推理循环。
tags:
  - concepts
  - multi-agent
  - drive
---

# Drive

## 它是什么

**Drive** 是一份持久、可寻址、可指派的运行时承诺，能给生物产生普通事件。“一直查这个
事故，直到解决或卡住为止。”“盯着这次迁移，进程重启后接着盯。”“这个研究目标分好几轮
做完。” Drive 把承诺存下来，决定它*什么时候*可以推进，给持有它的生物投递唤醒事件，
重启后还在，团队结构在它脚下变了也能自己对齐。

Drive 是一种**由 Terrarium 管理的运行时资源**，和
[对话](../modules/session-and-environment.md)、[频道](../modules/channel.md)
是一类东西。引擎提供这套设施；每张团队图各管各的 Drive 记录，就像各有各的记录存储
一样。一只生物没有任何 Drive 也跑得好好的，用 `DriveRuntimeConfig(enabled=False)` 构建
的 Terrarium 则完全没有 Drive 机制。

Drive 刻意**不是**：

- 生物的第七个组件（控制器 / 输入 / 触发器 / 工具 / 输出 / 子代理 / 插件，清单就这些）；
- 归某只生物或某个对话所有的目标循环；
- LLM、规划器、评估器或某种“动机”能力；
- 触发器、工具、插件、对话或频道的替代品；
- 对某个外部副作用“只执行一次”的承诺。

## 为什么要有它

应用早就在用插件状态、记忆笔记、定时器、命令和手写编排来凑“持续做一件事”。这些零件
证明了这个思路能拼起来，但每个应用都重新造了一套细节各异、通常还不完整的外层生命周期：
持久的身份、指派、恢复时对账、带版本的修改、重试、管理员查看。缺的那一块是**运行时
协调，不是推理**，它和 Terrarium 已经管着的资源形状一样：

| 资源 | Terrarium 在机制上管什么 | 含义由生物 / 应用给 |
|---|---|---|
| 对话 | 持久历史、挂载、合并/拆分谱系 | 记下来的内容是什么意思 |
| 频道 | 身份、连接、广播投递 | 消息是什么意思、要不要行动 |
| **Drive** | 身份、指派、是否就绪、持久投递、恢复 | 这份承诺是什么意思、怎么去做 |

Drive 还需要一些生物本地模块拿不到的生命周期信息：生物的启动/停止/移除、团队图的成员
关系、图的合并/拆分、记录挂载、远程归属、引擎关停。这些事实 Terrarium 本来就有，而且
*一次都不调用 LLM* 就能据此协调。

## 责任边界

这是最要紧的一条规则，也是 Drive 放在引擎里的原因：

- **Terrarium 管机制。** 全局稳定的 `drive_id` 和单调递增的 `revision`；作用范围和
  指派；确定性的生命周期状态切换校验；就绪/依赖计算；持久化和事务性 outbox；物理投递、
  重试、确认、死信状态；丢弃过期 revision 和过期 epoch；启动/停止/移除/改派/继续对话/
  拓扑变化时的对账；actor 身份、能力检查和审计；本地/远程/多节点行为一致。
- **生物管含义。** 解读 Drive 的 `kind`、`title`、`spec`；做计划、选工具；执行副作用；
  评估进度、收集证据；决定什么时候*提议*进入等待、卡住、完成或失败；一次尝试被打断后
  怎么恢复。

### 运行时不做智力判断

Terrarium 可以回答**确定性**的问题：这个 Drive 在不在、revision 是不是最新？它现在的
状态能投递吗？受派的生物在场、在运行吗？它的依赖到没到配置的状态？`not_before` 过了
吗？actor 有没有权限？注册的校验器接受提议了吗？这次投递是不是过期、重复、超预算，或者
还在退避等待？

语义问题，Terrarium **绝不**回答：目标真的达成了吗？计划好不好？生物下一步该做什么？
进展有意义吗？这些结论可以由生物、人、外部服务或一个确定性的注册验证器来*提议*；
Terrarium 只执行合法的状态切换。`COMPLETED` 表示一个有权限的提议通过了配置的策略，
并不表示引擎自己判断过现实世界。

## 生命周期状态

一个 Drive 同一时刻只有一个**运行时控制状态**（这是引擎的控制状态，不是引擎对目标的
看法）：

| 状态 | 能投递吗？ | 运行时含义 |
|---|---|---|
| `draft` | 否 | 已经存在，但还没放行去做。 |
| `active` | 能，就绪时 | 可以投递。 |
| `waiting` | 满足确定性唤醒条件后才能 | 在等时间、依赖或外部信号。 |
| `blocked` | 否（默认） | 需要有权限的一方介入，或按策略解除阻塞。 |
| `paused` | 否 | 明确挂起，但没有宣布失败。 |
| `completed` | 否 | 完成提议已被接受；终态。 |
| `failed` | 否 | 不可恢复的失败已被接受；终态。 |
| `cancelled` | 否 | 明确停止；没人重新开启就到此为止。 |
| `retired` | 否 | 历史墓碑 / 保留用的终态。 |

通用的状态切换图：

```text
 draft ------> active <------ paused
   |             |  ^            ^
   |             |  |            |
   +-> cancelled |  +-- waiting -+
                 |       |
                 +-----> blocked
                 |
                 +-----> completed
                 +-----> failed
                 +-----> cancelled

 cancelled ---> active
 completed / failed / cancelled ---> retired
```

超出这张通用图的切换，要靠某个已启用注册项的策略。`cancelled` 的 Drive 可以重新开启：
还是同一个 Drive，spec、受派者、进度、投递记录和历史都在。**`completed`、`failed` 或
`retired` 的 Drive 默认就停在那里**；通常的做法是新建一个带 `metadata.parent_drive_id`
的后继 Drive，或者由某个注册项明确允许重开。

每条记录都写着当前状态是谁、什么时候给的（`status_change`），审计日志保留之前的每次
变更。`drive_status` 告诉生物的那一行和用户看到的一样，比如 “Paused by the user,
2026-12-23 10:32 UTC”。

默认情况下，定期扫描只在 `waiting` 的 Drive 明确写的 `not_before` 和/或
`dependency_ids` 条件满足时唤醒它。两个条件都没有，它就一直等着，直到有权限的 actor
启动或唤醒它。外部结果回来时，可以促使受派者请求 `waiting -> active`；运行时不会根据
结果的内容自己推断出这次切换。

`registrations.<name>.unconditional_wake: true` 让扫描在没有这些条件时，也能把这个注册项
的 kind 从 `waiting` 改成 `active`。默认是 false。明确写了的时间/依赖条件照样生效。见
[Drive 设置](../../reference/configuration.md#drive-设置-drive-settingsyaml)。

自动唤醒只改状态；之后 `active` 的 Drive 能不能得到一次投递，由注册项的**就绪**判断
决定。扫描器不会对 `waiting` 的记录调用就绪判断。受派者自己恢复的 Drive 仍然要看就绪；
别人恢复或唤醒的，马上得到一轮。Drive 被停下时，如果它那一轮还在生物的队列里排着，这
一轮就没了；已经开始的那一轮会接着做完。

受派者、团队里它上面的生物、特权生物和用户，都能让一个 `waiting`、`blocked`、`paused`
或 `cancelled` 的 Drive 重新跑起来，不管是谁停的。既不是所有者、也没有特权的受派者，
除此之外只能做 `active -> waiting` 以及 `active`/`waiting -> blocked`；它上面的生物和
所有者一样控制状态。手动唤醒会绕过就绪判断，所以需要这种完整的控制权。汇报进度和提议
终态有各自的权限和验证器策略。

## 投递：至少一次，逻辑去重

Drive 要变成实际工作，得变成一个普通的 `TriggerEvent`（`drive_ready` / `drive_resume` /
`drive_recovery`），经生物公开的入口送进去，走的准入、串行化、插件、控制器、工具和输出
路径，和任何触发器一样。分发器不调用任何私有的 Agent 方法，也不另开第二个推理循环；
生物仍然是一次只跑一轮。

投递保证，照实说：

> Drive 事件的物理投递是**至少一次**。处理上按 delivery ID、Drive revision、生命周期
> epoch、assignment ID 和 readiness generation 做逻辑去重。

**没有“恰好一次”的保证，框架也从不这么宣称。** 一轮模型调用、一次工具调用、一个外部
系统，每一环都可能独立失败，跨它们保证副作用恰好一次是做不到的。引擎把*物理分发*和
*逻辑确认*分开：生物接收了事件，投递变成 `admitted`；那一轮落定，变成 `acknowledged`。
`acknowledged` 的意思是“这一轮结束了”，**不是**“Drive 完成了”，**也不是**“外部副作用
恰好发生了一次”。放行之前，分发器会拒绝或作废这些投递：Drive 不在了或已是终态、
revision 或 epoch 过期、指派变了、已经放行过。

做副作用的工具应该带自己的幂等键；Drive 的投递上下文提供 `delivery_id`，就是为了让这类
工具有一个稳定的键可以去重。

用户打断是引擎能确定的事实，所以引擎会据此处理：被打断的投递以原因 `user_interrupted`
确认掉，Drive 带着同一个状态原因进入 `paused`，就绪扫描也不会再把它启动起来。这个暂停
持续到用户回来为止：用户在被指派的生物上发起的下一轮（新消息、编辑或重新生成）会把 Drive
改回 `active`，排在那一轮之后以原因 `resume` 重新投递。显式恢复或唤醒也能结束暂停。
其他原因的暂停（比如显式暂停）不受影响。停止还会把这只生物其他那些会自己给它开下一轮
的 Drive 一起暂停，不管被打断的那一轮是谁发起的。

### 恢复时不假装确定

生物在投递放行之后、确认之前停下（或进程崩溃），那次尝试就是**不确定的**：副作用可能
执行了，也可能没有。生物重启并通过[恢复屏障](#恢复屏障)后，管理器用 `drive_resume` 或
`drive_recovery` 事件把仍然有效的 Drive 重新送进来。生物看到的内容里会写着：

> A previous attempt may have executed side effects. Inspect the
> current state and reconcile before repeating actions. Use the
> delivery ID as an idempotency key where supported.

意思是：上一次尝试可能已经产生了副作用，重做之前先检查现状、对齐，支持的地方用
delivery ID 作幂等键。恢复事件绝不会让生物盲目重放，任何界面也绝不把恢复中或卡住的状态
显示成普通的成功。

## 恢复屏障

绝不能对着只恢复了一半的运行时投递 Drive。有些构建路径会在记录存储挂上之前就启动
生物，所以 Drive 要求顺序明确：

```text
construct creature
-> restore conversation / memory / plugin / session state
-> attach the graph SessionStore and Drive repository
-> replay runtime topology
-> start the creature
-> complete the startup trigger
-> mark the creature restoration-ready
-> reconcile Drives
```

过这道屏障之前，不投递任何 Drive。这样 Drive 就不会对着空的聊天记录或恢复了一半的团队
图去追目标。冷启动时顺序永远是：先恢复，再跑启动触发器，最后对账 Drive。

## 注册项：装了不等于启用了

新的 Drive **实例**在运行时动态创建。新的可执行 Drive **kind** 不能这样来：Drive 的
`kind` 由一个 **Drive 注册项**负责。它是确定性的运行时扩展，给这个 kind 提供 schema
校验、就绪规则、事件投影、可选的完成验证器，以及一段长度有限的提示词内容。注册项不跑
LLM，不写仓库，也不分发事件，只回答核心问它的确定性问题。框架自带两个，都默认启用：
`generic`（不解读 spec，手动提议终态）和 [`goal`](../../guides/goal.md)。其他 kind 通过
安装包提供。

两件容易混的事：

- **发现**：一个包在清单里声明 `drive_registrations:` 槽位，注册项就变成*可用*。Studio
  的目录不用 import 它的代码就能列出它。
- **启用**：包里的注册项只有被明确启用（在 Drive 设置里，或把实例传给
  `Terrarium(drive_registrations=[...])`）才能用。**装上绝不会自动启用。** 只有启用了
  的注册项，才能为它的 kind 创建、校验、投影、调度或往提示词里加内容。

注册项 `name` 重名、`kind` 归属冲突，都是硬性校验错误，在任何东西生效之前就报出来。

### 当注册项被禁用或不可用

持久化的 Drive 记录**绝不会**因为注册项关掉就被删除或改写。可用性是一个*推导出来的*
运行时条件（`DriveAvailability`），不是新状态，也不消耗 revision：

- 记录仍能列出，管理上仍能暂停 / 取消 / 退役；
- 推导条件是 `registration_disabled`、`registration_unavailable` 或
  `registration_incompatible`，条件存在期间**不放行任何投递**；
- 凡是需要注册项语义的操作（改 spec、判断就绪、投影、终态验证），一律**拒绝执行**
  （fail closed）；
- 重新启用一个兼容的注册项，条件解除，仍在进行中的记录重新对账；schema 版本不兼容的，
  要先做一次显式迁移；
- 通用的读取/状态视图和已保存对话的查看器全程可用。

## 持久化

Drive 能活多久，看团队图是怎么搭的：

| 引擎 / 团队图的设置 | Drive 的表现 |
|---|---|
| 挂了记录存储 / autosession | **持久**；进程重启后能继续。 |
| 没有记录，也没有单独的 Drive 存储 | 只在**内存**里；生物停了还在，引擎关停就没了。 |
| 显式指定 `drive_store=` | **持久**，且和对话记录无关（给服务/守护类应用用）。 |

挂了记录时，Drive 仓库放在**和记录文件配对的专用旁挂文件**里：`<name>.kohakutr` 旁边的
`<name>.kohakutr.drives`。这样写 Drive 和写对话永远不会抢同一个数据库。复制一个带持久
Drive 的对话时，旁挂文件要一起复制。细节见
[从 Python 使用 Drive](../../guides/programmatic-drive.md#持久化与旁挂文件)。

## 和 `/goal` 的关系

`/goal` 功能是在通用 Drive 设施上搭的**一种可选组合**，不是 Drive 的定义。它是两个独立
的开关：一个 `goal` Drive *注册项*（这个 kind 的确定性语义），一个 `GoalPlugin`（`/goal`
斜杠命令和它的提示词指引）。两个可以单独启用。见
[Goal：在 Drive 上组合出来的功能](../../guides/goal.md)。

## 能用它做什么

- **持续跟进事故。** 生物带着一个 `blocked`/`active` 的 Drive 跨过多次重启；恢复事件
  提醒它动手前先重新检查。
- **定时/等待型任务。** `waiting` 的 Drive 到了某个时间点，或依赖的 Drive 进入终态时，
  重新启动。
- **运维看得见的承诺。** Drive 是一等的运行时资源，所以它的状态、所有者、受派者、恢复/
  卡住警告，在任何操作 Terrarium 的地方都能查看，装不装 `/goal` 都一样。

## 别被它框住

没有 Drive 的生物完全正常，大多数生物永远用不到它。只有当一份承诺确实要活得比一轮长，
*而且*需要引擎来协调（身份、指派、继续、恢复）时，才用 Drive。一次性任务就是一轮；定期
检查用触发器；一个持久、可指派、能恢复的目标，才是 Drive。

## 另见

- [Session 与 Environment](../modules/session-and-environment.md)：持久 Drive 旁边那份
  每张图的状态。
- [频道](../modules/channel.md)：另一种广播投递的运行时资源。
- [从 Python 使用 Drive](../../guides/programmatic-drive.md)：直接用 Python 操作 Drive
  运行时。
- [Drive 与 /goal](../../guides/goal.md)：`/goal` 作为 Drive 上的可选组合。
- [配置参考](../../reference/configuration.md#drive-设置-drive-settingsyaml)：
  `drive-settings.yaml` 的 schema 和 `drive_registrations:` 清单槽位。
