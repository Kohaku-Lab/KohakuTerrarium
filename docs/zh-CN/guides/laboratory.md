---
title: 使用多台机器
summary: 一个 KT 用好几台机器：让别台机器加入、在上面运行生物、每台机器自己的登录、跨机器的生态瓶，以及机器离线时会怎样。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# 使用多台机器

Laboratory 让一台**主机**管理在其他机器（**worker**）上运行的生物。这一页说明怎么用；为什么这样设计，看[概念：Laboratory](../concepts/laboratory.md)。

只是要在另一台电脑的浏览器打开这个 KT、生物仍在这里运行，请看[在外面使用](use-from-outside.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 让其他机器加入 | 设置 → **机器** → **让别的机器加入** | `/machines` | 在第一台机器上 `kt serve start --mode lab-host` |
| 加入一台机器 | 设置 → **机器** → **复制命令** | `/machines` → **加一台机器** 会给出要在那里运行的一行 | 在第二台机器上 `kt lab-client` |
| 在那台机器上启动生物 | **新会话** → **运行位置** | | |
| 把那里的生物加进会话 | **添加到会话** → **生物** | 关系图页面 → `a` | |
| 给它自己的密钥 | 设置 → **供应商** → **管理位置** | | 在那台机器上以它的 `KT_CONFIG_DIR` 运行 `kt login` |
| 中断或封锁 | 设置 → **机器** → 那台机器的菜单 | | |
| 让被封锁的机器重新加入 | 设置 → **机器** → 那一行 → **解除封禁** | | |

有别的机器连着时，才会出现 **运行位置** 与 **管理位置**。

## 何时使用

在以下场景让别的机器加入：

- 你想让生物在另一台机器上运行，例如有 GPU 的电脑、沙盒虚拟机或云端主机。
- 你想让某台机器用**自己的**登录，例如另一份 Codex 或 ChatGPT 订阅。没有自己登录的 worker 会借用[主机的登录](#每工作节点的-provider-凭据)。
- 你想让生物在另一台机器上读写文件、运行命令、启动 MCP 服务器，而不是在放网页的这一台。

其他情况（一个人、一台电脑）用 `kt serve` 或 `kt app` 就好，简单得多。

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
- 你的反向代理或隧道的 `ws://`、`wss://` 地址：只写在命令里。

**加一台机器** → **复制命令** 给你一行命令，粘贴到另一台电脑的终端；地址和通行码已经在
里面。那台电脑要先装好 KT，安装用的命令在 **名称与启动…** 里。机器会用那台电脑的名称；同一个
窗口可以取别的名称、换成另一个账号，或做一行也会[在登录时启动](#登录时启动工作节点)的命令。

- **关掉时** 机器会断线，上面的生物会在那边继续，页面会先写出有几只。机器显示为不在线，
  再打开之后会自己回来。
- **KT 重新启动后** 如果原本是开的，就会再打开。
- **这台电脑的地址改变时** KT 会改开在新的地址，页面也会显示它。用旧地址加入的机器要再粘贴
  一次命令，页面会在它旁边说明，那边的终端也会；把这台电脑的名称填成自己的地址，或在路由器设固定地址，就不必这样。
- **打不开时**（别的程序正在用那个端口，或没有网络），页面会用一句话说明，KT 也会自己再试。
- **另一台电脑一直连不上？** 这台电脑的防火墙可能挡住了端口。Windows 第一次会询问，请
  允许专用网络。
- **这台电脑上的 WSL 和 Docker** 有自己的 `127.0.0.1`，所以用这个地址的命令在那里行不通。
  Docker Desktop 可以保持 **只有这台电脑**，并把 `host.docker.internal` 填成自己的地址；
  WSL 请选 **在我家的网络里**，并让 Windows 的防火墙放行那个端口；只有在 WSL 的
  `mirrored` 网络模式下，`127.0.0.1` 才是 Windows 的那一个。
- **这台电脑上的第二个 KT**：选了 **在我家的网络里** 时，要用页面上显示的地址加入，不能用
  `127.0.0.1`。`kt client` 在 `127.0.0.1` 找不到时，会说出正确的地址。

启用用户账号时，只有管理员看得到开关，也只有管理员能改。设置 → **安全检查** 会列出在你网络上
开着的地址，旁边就有关掉它的按钮。

用 `--mode lab-host` 启动的 KT 会照它的选项开着，直到不加这个选项重新启动；这时页面没有开关。

## 从命令行启动主机

```bash
# 留在前台（还在设置时建议这样）
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# 在后台运行，关掉终端也继续
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

选项：

- `--mode lab-host`：除了平常的网页，也接受 worker 连进来。生物照常在主机上运行，除非你为它选了一台 worker。
- `--lab-bind host:port`：worker 要连到的地址（WebSocket），必须是 worker 连得到的。放在互联网上时，请在前面加上 nginx 或 Cloudflare 处理 TLS。默认是 `127.0.0.1:8100`，只有这台电脑连得到。
- `--lab-token`：共用的令牌，worker 连进来时要出示，不对就会被拒绝。没有指定时，主机会自己生成一个，存在 `<KT_CONFIG_DIR>/host-token`，并显示 worker 加入要用的命令。启用用户账号时，每个账号有自己的 worker，见[账号的 worker](authentication.md#第-4-层用户账户)。
- `--home-dir`：换一个 `KT_CONFIG_DIR`。密钥、登录、模型设置、MCP 服务器和会话都放在里面。不写就是 `~/.kohakuterrarium`。

网页还是在 `--host:--port`（默认 `127.0.0.1:8001`），和只有一台机器时一样；`--lab-bind` 是*另外*给 worker 用的地址。

`kt host` 是简短的写法，给一开始就要让其他机器连到的服务器用：它留在前台，网页在 `0.0.0.0:8001`，worker 的端口在 `0.0.0.0:8100`。`kt serve start` 的选项，以及 `kt host` 的端口、令牌和设置文件夹，也可以写在环境变量或 `host.yaml` 里，见 [不用旗标的服务器设置](../reference/cli.md#不用旗标的服务器设置)。

## 连接一个工作节点

在另一台机器上（或同一台机器的另一个 shell 里）：

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

选项：

- `--host`：直接连到主机时写 `ws://<主机>:<lab 端口>`，这个端口本身没有加密。前面有处理 TLS 的 Cloudflare 或 nginx 时，写对外的 `wss://` 地址；只要那个反向代理支持 WebSocket 就能用。
- `--token`：和主机的 `--lab-token` 相同。
- `--name`：主机用这个名称认得它，连接中的 worker 不能重复。不写就用那台电脑的名称。
- `--home-dir`：这台 worker **自己的**设置文件夹。每台都要不同，密钥（`api_keys.yaml`）、Codex 登录和会话才不会混在一起。要在 worker 上用 Codex，一定要这样做。
- `--session-dir`：会话放在别的地方；默认是 `<home-dir>/sessions`。
- `--heartbeat-interval`：每隔几秒告诉主机自己还在，默认 5。
- `--log-level`：日志写得多详细，默认 `INFO`。

`kt client` 是同一个命令。地址、令牌、名称和其他设置也可以来自环境变量或 `client.yaml`，见
[不用旗标的服务器设置](../reference/cli.md#不用旗标的服务器设置)。

工作节点连上后，会出现在设置 → **机器**，以及每一个**运行位置**列表里。

第一次连接就被拒绝的工作节点会带着原因停止。连上过的工作节点
在每次断线后都会一直重试，间隔最多十秒，主机拒绝它时也一样：令牌改变后它
会记录拒绝原因，等自己的令牌再次被接受就立刻重新加入。要换
令牌，请重启它。

主机和工作节点可以运行不同版本的 KohakuTerrarium。只看 laboratory
版本，它是一个单独的编号：工作节点的可以和主机相同或更低。更高的会
被拒绝，并显示 "the host is older than this machine: update
KohakuTerrarium on the host"。所以更新时先更新主机。因此不能加入的机器，
会列在主机的设置 → **机器**里。`GET
/api/lab/status` 会给出主机和每个已连接工作节点的 `lab_version` 与
`kt_version`。

各台机器的时钟可以不同。主机会测量每个工作节点的时钟与自己相差多少，会话列表和下次询问未回应服务的时间，都以主机的时间为准。相差一分钟以上时，
设置 → **机器**会在那台机器旁说明，`GET /api/lab/status` 的 `clock_ahead` 给出秒数。会话内部的记录保留写入它的那台机器的时间。

还在运行 KohakuTerrarium 2 的工作节点可以连接，它的会话也能阅读，
但要等那台机器更新 KohakuTerrarium 之后，上面的生物才会回应。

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
- 地址、令牌和名称保存在工作节点文件夹的 `client.yaml`。系统的启动项和运行中
  工作节点的命令行里都没有令牌。在 macOS 和 Linux 上只有你能读这个文件；在 Windows 上它的访问权限和所在
  文件夹相同。
- 文件夹是 `~/.kohakuterrarium`；同一台电脑的另一个工作节点用
  `~/.kohakuterrarium-workers/<名称>`。加上 `--home-dir` 时，是那个文件夹下面以
  工作节点名称命名的文件夹。
- 输出写到文件夹里的 `at-login/worker.log`。失败或被主机拒绝时，5 秒后重新启动，
  之后每次等待加倍，最长 10 分钟。
- 更新 KohakuTerrarium 之后会启动新版本。当初安装用的 Python 不见时，`status` 和
  设置页会说出来；重新安装一次即可。
- 轮换配对令牌时，已连接且会在登录时启动的工作节点会拿到新的。其他的请用新
  令牌再运行一次 `install`。你自己指定给主机的令牌在主机重启后会再次生效，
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
人可以读到传输的内容：令牌、对话，以及主机借出的模型登录信息。这样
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

- **这台电脑**：密钥和 Codex 登录存在主机上（lab-host 的 `KT_CONFIG_DIR`）。
- **某一台 worker**：密钥和 Codex 登录会送到那台 worker，存在它自己的 `--home-dir`。登录 [Codex](#在工作节点上使用-codex) 时，页面会显示 worker 的网址和代码。

先找自己的，再找主机的：`worker-gpu-1` 上的生物需要 OpenAI 密钥时，依次看

1. `worker-gpu-1` 的 `<--home-dir>/api_keys.yaml`
2. 工作节点上的 `OPENAI_API_KEY` 环境变量
3. 主机存下的密钥，前两个地方都没有时才会去问。

主机只在需要时借出登录：在那台 worker 上启动生物、套用配方、恢复会话或更换模型的时候，而且只借那些模型用得到的，包括子代理和压缩所用的模型。如果生物的配置文件放在 worker 上，主机读不到，就借出 worker 所要的，最多八个。默认模型和压缩用的模型为所有生物服务：启动过生物的 worker 都能借到它们的登录，之后才选的模型也一样。没有指定模型的生物使用 worker 的默认模型，worker 没有设置时用主机的。

借出的登录 worker 随时可以再拿一次，所以用自己模型的子代理过了几小时也能启动。你在主机上删除或更改的密钥，在借出 30 秒之后，worker 下一次用到时就会换掉。

Codex 登录只借出短期的令牌；过期后 worker 会再向主机要新的。worker 重新启动后，要再启动一次生物或选一次模型，才会重新借到。不想让 worker 依赖主机，就在 worker 上登录 Codex。

工作节点只能向主机请求运行生物所需的内容，对其他工作节点只能收发频道
消息。工作节点上的生物可以请主机在另一个工作节点上启动孩子，但不能在主机本身启动。

## 在工作节点上生成生物

### 从页面

在**新会话**里，**运行位置**列出主机和已连接的工作节点，默认选主机。选中的工作节点断开时，
请再选一次才能启动。选择工作节点、选择生物和工作文件夹，点击**启动**。**浏览…** 显示那个工作节点上的文件夹，从它的主目录开始。可选的生物会从那个工作节点重新加载：
它安装的包，以及它的本地配置位置（那个工作节点上的 `KT_CREATURES_DIRS`、`./creatures` 与
`./agents`）。这个 KT 有而那个工作节点没有的接在后面，并说明启动时会带过去什么：这个 KT 的包会以这里的
版本安装到那里，文件夹里的生物会传过去。换工作节点会清除之前的选择。加载失败时，窗口会说明原因，不显示选项。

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

运行中的会话里，**添加生物** 也有**运行位置**。在另一台机器上的生物会在你选的文件夹里启动，再通过
一个频道加入：会话已有的频道，或新的 `team`。

其他机器上的会话，在网页、手机和 ktui 里用起来和这台电脑上的一样：可以改名、置顶、搜索、导出，移到那台机器的
另一个项目，或从中间在新的会话继续，新的也在那台机器上。跨好几台机器的团队，在每台机器上都是同一个名字；
它列在这台电脑那一部分的项目下面；其他部分所在的项目会说这个团队也在那里工作，点一下就能打开。团队不能移到别的项目，也不能从中间继续。

### 从 HTTP API

创建会话的端点都接受 `on_node`，决定在哪一台运行。之后对某一只生物做的事，KT 会自己送到它所在的机器。

```bash
# 在 worker-gpu-1 上运行一份配方
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### 程序化

从 Python 使用有两种做法，看你要做的是什么：

<a id="a-你身处运行中的-kt-serve-start---mode-lab-host-内部"></a>

#### A) 你的代码**就在** `kt serve start --mode lab-host` 里面运行

例如自己的 HTTP 路由、插件，或同一个进程里的后台任务。用 FastAPI 的依赖注入取得正在使用的 service：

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

被注入的 `service` 是发出请求的账号的 `MultiNodeTerrariumService`；没有账号的服务器只有一个。每种模式下都是同一个 class，没有 worker 连接时 `connected_nodes()` 是空的。**你不能在 module load 时就调用 `get_service()`**：它要有一个请求才知道是谁在问。

<a id="b-你正在把-lab-host-嵌入自己的-python-程序"></a>

#### B) 你要把 lab-host **放进**自己的 Python 程序

你写的是一个常驻程序或 Python 入口，想直接管理好几台机器，不经过 FastAPI。那就像服务器一样，自己建起主机的节点和 worker 要连的地址：

<!-- kt-docs: not run: needs a connected worker -->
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

    # 4. 在工作节点上启动一只生物。不写 ``on_node`` 时在这里运行。
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. 和它对话。
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

生物的文件夹在主机上，worker 看不到。有两个办法：

1. **共用文件夹**：主机和 worker 挂上同一个网络磁盘，什么都不用送。
2. **`studio.deploy`**：把生物的文件夹送过去：

<!-- kt-docs: not run: needs a connected worker -->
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

`AgentConfig` 是在程序里直接建立、磁盘上没有文件夹时，把对象传过去就好：

<!-- kt-docs: not run: needs a connected worker -->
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

一个*生态瓶*可以有分散在好几台 worker 上的生物，用频道连在一起。配方文件里（目前）不能写每只生物在哪一台；页面的**运行位置**（或 `apply_recipe(..., on_node="worker-1")`）会把整份配方放到一台 worker 上，会话也存在那里。它的生物和写到的文件会一起过去，放在配方文件夹旁边的也会（`base_config: ../moss`）；超过 512 KB 的文件送不过去，错误会说是哪一个。同一份配方可以在好几台 worker 上运行：一个生物 id 同一时间只在一台上使用，第二个团队会得到带编号的 id（`coder_2`）。要让一个生态瓶跨越好几台，请在程序里一只一只建立：

<!-- kt-docs: not run: needs a connected worker -->
```python
# worker-1 上一只 alpha，worker-2 上一只 bravo
alpha_cfg = AgentConfig(name="alpha", system_prompt="You write.")
bravo_cfg = AgentConfig(name="bravo", system_prompt="You review.")
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# 跨机器连接：两边都会有这个频道，一边发、一边收，
# 主机也会记下它们连在一起。
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

`connect` 之后，`alpha` 与 `bravo` 就是一个**集群**。列表、历史、关系图和聊天里，它都像一个有两只生物的会话；实际上每台 worker 还是各有自己的引擎和会话文件。

## Resume

只有一只生物时（在同一台 worker 上恢复，或换到另一台）：

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

跨越好几台 worker 的团队：把每个成员都写出来，每台 worker 才会接回自己的那一部分，主机再把它们连起来：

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

省略 `members` 时，KT 会从存下的会话读出成员。团队运行期间，主机把团队记在每个成员的文件里，所以断电也不会遗失任何一个。`on_node` 也省略时，每个成员在自己的机器上恢复。

机器没有连接的成员不会拖住其他成员：其他成员一起恢复，响应用 `absent` 列出缺少的生物，
等它们的机器回来后会自动加入。会话已被你删除的成员会略过。把会话带到
另一台机器上恢复时，它不带原来的团队。

已经在运行的会话，不论在主机还是工作节点上，都不会再恢复一次：响应就是
正在运行的那个会话，带有 `"already_running": true`，`on_node` 是它所在的机器，
不论请求指定了哪台机器或哪个文件夹。团队中仍在运行的成员保持原样，其他成员会加入
它们。

> 你自己指定的机器必须已连接。如果它不在线，你会得到 `404 not a connected lab node`；
> 重新连接后重试，或者指定另一台。

过程是这样（完整说明见[概念](../concepts/laboratory.md)）：主机把手上那份会话的副本写完整，传给要恢复的 worker；worker 用它把生物建回来。之后发生的事照常送回主机的副本。

## 文件与图片

页面只向主机请求；主机通过工作节点建立的连接，从存有文件的机器取来。工作节点不需要
开放任何端口。

- 团队在好几个文件夹里工作时（同一台或不同机器），“工作区”标签页会在文件上方写出当前看的是
  哪一个，点它就能换到其他的。生物动过的文件会在那只生物的机器上打开。
- 会话自己保存的图片和其他文件（`<session>.artifacts/`）会随会话的记录一起
  复制到主机，工作节点离线时仍然看得到。还没来得及复制的会说明其机器未连接，
  机器回来后自动显示。
- 消息中以路径指定的图片，在该对话所在的机器上读取，绝不读取主机的磁盘。那台机器离线时
  会直接说明。
- 会话换到另一台机器继续时，图片会在生物启动之前送达。超过 8 MB 的文件在启动后
  接着送。
- 频道消息中的图片会一起送到其他机器上的生物，超过 2 MB 时会缩小。
- 其他文件留在原处，直到你打开或下载。下载没有大小限制，视频可以跳转；只要文件没有改变，
  中断的下载可以接着下。
- 文件分成小块传送，线路慢时同时在途的更少，聊天文字因此不会停下。连接中断时，传送以错误
  结束；没有传完的上传不会留下文件。
- 使用账号时，账号的文件夹限制在每台机器上都有效。

## 对每台机器都有效的设置

生物改动之前要不要询问（包括**全部允许，以后不再问**），以及可以生成多少生物，是整个 KT 的设置。它们在主机上，
有变化时每个工作节点一两秒内会跟上；离线时沿用最后听到的。工作节点那台电脑自己的同名设置，只对单独在那里运行的
KohakuTerrarium 有效。在工作节点上的生物的问题里选**全部允许**，对所有机器有效；
你[为一只生物选的](asking-before-changes.md#单一生物)只对那一只有效，不论它在哪台机器上运行。主机或工作节点的 KohakuTerrarium 较旧时，工作节点使用自己电脑上的设置。

## 工作节点离线时

断线的工作节点会继续运行它的生物，并自己重新加入。在那之前，主机
记得它在运行什么：

- 它的生物、生物的 id 和会话仍然属于它。其他工作节点报出同样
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
  部分等它回来后才停止，主机重启过也一样。在那之前，会话会标出“回来后就会停止”
  或“回来后就会结束”；点“继续运行”、启动其中一只生物，或在另一台机器上恢复它，都可以取消。
- 团队的其他部分继续运行时，它的生物仍会以灰色留在团队和关系图里，标出从何时起不在线，
  以及它回来后会做什么。停止、启动和移除都和其他生物一样。关系图不会显示它们的输出接到哪里。
- 这个团队的 id、名称和在列表里的位置都不变，即使离线的正是它第一个部分所在的机器。对话、
  频道和关系图显示其余的部分，也可以照常改名和停止。`GET /api/lab/status` 的 `going_on`
  列出这些团队的 id。期间改的名称、笔记，以及你在频道里标为决定的消息，等机器回来后都会送到。
- 团队的频道照常使用，就算团队是在离线的那台机器上开始的也一样：其他生物继续在里面读写，你也可以
  添加、修改和移除频道。
- 你分开的生物，在它们的机器或主机回来之后仍然是分开的。
- 在浏览器和 ktui 里，这种生物的对话显示主机镜像里已有的内容，并标出内容截至什么时间。
  镜像里没有的，等工作节点回来后就会显示。
- 它的[珍珠](canvas.md)和这个会话的记忆笔记也能从镜像读取，重新加载页面后也一样。你修改的文字会留在浏览器里，等 worker 回来后保存。笔记要等它回来才能修改；驱力、插件，以及留给之后会话的笔记，都只在 worker 上。
- 子代理的对话也能从镜像读取。子代理结束后，它的对话会发送一次，排在其他所有内容之后，所以线路慢时
  可能要等一会儿；还没送到的，等工作节点回来后就会显示。KohakuTerrarium 版本较旧的工作节点不会发送。
- 发给它的生物的频道消息、`group_send` 消息和接线输出会在发送方的机器上等待，
  等它回来后按顺序送达，每条只送一次。等待没有时间限制，
  消息保存在磁盘上，发送方的机器重启也不会丢失；重启之后，直接消息和接线输出在
  发送方的会话恢复后继续送出。生物在重启后立刻在频道里说的话，如果其他机器还没
  重新开始监听，也会同样等待。如果接收方已被移除或不再监听，会告诉发送方。
  `group_status` 会让生物看到它有几条消息在等待、发给谁。
- 已保存的会话列表把在那里运行的标为 `机器不在线`。工作节点回来后
  会恢复为运行中，它的进程在这期间重新启动过也一样。每个会话运行之前，页面会写正在恢复，
  `GET /api/lab/status` 的 `returning` 也会列出它。轮次因此被中断的生物会留着已回答的内容，
  等你按**继续**。
  如果主机也重新启动过，这样的生物会和主机上的一样自己接着做；但工作节点是崩溃或停电的话，
  仍然要等你按**继续**。
  你先前停止的生物仍是停止的。`kt serve start --no-resume` 会同时关闭这两者。
- 没能恢复的会话会说明原因：在首页和历史中，团队里的生物还会显示在图和它的聊天里
  （`没能恢复`）。如果是可能会过去的问题，例如连接断开或文件仍被占用，会在 5 秒、15 秒、
  1 分钟、3 分钟和 10 分钟后各再试一次，页面会写出下次的时间。文件夹不见了、文件损坏，
  或每次都失败的，则等你处理。`重试` 会立刻恢复，被中断的轮次照上面说的接着做或等你按**继续**；`忽略` 则保持原样，
  之后仍可以从历史恢复。这段时间写给这只生物的消息会等着它。

工作节点也可能卡住，或者网络没有断开却没有任何回应。大约一个半心跳
（7.5 秒）没有动静之后，读取它的生物会以 "machine 'worker-1' does not
answer" 结束。工作节点发来的任何内容都算动静，所以慢速线路上的大量回应
会继续等待。

只是回答得慢的工作节点不会耽误其他人。列表、关系图、频道和团队的聊天马上打开，显示它上次说的内容；
它的回答到了，新的内容就跟着出现。20 秒没有回答时，它的名字旁会写着 `上次得知的状态`。只有
非那台工作节点不可的操作才会等它。

你发给卡住或离线的工作节点上的生物或频道的消息不会丢失。会有一条提示说明
消息正在等待；等工作节点恢复回应或重新加入后，消息会按顺序送达，而且只送一次，
就算你已经关掉页面也一样。工作节点离线时，聊天页面把它的生物标为 `不在线`，
你的消息显示在输入框上方，可以取回。在发现工作节点离线之前对问题给的回答也同样等待，并且先于你之后写的消息生效。还没回答的问题可以马上回答，浏览器和终端里都一样：主机会保存回答，问题上会写着回答正在等待，工作节点回来之前都可以取回。这样的问题也留在**等你决定**以及各处的数字和通知里，并写着离线的机器。如果会话改在另一个工作节点上继续，
消息会送到那里。消息会在主机上一直等待，主机重启也不会丢失，聊天页面会显示从何时开始等待。
消息发出时使用你的账号当时拥有的权限；删除会话时，等待中的消息也会一并删除。
如果工作节点的 KohakuTerrarium 版本较旧，卡住时还没送达的内容会丢失。

你不必等它：把它的会话在另一个已连接的工作节点上恢复即可。
从那时起，这个会话就属于那个工作节点（或主机）。原来的工作节点回来后会停下自己的那一份，
并写进自己的日志。它独自做的事会成为同一个对话里的一个分支；即使它的进程中途结束过，或者
这个会话那时已经停止，也是一样：

- 如果工作节点正在回答时离线了，你的问题下面会有一行说明（`bay 正在回答这条消息时离线了。`），
  直到有了答案或又说了别的话为止。不想等它，可以用浏览器里的**在这里重新回答**，或终端里的 `/regen`。
- 如果对话已经在别处继续，显示的仍然是那一边。两边分开的地方会有一行说明发生了什么
  （`bay 离线时自己继续了对话（14:02 – 14:40）：6 条消息。`），并可以切换到另一个分支再回来：
  浏览器里是**显示**和**返回**，终端里是那一行写出的 `/branch` 命令。
- 在 host 的终端里，`kt resume` 也会列出 worker 上的会话和它的机器，并在那个 worker 上恢复。 worker 离线时会说明。`kt resume 名称 --here` 则改在主机上继续，并有一行说明它原本在哪个 worker 上运行。
- 如果之后没有人说过话，对话就直接接着工作节点做的内容继续，前面有同样的一行。
- 每次离线都有自己的一行和分支，每只生物也各有自己的。只运行团队一部分的工作节点，只带回它
  自己那些生物的对话。
- 图片和珍珠会一起带回来，子代理的对话稍后也会跟上。生物改过的文件留在那个 worker 的文件夹里，分支结尾有一条说明告诉生物这件事。它的驱力和记忆在这期间的变化留在那个 worker 的文件里。

如果会话在这期间与别的合并或分开了，就没有一个可以加上分支的对话。这时它会成为一个以工作节点
命名的已保存会话（`会议记录 (worker-1)`）；KohakuTerrarium 版本较旧的工作节点也是如此。
已经删除的会话不会留下任何内容。

主机重启后，看到的几乎一样。主机在自己的会话目录里记着哪些会话在哪台机器上
运行，以及每台机器最后在线的时间，所以那时不在线的工作节点会照原样显示：它的生物仍在原来的
团队里，标出同一个离线时间。如果主机是突然中断的，这个时间最多会早五分钟。工作节点重新连接时，
主机会向它询问正在运行的会话，以及它们和其他机器共用的频道。主机自己的会话在恢复之后会重新加入团队。保存的会话仍然写着它属于哪个工作节
点，所以有两份同时在运行时，另一份会停下，它独自做的事同样会成为一个分支。

## 常见工作流

### 把生物从你的笔记本搬走

```bash
# 你写代码的电脑照常用编辑器、终端和网页界面。
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# 远端那台更强的机器负责运行生物。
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
4. 在那台 worker 上启动用 Codex 模型的生物，它就会用那台机器自己的登录。

### 两台笔记本，共享 session

两台笔记本都打开第三台机器的网页（那台运行 `kt serve start --mode lab-host`），看到的是同样的会话、同样的生物，都能和它们聊天。会话文件存在运行生物的那台 worker，主机有一份副本。

### 分布式调试

每台 worker 有自己的文件和终端。`worker-test` 上的生物跑 `pytest`，不会动到你写程序的电脑；要看那边的终端，在主机的网页上打开就好。

## 验证接线

```bash
# 在主机上
curl http://localhost:8001/api/lab/status          # 已连接的工作节点，以及离线的
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # 每只生物和它的机器
```

worker 连上了，却看不到它的生物：看 worker 那边的终端输出。启动时的错误多半以 WARNING 写在 worker 那边，主机的日志里没有。

## 故障排查

| 现象 | 可能原因 |
|------|----------|
| 生物运行在主机而不是 worker 上 | 请求没有带 `on_node`。请选择该 worker；配方会整份在所选的机器上运行，不会自动拆分到多台机器。 |
| Worker 连上后立刻断开 | 令牌不对。主机的日志里有一行 `rejecting client: auth failed`。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 保存的文件没有记录是哪一只生物。请重新启动那只生物。 |
| `The host has no valid Codex login to lend to this machine` | 工作节点没有自己的 Codex 登录，主机的又不存在或已过期。在主机上登录（`kt login codex`），再选一次模型；或者[在工作节点上登录](#在工作节点上使用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | 工作节点自己的登录已经失效。请再[在工作节点上登录](#在工作节点上使用-codex)一次。 |
| `worker 'X' is not a connected lab node`（恢复时） | worker 断开了。用 `kt lab-client …` 连回来再试。 |
| 远程生成时路径形式 `add_creature("./creature/")` 失败 | 工作节点看不到该路径。请共享文件系统，或者先 `studio.deploy.deploy_creature_to_node(...)`。 |

## 参考

- CLI：见 [`kt serve start`](../reference/cli.md) 以及
  `kt lab-client --help`。
- HTTP API：创建会话的端点接受 `on_node`（启动生物时写在请求内容里，密钥和登录的路由用 `?node=`）。见 [HTTP API 参考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`（管理好几台机器）、`RemoteTerrariumService`（操作单一一台 worker）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（在自己的程序里放一个 worker）。
- 概念：[多台机器怎么连在一起](../concepts/laboratory.md)，说明机器之间怎么发送、会话怎么同步、恢复代表什么，以及登录怎么借出。
