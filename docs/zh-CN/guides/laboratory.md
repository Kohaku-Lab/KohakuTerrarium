---
title: 使用多台机器
summary: 让 KohakuTerrarium 跨两台或更多机器运行：`kt host` 和 `kt lab-client`、每台 worker 自己的登录信息、从 Python 使用、跨机器的生态瓶，以及继续对话。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# 使用多台机器

Laboratory 这一层让一个主机进程调度跑在远程 worker 机器上的生物。这一页讲怎么用；为什么这样设计，见[概念 → Laboratory](../concepts/laboratory.md)。

如果你只是想在另一台电脑的浏览器里打开这个 KT、生物还在本机跑，看[在外面使用](use-from-outside.md)。

> 只要命令和文件在别的地方，那边什么都不想安装？请看[在服务器或容器里工作](work-elsewhere.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 让别的机器加入 | 设置 → **机器** → **让别的机器加入** | `/machines` | 在第一台机器上运行 `kt serve start --mode lab-host` |
| 把一台机器加进来 | 设置 → **机器** → **复制命令** | `/machines` → **加一台机器** 会给出要运行的那一行 | 在第二台机器上运行 `kt lab-client` |
| 在那台机器上启动生物 | **新对话** → **在哪运行** | | |
| 把那边的一只生物加进对话 | **添加到对话** → **生物** | 关系图页面 → `a` | |
| 给它单独配密钥 | 设置 → **供应商** → **管理哪台机器** | | 在那台机器上用它的 `KT_CONFIG_DIR` 运行 `kt login` |
| [断开它](#断开一台机器) | 设置 → **机器** → 那台机器的菜单 | `/machines` → **更改连接** | 在那台机器上按 Ctrl+C |
| 重新连接它 | 设置 → **机器** → 它那一行 → **重新连接** | `/machines` → **更改连接** | 在 worker 的终端按 Enter，或在那里运行 `kt service join` |
| 封禁它 | 设置 → **机器** → 那台机器的菜单 | | |
| 让被封禁的机器重新加入 | 设置 → **机器** → 它那一行 → **解除封禁** | | |

有别的机器连着时，才会出现**在哪运行**（**添加生物**里叫**运行位置**）和**管理哪台机器**。

## 什么时候用

下面这些情况，让别的机器加入：

- 想让生物跑在另一台机器上，不和提供界面的那台挤在一起（GPU 主机、沙箱虚拟机、云服务器）。
- 想让某台机器用**自己的**登录（比如另一份 Codex 或 ChatGPT 订阅）。没有自己登录的 worker 会借用[主机的登录](#每台-worker-自己的供应商登录)。
- 想让生物的文件操作（工作区文件、子进程 shell、MCP 服务器）落在别的机器上，而不是放仪表盘的这台。

其他情况（一个人、一台机器）用 `kt serve`、`kt web` 或 `kt app` 就够了，简单得多。

> **用两台真的电脑试过：** 一台 Windows 当主机、接一台 MacBook，在家里同一个网络上，连接走 SSH，模型的回答是事先写好的。还没试过的是：笔记本合上再打开、换一个 Wi-Fi、Windows 防火墙的询问、用真的 Linux 电脑当另一台、用真的模型，以及连续跑很多个小时。

## 在页面上让机器加入

设置 → **机器** → **让别的机器加入** 会打开一个地址，别的电脑从这个地址加入你的 KT。它默认关闭；打开后立即生效，不用重启，也不影响正在运行的对话。

| 选项 | KT 在哪里监听 |
|---|---|
| **在我家的网络里**（推荐） | 这台电脑在局域网里的地址，KT 自己找。连接[没有加密](#机器之间的加密)。 |
| **只有这台电脑** | `127.0.0.1`：给本机上的另一个 KT 用，或者放在你自己的反向代理、隧道后面。 |

**更多**里可以改端口（8100）、填自己的地址、换一个新通行码。自己的地址可以填：

- 这台电脑的某个 IP 地址（有多个时）：KT 就在这个地址监听；
- 这台电脑的主机名：监听位置和不填时一样，命令里写这个名字；
- 你的反向代理或隧道的 `ws://`、`wss://` 地址：只写进命令里。

**加一台机器** → **复制命令** 给你一行命令，贴到另一台电脑的终端里运行，地址和通行码都已经带上了。那台电脑要先装好 KT，**名称与启动…** 里有安装用的那一行。机器默认用那台电脑的名字；在同一个窗口里可以改名、换一个账号，或者生成一条顺带设置[登录时自动启动](#登录时自动启动-worker)的命令。

- **关掉开关后**，机器会断开。那些机器上的生物继续跑；关之前页面会告诉你有几只。机器显示为离线，再打开后它们自己连回来。
- **重启 KT 后**，原来开着就还会开着。
- **这台电脑的地址变了**，KT 会改用新地址监听，页面也会显示新地址。按旧地址加入的机器要重新运行一次命令：页面在它旁边提示，那边的终端也会提示。把电脑名填成自己的地址，或者在路由器里给它固定 IP，就不会遇到这个问题。
- **开不起来时**（端口被别的程序占了，或者没有网络），页面用一句话说明原因，KT 会自己重试。
- **另一台电脑没反应？** 可能是这台电脑的防火墙挡了端口。Windows 第一次用时会弹窗询问，允许专用网络就行。
- **本机上的 WSL 和 Docker** 有自己的 `127.0.0.1`，所以用这个地址的命令在里面跑不通。用 Docker Desktop 的话，保持**只有这台电脑**，把自己的地址填成 `host.docker.internal`。用 WSL 的话，选**在我家的网络里**，并让 Windows 防火墙放行端口；只有 WSL 开了 `mirrored` 网络模式，它的 `127.0.0.1` 才是 Windows 的那个。
- **本机上的第二个 KT**：选了**在我家的网络里**时，要用页面上显示的地址加入，不能用 `127.0.0.1`。`kt client` 在 `127.0.0.1` 上什么也找不到时，会告诉你正确的地址。

开了用户账号后，只有管理员能看到并改这个开关。设置 → **安全检查** 会列出在你网络里开着的地址，旁边有关闭按钮。

用 `--mode lab-host` 启动的 KT，会按启动参数一直开着，直到去掉这些参数重新启动；这时页面上没有这个开关。

## 从命令行启动主机

```bash
# Foreground (recommended while you're setting up)
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# Daemon (production, exits the terminal)
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

参数：

- `--mode lab-host`：在普通的网页服务之外，再接受 worker 连接。生物照旧跑在主机上，除非你给它指定了某台 worker。
- `--lab-bind host:port`：worker 要连接的 WebSocket 端点。要绑一个 worker 能访问到的地址；生产环境把它放在 nginx 或 Cloudflare 后面，由它们做 TLS。默认 `127.0.0.1:8100`，只有本机能连。
- `--lab-token`：共享密钥。每台 worker 握手（Hello）时都要出示它，对不上就拒绝。不指定的话，主机自己生成一个，存在 `<KT_CONFIG_DIR>/host-token`，并打印出让 worker 加入的命令。开了用户账号时，每个账号有自己的 worker，见[账号的 worker](authentication.md#第-4-层用户账号)。
- `--home-dir`：换一个 `KT_CONFIG_DIR`。API 密钥、OAuth Token、LLM 配置、MCP 服务器、对话记录都放在这里。省略时是 `~/.kohakuterrarium`。

网页界面仍然在 `--host:--port`（默认 `127.0.0.1:8001`）提供，和单机模式完全一样；`--lab-bind` 是给 worker 连接用的*第二个*监听端口。

`kt host` 是简写，用于一启动就要让 worker 连进来的服务器：它在前台运行，worker 端口在 `0.0.0.0:8100`。网页在 `127.0.0.1:8001`，只有这台电脑能打开；加上 `--host 0.0.0.0` 才会开放。`kt serve start` 的参数，以及 `kt host` 的地址、端口、Token 和配置目录，也可以写在环境变量或 `host.yaml` 里，见[不靠命令行参数给服务器做设置](../reference/cli.md#不靠命令行参数给服务器做设置)。

## 连接一台 worker

在另一台机器上（或者同一台机器的另一个 shell 里）：

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

参数：

- `--host`：直接连主机就写 `ws://<host>:<lab port>`，这个端口本身没有 TLS。主机前面有做 TLS 的 Cloudflare 或 nginx 时，写公开的 `wss://` 端点；支持 WebSocket 的反向代理不会改动 Lab 协议。
- `--token`：必须和主机的 `--lab-token` 一致。
- `--name`：主机用这个节点 ID 识别这台 worker，已连接的 worker 之间不能重名。不写就用那台电脑的名字。
- `--home-dir`：这台 worker **自己的**配置目录。每台 worker 用单独的目录，`api_keys.yaml`、Codex OAuth Token 和对话记录文件才不会互相覆盖。要在 worker 上用 Codex，只有这样才可靠。
- `--session-dir`：可选，单独指定记录目录；默认是 `<home-dir>/sessions`。
- `--heartbeat-interval`：两次心跳间隔几秒，默认 5。
- `--log-level`：worker 写日志的级别，默认 `INFO`。

装了 KT 应用的手机从应用的设置里加入，见 [Android 应用](use-from-outside.md#android-应用)。

`kt client` 是同一个命令。地址、Token、名字等设置也可以来自环境变量或 `client.yaml`，见[不靠命令行参数给服务器做设置](../reference/cli.md#不靠命令行参数给服务器做设置)。

worker 连上后，会出现在设置 → **机器** 里，也出现在每个**在哪运行**列表里。

第一次连接就被拒绝的 worker 会停下并说明原因。连上过的 worker 每次断线后都会一直重试，主机拒绝它时也一样，间隔最长十秒：改了 Token 后，它会把拒绝记进日志，等它的 Token 又被接受时马上重新加入。要给它换 Token，重启它。

主机和 worker 的 KohakuTerrarium 版本可以不一样。决定能否连接的只有 laboratory 版本，这是单独的一个编号：worker 的可以和主机相同或更低。更高的会被拒绝，提示 "the host is older than this machine: update KohakuTerrarium on the host"。所以升级时先升级主机。主机上的设置 → **机器** 会列出因为这个原因没能加入的机器。`GET /api/lab/status` 返回主机和每台已连接 worker 的 `lab_version` 和 `kt_version`。

各台机器的时钟可以不一致。主机会测出每台 worker 的时钟和自己差多少；对话列表，以及模型服务没有响应时下次重试的时间，都按主机的时间算。差一分钟或更多时，设置 → **机器** 会在那台机器旁说明，`GET /api/lab/status` 的 `clock_ahead` 给出秒数。对话记录里的时间仍是写入它的那台机器的时间。

还在运行 KohakuTerrarium 2 的 worker 可以连上，它的对话也能查看，但要等那台机器升级 KohakuTerrarium 之后，上面的生物才会回应。

<a id="登录时启动工作节点"></a>

## 登录时自动启动 worker

在 Windows、macOS 和 Linux 上，可以让 worker 在你每次登录那台电脑时自己连回来。默认关闭，有三种打开方式：

- 设置 → **机器**：每台已连接的机器有一个开关。
- 设置 → **机器** → **加一台机器** → **名称与启动…**：勾选**每次登录那台电脑时，自己连回来**，复制出来的命令就会这样设置。
- 在 worker 那台电脑上：

```bash
kt service install --client --name gpu1 --host-url ws://192.168.1.10:8100 --host-token <token>
kt service status --client
kt service uninstall --client --name gpu1
```

`install` 会立即在后台启动 worker。`uninstall` 停掉它，目录保留。设置里的开关只影响下次登录时启不启动，正在运行的 worker 不受影响。

- 需要登录：电脑重启后，你登录之前 worker 一直离线；你注销时它也随之结束。不需要管理员权限。
- Linux 上可以不依赖登录：`sudo loginctl enable-linger <user>` 让它在注销后继续运行（ssh 退出也一样），开机就启动。`install` 会打印这条命令。
- 地址、Token 和名字存在 worker 目录的 `client.yaml` 里。系统启动项里和运行中 worker 的命令行里都没有 Token。macOS 和 Linux 上只有你能读这个文件；Windows 上它沿用所在文件夹的访问权限。
- 目录是 `~/.kohakuterrarium`；同一台电脑上的另一个 worker 用 `~/.kohakuterrarium-workers/<name>`。加了 `--home-dir` 时，用该目录下以 worker 名字命名的子目录。
- 日志写在目录里的 `at-login/worker.log`。启动失败或被主机拒绝时，5 秒后重新启动，之后每次等待时间翻倍，最长 10 分钟。
- KohakuTerrarium 升级后，启动的是新版本。安装时用的 Python 不在了的话，`status` 和设置页会提示，重新安装一次即可。
- 更换配对 Token 时，已连接且设置了登录时启动的 worker 会拿到新的。其他 worker 要带上新 Token 重新运行 `install`。你自己指定给主机的 Token 在主机重启后会重新生效，所以更换出来的 Token 不会传给 worker。

Windows 把启动项放在当前用户的 `Run` 注册表项里，系统的启动应用列表里显示为 **KohakuTerrarium worker**（如果 KT 是用 pip 直接装进 Python、没有用虚拟环境，则显示为 **pythonw**），可以在那里关掉。macOS 放在 `~/Library/LaunchAgents`；在 macOS 的“登录项”里关掉也有效，但 `status` 和设置页仍显示为开启。Linux 上它是当前用户的一个 systemd unit，位于 `~/.config/systemd/user`，用 `systemctl --user disable` 关掉。这要求你是自己登录进来的（在屏幕前或通过 ssh，`su` 切过来的不行），容器里没有这个功能。

在 Linux 上，同一条命令加 `sudo` 则会安装[整台电脑的 unit](deployment-systemd.md)。它开机启动，在 `/var/lib` 下有自己的目录。

## 断开一台机器

**断开连接**之后，那台机器会一直离线，直到有人要它回来。任何一边重新启动都不会改变这一点。

- **在那台机器上**，生物会继续做手头的事。worker 的终端会说明连接被断开，以及是哪台主机断开的。
- **在这里**，机器显示为已断开，它的生物显示为离线。你发给它们的消息会先留着，它们的问题也一样。
- **要它回来**，在这里点**重新连接**：worker 每隔几秒会问一次能不能回来。也可以在那台机器上重新加入：在 worker 的终端按 Enter；worker 在后台运行时，用 `kt service join`。手机的话，把**让这部手机替电脑工作**关闭再打开。通行码不变。
- 离线机器的菜单里有**从列表移除**：它会从列表消失，下次连接时再出现，对话都会保留。已断开的机器移除后，只能在那台机器上重新连接。
- **封禁**更严格：不管那边怎么做都无法加入，直到你解除封禁。
- 还在运行 KohakuTerrarium 2 的 worker 不认识这个指示，过一会儿就会自己连回来。菜单里会说明。

## 机器之间的加密

主机的端口本身不加密。两台电脑之间用 `ws://`，同一网络路径上的其他人就能看到传输内容：Token、对话内容，以及主机借出的模型登录信息。这种连接照样能用；主机和 worker 会在日志里记一条警告，设置页把这台机器列为开放项，`GET /api/lab/status` 里它那一行是 `private: false`。

在同一台电脑上、在 VPN 里、或走 SSH 隧道时则无所谓。其他情况请按[反向代理部署](deployment-reverse-proxy.md)在主机前面加 TLS，让 worker 用 `wss://` 地址。KohakuTerrarium 分不出 VPN 和普通网络，所以警告仍会显示。

## 每台 worker 自己的供应商登录

设置 → **供应商** 里有一个**管理哪台机器**下拉框，选你要编辑哪个节点的凭据存储。

- **这台电脑**：密钥和 Codex Token 存在主机上（lab-host 进程的 `--home-dir`）。
- **某台 worker**：密钥和 Codex 登录经 Lab APP 发到那台 worker，由它写进自己的 `--home-dir`。登录 [Codex](#在-worker-上用-codex) 时，页面显示的是 worker 那边的网址和验证码。

查找顺序是先本机：`worker-gpu-1` 上的生物需要 OpenAI 密钥时，依次找

1. `worker-gpu-1` 的 `<--home-dir>/api_keys.yaml`
2. worker 上的环境变量 `OPENAI_API_KEY`
3. 主机的身份存储（经 Lab APP 的 `studio.identity` 命名空间），只有前两处都没有时才查。

主机在这台 worker 上启动生物、应用配方、继续对话或切换模型时，会把登录借给它：借的是这些地方写到的模型的登录，子代理和压缩用的模型也算在内。生物的配置文件放在 worker 上、主机读不到时，就按 worker 的请求借，最多八个。默认模型和压缩模型的登录是所有生物共用的：启动过生物的 worker 就能拿到，模型是后来才选的也一样。没有指定模型的生物用 worker 的默认模型，worker 没有默认模型就用主机的。

借给过 worker 的登录，它随时可以再要，所以用自己模型的子代理过几个小时再启动也没问题。你在主机上删除或修改的密钥，worker 会在借出至少 30 秒后、下一次用它时换掉。

Codex 登录只借出访问 Token，不带刷新 Token；过期后 worker 向主机要新的。worker 重启后，要再启动一只生物或重新选一次模型，才会重新借到。想让 worker 不依赖主机，就在 worker 上登录 Codex。

worker 只能向主机要运行生物所需的东西，向其他 worker 只能要频道消息。worker 上的生物可以让主机在另一台 worker 上创建帮手，但不能在主机本机上创建。

<a id="在工作节点上生成生物"></a>

## 在 worker 上启动生物

### 在页面上

**新对话**里的**在哪运行**列出主机和已连接的 worker，默认选主机。选中的 worker 离线了，启动前要重新选一台。选好 worker，再选生物和工作目录，点**启动**。**浏览…** 列出的是那台 worker 上的文件夹，从它的主目录开始。

生物列表按所选 worker 重新加载：它装的包，加上它本地配置的目录（那台 worker 上的 `KT_CREATURES_DIRS`、`./creatures` 和 `./agents`）。这个 KT 有而 worker 没有的排在后面，并写明启动时会带什么过去：这个 KT 里的包按本机版本装到 worker 上，来自文件夹的生物直接发过去。换一台 worker 会清空之前的选择。加载失败时，窗口说明原因，不给选项。

`GET /api/configs/creatures?on_node=<worker>` 返回同一份列表；不带 `on_node` 就是主机的列表。worker 的列表里，`from_here` 标记来自这个 KT 的项，`installs` 是启动时会安装的包名。页面发的请求是：

```http
POST /api/sessions/active/creature
{
  "config_path": "/abs/path/to/creature.yaml",
  "on_node": "worker-gpu-1"
}
```

不带 `on_node`，或者写 `_host`，生物就在主机上运行。

`config_path` 也可以是包引用，比如 `@kt-biome/creatures/general`。由选中的 worker 用它自己装的包来解析，主机不需要有同样的包或目录结构。只有这个 KT 有的包会先装到 worker 上，团队也一样，前提是该账号有权安装包。`POST /api/registry/bring` 带上 `name` 和 `on_node` 就只做安装这一步。资源库里的机器列表决定查看、安装、更新、移除哪台机器上的包。在 worker 本机上则用 `kt install @kt-biome`；如果配置了自定义目录，`KT_CONFIG_DIR` 要和 worker 的 `--home-dir` 相同。其他文件路径必须写 worker 上的绝对路径。生物的模型需要某个包而它所在的机器没有时，聊天里会指出是哪个包，并给一个按钮装到那台机器上。

在进行中的对话里点**添加生物**，也有**运行位置**。和对话不在同一台机器上的生物，会在你选的目录里启动，再通过一个频道加进对话：可以用对话里已有的频道，或者新建 `team`。

别的机器上的对话，在网页、手机和 ktui 里的操作和本机的一样：改名、置顶、搜索、导出，移到那台机器上的另一个项目，或者从中间接出一个新对话（新对话也在那台机器上启动）。跨多台机器的团队在所有机器上是同一个名字，归在它本机那部分所在的项目下。其他部分所在的项目会标出这一点，点一下就打开这个团队。团队不能移到别的项目，也不能从中间接着开新对话。

### 用 HTTP API

所有涉及对话和拓扑的端点，新建生物时都接受 `on_node`；生物建好之后，针对单只生物的操作按它登记的所在机器自动路由。

```bash
# Spawn a recipe-defined creature on worker-gpu-1
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### 用 Python

Python 这边有两套接口，看你在做哪种东西：

<a id="a-你身处运行中的-kt-serve-start---mode-lab-host-内部"></a>

#### A) 代码跑在 `kt serve start --mode lab-host` 进程里

比如自定义 HTTP 路由、插件，或同一进程里起的后台任务。用 FastAPI 的依赖注入拿到当前的 service：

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

注入进来的 `service` 是发请求那个账号的 `MultiNodeTerrariumService`；没开账号的服务器只有一个。所有模式下它都是同一个类，没有 worker 连着时 `connected_nodes()` 为空。**不能在模块加载时直接调用 `get_service()`**：它是依赖提供函数，需要有请求。

<a id="b-你正在把-lab-host-嵌入自己的-python-程序"></a>

#### B) 把 lab-host 嵌进自己的 Python 程序

如果你写的是守护进程或 Python 入口，想直接驱动多机集群（不经过 FastAPI），就照服务器的做法，自己建主机节点和供 worker 连接的地址：

<!-- kt-docs: not run: needs a connected worker -->
```python
import asyncio

from kohakuterrarium.api.node import make_node
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.utils.config_dir import config_dir

TOKEN = "shared-secret"


async def main():
    # 1. The node of this computer: its engine, the service your app uses,
    #    what its workers ask it for, and the copies of their sessions.
    node = make_node(config_dir() / "sessions")
    service = node.service

    # 2. Where workers connect. Of a token the function gives the host it
    #    belongs to; a server with accounts has one node for each.
    async def host_of(token: str):
        return await node.open() if token == TOKEN else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("0.0.0.0", 8100)

    # 3. Wait for at least one worker to connect.
    while not list(service.connected_nodes()):
        await asyncio.sleep(0.5)
    print("connected nodes:", list(service.connected_nodes()))

    # 4. Spawn on a worker. Without ``on_node`` the creature runs here.
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. Drive chat over the Protocol.
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

要让 worker 能解析到这个路径，有两个办法：

1. **共享文件系统**：主机和 worker 挂载同一个网络共享，什么都不用部署。
2. **`studio.deploy`**：经 Lab 把生物的文件夹推过去。主机遍历本地文件夹、给每个文件算哈希、把内容传到 worker 的 `config://recipe/` 范围下，返回 worker 上的绝对路径：

<!-- kt-docs: not run: needs a connected worker -->
```python
from pathlib import Path
from kohakuterrarium.studio.deploy import deploy_creature_to_node

target_path = await deploy_creature_to_node(
    node.laboratory,     # the node from step 1
    "worker-gpu-1",
    Path("/home/user/creatures/researcher"),
)
info = await service.add_creature(target_path, on_node="worker-gpu-1")
```

生物依赖的东西会一起发过去：`base_config` 指向的文件夹、它的配置里写到的文件，不管在本机哪个位置。已安装的包（`@package/...`）不会发：worker 上要自己装。超过 512 KB 的文件发不了，错误信息会指出是哪个。

改动之后重新发一次文件夹：文件会放进单独的新目录，正在运行的生物继续用原来那份。一定要用返回的路径。

如果是内联的 `AgentConfig`（磁盘上没有文件夹），直接把配置对象传进去，它会打包成字典发过去：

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

## 跨机器的生态瓶

*生态瓶*（多只生物组成的团队）可以用跨节点频道跨越多台 worker。配方文件（目前）不能给每只生物指定节点。Studio 的**在哪运行**选择器（或 `apply_recipe(..., on_node="worker-1")`）会把整份配方部署到一台已连接的 worker 上，对话记录也由它保存。配方里的生物和写到的文件会一起带过去，放在配方文件夹旁边的也一样（`base_config: ../moss`）。同一份配方可以在多台 worker 上跑：一个生物 ID 同一时间只在一台 worker 上使用，所以第二个团队拿到带编号的 ID（`coder_2`）。要把一个生态瓶拆到多台 worker 上，得在代码里手动搭拓扑：

<!-- kt-docs: not run: needs a connected worker -->
```python
# Spawn alpha on worker-1, bravo on worker-2
alpha_cfg = AgentConfig(name="alpha", system_prompt="You write.")
bravo_cfg = AgentConfig(name="bravo", system_prompt="You review.")
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# Connect across nodes: auto-creates the channel on both sides,
# wires send + listen, cross-subscribes via the broadcast adapter,
# records the cluster link.
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

`connect` 之后，`alpha` 和 `bravo` 组成一个集群。在所有读取接口里（列表、历史查看器、运行时的关系图快照、聊天 WebSocket），这个集群看起来就是一个带两只生物的对话，虽然每台 worker 仍各自持有自己的引擎图和记录文件。

<a id="resume"></a>

## 继续对话

worker 上只有一只生物时（在原来的 worker 上继续同一个对话，或换到另一台）：

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

集群（跨多台 worker 的团队）：把全部成员列出来，每台 worker 才能接回自己那部分，之后主机重新发起 `service.connect` 来重建 `_cluster_links`：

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

省略 `members` 时，接口从保存的记录里读成员。团队运行期间，主机把团队信息写在每个成员的记录文件里，断电也不会丢任何一个。`on_node` 也省略时，每个成员在自己原来的机器上继续。

成员所在的机器离线，不会拖住别人：连着的那些一起继续，响应里的 `absent` 列出缺席的生物，它们的机器回来后各自自动加入。记录已被你删掉的成员会跳过。把对话带到别的机器上继续时，它不带原来的团队。

已经在运行的对话（不管在主机还是 worker 上）不会再继续一次：响应返回正在运行的那个对话，带 `"already_running": true`，`on_node` 是它所在的机器，不管请求里写的是哪台机器、哪个目录。团队里还在运行的成员保持原样，其他成员加入它们。

> 你指定的机器必须在线连着。如果它离线，会返回 `404 not a connected lab node`；让它重新连上再试，或者换一台。

底层实际发生的事（完整机制见[概念文档](../concepts/laboratory.md)）：主机打开每个成员的副本记录文件，把内存里的写入落盘，把内容传到目标 worker 的 `config://resume/` 范围下，再调用 worker 的 `terrarium.session.resume` 适配器；worker 重建引擎图，重新挂上记录。之后的事件照常回流到主机的副本。

## 文件和图片

页面只向主机请求；主机通过 worker 主动建立的连接，从存文件的机器取。worker 上不用开任何端口。

- 团队在多个文件夹里工作时（同一台或多台机器），“工作区”标签页会在文件列表上方写出当前显示的是哪个，点它可以切到别的。生物改过的文件，在那只生物所在的机器上打开。
- 对话保存的图片和其他文件（`<session>.artifacts/`）随对话记录一起复制到主机，worker 离线时也能看。还没复制到的会提示那台机器离线，机器回来后就显示。
- 消息里按路径引用的图片，从那个对话所在的机器读取，绝不读主机的磁盘。那台机器离线时会直接说明。
- 对话换到另一台机器上继续时，图片在生物启动前就已传到。超过 8 MB 的文件在启动后接着传。
- 频道消息里的图片会一起发给其他机器上的生物，超过 2 MB 会先缩小。
- 其他文件留在原处，打开或下载时才传。下载不限大小，视频可以拖动进度，只要文件没变，中断的下载可以续传。
- 文件切成小块传，线路慢时同时传的块更少，聊天文字不会被堵住。连接断开时，传输报错结束，没传完的上传不会留下文件。
- 开了账号时，账号的文件夹限制在每台机器上都生效。

## 对每台机器都有效的设置

生物改东西前要不要先问（包括**全部允许，以后不再问**），以及一只生物下面最多能有多少帮手，是整个 KT 的设置。它们存在主机上，改动后每台 worker 一两秒内跟上；worker 离线期间沿用最后一次收到的值。worker 那台电脑上的同名设置，只对在那里单独运行的 KohakuTerrarium 有效。在 worker 上某只生物的确认卡片里点“全部允许”，所有机器都生效。你[给单只生物选的](asking-before-changes.md#单独设置一只生物)只对那只有效，不管它跑在哪台机器上。主机或 worker 的 KohakuTerrarium 较旧时，worker 用自己电脑上的设置。

## worker 离线时

离线的 worker 继续运行它的生物，并自己重新加入。在那之前，主机记着它上面跑着什么：

- 它的生物、生物 ID 和对话仍归它。别的 worker 报出同名的会被忽略，新生物拿别的 ID。
- 跨到它的团队，它一回来就重新合为一个团队。如果它的进程重启过，或主机也重启过，主机会在那边继续恢复运行中团队缺的部分。
- 离线期间记录的内容会补传到主机的副本。
- `group_status` 仍列出它的生物，状态是最后一次知道的，并附上离线时间。其他 group 工具凡是需要连到它的改动都不执行，并说明原因；下一条是例外。
- 它的生物和频道可以被移除，生物可以被停止，你和其他生物都能做；其他生物还能暂停和强制结束它们。对团队来说立即生效；worker 回来后才真正执行，主机重启过也一样。其间你把某只生物设为特权生物的话，之前由别的生物发起的操作就不对它执行；在那之后又继续过对话的生物不会被停止。启动可以撤销还在等那台机器的停止，继续可以撤销暂停；否则启动和继续都需要机器在线。
- 可以整个停止或结束它的对话。对话在其他机器上的部分立即停止，在这台离线机器上的部分等它回来才停，主机重启过也一样。在那之前，对话显示“回来后就会停止”或“回来后就会结束”；点**继续运行**、启动其中一只生物，或在另一台机器上继续它，都会撤销。
- 团队缺了它照常运行时，它的生物在团队和关系图里仍以灰色显示，标着从何时起离线，以及有什么在等它们。停止、启动、移除和其他生物一样可用。关系图不显示它们的输出转发给了谁。
- 这个团队保持原来的 ID、名字和列表位置，哪怕离线的正是它第一部分所在的机器。团队的聊天、频道和关系图显示剩下的部分，照样可以改名、停止。`GET /api/lab/status` 的 `going_on` 给出这类团队的 ID。这期间改的名字、笔记，以及你在频道里标为决定的内容，等机器回来再传过去。
- 团队的频道照常工作，即使团队是在离线那台机器上建起来的：其他成员继续在里面收听和发言，你也能新增、修改、移除频道。
- 你拆开的生物，在它们的机器或主机回来后仍然是拆开的。
- 这类生物的聊天，在浏览器和 ktui 里显示主机副本里已有的内容，并标出内容截至什么时间。副本里没有的，等 worker 回来后显示。
- 它的[珍珠](canvas.md)和对话的记忆也能从副本读，刷新页面后一样。你改过的文字先存在浏览器里，worker 回来后保存。记忆要等它回来才能改；Drive、插件和留给以后对话的记忆只在 worker 上。
- 子代理的聊天记录也能从副本读。它在子代理结束后发一次，排在所有其他内容之后，线路慢时可能要等一阵；还没传到的，等 worker 回来后显示。KohakuTerrarium 版本较旧的 worker 不发。
- 发给它上面生物的频道消息、`group_send` 消息和转发过来的输出，在发送方的机器上排队，等它回来后按顺序送达，每条只送一次。要等多久就等多久，而且落在磁盘上，发送方机器重启也不丢；这种情况下，直接消息和转发的输出在发送方的对话继续后接着投递。生物刚重启、其他机器还没重新开始收听时在频道里说的话，也这样排队。接收方被移除或不再收听时，会告诉发送方。`group_status` 让生物看到自己有几条消息在排队、发给谁。
- 保存的对话列表里，在那台机器上跑过的会标“机器离线”。worker 回来后它们重新运行，它的进程这期间重启过也一样。每个对话跑起来之前，页面显示正在继续，`GET /api/lab/status` 的 `returning` 里列着它。一轮被打断的生物，会带着已经回答出的部分等你点**继续**。如果主机也重启过，这类生物会和主机上的生物一样自己接着做；但 worker 是崩溃或断电的话，仍然要等你点**继续**。你之前停掉的生物保持停止。`kt serve start --no-resume` 同时关掉这两种自动行为。
- 没能恢复的对话会说明原因：首页和历史里；团队里的生物在关系图和聊天里也有（“没能恢复”）。可能自行好转的故障（比如连接断开、文件还开着），会在 5 秒、15 秒、1 分钟、3 分钟、10 分钟后各重试一次，页面写着下次时间。文件夹不见了、文件损坏，或者每次都失败的，等你处理。`重试` 立刻恢复它；被打断的一轮像上面说的那样自己接着做或等你点**继续**。`忽略` 保持原样，之后仍可以从历史里继续。这期间你发给这类生物的消息会一直等着它。

worker 也可能卡死，或者网络不通但连接没有断开。大约一个半心跳周期（7.5 秒）没有任何动静后，读取它上面的生物会以 "machine 'worker-1' does not answer" 结束。worker 发来的任何数据都算有动静，所以慢线路上传很大的响应时会继续等。

只是响应慢的 worker 不会拖住别人。列表、关系图、频道和团队聊天立即打开，显示它上次说的内容，新的内容等它的响应到了再补上。它 20 秒没有任何回应时，名字旁显示“上次得知的状态”。只有必须靠它完成的操作才会等它。

你发给卡死或离线 worker 上的生物或频道的消息不会丢。会有提示说消息在等；worker 恢复响应或回来后，消息按顺序送达一次，即使你已经关了页面。worker 离线时，聊天里它的生物显示“离线”，你的消息停在输入框上方，可以撤回。在大家发现 worker 离线之前你给某个提问的回答，同样排队等着，并且排在你之后写的内容前面生效。还没回答的提问可以立刻回答，浏览器和终端都行：主机替你保存回答，提问上写着回答正在等待，worker 回来前你可以撤回。这类提问也仍然留在**等你决定**以及所有计数和通知里，并标出离线机器的名字。如果对话换到另一台 worker 上继续，消息会送到那边。消息在主机上一直等，主机重启也在，聊天里显示从什么时候开始等。发出时使用你账号当时的权限；删除对话时消息一起删除。worker 上的 KohakuTerrarium 较旧时，卡死时还没送到的内容会丢失。

你不必等它：直接在另一台已连接的 worker 上继续这个对话。从那时起，对话归那台 worker（或主机）。原来那台回来后会停掉自己的副本，并在日志里记下。它独自做过的事会变成同一个对话里的一个分支，即使它的进程中途结束过、对话到那时已经停止，也一样：

- 如果 worker 当时正答到一半，你的提问下面有一行提示（`bay 正在回答这条消息时离线了。`），直到有了回答或说了别的内容。不想等它，就用浏览器里的**在这里重新回答**，或终端里的 `/regen`。
- 如果对话在别处继续过，显示的仍是那条分支。两边分开的位置有一行说明发生了什么（`bay 离线时自己继续过（14:02 到 14:40）：6 条消息。`），并可以跳到另一条分支再跳回来：浏览器里是**显示**和**返回**，终端里用那行给出的 `/branch` 命令。
- 在主机的终端里，`kt resume` 也会列出各台 worker 上的对话和所在机器，并在对应 worker 上继续。worker 离线时会说明。`kt resume NAME --here` 则在主机上继续它，并用一行说明它原来跑在哪台 worker 上。
- 如果之后没人说过话，对话就直接接着 worker 做过的内容往下走，前面同样有那一行。
- 每次离线各有自己的一行和分支，每只生物各算各的。只承载团队一部分的 worker，只带回自己那几只生物的对话。
- 图片和珍珠一起带回来，子代理的聊天记录稍后也到。生物改过的文件留在那台 worker 的目录里，分支末尾会有一条说明告诉生物这件事。那段时间它的 Drive 和记忆留在那台 worker 的记录文件里。

如果这期间对话被合并到别的对话，或者拆开了，就没有唯一一段对话可以挂分支了。这时它会单独成为一个以 worker 命名的已保存对话（`会议记录 (worker-1)`）；KohakuTerrarium 较旧的 worker 也是这样处理。你删掉的对话，什么都不保留。

主机重启影响很小。它在自己的记录目录里记着哪些对话跑在哪台机器上、每台机器最后在线是什么时候，所以当时离线的 worker 显示和之前一样：生物还在各自团队里，离线起始时间不变。主机如果是异常退出，这个时间最多早五分钟。每台 worker 连上后，主机会问它在跑哪些对话、这些对话和其他机器共享哪些频道。主机自己的对话在继续时重新并入团队。保存的记录仍写着它属于哪台 worker，所以两份同时在运行时，另一份会停下，它独自做过的事同样变成分支。

## 几种常见用法

### 把生物挪出你的笔记本

```bash
# Your dev box keeps the dashboard, code editor, terminal.
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# A bigger remote box runs the actual agent.
ssh gpu-box "kt lab-client --host ws://laptop.tailnet:8100 \
                           --token T --name gpu-box \
                           --home-dir ~/.kohakuterrarium-gpu"

# In the page: New session, Run on, gpu-box.
```

<a id="在工作节点上使用-codex"></a>

### 在 worker 上用 Codex

让 worker 有自己的 Codex 登录，就在 worker 上登录：

1. 设置 → **供应商** → 把**管理哪台机器**设为那台 worker。
2. 点 **Codex** 旁边的**登录**。页面显示 worker 那边的网址和验证码，在任何设备上输入验证码即可。
3. 登录信息写进 `<worker --home-dir>/codex-auth.json`。
4. 在那台 worker 上启动任何用 Codex 模型的生物，它会按本机优先的 IdentityCache 取到这个本地 Token。

### 两台笔记本共用对话

两台笔记本都连到运行着 `kt serve start --mode lab-host` 的第三台机器。任意一台的仪表盘都能看到同一份对话列表、同样的生物，并通过主机上那份 worker 记录文件的副本和它们聊天。（记录文件在运行生物的 worker 上，主机存副本。）

### 分布式调试

每台 worker 有自己的文件系统、终端和进程组。`worker-test` 上的生物跑 `pytest`，不会动到你的开发机。主机的 PTY 面板会原样转发它的 stdin、stdout、stderr。

## 检查是否连好

```bash
# On the host
curl http://localhost:8001/api/lab/status          # the workers that are connected, and those away
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # each creature and its machine
```

如果 worker 连上了却看不到它的生物：看 worker 的 stderr。启动阶段的适配器错误多半在 worker 上以 WARNING 级别记录，主机日志里没有。

## 故障排查

| 现象 | 可能原因 |
|---------|--------------|
| 生物跑在了主机上，没去 worker | 请求没带 `on_node`。在**在哪运行**里选那台 worker。配方会整份跑在你选的机器上，不会自动拆到多台。 |
| worker 连上又马上断开 | Token 不一致。主机日志里有一行 `rejecting client: auth failed`。 |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 保存的记录文件没写明是哪只生物。重新启动那只生物。 |
| `The host has no valid Codex login to lend to this machine` | worker 没有自己的 Codex 登录，主机的登录也没有或已过期。在主机上登录（`kt login codex`）后重新选一次模型；或[在 worker 上登录](#在-worker-上用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | worker 自己的登录过期了。在 [worker 上重新登录](#在-worker-上用-codex)。 |
| `worker 'X' is not a connected lab node`（继续对话时） | worker 离线了。用 `kt lab-client …` 重新连上再试。 |
| 用路径形式 `add_creature("./creature/")` 在远程启动失败 | worker 看不到那个路径。要么共享文件系统，要么先用 `studio.deploy.deploy_creature_to_node(...)`。 |

## 参考

- CLI：见 [`kt serve start`](../reference/cli.md) 和 `kt lab-client --help`。
- HTTP API：现有的所有 `/api/sessions/...` 端点都接受 `on_node`（启动生物时是 POST body 字段，身份类路由用 `?node=` 查询参数）。见 [HTTP API 参考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`（本机加各台 worker）、`RemoteTerrariumService`（单台 worker 的句柄）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（worker 端的客户端对象，用来驱动你自己嵌入的 worker）。
- 概念：[多台机器怎么连在一起](../concepts/laboratory.md)：传输格式、对话同步、继续对话的语义、身份模型。
