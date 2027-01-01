---
title: 使用多台机器
summary: 一个团队跨几台电脑：一行命令让别的机器加入这个 KT，选每只生物在哪里运行，以及机器离线时会怎样。
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# 使用多台机器

让你的其他电脑加入这个 KT，每只生物就在它的活所在的地方运行：有显卡的那台、存着文件的笔记本、服务器、手机。它们还是同一个对话里的一个团队：频道、回答、团队工具和 Drive 在机器之间传递，全部在一个页面上看和指挥。

加入进来的电脑有它自己的一套 KT。下面两页对那边的要求更少：

- [在服务器或容器里工作](work-elsewhere.md)：那边只有命令和文件，什么都不用装，生物留在这里。
- [在外面使用](use-from-outside.md)：在另一台设备上打开这个 KT 的页面。

在写给管理员的文字里，被别人加入的那台电脑叫**主机**（host），加入进来的叫 **worker**，合起来叫**实验室**（laboratory）。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| [用 SSH 添加服务器](#添加一台用-ssh-连得上的服务器) | 设置 → **机器** → **用 SSH 连得上的服务器** → **添加** | `/machines` → **加一台机器** → **用 SSH 添加服务器** | `kt machine add 用户名@服务器` |
| 让别的机器加入 | 设置 → **机器** → **让别的机器加入** | `/machines` | 在第一台机器上运行 `kt serve start --mode lab-host` |
| 把一台机器加进来 | 设置 → **机器** → **复制命令** | `/machines` → **加一台机器** → **从这个网络加一台** 会给出要运行的那一行 | 在第二台机器上运行 `kt lab-client` |
| [让别的网络里的电脑加入](#让别的网络里的电脑加入) | 设置 → **机器** → **从别的网络** → **打开** | `/machines` → **加一台机器** → **从别的网络加一台** | `kt serve tunnel --machines` |
| 从别的网络加入 | 在那台电脑上：设置 → **机器** → **加入别的 KohakuTerrarium** | | 在那台电脑上运行 `kt join <地址> <配对码>` |
| 彻底移除这样一台电脑 | 设置 → **机器** → 它那一行的 **移除** | `/machines` → **更改连接** | `kt serve tunnel remove <id>` |
| 在那台机器上启动生物 | **新对话** → **在哪运行** | | |
| 把那边的一只生物加进对话 | **添加到对话** → **生物** | 关系图页面 → `a` | |
| 给它单独配密钥 | 设置 → **供应商** → **管理哪台机器** | | 在那台机器上用它的 `KT_CONFIG_DIR` 运行 `kt login` |
| [断开它](#断开一台机器) | 设置 → **机器** → 那台机器的菜单 | `/machines` → **更改连接** | 在那台机器上按 Ctrl+C |
| 重新连接它 | 设置 → **机器** → 它那一行 → **重新连接** | `/machines` → **更改连接** | 在 worker 的终端按 Enter，或在那里运行 `kt service join` |
| 封禁它 | 设置 → **机器** → 那台机器的菜单 | | |
| 让被封禁的机器重新加入 | 设置 → **机器** → 它那一行 → **解除封禁** | | |

有别的机器连着时，才会出现**在哪运行**（**添加生物**里叫**运行位置**）和**管理哪台机器**。

## 什么时候用

- 生物需要另一台电脑才有的东西：显卡、大内存、文件、某个程序、某个网络。
- 它做的事不能碰到你正在用的电脑：放到虚拟机、旧笔记本、服务器上。
- 你自己的电脑关机时活还得继续：让服务器当主机，或者让生物跑在服务器上。
- 某台机器有自己的登录，比如另一份 ChatGPT 订阅。没有自己登录的机器会借用[主机的登录](#每台-worker-自己的供应商登录)。

只有一台电脑的话，这些都用不上。

## 哪种电脑用哪种方法

- **用 `ssh 用户名@服务器` 连得上的服务器**：[用这个 SSH 登录就能添加](#添加一台用-ssh-连得上的服务器)。不管服务器在哪里，那边什么都不用做。
- **自己网络里的电脑**：在那台电脑上运行一行命令[加入](#在页面上让机器加入)。
- **外面的电脑，没有 SSH**：[通过隧道配对](#让别的网络里的电脑加入)，这里运行 `kt serve tunnel --machines`，那里运行 `kt join <地址> <配对码>`。

## 添加一台用 SSH 连得上的服务器

设置 → **机器** → **用 SSH 连得上的服务器**：输入你平时给 `ssh` 的内容，例如 `dev@vps.example` 或 SSH 配置里的名称，点**添加**。在终端里（KT 要正在运行）：

```bash
kt machine add dev@vps.example
```

一两分钟后，这台服务器就是这个 KT 的机器，**新对话** → **在哪运行**里会列出它。其余的都由 KT 自己完成：

1. 用你自己的 `ssh` 登录，所以你的密钥、agent、SSH 配置和跳板机都有效。这台电脑第一次连接的服务器会显示一次指纹：核对后点**确认是这台**。KT 不问密码，也不保存密码；服务器要密码时，[运行一行命令](#会问密码的服务器)就好。
2. 看看那里有没有 KT。你原来装的 KT 能用就直接用；没有的话，KT 会装在自己的文件夹里（大约占 700 MB），用自己的 Python，不动那里其他的 Python，也不需要管理员权限。服务器没有互联网时，库由这台电脑传过去。
3. 在那里启动 KT，并从 SSH 连接里面接上。两边都不用开端口，服务器上的其他用户无法加入，也偷看不到内容。

**连接断开时**（笔记本睡眠、换网络、这里的 KT 重启），KT 会自己接回去，那里的生物[这段时间照常工作](#worker-离线时)。只要还有生物在回答、命令还在运行、终端还开着，或有 Drive 或定时器在进行，那里的 KT 就会一直留着，不管连接断了多久。没有任何工作，而且 24 小时都没等到这个 KT（服务器睡眠的时间不算），它才会结束，等这个 KT 回来时再启动。要改时长，在它文件夹的 `client.yaml` 里设 `ends_without_host_hours`。

**KT 放在那里的东西**全在 `~/.local/share/kohakuterrarium`，页面上会显示文件夹和大小。主目录空间小的话，在**更多**里指定别的文件夹，或用 `kt machine add dev@vps.example --folder /scratch/dev`。安装时需要 1 GB 的空间。

**移除**时会问那里的 KT 要不要一起删：**移除，连同那里的 KT**会结束工作并删除那个文件夹；**只在这里移除**会结束工作，文件留着。在终端里是 `kt machine remove NAME`，加上 `--keep` 就是后者。删除那里的 KT 之前，它会先把这里还没有的内容传过来，你断开过连接的服务器也一样。传不过来时，KT 会告诉你，而且不会删除那里的任何东西，除非你同意失去那些内容（`--anyway`）。

- **遇到问题时**，那一行会说明原因和该怎么做，例如没有合用的密钥、空间不够、没有适合那种处理器的版本。点**再试一次**会立刻重试；会自己好的问题，KT 会自己再试。
- **同一个名称后面有好几个登录节点**，而且共用主目录时：KT 记得 worker 在哪一台上运行，会连到那一台，不会另外再启动一个。那一台关机时，大约两分钟后会在另一台上继续。
- **两边的 KT 版本**可以不同。那里的 KT 会在下次启动时更新。
- **有用户账号时**，只有管理员能添加服务器，因为用的是运行 KT 的那台电脑的 SSH 登录。在**更多**里可以选这台机器属于谁。
- 服务器需要是 Linux 或 macOS（x86-64 或 ARM）。Windows 和 Alpine Linux 请用其他方法。
- 这些连接由一个 KT 负责。用同一个配置文件夹的第二个 KT（包括在共用这个文件夹的另一台电脑上）会告诉你这件事，等第一个结束后接手。

### 会问密码的服务器

KT 要自己登录，所以需要 SSH 密钥。服务器目前只收密码时，那一行会显示一条命令，请在运行 KT 的那台电脑的终端里运行：

```bash
kt machine add dev@vps.example
```

它会先说明要做什么：用你已有的一把没有密码短语的密钥，没有的话就创建一把新的（`~/.ssh/id_ed25519`），再把公钥加到服务器的 `~/.ssh/authorized_keys`。`ssh` 会问一次密码，KT 看不到。你原有的密钥都不会被换掉。之后 KT 会自己继续，页面也会跟着更新。在 Windows 上做法一样。

**每次登录都要密码或两步验证的服务器**，就算有密钥也没办法这样一直连着，除非你自己有一个登录一直开着（SSH 配置的 `ControlMaster` 和 `ControlPersist`，Windows 没有）。请在服务器上安装 KT，[用 `kt join` 加入](#让别的网络里的电脑加入)。

只想在服务器上运行命令和使用文件、不想在那里放 KT 的话，见[在服务器或容器里工作](work-elsewhere.md)。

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

用 `--mode lab-host` 启动的 KT，会按启动参数一直开着，直到去掉这些参数重启；这时页面上没有这个开关。

## 让别的网络里的电脑加入

公司里的笔记本、机房里的服务器、朋友的电脑，都能经 KT 开的隧道加入。做法和配对手机一样：一个只能用一次的配对码，核对一组数字，点一下允许。

**在这台电脑上**

1. 设置 → **机器** → **从别的网络**，在某个方式旁边点 **打开**。这些方式和[给手机用的](use-from-outside.md#连接方式)是同一批，设置方法也一样：临时的 Cloudflare 网址（实验功能）、你在 Cloudflare 上的自有域名，或 ngrok。
2. **加一台电脑** 会给出一条带地址和配对码的命令。配对码 5 分钟内有效，只能用于一台电脑。

**在另一台电脑上**（要先装好 KT）

3. 运行 `kt join <地址> <配对码>`，或者在它的 设置 → **机器** → **加入别的 KohakuTerrarium** 里填这两样。它会显示一组数字。
4. 这边弹出的询问里应该是同一组数字，点 **数字相同，允许**。数字用来确认发请求的是你那台电脑，光有配对码的另一台电脑对不上。隧道公司读得到线路上的内容，它在配对那一刻有没有动过手脚，这个数字看不出来。

之后它就为这个 KT 工作了。和 `kt client` 一样，它在运行命令的那个终端里干活，单独运行 `kt client` 就能再启动它。勾上 **每次登录那台电脑时，自己连回来**，命令末尾会带上 `--at-login`：那台电脑改在后台运行，[每次登录都自动启动](#登录时自动启动-worker)。用另一台电脑的页面加入的话，它直接在后台运行，它那一行有个开关可以设成登录时启动。

**加入后能做什么。** 这个 KT 的生物在另一台电脑上运行，用那里的文件和程序；能用这个 KT 的人可以在那边打开终端。这台电脑会把这些生物的对话和[它们需要的模型登录](#每台-worker-自己的供应商登录)发过去。

**这个地址能做什么。** 只有配对过的电脑进得来，而且只能为这个 KT 干活。网页和它的 API 在那里打不开，家庭网络的通行码在那里也不认。给手机开的地址，要在这里也打开这个方式，电脑才加得进来；两边用同一个方式时共用一个地址。可以同时打开几种方式，也能单独关掉某一种；电脑一直用加入时的那个地址。传输内容经过 Cloudflare 或 ngrok，它们读得到。

**地址变了怎么办。** 只要地址不变，电脑会用自己存着的密钥，断线或重启后自己回来。用你自己的域名或 ngrok，什么都不用做：KT 启动时这个方式也会自动再打开。临时网址每次打开都换新的，KT 重启后要有人去打开一次。这时电脑需要新地址，不用重新配对：在那边运行 `kt join <新地址>`，或在它页面的 设置 → **机器** 那一行点 **新地址…**。它页面上那一行和 `kt join` 会写着从什么时候起连不上这个 KT，以及新地址在哪里看。这边的 **你的机器** 里，还在找旧地址的电脑下面都写着这条命令。另一台电脑先确认应答的是同一个 KT，才出示自己的密钥。它上面的生物这段时间照常干活。

**踢掉一台。** 在 **你的机器** 里点它那一行的 **移除**（比如笔记本丢了）：连接立刻断开，那台电脑当时开着还是关着，都回不来了。其他电脑不受影响。它上面生物的对话还在它的硬盘上，正在运行的 worker 内存里还有借给它的登录信息：电脑丢了的话，供应商的密钥也要换掉。它要是还用现在这个通行码加入过，在你家网络里仍然进得来：KT 会当场告诉你，并给一个换新通行码的按钮。

**退出。** 在另一台电脑上点页面里的 **退出**，或运行 `kt join --leave`。两边都会解除配对。装着对话的文件夹会留着，里面有一把密钥，以后用新的配对码重新加入时，靠它拿回原来的名称。如果当时连不上这个 KT，那台电脑会提示你：请在这边也点 **移除**，否则拿到那个文件夹的人还能用那把密钥进来。

- 一台电脑可以同时为几个 KT 工作：分别加入就行，每个 KT 在那边有自己的文件夹。
- 开了用户账号的话，由管理员配对电脑。电脑归点允许的那个账号，或 **谁的机器** 里选的账号；账号删除时它也一起移除。
- 配对过的电脑只有一个名称，在这边取定。这个 KT 里别的机器用过的名称不会再给出去，因为那些对话记在它名下：新来的会叫 `laptop-2`。同一台电脑重新配对时，名称不变。
- 用通行码加入的机器照旧。在自己的网络里不需要配对。
- [断开连接](#断开一台机器)和 **封禁** 对它们同样有效。
- 两台电脑都要是带这个功能的 KohakuTerrarium；旧版主机会拒绝连接。
- 这个方式开着时，设置 → **安全检查** 会列出来。

<a id="在工作节点上生成生物"></a>

## 在 worker 上启动生物

**在页面上。** **新对话** → **在哪运行**列出这台电脑和已连接的机器。选一台，再选生物和它的工作目录；**浏览…** 列出那台机器上的文件夹。可选的生物包括那边装好的和这个 KT 有的：那边缺什么，启动时一起带过去，扩展包按这边的版本装过去，来自文件夹的生物原样发过去。进行中的对话里，**添加生物**也能选机器（**运行位置**）；新生物通过对话里已有的频道加入，或者新建一个 `team` 频道。

**在 ktui 里。** 在关系图页面按 `a`，先问新生物在哪里运行，再问是哪一只、用那边的哪个文件夹。

**由生物来开。** `group_add_node` 接受 `machine`，生物可以把帮手启动在合适的机器上。跑在 worker 上的生物，帮手也开在 worker 上，绝不开在主机上。

**直接在那台机器上**装包和别处一样，`kt install @kt-biome`；worker 带了 `--home-dir` 的话，用同样的 `KT_CONFIG_DIR`。资源库里的机器列表可以从这边装。生物的模型需要某个扩展包而它所在的机器没有时，聊天里会指出是哪个扩展包，并给一个按钮。

别的机器上的对话，在网页、手机和 ktui 里和本机的一样操作：改名、置顶、搜索、导出，移到那台机器上的另一个项目，或者从中间接出一个新对话（新对话也在那台机器上启动）。跨多台机器的团队在所有机器上是同一个名字，归在它本机那部分所在的项目下；这种团队不能移到别的项目，也不能从中间接出新对话。

从这种团队移除的生物，记录留在团队的对话里，和只用一台机器时一样：列表和搜索里都只有这一个对话，它做过的事可以在已离开的生物那里读到。删除这个对话，它在每台机器上的记录也一起删，点 **恢复** 会一起回来。继续团队时不会再启动它。每只这样的生物在它那台机器上有自己的一个文件，主机上有一份副本；短任务大约各 60 KB，对话保留多久就保留多久。

## 每台 worker 自己的供应商登录

设置 → **供应商** 里有一个**管理哪台机器**下拉框，选你要编辑哪个节点的凭据存储。

- **这台电脑**：密钥和 Codex Token 存在主机上（lab-host 进程的 `--home-dir`）。
- **某台 worker**：密钥和 Codex 登录经 Lab APP 发到那台 worker，由它写进自己的 `--home-dir`。登录 [Codex](#在-worker-上用-codex) 时，页面显示的是 worker 那边的网址和验证码。

查找顺序是先本机：`worker-gpu-1` 上的生物需要 OpenAI 密钥时，依次找

1. `worker-gpu-1` 的 `<--home-dir>/api_keys.yaml`
2. worker 上的环境变量 `OPENAI_API_KEY`
3. 主机的身份存储（经 Lab APP 的 `studio.identity` 命名空间），只有前两处都没有时才查。主机有[多个密钥](models-and-keys.md#一家供应商用多个密钥)时会连同顺序全部给它，哪些在休息或用完了，两台机器都知道。

主机在这台 worker 上启动生物、应用配方、继续对话或切换模型时，会把登录借给它：借的是这些地方写到的模型的登录，子代理和压缩用的模型也算在内。生物的配置文件放在 worker 上、主机读不到时，就按 worker 的请求借，最多八个。默认模型和压缩模型的登录是所有生物共用的：启动过生物的 worker 就能拿到，模型是后来才选的也一样。没有指定模型的生物用 worker 的默认模型，worker 没有默认模型就用主机的。

借给过 worker 的登录，它随时可以再要，所以用自己模型的子代理过几个小时再启动也没问题。你在主机上删除或修改的密钥，worker 会在借出至少 30 秒后、下一次用它时换掉。

Codex 登录只借出访问 Token，不带刷新 Token；过期后 worker 向主机要新的。worker 重启后，要再启动一只生物或重新选一次模型，才会重新借到。想让 worker 不依赖主机，就在 worker 上登录 Codex。

worker 只能向主机要运行生物所需的东西，向其他 worker 只能要频道消息。worker 上的生物可以让主机在另一台 worker 上创建帮手，但不能在主机本机上创建。

## 对每台机器都有效的设置

生物改东西前要不要先问（包括**所有对话都不再问**），以及一只生物下面最多能有多少帮手，是整个 KT 的设置。它们存在主机上，改动后每台 worker 一两秒内跟上；worker 离线期间沿用最后一次收到的值。worker 那台电脑上的同名设置，只对在那里单独运行的 KohakuTerrarium 有效。在 worker 上某只生物的确认卡片里点“所有对话都不再问”，所有机器都生效。你[给单只生物选的](asking-before-changes.md#单独设置一只生物)只对那只有效，不管它跑在哪台机器上。主机或 worker 的 KohakuTerrarium 较旧时，worker 用自己电脑上的设置。

## worker 离线时

机器断线后，它的生物照常干活，机器自己重新加入。在那之前：

| | 离线期间 |
|---|---|
| 它的生物 | 仍在列表和关系图里，灰色显示，标着从什么时候起离线。团队的其他成员和频道照常工作。 |
| 它们的聊天记录、珍珠和记忆 | 能读到所标时间为止的内容。你改过的珍珠先存在浏览器里，之后保存；记忆要等机器回来才能改。 |
| 你或其他生物发给它们的消息 | 在磁盘上排队，按顺序送达，每条一次。送达之前你可以撤回自己发的。 |
| 它们的提问 | 可以马上回答，回答同样排队等着。 |
| 停止、暂停、移除、结束 | 对团队立即生效，机器回来时在那边执行。**继续运行**可以撤销。 |

卡死的机器，大约 7.5 秒没有任何动静后按同样方式处理。只是响应慢的机器不拖累别人：列表显示它上次说的内容，20 秒后名字旁出现“上次得知的状态”。

**不等它。** 在另一台已连接的机器上继续这个对话：在页面上操作，或在主机上运行 `kt resume NAME --here`。从那时起对话归那台机器。原来那台回来后停掉自己的副本，它独自做过的事成为同一个对话里的一个分支。两边分开的位置有一行说明（`bay 离线期间自己继续运行过（14:02 至 14:40）：6 条消息。`），带**显示**和**返回**，终端里用 `/branch` 命令。它改过的文件留在那台机器的文件夹里；图片和珍珠会带过来。如果这期间对话被合并或拆分过，那段内容改为单独存成一个以机器命名的对话。

**机器回来后**，它的对话接着运行，机器或主机重启过也一样。在那边被打断的一轮等你点**继续**。没能恢复的对话会在首页、历史和聊天里说明原因，带**重试**；`kt serve start --no-resume` 关掉自动恢复。

机器之间具体怎么处理，见[概念 → 节点离线时](../concepts/laboratory.md#节点离线时)。

## 断开一台机器

**断开连接**之后，那台机器会一直离线，直到有人要它回来。任何一边重启都不会改变这一点。

- **在那台机器上**，生物会继续做手头的事。worker 的终端会说明连接被断开，以及是哪台主机断开的。
- **在这里**，机器显示为已断开，它的生物显示为离线。你发给它们的消息会先留着，它们的问题也一样。
- **要它回来**，在这里点**重新连接**：worker 每隔几秒会问一次能不能回来。也可以在那台机器上重新加入：在 worker 的终端按 Enter；worker 在后台运行时，用 `kt service join`。手机的话，把**让这部手机替电脑工作**关闭再打开。通行码不变。
- 离线机器的菜单里有**从列表移除**：它会从列表消失，下次连接时再出现，对话都会保留。已断开的机器移除后，只能在那台机器上重新连接。
- **封禁**更严格：不管那边怎么做都无法加入，直到你解除封禁。
- 还在运行 KohakuTerrarium 2 的 worker 不认识这个指示，过一会儿就会自己连回来。菜单里会说明。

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
- 日志写在目录里的 `at-login/worker.log`。启动失败或被主机拒绝时，5 秒后重启，之后每次等待时间翻倍，最长 10 分钟。
- KohakuTerrarium 升级后，启动的是新版本。安装时用的 Python 不在了的话，`status` 和设置页会提示，重新安装一次即可。
- 更换配对 Token 时，已连接且设置了登录时启动的 worker 会拿到新的。其他 worker 要带上新 Token 重新运行 `install`。你自己指定给主机的 Token 在主机重启后会重新生效，所以更换出来的 Token 不会传给 worker。

Windows 把启动项放在当前用户的 `Run` 注册表项里，系统的启动应用列表里显示为 **KohakuTerrarium worker**（如果 KT 是用 pip 直接装进 Python、没有用虚拟环境，则显示为 **pythonw**），可以在那里关掉。macOS 放在 `~/Library/LaunchAgents`；在 macOS 的“登录项”里关掉也有效，但 `status` 和设置页仍显示为开启。Linux 上它是当前用户的一个 systemd unit，位于 `~/.config/systemd/user`，用 `systemctl --user disable` 关掉。这要求你是自己登录进来的（在屏幕前或通过 ssh，`su` 切过来的不行），容器里没有这个功能。

在 Linux 上，同一条命令加 `sudo` 则会安装[整台电脑的 unit](deployment-systemd.md)。它开机启动，在 `/var/lib` 下有自己的目录。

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

## 机器之间的加密

主机的端口本身不加密。两台电脑之间用 `ws://`，同一网络路径上的其他人就能看到传输内容：Token、对话内容，以及主机借出的模型登录信息。这种连接照样能用；主机和 worker 会在日志里记一条警告，设置页把这台机器列为开放项，`GET /api/lab/status` 里它那一行是 `private: false`。[Cloudflare 和 ngrok](#让别的网络里的电脑加入) 给的地址，加密只到那家公司为止。

在同一台电脑上、在 VPN 里、或走 SSH 隧道时则无所谓。其他情况请按[反向代理部署](deployment-reverse-proxy.md)在主机前面加 TLS，让 worker 用 `wss://` 地址。KohakuTerrarium 分不出 VPN 和普通网络，所以警告仍会显示。

## 版本和时钟

主机和 worker 的 KohakuTerrarium 版本可以不一样。决定能否连接的只有 laboratory 版本，这是单独的一个编号：worker 的可以和主机相同或更低。更高的会被拒绝，提示 "the host is older than this machine: update KohakuTerrarium on the host"。所以升级时先升级主机。主机上的设置 → **机器** 会列出因为这个原因没能加入的机器。`GET /api/lab/status` 返回主机和每台已连接 worker 的 `lab_version` 和 `kt_version`。

各台机器的时钟可以不一致。主机会测出每台 worker 的时钟和自己差多少；对话列表，以及模型服务没有响应时下次重试的时间，都按主机的时间算。差一分钟或更多时，设置 → **机器** 会在那台机器旁说明，`GET /api/lab/status` 的 `clock_ahead` 给出秒数。对话记录里的时间仍是写入它的那台机器的时间。

还在运行 KohakuTerrarium 2 的 worker 可以连上，它的对话也能查看，但要等那台机器升级 KohakuTerrarium 之后，上面的生物才会回应。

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

## 用 HTTP API

所有涉及对话和拓扑的端点，新建生物时都接受 `on_node`；生物建好之后，针对单只生物的操作按它登记的所在机器自动路由。

```bash
# Spawn a recipe-defined creature on worker-gpu-1
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

不带 `on_node`，或写 `_host`，生物在主机上运行。`config_path` 是 worker 上的绝对路径，或者 `@kt-biome/creatures/general` 这样的扩展包引用，由 worker 用自己装的扩展包解析；只有这个 KT 有的扩展包会先装过去，前提是账号有权安装包。`POST /api/registry/bring` 带上 `name` 和 `on_node` 就只做这一步。`GET /api/configs/creatures?on_node=<worker>` 返回某一台机器的列表：`from_here` 标记来自这个 KT 的项，`installs` 是启动时会安装的扩展包名。

## 用 Python

Python 这边有两套接口，看你在做哪种东西：

<a id="a-你身处运行中的-kt-serve-start---mode-lab-host-内部"></a>

### A) 代码跑在 `kt serve start --mode lab-host` 进程里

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

### B) 把 lab-host 嵌进自己的 Python 程序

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

生物依赖的东西会一起发过去：`base_config` 指向的文件夹、它的配置里写到的文件，不管在本机哪个位置。已安装的扩展包（`@package/...`）不会发：worker 上要自己装。超过 512 KB 的文件发不了，错误信息会指出是哪个。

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

*生态瓶*（多只生物组成的团队）可以用跨节点频道跨越多台 worker。配方整份跑在你选的机器上：Studio 的**在哪运行**选择器（或 `apply_recipe(..., on_node="worker-1")`）会把整份配方部署到一台已连接的 worker 上，对话记录也由它保存。配方里的生物和写到的文件会一起带过去，放在配方文件夹旁边的也一样（`base_config: ../moss`）。同一份配方可以在多台 worker 上跑：一个生物 ID 同一时间只在一台 worker 上使用，所以第二个团队拿到带编号的 ID（`coder_2`）。要把一个生态瓶拆到多台 worker 上，得在代码里手动搭拓扑：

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
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | 保存的记录文件没写明是哪只生物。重启那只生物。 |
| `The host has no valid Codex login to lend to this machine` | worker 没有自己的 Codex 登录，主机的登录也没有或已过期。在主机上登录（`kt login codex`）后重新选一次模型；或[在 worker 上登录](#在-worker-上用-codex)。 |
| `Codex subscription login expired. Run: kt login codex` | worker 自己的登录过期了。在 [worker 上重新登录](#在-worker-上用-codex)。 |
| `kt join` 说这个地址没有响应 | 临时网址重新打开后换了新的。主机的页面上写着现在的地址。 |
| `kt join` 说那里是另一个 KohakuTerrarium | 这个地址是别的 KT 的。到这台电脑配对的那台主机上重新复制。 |
| `worker 'X' is not a connected lab node`（继续对话时） | worker 离线了。用 `kt lab-client …` 重新连上再试。 |
| 用路径形式 `add_creature("./creature/")` 在远程启动失败 | worker 看不到那个路径。要么共享文件系统，要么先用 `studio.deploy.deploy_creature_to_node(...)`。 |

## 参考

- CLI：见 [`kt serve start`](../reference/cli.md) 和 `kt lab-client --help`。
- HTTP API：现有的所有 `/api/sessions/...` 端点都接受 `on_node`（启动生物时是 POST body 字段，身份类路由用 `?node=` 查询参数）。见 [HTTP API 参考](../reference/http.md)。
- Python：`kohakuterrarium.terrarium.MultiNodeTerrariumService`（本机加各台 worker）、`RemoteTerrariumService`（单台 worker 的句柄）、`kohakuterrarium.laboratory._internal.client.ClientConnector`（worker 端的客户端对象，用来驱动你自己嵌入的 worker）。
- 概念：[多台机器怎么连在一起](../concepts/laboratory.md)：传输格式、对话同步、继续对话的语义、身份模型。
