---
title: 多台机器怎么连在一起（Laboratory）
summary: KohakuTerrarium 怎么跨多台机器运行：基于 WebSocket 的传输、自定义的数据包格式，以及怎么让 Studio 和生态瓶把远程节点当本地节点用。
tags:
  - concepts
  - laboratory
  - multi-node
---

# 多台机器怎么连在一起（Laboratory）

**Laboratory**（代码里是 `kohakuterrarium.laboratory`，口头叫“Lab”）是网络层：有了它，一台 KohakuTerrarium 主机就能调度跑在别的机器上的生物。它夹在管理层（Studio）和运行时引擎（Terrarium）之间，唯一的任务是让框架的其他部分*感觉不到*网络的存在。

这篇从头到尾讲它的设计。日常运维（运行 `kt serve start --mode lab-host`、加 worker、给各节点挑凭据）看[使用多台机器](../guides/laboratory.md)。

## 两套层级，一个心智模型

每个服务器都是一个 laboratory 的主机。有没有 worker，分层都一样，区别只是多一跳网络。

### 一台电脑

```
user-facing UI (web / CLI / TUI / desktop)
      │
      ▼
    Studio              ← management framework
   (catalog · identity · sessions · persistence · editors · attach)
      │
      ▼
    MultiNodeTerrariumService   ← knows the nodes; here only `_host`
      │
      ▼
    Terrarium           ← runtime engine: graph, channels, hot-plug
      │
      ▼
    Creatures           ← the actual agents (LLM + tools + …)
```

只有一个进程，不走网络：没有端口在等 worker，这台电脑上的生物做事也不用等别的机器。`kt serve` 默认就是这样启动的。`kt run` 直接用引擎。

### 带 worker（设置 → **机器** 或 `--mode lab-host`，再加 lab-client）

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

Studio 调用的还是同一个 `TerrariumService` Protocol。Protocol 后面由 `MultiNodeTerrariumService` 分发：针对某只生物的操作，路由到它所在的节点。Studio 从不 import Lab。

这台电脑也是一个节点，和其他节点一样，id 是 `_host`：生物可以跑在它上面，一个团队也可以横跨它和几台 worker。service 问它时直接调用，不走网络。worker 跑的是同一个 `Terrarium` 类，记录的存储布局也一样；它们主动向外连接，不接受别人连进来。

`machines/node/host.py:HostNode` 装着一个主机的全部东西：引擎、service、连上来的 worker，以及它们对话记录的副本。不开账号的服务器只有一个。开了[用户账号](../guides/authentication.md#第-4-层用户账号)后，每个账号各有一个，两个账号之间什么都不共享。设置 → **机器** 里的开关和 `--mode lab-host` 给所有账号的 worker 开的是同一个地址；worker 出示哪个 Token，就加入哪个主机。

### 两种放行方式

worker 连上来时出示两样之一：

- **通行码**：一个账号的所有 worker 共用。知道它就能加入，所以只在实验室的端口上认，也就是用户自己的网络里。
- **自己的密钥**，来自[配对](../guides/laboratory.md#让别的网络里的电脑加入)。worker 生成一对 Ed25519 密钥，私钥留在自己文件夹的 `joined.json`；主机把公钥连同账号存进 `remote-access/machines.json`。拿到这个文件的副本，也进不来。

配对走 HTTPS：worker 发出配对码、名称和公钥，两边各显示一个数字，主机那边有人允许之后，worker 拿到配对 id 和主机的公钥。

两边的私钥都从不发送。每次连接，双方各出一个新随机数，对一封写着地址和这两个数的信签名：

```
worker                                      主机
  HELLO  配对 id，worker 的随机数          ->
  <-  证明：主机的随机数和签名
  （是当初配对的那台主机吗？）
  证明：worker 的签名                      ->
                                            （认得这个配对吗？密钥对得上吗？）
  <-  WELCOME，或 REJECT "removed"
```

主机先签。所以换了新地址的 worker，在签任何东西之前就知道应答的还是同一台主机；捡到隧道旧地址的陌生人拿不到任何用得上的东西。他把信转给真正的主机也没用：主机签的是自己的地址，跟 worker 去的那个对不上。经主机证明身份后被告知已移除的 worker，会停止请求，等新的配对。

配对过的 worker 从 `api/remote_access` 的入口进来，路径是 `/pair-machine/line`。这个入口为它们响应三个路径，其余一律拒绝。

### 通过用户的 SSH

[用 SSH 添加的服务器](../guides/laboratory.md#添加一台用-ssh-连得上的服务器)也是配对过的 worker，区别是主机会自己连过去。用户自己的 `ssh` 开一个进程，在那里运行一个 Python，之后的事都靠它：查看环境、安装，然后传 laboratory 的数据。

- **配对**不用核对数字：能登录的人就能为这台服务器担保。密钥由主机生成，私钥经 SSH 连接写进 `joined.json`，只有那个用户读得到。
- **worker 不开任何端口。** 它在一个 socket 文件旁等待，那个文件放在新建的文件夹里，只有它的用户进得去。这个文件夹不放在主目录，因为主目录可能是不支持 socket 的网络盘：先用临时文件夹，不行才用这次登录专属的那个（`XDG_RUNTIME_DIR`，最后一个登录结束时就会消失）。文件不见时会再建一个。路径写在它自己文件夹的 `meeting.json` 里。`ssh` 启动的程序在这个文件和主机之间搬数据，最多领先对方 8 MB。然后双方照上面的方式证明自己的密钥。
- **连接随时可以断。** worker 继续工作，等下一条连接来取代前一条。
- **好几台电脑共用一个主目录时：** `meeting.json` 记着 worker 在哪台电脑上运行，worker 每 20 秒在里面把数字加一。只要数字还在增加，就不会启动第二个 worker；主机会经由登录的那台连到那台电脑。这不靠网络盘的锁和时钟：想知道的一方用自己的时钟看 70 秒，看数字有没有动。失联过的 worker 回来时，发现文件里已经换成另一个，就会自己结束。这里的 KT 也用同样的方式，在 `ssh-machines-kept.json` 里说明连接由它负责（`utils/process/claim.py`）。

只有最后这一步会转发端口（`ssh -W`）。只有一台电脑的服务器就算禁止转发也能添加；主机是 Windows 时，用自带的 `ssh` 就够了。代码在 `machines/by_ssh/`，建立在 `hypha/` 之上。

## 为什么用 WebSocket

Lab 用普通的 WebSocket 传输（生产环境用 `wss://`），不用 gRPC、裸 TCP 或 QUIC。三个理由：

1. **能原样穿过 Cloudflare / nginx / 公司的网络代理。** 整个协议走一条 TCP/443 就够了，不用配防火墙规则，也不用单独的信令通道。
2. **浏览器原生支持。** Studio 的网页界面和 worker 客户端用同一种线上格式、同一个 envelope 编解码器。
3. **双向，而且自带消息分帧。** 一个 L2 envelope 正好对应一个 WebSocket 二进制帧，不用在字节流上自己划消息边界。

设计并不依赖 WebSocket：[传输层](#四层)只是一个很小的 Protocol，`InProcTransport` 也实现了它（所有测试都用它）。想换成 QUIC 或 Unix socket，再写一个 `laboratory/_internal/transport_*.py` 就行。

## Packet 系统

两个 Lab 节点之间传的每一个字节都装在一个 **envelope**（信封）里。envelope 是自己定义的（不是 protobuf，也不是 gRPC），原因很实在：要直接搬原始二进制 payload（文件包、对话事件 blob、tokenizer 状态），而纯 msgpack 的设计会逼我们做 base64，白白变大。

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

header 是 msgpack（小、schema 灵活、快）。payload 是任意字节，怎么解释由 L4 的编解码器决定。

实现见 `src/kohakuterrarium/laboratory/_internal/envelope.py`。

### 四层

| 层 | 管什么 | 关键文件 |
|----|--------|----------|
| **L1** Transport | 节点之间的字节流（WebSocket 或进程内） | `laboratory/_internal/transport/ws.py`、`laboratory/_internal/transport/inproc.py` |
| **L2** Envelope | 分帧、路由元数据、签名 | `laboratory/_internal/envelope.py` |
| **L3** Connection | 握手、心跳、寻址、成员关系 | `laboratory/_internal/host.py`、`laboratory/_internal/client.py`、`laboratory/_internal/protocol.py` |
| **L4** Verbs | 用户能看到的投递原语 + APP 命名空间 | `laboratory/verbs.py`（`Channel`、`Topic`）、`laboratory/_internal/app/`（`AppMessage`） |

### Envelope 种类

| Kind | 用途 |
|------|------|
| `SEND` | 点对点投递（L4 `Channel.send`），在订阅者之间做负载均衡 |
| `BROADCAST` | pub-sub 扇出（L4 `Topic.publish`），每个订阅者都收到一份 |
| `APP` | 结构化的应用消息：`{namespace, type, body}`，可以带请求/响应关联 |
| `ACK` | 确认收到需要 ack 的 `SEND` |
| `HELLO` / `WELCOME` / `HEARTBEAT` | 连接的生命周期 |
| `CONTROL` | 框架内部用（subscribe、register_creature、…） |

Studio 和生态瓶走网络做的事，几乎都是 **APP** envelope。APP 带着命名空间（比如 `terrarium.runtime`、`studio.identity`、`terrarium.session.sync`）、type（命名空间里的动词）和一个 msgpack body。两端按命名空间注册*扩展处理器*，双方只需要在这张分发表上对得上。

请求的命名空间或 type 接收方没有，接收方会马上答复，调用方拿到 `ServiceNotAvailableError`（HTTP 502）。这个答复不会被记住：处理器哪怕下一刻才注册，下一个请求就能用上。没有 request id 的消息永远收不到答复。

其他拿不到结果的请求，也会在超时之前结束，各自抛出 `RequestEndedError` 的一个子类（HTTP 502）：处理器抛了异常，是 `RequestFailedError`，它只说明是哪个操作，traceback 留在出错节点的日志里；对方节点离线或中途走了，是 `RequestAbortedError`；一个 worker 向另一个 worker 请求只有主机能请求的东西，是 `RequestRefusedError`。

`GET /api/nodes` 会在 worker 的 `unreachable` 状态旁边给出原因。`GET /api/sessions/active` 的响应头 `X-KT-Unanswered-Nodes` 列出没答复的 worker，它们的对话按最后一次知道的样子列出。

## 透明化目标 1：Studio 只看到一套系统

Studio 从不知道一只生物是跑在本进程里，还是在远程机器上。`TerrariumService` Protocol（`src/kohakuterrarium/terrarium/service/service.py`）提供 `add_creature`、`list_creatures`、`chat`、`connect` 这些方法，有三个实现：

- `LocalTerrariumService`：直接调用本进程里的生态瓶。
- `RemoteTerrariumService`：把参数打包成 `terrarium.runtime` 上的一个 APP 请求，发出去，再解开响应。每台连上的 worker 一个实例。
- `MultiNodeTerrariumService`：这台电脑一个 `LocalTerrariumService`，每台 worker 一个 `RemoteTerrariumService`。针对某只生物的操作按 `creature_id → home_node` 注册表路由，全局操作分发给所有节点。

在服务器上，Studio 拿到的永远是这个组合实现。原来调用 `engine.add_creature(...)` 的 Studio 方法，现在调用 `service.add_creature(..., on_node="worker-1")`。那一跳网络就看不见了。

<a id="透明化目标-2terrarium-只看到一个引擎"></a>

## 透明化目标 2：生态瓶只看到一个引擎

频道和团队拓扑也共用一个命名空间。worker-1 上的生物调用 `send_channel("ch1", "hello")`，每个收听者都应该收到（包括 worker-2 上的），就像两只生物在同一个进程里一样。Lab 靠两个机制做到：

- **跨节点连接**（`terrarium/multi_node/channels/replication.py`）。用户调用 `service.connect(creatureA, creatureB)`，而两只生物在不同 worker 上时，主机会：
  1. 在两台 worker 的图里都加上这个频道对象。
  2. 在发送方的 worker 上接好发言这一端。
  3. 在接收方的 worker 上接好收听这一端。
  4. 通过 `terrarium.broadcast` 互相订阅：发送方 worker 上的本地发言扇出到接收方 worker，由那边的注入路径重放进本地频道注册表。
  5. 把这条连接记进 `service._cluster_links`（一个由 `(node_id, graph_id)` 对组成的 `set[frozenset]`）。
- **输出转发器**（`TerrariumOutputWireAdapter`）。输出转发的目标是别的 worker 上的生物时，同样通过广播适配器解析。

跨节点连接之后，两台 worker 上的图组成一个*集群*：一个分布在多台机器上的逻辑团队。主机的 `MultiNodeTerrariumService` 按集群合并列表（`list_creatures` 给出并集，`list_channels` 按名字去重），所以前端看到的是一个连通分量，尽管每台 worker 还各自保留着自己的引擎图。

热插拔也是这样：service 把新生物送到它指定的节点。用 `group_add_node` 创建的帮手，跑在创建它的生物所在的节点上，或者 `machine` 点名的那台已连接 worker 上。

帮手要放到别处时，主机先检查整张图的规则和上限，给它占一个位置，再让那个节点启动它。帮手会带上生物文件夹、模型选择和创建者的插件规则；扩展包则必须那边已经装好。帮手有自己的引擎图，主机把这张图和创建者的连起来，所以不用频道，两者也是一个团队。受限账号只能点名那些有文件夹对它开放的 worker。

其他团队工具和 Drive 工具作用于整张图。节点只知道自己那一部分，所以要问主机（`terrarium.group`）：主机收齐其他节点的部分，按单节点时的同一套规则判断，再让各节点执行自己那一份。主机只替某个节点自己运行的生物回答它。整张图都在一个节点上时，只有启动生物之前才问主机，因为别的节点上可能正有一只在启动。

`/fork` 不管在哪里输入，也会问主机（`studio.fork`）。主机手上有每一部分的副本，所以复制的是整个团队，新对话放在主机这台电脑上。全部都在主机上的对话，就地复制。

任何节点上的插件想知道它记着的某个对话后来怎样了（比如用户把它删了），也由主机告诉它（`studio.sessions`），因为列表在主机那里。

- 某个变更需要的节点离线时，什么都不会改，回答里会说它从什么时候起离线；之后也不会补做。`group_send` 的消息会排队等着。
- 移除一只生物时，如果它某个帮手所在的节点离线，那个帮手会在节点回来后归到上一层的创建者名下。主机把这件事记在自己的记录目录里，所以期间重启也没关系。但如果这样重启之后、节点回来之前，上一层的创建者也被移除了，那个帮手可能就没有创建者了。
- 你自己删除频道时，在线的节点马上删掉。离线的节点回来后再删，除非那时团队里已经有同名的新频道。主机的记录目录里会记一笔等它回来，主机重启后也还在。
- 没有主机时，生物仍然能改团队里在自己节点上的那部分。
- 图在某个节点上的部分断开了，但别处的生物仍然把几块连着时，它们还是同一张图。
- Drive 留在被指派的生物所在的节点上。用户在另一个节点上继续这个对话时，Drive 会跟着过去。

## 对话记录：靠同步事件做镜像

### 唯一的权威写入端 + 读侧镜像

每个运行中的生物，在托管它的 worker 上都正好有一个**权威的** `SessionStore`（KohakuVault 管理的 SQLite 文件）。每个记录文件只有一个写入者。生物产生的事件全部先落到这个文件里。

worker 挂上存储的同时，还会装一个 **`SessionEventTee`**（`session/sync/send.py`）。这个 tee 做这些事：

1. 同步给存储的 `meta` 拍快照，作为第一条网络消息排进队列。
2. 订阅存储的 append 回调。
3. 把每个事件作为一条 APP 消息发给主机，命名空间是 `terrarium.session.sync`（快照的 type 是 `meta`，每次 append 是 `event`）。
4. 每次图检查点之后，发送变过的 `meta` 键，这样后来加入的成员和频道在继续对话时也能回来。给某只生物选定的东西（模型、插件、工具及其选项、提示词改动、当前显示的分支）一保存就发送。
5. 发送每一条频道消息（type `channel`），编号和它在 worker 文件里的编号一致。发之前先问镜像已经有什么。
6. 发送生物和插件保存的状态（type `state` 和 `state_piece`）：定时器和其他触发器、置顶消息、已知文件、计数、scratchpad、等着轮到的输入、哪些生物被用户停了、外部程序的聊天记录，以及插件用 `set_state` 和 `set_session_state` 存的东西。`state` 表的每一行都发，只有 `session/store/records/state_rows.py` 里列出的除外；删掉的行在镜像里也删。趁没有记录在排队时发送：接连发生的写入合在一起发，而且只发镜像没有的行。对话结束时，要等这些也发完，这个对话才算发完，因为继续对话时要从镜像里读它们。超过 8 MiB 的值，或者不是纯数据的值，留在 worker 上，worker 的日志里会写明。模型读到的上下文也走同样的路（type `conversation` 和 `conversation_piece`，单行最多 48 MiB）。对话挪到别处继续时，发出去的系统提示词和消息和原来一样，所以供应商那边的缓存还能用上。记录文件旁边的 Drive 也这样逐行发送（type `drives` 和 `drives_piece`）。所以机器离线时照样能读 Drive，对话在哪里继续，Drive 就在哪里。镜像不会因此唤醒任何生物：只有运行这个对话的机器才会。
7. 发送已经结束的子代理的聊天记录（type `runs` 和 `run_piece`），一次一小块，而且只在没有别的东西等着发时才发。传到一半断了，会从停下的地方接着传。

主机上跑着一个 **`SessionMirrorWriter`**，接收这些消息，写进自己记录目录下的**镜像存储**（`<KT_CONFIG_DIR>/sessions/mirror/<graph_id>.kohakutr`）。镜像是一个正经的 `SessionStore`，和 worker 上的一模一样，只是按网络传来的事件流以只追加的方式写入。

Studio 的读取 API（历史、查看器、搜索、fork）都读镜像，从不读 worker。镜像是本地的 SQLite，所以翻一万个事件，不用每翻一页就跑一趟网络。

### 顺序和持久性

- tee 给每个对话单独维护一个发送用的 asyncio 队列，事件按 append 顺序送到主机。连接断了，发送端会有上限地退避重试；事件缓冲着，不会丢。队列装不下的事件，会从 worker 的文件里读出来，赶在更新的事件之前发。
- worker 上的图合并或拆分时，tee 先把新记录文件里有、镜像里没有的内容发过去，所以合并、拆分出来的每张图，镜像里都有完整历史。
- 镜像写入器先应用 meta 键（这样 `config_path` / `config_snapshot` 会早于任何事件落盘），再按到达顺序追加事件。每个键单独写：一个键写失败，不影响其他的。
- 从镜像目录之外的已保存文件继续的对话，镜像也写回那个文件。`mirror/continued.json` 记着这些文件，所以主机重启后依然如此。
- 启动失败、worker 删掉新建的记录文件时，会请主机把镜像也删掉。
- 对话结束时，tee 还会把排队的内容发完。worker 关闭时最多为此等三秒，剩下的下次启动再发：worker 记录目录里的 `mirrored-<worker>.json` 列出要核对的对话，主机回答镜像里已经有什么。已经删掉的镜像不会去动。
- 早先没带频道消息的镜像，会补一次：能发频道消息的 worker 启动时，检查自己的记录目录和以前继续对话留下的文件，做完后写一个 `.kt-channels-<worker>`。
- 保存好的完整聊天记录只在 worker 的文件里有。历史列表和概览是靠重放事件得出的。
- 如果那时这个对话已经归了另一台机器，主机会改为指定一个“部分”（part）。worker 用这个 id 把整个文件发到 `mirror/parts/`，任何列表都不显示它。主机把最后一条共同记录之后的行作为分支追加到对话里（对话在哪里运行就追加到哪里，没在运行就写进它的文件），然后删掉这个部分。持有这个对话的机器离线时，主机一直等，重启后也照样等。
- 合并吞掉一个对话时，它的镜像会关闭，继续对话时指向合并后那个对话的镜像，和单机一样。
- 删除对话时，主机删掉它的镜像，并让 worker 删掉自己的文件；产物只有在用户选了才删。worker 离线时，主机记录目录里记一笔，重启后也还在，等 worker 重新加入时执行，而且赶在主机问它在运行什么之前。在那之前，主机不收这个对话的事件。
- 主机的镜像文件只是尽力而为。继续对话时，永远以 worker 本地的文件为准。

### 为什么这样设计

按事件做镜像，而不是定期拍快照，有两个原因：

1. **实时读取。** 事件一到，Studio 的历史查看器就能显示；不用轮询，也不会出现“过几秒才一致”的意外。
2. **扛得住断线。** worker 聊到一半离线，主机手上仍有离线前的全部事件（Studio 照常响应历史查询）。worker 重连后，tee 先问镜像有什么，从 worker 的文件里补齐缺的部分，再从下一个事件接着发。

代价是一个对话存在两个地方。我们始终认 worker 的文件为准；镜像是为了读起来方便，也是继续对话时推*回* worker 的那份磁盘映像（见下文）。

### 为什么不把记录分片

每只生物、每张图就一个文件。我们考虑过把每个事件扇出到多个镜像，没采用，因为：

- KohakuVault 的 SQLite 追加本来就快（每个事件约 50 µs）。
- 单个文件让 fork、搜索、查看器的代码路径更简单。
- 镜像是忠实的副本，直接 `cp` 走，就能在任何节点上继续。

## 继续对话：把磁盘映像推回去

继续对话跑的还是原来那个 `engine.adopt_session(path)`，只是在多节点模式下，路径在主机上，引擎在 worker 上。中间这段由主机接起来：

1. 用户打开**历史**页，把**在哪台机器继续**选成 worker-1，在要接着做的对话上点**继续**。前端发送 `POST /api/sessions/{sid}/resume {"on_node": "worker-1"}`。
2. 路由打开镜像文件，把内存里还没落盘的写入做一次检查点（`mirror.checkpoint(sid)` 刷新 SQLite WAL），读出原始字节，以 `config://resume/` 为 scope 流式传给 worker-1 的 `terrarium.files` 适配器。
3. 字节落到 worker 磁盘上之后，路由调用 worker-1 的 `terrarium.session.resume` 适配器，传入刚推过去的文件的绝对路径。
4. worker 的适配器调用 `engine.adopt_session(local_path)`：读 meta，按单生物（`_resume_agent_into_engine`）或多生物（`_resume_terrarium_into_engine`）分别重建，挂上存储，启动接管过来的每只生物。
5. worker 的 `WorkerSessionAttacher` 装一个新的 `SessionEventTee`。此后这些生物产生的事件照样流回主机镜像，和它们一开始就在那里创建没有区别。

### 为什么 meta 里要存配置快照

配方里定义的生物，worker 可以直接 `Agent.from_path(...)`，因为配方文件夹就在它的文件系统上。但内联创建的生物（SDK 的用法，以及用户用 `--home-dir` 把 worker 磁盘隔开时的配方）在这台机器上往往没有文件夹可加载。为了让它们在任何节点上都能继续，worker 的 `_ensure_store_meta`（`src/kohakuterrarium/machines/answers/_worker_session.py`）用 `pack_agent_config` 抓下完整的 `AgentConfig`，存到 `meta["config_snapshot"]`。对话的图清单也给每只生物存同样的内容，继续时照着它重建。两处里原来放密钥的地方只留标记（见[记录里的密钥和密码](../guides/sessions.md#记录里的密钥和密码)）：换一台机器，需要有配置文件，或者它自己有一份密钥。只有没有清单的对话，才在文件夹存在时用 `config_path`，否则用快照（`session/resume/resume.py::_rebuild_agent`）。

### 继续单只生物

一台 worker 上的一只生物：

```
host: read mirror bytes
host: terrarium.files.write_stream → worker (config://resume/<sid>.kohakutr)
host: terrarium.session.resume(path) → worker
worker: engine.adopt_session(path)
        → resume_into_engine → _resume_agent_into_engine
        → resume_agent_async (reads meta, rebuilds Agent, injects saved
          conversation + memory + triggers, attaches store)
        → add_creature(rebuilt_creature)
        → attach_session(graph_id, store)
worker: WorkerSessionAttacher.attach(creature_id)
        → installs SessionEventTee for future events
host: register session in _meta; respond with the synthesized Session handle
```

### 继续多生物团队

跨多台 worker 的集群（每台 worker 托管连通分量的一部分），用户要传一个 `members` 列表：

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

路由会：

1. 先确认点名的每台 worker 都连着（免得推成功一部分、另一部分失败，留下只继续了一半的集群）。
2. 对每个成员，用它的 `(sid, on_node)` 跑一遍单生物的继续流程。
3. 所有成员都起来后，对集群 meta 里记下的每条跨节点连接**重新调用 `service.connect`**，把 `_cluster_links` 填回来，频道发言的扇出方式就和关闭前一样。
4. 返回合并后的 `Session` handle，带 `cluster_members`。

集群成员列表在 `stop_session` 时写进每个成员的镜像 meta，所以从任何一个成员的保存文件都能自动找出整个集群（省略 `members` 时路由就这么做）。

最后一只生物被移除的对话不再是成员：它的文件在 worker 上和镜像里都写入 `removed_at`，并保留原有的 `cluster_members`。对话索引把它列在它指名的团队下，继续时不会启动它；这个对话再有生物时，这个键就清掉。没有这个键的文件，如果最后一条团队变更记的是移除最后一只生物，索引第一次查看时会补上。

`tests/e2e/machines/test_journey.py` 把这条路径从头到尾跑一遍。

### 运行时改拓扑

套用配方之后，用户或特权工具添加、移除的东西，每次改动后都会连同整张图写进对话的图清单，继续时照它重建。见[实时图清单](impl-notes/graph-and-sessions.md)。

### 各种情况下怎么继续

| 情况 | 怎么做 |
|------|--------|
| 一台 worker 上的一只生物 | 走上面的流程 |
| 一个节点上的配方，生物数量不限 | 那个节点用 `_resume_terrarium_into_engine` 重建自己的图 |
| 分布在几台 worker 上的团队 | 每台 worker 重建自己的图，主机把它们连起来 |
| 团队里有一台机器离线 | 其他成员先继续，那台机器回来后，它的生物再加入 |
| 请求里点名的 worker 离线 | 返回 404，带上这台 worker 的名字；让它重新连上，或换一台 |

配方文件没有给单只生物指定节点的字段：它整份跑在你选的节点上。跨几个节点的团队，用 `add_creature(on_node=…)` 加 `service.connect` 组起来，或者在页面上做。

## 节点离线时

worker 断线后继续运行它的生物，并自己重新加入。在那之前，主机记着它上面跑着什么。用户看到什么见[指南](../guides/laboratory.md#worker-离线时)；这里讲节点在做什么：

- 它的生物、生物 ID 和对话仍归它。别的 worker 报出同名的会被忽略，新生物拿别的 ID。
- 跨到它的团队，它一回来就重新合为一个团队。如果它的进程重启过，或主机也重启过，主机会在那边继续恢复运行中团队缺的部分。
- 离线期间记录的内容会补传到主机的镜像。
- `group_status` 仍列出它的生物，状态是最后一次知道的，并附上离线时间。其他 group 工具凡是需要连到它的改动都不执行，并说明原因；下一条是例外。
- 它的生物和频道可以被移除，生物可以被停止，你和其他生物都能做；生物还能暂停和强制结束它们。对团队来说立即生效；worker 回来后才真正执行，主机重启过也一样。其间你把某只生物设为特权生物的话，之前由别的生物发起的操作就不对它执行；在那之后又继续过对话的生物不会被停止。启动可以撤销还在等那台机器的停止，继续可以撤销暂停；否则启动和继续都需要机器在线。
- 可以整个停止或结束它的对话。对话在其他机器上的部分立即停止，在这台机器上的部分等它回来才停，主机重启过也一样。在那之前，对话显示“回来后就会停止”或“回来后就会结束”；点**继续运行**、启动其中一只生物，或在另一台机器上继续它，都会撤销。
- 团队缺了它照常运行时，它的生物在团队和关系图里仍以灰色显示，标着从何时起离线，以及有什么在等它们。停止、启动、移除和其他生物一样可用。关系图不显示它们的输出接给了谁。
- 这个团队保持原来的 ID、名字和列表位置，哪怕离线的正是它第一部分所在的机器。团队的聊天、频道和关系图显示剩下的部分，照样可以改名、停止。`GET /api/lab/status` 的 `going_on` 给出这类团队的 ID。这期间改的名字、笔记，以及你在频道里标为决定的内容，等机器回来再传过去。
- 团队的频道照常工作，即使团队是在离线那台机器上建起来的：其他成员继续在里面收听和发言，你也能新增、修改、移除频道。
- 你拆开的生物，在它们的机器或主机回来后仍然是拆开的。
- 这类生物的聊天，在浏览器和 ktui 里显示主机镜像里已有的内容，并标出内容截至什么时间。镜像里没有的，等 worker 回来后显示。
- 它的[珍珠](../guides/canvas.md)和对话的记忆也能从镜像读，刷新页面后一样。你改过的文字先存在浏览器里，worker 回来后保存。记忆要等它回来才能改；Drive、插件和留给以后对话的记忆只在 worker 上。
- 子代理的聊天记录也能从镜像读。它在子代理结束后发一次，排在所有其他内容之后，线路慢时可能要等一阵；还没传到的，等 worker 回来后显示。KohakuTerrarium 版本较旧的 worker 不发。
- 发给它上面生物的频道消息、`group_send` 消息和交接过来的输出，在发送方的机器上排队，等它回来后按顺序送达，每条只送一次。要等多久就等多久，而且落在磁盘上，发送方机器重启也不丢；这种情况下，直接消息和交接的输出在发送方的对话继续后接着投递。生物刚重启、其他机器还没重新开始收听时在频道里说的话，也这样排队。接收方被移除或不再收听时，会告诉发送方。`group_status` 让生物看到自己有几条消息在排队、发给谁。
- 保存的对话列表里，在那台机器上跑过的会标“机器离线”。worker 回来后它们重新运行，它的进程这期间重启过也一样。每个对话跑起来之前，页面显示正在继续，`GET /api/lab/status` 的 `returning` 里列着它。一轮被打断的生物，会带着已经回答出的部分等你点**继续**。如果主机也重启过，这类生物会和主机上的生物一样自己接着做；但 worker 是崩溃或断电的话，仍然要等你点**继续**。你之前停掉的生物保持停止。`kt serve start --no-resume` 同时关掉这两种自动行为。
- 没能恢复的对话会说明原因：首页和历史里；团队里的生物在关系图和聊天里也有（“没能恢复”）。可能自行好转的故障（比如连接断开、文件还开着），会在 5 秒、15 秒、1 分钟、3 分钟、10 分钟后各重试一次，页面写着下次时间。文件夹不见了、文件损坏，或者每次都失败的，等你处理。`重试` 立刻恢复它；被打断的一轮像上面说的那样自己接着做或等你点**继续**。`忽略` 保持原样，之后仍可以从历史里继续。这期间你发给这类生物的消息会一直等着它。

worker 也可能卡死，或者网络不通但连接没有断开。大约一个半心跳周期（7.5 秒）没有任何动静后，读取它上面的生物会以 "machine 'worker-1' does not answer" 结束。worker 发来的任何数据都算有动静，所以慢线路上传很大的响应时会继续等。

只是响应慢的 worker 不会拖住别人。列表、关系图、频道和团队聊天立即打开，显示它上次说的内容，新的内容等它的响应到了再补上。它 20 秒没有任何回应时，名字旁显示“上次得知的状态”。只有必须靠它完成的操作才会等它。

你发给卡死或离线 worker 上的生物或频道的消息不会丢。会有提示说消息在等；worker 恢复响应或回来后，消息按顺序送达一次，即使你已经关了页面。worker 离线时，聊天里它的生物显示“离线”，你的消息停在输入框上方，可以撤回。在大家发现 worker 离线之前你给某个提问的回答，同样排队等着，并且排在你之后写的内容前面生效。还没回答的提问可以立刻回答，浏览器和终端都行：主机替你保存回答，提问上写着回答正在等待，worker 回来前你可以撤回。这类提问也仍然留在**等你决定**以及所有计数和通知里，并标出离线机器的名字。如果对话换到另一台 worker 上继续，消息会送到那边。消息在主机上一直等，主机重启也在，聊天里显示从什么时候开始等。发出时使用你账号当时的权限；删除对话时消息一起删除。worker 上的 KohakuTerrarium 较旧时，卡死时还没送到的内容会丢失。

你不必等它：直接在另一台已连接的 worker 上继续这个对话。从那时起，对话归那台 worker（或主机）。原来那台回来后会停掉自己的副本，并在日志里记下。它独自做过的事会变成同一个对话里的一个分支，即使它的进程中途结束过、对话到那时已经停止，也一样：

- 如果 worker 当时正答到一半，你的提问下面有一行提示（`bay 正在回答这条消息时离线了。`），直到有了回答或说了别的内容。不想等它，就用浏览器里的**在这里重新回答**，或终端里的 `/regen`。
- 如果对话在别处继续过，显示的仍是那条分支。两边分开的位置有一行说明发生了什么（`bay 离线期间自己继续运行过（14:02 至 14:40）：6 条消息。`），并可以跳到另一条分支再跳回来：浏览器里是**显示**和**返回**，终端里用那行给出的 `/branch` 命令。
- 在主机的终端里，`kt resume` 也会列出各台 worker 上的对话和所在机器，并在对应 worker 上继续。worker 离线时会说明。`kt resume NAME --here` 则在主机上继续它，并用一行说明它原来跑在哪台 worker 上。
- 如果之后没人说过话，对话就直接接着 worker 做过的内容往下走，前面同样有那一行。
- 每次离线各有自己的一行和分支，每只生物各算各的。只承载团队一部分的 worker，只带回自己那几只生物的对话。
- 图片和珍珠一起带回来，子代理的聊天记录稍后也到。生物改过的文件留在那台 worker 的目录里，分支末尾会有一条说明告诉生物这件事。那段时间它的 Drive 和记忆留在那台 worker 的记录文件里。

如果这期间对话被合并到别的对话，或者拆开了，就没有唯一一段对话可以挂分支了。这时它会单独成为一个以 worker 命名的已保存对话（`会议记录 (worker-1)`）；KohakuTerrarium 较旧的 worker 也是这样处理。你删掉的对话，什么都不保留。

主机重启影响很小。它在自己的记录目录里记着哪些对话跑在哪台机器上、每台机器最后在线是什么时候，所以当时离线的 worker 显示和之前一样：生物还在各自团队里，离线起始时间不变。主机如果是异常退出，这个时间最多早五分钟。每台 worker 连上后，主机会问它在跑哪些对话、这些对话和其他机器共享哪些频道。主机自己的对话在继续时重新并入团队。保存的记录仍写着它属于哪台 worker，所以两份同时在运行时，另一份会停下，它独自做过的事同样变成分支。

## 身份凭据：本地优先

LLM 凭据按进程算，不按集群算。默认**本地优先**：

1. worker 的 `IdentityCache.sync_api_key(provider)` 先读它自己的 `<KT_CONFIG_DIR>/api_keys.yaml` 和供应商的环境变量。
2. 本地找不到才通过 `studio.identity` 问主机。主机只在那台 worker 上启动生物、套用配方或切换模型时，才把那个模型的登录借给它。
3. Codex 的 OAuth Token（`<KT_CONFIG_DIR>/codex-auth.json`）也一样：先本地，后主机。主机只借出 access token，refresh token 自己留着，所以只有主机能给这个登录续期。

`--home-dir` 参数（`kt serve`、`kt lab-client`）设置的就是 `KT_CONFIG_DIR`，所以每台 worker 都可以在磁盘上有一套独立的凭据。

在 设置 → **供应商** 里，用**管理哪台机器**：选要改哪个节点的凭据。选中某台 worker 后保存密钥，写操作经 Lab APP 发给那台 worker 的 `StudioIdentityAdapter`，存进它的本地文件。Codex 登录也一样：选中 worker 时点 Codex 的**登录**，OAuth 流程*在那台 worker 上*跑，浏览器在 worker 机器上打开，拿到的 Token 存在 worker 的磁盘上。

## 按节点生效的设置

有些运行时配置跟着**执行节点**走，而不是整个集群一份。目前的例子是 [Drive 运行时](./multi-agent/drive.md)，规则和身份凭据一样：“在运行它的节点上解析”。

每台 worker 在自己的 `KT_CONFIG_DIR` 下有自己的 `drive-settings.yaml`。worker 启动时用*它本地的* Studio 设置解析器构建自己的 `Terrarium`；主机的设置只管主机上的生物。读写一项设置时要带上**目标节点**：

```text
user -> host Studio / API Settings (target node selected)
     -> Laboratory studio.settings request
     -> worker-side settings adapter reads/writes that worker's config home
```

扩展包是按节点安装的，所以*可用*的注册项每个节点不一样：设置界面必须去拉目标 worker 的目录，不能想当然用主机的。应用一项改动时，请求路由到那台 worker，worker 要么重新配置正在运行的生态瓶，要么返回 `restart_required`。主机从不直接改 worker 的文件，也不会假装主机上装的注册代码在远端也有。

Lab 设计里的两条不变量在这里照样成立：

- **`DriveRuntimeSpec` 只在进程内。** 它持有活的注册项实例，所以绝不走网络。Laboratory 传的是可序列化的注册项**名称 + 选项 + 运行时配置**，由 worker 解析成它自己的 spec，和身份凭据本地优先是一个套路。
- **`TerrariumService` 仍是唯一的运行时控制入口。** Drive 记录的操作和 `chat`、`connect` 一样，路由到这张图所在的 worker；主机上的镜像事件副本是只读的，绝不能当作 Drive 的权威数据来写。

## 文件、部署和沙箱

- **`terrarium.files`**：经 Lab APP 做的、限定范围的文件读写。五种 scope：`workspace://<creature>`、`memory://<creature>`、`package://<name>`、`recipe://<id>`、`config://`。超过 512 KB 的内容流式读写；提交是原子且幂等的（被接管的 SessionStore 正打开着的目标文件不会重写，见 `_op_write_commit`）。
- **`studio.deploy`**：`push_creature_bundle` 遍历一只生物的文件夹，给每个文件算 SHA，经 `terrarium.files` 推过去，再原子改名到 `recipe://<name>/...`。靠哈希检查，重复推送是幂等的，已经有这个配方的 worker 不会重新下载。之后改过的文件，或者另一个同名配方，会单独放进旁边的文件夹。
- **`terrarium.node`**：节点操作。Studio 按名字请求，操作在托管生物的节点上执行，本地引擎和 worker 用同一份代码：聊天、终端、读取和监视文件、子代理的聊天记录，以及插件、工具和触发器的页面。节点离线时，它上面生物的 WebSocket 以代码 1012 关闭，正在通过 HTTP 返回的聊天回答以 503 结束，它替主机开的 shell 也一并结束。
- worker 的文件系统看不到某个路径时，用路径形式的 `add_creature("./my-creature/")` 会被**拒绝**。先用 `studio.deploy` 把文件包推过去，再用 worker 那边的 `recipe://` 路径创建。

## 集群合成一个来显示

用户在控制台里打开一个对话，看到的是**一个**聊天、**一份**生物列表，哪怕集群横跨三台 worker。合并发生在两处：

- **列表**（`studio.sessions.cluster_fold`）。已保存对话列表、活动对话列表、运行时图快照，都把同一集群的成员并到主 sid 下（成员 sid 里字典序最小的那个是主 sid），某个成员的 worker 离线时也一样。前端永远不会把一个集群看成 N 个对话。
- **操作**（聊天 WebSocket、频道、记忆、团队工具）。针对某只生物的定位走 `_home` 注册表，所以就算调用方用名字指生物，`chat` 和 `inject_input` 也能找对 worker。

## 术语速查

| 术语 | 含义 |
|------|------|
| **Lab / Laboratory** | `kohakuterrarium.laboratory` 包，即网络层。 |
| **Host / 主机** | 别人加入的那台服务器。带着 Studio 和 `HostEngine`，自己也以节点 `_host` 的身份运行生物。 |
| **Worker** | 运行 `kt lab-client` 的进程。托管生物，通过 Lab 适配器暴露出来。 |
| **Node / 节点** | 主机或 worker，凡是说 Lab 协议的都算。用 `node_id` 寻址（`_host`，或客户端的 `--name`）。 |
| **Adapter / 适配器** | 实现一个或多个 APP 命名空间的类（比如 `TerrariumRuntimeAdapter` 负责 `terrarium.runtime`）。 |
| **`TerrariumService`** | Studio 调用的 Protocol。三个实现：`Local`、`Remote`、`MultiNode`。 |
| **Cluster / 集群** | 一组跨节点连起来的图，记在 `MultiNodeTerrariumService._cluster_links` 里。在用户看来是一个逻辑对话。 |
| **Mirror / 镜像** | worker 记录文件在主机上的副本，由 `SessionEventTee` → `SessionMirrorWriter` 写入。所有读取 API 都读它。 |
| **Cluster fold / 集群合并** | 对 `_cluster_links` 以及为离线 worker 保留的连接做并查集，把每个成员 sid 映射到集群的主 sid；前端凡是列出或指向集群的地方都用它。 |

## 延伸阅读

- [使用多台机器](../guides/laboratory.md)：实际怎么跑起来。
- [对话与继续](../guides/sessions.md)：持久化基础（单节点）。
- [生态瓶](./multi-agent/terrarium.md)：Lab 包在外面的那个引擎。
