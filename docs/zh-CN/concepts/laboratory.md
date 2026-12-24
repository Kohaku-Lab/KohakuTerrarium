---
title: Laboratory 层
summary: KohakuTerrarium 如何跨越多台机器：基于 WebSocket 的传输、自定义 packet 系统，以及让 Studio 与 Terrarium 把远端节点当作本地节点对待的透明化技巧。
tags:
  - concepts
  - laboratory
  - multi-node
---

# Laboratory 层

**Laboratory**（在代码库中是 `kohakuterrarium.laboratory`，非
正式名称为 "Lab"）是一个网络层，让一台 KohakuTerrarium 主机能够
协调跑在远端机器上的生物。它位于管理层（Studio）与运行时引擎
（Terrarium）之间，它的全部工作就是让框架的其他部分 *察觉不到*
网络的存在。

本文从端到端介绍其设计。如果你想了解日常的运维任务（运行
`kt serve start --mode lab-host`、加入工作节点、选择面向节点的凭据），
请参见 [Laboratory 使用指南](../guides/laboratory.md)。

## 两套层级，一个心智模型

每个服务器都是一个 laboratory 的主机。有没有工作节点，除了网络跳转之外，
分层方式完全相同。

### 一台电脑

```
user-facing UI (web / CLI / TUI / desktop)
      │
      ▼
    Studio              ← 管理框架
   (catalog · identity · sessions · persistence · editors · attach)
      │
      ▼
    MultiNodeTerrariumService   ← 认识所有节点；这里只有 `_host`
      │
      ▼
    Terrarium           ← 运行时引擎：图、通道、热插拔
      │
      ▼
    Creatures           ← 真正的 Agent（LLM + 工具 + …）
```

单进程、没有网络：没有端口等待工作节点，这台电脑上的生物也不会等待
其他机器。这是 `kt serve` 默认启动的形态。`kt run` 直接使用引擎。

### 有工作节点（`--mode lab-host` + lab-clients）

```
        ┌────────────────── HOST PROCESS ──────────────────┐
        │  user-facing UI                                  │
        │       │                                          │
        │       ▼                                          │
        │     Studio                                       │
        │       │                                          │
        │       ▼                                          │
        │  MultiNodeTerrariumService                       │
        │       │                     │                    │
        │       ▼                     ▼                    │
        │  node `_host`:        HostEngine (Lab L1–L4),    │
        │  Terrarium,           one node per worker        │
        │  Creatures                  │                    │
        └───────┬───────────────────────────────┬──────────┘
                │ ws://host:8100                │
                │                               │
        ┌───────▼─────── WORKER 1 ──────┐   ┌───▼────── WORKER N ──────┐
        │  ClientConnector              │   │  ClientConnector         │
        │     ├ TerrariumRuntimeAdapter │   │     ├ …adapters…         │
        │     ├ TerrariumEventsAdapter  │   │     │                    │
        │     ├ TerrariumNodeAdapter    │   │     ▼                    │
        │     ├ TerrariumFilesAdapter   │   │  Terrarium               │
        │     ├ TerrariumSessionAdapter │   │     │                    │
        │     ├ StudioDeployAdapter     │   │     ▼                    │
        │     ├ StudioCatalogAdapter    │   │  Creatures               │
        │     ├ StudioIdentityAdapter   │   └──────────────────────────┘
        │     └ IdentityCache           │
        │        │                      │
        │        ▼                      │
        │  Terrarium                    │
        │        │                      │
        │        ▼                      │
        │  Creatures                    │
        └───────────────────────────────┘
```

Studio 仍然只调用一个 `TerrariumService` Protocol。在 Protocol
背后，`MultiNodeTerrariumService` 把每只生物粒度的操作 fan-out
并路由到正确的节点。Studio 永远不会 import Lab。

这台电脑和其他节点一样也是一个节点，id 是 `_host`：生物在它上面运行，
一个团队也可以横跨它和工作节点。service 直接询问它，不经过网络。工作节点
运行同样的 `Terrarium` 类，session store 布局也相同；它们主动外连，而不是
接受连接。

`laboratory/node/host.py:HostNode` 持有属于一个主机的一切：引擎、service、
已连接的工作节点，以及它们会话的副本。没有账户的服务器只有一个。启用
[用户账户](../guides/authentication.md#第-4-层用户账户)时每个账户有自己的，
彼此不共享任何东西。`--mode lab-host` 为所有账户的工作节点打开同一个地址；
工作节点出示的 token 决定它加入哪一个主机。

## 为什么用 WebSocket

Lab 的传输是普通的 WebSocket（生产环境中使用 `wss://`），不是
gRPC、不是裸 TCP，也不是 QUIC。三个原因：

1. **能原样穿越 Cloudflare / nginx / 企业代理。** 整个协议跑
   在单条 TCP/443 上即可，不需要额外的防火墙规则、也不需要单
   独的信令通道。
2. **浏览器原生支持。** Studio 的 web UI 与工作节点客户端使用
   同一份 wire 格式与同一份 envelope codec，因此浏览器 dashboard
   未来某个版本本身就可以充当 Lab 客户端，无需重新实现任何
   东西。
3. **天然双向、消息成帧。** L2 envelope 与一个 WebSocket binary
   frame 一一对应；不需要在字节流上再造一层消息边界。

WebSocket 并不是设计上的承重墙：[传输层](#四层) 是一
个小型 Protocol，`InProcTransport` 也实现了它（每个测试都在
用）。换成 QUIC 或 Unix socket 就只是再写一个
`_internal/transport_*.py`。

## Packet 系统

两个 Lab 节点之间的每一个字节都被封装成一个 **envelope**
（信封）。这个 envelope 是自定义的（不是 protobuf、不是 gRPC），
原因很具体：我们需要直接搬运原始二进制 payload（文件包、
session 事件 blob、tokenizer 状态），不希望承受扁平 msgpack 设
计会带来的 base64 膨胀。

### Wire 格式（L2）

```
+------------------ envelope on the wire ------------------+
| 4 bytes  big-endian uint32        header_len             |
+----------------------------------------------------------+
| header_len bytes                  msgpack-encoded header |
|   { from, to, kind, stream_id, seq, flags,               |
|     payload_len, sig_len }                               |
+----------------------------------------------------------+
| header.payload_len bytes          raw payload            |
+----------------------------------------------------------+
| header.sig_len bytes              raw signature          |
+----------------------------------------------------------+
```

Header 是 msgpack（小、schema 灵活、快）。Payload 是任意字节，
由 L4 编解码器决定如何解释。

实现见 `src/kohakuterrarium/laboratory/_internal/envelope.py`。

### 四层

| 层 | 关注点 | 关键文件 |
|----|--------|----------|
| **L1** Transport | 节点之间的字节流（WebSocket 或 in-proc） | `_internal/transport_ws.py`、`_internal/transport_inproc.py` |
| **L2** Envelope | framing、路由元信息、签名 | `_internal/envelope.py` |
| **L3** Connection | 握手、心跳、寻址、成员关系 | `_internal/host.py`、`_internal/client.py`、`_internal/protocol.py` |
| **L4** Verbs | 面向用户的投递原语 + APP 命名空间 | `verbs.py`（`Channel`、`Topic`）、`_internal/app.py`（`AppMessage`） |

### Envelope 种类

| Kind | 用途 |
|------|------|
| `SEND` | 点对点投递（L4 `Channel.send`），在订阅者之间负载均衡 |
| `BROADCAST` | pub-sub 扇出（L4 `Topic.publish`），每个订阅者都收到一份副本 |
| `APP` | 结构化的应用消息：`{namespace, type, body}`，可选的 request/response 关联 |
| `ACK` | 对需要 ack 的 `SEND` 的确认 |
| `HELLO` / `WELCOME` / `HEARTBEAT` | 连接生命周期 |
| `CONTROL` | 框架内部（subscribe、register_creature、…） |

Studio 与 Terrarium 在 wire 上做的事几乎都是 **APP** envelope。
APP 携带命名空间（例如 `terrarium.runtime`、`studio.identity`、
`terrarium.session.sync`）、type（命名空间内的动词）以及一个
msgpack body。两端按命名空间注册 *扩展处理器*；分发表是它们唯
一需要达成一致的东西。

如果请求的命名空间或 type 在接收方不存在，接收方会立即答复，调用方得到
`ServiceNotAvailableError`（HTTP 502）。这个答复不会被记住：稍后才注册的处理器
可以处理下一个请求。没有 request id 的消息永远不会得到答复。

其他得不到结果的请求也会在超时之前结束，各自抛出 `RequestEndedError` 的子类
（HTTP 502）：处理器抛出异常时是 `RequestFailedError`，它只说明是哪个操作，
traceback 留在出错节点的日志里；对方节点没有连接或中途离开时是
`RequestAbortedError`；工作节点向另一个工作节点请求只有主机才能请求的内容时是
`RequestRefusedError`。

`GET /api/nodes`
会在工作节点的 `unreachable` 状态旁给出原因；`GET /api/sessions/active` 的响应头
`X-KT-Unanswered-Nodes` 会列出没有答复的工作节点，它们的会话按最后已知的状态显示。

## 透明化目标 1：Studio 只看到一套系统

Studio 永远不知道某只生物是跑在进程内、还是远端机器上。
`TerrariumService` Protocol（`src/kohakuterrarium/terrarium/service/service.py`）
有 `add_creature`、`list_creatures`、`chat`、`connect` 这些方法。
有三个实现：

- `LocalTerrariumService`：直接调用进程内的 Terrarium。
- `RemoteTerrariumService`：把参数打包成 `terrarium.runtime`
  上的一个 APP 请求、发送、再把响应解包。每个已连接的工作节点
  对应一个实例。
- `MultiNodeTerrariumService`：持有一个 `LocalTerrariumService`
  加上每个工作节点一个 `RemoteTerrariumService`，按
  `creature_id → home_node` 注册表路由每只生物粒度的操作、对全
  局操作做 fan-out。

在 lab-host 模式下 Studio 持有那个组合实例。每个原本调用
`engine.add_creature(...)` 的 Studio 方法现在改为调用
`service.add_creature(..., on_node="worker-1")`。跳转消失了。

## 透明化目标 2：Terrarium 只看到一个引擎

通道和图拓扑也是单命名空间。一个 worker-1 上的生物调用
`send_channel("ch1", "hello")` 应该投递给每一个 listener
（包括 worker-2 上的 listener），就像两只生物住在同一个进程里一
样。Lab 通过两个机制实现这一点：

- **跨节点 connect**（`terrarium/multi_node/replication.py`）。
  当用户调用 `service.connect(creatureA, creatureB)`、两只生物
  住在不同的工作节点上时，主机会：
  1. 在两个工作节点的图上都添加该通道对象。
  2. 在发送端工作节点上接好发送端的 send-side。
  3. 在接收端工作节点上接好接收端的 listen-side。
  4. 通过 `terrarium.broadcast` 交叉订阅，让发送端工作节点上
     的本地 send 扇出到接收端工作节点，并在那里 inject 路径
     把消息重放进本地通道注册表。
  5. 把这条链记录在 `service._cluster_links`（一个由
     `(node_id, graph_id)` 对组成的 `set[frozenset]`）里。
- **输出接线 forwarder**（`TerrariumOutputWireAdapter`）。指向
  其他工作节点上生物的输出接线目标，也通过 broadcast 适配器
  以同样的方式解析。

跨节点 connect 之后，两个工作节点的图就组成了一个 *集群*：
一个跨机器分布的逻辑多生物图。主机的
`MultiNodeTerrariumService` 用集群集合对列表进行折叠（fold）
（`list_creatures` 显示并集；`list_channels` 按名称去重），所
以前端看到的是一个连通分量，即使每个工作节点都保留着自己的引
擎图。

热插拔的工作方式相同：service 把新生物送到指定的节点。用
`group_add_node` 生成的生物在生成者所在的节点上运行，或在 `machine` 指名的
已连接工作节点上运行。

孩子在别的节点时，主机检查整张图的规则与上限，先为它保留位置，再让那个节点启动它。
生物的文件夹、模型选择和创建者的插件规则会一起送去；包则必须已安装在那里。孩子有
自己的引擎图，主机把它和创建者的图连在一起，所以不需要频道也是同一个团队。受限
账号只能指名有文件夹开放给它的工作节点。

其他组工具和 Drive 工具涵盖整个图。节点只知道自己的那一部分，所以会询问主机
（`terrarium.group`）；主机收集其他节点的部分，套用和单一节点相同的规则，再让每个
节点执行自己的那一部分。主机只替节点自己运行的生物回答。只在一个节点上的图
只在启动生物之前询问主机，因为另一个节点上可能正有一只在启动。

- 变更需要的节点离线时，什么都不会变更，回答会说明它从何时起离线；之后也不会补做。
  `group_send` 消息则会等待。
- 移除一只生物时，如果它某个孩子所在的节点离线，那个孩子会在节点回来时交给上一层的
  创建者。主机把这件事记在它的会话文件夹里，所以期间重启也没关系。
  但如果重启之后、节点回来之前，那位创建者也被移除，孩子可能就没有创建者了。
- 你自己删除频道时，在线的节点会立即删除它；离线的节点回来后再删除，除非图里那时已有同名的新频道。主机的会话文件夹里会留一条记录等它回来，主机重启后也有效。
- 没有主机时，生物仍然可以变更团队中位于自己节点的部分。
- 图在某个节点上的部分断开，但其他节点上的生物仍把它们连在一起时，仍然是同一个图。
- Drive 留在被指派生物所在的节点。

## 会话：通过同步事件来镜像

Lab 中最独特的设计选择就是持久化的实现方式。

### 权威写入端 + 读侧镜像

每个运行中的生物都恰好有一个 **权威的** `SessionStore`（通过
KohakuVault 的 SQLite 文件），就在托管它的那个工作节点上。
每个 session 文件只有一个写入者。生物产生的所有事件先落到那
个文件里。

工作节点 attach store 的同一刻，它还会安装一个
**`SessionEventTee`**（`session/sync.py`）。这个 tee：

1. 同步快照该 store 的 `meta` 并把它作为第一条 wire 消息入队。
2. 订阅该 store 的 append 回调。
3. 把每一个事件作为一条 `terrarium.session.sync` 命名空间下
   的 APP 消息（snapshot 用 type `meta`，每次 append 用 type
   `event`）发送给主机。
4. 每次图检查点之后，发送有变化的 `meta` 键，这样之后加入的成
   员和频道在 resume 时也会回来。为生物选择的内容（模型、插件、工
   具及其选项、提示词修改、所显示的分支）一保存就会发送。
5. 发送每一条频道消息（type `channel`），编号与工作节点文件里的相
   同。发送前先询问镜像已有什么。
6. 发送插件用 `set_state` 和 `set_session_state` 保存的内容（type
   `plugin_state` 和 `plugin_state_piece`），在没有记录等待时进行：
   短时间内的多次写入合并发送，而且只发送镜像没有的行。会话结束时，
   这些内容送达之后会话才算发送完毕，因为 resume 从镜像读取它们。
   超过 8 MiB 的值，或者不是普通数据的值，留在工作节点，并写入其日
   志。
7. 发送每个已结束的子代理的对话（type `runs` 和 `run_piece`），一次
   一小块，而且只在没有其他内容等待时发送。中断的传输会从停下的地
   方继续。

主机运行一个 **`SessionMirrorWriter`**，接收这些消息并把它们
写入它自己 session 目录下的一个 **mirror store**
（`<KT_CONFIG_DIR>/sessions/mirror/<graph_id>.kohakutr`）。这
个镜像是一个真正的 `SessionStore`，与工作节点上的那个相同，只
是以 append-only 方式打开，承接 wire 驱动的事件流。

Studio 的读 API（history、viewer、search、fork）都从镜像读，
而不是从工作节点读。镜像是本地 SQLite，所以翻阅一万个事件不
会每页都来一次 round-trip。

### 顺序与持久性

- Tee 使用一个每 session 一份的 outbound asyncio 队列。事件按
  append 顺序投递到主机。如果链接掉了，pump 会有界回退重试，
  事件被缓冲，不会丢失。队列放不下的事件会从工作节点的文件里
  读出，并先于更新的事件发送。
- 工作节点上的图合并或拆分时，tee 会先发送新 session 文件里有
  而镜像里没有的内容，所以每个结果图的镜像都有完整历史。
- 镜像写入器会先 apply meta 键（这样 `config_path` /
  `config_snapshot` 会先于任何事件落地），再随到达顺序追加事
  件。每个 key 的写入是独立的：单个失败的 key 不会中止其他
  写入。
- 从镜像目录之外的已保存文件 resume 的 session，会继续镜像到同
  一个文件。`mirror/continued.json` 记录了这些文件，所以主机重启
  之后也是如此。
- 启动失败、工作节点删除了新的 session 文件时，它会请主机也删除
  对应的镜像。
- session 结束时，tee 仍会把等待中的内容发完。工作节点关闭时最多
  为此等三秒，剩下的在下次启动时发送：工作节点 session 目录里的
  `mirrored-<worker>.json` 列出要检查的 session，主机会回答镜像里
  已有什么。已被删除的镜像不会被改动。
- 当初没有频道消息的镜像会补上一次：能发送它们的工作节点启动时，会
  查看自己的 session 目录和历次 resume 留下的文件，完成后写下
  `.kt-channels-<worker>`。
- 完整的对话只保存在工作节点的文件里。历史列表和概览从事件重放出它。
- 如果那时 session 已经属于另一台机器，主机会改为给出一个“部分”
  的 id。工作节点把自己的整个文件用这个 id 发到 `mirror/parts/`，
  它不出现在任何列表里。主机把最后一条共同记录之后的行作为分支
  追加到 session（在它运行的地方，或者直接写进文件），然后删除
  这个部分。拥有 session 的机器不在线时，主机会一直等待，重启后
  也是如此。
- 合并吸收了一个 session 时，它的镜像会被关闭，resume 时会转到合
  并后 session 的镜像，与单机一致。
- 删除 session 时，主机会删除它的镜像，并让工作节点删除自己的文
  件；产物只有在用户选择时才会删除。工作节点不在线时，主机的
  session 目录里会留一条记录，主机重启后仍在，等工作节点重新加入
  时执行，先于主机询问它在运行什么。在此之前，主机不接收该
  session 的事件。
- 主机的镜像文件是 best-effort 的。工作节点本地文件始终是
  resume 的真理来源。

### 为什么这样设计

事件级镜像而不是快照级镜像，有两个原因：

1. **实时读取。** Studio 的历史 viewer 一收到事件就能展示；
   没有 polling、没有秒级的最终一致性意外。
2. **断线生还。** 如果工作节点在对话中途掉线，主机仍然拥有
   到断线为止的每一个事件（Studio 继续响应历史查询）。工作
   节点重连时，tee 先询问镜像已有什么，从工作节点的文件补上
   缺少的部分，再从下一个事件继续推送。

代价是一份 session 同时存在于两个地方。我们始终把工作节点的
文件视为权威；镜像存在是为了读取方便，以及作为 resume 时推回
工作节点的磁盘镜像（见下文）。

### 为什么不分片 session

每只生物 / 图都只有一个文件。我们考虑过事件级 fan-out 到多个
镜像，但拒绝了，原因是：

- KohakuVault 的 SQLite append 已经很快（每事件约 50 µs）。
- 单文件简化了 fork / search / viewer 的代码路径。
- 镜像是忠实的副本；你可以直接 `cp` 走然后在任何节点上 resume。

## Resume：把磁盘镜像推回去

Resume 跑的还是它一直跑的那段 `engine.adopt_session(path)`，
但在多节点模式下，path 在主机上，而引擎在工作节点上。主
机负责架起这座桥：

1. 用户在 "Saved" 标签页里选一个 session，点击 **Resume on
   worker-1**。前端发送
   `POST /api/sessions/{sid}/resume {"on_node": "worker-1"}`。
2. 该路由打开镜像文件、checkpoint 任何内存中的写入
   （`mirror.checkpoint(sid)` flush SQLite WAL），读取原始字
   节，并把它们流式传给 worker-1 的 `terrarium.files` 适配
   器，scope 为 `config://resume/`。
3. 字节落到工作节点磁盘后，该路由调用 worker-1 的
   `terrarium.session.resume` 适配器，传入刚刚推过去的文件的
   绝对路径。
4. 工作节点的适配器调用 `engine.adopt_session(local_path)`，
   它会读取 meta，分发到单生物
   （`_resume_agent_into_engine`）或多生物
   （`_resume_terrarium_into_engine`）的重建流程，attach
   store，并启动每个被采纳的生物。
5. 工作节点的 `WorkerSessionAttacher` 安装一个新的
   `SessionEventTee`；resume 后的生物之后产生的事件流回主机
   镜像，就像它们一开始就在那里被生成一样。

### 为什么 meta 里要放 config 快照

对于 recipe 定义的生物，工作节点可以 `Agent.from_path(...)`，
因为 recipe 文件夹在工作节点的文件系统上存在。但是 inline 生
成的生物（SDK 用法，以及用户用 `--home-dir` 隔离工作节点磁盘
时的 recipe）经常在这台机器上根本没有可以加载的文件夹。为了
让这些生物能在任何节点上 resume，工作节点的
`_ensure_store_meta`（`src/kohakuterrarium/laboratory/adapters/_worker_session.py`）
会通过 `pack_agent_config` 捕获完整的 `AgentConfig` 并把它存
在 `meta["config_snapshot"]` 下。Resume 路径
（`session/resume/resume.py::_rebuild_agent`）在文件夹存在时优先用
`config_path`，否则 fallback 到 `unpack_agent_config(snapshot)`。

### 单生物 resume（CF-6 基线）

一个工作节点上的一只生物：

```
host: read mirror bytes
host: terrarium.files.write_stream → worker (config://resume/<sid>.kohakutr)
host: terrarium.session.resume(path) → worker
worker: engine.adopt_session(path)
        → resume_into_engine → _resume_agent_into_engine
        → resume_agent_async (reads meta, rebuilds Agent, injects saved
          conversation + scratchpad + triggers, attaches store)
        → add_creature(rebuilt_creature)
        → attach_session(graph_id, store)
worker: WorkerSessionAttacher.attach(creature_id)
        → installs SessionEventTee for future events
host: register session in _meta; respond with the synthesized Session handle
```

### 多生物图 resume（CF-6 cluster）

对于跨多个工作节点的集群（每个工作节点托管该集群连通分量
的一部分），用户传入一个 `members` 列表：

```http
POST /api/sessions/{primary_sid}/resume
{
  "on_node": "worker-1",
  "members": [
    {"sid": "graph_abc", "on_node": "worker-1"},
    {"sid": "graph_def", "on_node": "worker-2"}
  ]
}
```

该路由会：

1. 校验每一个指名的工作节点都已连接（避免推到一部分、在另一
   部分失败，留下半 resume 的集群）。
2. 对每一个成员：针对该成员的 `(sid, on_node)` 跑一遍单生物
   resume 流程。
3. 在每个成员都重新跑起来之后，**重新发起
   `service.connect`**，针对集群 meta 中编码的每一条跨节点链
   接，让 `_cluster_links` 被重新填充，通道发送的扇出方式与
   关闭之前完全一致。
4. 返回带 `cluster_members` 的合并后的 `Session` handle。

集群成员列表会在 `stop_session` 时持久化到每个成员的镜像
meta 里，因此一个集群可以从任何成员的保存文件自动发现（当省
略 `members` 时，该路由就会这么做）。

**这一切由 `tests/e2e/test_multinode_journey.py` 中的步骤 *32g
CF-6 cluster resume* 端到端测试**：它在 w1 上生成 alpha、在
w2 上生成 bravo，在它们之间建立一条跨节点通道，驱动跨桥的聊
天流量，删除两个 active session，然后通过 members API resume，
并验证 `_cluster_links` 已被重新填充、聊天仍然正确路由。

### 运行时拓扑变更：快照 + 回放

Recipe（`terrarium.yaml`）描述图启动时的拓扑。在 recipe 加载
**之后**由用户（或特权工具）追加的一切（通过
`service.add_channel` 增加的通道、通过 `service.connect` 增加
的接线、通过 `disconnect` / `unwire` 做的移除）只存在于引
擎内存中的 `GraphTopology`。如果不做持久化，每一次 close +
resume 都会丢失。

引擎在每一次变更（`add_channel`、`remove_channel`、`connect`、
`disconnect`、`wire_creature`、`unwire_creature`）之后，把当
前拓扑的*完整快照*写入 `store.meta["runtime_topology"]`。形
状是：

```
{
    "channels":     [{"name": str, "description": str}, ...],
    "listen_edges": {creature_id: [channel_name, ...]},
    "send_edges":   {creature_id: [channel_name, ...]}
}
```

Resume 时，`_resume_terrarium_into_engine` 先重建 recipe 描述
的拓扑，然后调用 `topology_snapshot.replay(engine, sid)`，把
保存的快照里尚未出现在图中的每一个通道 + 接线都加进去。因
为快照是*完整的*（不是 delta log），用户的移除也被反映出来：
任何被用户移除的东西就是不在快照里。

实现：`src/kohakuterrarium/terrarium/graph/snapshot.py`。
测试：`tests/integration/test_runtime_topology_resume.py`。

### 当前已知的限制

| 场景 | 状态 |
|------|------|
| 1 工作节点上 1 生物 | ✅ 已测试（journey 32d） |
| 主机上由 recipe 生成的多生物图 | ✅ 使用标准的 `_resume_terrarium_into_engine` |
| N=2 工作节点、每个 1 生物、跨节点桥接的集群 | ✅ 已测试（journey 32g / CF-6） |
| 3+ 工作节点的集群 | ⚠ 未测试（机制相同，只是成员更多） |
| 每个工作节点带多只生物的集群 | ⚠ 未测试但应该可以工作：每个工作节点的 resume 各自独立地重建自己的图 |
| recipe 文件内的每生物 `on_node` | ❌ 不支持：recipe schema 没有 node 字段。请通过逐个 `add_creature(on_node=…)` + `service.connect` 手动组合 |
| 目标工作节点离线时 resume | ❌ 返回 404 并带上缺失的工作节点名，重连它或指定另一个工作节点 |

## Identity：本地优先

LLM 凭据是 per-process 的，而不是 per-cluster 的。1.5.x 的默
认行为是 **本地优先**：

1. 工作节点的 `IdentityCache.sync_api_key(provider)` 先读取
   工作节点自己的 `<KT_CONFIG_DIR>/api_keys.yaml` 与 provider
   的环境变量。
2. 只有 miss 时才会通过 `studio.identity` 询问主机。主机只在为该
   工作节点启动生物、应用 recipe 或切换模型期间借出该模型的登录。
3. Codex OAuth token（`<KT_CONFIG_DIR>/codex-auth.json`）也一
   样：本地优先、主机其次。主机只借出 access token，自己保留
   refresh token，因此登录只由主机更新。

`--home-dir` 旗标（`kt serve`、`kt lab-client`）会设置
`KT_CONFIG_DIR`，所以每个工作节点都能在磁盘上携带自己独立的
凭据存储。

在 Settings → Providers 里，用户通过 **Manage on:** 选择正在
编辑哪个节点的凭据存储。在选中某个工作节点时保存一个 key，会
通过 Lab APP 把写入路由到该工作节点的
`StudioIdentityAdapter`，由它持久化到工作节点的本地文件。
Codex login 也是一样：在选中工作节点时点击 **Codex
login**，会在 *那个工作节点上* 跑 OAuth 流程，所以浏览器在
工作节点机器上打开，最终的 token 落在工作节点的磁盘上。

## 节点定向的设置

有些运行时配置是按 **执行节点** 的，而不是按集群。
[Drive 运行时](./multi-agent/drive.md)是当前的例子，它遵循和 identity
相同的「在运行它的节点上解析」规则。

每个 worker 在它自己的 `KT_CONFIG_DIR` 下拥有自己的 `drive-settings.yaml`。
一个 worker 在启动时从*它本地的* Studio 设置解析器构建它的 `Terrarium`；
host 的设置只适用于 host 上的生物。
一次设置读/写携带一个 **目标节点**：

```text
user -> host Studio / API 设置（已选目标节点）
     -> Laboratory studio.settings 请求
     -> worker 端的设置适配器读/写那个 worker 的 config home
```

因为包安装是按节点的，*可用* 注册项的集合是节点特定的：设置 UI 必须
拉取目标 worker 的目录，绝不假设 host 的。应用一次变更会路由到那个
worker，然后要么重新配置它的活 Terrarium，要么返回 `restart_required`——
host 从不直接编辑 worker 的文件，也从不假装 host 安装的注册代码在远程
存在。

两条从 Lab 设计的其余部分延续下来的不变式：

- **`DriveRuntimeSpec` 仅在进程内。** 它持有活的注册项实例，所以它绝不
  上线传输。Laboratory 传输可序列化的注册项 **名称 + 选项 + 运行时
  配置**，worker 把它们解析成它自己的 spec——和 identity 的本地优先
  凭据解析同一套路。
- **`TerrariumService` 仍是唯一的运行时控制界面。** Drive 记录操作路由到
  拥有该图的 worker，正如 `chat` 和 `connect`；host 的镜像事件副本是只读
  的，绝不是可写的 Drive 权威。

## 文件、部署与沙箱

- **`terrarium.files`**：通过 Lab APP 的 scope 受限文件
  IO。五个 scope：`workspace://<creature>`、`memory://<creature>`、
  `package://<name>`、`recipe://<id>`、`config://`。>512 KB
  payload 流式读写；幂等原子 commit（被采纳的 SessionStore 持
  开的目标文件不会被重写，见 `_op_write_commit`）。
- **`studio.deploy`**：`push_creature_bundle`：遍历一只生物
  文件夹，计算每文件 SHA，通过 `terrarium.files` 推送，原子
  rename 到 `recipe://<name>/...`。重复推送通过哈希检查保持
  幂等，所以已经有该 recipe 的工作节点不会再下载一次。
  改动过的文件，或同名的另一个 recipe，会放进旁边单独的文件夹。
- **`terrarium.node`**：节点操作。Studio 按名称调用，在生物所在
  的节点上执行，本机引擎与工作节点使用同一套代码：聊天、终端、
  文件读取与监视、子代理对话，以及插件、工具和触发器的页面。节点断开时，
  其生物的 WebSocket 以代码 1012 关闭，正通过 HTTP 给出的聊天回答以 503
  结束，它为主机运行的 shell 也随之结束。
- 路径形式的 `add_creature("./my-creature/")` 如果工作节点的
  文件系统看不到该路径就会被拒绝。请先用 `studio.deploy` 推
  bundle，然后用工作节点侧的 `recipe://` 路径生成。

## 集群范围的折叠

用户在 dashboard 里打开一个 session，看到的是 **一个** 聊天和
**一份** 生物列表，即使该集群横跨三个工作节点。折叠发生在两
个地方：

- **列表**（`studio.sessions.cluster_fold`）。已保存 session
  列表、active session 列表、运行时图快照都会把同一集群的成员
  合并到主 sid 之下（字典序最小的成员 sid = 主 sid）。前端永
  远不会看到一个集群对应 N 个独立的 session。
- **运行**（聊天 WebSocket、通道、记忆、组工具）。每只生物的
  定位都通过 `_home` 注册表解析，因此即使调用者按名字寻址，
  `chat` 与 `inject_input` 也能找到正确的工作节点。

## 一眼速览的术语表

| 术语 | 含义 |
|------|------|
| **Lab / Laboratory** | `kohakuterrarium.laboratory` 包；网络层。 |
| **Host / 主机** | 运行 `kt serve start --mode lab-host` 的进程。拥有 Studio + `HostEngine`，自己也作为节点 `_host` 运行生物。 |
| **Worker / 工作节点** | 运行 `kt lab-client` 的进程。托管生物，通过 Lab 适配器把它们暴露出来。 |
| **Node / 节点** | 主机或工作节点，即任何说 Lab 协议的进程。通过 `node_id`（`_host` 或 client 的 `--name`）寻址。 |
| **Adapter / 适配器** | 实现一个或多个 APP 命名空间的类（例如 `TerrariumRuntimeAdapter` 服务 `terrarium.runtime` 命名空间）。 |
| **`TerrariumService`** | Studio 调用的 Protocol。三个实现：`Local`、`Remote`、`MultiNode`。 |
| **Cluster / 集群** | 一组跨节点连接的图。由 `MultiNodeTerrariumService._cluster_links` 跟踪。从用户视角看就是一个逻辑 session。 |
| **Mirror / 镜像** | 主机侧的工作节点 session 文件副本，由 `SessionEventTee` → `SessionMirrorWriter` 填充。所有读 API 的来源。 |
| **Cluster fold / 集群折叠** | 对 `_cluster_links` 做并查集，把每个成员 sid 映射到集群的主 sid；在前端列出或寻址一个集群的所有地方都会用到。 |

## 延伸阅读

- [Laboratory 使用指南](../guides/laboratory.md)：如何实际
  运行它。
- [会话](../guides/sessions.md)：持久化的基础知识（单
  节点）。
- [Terrarium](./multi-agent/terrarium.md)：Lab 包裹的引擎。
