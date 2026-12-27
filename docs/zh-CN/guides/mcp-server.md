---
title: MCP 服务器
summary: 在一个统一的 MCP 端点上注册多个工作区，让外部客户端连上来，管理工具任务，需要时还能把任务委派给本地的生物或子代理。
tags:
  - guides
  - mcp
  - deployment
---

# MCP 服务器

有了 MCP 服务器，外部的 MCP 客户端就能在这台机器上注册过的工作区里使用 KT 的能力。客户端可以直接调用文件和命令工具，也可以把任务委派给本地的生物或一次性子代理。只用直接工具时，不会创建生物，也不会启动本地模型。

每个 KT 配置环境里，`kt mcp-serve` 管一个**统一端点**：一个后台进程、一个带认证的 Streamable HTTP 端点，外加一条可选的、由 KT 托管的 ngrok 或 Cloudflare 隧道。你在端点上注册一个或多个工作区，客户端用 `workspace_id` 指定要操作哪个目录。这一页讲的是“让外部客户端调用 KT”；要让生物去调用别的 MCP 服务器，看 [MCP 客户端配置](mcp.md)。

> **开放之前先想清楚给了多大权限。** 默认工具能写文件、执行命令。工作区只是默认的执行目录，**不是沙箱**。完整的连接 URL 里带着访问密钥，拿到它就能访问这个端点上**所有已注册的工作区**，要像密码、凭据一样保管。详见[访问与隔离边界](#访问与隔离边界)。

想在网页版 ChatGPT 里使用这台电脑，照着[连接 ChatGPT](#连接-chatgpt) 做。其他情况的第一次使用，从[首次设置](#首次设置)开始。已经连通了，直接看[注册与管理工作区](#注册与管理工作区)、[调用工具与管理任务](#调用工具与管理任务)、[自定义直接工具与插件](#自定义直接工具与插件)或[委派给本地生物或子代理](#委派给本地生物或子代理)。从以前“每个工作区一个端点”的版本升级，看[从旧版按工作区端点迁移](#从旧版按工作区端点迁移)。连不上或运行不正常，看[故障排查](#故障排查)。

## 在哪里设置

网页上点按钮也能做同样的事，而且每个 Agent 单独登录：[让 Agent 使用这台电脑](use-from-outside.md#让-agent-使用这台电脑)。反过来，让生物调用某个 MCP 服务器的工具，见 [MCP](mcp.md)。

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 给当前目录开一个临时网址 | | | `kt mcp-serve start`、`start --temporary` |
| 做设置、换接入方式 | | | `kt mcp-serve setup` |
| 启动、停止、看状态 | | | `kt mcp-serve start`、`stop`、`restart`、`status` |
| 取连接 URL、换掉其中的密钥 | | | `kt mcp-serve url`、`rotate` |
| 添加或移除工作区 | | | `kt mcp-serve workspace` |

## 连接 ChatGPT

网页版 ChatGPT 要通过一个公开的 HTTPS 网址才能连到这台电脑。先用临时网址试试：不用账号，也不用设置。要天天用，就换成[固定网址](#日常使用固定网址)，或者用不需要公开网址的 [OpenAI 自家隧道](#不用公开网址openai-自家的隧道)。其他接入方式见[准备条件与接入模式](#准备条件与接入模式)。

### 先试一下：临时网址

进到想让 ChatGPT 干活的目录：

```powershell
cd ./my-project
kt mcp-serve start
```

它会在 Cloudflare 上开一个临时网址，把这个目录注册为工作区，等网址连上了，再打印出完整 URL 供你粘贴。第一次运行时，KT 会从 GitHub 下载 Cloudflare 的程序 `cloudflared`，并校验它的指纹。电脑上已经装了 `cloudflared` 的话，就直接用现成的。

URL 长这样：`https://four-random-words-here.trycloudflare.com/mcp/<secret>`。**每次启动，网址和密钥都会换新的**；执行 `kt mcp-serve restart` 之后、`cloudflared` 不得不自己重启时也一样。换了之后要到 ChatGPT 里把 URL 换掉，当前的 URL 用 `kt mcp-serve url` 查看。Cloudflare 不保证这种网址一直可用。

这些都不会保存。已经设置好别的接入方式时，也可以另外开一个临时网址，原来的设置不动：

```powershell
kt mcp-serve start --temporary
```

### 在 ChatGPT 中

1. 打开[插件](https://chatgpt.com/plugins)，点加号按钮，再选 **Add custom MCP server**。
2. 起个名字。在 **Connection** 下，把命令行打印的完整 URL 粘贴到 **Server URL**。认证方式选 **No authentication**：密钥已经在 URL 里了。
3. 看完警告，勾选 **I understand and want to continue**，再点 **Create as a plugin**，然后安装这个插件。
4. 开一个对话，在输入框里输入 `@`，选中这个插件，然后提要求，比如：“调用 `workspaces`，然后给我看 `my-project` 的 `tree`。”

OpenAI 时不时会改这些菜单，最新步骤以[他们的文档](https://developers.openai.com/api/docs/guides/custom-mcp-server)为准。如果是公司的 ChatGPT 工作区，能不能添加服务器由管理员决定。

谁拿到这个 URL，谁就能在这台电脑上读写文件、执行命令，注册目录之外的也行，所以要像密码一样保管。默认情况下，ChatGPT 用可能改动东西的工具之前会先问你。电脑开着、服务器在运行，连接才能用：电脑重启后要再执行一次 `kt mcp-serve start`；用固定网址的话 URL 不变。如果 KT 网页的[在外面使用](use-from-outside.md)里也开着同一个固定网址，看[两个程序用同一个网址](#两个程序用同一个网址)。

### 日常使用：固定网址

下面用 ngrok，它的免费套餐给每个账号一个固定网址。如果你在 Cloudflare 有自己的域名，看 [Cloudflare 本地管理隧道](#cloudflare-本地管理隧道)。

1. [安装 ngrok](https://ngrok.com/download)，注册账号，把[你的 authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) 存到这台电脑上：

   ```powershell
   ngrok config add-authtoken YOUR_AUTHTOKEN
   ```

2. 在 [Domains](https://dashboard.ngrok.com/domains) 里找到你的固定网址，长得像 `your-name.ngrok-free.dev`。
3. 告诉 KT 走哪种接入方式。模式是 `ngrok`，origin 就是这个网址前面加 `https://`，后面什么都不带。ngrok 由 KT 自己启动，不用执行 `ngrok http`：

   ```powershell
   kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-name.ngrok-free.dev
   ```

   如果提示 `找不到程序 ngrok`，加上 `--ngrok-bin`，后面写这个程序的完整路径。

4. 进到想让 ChatGPT 干活的目录，注册、启动，再打印连接 URL：

   ```powershell
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   kt mcp-serve url
   ```

   `start` 打印出 `从外面能连到: 是` 就说明就绪了；没有的话看[故障排查](#故障排查)。URL 长这样：`https://your-name.ngrok-free.dev/mcp/<secret>`。

然后照[在 ChatGPT 中](#在-chatgpt-中)的步骤添加。

### 不用公开网址：OpenAI 自家的隧道

OpenAI 的 [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) 能让 ChatGPT 连到这台电脑，不需要公开网址，也不需要 ngrok。它的程序 `tunnel-client` 在本机运行，从 OpenAI 那边把请求拉过来。

> **还没用真实的 OpenAI 账号试过。** 这个模式是用 OpenAI 的程序加一个模拟服务测试的。

开始之前，OpenAI 那边要备齐这些：

- 一个能用隧道的 OpenAI Platform 组织（个人账号自带一个）：创建隧道要有 **Read** 和 **Manage** 权限，运行隧道要有 **Read** 和 **Use** 权限。
- 一条在 [Tunnels](https://platform.openai.com/settings/organization/tunnels) 里建好的隧道，并关联到你用的 ChatGPT 工作区。记下它的 ID，形如 `tunnel_…`。
- 一个带隧道 **Read** 和 **Use** 权限的 [API 密钥](https://platform.openai.com/settings/organization/api-keys)。
- 在 ChatGPT 里添加自己的 MCP 服务器的权限。

然后：

1. 按你的系统下载 [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) 并解压。KT 不会替你下载。
2. 用文本编辑器把 API 密钥单独存成一个文件，比如 `openai.key`。KT 只记这个文件的路径。
3. 设置这个模式，注册想让 ChatGPT 干活的目录，然后启动：

   ```powershell
   kt mcp-serve setup --non-interactive --mode openai --openai-tunnel-id tunnel_0123456789abcdef0123456789abcdef --openai-key-file ./openai.key --tunnel-client-bin ./tunnel-client
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   ```

   `tunnel-client` 既连上了本机服务器、又连上了 OpenAI，`start` 才算就绪；否则它会说明原因，比如 OpenAI 拒绝了密钥。如果提示 `tunnel-client` 没有响应，先在终端里手动运行一次这个程序：macOS 可能会先问你是否允许它运行。
4. 在 ChatGPT 里照[在 ChatGPT 中](#在-chatgpt-中)的步骤做，只有一处不同：**Connection** 下选 **Tunnel**，再选你的隧道，或者粘贴它的 ID。这里没有 URL 可粘贴；`kt mcp-serve url` 会再显示一次这个 ID。

在隧道关联的组织和工作区里，能用这条隧道的人就能用这些工具，所以只关联你自己的。OpenAI 在 120 秒后结束请求，单个请求上限 10 MiB：耗时长的命令放到后台跑，见[后台执行、查询与等待](#后台执行查询与等待)。

## 首次设置

### 准备条件与接入模式

装一个带 `kt mcp-serve` 的 KT 版本，再选一种接入模式。除了 `cloudflare-quick` 和 `openai`，其他模式都要你自己备好一个稳定的公开 HTTPS 入口：

| 模式 | 你要准备什么 | KT 负责什么 |
| --- | --- | --- |
| `cloudflare-quick` | 什么都不用，适合试用。给一个[临时网址](#先试一下临时网址)，每次启动都换 | 问过你之后下载 `cloudflared`，负责启动、监督和回收 |
| `ngrok` | 装好并完成认证的 ngrok、一个账号、一个固定 HTTPS 域名 | 启动、监督和回收 ngrok 隧道进程 |
| `cloudflare-fixed`，也可写 `cloudflare` | 装好的 cloudflared、一条本地管理隧道（locally managed tunnel）、它的 UUID 和凭据文件，以及指向这条隧道的固定主机名 | 生成专用的本地 ingress 配置，并监督 cloudflared |
| `external` | 一个你自己维护的稳定 HTTPS 入口，把请求转发到本机回环端口 | 只管本地 MCP 服务，不启动也不停止外部隧道 |
| `openai` | OpenAI 的 `tunnel-client`，以及在 OpenAI 建好的隧道和密钥；只用于 ChatGPT 和其他 OpenAI 产品。见 [OpenAI 自家的隧道](#不用公开网址openai-自家的隧道) | 启动、监督和回收 `tunnel-client` |

本地端口默认 8765。用 `external` 模式时，把入口转发到 `http://127.0.0.1:8765`；换了端口就跟着改。哪怕主机本身能从公网访问，也得配 HTTPS 反向代理：KT 只监听回环地址，也不做 TLS 终止。入口怎么搭，见[反向代理与 TLS](deployment-reverse-proxy.md)。

向导问的**公网 HTTPS origin**，是入口的协议、域名加可选端口，比如 `https://your-domain.example`，不带 MCP 路径。它不是之后要填进客户端的完整连接 URL。

### 通过本机网络代理检查公网就绪

`external` 模式下没有隧道程序可问，所以 KT 会自己打开一次你的公开网址。它默认直连，忽略网络代理的环境变量。如果这台电脑要经过网络代理才连得到公网 origin，可以指定一个信得过的本机 HTTP 网络代理来做检查：

```powershell
kt mcp-serve setup --non-interactive --probe-proxy http://127.0.0.1:7897
kt mcp-serve restart
```

只接受回环 IP `127.0.0.1` 或 `[::1]` 上的 `http` 网络代理，端口不能是零，也不能带凭据。网络代理会收到针对公开主机名的 CONNECT 请求，TLS 照常启用；MCP 路径里带着密钥，所以只用信得过的网络代理和 TLS 根证书。这个设置只影响这项检查，不影响客户端流量和隧道连接；其他模式用不到它。`--clear-probe-proxy` 改回直连检查。改完要重启才生效。检查通过只说明从这条检查路径能连上，不代表所有客户端网络都能连上。旧版 KT 读不了保存下来的网络代理设置：要降级，先清掉它，并用当前版本重启一次。

### Cloudflare 本地管理隧道

装好 `cloudflared`，按 [Cloudflare 的文档](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/)登录并创建一条本地管理隧道。给固定主机名建好 DNS 路由，记下隧道 UUID 和生成的凭据文件。KT 不会创建隧道或 DNS 记录，也不管理远程配置的隧道。Quick Tunnel 对应的是 `cloudflare-quick` 模式。

```powershell
kt mcp-serve setup --non-interactive --mode cloudflare-fixed --origin https://mcp.example.com --port 9876 --cloudflare-tunnel-id 01234567-89ab-cdef-0123-456789abcdef --cloudflare-credentials C:/path/to/credentials.json
kt mcp-serve start
```

可执行文件不在 PATH 里时，用 `--cloudflared-bin` 指定。KT 会针对你配置的主机名和 `http://127.0.0.1:<port>` 写一份自己的 ingress 配置，不会改你现有的 cloudflared YAML。改了 KT 端口之后，执行 `kt mcp-serve restart`，为新实例重新生成路由。隧道凭据文件和 MCP URL 都要当密钥保护。访问策略或防火墙要放行 MCP 客户端。给这个端点单独用一条隧道：KT 的连接器对其他主机名返回 404，跟别的服务或配置不同的连接器共用隧道，会打乱发给它们的流量。一条隧道挂多个连接器时，它们到这个端点的路由要一致。旧版 KT 读不了保存下来的 Cloudflare 模式端点；降级之前先切回它支持的模式。

### 设置、注册工作区、启动

这几条命令在哪个目录执行都行，管的是当前 KT 配置环境的端点（见[选择配置环境](#选择配置环境)）：

```powershell
kt mcp-serve setup
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve start
kt mcp-serve url
```

`setup` 打开一个交互式向导，依次问：接入方式（列表里写明每种各需要什么）、公网 origin（临时网址和 OpenAI 隧道不问）、本地端口、可选的 MCP 工具配置文件，以及所选隧道的可执行文件和配置或凭据。一开始只用默认工具的话，工具配置文件可以跳过。保存前会列出改动摘要让你确认；取消或输入结束（EOF）时，原配置原样不动。

**`setup` 只保存端点配置。** 它不注册工作区、不启动服务、不装隧道软件、不注册账号、不创建隧道或 DNS 路由、不分配域名，也不测试公网能不能连通。保存前会检查本地依赖；每项检查什么时候做，见[命令选项与非交互用法](#命令选项与非交互用法)。

`workspace add` 把一个已有目录注册为 `myproject`，之后客户端就用这个名字当 `workspace_id`。可以注册多个工作区，规则见[注册与管理工作区](#注册与管理工作区)。`start` 会自动注册它所在的目录，所以在项目目录里可以省掉这一步。一个工作区都没注册，端点也能启动，只是客户端除了 `workspaces` 之外没有可操作的东西。

`start` 按保存的配置启动服务，什么都没保存就用临时网址，然后等隧道连上。退出码 0 表示：服务器在运行，而且隧道程序说它连上了；`external` 模式下表示服务器在运行。退出码非零不一定说明本地进程没起来，见[本地就绪与公网就绪](#本地就绪与公网就绪)。

### 添加到客户端

服务就绪后，启动命令给人看的输出里会显示完整连接 URL，之后用 `kt mcp-serve url` 可以再查。在支持 Streamable HTTP 的外部客户端里添加 MCP 服务器，粘贴这个**完整 URL**，不要只填公网 origin。

完整 URL 长这样：`https://your-domain.example/mcp/<secret>`，其中密钥是 `setup` 第一次保存配置时随机生成的 43 个字符。一个配置环境只有一个 URL，管着端点上注册的所有工作区。

完整 URL 里带访问密钥，别提交进版本控制，别写进普通日志，截图公开时也要遮住。客户端要求的工具调用确认仍然由客户端处理，KT 不会绕过。

### 验证第一次工具调用

连上之后，先让客户端调用 `workspaces`，确认结果里有你注册的名字和一个 `instance_id`；这一步不加载任何工作区。再对工作区根目录调用 `tree(workspace_id="myproject")`，验证一次只读的工具操作。这一步会加载这个工作区的运行时，但不启动本地模型，也不写文件。

到这里要分别确认四件事：端点配置存好了、工作区注册了、服务器公网就绪、客户端确实能调用工具。光是 `setup` 成功，不代表后面几步做完了。

## 日常启动、停止和查看状态

### 启动、停止、查 URL

设置好之后，日常使用不用再执行 `setup`：

```powershell
kt mcp-serve start
kt mcp-serve status
kt mcp-serve restart
kt mcp-serve url
kt mcp-serve stop
```

重复执行或同时执行多个 `start`，都会复用已有实例：不会再起一个，也不会自动应用[待生效配置](#当前配置与待生效配置)。`stop` 会取消所有工作区里归它管的任务，关掉本地监听，回收托管的隧道进程；端点配置和工作区注册保留，云端资源不删。再次启动沿用这些设置，但会生成一个新的运行实例；任务和对话能活多久，见[调用工具与管理任务](#调用工具与管理任务)。

`restart` 先检查保存的本地配置，再在同一把生命周期锁里先停后起。它会取消正在运行的任务和对话，服务会中断一会儿；启动失败也不回滚。端点本来就停着时，它直接启动。临时网址的运行重启后仍是临时的，但换了新网址。`--wait`、就绪判断和退出码跟 `start` 一样；它用执行命令的那个 Python 环境启动，不更新已装的软件，也不重启外部隧道。

监督进程不是开机自启服务。崩溃或电脑重启后，要再执行 `start`。

### 选择配置环境

端点按 **KT 配置环境**划分，跟当前目录无关。默认环境是环境变量 `KT_CONFIG_DIR` 指的目录，没设就是 `~/.kohakuterrarium`。每个子命令都能用 `--home-dir PATH` 换一个环境，例如：

```powershell
kt mcp-serve status --home-dir ./another-kt-home
```

每个配置环境各有自己的端点配置、密钥、工作区注册表和后台进程，都放在 `<environment>/mcp-serve/endpoint/` 下。需要两个独立端点时（比如给不同客户端发不同密钥），就用两个配置环境，本地端口也分开。

端点配置损坏时，`setup`、`start`、`status`、`url` 和 `rotate` 都不会继续执行，见[密钥泄露或端点记录损坏](#密钥泄露或端点记录损坏)。

### 本地就绪与公网就绪

隧道程序一说连上了，`start` 就返回。KT 不自己去连那个网址，因为有些网络会让这台电脑连不到，客户端却连得到。程序没连上时，大约 15 秒后返回；如果那个程序连续几次退出，还会更早返回。这时它会告诉你：服务已经在本机运行，但隧道还没连上；服务会继续跑，继续尝试。不带 `--wait` 时，最多等 30 秒；临时网址最多等 120 秒，因为新域名要过几秒才解析得到。带 `--wait`（1–120 秒）时，它会等满这段时间看有没有连上，从服务器起来时开始算。

`external` 模式的入口是你自己的，KT 看不到它的情况。`start` 会打开一次公开网址：这个服务器有响应时，`从外面能连到` 是 `是`，否则是 `未知`。两种都算启动成功；请用你的 MCP 客户端连连看。例如：

```powershell
kt mcp-serve start --wait 60
kt mcp-serve status --json
```

只有状态是 `ready`，`start` 才返回 0。退出码 1 可能是本地服务已经在跑、只是隧道还没连上，也可能是管理通道不正常。这时看 `state`、`local_ready`、`public_ready`、`tunnel_state` 和 `error`，不要只凭启动命令的退出码判断进程在不在。公网就绪指的永远是正在运行的实例，不是还没生效的配置。

`status --json` 里跟就绪有关的字段：

| 字段 | 取值与含义 |
| --- | --- |
| `state` | `starting`：正在启动；`ready`：本地在监听，隧道也连上了（`external` 模式只看本地）；`offline`：本地在运行，但隧道没连上；`degraded`：在运行，但本地管理通道不正常，看 `management`；`failed`：启动或运行出错，看 `error`；`stopped`：没在运行；`unresponsive`：进程还占着实例锁，但运行状态超过 30 秒没更新，或读不出来 |
| `local_ready` / `public_ready` | 本地监听是否就绪 / 隧道程序是否连上。`openai` 模式下，后者表示 `tunnel-client` 是否连上了这个服务器、OpenAI 是否回应它。`external` 模式下，这个服务器在公开网址有响应时是 `true`，否则是 `null`：未知 |
| `tunnel_state` | 托管模式（`external` 以外的所有模式）下是 `starting`、`connecting`、`online`、`reconnecting` 或 `stopped`；`external` 模式下固定是 `external` |
| `public_checked_at` | 最近一次看 `public_ready` 的 Unix 时间戳（秒）。`cloudflared` 和 `ngrok` 说的话随时都在读；`tunnel-client` 的状态在连上时大约每 10 秒看一次，没连上时每 2 秒或更短；`external` 模式的网址每 10 秒看一次 |
| `public_origin` | 当前的公开网址；临时网址还没拿到时，以及 `openai` 模式下，是 `null` |
| `address_changed` | 只有临时网址才有：启动之后网址换过没有 |
| `address_shared` | 同一个 KT 文件夹的网页是否也开着这个网址，见[两个程序用同一个网址](#两个程序用同一个网址) |
| `from_setup` | 运行中的实例是不是按保存的设置启动的；另开的临时运行是 `false` |
| `management` | 本地管理通道的状态，运行中的 `workspace` 命令走这条通道；它的 `state` 是 `ready`、`busy`、`degraded`、`failed`、`stopping` 或 `stopped` |
| `error` | 最近一条错误信息，不会包含密钥 |
| `home_dir` / `record_path` | 配置环境 / 端点记录 `connection.json` 的完整路径 |

服务器有一分钟的启动时间；`--wait` 设得更长就按它算。到时间还没接管实例，启动命令会结束这个进程并报错。

### 两个程序用同一个网址

KT 网页（[在外面使用](use-from-outside.md)）和 `kt mcp-serve` 可以设成同一个固定网址：你在 Cloudflare 的域名、一个 ngrok 网址，或 OpenAI 的一条隧道。两边都照常启动，只要另一边还在，各自都会提示：这边是 `start` 和 `status`，网页那边在**设置 → 手机与远程**。它们只看同一个 KT 文件夹，有变化几秒内就能反映出来。

- **Cloudflare 和 OpenAI** 可能把请求发给两边中的任意一个，所以 Agent 可能碰到意料之外的文件夹或登录页，网址检查也可能时不时失败。
- **ngrok** 只把网址指给其中一个。另一个会被拒绝，直到前一个停掉。

把不用的那个停掉：`kt mcp-serve stop`，或在网页上点**关闭**。要两个同时用，就给它们各配一个网址。

## 注册与管理工作区

### 注册、查看、移除

工作区只能在本机用 CLI 注册和移除，客户端没法远程改注册表：

```powershell
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve workspace list
kt mcp-serve workspace remove myproject
```

`workspace add NAME PATH` 注册一个已有目录。相对路径从执行命令的目录算起，符号链接和 Windows 路径大小写会解析成实际路径。名字要以字母或数字开头，只能用字母、数字、`_`、`.`、`-`，最长 64 个字符，在同一配置环境里不能重名。名字和目录没有绑定关系：移动了目录，注册不会跟着改；同一个目录也可以用几个名字注册，每个名字各有一个运行时。

`kt mcp-serve start` 也会把它所在的目录按文件夹名注册进去，并告诉你。如果这个目录已经在某个注册过的工作区里面，或者它是你的主目录、某个盘的根目录，就什么都不添加。

这三条命令总是输出 JSON；加 `--json` 时输出成一行。

### 工作区运行时与状态

每个注册过的工作区在第一次有工具调用时才加载自己的运行时，之后一直留着，直到服务停止或工作区被移除。客户端通过 `workspaces` 能看到每个工作区的 `state`：

| 状态 | 含义 |
| --- | --- |
| `unloaded` | 还没加载；第一次工具调用时加载 |
| `ready` | 运行时已加载，正在处理调用 |
| `unavailable` | 上次加载失败，比如目录被删了；看 `error`。下次调用会重试加载 |
| `draining` | 正在移除；新调用会被拒绝 |

各工作区的运行时互相独立：各有自己的任务列表、文件读取记录和委派对话。工具结果里的 `instance_id` 标识这个工作区运行时，`server_instance_id` 标识整个端点实例。

### 运行中的管理命令

服务停着时，`workspace` 命令直接改注册表。服务运行时，`add`、`remove`、`list` 通过本地的私有文件交给运行中的实例，立即生效：新注册的工作区马上出现在 `workspaces` 里，`list` 显示实时状态。这些命令一条一条处理，也不能跟 `start`、`stop` 这类生命周期命令同时进行。

从运行中的端点 `remove` 工作区时，如果它还有正在运行的调用、没做完的任务或没关的委派对话，命令会拒绝，让你先把任务做完、把对话关掉，或者加 `--force`。`--force` 会取消这些调用、关掉运行时，然后删除注册。移除之后，这个工作区的所有 `job_id` 和 `session_id` 都作废。

如果命令说不知道有没有做成（`不知道有没有做成。再试之前，请先看 kt mcp-serve workspace list`），那它可能执行了，也可能没有。先用 `workspace list` 看实际状态，再决定要不要重试，千万别直接再跑一遍。如果管理通道一直不正常，`status` 会把服务器显示为“只有部分可用”（`--json` 里 `state` 是 `degraded`），这时要停掉端点再启动；正在运行的工具调用和 HTTP 服务不受影响。

## 调用工具与管理任务

### 默认工具与普通调用

客户端先调用 `workspaces` 拿到已注册的名字。除 `workspaces` 外，每个工具都要传 `workspace_id`；没传或名字不认识，会返回错误，让客户端先调用 `workspaces`。

没有工具配置文件时，每个工作区提供九个直接工具：`read`、`write`、`edit`、`multi_edit`、`glob`、`grep`、`tree`、`bash` 和 `python`，默认工作目录就是工作区目录。

前台调用返回 KT Executor 的 `job_id`、输出、错误、退出码和元数据，还带上 `workspace_id`、`instance_id` 和 `server_instance_id`。`job_id` 标识这个工作区里的一次执行；之后查询、等待、取消都用它加上同一个 `workspace_id`，不会重新执行原来的操作。

读图片文件返回 MCP 图片内容。读 PDF 返回每一页的文字；渲染出来的页面图片目前不会作为 MCP 图片内容返回。

### 后台执行、查询与等待

给 `bash` / `python` 传 `run_in_background: true`，会立刻返回**同一个 KT job ID**，执行继续进行。下面四个任务工具用来查询和控制这些任务：

| 工具 | 行为 |
| --- | --- |
| `job_status` | 读一个任务；不传 `job_id` 就列出这个工作区保留的任务和它的 `instance_id` |
| `job_wait` | 等 0–60 秒，默认 10 秒；超时返回当前状态 |
| `job_cancel` | 请求取消归自己管、正在运行的直接工具任务；委派任务的取消范围和等待规则见[补充输入与取消](#补充输入与取消) |
| `job_promote` | 把前台调用转到后台，job ID 不变，不重新执行 |

任务不会因为跑得久就自动转后台。等待超时、等待请求断开、等待请求被取消，都不会取消任务本身；要停止执行，明确调用 `job_cancel`。

**后台任务做完不会自动唤醒 ChatGPT 对话。** 客户端要自己查询或等结果。本地委派也用这套任务工具，但委派提交本身就是异步的，用不着 `job_promote`。

### 取消、重试与保留

任务本身的结果，和这次 MCP 查询成不成功，是两回事。任务失败或被取消了，读取或等待它的记录仍然是一次成功的 MCP 调用；任务结果看 `state`、`error` 和 `exit_code`。任务不存在、查询参数无效、前台执行失败，仍然算 MCP 错误。

直接工具任务上，`job_cancel` 返回 `cancelled: true` 只表示收到了取消请求，不代表执行或清理已经结束。工具或它的取消清理还在跑时，`job_status` 显示 `state: running`；用 `job_wait` 看它什么时候落定。工具如果吞掉了取消，保留的就是它实际的成功或错误结果。委派的取消按下面单独的范围和等待规则处理。

`job_id` 或 `session_id` 只属于创建它的那个工作区运行时。**未知或过期的 ID，绝对不要换个 `workspace_id` 重试**；会改东西的操作如果 HTTP 回复丢了，也别马上重新提交。先用同一个 `workspace_id` 调 `job_status` 查；涉及委派时还要看对话状态，免得把“回复丢了”当成“根本没执行”。

每个工作区运行时最多保留 100 个做完的任务；直接工具任务和委派任务按同一套上限保留。服务器正常停止会取消归它管的任务。重启会生成新实例，移除工作区会关闭它的运行时；两种情况都不会恢复旧任务，旧 ID 也不会对上新任务。连接 URL 的身份跟这些运行状态无关：URL 没变，不代表旧任务还在。

## 自定义直接工具与插件

### 配置文件与路径规则

配置分好几层，别把它们当成同一种文件：

| 配置 | 管什么 | 怎么指定 |
| --- | --- | --- |
| 端点配置 | 密钥、公网 origin、端口、接入模式和外部配置文件的路径 | 由 `kt mcp-serve setup` 管理 |
| 工作区注册表 | 工作区名字到目录的对应关系 | 由 `kt mcp-serve workspace` 管理 |
| MCP 工具配置文件 | 直接工具、执行插件和委派目标注册，对所有工作区生效 | `setup --config ./mcp.yaml` |
| 生物或子代理定义 | 委派目标自己的模型、工具、插件和运行限制 | MCP 工具配置里的 `delegation.<alias>.config` |
| ngrok 配置文件 | ngrok 自己的设置 | 托管模式下用 `setup --ngrok-config PATH` |

端点配置存在 `<environment>/mcp-serve/endpoint/connection.json`，工作区注册表是旁边的 `workspaces.json`，以后启动都沿用。要定制直接工具，单独写一个 YAML 或 JSON 文件，别把普通的生物配置传给 `--config`。

**MCP 工具配置文件是全局的，不能有 `workspace` 字段**，带了会被拒绝。它定义的工具、插件和委派目标对每个注册的工作区都生效。执行插件的 `module` 或委派目标的 `config` 写相对路径时，以**配置文件所在目录**为基准；`@package/...` 引用按 KT 包的常规规则解析。

### 选择工具和运行时选项

`mcp.yaml` 示例：

```yaml
name: KT tools
pwd_guard: warn
tools:
  - name: read
  - name: write
  - name: edit
  - name: multi_edit
  - name: glob
  - name: grep
  - name: tree
  - name: bash
    config:
      timeout: 60
      max_output: 262144
  - name: python
    config:
      timeout: 60
plugins: []
```

把配置路径保存下来，再重启服务让它生效：

```powershell
kt mcp-serve setup --config ./mcp.yaml
kt mcp-serve stop
kt mcp-serve start
```

不写 `tools` 就启用上面那九个工具。工具名不能重复，`type` 只能是 `builtin`（默认值）。支持 `max_output` 和各工具声明的运行时选项：`timeout` 用于 bash/Python，`env` 用于 bash。不接受按工具设的 `working_dir`，目录由每个工作区的执行上下文决定。

MCP 工具配置的顶层不接受 `workspace`、控制器通知设置、LLM profile、提示词、触发器、compact 或 AgentConfig 继承；这些字段会直接报错拒绝，不会悄悄忽略。要让本地模型干活，用下一节的委派目标配置。

工作区目录是默认执行位置，**不是沙箱**。KT 原有的先读后写、过期读取检查、路径守卫和执行策略照样生效。`pwd_guard` 控制能不能访问工作区之外的路径。默认的 `warn` 放行，并在某个路径第一次被用到时在结果里说明；`block` 一律拒绝；`off` 不检查。

### 执行插件及其限制

直接工具的执行插件用常见的 `name`、`type`、`module`、`class`、`options` 写法，只支持执行这一侧的能力：加载与卸载、分发、执行前后的 hook、运行时服务，以及转后台。端点启动时统一校验一次插件，加载失败就中止启动；之后每个工作区加载运行时时还会各自再实例化一遍，这时失败，那个工作区进入 `unavailable` 状态。覆盖 LLM、Agent 生命周期、事件、compact、提示词、可见性、命令或终止 hook 的插件会被拒绝。

运行时这些插件只能拿到工作目录、名字和实例 ID；没有宿主 Agent、控制器、对话记录持久化、模型切换和创建子代理的能力。自定义插件要遵守这个约定；插件是受信任的本地代码。这些限制只针对直接工具运行时，不会替代委派目标自己的插件配置。

## 委派给本地生物或子代理

这一节是可选的。只用直接工具的话，不需要配置模型，也不需要委派目标。

> 委派目标和你共用工作区里的文件，但用它们自己的工具和插件策略。直接 MCP 工具的白名单管不到委派；启用之前先看清楚目标定义里的权限和运行限制。见[访问与隔离边界](#访问与隔离边界)。

### 选哪种目标

| 类型 | 适合什么 | 对话能续多久 |
| --- | --- | --- |
| `creature` | 要多轮接着聊，或要用生物的工具、插件和自动触发器 | 用 `session_id` 接着聊；对话关掉后就不能续了 |
| `subagent` | 一次性任务，不需要父生物 | 运行中可以补充输入；做完之后不能在同一段对话里继续；新任务会新建一个子代理 |

目标只能在本地配置里注册，每个工作区都能用。客户端只能选别名，不能提交配置路径或内联定义，也不能覆盖模型和工具设置。注册目标不会立即创建实例或启动模型。

### 注册目标、准备模型

先用普通的 KT 命令配好本地的模型凭据和 profile，再写好目标定义。生物用普通的 KT 配置格式；下面的 `coder` 示例要求装了包含这个定义的 `@kt-biome` 包。

在上面的 `mcp.yaml` 里加一个 `delegation` 字段。这里只列委派部分，`tools`、`plugins` 等原有字段可以保留：

```yaml
delegation:
  coder:
    kind: creature
    config: "@kt-biome/creatures/swe"
    description: "Implement and verify changes in the selected workspace"
  reviewer:
    kind: subagent
    config: ./reviewer.yaml
    description: "Review a concrete change and report findings"
```

目标定义的相对路径以 MCP 工具配置文件所在目录为基准。定义在创建委派实例时才加载；定义有问题，那个任务会失败，不会悄悄丢掉你配置的能力。

独立子代理的 YAML/JSON 文件用普通的子代理定义字段（见[子代理](sub-agents.md)）。把下面这段存成 `mcp.yaml` 旁边的 `reviewer.yaml`；`llm: default` 指一个配置好的本地 KT 模型 profile：

```yaml
name: reviewer
llm: default
system_prompt: "Review the requested change. Report concrete findings."
tools:
  - name: read
  - name: glob
  - name: grep
  - name: bash
    config:
      timeout: 60
can_modify: false
max_turns: 30
timeout: 600
plugins: []
```

子代理的 `tools` 可以写工具名，也可以写普通的工具配置项。自定义工具、包里的工具和插件，写法跟普通 KT 配置一样，相对路径以定义文件所在目录为基准。不写 `llm` 时，可以用 `model` 指定子代理的模型；这里没有父模型可继承。运行限制和沙箱策略写在目标定义和它的插件里。

还没保存过 `mcp.yaml` 路径的话，执行 `kt mcp-serve setup --config ./mcp.yaml`。然后执行 `kt mcp-serve stop` 和 `kt mcp-serve start`，再刷新客户端的工具列表。改目标清单要重启服务器；改被引用的定义只影响之后新建的委派实例，不影响已有的。

### 提交任务、接着对话

注册了委派目标后，会多出六个工具，它们同样要传 `workspace_id`：

| 工具 | 用途 |
| --- | --- |
| `delegation_targets` | 列出目标别名和说明，不启动模型 |
| `delegate` | 提交 `target` 和 `prompt`；可以带 `session_id` 接着某个生物对话 |
| `delegation_send` | 给运行中的委派任务（按 `job_id`）补充信息 |
| `delegation_sessions` | 列出这个工作区里归本服务器管的对话、忙闲状态和当前的委派任务 |
| `delegation_history` | 分页看对话里的活动，或当前公开的聊天记录快照 |
| `delegation_close` | 停止并关闭归本服务器管的对话，可读的历史保留 |

委派实例以所选工作区为工作目录，它的对话属于那个工作区的运行时，只能用同一个 `workspace_id` 访问。下面是一次典型的生物委派流程。这些是 MCP 工具调用，不是终端命令：

1. 调用 `delegation_targets(workspace_id="myproject")`，挑一个目标别名。
2. 调用 `delegate(workspace_id="myproject", target="coder", prompt="Investigate the failing test")`，记下返回的 `job_id` 和 `session_id`。前者代表这次执行，后者代表这段对话；提交在模型开始跑之前就返回了。
3. 用 `job_status` / `job_wait` 拿结果，或用 `delegation_history` 看活动。等待和重试按上面的[任务管理规则](#调用工具与管理任务)来；不需要 `job_promote`。
4. 这一轮结束后，用 `delegate(workspace_id="myproject", target="coder", session_id=..., prompt="Apply the fix")` 接着聊。不带 `session_id` 会开一段独立的对话；对话用完了调用 `delegation_close`。

每个生物对话同一时间只接一个进行中的委派轮次。对话忙的时候，新任务直接被拒绝，不排队。自动触发的轮次也会让对话处于忙碌状态，这时可能没有对应的 MCP 委派任务 ID。

`delegation_sessions` 读的是生物的实时状态，包括 `idle`、`paused` 和 `stopped`，不是根据目标配置推断的。对话忙的时候，看它的历史就知道它在干什么。

### 补充输入与取消

任务运行期间，用 `delegation_send` 给活动的 `job_id` 补充信息。补充输入不是另排一个委派任务。对生物来说，它先缓冲起来，等当前这批工具调用的结果写进聊天记录之后、下一次调用模型之前，并入当前这一轮。只有委派任务还在运行时才接收补充输入；结果里 `accepted: false` 表示没送到，比如任务已经结束或正在取消。处理补充输入时，KT 可能把前台工具转到后台，原来那个委派轮次随之结束。

**生物的一轮结束，不代表它的后台工作都结束了。** 自动活动记在对话历史里，不会被当成某个无关任务的结果上报。要停止执行，看你想保留什么样的对话状态来选操作：

| 操作 | 停掉什么 | 之后能接着聊吗 |
| --- | --- | --- |
| 对运行中的生物委派调用 `job_cancel` | 复用 KT 的停止逻辑：停掉这只生物、它的触发器，以及所有由 KT 管理的工具和子代理，包括之前轮次留下的后台工作；等清理完成，历史保留 | 在同一个服务器生命周期内，用原来的 `session_id` 明确续上；取消本身绝不会让它重启 |
| 对运行中的独立子代理委派调用 `job_cancel` | 只停这个子代理自己的任务范围，并等它正常的取消链走完 | 一次性子代理续不了；之后的任务会新建实例 |
| `delegation_close` | 停止并关闭指定对话，可读历史保留 | 关掉的对话不能续 |
| 移除工作区，或停止 MCP 服务器 | 取消归它管的任务，结束受影响对话的生命周期 | 任务和对话不会自动恢复，旧的 MCP 句柄失效 |

> 对**已经做完的任务**调用 `job_cancel` 没有任何效果。要停掉某个生物对话里剩下的后台工作，用 `delegation_close`。取消不会撤销文件改动，对脱离了 KT 管理的系统进程，也不保证能回收。

生物被取消之后，明确地续同一个归本服务器管的对话，会从持久化的记录文件里重建它的运行时（见[历史与对话生命周期](#历史与对话生命周期)）。这跟关闭对话、重启服务器不是一回事，别搞混。

### 历史与对话生命周期

`delegation_history(workspace_id=..., session_id=..., view="events")` 看活动；`view="conversation"` 看公开消息和完整保留的工具结果。两种视图都用 `cursor` 和 `limit`（1–200）分页，但保留策略和分页方式不同：

| 视图 | 要注意的限制 |
| --- | --- |
| `events` | 只保留最新的 2,000 条事件；用 `truncated` / `earliest_cursor` 告诉你丢了旧的 |
| `conversation` | 翻的是一份会变的快照；压缩或进行中的轮次可能让偏移错位 |

生物对话一直保留，直到你明确关闭、它所在的工作区被移除，或服务器停止；取消一次执行不会删掉续聊需要的历史。服务器不会连别的 KT 进程，不会导入任意的已存记录，自己重启后也不会自动恢复任务或对话。

生物的持久化就是普通的 `.kohakutr` 文件，放在 `<environment>/mcp-serve/sessions/<workspace runtime instance_id>/` 下。文件还在，不代表原来的 MCP 句柄还能用：这些句柄只在当前工作区运行时的生命周期内有效。

## 修改配置并让它生效

### 保存和重启

要改端点配置，再执行一次 `setup`。改已有配置时，没指定的字段保持原值；第一次创建时，没指定的可选字段用默认值。向导里直接回车保留显示的值，输入 `-` 清掉一个可选的文件路径。`--clear-config` 和 `--clear-ngrok-config` 分别清掉对应的自定义文件路径，回到默认。工作区注册不归 `setup` 管，见[注册与管理工作区](#注册与管理工作区)。

**保存配置不会改变正在运行的实例。** 新设置要停掉服务再启动才生效；再执行一次 `start` 只会复用当前实例、提示有待生效的改动，不会偷偷重启。

例如，换到一个已经准备好的新公网 origin：

```powershell
kt mcp-serve setup --non-interactive --origin https://new-domain.example
kt mcp-serve status
kt mcp-serve url                 # running URL while the service runs; saved URL when stopped
kt mcp-serve url --configured    # explicitly get the URL the next start will use
kt mcp-serve stop
kt mcp-serve start
```

改 origin 不会换密钥（换密钥用 `rotate`，见[密钥泄露或端点记录损坏](#密钥泄露或端点记录损坏)），但重启之后要更新客户端里的连接 URL。切换模式会清掉上一个模式的隧道专用设置；传别的模式的设置会被拒绝。`openai` 模式不保留 origin，所以从它切走时要重新给 `--origin`。没有这些模式的旧版 KT 读不了保存下来的 `openai` 或 `cloudflare-quick` 设置；降级前先换成别的模式。

### 当前配置与待生效配置

`status` 显示 `active`、`configured`、`pending_changes` 和 `restart_required`，不带凭据。它们依次表示：正在运行的配置、保存的配置、两者的差异、是否需要重启；`tools_revision` 是工具配置内容的摘要。公网就绪检查仍然针对正在运行的实例。

启动时，端点配置和工具配置的内容会一起写进一个私有的 `active.json` 快照，和这次运行的标识绑定。当前实例、它之后的所有隧道重试，以及后面才加载的工作区运行时，都用这份快照，运行途中不会吃进待生效的配置。改了工具配置文件后，`tools_revision` 的差异会出现在 `pending_changes` 里；重启后生效。

**快照不包含委派目标定义、ngrok 配置文件、Cloudflare 凭据文件和 OpenAI 密钥文件的内容。** 委派目标定义在创建委派实例时读取，所以改动会影响新建的实例；隧道配置或凭据文件的改动可能影响下一次隧道重试。状态对比发现不了这些文件内容的变化。

### 同时修改

向导会检查配置记录在打开之后有没有变过。如果这期间另一个终端保存了新配置，或执行过 `rotate`，这次保存会报冲突、让你重新打开向导，不会覆盖对方的改动。所有校验都在一次原子保存之前做完。启动失败时，新配置保留并报错，不回滚。

## 从旧版按工作区端点迁移

旧版本给每个工作区单独建端点和密钥，记录在 `~/.kohakuterrarium/mcp-serve/<workspace-key>/connection.json`。新版 CLI 既不读这些记录，也不自动转换；要用 `migrate` 手动导入一个：

```powershell
kt mcp-serve migrate --workspace ./my-project --name myproject
kt mcp-serve start
kt mcp-serve url
```

前提条件和效果：

- **旧服务必须已经停掉。** 新版 CLI 停不了旧版启动的进程，所以升级前先用旧版的 `kt mcp-serve stop --workspace PATH` 停掉。旧服务还在跑的话，迁移会失败，什么都不改。 <!-- kt-docs: skip: a command of the old version -->
- **目标配置环境必须是空的**：没有端点配置，也没有注册过工作区。所以只能迁移一个旧工作区；其余的用 `workspace add` 注册到同一个端点上，它们的旧密钥不再使用。
- 旧记录里的 origin、接入模式、端口和 ngrok 设置会保留。旧的工具配置去掉 `workspace` 字段后，转成 `<environment>/mcp-serve/endpoint/migrated-tools.json`。工作区按 `--name` 给的名字注册。
- **迁移会生成新密钥**，所以连接 URL 变了，要在客户端里更新。旧记录只读取，不修改也不删除。

旧记录不在默认位置时，用 `--legacy-state-dir` 指定旧版的 `mcp-serve` 状态目录。

## 故障排查

监督进程和隧道的诊断日志是 `<environment>/mcp-serve/endpoint/` 下的 `server.log` 和 `tunnel.log`。连接出问题时，先看 `kt mcp-serve status --json`，再看日志。

| 现象 | 怎么查、怎么办 |
| --- | --- |
| `start` 返回非零，但本地服务好像在运行 | 看 `state`、`local_ready`、`public_ready`、`tunnel_state` 和 `error`；分清是“隧道还没连上”“管理通道不正常”还是“本地启动失败”。如果监督进程还没接管就超时了，加大 `--wait` 重试 |
| `start` 成功了，客户端却连不上 | 隧道已经连上，问题在它前面。确认客户端用的是完整连接 URL 而不是 origin。`cloudflare` 模式下，确认主机名的 DNS 记录指向这条隧道，而且没有访问策略挡住客户端；`external` 模式下，确认入口转发到了所选的回环端口 |
| 本地端口被占用 | 查是谁占着，或用 `setup --port` 换一个；`external` 入口的转发目标跟着改，再启动服务。多个配置环境要用不同端口 |
| 报错 `工具配置文件对所有工作区都有效，里面不能有 workspace。把它删掉，再用 kt mcp-serve workspace add 添加文件夹。` | 工具配置文件现在是全局的；删掉它的 `workspace` 字段，目录用 `workspace add` 注册 |
| 工具调用报 `Unknown workspace` | 名字拼错了或没注册；调用 `workspaces` 看注册了哪些 |
| `workspaces` 里某个工作区是 `unavailable` | 看它的 `error`：常见原因是目录被删或挪走、插件加载失败。修好后下次调用会重新加载；目录挪走了的话，移除旧注册，再 `workspace add` |
| `workspace remove` 报 `工作区正在使用` | 工作区还有正在运行的调用、任务或没关的对话；先做完或关掉，或者加 `--force` |
| 报错 `不知道有没有做成。再试之前，请先看 kt mcp-serve workspace list` | 命令可能已经执行了；先用 `workspace list` 确认，再决定要不要重试，千万别直接再跑一遍 |
| 状态是“只有部分可用”（`degraded`），或报错 `运行中的 MCP 服务器不接受命令。请先停止再启动它。` | 本地管理通道不正常；已有的工具调用不受影响，但要停掉端点再启动，`workspace` 命令才能用 |
| 改了配置没生效 | 看 `pending_changes` 和 `restart_required`，然后停掉再启动；只重复执行 `start` 不会重启。如果改的是委派目标定义或 ngrok 配置文件，状态差异里看不出来 |
| 加了委派目标，客户端却找不到工具 | 改目标清单要重启服务器，还要刷新客户端的工具列表 |
| 后台任务做完了，没有回复 | 后台任务做完不会唤醒客户端对话；主动调用 `job_status` 或 `job_wait` |
| 委派返回 busy，但没有进行中的 MCP 委派任务 ID | 生物可能正在跑一个自动触发的轮次；在 `delegation_sessions` 和 `delegation_history` 里看实时状态 |
| 状态显示“没有响应”（`unresponsive`） | 运行状态超过 30 秒没更新，不一定是工具停了；看日志，原因见[进程与隧道恢复](#进程与隧道恢复) |
| 报错 `Invalid saved endpoint` | 端点记录损坏，见[密钥泄露或端点记录损坏](#密钥泄露或端点记录损坏) |
| `rotate` 报 `服务器还在运行：请先用 kt mcp-serve stop 停止；若已停止，请再试一次` | 服务还在运行；先执行 `stop`。如果已经停了，过一会儿重试 |
| 重启后旧的 `job_id` / `session_id` 用不了 | 重启会生成新实例，不恢复旧任务和对话；记录文件还在、连接 URL 没变，都不会延长旧 MCP 句柄的有效期 |

## 访问与隔离边界

带密钥的完整 URL 是一个 **bearer 凭据**，不是 OAuth，也不代表某个 ChatGPT 账号身份；谁拿到 URL，谁就能用端点上注册的所有工作区的工具。`setup` 摘要、状态和生命周期命令的 JSON 输出会隐藏密钥，但 `start`、`restart` 给人看的就绪输出和 `url` 命令会故意显示完整 URL。客户端只能查看已注册的工作区，不能远程注册、移除工作区或改配置。

工作区之间隔离的是**运行状态，不是权限**。每个工作区有自己的任务、文件读取记录和委派对话，但它们跑在同一个进程里、用同一个密钥，而且 `bash` 这类工具本来就能访问工作区之外的路径。别把不同工作区当安全边界；真要分开访问范围，用不同的配置环境（不同的密钥和进程），并考虑操作系统层面的隔离。

连同一个工作区的所有已认证客户端，共享它的读取记录和任务，也都能访问它的委派对话和历史。别把不同客户端、不同对话当权限边界。

委派实例以所选工作区为工作目录。不同对话共用目录里的文件，不会建 worktree，也没有文件系统隔离。MCP 不额外限制路径；委派目标的工具、插件和自动触发器按目标配置走，**不受直接 MCP 工具白名单及其策略约束**。运行限制和沙箱策略要写在目标定义和它的插件里。

HTTPS 隧道在服务商那里终止 TLS；别以为服务商看不到明文。

### 密钥泄露或端点记录损坏

密钥泄露了，或想定期更换，停掉服务后用 `rotate` 生成新的：

```powershell
kt mcp-serve stop
kt mcp-serve rotate
kt mcp-serve start
kt mcp-serve url
```

`rotate` 换的是当前配置环境的端点密钥，所以端点上所有工作区同时生效；origin、接入模式、端口、配置文件路径和工作区注册都不变，其他配置环境不受影响。它只能在服务停着时执行，也绝不会替你停服务：实例还在跑时，它报 `服务器还在运行：请先用 kt mcp-serve stop 停止；若已停止，请再试一次`，什么都不改。执行时没有确认提示，执行完服务仍是停的。轮换只要求保存的端点记录有效，ngrok、工具配置之类的依赖不需要可用。

`rotate` 的普通输出和 `--json` 输出都不含密钥和连接 URL；用 `url` 取新 URL，更新所有客户端。下次启动后，旧 URL 就认证不过了。上面的命令要一条一条执行，确认 `stop` 和 `rotate` 成功了再往下走。用的不是默认配置环境时，每条命令都带上同一个 `--home-dir`。

`setup` 依然不会换密钥。如果轮换之前已经打开了一个 `setup` 向导，保存时会报配置冲突；重新执行 `setup`。

端点记录损坏时，`rotate`、`setup` 和其他生命周期命令都会报 `Invalid saved endpoint; restore it explicitly`。这时按下面的步骤重新生成端点：

1. 执行 `kt mcp-serve stop`。移动记录之前必须先停服务。这条命令仍能停掉运行中的实例，但最后可能报个错，可以忽略。
2. 把 `<environment>/mcp-serve/endpoint/connection.json` 挪出原目录当备份。旁边的 `workspaces.json` 别动，工作区注册会保留。
3. 重新执行 `kt mcp-serve setup`。这算第一次设置：origin、模式、端口、`--config` 等设置要重新给。保存时会生成新密钥。
4. 执行 `kt mcp-serve start`，把客户端里的旧 URL 换成新的。

如果手上有完好的备份，也可以停掉服务后用备份覆盖 `connection.json`，这样原来的密钥和 URL 都保得住。如果备份里的密钥可能已经泄露，恢复后立刻执行 `rotate`。如果损坏的是工作区注册表本身，命令会报 `Invalid workspace registry`；同样把 `workspaces.json` 挪开，再用 `workspace add` 重新注册工作区。

## 高级参考

### 命令选项与非交互用法

配置类选项属于 **`setup`**，不属于 `start`：

| 命令 | 主要选项 |
| --- | --- |
| `setup` | `--mode`、`--origin`、`--port`、`--config`、`--ngrok-bin`、`--ngrok-config`、`--cloudflared-bin`、`--cloudflare-tunnel-id`、`--cloudflare-credentials`、`--tunnel-client-bin`、`--openai-tunnel-id`、`--openai-key-file`、`--probe-proxy`、`--clear-probe-proxy`、`--clear-config`、`--clear-ngrok-config`、`--non-interactive` |
| `start` / `restart` | `--wait`，只控制启动时等多久；`start` 还有 `--temporary`。不接受配置类选项 |
| `url` | `--configured`，取下次启动会用的 URL。`openai` 模式下，它给出的是要选哪条隧道 |
| `rotate` | 没有专用选项；在服务停着时换密钥，其他设置不变 |
| `workspace add NAME PATH` / `workspace list` / `workspace remove NAME` | `remove` 支持 `--force` |
| `migrate` | `--workspace PATH` 和 `--name NAME`（都必填）、`--legacy-state-dir PATH` |
| 所有子命令 | `--home-dir PATH`，选配置环境；默认 `KT_CONFIG_DIR` 或 `~/.kohakuterrarium` |
| 除 `url` 外的所有子命令 | `--json`，输出不含 MCP 密钥的 JSON |

没有保存过配置时，`start` 用临时网址。脚本里可以明确指定接入模式；下面两行是二选一，不是依次执行：

```powershell
kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-fixed-domain.example
kt mcp-serve setup --non-interactive --mode external --origin https://your-domain.example
```

输入不是 TTY，或用了 `--non-interactive`、`--json`，`setup` 就不弹任何提示；缺少必需选项时退出码非零。交互模式下，命令行选项会预填到向导里。

退出码：

| 退出码 | 什么时候 |
| --- | --- |
| 0 | 命令成功；`start` 和 `restart` 是状态为 `ready`：服务器在运行，隧道也连上了（`external` 模式只看服务器）。交互式 `setup` 在确认时回答“no”也返回 0 |
| 1 | `start` 或 `restart` 到结束还没 `ready`（本地服务可能已经在跑）；配置、依赖、锁或进程出错，比如没有保存过配置、另一条生命周期命令还在跑、`stop` 在 20 秒内没能停掉实例、对运行中的端点执行 `rotate`、`workspace` 命令被拒绝或结果未确认；交互式 `setup` 被 Ctrl+C 或 EOF 打断 |
| 2 | 命令行参数无效 |

带 `--json` 时，失败的命令输出 `{"error": "..."}`。

保存前会校验 origin 和本地依赖：工具配置能解析、所选的托管程序能找到、显式指定的 ngrok 配置文件能读、Cloudflare 凭据跟隧道 UUID 对得上、OpenAI 密钥文件里是一个纯文本密钥。ngrok 配置文件的内容由 ngrok 启动时校验；本地端口在启动时检查。

### 进程与隧道恢复

后台监督进程为每个配置环境持有一把操作系统文件锁；光凭一个过期的 PID 永远不能认定进程归属。停止请求和 `workspace` 管理命令通过私有本地文件带上当前运行标识，不走远程管理接口；旧请求影响不到新实例。管理命令的结果在本地确认，没确认的命令绝不会自动重放。

公网故障不会触发随机域名兜底，也不会新建工具实例。只有临时网址会在它的 `cloudflared` 退出后换成新的；任务和对话继续。托管隧道退出后按 1–30 秒的有界退避重试；还在运行的隧道自己处理网络重连。监督进程定期复查公开端点的实例身份，不下载任务内容。

ngrok 子进程不继承 HTTP 网络代理环境变量；cloudflared 保留它们，但不继承会冲突的隧道 Token 或凭据环境变量；`tunnel-client` 保留连 OpenAI 用的网络代理设置，但不从环境里拿任何密钥、目标或监听地址。系统网络代理设置不会被改动。一条归属管道让隧道守护进程能在监督进程意外退出时回收自己的子进程。

Windows 上，别的程序短暂占用文件，可能推迟状态文件的原子更新。这类诊断写入失败不会中断工具执行；运行状态超过 30 秒没更新会显示为“没有响应”（`unresponsive`），而仍被持有的归属锁会阻止重复启动。

### 委派运行时与团队协作范围

生物用 KT 的无界面 I/O 运行，命名输出和触发器照常保留。生态瓶的配方不能作为委派目标：团队任务的关联、完成和取消需要另一套协作协议；就算内部用生态瓶托管生物，也不提供这种团队层面的语义。

### 嵌入 ASGI 应用

`api.mcp_tools.create_app(config, secret=..., port=..., public_origin=...)` 返回一个 ASGI 应用，有两种模式：

- **注册工作区模式**：传入不含 `workspace` 的全局工具配置（`GlobalToolsConfig`）和 `registry=WorkspaceRegistry(...)`，可再带 `base_dir`。行为跟 `kt mcp-serve` 一样：提供 `workspaces` 工具，其他工具要传 `workspace_id`。
- **固定工作区模式**：传入绑定了 `workspace` 的 `MCPToolsConfig`，不传 `registry` 和 `base_dir`。只服务这一个目录，没有 `workspaces` 工具，工具也不接受 `workspace_id`。

运行它的 lifespan，并**关掉宿主的访问日志**。所有请求（包括发现请求）都要带准确的密钥路径，或者走路径 `/mcp` 并把密钥放在请求头 `KT-MCP-Secret` 里。SDK 看到的是脱敏后的路径，并强制检查允许的 Host/Origin。不要挂载一份没有防护的副本，也不要把 Studio 管理 API 一起发布出去。

## 延伸阅读

- [MCP 客户端配置](mcp.md)：把外部 MCP 工具接到生物上。
- [做一只生物](creatures.md)：定义本地委派的目标。
- [子代理](sub-agents.md)：子代理的能力和配置。
- [反向代理与 TLS](deployment-reverse-proxy.md)：维护一个外部 HTTPS 入口。
