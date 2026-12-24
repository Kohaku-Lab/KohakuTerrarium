---
title: Laboratory（多节点）
summary: 让 KohakuTerrarium 跨两台或更多机器运行：`kt host` + `kt lab-client`、每工作节点凭据、程序化用法、多节点生态瓶与 resume。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# Laboratory（多节点）

Laboratory 层让一个 **主机**（host）进程协调跑在远端 **工作节
点**（worker）机器上的生物。本指南是实战 how-to。设计上的来
龙去脉请见 [概念 → Laboratory](../concepts/laboratory.md)。

只是要在另一台电脑的浏览器打开这个 KT、生物仍在这里运行，请看[在外面使用](use-from-outside.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 让其他机器加入 | 设置 → **机器** → **让别的机器加入** | | 在第一台机器上 `kt serve start --mode lab-host` |
| 加入一台机器 | 设置 → **机器** → **复制命令** | | 在第二台机器上 `kt lab-client` |
| 在那台机器上启动生物 | **新会话** → **运行位置** | | |
| 给它自己的密钥 | 设置 → **供应商** → **管理位置** | | 在那台机器上以它的 `KT_CONFIG_DIR` 运行 `kt login` |
| 中断或封锁 | 设置 → **机器** → 那台机器的菜单 | | |
| 让被封锁的机器重新加入 | 设置 → **机器** → 那一行 → **解除封锁** | | |

可以让别的机器加入时，或加入过的机器不在线时，才会出现 **运行位置** 与 **管理位置**。

## 何时使用

在以下场景让别的机器加入：

- 你希望生物跑在和 UI 不同的机器上（GPU 服务器、沙箱 VM、云
  节点）。
- 你希望某台机器用**自己的**登录（例如另一份 Codex 或 ChatGPT
  订阅）。没有自己登录的工作节点会借用
  [主机的登录](#每工作节点的-provider-凭据)。
- 你希望某只生物的文件系统操作（工作区文件、子进程 shell、
  MCP 服务器）落在和 dashboard 不同的主机上。

其他情况（单用户、单机器）请继续用 `kt serve` / `kt web` /
`kt app`，它们更简单。

## 在页面上让机器加入

设置 → **机器** → **让别的机器加入** 会打开一个地址，其他电脑从那里加入这个 KT。
默认是关的，打开后立刻生效，不用重新启动，也不影响正在运行的会话。

| 选择 | KT 在哪里等待 |
|---|---|
| **在我家的网络里**（推荐） | 这台电脑在网络里的地址，由 KT 自己找到。连接[没有加密](#机器之间的加密)。 |
| **只有这台电脑** | `127.0.0.1`：给这台电脑上的另一个 KT，或你自己的代理和隧道用。 |

**更多** 里有端口（8100）、自己的地址和换新的通行码。自己的地址可以是：

- 这台电脑的 IP 地址（有好几个时）：KT 在那里等待；
- 这台电脑的名称：KT 等待的位置不变，命令里写这个名称；
- 你的代理或隧道的 `ws://`、`wss://` 地址：只写在命令里。

**加一台机器** → **复制命令** 给你一行命令，粘贴到另一台电脑的终端；地址和通行码已经在
里面。那台电脑要先装好 KT，安装用的命令在 **名称与启动…** 里。机器会用那台电脑的名称；同一个
窗口可以取别的名称、换成另一个账户，或做一行也会[在登录时启动](#登录时启动工作节点)的命令。

- **关掉时** 机器会断线，上面的生物会在那边继续，页面会先写出有几只。机器显示为不在线，
  再打开之后会自己回来。
- **KT 重新启动后** 如果原本是开的，就会再打开。
- **这台电脑的地址改变时** KT 会改开在新的地址，页面也会显示它。用旧地址加入的机器要再粘贴
  一次命令；把这台电脑的名称填成自己的地址，或在路由器设固定地址，就不必这样。
- **打不开时**（别的程序正在用那个端口，或没有网络），页面会用一句话说明，KT 也会自己再试。
- **另一台电脑一直连不上？** 这台电脑的防火墙可能挡住了端口。Windows 第一次会询问，请
  允许专用网络。
- **这台电脑上的 WSL 和 Docker** 有自己的 `127.0.0.1`，所以用这个地址的命令在那里行不通。
  Docker Desktop 可以保持 **只有这台电脑**，并把 `host.docker.internal` 填成自己的地址；
  WSL 请选 **在我家的网络里**，并让 Windows 的防火墙放行那个端口；只有在 WSL 的
  `mirrored` 网络模式下，`127.0.0.1` 才是 Windows 的那一个。
- **这台电脑上的第二个 KT**：选了 **在我家的网络里** 时，要用页面上显示的地址加入，不能用
  `127.0.0.1`。`kt client` 在 `127.0.0.1` 找不到时，会说出正确的地址。

启用用户账户时，只有管理员看得到开关，也只有管理员能改。设置 → **检查** 会列出在你网络上
开着的地址，旁边就有关掉它的按钮。

用 `--mode lab-host` 启动的 KT 会照它的旗标开着，直到不加这个旗标重新启动；这时页面没有开关。

## 从命令行启动主机

```bash
# 前台运行（推荐在配置阶段使用）
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# 守护进程（生产环境，退出终端）
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

旗标：

- `--mode lab-host`：在普通 web 栈之外，还接受工作节点连
  接。生物照常在主机上运行，除非你为它选择一个工作节点。
- `--lab-bind host:port`：工作节点连过来的 WebSocket
  endpoint。请使用工作节点能访问到的 bind 地址；生产环境请
  放在带 TLS 卸载的 nginx / Cloudflare 后面。默认是
  `127.0.0.1:8100`，只有这台电脑连得到。
- `--lab-token`：共享密钥。每个工作节点在 Hello 握手中出示
  这个；token 不匹配会被拒绝。未指定时主机会自己生成一个，保存在
  `<KT_CONFIG_DIR>/host-token`，并显示工作节点加入所用的命令。启用用户账户时，
  每个账户有自己的工作节点，见[账户的工作节点](authentication.md#第-4-层用户账户)。
- `--home-dir`：重新指定 `KT_CONFIG_DIR`。API key、OAuth
  token、LLM profile、MCP server、session 全部存在这里。省略
  时默认为 `~/.kohakuterrarium`。

Web UI 仍然在 `--host:--port`（默认 `127.0.0.1:8001`）上提供
服务，与独立模式完全一致；`--lab-bind` 是用于工作节点连接的
*第二个* 监听端口。

`kt host` 是简短的写法，给一开始就要让其他机器连到的服务器用：它留在前台，网页在
`0.0.0.0:8001`，工作节点的端口在 `0.0.0.0:8100`。`kt serve start` 的旗标，以及
`kt host` 的端口、token 和配置文件夹，也可以写在环境变量或 `host.yaml` 里，见
[不用旗标的服务器设置](../reference/cli.md#不用旗标的服务器设置)。

## 连接一个工作节点

在另一台机器上（或同一台机器的另一个 shell 里）：

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

旗标：

- `--host`：直接连主机时用 `ws://<主机>:<lab 端口>`；该端口
  本身没有 TLS。如果前面有加上 TLS 的 Cloudflare 或 nginx
  代理，就填公共的 `wss://` endpoint；Lab 协议可以原样穿越
  支持 WebSocket 的代理。
- `--token`：必须与主机的 `--lab-token` 匹配。
- `--name`：主机用来识别这个工作节点的 node id。在已连接的
  工作节点中必须唯一。不给时用那台电脑的名称。
- `--home-dir`：**每工作节点的** 配置 home。给每个工作节点
  自己的目录，避免它们的 `api_keys.yaml`、Codex OAuth token、
  session 文件相互冲突。这是从工作节点使用 Codex 的唯一可靠
  方式。
- `--session-dir`：可选覆盖；默认为 `<home-dir>/sessions`。
- `--heartbeat-interval`：两次心跳之间的秒数，默认 5。
- `--log-level`：工作节点写进日志的级别，默认 `INFO`。

`kt client` 是同一个命令。地址、token、名称和其他设置也可以来自环境变量或 `client.yaml`，见
[不用旗标的服务器设置](../reference/cli.md#不用旗标的服务器设置)。

工作节点连上后，会出现在设置 → **机器**，以及每一个**运行位置**列表里。

第一次连接就被拒绝的工作节点会带着原因停止。连上过的工作节点
在每次断线后都会一直重试，间隔最多十秒，主机拒绝它时也一样：token 改变后它
会记录拒绝原因，等自己的 token 再次被接受就立刻重新加入。要换
token，请重启它。

主机和工作节点可以运行不同版本的 KohakuTerrarium。只看 laboratory
版本，它是一个单独的编号：工作节点的可以和主机相同或更低。更高的会
被拒绝，并显示 "the host is older than this machine: update
KohakuTerrarium on the host"。所以更新时先更新主机。因此不能加入的机器，
会列在主机的设置 → **机器**里。`GET
/api/lab/status` 会给出主机和每个已连接工作节点的 `lab_version` 与
`kt_version`。

还在运行 KohakuTerrarium 2 的工作节点可以连接，它的会话也能阅读，
但要等那台机器更新 KohakuTerrarium 之后，上面的 creature 才会回应。

## 登录时启动工作节点

在 Windows、macOS 和 Linux 上，工作节点可以在你每次登录那台电脑时自己连回来。没有打开
之前它是关着的。打开的方式有三种：

- 设置 → **机器**：每台已连接的机器有一个开关。
- 设置 → **机器** → **加一台机器** → **名称与启动…**：勾选**每次登录那台电脑时，自己连回来**，
  复制到的命令就会这样做。
- 在工作节点的电脑上：

```bash
kt service install --client --name gpu1 --host-url ws://192.168.1.10:8100 --host-token <token>
kt service status --client
kt service uninstall --client --name gpu1
```

`install` 会立刻在后台启动工作节点。`uninstall` 会结束它，并保留它的文件夹。设置
里的开关只改变下次登录时的行为，运行中的工作节点会继续。

- 需要登录：电脑重启后，在你登录之前工作节点不会在线；你注销时它也会结束。不需要
  管理员权限。
- 在 Linux 上也可以不必登录：`sudo loginctl enable-linger <用户>` 会让它在注销后
  （包括 ssh）继续运行，并随电脑启动。`install` 会打印这条命令。
- 地址、token 和名称保存在工作节点文件夹的 `client.yaml`。系统的启动项和运行中
  工作节点的命令行里都没有 token。在 macOS 和 Linux 上只有你能读这个文件；在 Windows 上它的访问权限和所在
  文件夹相同。
- 文件夹是 `~/.kohakuterrarium`；同一台电脑的另一个工作节点用
  `~/.kohakuterrarium-workers/<名称>`。加上 `--home-dir` 时，是那个文件夹下面以
  工作节点名称命名的文件夹。
- 输出写到文件夹里的 `at-login/worker.log`。失败或被主机拒绝时，5 秒后重新启动，
  之后每次等待加倍，最长 10 分钟。
- 更新 KohakuTerrarium 之后会启动新版本。当初安装用的 Python 不见时，`status` 和
  设置页会说出来；重新安装一次即可。
- 轮换配对 token 时，已连接且会在登录时启动的工作节点会拿到新的。其他的请用新
  token 再运行一次 `install`。你自己指定给主机的 token 在主机重启后会再次生效，
  所以轮换出来的不会传给它们。

Windows 把启动项保存在你用户的 `Run` 注册表项，也可以在“启动应用”列表里关掉它，
那里的名称是 **KohakuTerrarium worker**（用 pip 直接装进 Python、没有用虚拟环境时是 **pythonw**）；
macOS 保存在 `~/Library/LaunchAgents`。在 macOS 的“登录项”里关掉也有效，但
`status` 和设置页仍会显示为开启。Linux 把它保存为你用户的 systemd unit，放在
`~/.config/systemd/user`；`systemctl --user disable` 可以关掉它。这需要你自己登录
（在屏幕前或通过 ssh，不能用 `su`），容器里没有这个功能。

在 Linux 上，同一条命令加上 `sudo` 则会安装[整台电脑的 unit](deployment-systemd.md)。
它随电脑启动，并在 `/var/lib` 下有自己的文件夹。

## 机器之间的加密

主机的端口本身没有加密。两台电脑之间用 `ws://` 时，中间网络上的其他
人可以读到传输的内容：token、对话，以及主机借出的模型登录信息。这样
的连接照常可用；主机和工作节点会在日志里写一条警告，设置页会把这台
机器列在开放的项目中，`GET /api/lab/status` 里它的那一行是
`private: false`。

在同一台电脑上、在 VPN 里或通过 SSH 隧道时没有影响。其他情况请按
[反向代理部署](deployment-reverse-proxy.md) 在主机前面加上 TLS，并让
工作节点使用 `wss://` 地址。对 KohakuTerrarium 来说 VPN 和其他网络没有
区别，所以警告仍会出现。

## 每工作节点的 provider 凭据

设置 → **供应商** 有一个**管理位置**菜单，用来选
择正在编辑哪个节点的凭据存储。

- **Host**：key + Codex token 落在主机（lab-host 进程的
  `--home-dir`）。
- **某个工作节点名**：key + Codex login 通过 Lab APP 路由
  到该工作节点；工作节点写到自己的 `--home-dir`。登录
  [Codex](#在工作节点上使用-codex) 时，页面会显示工作节点的网址和代码。

本地优先的查找意味着 `worker-gpu-1` 上的生物查找它的 OpenAI
key 时按这个顺序：

1. `worker-gpu-1` 的 `<--home-dir>/api_keys.yaml`
2. 工作节点上的 `OPENAI_API_KEY` 环境变量
3. 主机的 identity 存储（通过 Lab APP 的 `studio.identity` 命
   名空间），仅在 (1) 和 (2) 都 miss 时。

主机在为该工作节点启动生物、应用 recipe、resume session 或切换模型期间借出登录信息：
其中指定的模型所用的那些，包括子代理和压缩所用的模型。如果生物的配置放在工作节点上，
主机读不到，便借出工作节点所要的登录信息，最多八个。默认模型和压缩用的模型为所有生物服务：
启动过生物的工作节点都能借到它们的登录信息，之后才选的模型也一样。没有指定模型的生物使用工作节点的
默认模型，工作节点没有设置时则用主机的。

已经借出的登录信息，工作节点随时可以再次取得，因此使用自己模型的子代理几小时后也能启动。
你在主机上删除或更改的 key，在借出 30 秒以后，会在工作节点下一次使用后被替换。

Codex 登录以 access token 的形式借出，不含 refresh token；过期后工作
节点会向主机请求新的。工作节点重启后，需要再次启动生物或选择模型才会
重新借出。若要让工作节点不依赖主机，请在工作节点上登录 Codex。

工作节点只能向主机请求运行生物所需的内容，对其他工作节点只能收发频道
消息。工作节点上的生物可以请主机在另一个工作节点上启动孩子，但不能在主机本身启动。

## 在工作节点上生成生物

### 从页面

在**新会话**里，**运行位置**列出主机和已连接的工作节点，默认选主机。选中的工作节点断开时，
请再选一次才能启动。选择工作节点、选择生物、点击**启动**。**浏览…** 显示那个工作节点上的文件夹，从它的主目录开始。可选的生物会从那个工作节点重新载入：
它安装的包，以及它的本地配置位置（那个工作节点上的 `KT_CREATURES_DIRS`、`./creatures` 与
`./agents`）。这个 KT 有而那个工作节点没有的接在后面，并说明启动时会带过去什么：这个 KT 的包会以这里的
版本安装到那里，文件夹里的生物会传过去。换工作节点会清除之前的选择。载入失败时，窗口会说明原因，不显示选项。

`GET /api/configs/creatures?on_node=<worker>` 给出同一份列表；不带 `on_node` 是主机的列表。
在工作节点的列表里，`from_here` 标示来自这个 KT 的项目，`installs` 是启动时会安装的包。
页面会发送：

```http
POST /api/sessions/active/creature
{
  "config_path": "/abs/path/to/creature.yaml",
  "on_node": "worker-gpu-1"
}
```

不带 `on_node` 或写 `_host` 时，生物在主机上运行。

`config_path` 也可以是包引用，例如 `@kt-biome/creatures/general`。选中的工作节点用它自己安装的
包解析；主机不需要有同样的包或目录。只有这个 KT 才有的包会先装到工作节点，团队也一样，前提是账号可以安装包；
`POST /api/registry/bring` 带 `name` 和 `on_node` 只做这件事。资源库里的机器列表
决定显示、安装、更新和移除哪台机器的包。在工作节点本机上则用 `kt install @kt-biome`；
有自定义 home 时，`KT_CONFIG_DIR` 要和工作节点的 `--home-dir` 相同。
其他文件路径必须是工作节点上的绝对路径。生物的模型需要那台机器没有的包时，聊天会说出是哪个包，并有按钮把它装过去。

运行中的 session 里，**添加生物** 也有**运行位置**。在另一台机器上的生物会在你选的文件夹里启动，再通过
一个频道加入：session 已有的频道，或新的 `team`。

### 从 HTTP API

每个 session / 拓扑 endpoint 都接受 `on_node` 用于新生成，并
在生成后通过 home 注册表路由每生物粒度的操作。

```bash
# 在 worker-gpu-1 上生成一个 recipe 定义的生物
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### 程序化

程序化使用面有两个不同的入口；按照你要构建的东西挑一个：

#### A) 你**身处**运行中的 `kt serve start --mode lab-host` 内部

例如：自定义的 HTTP 路由、插件、或者从同一进程派生出的后台任
务。使用 FastAPI 的依赖注入来取得 active service：

```python
from fastapi import Depends, APIRouter

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()

@router.post("/my/spawn")
async def my_spawn(service: TerrariumService = Depends(get_service)):
    info = await service.add_creature(
        "/home/user/creatures/researcher",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    return {"creature_id": info.creature_id}
```

注入的 `service` 是发出请求的账户的 `MultiNodeTerrariumService`；
没有账户的服务器只有一个。每种模式下都是同一个类，没有工作节点连接时
`connected_nodes()` 为空。**你不能在 module load 时就调用
`get_service()`**：它是一个 dependency provider，需要一个请求。

#### B) 你正在**把 lab-host 嵌入**自己的 Python 程序

如果你写的是一个 daemon / Python 入口点，想直接驱动一个多节
点集群（不走 FastAPI），就像服务器那样，自己搭起主机的节点和
工作节点连接的地址：

```python
import asyncio

from kohakuterrarium.api.node import make_node
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.utils.config_dir import config_dir

TOKEN = "shared-secret"


async def main():
    # 1. 这台电脑的节点：它的引擎、你的 app 使用的 service、工作
    #    节点向它请求的内容，以及工作节点会话的副本。
    node = make_node(config_dir() / "sessions")
    service = node.service

    # 2. 工作节点连接的地址。这个函数由 token 给出它所属的主机；
    #    有账户的服务器每个账户一个节点。
    async def host_of(token: str):
        return await node.open() if token == TOKEN else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("0.0.0.0", 8100)

    # 3. 等待至少一个工作节点连上来。
    while not list(service.connected_nodes()):
        await asyncio.sleep(0.5)
    print("connected nodes:", list(service.connected_nodes()))

    # 4. 在工作节点上 spawn。不带 ``on_node`` 时生物在这里运行。
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. 通过 Protocol 驱动 chat。
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

让该路径在工作节点上可解析的两种方式：

1. **共享文件系统**：主机和工作节点挂载同一个网络共享；不
   需要部署。
2. **`studio.deploy`**：通过 Lab 推送生物文件夹：

```python
from pathlib import Path
from kohakuterrarium.studio.deploy import deploy_creature_to_node

target_path = await deploy_creature_to_node(
    node.laboratory,     # 来自第 1 步的节点
    "worker-gpu-1",
    Path("/home/user/creatures/researcher"),
)
info = await service.add_creature(target_path, on_node="worker-gpu-1")
```

改动后再发送一次即可：文件会放进单独的文件夹，正在运行的生物仍用自己的那份。
请始终使用返回的路径。

对于 inline 的 `AgentConfig`（任何地方磁盘上都没有文件夹），
直接把 config 对象传过去，它会以 packed dict 的形式过 wire：

```python
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig

cfg = AgentConfig(
    name="ephemeral",
    system_prompt="You are a tiny SWE agent.",
    input=InputConfig(type="cli"),
    output=OutputConfig(type="stdout"),
    llm_profile="openai/gpt-6-luna",
)
info = await service.add_creature(cfg, on_node="worker-gpu-1")
```

## 多节点生态瓶

一个 *生态瓶*（多生物图）可以通过跨节点通道横跨多个工作节
点。Recipe 文件目前还不支持每生物的节点指定。Studio 的
**Run on** 选择器（或 `apply_recipe(..., on_node="worker-1")`）
会把整份 recipe 部署到一个已连接的工作节点，并由该节点持有
session 持久化。同一份 recipe 可以在多个工作节点上运行：一个生物 id
同一时间只在一个工作节点上使用，第二个团队会得到带编号的 id（`coder_2`）。
若要让一个生态瓶横跨多个工作节点，请用
命令式的方式搭建拓扑：

```python
# 在 worker-1 上生成 alpha、在 worker-2 上生成 bravo
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# 跨节点连接：在两边自动创建通道、接好 send + listen、通过
# broadcast 适配器交叉订阅、记录集群链接。
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

`connect` 之后，`alpha` 与 `bravo` 组成一个 **集群**。从所有
读 API（列表、history viewer、运行时图快照、聊天 WS）看，这
个集群就像一个带有两只生物的逻辑 session，即使每个工作节
点仍然各自拥有自己的引擎图 + session 文件。

## Resume

某个工作节点上的单生物（在同一个工作节点上 resume 同一个
session，或者把它搬到另一个工作节点）：

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

集群（跨多个工作节点的图）：传入完整的成员列表，让每个工作
节点重新采纳自己的那部分，然后主机重新发起 `service.connect`
来重新填充 `_cluster_links`：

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

省略 `members` 时，该路由会从已保存的 session 读取成员。团队运行期间，主机把团队记在每个
成员的文件里，所以断电也不会丢掉任何一个。`on_node` 也省略时，每个成员在自己的机器上恢复。

机器没有连接的成员不会拖住其他成员：其他成员一起恢复，响应用 `absent` 列出缺少的生物，
等它们的机器回来后会自动加入。session 已被你删除的成员会略过。把 session 带到
另一台机器上恢复时，它不带原来的团队。

已经在运行的 session，不论在主机还是工作节点上，都不会再 resume 一次：响应就是
正在运行的那个 session，带有 `"already_running": true`，`on_node` 是它所在的机器，
不论请求指定了哪台机器或哪个文件夹。团队中仍在运行的成员保持原样，其他成员会加入
它们。

> 你自己指定的机器必须已连接。如果它不在线，你会得到 `404 not a connected lab node`；
> 重新连接后重试，或者指定另一台。

实际在 wire 上发生的事（完整机制见
[概念文档](../concepts/laboratory.md)）：主机打开每个成员的
镜像文件、checkpoint 内存中的写入、把字节流式传到目标工作节
点的 `config://resume/` scope，然后调用工作节点的
`terrarium.session.resume` 适配器；工作节点重建引擎图并重新
attach session store。之后的事件像往常一样流回主机镜像。

## 文件与图片

页面只向主机请求；主机通过工作节点建立的连接，从存有文件的机器取来。工作节点不需要
开放任何端口。

- session 自己保存的图片和其他文件（`<session>.artifacts/`）会随 session 的记录一起
  复制到主机，工作节点离线时仍然看得到。还没来得及复制的会说明其机器未连接，
  机器回来后自动显示。
- 消息中以路径指定的图片，在该对话所在的机器上读取，绝不读取主机的磁盘。那台机器离线时
  会直接说明。
- session 换到另一台机器继续时，图片会在生物启动之前送达。超过 8 MB 的文件在启动后
  接着送。
- 频道消息中的图片会一起送到其他机器上的生物，超过 2 MB 时会缩小。
- 其他文件留在原处，直到你打开或下载。下载没有大小限制，视频可以跳转；只要文件没有改变，
  中断的下载可以接着下。
- 文件分成小块传送，线路慢时同时在途的更少，聊天文字因此不会停下。连接中断时，传送以错误
  结束；没有传完的上传不会留下文件。
- 使用账号时，账号的文件夹限制在每台机器上都有效。

## 工作节点离线时

断线的工作节点会继续运行它的生物，并自己重新加入。在那之前，主机
记得它在运行什么：

- 它的生物、生物的 id 和 session 仍然属于它。其他工作节点报出同样
  的名字会被忽略，新的生物会拿到别的 id。
- 跨到它的团队，在它回来后立刻又是一个团队。如果它的进程重新启动过，
  或者主机也重启过，主机会在那里恢复正在运行的团队所缺少的成员。
- 期间记录的内容会补送到主机的镜像。
- `group_status` 仍然列出它的生物：按最后已知的状态，并附上它离线的时间。其他组工具
  不会做需要它的变更，并会说明原因；下一点除外。
- 你或其他生物可以移除它的生物和频道，也可以停止它的生物；其他生物还可以暂停或强制停止
  它们。对团队来说立即生效；工作节点回来后才真正执行，主机重启过也一样。如果是其他生物
  要求的，而你在这期间把那只生物设为特权，就不会动它；会话在这之后重新恢复过的生物也
  不会被停止。还在等那台机器的停止，可以用启动取消；暂停则用继续取消。除此之外，
  启动和继续都需要那台机器在线。
- 也可以停止或结束它的整个会话。会话在其他机器上的部分立即停止，在这台机器上的
  部分等它回来后才停止，主机重启过也一样。在那之前，会话会标出「回来后就会停止」
  或「回来后就会结束」；点「继续运行」、启动其中一只生物，或在另一台机器上恢复它，都可以取消。
- 团队的其他部分继续运行时，它的生物仍会以灰色留在团队和关系图里，标出从何时起不在线，
  以及它回来后会做什么。停止、启动和移除都和其他生物一样。关系图不会显示它们的输出接到哪里。
- 在浏览器和 ktui 里，这种生物的对话显示主机镜像里已有的内容，并标出内容截至什么时间。
  镜像里没有的，等工作节点回来后就会显示。
- 它的[珍珠](canvas.md)和这个会话的记忆笔记也能从镜像读取，重新加载页面后也一样。你修改的文字会留在
  浏览器里，等工作节点回来后保存。笔记要等它回来才能修改；drive、插件，以及留给之后
  会话的笔记，都只在工作节点上。
- 子代理的对话也能从镜像读取。子代理结束后，它的对话会发送一次，排在其他所有内容之后，所以线路慢时
  可能要等一会儿；还没送到的，等工作节点回来后就会显示。KohakuTerrarium 版本较旧的工作节点不会发送。
- 发给它的生物的频道消息、`group_send` 消息和接线输出会在发送方的机器上等待，
  等它回来后按顺序送达，每条只送一次。等待没有时间限制，
  消息保存在磁盘上，发送方的机器重启也不会丢失；重启之后，直接消息和接线输出在
  发送方的 session 恢复后继续送出。生物在重启后立刻在频道里说的话，如果其他机器还没
  重新开始监听，也会同样等待。如果接收方已被移除或不再监听，会告诉发送方。
  `group_status` 会让生物看到它有几条消息在等待、发给谁。
- 已保存的 session 列表把在那里运行的标为 `机器不在线`。工作节点回来后
  会恢复为运行中，它的进程在这期间重新启动过也一样。每个 session 运行之前，页面会写正在恢复，
  `GET /api/lab/status` 的 `returning` 也会列出它。回合因此被中断的生物会留着已回答的内容，
  等你按**继续**。
  如果主机当时也停了（例如停电），这样的生物会和主机上的一样自己接着做。
  你先前停止的生物仍是停止的。`kt serve start --no-resume` 会同时关闭这两者。
- 没能恢复的 session 会说明原因：在首页和历史中，团队里的生物还会显示在图和它的聊天里
  （`没能恢复`）。如果是可能会过去的问题，例如连接断开或文件仍被占用，会在 5 秒、15 秒、
  1 分钟、3 分钟和 10 分钟后各再试一次，页面会写出下次的时间。文件夹不见了、文件损坏，
  或每次都失败的，则等你处理。`重试` 会立刻恢复，被中断的回合也会接着做；`忽略` 则保持原样，
  之后仍可以从历史恢复。这段时间写给这个生物的消息会等着它。

工作节点也可能卡住，或者网络没有断开却没有任何回应。大约一个半心跳
（7.5 秒）没有动静之后，读取它的生物会以 "machine 'worker-1' does not
answer" 结束。工作节点发来的任何内容都算动静，所以慢速线路上的大量回应
会继续等待。

你发给卡住或离线的工作节点上的生物或频道的消息不会丢失。会有一条提示说明
消息正在等待；等工作节点恢复回应或重新加入后，消息会按顺序送达，而且只送一次，
就算你已经关掉页面也一样。工作节点离线时，聊天页面把它的生物标为 `不在线`，
你的消息显示在输入框上方，可以取回。如果 session 改在另一个工作节点上继续，
消息会送到那里。消息会在主机上一直等待，主机重启也不会丢失，聊天页面会显示从何时开始等待。
消息发出时使用你的账号当时拥有的权限；删除 session 时，等待中的消息也会一并删除。
如果工作节点的 KohakuTerrarium 版本较旧，卡住时还没送达的内容会丢失。

你不必等它：把它的 session 在另一个已连接的工作节点上 resume 即可。
从那时起，这个 session 就属于那个工作节点（或主机）。原来的工作节点回来后会停下自己的那一份，
并写进自己的日志。它独自做的事会成为同一个对话里的一个分支；即使它的进程中途结束过，或者
这个 session 那时已经停止，也是一样：

- 如果工作节点正在回答时离线了，你的问题下面会有一行说明（`bay 正在回答这条消息时离线了。`），
  直到有了答案或又说了别的话为止。不想等它，可以用浏览器里的**在这里重新回答**，或终端里的 `/regen`。
- 如果对话已经在别处继续，显示的仍然是那一边。两边分开的地方会有一行说明发生了什么
  （`bay 离线时自己继续了对话（14:02 – 14:40）：6 条消息。`），并可以切换到另一个分支再回来：
  浏览器里是**显示**和**返回**，终端里是那一行写出的 `/branch` 命令。
- 在主机的终端里，`kt resume` 也会列出工作节点上的会话和它的机器，并在那个工作节点上恢复。
  工作节点离线时会说明。`kt resume 名称 --here` 则改在主机上继续，并有一行说明它原本在哪个
  工作节点上运行。
- 如果之后没有人说过话，对话就直接接着工作节点做的内容继续，前面有同样的一行。
- 每次离线都有自己的一行和分支，每个生物也各有自己的。只运行团队一部分的工作节点，只带回它
  自己那些生物的对话。
- 图片和珍珠会一起带回来，子代理的对话稍后也会跟上。生物改过的文件留在那个工作节点的目录里，分支末尾有一条说明告诉生物
  这件事。它的 drive 和记忆在这期间的变化留在那个工作节点的文件里。

如果 session 在这期间与别的合并或分开了，就没有一个可以加上分支的对话。这时它会成为一个以工作节点
命名的已保存 session（`会议记录 (worker-1)`）；KohakuTerrarium 版本较旧的工作节点也是如此。
已经删除的 session 不会留下任何内容。

主机重启后，看到的几乎一样。主机在自己的 session 目录里记着哪些 session 在哪台机器上
运行，以及每台机器最后在线的时间，所以那时不在线的工作节点会照原样显示：它的生物仍在原来的
团队里，标出同一个离线时间。如果主机是突然中断的，这个时间最多会早五分钟。工作节点重新连接时，
主机会向它询问正在运行的 session，以及它们和其他机器共用的频道。主机自己的 session 在 resume 之后会重新加入团队。保存的 session 仍然写着它属于哪个工作节
点，所以有两份同时在运行时，另一份会停下，它独自做的事同样会成为一个分支。

## 常见工作流

### 把生物从你的笔记本搬走

```bash
# 你的开发机保留 dashboard、代码编辑器、终端。
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# 远端更强的机器运行真正的 Agent。
ssh gpu-box "kt lab-client --host ws://laptop.tailnet:8100 \
                           --token T --name gpu-box \
                           --home-dir ~/.kohakuterrarium-gpu"

# 在页面上：新会话、运行于、gpu-box。
```

### 在工作节点上使用 Codex

要让工作节点拥有自己的 Codex 登录，请在工作节点上登录：

1. 设置 → **供应商** → 把**管理位置**设为你的工作节点。
2. 点击 **Codex** 旁边的**登录**。会显示工作节点的网址和代码；在任何设备上
   输入代码即可。
3. 登录信息落在
   `<worker --home-dir>/codex-auth.json`。
4. 在那个工作节点上以 Codex 支持的模型生成任何生物；它会通
   过本地优先的 IdentityCache 拿到本地 token。

### 两台笔记本，共享 session

两台笔记本都连到第三台跑 `kt serve start --mode lab-host` 的机器。
任一笔记本的 dashboard 都能看到相同的 session 列表、相同的生
物，并且通过主机对工作节点 session 文件的镜像与它们交谈。
（Session 文件在托管该生物的工作节点上；镜像在主机上。）

### 分布式调试

每个工作节点有自己的文件系统、终端
和进程组。`worker-test` 上的生物可以跑 `pytest` 而不碰开发
机。主机的 PTY 面板透明地代理 stdin/stdout/stderr。

## 验证接线

```bash
# 在主机上
curl http://localhost:8001/api/lab/status          # 已连接的工作节点，以及离线的
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # 每只生物和它的机器
```

如果工作节点已连接但看不到它的生物：
请查看工作节点的 stderr：大部分启动时的适配器错误以
WARNING 级别记录在工作节点侧，不会出现在主机的 log 里。

## 故障排查

| 现象 | 可能原因 |
|------|----------|
| 生物运行在主机而不是工作节点上 | 请求没有带 `on_node`。请选择该工作节点；recipe 会完整运行在所选的机器上，不会自动拆分到多台机器。 |
| 工作节点连上后立刻断开 | Token 不匹配。Hello/Welcome 握手会在 INFO 级别记录拒绝。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 保存的文件没有记录是哪一只生物。请重新启动那只生物。 |
| `The host has no valid Codex login to lend to this machine` | 工作节点没有自己的 Codex 登录，主机的又不存在或已过期。在主机上登录（`kt login codex`），再选一次模型；或者[在工作节点上登录](#在工作节点上使用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | 工作节点自己的登录已经失效。请再[在工作节点上登录](#在工作节点上使用-codex)一次。 |
| `worker 'X' is not a connected lab node`（resume） | 工作节点已断开。通过 `kt lab-client …` 重新连接后重试。 |
| 远端生成时路径形式 `add_creature("./creature/")` 失败 | 工作节点看不到该路径。请共享文件系统，或者先 `studio.deploy.deploy_creature_to_node(...)`。 |

## 参考

- CLI：见 [`kt serve start`](../reference/cli.md) 以及
  `kt lab-client --help`。
- HTTP API：每个现有的 `/api/sessions/...` endpoint 都接受
  `on_node`（生成时是 POST body 字段，identity 路由是
  `?node=` 查询参数）。请见 [HTTP API 参考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`
  （lab-host 模式）、`RemoteTerrariumService`（每工作节点的
  handle）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（工
  作节点的 client 对象，驱动你自己内嵌的工作节点）。
- 概念：[Laboratory](../concepts/laboratory.md)：wire 格
  式、session 同步、resume 语义、identity 模型。
