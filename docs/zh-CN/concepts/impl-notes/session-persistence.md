---
title: 会话持久化
summary: 说明.kohakutr 文件格式、每只生物会储存哪些内容，以及 resume 如何重建对话状态。
tags:
  - concepts
  - impl-notes
  - persistence
---

# 会话持久化

## 这要解决的问题

一只生物的历史数据有三个消费者，而且需求各不相同：

1. **Resume**。 发生崩溃后（或执行 `kt resume --last` 时），我们需要
  快速重建代理状态。因此我们希望序列化的内容尽可能精简。
2. **人类搜寻**。 用户执行 `kt search <session> <query>` 时，
  会期待能针对所有细节进行关键字 + 语意搜寻。
3. **代理端 RAG**。 执行中的代理在一个轮次内调用 `search_history` 时，
  也会期待同样的能力。

单一储存层必须同时服务这三种用途。若数据形状选错，至少其中一种
就会变得昂贵，甚至不可行。

## 曾考虑的方案

- **仅储存对话记录**。 Resume 很便宜；搜寻很糟糕
  （没有工具活动、没有 trigger 触发、没有子代理输出）。
- **只有完整事件日志，没有快照**。 搜寻很好；resume 很慢
  （必须重播所有事件）。
- **只有快照**。 Resume 很快；但没有可搜寻的历史。
- **双重储存：append-only 事件日志 + 每轮对话快照**。 这就是我们的做法。

## 我们实际怎么做

`.kohakutr` 文件是一个 SQLite 数据库（透过 KohakuVault 管理），
其中包含下列表格：

- `events`：每个事件的 append-only 日志（文字区块、工具调用、
  工具结果、trigger 触发、频道消息、token 使用量）。永不改写。
- `messages`：每个 Agent 与分支最近一次保存的消息列表，切成共用的段
  （透过 msgpack，可保留 tool-call 结构）。
- `state`：记忆里的笔记（方便快速启动）与各 Agent 的计数器。以 `memory_changed`
  事件的日志为准。为以后的会话保留的笔记是会话以外的文件，这里只记录生物
  读过哪些。团队笔记每条一行，键是 `team_note:<name>`，并记下它接在哪些改动之后，
  所以两个关系图不论先后都能合并。
- `channels`：频道消息历史。
- `sub-agents`：已生成子代理的对话快照，会在销毁前储存。
- `jobs`：工具／子代理执行纪录（状态、参数、结果）。
- `meta`：会话中继数据、配置文件路径、执行识别资讯。
- `history_blocks`：建立在 events 上的 SQLite FTS5 索引（关键字搜寻）。
- `history_vectors`：同一批区块的向量（选用）。
- `memory_state`：两者各建立到哪里。
  运行中的会话和 `kt embedding` 把这三张表放在这里。搜索已保存的会话时，索引写在旁边的
  `.kt-search/<session>.kohakutr.search`，并沿用会话文件里已有的向量。

### Resume 路径

1. 加载 `meta` → 取得 session id、config path、生物清单。
2. 加载该 Agent 保存的对话 → 重建 Agent 的
  `Conversation` 对象。
3. 加载 `state[agent]:*` → 还原记忆。
4. 加载 `state[agent:triggers]` → 透过
  `from_resume_dict` 重新建立 triggers。
5. 将事件重播给 output module 的 `on_resume` → 为 TTY 用户
  重绘 scrollback。
6. 加载 `subagents[parent:name:run]` → 重新接回子代理对话。
7. 关闭上一个进程留下、还没回答的问题与审批：记录一条原因为 `cancelled` 的
   `widget_close`。它不属于任何回合，所以在每个显示这张卡片的分支都有效。

### 重新回答的回合

重试会为该回合开一条新分支，而每条分支都单独读取。因此新分支会在日志中重复对话所保留
的内容：问题、先前的回答及其工具、widget 与 pearl，以及中途加入的消息。重复的行带有
`carried: true`，不带 token 数。token 与工具计数、时间线、连接的聊天应用以及未完成的
任务都会跳过它们。

### 磁盘上的分支路径

每个事件都属于一条谱系：它所继承的 `(turn, branch)` 序列。每个不同的谱系节点
只写一次，存进 `event_paths` 表，事件只带节点 id。节点 id 由它代表的内容算出，
所以两个写入者记录同一条谱系时会得到相同的 id。读取时事件仍然带着
`parent_branch_path`，存储层以上看不到差异。

### 磁盘上的对话

保存的对话按每 32 则消息切成一段。每段只在 `messages` 表存一次，以内容的哈希
为名；每份保存的对话有一行，列出它由哪些段组成，还在增长的结尾留在这一行里。
因此每次保存只写入变动的部分，而不是整段对话，分支之间也共用相同的段。很大的
消息（例如带图片的）自成一段。不再被任何一行列出的段，会在同一次提交里清空。
事件日志仍是第二份来源：某一段读不出来，影响的是用到它的快照，不是历史。

### 什么时候写进磁盘

SQLite 每次提交都会把动到的页整页写出，所以写入量取决于提交次数和页的大小。会话
文件的页是 4 KB，靠得很近的事件共用一次提交：

- 用户消息、工具结果和回合结束，在记录的当下就已写进磁盘，连同之前记录的一切。
- 其他事件在 0.1 秒内跟上。
- 还在输出的文字每 0.8 秒或每 512 个字符保存一次。长文字分片保存，只有结尾会重写。

因此崩溃最多丢失那段本来就被打断的回答的最后一小截。

### 会话格式

新会话使用格式 4。格式 2（每个事件带完整分支路径）和格式 3（分支路径存成节点）
都把每份对话整段保存。旧格式的会话不会被原地改写：打开并继续时，会在旁边写出
一份 `.kohakutr-v4` 文件，连同 Drive 和产物，并在新文件上继续。新文件先在看不见
的地方建好，完整之后才得到正式的文件名。对话会读回来比对；不论结果如何会话都会
打开，聊天里会有一行说明哪些部分无法读取，以及未更动的原文件在哪里。损坏的数据行
也是这样处理。

打开会话并继续时，会检查会话文件是否损坏。损坏的文件会改名为 `<name>.damaged-<n>`
保留下来，再用还能读取的全部内容建立新文件。只是被锁住或暂时无法访问的文件不会被
更动。

文件无法写入时（磁盘已满，或被别的程序锁住），对话会在内存里继续：消息照常显示和
回答，聊天里有一行说明原因。KT 每秒重试一次，成功后写入全部内容；只有在那之前
关闭这个会话或 KT，这段时间说的话才会丢失。文件被锁住时，第一条消息会等大约五秒，之后的不必等。

会话文件夹所在的磁盘被拔掉或断线时也一样：对话会继续，磁盘回来后就全部写入。如果 KT
启动时磁盘还没接上，之前在运行的会话会先等着并说明原因，磁盘接上后就自己回来。

原文件留给 KohakuTerrarium 2.x 使用。文件名因此以 `-v4` 结尾而不是 `.v4`：2.2 会拒绝
旁边有它不认得的 `.vN` 文件的会话。新文件记下每个旧文件当时的状态；之后 2.x 在旧文件
里加上的内容，会成为另一个会话。

正在运行的会话（不论在本进程还是别的进程）保持原来的格式，下次打开时才转换。

打开会话时，网页和终端都会显示进行到哪一步；终端只用一行显示，而且超过一秒才出现。

文件打开来写入之前会先读它的格式。比这个版本新的格式，或读不出格式的文件会被拒绝，并保持
原样；没有标记的视为格式 1。只读取（`read_only=True`）不受此限。

### 搜寻路径

索引只追加，并包含所有分支。每个区块带有它所在分支点的编号，因此切换分支
只会改变查询接受哪些编号，不会改动任何一行。文字只在 `history_blocks` 存一份。

- FTS 模式：对区块做 BM25。先列出包含所有词的区块，再列出包含任一词的区块。
  连续的中日韩文字会拆成单字，因此句子的一部分也能命中。
- 语意模式：向量以每维一个字节、每包最多 512 个区块保存，并做精确比较。
  过滤先于排名。每个 embedding 模型各有一组向量。
- 混合模式：以 reciprocal-rank fusion 融合两者。
- 自动模式：向量可用时用混合，否则用 FTS。

索引以短步骤进行。每一步先写入区块，再写入进度；超出进度的区块不会被搜到，
中断后会重新写入。向量有自己的进度，因此关键字搜寻不需要等待模型。

带有旧表（`memory_fts`、`memory_vec_<n>d`）的文件照常打开。第一次搜寻会从
事件建立新索引，然后在背景移除旧索引；由同一模型产生的旧向量会被沿用。旧文字
的空间会用于新数据；向量扩展会保留已删除向量的区块，因此这部分空间以及更小的
文件，都需要 `kt history rebuild`。

### 代理端 RAG

内建工具 `search_history` 会调用与 CLI 相同的搜寻层，并为每个命中加上前后的
事件和一个 anchor，供 Agent 继续往前后读。工具事件只显示一行，除非要求完整内容。

## 维持不变的条件

- **事件不可变**。 它们只会被追加。
- **快照以每轮为单位**。 不是每个事件一份。Resume 相对于快照是 O(1)，
  而不是相对于整段历史的 O(N)。
- **不可序列化的状态会从 config 重建**。 像 sockets、pywebview
  handles、LLM provider sessions，都是重新建立，而不是还原。
- **每个会话一个文件**。 可携、可复制；`.kohakutr` 副档名也让工具
  能辨识它。
- **Resume 可选择停用**。 `--no-session` 会完全停用这个 store。

## 编辑、重新运行与切换分支怎么改动历史

这三种操作都先在一份副本（`PreparedHistorySource`）上进行，内容包括消息、轮次、
分支与它的上层分支、上下文的起点，以及压缩的状态。框架在副本上找到那条消息，
补上之后才到的工具结果，并重建受影响的摘要。完成之后，agent 才一次换上整份副本。

- **准备失败时什么都不变。** 消息不存在或不能编辑时，对话和选定的分支都维持原样。
- **期间历史有变动就重新准备。** 副本在事件循环之外制作。如果这时 agent 的历史
  已经不同，就再准备一次；第三次直接在事件循环上进行，期间不会有任何变动。
- **这不是事务。** 换上副本之后，如果写入事件失败，内存中的对话已经是改动后的内容。

## 列表用 sidecar

`.kohakutr` 文件是数据的来源，但用来「列表」的形状不对：
当 `GET /api/sessions` 面对 1000 个 session 时，不应该为了渲染
侧边栏就打开 1000 个 SQLite 文件。我们在上层加了一个 write-through
cache：

```
<session_dir>/.kt-index.kvault   ← 单一 SQLite 文件，三张表：
    entries  (KVault)    filename → 打包后的 SessionIndexEntry
    search   (TextVault) 针对 name / preview / config_path /
                         agents / pwd 的 FTS5（用 BM25 排名）
    meta     (KVault)    schema_version、bootstrap_completed 等
```

一笔 `SessionIndexEntry` 是列表形状的扁平 dict（`name`、
`last_active`、`status`、`config_type`、`node_id`、
`terrarium_name`、`preview`、`agents`、`parent_session_id`、
`forked_children`…），再加上从 `stat()` 拿到的 `(mtime, size)`
指纹。一只 session 一列。冷列表现在只需要一次文件打开 + 一次表格
扫描，与 session 数量无关；搜寻则是单一 FTS5 查询。

### 索引怎么和磁盘保持一致

三条独立路径让 entries 与磁盘上的文件同步，任一条都不是单点：

1. **Push hook**（`session_index/hooks.py`）。当 API server 自身
   拥有一个 `SessionStore` 时，`SessionIndexHook` 会订阅其事件流，
   每 20 个事件或 5 秒（先到先发）就 upsert 一次条目。同一个 store
   既写事件也更新索引，不会落后。

2. **Pull reconcile**（`session_index/reconcile.py`）。走访 session
   目录，把每个文件做指纹比对，只打开 `(mtime, size)` 和索引不同
   （或索引中尚未存在）的文件，重新读取它们的 meta 与 preview。
   已删除的文件会从索引剔除。这就是 API 在 `?refresh=true` 时
   触发的路径。`?full_rescan=true` 则强制重新读取所有文件，
   用在手动修改 `.kohakutr` 之后。

3. **Startup reconcile**。`get_session_index_default` 这个 singleton
   在每个进程第一次打开时跑 reconcile。第一次开启时跑 full
   reconcile（bootstrap）并设置 `bootstrap_completed` 旗标；之后的
   每次开启（server 重启）跑增量路径，于是另一个进程在 server
   关闭期间产出的 sessions（例如另一个终端跑的 `kt run`）会被自动
   接进来。这里若失败会大声 log，但绝不挡 server 启动：提供
   过期数据，仍比完全无法服务好。

### 为什么要用 sidecar（而不是只放在内存）

- **可以撑过重启**。 一个跑了很久的 server 即便崩在列表中途，下次
  开起来只要做指纹差异比对，毫秒级就能恢复，不需要重新打开 N 个文件。
- **可以撑过搬家**。 `mv ~/.kohakuterrarium/sessions /backup` 会把
  sidecar 一起带过去；之后在 `/backup` 列表是瞬间完成。
- **一次打开、一次查询**。 列出 1000 个 sessions 是一次 SQLite 打开
  + 一次 `ORDER BY last_active LIMIT 20`（或一次 FTS5 match）。
  没有 sidecar 之前的路径，光是渲染首页都要打开 1000 个文件。

Sidecar 是可以直接删除的；下次调用 `get_session_index_default` 就会
重建。它没有迁移路径，因为里面没有任何不存在于 `.kohakutr` 来源
文件中的状态。

## 代码中的位置

- `src/kohakuterrarium/session/store/`：`SessionStore` API。
- `src/kohakuterrarium/session/output/output.py`：`SessionOutput` 透过
  `OutputModule` 协定记录事件，因此控制器层不需要特别处理。
- `src/kohakuterrarium/session/resume/resume.py`：重建路径。
- `src/kohakuterrarium/session/search/index.py`：FTS 与向量查询。
- `src/kohakuterrarium/session/search/embedding.py`：embedding providers。
- `src/kohakuterrarium/studio/persistence/session_index/`：列表用
  sidecar：`entry.py`（列结构）、`store.py`（KVault + TextVault 包装）、
  `reconcile.py`（指纹差异 + 并行重读）、`hooks.py`（来自运行中
  SessionStore 的 live push）、`__init__.py`（进程内 singleton +
  启动 reconcile）。
- `src/kohakuterrarium/api/routes/persistence/saved.py`：HTTP 介面
  （`GET /api/sessions`、`DELETE /api/sessions/{name}`）。

## 另请参阅

- [历史与压缩](../modules/history-and-compaction.md)：概念层面的说明。
- [reference/cli.md 的 kt resume、kt search、kt embedding 参考](../../reference/cli.md)：用户可见介面。
