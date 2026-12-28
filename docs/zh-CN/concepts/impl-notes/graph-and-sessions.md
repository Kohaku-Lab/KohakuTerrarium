---
title: 团队与对话记录
summary: 生态瓶怎么算连通分量、各种变更调用怎么改拓扑，以及团队合并和拆分时对话记录怎么保持一致。
tags:
  - concepts
  - impl-notes
  - graph
  - persistence
---

<a id="图与-session"></a>

# 团队与对话记录

<a id="这个问题要解决什么"></a>

## 要解决什么问题

有多只生物的生态瓶是一张运行时随时会变的图。下面三条必须同时成立：

1. **拓扑一变，运行时立刻跟上。** 谁和谁共用一个 environment、谁和谁共用一个对话，要自动跟着连通性走。用户删掉两半之间最后一条频道，这两半就该各自独立，不用人插手。
2. **历史不丢。** 合并和拆分传递的是信息；从原团队演变出的任何一个团队里，都应该还能找回一只生物以前的聊天记录。
3. **在用的频道不会把自己的消息送错地方。** environment 因为合并或拆分换掉时，还在跑的频道触发器必须继续往正确的那个活动 registry 上投递。没有人会通知订阅者重新订阅，得由引擎让它们一直指向活下来的对象。

朴素的做法（每次读取都重算图，或者启动时就把拓扑冻住）总会破坏其中一条。

<a id="考虑过的选择"></a>

## 考虑过的方案

- **每次变更都立即全量重建索引。** 每次把整张图表重算一遍。简单。但每次变更都是 O(N)，想观察发生了什么代价也高（每次改动都等于做一次完整 diff），手里拿着团队 id 的人还都得把它作废。
- **惰性：不维护分量，需要时再问“A 和 B 连通吗？”** 变更便宜，查共用的 environment 很贵；而且团队如果根本不是一个对象，就很难把对话记录挂到“一个团队”上。
- **变更前预测。** 动手之前先算出改完的分量，会造成意外状态的变更直接拒绝。太严了；改拓扑是用户在做动作，不是在向你申请许可。
- **先改，再归一化。** 直接改拓扑。每次改完只在受影响的图里重算分量，发一个 `TopologyDelta` 说明发生了什么。引擎根据 delta 做事：重新分配 environment、复制对话记录、让生物指向新位置、重新注入触发器、发事件。我们用的就是这个。

## 我们实际怎么做

<a id="纯数据图terrariumgraphtopologypy"></a>

### 纯数据的拓扑（`terrarium/graph/topology.py`）

拓扑就放在一个普通的 `TopologyState` 值里：

- `state.graphs: dict[graph_id, GraphTopology]`：每个连通分量一项。每个 `GraphTopology` 记着它的生物 id、频道声明，以及二部图的 listen / send 边映射。
- `state.creature_to_graph: dict[creature_id, graph_id]`：反向索引，回答“这只生物在哪个团队里？”。

变更都是纯函数：`add_creature`、`remove_creature`、`add_channel`、`remove_channel`、`connect`、`disconnect`、`set_listen`、`set_send`。每个都返回一个 `TopologyDelta`，说明改了什么（`kind` ∈ {`nothing`, `merge`, `split`}，外加 `old_graph_ids`、`new_graph_ids`、`affected_creatures`）。这里没有活着的 Agent，也没有 asyncio，整个模块当纯数据就能测。

### 连通分量（`find_components`、`_normalize_components`）

连通性用二部图（一边是生物，另一边是频道）上的 BFS 算。两只生物属于同一个分量，当且仅当顺着它们共用的频道（收听或发言）能从一只走到另一只。`find_components` 重建“生物 ↔ 频道”两个方向的邻接表，从每只还没访问过的生物开始跑 BFS。

`_normalize_components` 在可能切断连通性的变更之后运行。重算出的分量数 `<= 1` 时，delta 是 `kind="nothing"`。大于 1 时，最大的分量保留原来的团队 id，其余的拿新 id；频道按实际碰到哪个分量重新分配；delta 报告 `kind="split"` 和受影响的生物。

<a id="合并记账channelsconnect_creatures_merge_environment_intosession_coordapply_merge"></a>

### 合并时做什么（`channels.connect_creatures`、`_merge_environment_into`、`session_coord.apply_merge`）

`Terrarium.connect(a, b, channel=...)` 调进拓扑层、结果是 `kind="merge"` 时，引擎：

1. 定下哪个团队 id 保留、哪些丢弃。
2. `_merge_environment_into(engine, surviving, dropped)` 把被丢弃的 environment 里的频道对象全部搬进保留下来的 environment 的 `ChannelRegistry`。原有的每个监听触发器都对着新 env 重新注入，让它的 `on_send` callback 继续指向正确的 registry 和正确的对话记录。
3. 把受影响生物的 `graph_id` 改指向保留下来的团队（之后查拓扑才会落在对的地方）。
4. `session_coord.apply_merge(engine, delta)` 合并对话记录。它调用 `merge_session_stores(old_stores, new_path)`：在保留团队的路径上新建一个 store，用 `EventCopy` 把每个旧 store 的每条事件复制进去（保留 `turn_index`、`spawned_in_turn`、`branch_id`，重新编事件 id），并在新 store 的 meta 里写入 `parent_session_ids: [old_a, old_b]` 和 `merged_at: <timestamp>`。
5. 发出 `TOPOLOGY_CHANGED(kind="merge", ...)`。

合并出的新 store 立刻接手保留下来的 environment 里所有频道的持久化：callback 每收到一条消息才去查所在团队用哪个 store。

如果几个 store 里某个 Agent 开头的事件序列相同，`EventCopy` 会跳过这段共同前缀，只追加来源里剩下的事件。比较时看完整内容，包括时间戳和分支元数据，但忽略重新分配过的事件 id。这样团队重新合到一起时，较早保存的前缀不会在较新的回复后面又出现一遍。文字相同、但时间戳或分支不同的，仍然算两条事件。拆分和合并出的 store 也保留来源的格式版本标记。

`EventCopy` 按 Agent 返回每条复制事件的新 id（`event_ids.EventIdMap`），凡是用 id 指事件的地方都跟着换算：压缩范围（`replaced_from_event_id` / `replaced_to_event_id`）、被摘要的结果、assistant 轮次锚点、聊天记录每一步所知道的最后事件和上下文截断点，以及已存消息的元数据。然后 `record_copy.RecordCopy` 复制 store 在事件之外保存的东西：Agent、插件和运行状态，每一步的聊天记录，频道消息，子代理运行，job，轮次汇总和 artifact 文件。每只生物的数据以它当时活着时所在的 store 为准；不在某个 store 里运行的生物，那里的行只用来补缺。新种类的记录不用在这里登记：`state` 的每个键、`session/store/lifecycle/tables.TABLE_NAMES` 里其他表的每一行，以及 artifact 目录里的每个文件都会复制。键的某个 `:` 分段是记录键时，它属于那只生物；其他键或文件路径只用来补缺，所以必须在各个对话之间唯一。只有描述对话本身的 `meta` 是按名称复制的。`handoff.hand_off_agent` 搬走正在运行的 Agent：没结束的轮次、压缩、子代理运行和附加的 Agent 都用新 id 在新 store 里继续。

<a id="在变更之前先复制terrariumsessionsession_copypy"></a>

### 改团队之前先复制（`terrarium/session/session_copy.py`）

一个对话可能有几十 MB，所以 `topology_change` 在团队改变之前，先在目标 store 自己的线程上把它复制过去：

1. 先在拓扑的副本上执行这次变更。只有合并或拆分才往下走，而且一个引擎同时只处理一个；下一个等它完成后重新规划。
2. `SessionCopy.warm` 分块复制，每块最多 256 行。这期间生物照常往来源里写，后面几遍会补上。新文件先写成 `<graph_id>.kohakutr.copy.partial`（任何记录列表都匹配不到它），复制完整之后才改成正式名字。
3. 上面的合并或拆分步骤接着在事件循环的单独一步里跑完。`SessionCopy.finish` 在这一步里补上最后几行，Agent 也在这一步搬到新 store，中间什么都写不进去。变更在这里会重新算一次；和副本对不上的话，删掉副本，这一步自己复制。
4. 被替换掉的 store 事后在线程上关闭。

第 3 步之前，只认来源。复制被取消或失败、引擎关闭，团队都保持原样。第 2 步途中崩溃，会留下来源和一个 `.copy.partial` 文件；改名之后崩溃，会留下来源和一份完整但没有对话身份的副本。引擎打开第一个对话时，会清掉对话记录目录里写锁没人持有的 `.copy.partial` 文件。合并进保留团队自己的文件时，另一个对话的行是提前加进去的；重复合并时能认出来，不会再加一遍。

两个团队里的生物可能用同一个名字记录。合并 store 之前，除了其中一只，其余都改用自己的 `creature_id` 当记录名，事件和状态也复制到这个名字下。已经离开的生物留下的行，如果会和别的历史混在一起，也给它单独起名。这些名字在提前复制开始前就定好，一直占着直到合并完成：期间加入任何一个团队的生物，拿到的键在两个团队里都没人用。

### 名称（`terrarium/creature/naming.py`）

每只生物有一个固定的*记录键*（`agent.config.name`）和一个显示用的 `name`。记录里的行、频道订阅者 id 和触发器 id 用记录键；按名字建的输出转发会解析到这只生物。给运行中的生物改名只改显示名，团队清单把它存成 `display_name`。在团队里别的生物起了同样的名字之前，记录键和以前的名字仍然指向原来那只。

新加入的生物，如果名字在这份记录里已经用过，就用它的 id 做记录键。比这份记录活得更久、或者指生物本身的东西，用的是创建时的名字（`core/shown_name.py` 的 `created_name`）：`memory: {folder: creature}` 的目录、插件的 `context.agent_name`、提示词里的 `{{ agent_name }}`。改名对两者都没有影响。

<a id="分裂记账channel_lifecycleapply_split_bookkeepingsession_coordapply_split"></a>

### 拆分时做什么（`channel_lifecycle.apply_split_bookkeeping`、`session_coord.apply_split`）

移除或断开调用返回 `kind="split"` 的 delta 时，引擎：

1. 给每个新分量分配一个新的 `Environment`，把该分量的拓扑频道注册进去。
2. 对每只受影响的生物：`creature.graph_id` 指向它的新分量，把它的 Agent 和 executor 绑到新 env，把每个频道监听触发器拆掉，对着新 env 的频道对象重新注入。
3. `session_coord.apply_split(engine, delta)` 调用 `split_session_store(old_store, new_paths)`：每个新分量的路径上建一个新 store，用 `EventCopy` 把拆分前的完整历史复制进每个子 store。每个子 store 在 meta 里记下 `parent_session_ids: [old_graph_id]` 和 `split_at: <timestamp>`。对话记录的反向映射同时更新，让每个新团队 id 找到自己的 store。
4. 发出 `TOPOLOGY_CHANGED(kind="split", ...)`。

拆分前的历史每一边都保留。之后从同一个根各走各的。

### 频道持久化 callback（`channels._ensure_channel_persistence`）

频道注册进某个团队的 environment、而这个团队挂着对话记录时，频道上会装一个 `on_send` callback。它用 `store.save_channel_message()` 把每次发言写进 store。这个 callback 是幂等的（重复安装只是替换自己），每次调用都现读频道对象上当前的 `_terrarium_graph_id`，所以频道对象在合并时搬了家，callback 会自动写到保留下来的 store，不用重装。

合并路径（上面第 2 步）能搬频道对象又不丢消息持久化，靠的就是这一点。

<a id="触发器重注入channelsinject_channel_trigger_teardown_existing_trigger"></a>

### 触发器重新注入（`channels.inject_channel_trigger`、`_teardown_existing_trigger`）

`ChannelTrigger` 是订阅在某个具体频道对象上的异步任务。合并或拆分之后，一只生物监听边背后的频道对象可能已经换了一个（另一个 `ChannelRegistry`、另一个 `Environment`）。`inject_channel_trigger` 是幂等的：按 id（`channel_{subscriber_id}_{channel_name}`）拆掉已有的触发器，从旧频道退订，再订阅到当前活着的频道上。`apply_split_bookkeeping` 和 `_merge_environment_into` 对每一个受影响的“生物 × 频道”组合都调用它。

<a id="实时图清单terrariumgraphmanifestpyterrariumresume"></a>

### 团队的实时清单（`terrarium/graph/manifest.py`、`terrarium/resume/`）

`meta["live_graph_manifest"]` 描述整个团队：每只生物和打包好的 `AgentConfig`、目录、权限和创建者，频道、listen 和 send 边、输出转发，以及血缘。套用配方之后写一次，之后团队每次变化都重写。

`resume_into_engine` 先读它，原样重建这个团队；然后 `session.resume.async_flow.inject_saved_state_async` 把聊天记录、记忆和触发器放回每只生物。配方文件不会读。清单读不出来就是错误，绝不退回去用配方，否则删掉的生物会复活。

没有清单的对话，从 `meta.config_path` 或元数据里的配置快照重建，并在这时补上清单。放在另一台电脑上、用户还没允许的配方不会读取：清单由记录生成，允许之后这些生物才拿到配置（`terrarium/resume/lost_manifest.py`）。

## 维持的不变条件

- **连通性 ↔ 团队 id。** 两只生物在同一个团队里，当且仅当有频道、父子关系或同一个对话成员组把它们连起来。永远如此。
- **一个团队一份记录。** 一个团队 id 最多对应一个 `SessionStore`。不同团队的生物从不共用 store。
- **变化时历史不丢。** 合并把几份历史并进一个新 store；拆分把来源 store 复制到每个新 store。没有事件被丢掉，也没有事件变得读不出来。
- **血缘有记录。** 每次变化都在新 store 的 meta 里写入 `parent_session_ids` 和 `merged_at` / `split_at` 时间戳。所有者、封印和离开者的名字也一样（`terrarium/session/facts/`）。每条信息单独写：某一条写不进去不会连累别的，聊天记录里会出现一行说明缺了哪条。
- **触发器总指向活着的频道。** 任何合并或拆分之后，每个频道监听触发器都拆掉，对着保留下来的 environment 重新注入。
- **拓扑长什么样，以记录为准。** 继续对话时，拓扑和配置来自它的清单，不来自配方。

<a id="它在代码的哪里"></a>

## 代码在哪

- `src/kohakuterrarium/terrarium/graph/topology.py`：`TopologyState`、`GraphTopology`、`TopologyDelta`、纯变更函数、`find_components`、`_normalize_components`、`_merge_graphs`。
- `src/kohakuterrarium/terrarium/engine/engine.py`：`Terrarium` 编排器。`add_creature`、`remove_creature`、`connect`、`disconnect`、`add_channel`、`remove_channel`，以及 environment / 对话记录的 registry。
- `src/kohakuterrarium/terrarium/channels/channels.py`：`connect_creatures`、`_merge_environment_into`、`_ensure_channel_persistence`、`inject_channel_trigger`、`_teardown_existing_trigger`。
- `src/kohakuterrarium/terrarium/channels/lifecycle.py`：`apply_split_bookkeeping`、移除频道的流程、重新分配 environment。
- `src/kohakuterrarium/terrarium/session/coord.py`：`apply_merge`、`apply_split`、`merge_session_stores`、`split_session_store`、刷新 meta 的辅助函数。
- `src/kohakuterrarium/terrarium/session/`：`precopy.topology_change`、`session_copy.SessionCopy`、`event_copy.EventCopy`、`record_copy.RecordCopy`。
- `src/kohakuterrarium/terrarium/runtime_prompt.py`：事件驱动、按生物刷新提示词，监听 `TOPOLOGY_CHANGED`、`CREATURE_STARTED`、`CREATURE_STOPPED`、`OUTPUT_WIRE_ADDED`、`OUTPUT_WIRE_REMOVED`、`PARENT_LINK_CHANGED`。
- `src/kohakuterrarium/terrarium/resume/resume.py`：`resume_into_engine`、按保存的清单重建团队。
- `src/kohakuterrarium/terrarium/events.py`：`EngineEvent` 分类、`EventFilter`。
- `src/kohakuterrarium/session/store/`：协调器用的 `SessionStore` API。

<a id="另见"></a>

## 延伸阅读

- [动态图](../multi-agent/dynamic-graph.md)：这套实现对应的、用户看到的模型。
- [对话记录持久化](session-persistence.md)：底层的 `.kohakutr` 文件格式，以及按生物继续。
- [生态瓶](../multi-agent/terrarium.md)：引擎的约定。
