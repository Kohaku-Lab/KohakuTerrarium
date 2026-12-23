---
title: 图与 session
summary: terrarium 引擎如何计算连通分量、在 mutation 呼叫下变更拓扑，并在自动合并 / 自动分裂中保持 session store 的一致。
tags:
  - concepts
  - impl-notes
  - graph
  - persistence
---

# 图与 session

## 这个问题要解决什么

一个多创造物 terrarium 是一张可在运行时变化的图。三个特性必须同时成
立：

1. **反应式拓扑。** 运行时的心智模型（谁共享 environment、谁共享
   session）必须自动跟随连通性。如果使用者拔掉两半之间最后一条频
   道，那两半应该在不需要操作员介入的前提下变成独立的。
2. **历史不丢。** 合并与分裂是资讯转换；一只 Creature 之前的对话应
   该仍然能从原图的任何后代里复原。
3. **正在飞行的频道讯息不会因为换 environment 而错路由。** 当
   environment 因为合并或分裂而改变时，飞行中的频道触发器必须继续在
   正确的活动 registry 上送达。订阅者不会被通知重新订阅；引擎得让它
   们指向存活的物件。

朴素做法（每次读取都重算图，或在启动时冻结拓扑）会破坏其中之一。

## 考虑过的选择

- **每次 mutation 都即刻全表 reindex。** 每次变更重新算整张图表。简
  单。每次 mutation O(N)，可观测性昂贵（每次变更隐含全 diff），还会
  迫使任何拿着 graph id 的人作废它。
- **懒式：不追踪分量；按需问「A 与 B 连通吗？」** mutation 便宜，但
  共享 environment 的查询昂贵；如果图本身不存在为物件，要把 session
  store 挂到「一个图」就难。
- **mutation 前预测。** 在套用变更前算出 mutation 后的分量，并拒绝
  会造成意外状态的变更。太严格；拓扑变更是使用者动作，不是请求许
  可。
- **套用，再 normalise。** 变更拓扑。每次变更后只在受影响的图内重算
  分量，并发出一个 `TopologyDelta` 描述发生了什么。引擎对 delta 反
  应：重新分配 environment、复制 session store、重指向 Creature、
  重新注入触发器、发事件。我们的做法。

## 我们实际怎么做

### 纯数据图（`terrarium/graph/topology.py`）

拓扑活在一个朴素的 `TopologyState` 值里：

- `state.graphs: dict[graph_id, GraphTopology]`：每个连通分量一笔。
  每个 `GraphTopology` 装它的 creature id、频道宣告、二部
  listen / send 边映射。
- `state.creature_to_graph: dict[creature_id, graph_id]`：反向索
  引，回答「这只 Creature 在哪个图？」。

Mutation 是纯函数：`add_creature`、`remove_creature`、
`add_channel`、`remove_channel`、`connect`、`disconnect`、
`set_listen`、`set_send`。每个回传一个 `TopologyDelta` 描述发生了什么
（`kind` ∈ {`nothing`, `merge`, `split`}，加 `old_graph_ids`、
`new_graph_ids`、`affected_creatures`）。没有活动 agent，没有 asyncio，
整个模组可以纯当资料测试。

### 连通分量（`find_components`、`_normalize_components`）

连通性透过 BFS 在二部图（一边是 Creature、另一边是 channel）上算出。
两只 Creature 同分量，若且唯若它们之间存在一条经由它们共享（监听或
送出）的频道的路径。`find_components` 重建 per-creature ↔ per-channel
邻接映射，并从每一只未访问的 Creature 跑 BFS。

`_normalize_components` 在可能切断连通性的 mutation 之后跑。如果重算
后的分量数 `<= 1`，delta 是 `kind="nothing"`。如果大于 1，最大分量保
留原 graph id，其余分量铸造新 id；频道按它们实际触及的分量重新分配；
delta 报告 `kind="split"` 与受影响的 Creature。

### 合并记账（`channels.connect_creatures`、`_merge_environment_into`、`session_coord.apply_merge`）

当 `Terrarium.connect(a, b, channel=...)` 呼进拓扑层、结果是
`kind="merge"` 时，引擎：

1. 决定存活 graph id 与被丢弃的 graph id。
2. `_merge_environment_into(engine, surviving, dropped)` 把每一个频
   道物件从被丢弃的 environment 搬到存活 environment 的
   `ChannelRegistry`。每一个既存的监听触发器对着新 env 重新注入，让
   它的 `on_send` callback 继续指向正确的 registry 与正确的 session
   store。
3. 把每一只受影响的 Creature 的 `graph_id` 重指向存活图（让后续拓扑
   查询落在正确的位置）。
4. `session_coord.apply_merge(engine, delta)` 整合 session store。它
   呼叫 `merge_session_stores(old_stores, new_path)`，在存活图的路径
   下建立新 store，把每一个事件透过 `EventCopy` 从每一个旧
   store 复制到新 store（保留 `turn_index`、`spawned_in_turn`、
   `branch_id`，重新打 event id），并把
   `parent_session_ids: [old_a, old_b]` 加上
   `merged_at: <timestamp>` 写入新 store 的 meta。
5. 发出 `TOPOLOGY_CHANGED(kind="merge", ...)`。

新合并 store 立即撑住存活 environment 中每一个频道的持久化 callback
（因为第 2 步重新注入触发器，而 callback 会闭包
`engine.session_store_for(graph_id)`，现在解析到合并 store）。

`EventCopy` 为每个 agent 回报每个复制事件的新 id
（`event_ids.EventIdMap`），凡以 id 指向事件的字段都用它转换：压缩范围
（`replaced_from_event_id` / `replaced_to_event_id`）、已摘要的结果、
assistant 回合锚点、检查点水位与 context cutoff，以及已存消息的
metadata。接着 `record_copy.RecordCopy` 复制 store 在事件之外保存的
内容：agent、插件与运行状态，检查点与对话，频道消息，子代理运行，
job，回合汇总与 artifact 文件。每只 Creature 的数据以它当时所在的
store 为准，其他 store 里的旧副本只补空缺。`handoff.hand_off_agent`
移动运行中的 agent：未结束的回合、压缩、子代理运行与附加的 agent
都以新 id 在新 store 继续。

新种类的记录不需要在这里登记：`state` 的每个键、`lifecycle/tables.TABLE_NAMES`
中其他数据表的每一行，以及 artifact 文件夹中的每个文件都会复制。键的某个 `:` 分段
是记录键时，它属于该 Creature；其他键或文件路径只补上空缺，因此必须在各 session
之间唯一。只有描述 session 本身的 `meta` 是按名称复制的。

### 在变更之前先复制（`session/precopy.py`）

一个 session 可能有数十 MB，所以 `topology_change` 会在图变更之前，先在目标
store 自己的线程上复制：

1. 先在拓扑的副本上执行这次变更。只有合并或分裂才会继续，而且每个引擎一次只
   处理一个；下一个会等它完成后重新规划。
2. `SessionCopy.warm` 以每块最多 256 行复制。期间 Creature 继续写入来源 store，
   后续几轮会补上。新文件先以 `<graph_id>.kohakutr.copy.partial` 建立（任何 session
   列表都不会匹配它），复制完成后才改成正式名称。
3. 上述合并或分裂步骤随后在事件循环的单一步骤内执行。`SessionCopy.finish`
   在同一步补上最后几行并把 agent 移到新 store，中间不可能有写入。变更会在这里
   重新计算；与之不符的副本会被删除，改由这一步自行复制。
4. 被取代的 store 之后在线程上关闭。

在第 3 步之前，来源始终是唯一权威。取消、失败的复制与关闭引擎都让图保持原样。
第 2 步中途崩溃会留下来源与一个 `.copy.partial` 文件；改名之后崩溃会留下来源与一份
没有 session 身份的完整副本。引擎打开第一个 session 时，会清掉 session 目录里
没有任何进程持有写入锁的 `.copy.partial` 文件。合并进保留图自己的文件时，会提早加入另一个 session
的数据；重复合并时会认出它们，不会再加一次。

两个图的 Creature 可能以同一个名称记录。合并 store 之前，除其中一只外，其余都改用
自己的 `creature_id` 作为记录名称，事件与状态也复制到该名称之下。已离开的 Creature
留下的数据若会与另一份历史混在一起，也会得到自己的名称。这些名称在提前
复制开始前就已选定，并保留到合并完成：期间加入任一图的 Creature 会得到在两个图中
都未被占用的键。

### 名称（`terrarium/creature/naming.py`）

每只 Creature 有固定的*记录键*（`agent.config.name`）与显示用的 `name`。session
数据行、频道订阅者 id 与触发器 id 使用记录键；以名称建立的输出接线会解析到
Creature 本身。为运行中的 Creature 改名只改变显示名称，图 manifest 将它存为
`display_name`。在图中另一只 Creature 取用该名称之前，记录键与先前的名称仍然指向
原来的 Creature。

### 分裂记账（`channel_lifecycle.apply_split_bookkeeping`、`session_coord.apply_split`）

当一次移除或断开呼叫回传带 `kind="split"` 的 delta 时，引擎：

1. 为每一个新分量分配新的 `Environment`，并把该分量的拓扑频道注册到
   它的 environment。
2. 对每一只受影响的 Creature：把 `creature.graph_id` 指向它的新分
   量，把它的 agent 与 executor 绑到新 env，把每一个频道监听触发器
   对着新 env 的频道物件拆掉重注入。
3. `session_coord.apply_split(engine, delta)` 呼叫
   `split_session_store(old_store, new_paths)`，在每一个新分量路径下
   建立一个新 store，并 `EventCopy` 把完整的分裂前历史复制进
   每一个子 store。每一个子 store 在 meta 记下
   `parent_session_ids: [old_graph_id]` 与 `split_at: <timestamp>`。
   session store 反向映射被更新，让每一个新 graph id 解析到自己的
   store。
4. 发出 `TOPOLOGY_CHANGED(kind="split", ...)`。

分裂前的历史在每一边都保留。分支从共同的根分歧。

### 频道持久化 callback（`channels._ensure_channel_persistence`）

当一个频道在挂著 session store 的图的 environment 里被注册时，频道
上会装上一个 `on_send` callback。Callback 透过
`store.save_channel_message()` 把每一次 send 写入 store。Callback 是
幂等的（再次安装会替换自己），且每次呼叫时都会读取频道物件上当下的
`_terrarium_graph_id`，因此当频道物件因合并而搬家时，callback 会自
动指向存活 store，无需重装。

这就是合并路径（上面第 2 步）能搬动频道物件而不丢讯息持久化的原因。

### 触发器重注入（`channels.inject_channel_trigger`、`_teardown_existing_trigger`）

`ChannelTrigger` 是订阅在某个特定频道物件上的 async task。在合并或分
裂之后，撑住一只 Creature 监听边的频道物件可能改变身份（不同的
`ChannelRegistry`、不同的 `Environment`）。`inject_channel_trigger` 是
幂等的：它按 id（`channel_{subscriber_id}_{channel_name}`）拆掉任何
既有触发器，从旧频道取消订阅，再对当下活动频道重新订阅。
`apply_split_bookkeeping` 与 `_merge_environment_into` 路径会对每一对
受影响的 Creature × channel 呼叫它。

### Resume 时 recipe 是真理来源（`terrarium/resume/resume.py`、`terrarium/recipe/loader.py`）

`resume_into_engine` **不会**把活动拓扑写到磁盘再播回。它会读
`meta.config_path`（session 建立时记下的 recipe 路径），并在新的引擎
上重新套用 recipe：宣告频道、加入 Creature、接 listen / send 边、注
册输出接线、若 recipe 宣告 root 则呼叫 `assign_root_to`。每一只重建
的 Creature 之上接著由 `session.resume.async_flow.inject_saved_state_async` 注入保存的状态
（对话、scratchpad、触发器）。

一个推论：如果保存当下 session 处于*分裂状态*，resume 会从 recipe 重
建一张图。血缘 metadata（`parent_session_ids`、`merged_at`、
`split_at`）在 resume 后的 store 里仍然存活，因此审计轨迹仍可读，但
活动拓扑会回到 recipe 的自然形状。

## 维持的不变条件

- **连通性 ↔ graph id。** 两只 Creature 在同一个图中，若且唯若它们
  之间透过频道连通。永远如此。
- **一图一 store。** 一个 graph id 至多对应一个 `SessionStore`。跨图
  的 Creature 不共享 store。
- **转换时历史保留。** 合并把历史联集到一个新 store 里；分裂把来源
  store 复制到每一个新 store。没有事件被丢、没有事件变得不可读。
- **血缘被记下。** 每一次转换在新 store 的 meta 写入
  `parent_session_ids` 与 `merged_at` / `split_at` 时间戳。
- **触发器物件永远指向活动频道。** 任何合并或分裂之后，每一个频道监
  听触发器都对着存活的 environment 拆掉重注入。
- **拓扑形状由 recipe 主导。** Resume 时拓扑来自 recipe；session 提
  供 per-creature 状态与血缘 metadata，不提供图结构。

## 它住在程式码哪里

- `src/kohakuterrarium/terrarium/graph/topology.py`：`TopologyState`、
  `GraphTopology`、`TopologyDelta`、纯 mutation 函数、
  `find_components`、`_normalize_components`、`_merge_graphs`。
- `src/kohakuterrarium/terrarium/engine/engine.py`：`Terrarium` 编排。
  `add_creature`、`remove_creature`、`connect`、`disconnect`、
  `add_channel`、`remove_channel`，加 environment / session store
  registry。
- `src/kohakuterrarium/terrarium/channels/channels.py`：`connect_creatures`、
  `_merge_environment_into`、`_ensure_channel_persistence`、
  `inject_channel_trigger`、`_teardown_existing_trigger`。
- `src/kohakuterrarium/terrarium/channels/lifecycle.py`：
  `apply_split_bookkeeping`、频道移除流程、environment 重新分配。
- `src/kohakuterrarium/terrarium/session/coord.py`：`apply_merge`、
  `apply_split`、`merge_session_stores`、`split_session_store`、
  meta 刷新辅助函数。
- `src/kohakuterrarium/terrarium/session/`：`precopy.topology_change`、
  `session_copy.SessionCopy`、`event_copy.EventCopy`、
  `record_copy.RecordCopy`。
- `src/kohakuterrarium/terrarium/runtime_prompt.py`：事件驱动的
  per-creature 提示词刷新，监听 `TOPOLOGY_CHANGED`、
  `CREATURE_STARTED`、`CREATURE_STOPPED`、`OUTPUT_WIRE_ADDED`、
  `OUTPUT_WIRE_REMOVED`、`PARENT_LINK_CHANGED`。
- `src/kohakuterrarium/terrarium/resume/resume.py`：`resume_into_engine`、
  recipe 驱动的拓扑重建。
- `src/kohakuterrarium/terrarium/events.py`：`EngineEvent` 分类、
  `EventFilter`。
- `src/kohakuterrarium/session/store.py`：协调器使用的
  `SessionStore` API。

## 另见

- [动态图](../multi-agent/dynamic-graph.md)：这份实现支撑的使用者
  心智模型。
- [Session 持久化](session-persistence.md)：底层的 `.kohakutr` 文
  件格式与 per-creature resume。
- [Terrarium](../multi-agent/terrarium.md)：引擎契约。
