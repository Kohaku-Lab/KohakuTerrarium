---
title: 给程序用的对话记录文件
summary: `.kohakutr` 文件里有什么、继续时怎么读、用 Python 的 `SessionReader` 处理对话，以及 HTTP 的历史分页。
tags:
  - guides
  - session
  - python
  - http
---

# 给程序用的对话记录文件

给想用程序处理对话、管理服务器，或想知道文件里有什么的人。平时怎么用对话，请看[对话](sessions.md)。

## `.kohakutr` 文件

`.kohakutr` 是一个 SQLite 数据库（通过 KohakuVault）。主要的表：

| 表 | 用途 |
|---|---|
| `meta` | 对话元数据、配置快照、生态瓶的拓扑 |
| `state` | 每个 Agent 的记忆笔记、轮次计数、累计 Token 用量、可恢复的触发器 |
| `events` | 只追加的日志：每个文字片段、工具调用、触发、Token 用量事件 |
| `channels` | 按频道名存的频道消息历史 |
| `subagents` | 子代理的聊天记录快照，键是父级 + 名字 + 第几次运行 |
| `jobs` | 工具和子代理的任务记录 |
| `messages` | 模型看到的聊天记录，每次改变记一行，分支之间共用 |
| `conversation` | 旧格式的记录把聊天记录存在这里 |
| `event_paths` | 每个事件在哪个分支上 |
| `turn_rollup` | 每一轮的 Token 和花费 |

事件数据只追加，格式通过 KohakuVault 的 auto-pack 做版本管理。二进制文件可能放在旁边的 `<session>.artifacts/` 目录里，所以生成过图片或其他二进制输出的话，归档时要把 `.kohakutr` 和这个目录一起带走。

## 记下了什么

每一轮 KohakuTerrarium 记下：

- **聊天记录**：用 msgpack 存的原始消息 dict，每条只存一次，分支之间共用。保留 `tool_calls`、多模态内容和元数据。
- **事件日志**：每个文字片段、工具调用、子代理输出、触发器触发、频道消息、压缩、中断和错误各一条。历史以它为准。
- **子代理的聊天记录**：子代理干活期间和结束时保存，事后能看它做了什么。
- **记忆和频道消息**：按 Agent、按频道。
- **任务记录**：长时间运行的工具和子代理的输出。
- **可恢复的触发器**：`resumable: True` 的 `BaseTrigger` 子类序列化进 `state`，继续时恢复。
- **配置快照**：运行时完全解析后的配置，即使磁盘上的配置改了，继续时也能重建 Agent。
- **二进制产物**：生成的图片之类的二进制输出，写在记录文件旁边的 `<session>.artifacts/` 下。

## 最快的继续

继续时只读每份聊天记录最后的样子，和在那之后的一点记录，所以很长的对话也开得很快。工具不会再执行。

有些情况要读完整段历史，会慢一点，结果一样：旧版 KT 留下的对话、有一行数据坏了，或被强行结束时正做到另一个分支上的一轮。

## 继续之后的 id

生物 id 在一个引擎里唯一，名字不唯一。同一份配方启动的两个团队都有叫 `coder` 的生物，id 分别是 `coder` 和 `coder_2`。继续的生物按下面的顺序拿 id：

1. 保存时的 id，只要没有运行中的生物占着；
2. 否则，以前某次运行用过、现在空着的 id；
3. 否则按名字编号给一个新的（`coder_3`）。

对话按现在的 id 保存，关掉再继续，id 不变，哪怕不带编号的那个 id 已经空出来。Drive、输出转发、父子关系和频道连接跟着生物换到新 id，它的历史仍记在名字下。

在自己的对话里，用名字或以前的 id 仍然找得到这只生物。对话之外，一个 id 只指现在占着它的那只活生物。团队 id（`graph_id`）同理：空着就保留，否则换一个，所以分支或副本能和源对话同时打开。

团队合并之后，继续已经退役的源文件，会沿着记录的后继找到当前团队和它最新的聊天记录。那个团队已经在同一个引擎里运行时，直接返回它，不重建生物。已经在运行的对话永远原样返回：请求里给别的目录或模型不起作用，要改就在运行中的对话上改。查看历史和显式开分支，仍然用你选的那个文件。后继缺失、合并检查点没完成，或之后的拆分有歧义时，继续会报错停下；请明确选当前的对话，不要去打开过时的历史。归档合并过的运行时，把被引用的后继文件一起留着。

## 在 Python 里处理对话

### 创建：由引擎负责持久化

持久化是引擎的一个参数；对话元数据由框架自己写、自己校验：

```python
from kohakuterrarium import Terrarium

# Autosession: every graph gets a file in session_dir. A creature added alone
# names it after its id, a recipe, a merge and a split after the graph.
engine = Terrarium(session_dir="runs/")

# Per-creature control via session=:
c = await engine.add_creature(
    "@kt-biome/creatures/general",
    session="runs/student-42.kohakutr",   # mint the store at this exact path
)
# session=True   -> mint in the default session dir
# session=False  -> no persistence, even under autosession
# session=<SessionStore> -> attach an existing store as-is
# session=None (default) -> follow the engine (autosession / graph store / off)

# Recipes: one terrarium-typed store for the whole graph.
await engine.apply_recipe("@kt-biome/terrariums/swe_team", session="runs/team.kohakutr")
```

`await engine.shutdown()`（或离开 `async with` 块）会关掉引擎建的所有存储；在那之前文件里写的是 `status: "running"`。

### 继续

- `await Terrarium.resume(store_or_path, *, pwd=None, llm=None, io="none", ...)`：新建一个引擎，接纳保存的对话。
- `await engine.adopt_session(store_or_path, *, pwd=None, llm=None, io="none", ...)`：在运行中的引擎里继续，返回新的 `graph_id`。

两者还接受 `workspace_overrides` 和 `missing_images`，见 [Python API](../reference/python.md#生态瓶引擎)。

继续会把对话里存的团队建回来，每只生物在自己的工作目录里运行；不会对你的进程做 `os.chdir`。

文件存不下 Python 对象。以对象方式给了模型、工具或插件的生物（`llm=provider`、`tools=[...]`），重新打开时用配置里的模型，不带那些工具和插件，`NotRestoredWarning` 指出缺了什么。给 `resume` 传 `llm=`，让所有生物重新有模型；`creature.agent.add_tool(...)` 和 `await creature.agent.add_plugin(...)` 把其余的补回来。

拿到模型对象的生物，凡是设置里没有给单独模型的地方都用它：自己的轮次、压缩、对话标题、子代理，以及在同一台机器上启动的生物。对象传不到别的机器；在那边启动的生物用那台机器的默认模型，`group_add_node` 的结果会说明。

用 Python 搭、由更早版本保存的团队，文件里可能只有第一只生物的设置。其他生物保留聊天记录和最后的系统提示词，用默认模型和工具。

<!-- kt-docs: not run: needs two saved sessions -->
```python
from kohakuterrarium import Terrarium

# Fresh engine from a saved session...
engine = await Terrarium.resume("runs/swe_20240101.kohakutr", pwd="/work", llm=None)

# ...or adopt into an engine that's already running other graphs.
graph_id = await engine.adopt_session("runs/other.kohakutr")
```

两者都接受路径或 `SessionStore`。`llm=` 是可选的覆盖值，给选择器字符串或模型对象，优先于对话里早先用 `/model` 选的模型。现在的团队对话按生物各存一个工作目录。继续时先做只读的工作区预检，然后才拿写入存储、构造运行时、登记生命周期状态或接纳生物。某个保存的目录不可用时，调用方必须给替代目录、改为打开只读历史，或者取消；不会悄悄退回到 KohakuTerrarium 进程所在的目录。

用 `workspace_overrides={"creature-id": "/new/path"}` 针对性地替换。一组缺失的路径也可以用预检返回的 `gap_id` 指代，只替换那一组里的成员。标量参数 `pwd=` 作为显式的兼容覆盖保留，它把同一个目录发给所有成员，和 `workspace_overrides` 互斥。

接纳成功后，确认过的替换写回权威的团队清单（graph manifest）和旧式元数据投影，之后继续就沿用。持久化检查点失败时，恢复旧的工作区元数据；没能完整恢复时记为 `partial_dirty`，而不是报成干净的；之后的预检和继续一律拒绝，直到对话修好。远程和集群对话在实际执行每个成员的 worker 上校验路径，所有集群成员都预检过才接纳第一个。集群 API 的调用方可以按成员对话 ID 限定替换范围，所以不同 worker 上相同的生物或路径组目标可以解析到不同目录。

文件在、但没法继续（保存的对话类型未知、缺配置路径、元数据里的工作区没解决）时，抛出类型明确的对话恢复错误。

继续时做了什么：

1. 读出对话的团队：它的生物和各自运行时用的配置、频道和输出转发。
2. 照着重建生物，挂上同一个 `SessionStore`。
3. 放回聊天记录、记忆、频道和触发器状态。
4. 启动控制器；之前说过的内容都在上下文里。

### 读取：`SessionReader`

`SessionReader` 是检视 `.kohakutr` 文件的只读接口。它用 `SessionStore.open_readonly` 打开，读取不会更新 `last_active`，也不翻转 `status`：

```python
from kohakuterrarium import SessionReader

with SessionReader("runs/student-42.kohakutr") as r:
    print(r.meta["status"], r.agents)

    for turn in r.turns():               # live-branch turns, reassembled
        tools = [tc["name"] for tc in turn.tool_calls]
        print(f"[{turn.source}] {turn.user_text!r} -> "
              f"{turn.assistant_text[:60]!r} tools={tools}")

    events = r.events()                  # the raw append-only log
    convo = r.conversation()             # final snapshot (message dicts)
    chan = r.channel_messages("tasks")   # one channel's history

    r.index()                            # ad-hoc FTS index, then:
    hits = r.search("score.json", k=5)
```

`turns()` 跳过重新生成、编辑出来的兄弟版本，你看到的就是所有查看器显示的当前分支。`search()` 只对建过索引的对话有结果（`kt history index`，或者临时用 `reader.index()` 建 FTS）。

需要读写时仍然用 `SessionStore(path)`；只是列出、预览、查看时用 `SessionStore.open_readonly(path)`（或直接 `SessionReader`）：普通地打开再关闭会把对话标成暂停并更新 `last_active`，打乱按时间的排序。

## 列出和搜索对话

`kt serve` 的网页和 `GET /api/sessions` 靠一个旁路索引：`<session_dir>/.kt-index.kvault` 这个 SQLite 文件，缓存每个对话的列表信息（名字、状态、最后活动时间、Agent、预览等），并对文字列提供 BM25 搜索。你从来不用直接动它；服务器重启，或服务器关着时启动的 `kt run` 对话，它都跟得上。

`GET /api/sessions` 的查询参数：

| 参数 | 默认 | 备注 |
|---|---|---|
| `limit` | `20` | 每页条数，最多 `500` |
| `offset` | `0` | 页偏移 |
| `search` | `""` | 在标题、摘要、路径、生物和说过的话里找词；每个词都要出现，打出开头就够 |
| `read` | `false` | 配合 `search`：花大约一秒读还没有搜索过的对话里说过的话；响应里的 `unread` 是还剩几个 |
| `after`、`before` | (无) | ISO 时间：最后活动在 `after` 起（含）、`before` 之前 |
| `creature` | (无) | 只列有这个名字的生物的对话 |
| `gems` | `true` | `false` 排除 Gems 住着的对话 |
| `sort` | `last_active` | `last_active` \| `created_at` \| `name` \| `status` \| `relevance` |
| `order` | `desc` | `desc` \| `asc` |
| `status` | (无) | 精确匹配（`running`、`paused` 等） |
| `config_type` | (无) | 精确匹配（`agent`、`terrarium`） |
| `node_id` | (无) | 精确匹配，按运行对话的 lab 节点过滤 |
| `project` | (无) | 某个[项目](sessions.md#项目)的 id，或 `none` 表示没有项目的对话 |
| `refresh` | `false` | 列出前做一次增量对账，只重读 `(mtime, size)` 变过的文件 |
| `full_rescan` | `false` | 强制重读所有文件（手动改过磁盘上的 `.kohakutr` 之后用） |

`sort=relevance` 只在设了 `search` 时有意义；用其他排序时，先收集全文命中的集合，再按指定字段排。

索引不用手动刷新也能保持同步，靠的是：

- **推送。** API 服务器运行时，它持有的每个 `SessionStore` 带防抖地把更新推进索引（每 20 个事件或 5 秒，哪个先到算哪个），正常使用时索引不会落后。
- **启动对账。** 每次服务器启动，索引按指纹比对对话目录，只重读变过的文件。第一次启动全部读一遍（引导步骤），并记下它成功了。
- **`?refresh=true`。** 随时手动触发同样的增量对账，刚把备份的 `.kohakutr` 拷进对话目录时好用。刷新是单飞的：扫描进行中到达的请求排在后面，只有当某次扫描是在它到达**之后**才开始的，它才跳过自己那一遍，所以一阵连续的刷新最多扫两次，每个刷新仍反映出让客户端发请求的那些改动。`?full_rescan=true` 保持强制重读的意图，从不跳过。

这个旁路文件删了没事：下次列出时从 `.kohakutr` 重建。索引里没有任何独有的状态。

不走 HTTP、在代码里列出：

```python
from kohakuterrarium.studio.persistence.session_index import (
    get_session_index_default,
)

index = get_session_index_default()
page = index.list(search="auth bug", sort="relevance", limit=10)
for row in page.rows:
    print(row["name"], row["last_active"], row["preview"])
```

## HTTP 历史分页

历史端点每次返回一页，有上限，`limit` 默认值和最大值都是 400 条记录。`history_page` 要和记录一起保存；一次响应不是完整的日志。分页里不含 `plugin_hook_timing` 记录，追踪查看器用的 `GET /api/sessions/{session_name}/events` 会返回它们。一条记录汇总一整轮的调用：`hooks` 按插件和 hook 列出 `count`、`total_ms` 和 `longest_ms`。被拦下的调用单独成一条。

- 运行中的生物：`GET /api/sessions/{session_id}/creatures/{creature_id}/history`。
- 已保存的目标：`GET /api/sessions/{session_name}/history/{target}`。
- `stream=events`（默认）在 `events` 里返回实际的事件行。`stream=snapshot` 在 `messages` 里返回聊天记录的消息行。频道返回 `stream=channel`，记录放在 `messages` 里。

已保存对话的元数据和可用目标列表来自 `GET /api/sessions/{session_name}/history`；目标分页不含旧式的 `meta` 字段。

第一次请求不带游标。要加载更早的记录，从已加载的最旧一页取 `before` 发回去；要追新记录，从最新一页取 `after` 发回去。续页时带上返回的 `history_id` 和 `stream`。游标是不透明的，要做 URL 编码，不要解析，也不要换成数字事件 ID。`before` 和 `after` 不能同时传。`has_older` 或 `has_newer` 为 true 时沿对应方向继续。`reset_required` 为 true 时，丢掉那个 stream 缓存的范围，不带游标和 history ID 重新开始。history ID 属于这个会话：正在运行时、从文件读取时、重新打开之后，都是同一个。

`paged=false` 和非正数的 limit（包括 `limit=0`）返回 HTTP 400。运行中生物的端点也拒绝 `since_event_id`，请发不透明的 `after` 游标。只有快照的对话，即使第一次请求要的是事件页，也可能返回 `stream=snapshot`，所以一定要看响应里的 stream。

每个事件都在 `parent_branch_path` 里写出之前每一轮所在的分支，所以长对话里路径比事件本身还占地方。带 `shared_paths=true` 时，一页把每条路径只发一次，放在 `history_page.branch_paths` 里，事件用 `parent_branch_path_ref` 按位置指出自己的路径。一个条目是 `[kept, added]`：取前一个条目的前 `kept` 对，再接上 `added`。当这一页是因字节上限而结束时，这样还能装下更多事件。

刷新同一段历史的最新部分时，保留之前加载的页。只加载了部分范围时算出的 Token 总数只能当部分值看。很大的记录可能只是带 `_history_truncated` 和 `_history_detail` 的预览；展开某条记录，对运行中生物端点请求 `history/detail`，对保存的历史端点请求 `{target}/detail`，带上 `stream`、`history_id` 和 `ref=_history_detail`。要离线完整检视，用下面的 `SessionReader`。

## 压缩之后的编辑和重新生成

压缩改的是当前的提示词，但只追加的事件日志一条都不删。Studio 靠持久化下来的 `event_id`、`turn_index` 和 `branch_id` 找到可以编辑的用户消息。**保存并重新运行** 和 **重新生成** 从目标位置的历史开一个新分支，模型拿到的是当初问那一条时看到的内容，之后才写的摘要不用。原来的分支和之后的所有事件都还在，可以切换分支、继续对话。如果定位信息缺失、有歧义、指向一轮中途插进来的输入，或者和当前选中的分支对不上，操作直接失败，历史不变。

## 带图片和文件的消息：编辑、重新生成、分支

历史稳定时，编辑和重新生成某一轮用户消息，会从事件日志里重建它原来的文字、图片和文件部分。重新生成沿用这些部分；编辑则给出一份新的部分列表，开一个兄弟分支。接着旧分支往下做，模型看到的是那个分支当时的内容，继续对话之后也一样。在 Studio 里只改文字时，附件保留；删掉或替换某个附件只影响新分支。

保存下来的助手消息和已经结束的工具结果，保留结构化内容以及调用和结果的对应关系。失败的工具可能返回诊断用的图片等媒体，或不完整的文件；保存的输出仍是结构化的，错误和退出状态另外记录。回放一个已结束的结果不会再执行工具。内容不同的生成图片用不同的产物路径，所以新的兄弟分支不会覆盖先前生成的图片。后台任务结束后的结果，保留了对应调用的兼容分支能用，排除了那个调用的分支用不到；保存结果本身不会让没选中的分支继续跑。

内嵌的字节是不可变的副本：data URL 和内嵌的文件内容（包括二进制的 `FilePart.data_base64`）保存在历史里，所以改动工作区里解出来的副本，不会改变之后的回放。工具返回的声音或视频，字节则写成记录文件旁边的一个文件。二进制文件在保存前不会换成显示用的占位符。组装请求时仍然用现有的文件读取器和供应商能力；字节存下了不代表模型能读每一种 MIME 类型，显示预览照旧省掉 base64 内容。指向工作区的实时路径（`file://` 之类）保持动态，组装请求时重新从磁盘读。

生成的产物放在记录文件旁边的 `<session>.artifacts/`（`generated_images/`、`generated_videos/`、`tool_outputs/`）。用 `--session` 显式给了路径、代码里传了 `session=` 或 `Terrarium(session_dir=...)`，产物就跟着那个位置走，哪怕 `KT_SESSION_DIR` 指向别的默认目录。发给供应商的请求在出口处把存下的产物 URL 换成 data URL；存下的聊天记录里保留的是相对记录文件的短引用。本地图片只解析供应商实际会选用的内容：被现有请求预算去掉的图片，或者来自供应商不会当图片发送的角色的图片，这次请求不需要读得到。

`read` 新读到的图片结果，记下的是读取那一刻校验过的字节：有存储时存成对话产物，没有时内嵌保存。之后删掉或覆盖原图，不影响先前的结果；再读一次那个路径，拿到的是新内容。存下的 `file://` 引用是实时引用。

限制：

- 用户消息里有文字、图片、文件以外的部分时，Studio 拒绝原地编辑。
- 有不止一段文字的用户消息仍然可以重新运行，但 Studio 不会把这几段合并成一个字段来改写。
- 某一轮或压缩正在进行、或后台任务还没结束时，切换历史、编辑/重新生成和回退都会被拒绝。同一分支上的普通输入会排队，这不算切换历史。
- `/branch <turn> <branch_id>` 和 `/branch latest` 也是切换历史。选中的分支随对话保存：下一条消息接在它后面，重新打开对话时显示并恢复它。`/clear` 清掉的上下文不会回来。
- 恢复的是存下的消息和引用，找不回丢失的产物文件和进程，也不回滚对外部的副作用。归档时把记录文件和它的产物目录一起带走。本地图片缺失时，模型还没回答过的会让请求直接失败，不会悄悄丢掉；已经回答过的，请求里换成一句带文件名的说明，存下的引用不变，文件回来图片就回来；远程 URL 是否还能访问不作保证。
- 这些保证只覆盖框架的文字/图片/文件表示和所选供应商的能力。不承诺视觉内容的摘要无损，也不承诺跨供应商迁移历史。

## 压缩之下的多模态历史

编辑还没被压缩的尾部时，源输入没变的摘要可以复用。编辑已经写进摘要的某一轮时，则丢开依赖它的摘要，回到当初问那一轮时的内容。回到以前的分支，用的是那个分支实际生效的上下文，包括保留下来的媒体和调用/结果关系。单纯的恢复不会重跑原来的工具，也不会重做摘要。

压缩发给写摘要模型的是文字投影，不会让它看原图。已经被所选摘要替代的媒体，后面发给供应商的请求里不必再出现，但原始事件和还在的产物文件仍留在历史里。摘要没吃掉的后续工具结果，不会只因为对应的调用来自更早的轮次就算被覆盖；现有的来源追踪和上下文省略规则照样适用。

太长的工具输出发给模型时可能只剩一部分，继续对话或回到旧分支之后也一样。本地媒体是否可用，只对最终真正发给供应商的输入检查，所以被排除的媒体不妨碍继续，必需而又缺失的媒体仍会明确报错。这些规则只适用于稳定的历史，不适用于压缩或后台任务进行中的历史操作。

## 网页里开着的对话

页面左侧的 **运行中** 列出挂着运行时的对话。对话保存下来的生命周期是另一回事：

- **在运行、开着：** 挂着运行时，所以出现在左侧。
- **休眠、开着：** 没有运行时。记录在 **历史** 里能打开，但不在左侧列表。
- **已结束：** 你明确结束了它。记录仍能从 **历史** 打开。

关掉聊天或检查器标签页，只是断开这个视图，不会停止或结束对话，还在运行的对话留在左侧。后端把停掉或断开的生物报为不活跃后，下次刷新那一行消失。**历史** 页上的 **查看** 只读；**继续** 才会重启对话。

对话、生物或 Gems 正在启动、正在继续，或重启后正在回来时，不管在这台还是别的机器上，都不用干等：可以马上停止、结束、改名或删除。第一次启动中被你停掉的，什么都不留；保存过的对话保持原样，也不会自己回来。

每个新持久化的对话有固定的 `conversation_id`。重启或继续后运行时的团队 id 可能变，文件也可能移动、改名，但不会因此多出重复记录。`GET /api/sessions/open` 按这个标识把运行中的和保存的打开标记合并，运行中的那行优先；左侧列表只显示 `is_live: true` 的行。对话索引和查找限定在认证用户的对话目录里，一个用户的索引给不出另一个用户的行。

保存的生命周期标记是显式的。没有标记的对话在历史里能找到。运行时正常停止，保留打开标记，记为暂停/休眠；明确按 **结束** 才清掉标记、记为终止。本地、远程和集群操作都先把这个标记同步到保存的存储，左侧列表再刷新。

同一个保存的对话，继续操作是单飞（singleflight）的：几个浏览器同时请求共用一次服务器操作，其中一个取消等待，不会取消共用的继续。失败了可以重试。跨多台机器的团队里，机器离线的成员不拖住其他成员，它们[之后再加入](laboratory.md#继续对话)。其余成员要么全部成功，要么整个报错：有一个继续不了，或者某个保存的连接恢复不了，服务器就回滚已经继续的成员、删掉不完整的运行时元数据、保留原来保存的生命周期，返回失败，而不是给你一个残缺的集群。

## 转换旧格式

有些旧版写入方记下的已经是带事件、轮次和分支 ID 的规范消息，只是没更新格式标记。迁移时原样保留它们的事件日志、快照和压缩引用，不再转换一遍。

如果一个对话里规范历史和旧式历史混在一起，或有只带快照的 Agent、只有可观测性事件的 Agent，迁移在创建目标文件之前就拒绝。事件 ID 重复或无效，同样需要明确地修复。原对话完好无损；迁移不会猜新的身份，也不会自动修复以前迁移过的文件。

## 运行中不要动记录文件

进程运行时，对话的存储目录和它的上级目录要留在原地。运行时删除、改名或移动它们，行为未定义，后果由调用方自己负责，不管是通过网页的文件管理、Lab、编辑器、shell 命令还是外部程序。框架不会为此加文件系统监视或权限拦截。

同样，用通用的文件 API、写入/编辑工具或直接访问数据库去编辑、替换、删除、改名 `.kohakutr` 数据库或相关的 SQLite 文件（如 `-wal`、`-shm`），都不是受支持的运行时维护操作。正常记录、更新 Memory、迁移、开分支和删除对话，都用对话的 API。平常编辑无关的项目文件不受影响。

下面说的元数据读取协调，只覆盖一台机器上一个进程里受支持的框架操作。它不协调外部进程，也管不到绕过这些操作的任意自定义代码，也没有重新设计旧读写方之间的并发。

## 用脚本检查没在运行的对话

在装好依赖的源码检出目录里运行：

```bash
python scripts/inspect_session.py /path/to/saved.kohakutr
python scripts/inspect_session.py /path/to/saved.kohakutr --all --search "query"
```

检查脚本持有一个 `SessionStore.open_readonly()` 句柄，只关它自己这个，输出失败或被打断时也照关。它不改对话状态和最近使用时间，关闭时也不把重建出来的事件计数器写盘。它走 Store 的资源登记：进程里有快速读取方在用时会延后打开，不确定源资源是否已经释放时拒绝打开。

它只是**业务上只读**，不是 SQLite 的 `mode=ro`：原生表初始化和 SQLite 协调仍可能改动 schema 或文件字节。只对离线的记录用，别和另一个正在写它的进程一起用。它既不借用也不收尾运行中持有方的 Store，也不增加跨进程协调。

汇总计数只数键，不解码事件、频道和子代理的内容；明确指定的详情和搜索选项仍会读内容。打开一个没有持久化事件计数器的旧对话，构造 Store 时仍可能扫描事件值。只看键的汇总优化省不掉这项旧数据的启动开销。

## 网页继续前的元数据读取

`POST /api/sessions/{name}/resume/preflight` 在**读本地元数据**这一段，会自动尝试一次选择性的只读查询，不需要任何配置项或请求参数。查询能看到 SQLite WAL 里已提交的数据，把元数据行取出来，释放源资源，再在私有的内存解码器里解码。它不在源文件上做迁移、checkpoint 或业务状态更新。

“尽力而为”指的是**有准入控制的优化**，不是悄悄从错误里恢复：

- 相关的已登记旧式资源（比如运行中的 Store 或 Memory 索引）占着源文件，或另一个快速读取方抢到了准入时，本地读取走复制路径。更早的路径解析阶段本身也可能先等一个活跃的快速读取方结束，才走到这个判断。
- 候选的源 SQL 一旦开始执行，读取或解码失败就直接报告，不会再复制一份重试。本地候选 SQL 或解码失败返回 HTTP 500，`detail.code = session_metadata_read_failed`。
- 无法确认源资源已经释放时，本进程内对这个文件的相关已登记访问会一直被阻止。预检把这种资源错误映射成 HTTP 503，`detail.code = session_metadata_resource_unavailable`，后续请求在路径解析时撞上这个状态也一样。这不是可以闷头重试的普通“忙”。停掉相关工作，让 worker 结束，干净地关闭并重启进程；重启并不是修数据库。源句柄或 worker 可能还活着时，别手动清占用状态。
- 确认源资源已经释放之后，私有解码器失败不会把源文件隔离起来。

这项优化不延伸到共享的分类或版本探测读取、远程/集群预检分支、历史浏览、其他元数据使用方，也不延伸到真正的继续操作。它不引入任何跨进程安全保证。上面的[运行中不要动记录文件](#运行中不要动记录文件)是它受支持的运行条件的一部分。

## 历史查看器的统计按需加载

打开或刷新已保存对话查看器的 **聊天记录** 标签页，只加载历史索引、分支树和历史分页，不计算统计汇总。索引里的 `viewer_agents` 列出主 Agent 和挂接的 Agent，默认顺序和**同一个存储**不带过滤的汇总一样，而不是整个集群合并后的汇总。历史索引仍然只指向一个存储；`targets` 还是原来那组可以查看聊天记录的合法目标，包括频道。发现挂接的 Agent，不会让它的命名空间变成新的目标。

切到 **轨迹**、**概览** 或 **费用** 时，需要才请求当前汇总；成功或进行中的汇总在这次数据刷新内复用。除非你明确选了某个 Agent，轨迹仍然等不带过滤的汇总给出默认选择。运行中对话的检查器汇总和顶部总数一直刷新，停在聊天记录标签页上也一样。按键枚举 Agent，并不能免掉持久化计数器缺失时旧 Store 的初始化扫描。
