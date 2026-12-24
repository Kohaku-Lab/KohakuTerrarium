---
title: MCP 服务器
summary: 在一个统一的 MCP 端点上注册多个工作区，连接外部客户端，管理工具任务，并按需启用本地生物或子代理委派。
tags:
  - guides
  - mcp
  - deployment
---

# MCP 服务器

MCP 服务器让外部 MCP 客户端使用本机上已注册工作区中的 KT 能力。客户端可以直接调用文件与命令工具，也可以按需把任务委派给本地生物或一次性子代理。仅使用直接工具时，不会创建生物，也不会启动本地模型。

`kt mcp-serve` 在每个 KT 配置环境中管理一个**统一端点**：一个后台进程、一个具备验证机制的 Streamable HTTP 端点，以及选用的托管 ngrok 或 Cloudflare 隧道。你在这个端点上注册一个或多个工作区，客户端通过 `workspace_id` 选择要操作的目录。本指南介绍的是「让外部客户端调用 KT」；若要让生物调用其他 MCP 服务器，请阅读 [MCP 客户端配置](mcp.md)。

> **开放前请确认权限范围。** 默认工具包含文件写入和命令执行；工作区是默认执行目录，**不是沙箱**。完整连接 URL 含访问密钥，持有它即可访问该端点上**所有已注册的工作区**，应当按凭据保管。详细说明见 [访问与隔离边界](#访问与隔离边界)。

要从网页版 ChatGPT 使用这台电脑，照着 [连接 ChatGPT](#连接-chatgpt) 做即可。其他首次使用的情况从 [首次接入](#首次接入) 开始。已经连通时，可直接查看 [注册与管理工作区](#注册与管理工作区)、[调用工具与管理任务](#调用工具与管理任务)、[自定义直接工具与插件](#自定义直接工具与插件) 或 [委派给本地生物或子代理](#委派给本地生物或子代理)。从旧版“每个工作区一个端点”升级时，见 [从旧版按工作区端点迁移](#从旧版按工作区端点迁移)；连接或运行异常见 [故障排查](#故障排查)。

## 在哪里设置

网页上用按钮就能做到同样的事，而且每个 agent 各自登录：[让 agent 使用这台电脑](use-from-outside.md#让-agent-使用这台电脑)。反过来，让生物调用 MCP 服务器的工具，见 [MCP](mcp.md)。

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 为当前目录开启临时网址 | | | `kt mcp-serve start`、`start --temporary` |
| 首次设置、更换入口 | | | `kt mcp-serve setup` |
| 启动、停止、查看状态 | | | `kt mcp-serve start`、`stop`、`restart`、`status` |
| 取得连接 URL、更换其中的密钥 | | | `kt mcp-serve url`、`rotate` |
| 加入或删除工作区 | | | `kt mcp-serve workspace` |

## 连接 ChatGPT

网页版 ChatGPT 通过一个公开的 HTTPS 网址连到这台电脑。先用临时网址试试：不需要账号，也不需要设置。日常使用请改用[固定网址](#日常使用固定网址)，或不需要公开网址的 [OpenAI 自己的隧道](#不需要公开网址openai-自己的隧道)。其他入口见 [准备条件与接入模式](#准备条件与接入模式)。

### 先试试：临时网址

到要让 ChatGPT 工作的目录：

```powershell
cd ./my-project
kt mcp-serve start
```

它会在 Cloudflare 开启一个临时网址，把这个目录注册为工作区，等到网址真的有响应，再显示要粘贴的完整 URL。第一次运行时，KT 会先询问能不能从 GitHub 下载 Cloudflare 的程序 `cloudflared`，并检查它的指纹；没有终端可以回答时，用 `--download` 表示同意。已经安装的 `cloudflared` 会直接使用。

URL 的形式为 `https://four-random-words-here.trycloudflare.com/mcp/<密钥>`。**每次启动的网址和密钥都是新的**，运行 `kt mcp-serve restart` 之后，以及 `cloudflared` 必须自行重新启动时也一样。这时要在 ChatGPT 中换上新的 URL；`kt mcp-serve url` 会显示当前的 URL。Cloudflare 不保证这种网址一直可用。

这些都不会保存。已经设置了其他入口时，也可以另外开启临时网址，原来的设置不变：

```powershell
kt mcp-serve start --temporary
```

### 在 ChatGPT 中

1. 打开 [Plugins](https://chatgpt.com/plugins)，点加号按钮，再选 **Add custom MCP server**。
2. 输入名称。在 **Connection** 下方的 **Server URL** 粘贴命令行显示的完整 URL。认证方式选 **No authentication**：密钥已经在 URL 里。
3. 阅读警告，点 **I understand and want to continue**，再点 **Create as a plugin**，然后安装这个插件。
4. 在对话的输入框输入 `@`，选择这个插件，然后提出要求，例如：“调用 `workspaces`，再显示 `my-project` 的 `tree`。”

OpenAI 不时会改动这些菜单，目前的步骤以[他们的说明](https://developers.openai.com/api/docs/guides/custom-mcp-server)为准。在公司的 ChatGPT 工作区中，能不能添加服务器由管理员决定。

持有这个 URL 的任何人都能在这台电脑上读写文件和运行命令，注册的目录以外也可以，所以要像密码一样保管。ChatGPT 默认会在使用可能造成变更的工具之前先询问。电脑开着而且服务器在运行时才能连接：电脑重启后，再运行一次 `kt mcp-serve start`；使用固定网址时 URL 不变。如果 KT 的网页也用[在外面使用](use-from-outside.md)开着同一个固定网址，请见[两个程序用同一个网址](#两个程序用同一个网址)。

### 日常使用：固定网址

以下使用 ngrok，它的免费方案就给每个账号一个固定网址。如果你在 Cloudflare 有自己的域名，见 [Cloudflare 本机管理的隧道](#cloudflare-本机管理的隧道)。

1. [安装 ngrok](https://ngrok.com/download)、注册账号，并把[你的 authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) 存到这台电脑：

   ```powershell
   ngrok config add-authtoken YOUR_AUTHTOKEN
   ```

2. 在 [Domains](https://dashboard.ngrok.com/domains) 查看你的固定网址，形式像 `your-name.ngrok-free.dev`。
3. 告诉 KT 使用哪个入口。模式是 `ngrok`，origin 是在这个网址前面加上 `https://`，后面不加任何东西。KT 会自己启动 ngrok，不需要运行 `ngrok http`：

   ```powershell
   kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-name.ngrok-free.dev
   ```

   如果回答是 `ngrok executable not found`，加上 `--ngrok-bin` 并写出这个程序的完整路径。

4. 到要让 ChatGPT 工作的目录，注册它、启动，并显示连接 URL：

   ```powershell
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   kt mcp-serve url
   ```

   `start` 显示 `public=True` 就表示已就绪，否则请见 [故障排查](#故障排查)。URL 的形式为 `https://your-name.ngrok-free.dev/mcp/<密钥>`。

接着照 [在 ChatGPT 中](#在-chatgpt-中) 的步骤添加。

### 不需要公开网址：OpenAI 自己的隧道

OpenAI 的 [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) 让 ChatGPT 连到这台电脑，不需要公开网址，也不需要 ngrok。它的程序 `tunnel-client` 在这台电脑上运行，向 OpenAI 取回请求。

> **还没有用真正的 OpenAI 账号试过。** 这个模式是用 OpenAI 的程序搭配模拟的服务试的。

开始之前，OpenAI 那边需要先具备以下全部：

- 一个可以使用隧道的 OpenAI Platform 组织（个人账号有自己的组织）：创建隧道需要 **Read** 与 **Manage** 权限，运行隧道需要 **Read** 与 **Use** 权限。
- 一个在 [Tunnels](https://platform.openai.com/settings/organization/tunnels) 创建的隧道，并关联到你使用的 ChatGPT 工作区。记下它的 ID，形式为 `tunnel_…`。
- 一把具有隧道 **Read** 与 **Use** 权限的 [API 密钥](https://platform.openai.com/settings/organization/api-keys)。
- 在 ChatGPT 中添加自己的 MCP 服务器的权限。

然后：

1. 下载适合你系统的 [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) 并解压。KT 不会下载它。
2. 用文本编辑器把 API 密钥单独存成一个文件，例如 `openai.key`。KT 只保存这个文件的路径。
3. 设置这个模式、注册要让 ChatGPT 工作的目录，然后启动：

   ```powershell
   kt mcp-serve setup --non-interactive --mode openai --openai-tunnel-id tunnel_0123456789abcdef0123456789abcdef --openai-key-file ./openai.key --tunnel-client-bin ./tunnel-client
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   ```

   `tunnel-client` 同时连到这个服务器和 OpenAI 时，`start` 就表示已就绪；否则会说明原因，例如 OpenAI 拒绝了密钥。如果它说 `tunnel-client` 没有回应，请在终端里运行一次那个程序：macOS 可能要你先允许它运行。
4. 在 ChatGPT 中照 [在 ChatGPT 中](#在-chatgpt-中) 的步骤做，只有一点不同：在 **Connection** 下选择 **Tunnel**，再选你的隧道，或粘贴它的 ID。没有要粘贴的 URL；`kt mcp-serve url` 会再次显示这个 ID。

在隧道所关联的组织与工作区中，凡是可以使用这个隧道的人都能使用这些工具，所以只关联你自己的。OpenAI 会在 120 秒后结束一个请求，大小上限为 10 MiB：较长的命令请在后台运行，见 [后台执行、查询与等待](#后台执行查询与等待)。

## 首次接入

### 准备条件与接入模式

安装包含 `kt mcp-serve` 的 KT 版本，再从下列连接模式中择一使用。除了 `cloudflare-quick` 与 `openai`，都需要你准备一个稳定的公开 HTTPS 入口：

| 模式 | 你需要准备 | KT 负责的部分 |
| --- | --- | --- |
| `cloudflare-quick` | 不需要准备，适合先试试。[临时网址](#先试试临时网址)，每次启动都是新的 | 询问后取得 `cloudflared`，并启动、监督和回收它 |
| `ngrok` | 已安装并配置认证的 ngrok、账号和固定 HTTPS 域名 | 启动、监督和回收 ngrok 隧道进程 |
| `cloudflare-fixed`，也可写成 `cloudflare` | 已安装的 cloudflared、一个本机管理的隧道（locally managed tunnel）、它的 UUID 与凭证文件，以及指向该隧道的固定主机名称 | 生成专用的本机 ingress 配置，并监督 cloudflared |
| `external` | 自行维护的稳定 HTTPS 入口，并将请求转发到本机回环端口 | 只管理本地 MCP 服务，不启动或停止外部隧道 |
| `openai` | OpenAI 的 `tunnel-client`，以及在 OpenAI 创建的隧道与密钥；只供 ChatGPT 与其他 OpenAI 产品使用。见 [OpenAI 自己的隧道](#不需要公开网址openai-自己的隧道) | 启动、监督和回收 `tunnel-client` |

本地端口默认是 8765。使用 `external` 时，将入口转发到 `http://127.0.0.1:8765`；选择其他端口时相应调整。即使宿主机本身可公网访问，也需要 HTTPS 反向代理：KT 只监听回环地址，不自行终止 TLS。入口部署可参考 [反向代理部署](deployment-reverse-proxy.md)。

向导中的 **公网 HTTPS origin** 是入口的协议、域名及可选端口，例如 `https://your-domain.example`，不含 MCP 路径。它不是稍后要填写到客户端中的完整连接 URL。

### 通过本机代理检查公网就绪

公网就绪检查默认直接连接，并忽略代理环境变量。主机无法可靠地直接连到公网 origin 时，可以指定一个受信任的本机 HTTP 代理来做检查：

```powershell
kt mcp-serve setup --non-interactive --probe-proxy http://127.0.0.1:7897
kt mcp-serve restart
```

只接受回环地址 `127.0.0.1` 或 `[::1]` 上的 `http` 代理，端口不能为零，也不能带凭证。代理会收到对公开主机名称的 CONNECT 请求，TLS 仍然启用；MCP 路径含有密钥，所以只使用受信任的代理与受信任的 TLS 根凭证。这只影响就绪检查，不影响客户端流量或隧道连接。`--clear-probe-proxy` 恢复直接检查。重启后变更才生效。检查通过只证明从所配置的检查路径可以连到，不代表每个客户端网络都可以。较旧的 KT 版本读不了已保存的代理配置：降级之前先清除它，并用这个版本重启。

### Cloudflare 本机管理的隧道

安装 `cloudflared`，依 [Cloudflare 的说明](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/) 登录并创建本机管理的隧道。为固定主机名称创建 DNS 路由，并记下隧道 UUID 与生成的凭证文件。KT 不会创建隧道或 DNS 记录，也不管理远程配置的隧道。Quick Tunnel 是 `cloudflare-quick` 模式。

```powershell
kt mcp-serve setup --non-interactive --mode cloudflare-fixed --origin https://mcp.example.com --port 9876 --cloudflare-tunnel-id 01234567-89ab-cdef-0123-456789abcdef --cloudflare-credentials C:/path/to/credentials.json
kt mcp-serve start
```

可执行文件不在 PATH 上时使用 `--cloudflared-bin`。KT 为所配置的主机名称与 `http://127.0.0.1:<port>` 写入自己的 ingress 配置，不会修改你既有的 cloudflared YAML。更改 KT 的端口后，运行 `kt mcp-serve restart` 为新实例重新生成路由。隧道凭证文件与 MCP URL 都要当作密钥保护。访问策略或防火墙必须同时允许 MCP 客户端与 KT 的公网就绪检查。请为这个端点使用专用的隧道：KT 的连接器对其他主机名称返回 404，与其他服务或配置不同的连接器共享隧道，会干扰送往它们的流量。同一隧道有多个连接器时，它们通往这个端点的路由必须一致。较旧的 KT 版本读不了已保存的 Cloudflare 模式端点；降级之前先切换回它支持的模式。

### 配置、注册工作区并启动

以下命令可以在任意目录运行，它们管理的是当前 KT 配置环境中的端点（见 [选择配置环境](#选择配置环境)）：

```powershell
kt mcp-serve setup
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve start
kt mcp-serve url
```

`setup` 打开交互式设置向导，依序选择入口（按各自需要什么列出）、公网 origin（临时网址与 OpenAI 的隧道不需要）、本机端口、选用的 MCP 工具配置文件，以及所选隧道的可执行文件与它的配置文件或凭证。首次只使用默认工具时，可以不指定工具配置文件。保存前会显示变更摘要并要求确认；在向导中取消或输入结束（EOF）不会改动原配置。

**`setup` 只保存端点配置。** 它不会注册工作区、启动服务、安装隧道软件、注册账户、创建隧道或 DNS 路由、分配域名或测试公开连通性。保存前会检查本机依赖项；各项检查的时机见 [命令参数与非交互使用](#命令参数与非交互使用)。

`workspace add` 以 `myproject` 为名称注册一个已存在的目录，客户端之后用这个名称作为 `workspace_id`。可以注册多个工作区；详细规则见 [注册与管理工作区](#注册与管理工作区)。`start` 会自动注册运行时所在的目录，所以在项目目录里可以省略这条命令。没有注册任何工作区时，端点也能启动，但客户端除了 `workspaces` 以外没有可操作的目录。

`start` 使用已保存的配置启动服务，没有保存配置时则使用临时网址，并等待公网就绪检查。退出码 0 表示已通过公网完成带认证的初始化，并确认连接到当前实例；非零退出码不一定表示本地进程未启动，见 [区分本地就绪与公网就绪](#区分本地就绪与公网就绪)。

### 添加到客户端

服务就绪后，人类可读的启动输出会显示完整连接 URL，也可通过 `kt mcp-serve url` 再次获取。在支持 Streamable HTTP 的外部客户端中添加 MCP 服务器，粘贴这个**完整 URL**，不要只填写公网 origin。

完整 URL 的形式为 `https://your-domain.example/mcp/<密钥>`，其中密钥是首次运行 `setup` 时生成的 43 个字符的随机串。一个配置环境只有一个 URL，它覆盖该端点上注册的所有工作区。

完整 URL 含访问密钥，不要放入版本控制、普通日志或公开截图。客户端要求的工具调用确认仍由客户端处理，KT 不会绕过确认。

### 验证首次工具调用

连接后，先让客户端调用 `workspaces`，确认返回的列表中包含你注册的名称以及 `instance_id`；这一步不会加载任何工作区。再调用 `tree(workspace_id="myproject")` 查看工作区根目录，验证一次只读工具操作。这一步会加载该工作区的运行时，但不需要启动本地模型，也不需要写入文件。

到这里应分别确认四个结果：端点配置已保存、工作区已注册、服务器公网就绪、客户端实际能调用工具。只看到 `setup` 成功，并不代表后面几步已经完成。

## 日常启停与状态

### 启动、停止与重新获取 URL

配置完成后，日常使用不需要重复 `setup`：

```powershell
kt mcp-serve start
kt mcp-serve status
kt mcp-serve url
kt mcp-serve restart
kt mcp-serve stop
```

重复或同时运行 `start` 会重用现有实例，不会重复启动，也不会自动应用[待生效配置](#当前配置与待生效配置)。`stop` 会取消所有工作区中的所属任务、关闭本机监听并回收所管理的隧道进程，保留端点配置与工作区注册，不删除云端资源。再次启动会重用这些配置，但会创建新的运行实例；任务与会话的生命周期见 [调用工具与管理任务](#调用工具与管理任务)。

`restart` 先检查已保存的本机配置，再在同一把生命周期锁下停止并启动。它会取消运行中的任务与会话、造成停机，启动失败时也不会回滚。端点已经停止时，它会直接启动。以临时网址运行的实例重启后仍是临时网址，但网址是新的。`--wait`、就绪与退出码的行为与 `start` 相同；它以运行该命令的 Python 环境启动，不会更新已安装的软件，也不会重启外部隧道。

监督进程不是开机服务。崩溃或重启电脑后，需要重新运行 `start`。

### 选择配置环境

端点按 **KT 配置环境** 划分，而不是按当前目录划分。默认配置环境是环境变量 `KT_CONFIG_DIR` 指定的目录；未设置时为 `~/.kohakuterrarium`。所有子命令都可以用 `--home-dir PATH` 指定其他配置环境，例如：

```powershell
kt mcp-serve status --home-dir ./another-kt-home
```

每个配置环境有独立的端点配置、密钥、工作区注册表和后台进程，相关文件保存在 `<配置环境>/mcp-serve/endpoint/` 下。需要两个互不相通的端点（例如使用不同密钥开放给不同客户端）时，使用两个配置环境，并为它们设置不同的本地端口。

端点配置损坏时，`setup`、`start`、`status`、`url` 和 `rotate` 都会拒绝继续操作；处理方法见 [密钥泄露或端点记录损坏](#密钥泄露或端点记录损坏)。

### 区分本地就绪与公网就绪

公开地址一有响应，`start` 就会返回。固定地址没有响应时，它会在几次检查失败后返回：`external` 模式下只需几秒；由 KT 启动隧道程序时约 15 秒，因为程序需要先连上；如果该程序多次退出，则会更早返回。这时它会说明服务已在本机运行、但地址还没有响应；服务会继续运行并继续检查。不加 `--wait` 时最多等待 30 秒；使用临时网址时最多 120 秒，因为新的名称要过几秒才查得到。加上 `--wait`（1–120 秒）时，会用完这段时间等待地址响应。例如：

```powershell
kt mcp-serve start --wait 60
kt mcp-serve status --json
```

只有状态为 `ready` 且公网检查通过时，`start` 才返回 0。退出码 1 可能表示本地服务已经运行，但公网尚未连通或管理通道异常。此时查看状态中的 `state`、`local_ready`、`public_ready`、`tunnel_state` 和最近公网检查时间，不要仅凭启动命令的退出码判断进程是否存在。公网就绪状态始终针对正在运行的实例，而不是尚未生效的配置。

`status --json` 中与就绪相关的字段：

| 字段 | 取值与含义 |
| --- | --- |
| `state` | `starting` 启动中；`ready` 本地已监听，且最近一次公网检查通过；`offline` 本地已运行，但公网检查未通过或隧道未运行；`degraded` 服务在运行，但本地管理通道异常，见 `management`；`failed` 启动或运行出错，原因见 `error`；`stopped` 未运行；`unresponsive` 进程仍持有实例锁，但运行状态超过 30 秒未更新或无法读取 |
| `local_ready` / `public_ready` | 本地监听是否就绪 / 最近一次公网检查是否通过。在 `openai` 模式下，后者表示 `tunnel-client` 是否连到这个服务器并得到 OpenAI 的响应 |
| `tunnel_state` | 在 `external` 以外的托管模式下为 `starting`、`connecting`、`online`、`reconnecting` 或 `stopped`；`external` 模式下固定为 `external` |
| `public_checked_at` | 最近一次公网检查的 Unix 时间戳（秒）。检查通过后约每 10 秒复查一次，未通过时约每 2 秒重试，隧道程序启动后的前 15 秒内则每半秒一次 |
| `public_origin` | 当前的公开网址；临时网址尚未取得时，以及在 `openai` 模式下，为 `null` |
| `address_changed` | 只在使用临时网址时出现：启动之后网址是否换过 |
| `address_shared` | 同一个 KT 文件夹的网页是否也开着这个网址，见[两个程序用同一个网址](#两个程序用同一个网址) |
| `from_setup` | 运行中的实例是否使用已保存的配置启动；另外开启的临时网址为 `false` |
| `management` | 本地管理通道的状态，用于运行中的 `workspace` 命令；`state` 为 `ready`、`busy`、`degraded`、`failed`、`stopping` 或 `stopped` |
| `error` | 最近一次错误信息，不含密钥 |
| `home_dir` / `record_path` | 所属配置环境 / 端点记录 `connection.json` 的完整路径 |

如果等待到期时监督进程还未接管实例，启动命令会回收该子进程并报告错误。较慢的宿主机可增加 `--wait` 后重试。

### 两个程序用同一个网址

KT 的网页（[在外面使用](use-from-outside.md)）和 `kt mcp-serve` 可以设置成同一个固定网址：你在 Cloudflare 的域名、ngrok 网址，或 OpenAI 的隧道。两边都照样启动，而且只要另一边还在，各自都会说明：这里是 `start` 和 `status`，网页则在 **设置 → 在外面使用**。只会查看同一个 KT 文件夹，变动会在几秒内显示。

- **Cloudflare 和 OpenAI** 可能把每个请求送到两者中的任何一个，所以 agent 可能碰到它没预期的文件夹或登录，网址检查也可能偶尔失败。
- **ngrok** 只会把网址连到其中一个；另一个会被拒绝，直到前一个停止。

请停止不需要的那一个：`kt mcp-serve stop`，或在网页上按 **关闭**。要同时使用两者，请让它们各用一个网址。

## 注册与管理工作区

### 注册、查看与移除

工作区只能在本机通过 CLI 注册和移除，客户端无法远程修改注册表：

```powershell
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve workspace list
kt mcp-serve workspace remove myproject
```

`workspace add NAME PATH` 注册一个已存在的目录，相对路径按命令运行时的当前目录解析，并解析符号链接和 Windows 路径大小写。名称必须以字母或数字开头，只能包含字母、数字、`_`、`.` 和 `-`，最长 64 个字符，并且在同一配置环境中唯一。名称与目录无关：移动目录不会自动更新注册，同一目录也可以用不同名称重复注册，每个名称各自拥有独立的运行时。

`kt mcp-serve start` 也会把运行时所在的目录以目录名注册为工作区，并在输出里说明。目录已经在某个工作区内、是你的主目录、或是磁盘根目录时不会注册。

这三条命令的输出始终是 JSON；加 `--json` 时输出为单行。

### 工作区运行时与状态

每个注册的工作区在第一次被工具调用时才加载自己的运行时，并在之后一直保留，直到服务停止或该工作区被移除。客户端调用 `workspaces` 可以看到每个工作区的 `state`：

| 状态 | 含义 |
| --- | --- |
| `unloaded` | 尚未加载；第一次工具调用时加载 |
| `ready` | 运行时已加载，可以处理调用 |
| `unavailable` | 上次加载失败，原因见 `error`，例如目录已被删除；下一次调用会重新尝试加载 |
| `draining` | 正在移除，不再接受新调用 |

每个工作区的运行时相互独立，各自拥有任务列表、文件读取记录和委派会话。工具结果中的 `instance_id` 是该工作区运行时的标识，`server_instance_id` 是整个端点实例的标识。

### 服务运行时的管理命令

服务停止时，`workspace` 命令直接修改注册表。服务运行时，`add`、`remove` 和 `list` 会通过私密的本地文件交给正在运行的实例执行，结果立即生效：新注册的工作区马上出现在 `workspaces` 中，`list` 显示实时状态。这类命令逐条串行处理，并与 `start`、`stop` 等生命周期命令互斥。

对运行中的端点执行 `remove` 时，如果该工作区还有运行中的调用、未完成的任务或未关闭的委派会话，命令会拒绝执行，并提示先完成任务、关闭会话，或使用 `--force`。`--force` 会取消这些调用并关闭运行时，然后删除注册。移除后，该工作区的所有 `job_id` 和 `session_id` 都失效。

如果命令报告结果**未确认**（`Workspace command outcome is unconfirmed`），说明命令可能已经执行，也可能没有。此时先运行 `workspace list` 查看实际状态，再决定是否重试，不要直接重复执行。管理通道持续异常时，`status` 中的 `state` 会显示为 `degraded`，需要停止并重新启动端点；这不会影响已在运行的工具调用和 HTTP 服务。

## 调用工具与管理任务

### 默认工具与普通调用

客户端先调用 `workspaces` 获取已注册的名称。除 `workspaces` 外，每个工具都必须带上 `workspace_id` 参数；缺少或名称未知时，调用会返回错误并提示先调用 `workspaces`。

不指定工具配置文件时，每个工作区提供九个直接工具：`read`、`write`、`edit`、`multi_edit`、`glob`、`grep`、`tree`、`bash` 和 `python`，工作区目录是它们的默认工作目录。

前台调用返回 KT Executor 的 `job_id`、输出、错误、退出码和元数据，并附带 `workspace_id`、`instance_id` 和 `server_instance_id`。`job_id` 标识该工作区中的一次执行，后续查询、等待或取消都使用该 ID 和同一个 `workspace_id`，不需要重新执行原操作。

读取图片文件时，结果以 MCP 图片内容返回。读取 PDF 时返回每页文本；渲染后的页面图片目前不会作为 MCP 图片内容返回。

### 后台执行、查询与等待

对 `bash` / `python` 传入 `run_in_background: true` 会立即返回**同一个 KT job ID**，执行继续进行。以下四个任务工具用于查询和控制这些任务：

| 工具 | 行为 |
| --- | --- |
| `job_status` | 读取单个任务；省略 `job_id` 时列出该工作区保留的任务及 `instance_id` |
| `job_wait` | 等待 0–60 秒，默认 10 秒；超时返回当前状态 |
| `job_cancel` | 取消所属的运行中任务；生物委派的取消范围更大，见 [补充输入与取消](#补充输入与取消) |
| `job_promote` | 将前台调用释放到后台，保留原 job ID，不重复执行 |

任务不会仅因经过一段时间就自动转后台。等待超时、等待请求断开或被取消，都不会取消所属任务；需要停止执行时，应显式使用 `job_cancel`。

对直接工具的任务，`job_cancel` 返回 `cancelled: true` 表示已收到取消请求，不代表运行或清理已经完成。工具或它的取消清理仍在运行时，`job_status` 报告 `state: running`；用 `job_wait` 观察它何时结束。压下取消的工具会保留它实际的成功或错误结果。委派的取消依下文自己的范围与等待规则。

**后台完成不会自动唤醒 ChatGPT 对话。** 客户端需要主动查询或等待结果。本地委派也使用这些任务工具，但委派提交本身已经异步，无需再调用 `job_promote`。

### 取消、重试与结果保留

任务结果与 MCP 查询是否成功是两件事。即使任务失败或被取消，读取或等待其保留记录仍是成功的 MCP 调用；`state`、`error` 和 `exit_code` 描述的是任务结果。未知任务、无效查询参数和前台执行失败仍属于 MCP 错误。

`job_id` 和 `session_id` 只属于创建它们的工作区运行时。未知或已过期的 ID **不要换一个 `workspace_id` 重试**；变更操作的 HTTP 回复丢失后，也不要立即重复提交。先用同一个 `workspace_id` 调用 `job_status` 查询；涉及委派时，同时检查会话状态，避免把回复丢失误当作任务未执行。

每个工作区运行时最多保留 100 个已完成任务，直接工具任务与委派任务采用相同的有界保留规则。正常停止服务器会取消所属任务；重启会创建新实例，移除工作区会关闭其运行时，两者都不会恢复旧任务，旧 ID 不会匹配新任务。连接 URL 的身份与这些运行时状态相互独立，URL 不变不代表旧任务仍然存在。

## 自定义直接工具与插件

### 配置文件与路径规则

配置分为几个不同层次，不要把它们当作同一种文件：

| 配置 | 负责什么 | 如何指定 |
| --- | --- | --- |
| 端点配置 | 密钥、公网 origin、端口、接入模式及外部配置文件路径 | 由 `kt mcp-serve setup` 管理 |
| 工作区注册表 | 工作区名称与目录的对应关系 | 由 `kt mcp-serve workspace` 管理 |
| MCP 工具配置文件 | 直接工具、执行插件和委派目标注册，对所有工作区生效 | `setup --config ./mcp.yaml` |
| 生物或子代理定义 | 委派目标自己的模型、工具、插件和运行限制 | MCP 工具配置中的 `delegation.<别名>.config` |
| ngrok 配置文件 | ngrok 自身的设置 | 托管模式下的 `setup --ngrok-config PATH` |

端点配置保存在 `<配置环境>/mcp-serve/endpoint/connection.json`，工作区注册表保存在同目录的 `workspaces.json`，后续启动都会复用。自定义直接工具时，另建独立的 YAML 或 JSON 文件，而不是把普通生物配置直接交给 `--config`。

**MCP 工具配置文件是全局的，不能包含 `workspace` 字段**，否则会被拒绝；它定义的工具、插件和委派目标会应用到每个注册的工作区。文件中执行插件的 `module` 和委派目标的 `config` 如果是相对路径，以**配置文件所在目录**为基准解析；`@package/...` 引用沿用 KT 包解析规则。

### 选择工具和设置运行参数

示例 `mcp.yaml`：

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

保存配置路径，再重启服务以启用它：

```powershell
kt mcp-serve setup --config ./mcp.yaml
kt mcp-serve stop
kt mcp-serve start
```

省略 `tools` 会启用前述九个工具。工具名称必须唯一，`type` 必须为 `builtin`（默认值）。支持 `max_output` 及各工具声明的运行时选项：`timeout` 适用于 bash/Python，`env` 适用于 bash。不接受逐工具 `working_dir`，因为目录由各工作区的执行上下文提供。

MCP 工具配置顶层不接受 `workspace`、控制器通知设置、LLM 配置、提示词、触发器、compact 或 AgentConfig 继承；这些字段会被明确拒绝，而不是悄悄忽略。需要本地模型执行任务时，应使用下一节的委派目标配置。

工作区目录是默认执行位置，**不是沙箱**。KT 原有的先读后写、过期读取检查、路径保护和执行策略仍然适用。`pwd_guard` 控制对工作区外路径的访问。默认的 `warn` 会放行，并在第一次用到某个路径时在结果里注明；`block` 始终拒绝；`off` 不检查。

### 执行插件及其能力限制

直接工具的执行插件使用常规 `name`、`type`、`module`、`class` 和 `options` 配置，只支持执行侧能力：加载与卸载、分发、执行前后钩子、运行时服务和转后台。插件在端点启动时统一校验，加载失败会中止启动；之后每个工作区加载运行时时还会各自实例化插件，此时失败会使该工作区进入 `unavailable` 状态。覆盖 LLM、Agent 生命周期、事件、compact、提示词、可见性、命令或终止钩子的插件会被拒绝。

这些插件在运行时能获取的上下文只有工作目录、名称和实例 ID，没有宿主 Agent、Controller、会话持久化、模型切换或子代理创建能力。自定义插件需要遵守此约定；插件属于受信任的本地代码。这里的限制针对直接工具运行时，不替代委派目标自己的插件配置。

## 委派给本地生物或子代理

本节是可选能力。只使用直接工具时，无需准备模型配置或注册委派目标。

> 委派目标共享工作区文件，但使用自己的工具与插件策略。直接 MCP 工具白名单不会限制委派能力；启用前请核对目标定义中的权限与运行限制，详见 [访问与隔离边界](#访问与隔离边界)。

### 选择目标类型

| 类型 | 适用方式 | 对话生命周期 |
| --- | --- | --- |
| `creature` | 需要多轮续接，或使用生物的工具、插件和自动触发器 | 可用 `session_id` 续接；已关闭会话不能续接 |
| `subagent` | 一次性任务，无需父生物 | 运行中可补充输入，完成后不能在同一对话继续；新任务创建新子代理 |

目标只从本地配置中注册，并对每个工作区都可用。客户端可以选择别名，但不能提交配置路径、内联定义，或覆盖模型与工具配置。仅注册目标不会立即创建实例或启动模型。

### 注册目标并准备模型配置

先用常规 KT 命令配置本地模型凭据和模型配置，并准备好目标定义。生物使用普通 KT 配置格式；下面的 `coder` 示例要求已安装包含该定义的 `@kt-biome` 包。

在前述 `mcp.yaml` 中添加 `delegation` 字段。下面只展示委派部分；已有的 `tools`、`plugins` 等字段可以保留：

```yaml
delegation:
  coder:
    kind: creature
    config: "@kt-biome/creatures/swe"
    description: "在指定工作区实现并验证修改"
  reviewer:
    kind: subagent
    config: ./reviewer.yaml
    description: "审查具体修改并报告发现"
```

目标定义的相对路径以 MCP 工具配置文件所在目录为基准。定义在委派实例创建时加载；错误定义会使该任务失败，不会悄悄丢弃配置的能力。

独立子代理的 YAML/JSON 文件使用普通子代理定义的字段（见 [子代理](sub-agents.md)）。将以下内容保存为与 `mcp.yaml` 同目录的 `reviewer.yaml`；`llm: default` 引用已配置的本地 KT 模型配置：

```yaml
name: reviewer
llm: default
system_prompt: "审查请求中的修改，报告具体发现。"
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

子代理的 `tools` 支持工具名称或普通工具配置项。自定义工具、包工具和插件的写法与普通 KT 配置相同，相对路径以定义文件所在目录为基准。省略 `llm` 时，也可通过 `model` 选择子代理模型；这里没有父模型可继承。运行限制和沙箱策略应配置在目标定义及其插件中。

若尚未保存 `mcp.yaml` 的路径，运行 `kt mcp-serve setup --config ./mcp.yaml`。随后执行 `kt mcp-serve stop`、`kt mcp-serve start`，并刷新客户端工具栏表。修改目标清单需要重启服务器；修改所引用的定义只影响新创建的委派实例，不改变现有实例。

### 发起任务与续接会话

注册委派目标后，会增加六个工具，它们同样需要 `workspace_id`：

| 工具 | 用途 |
| --- | --- |
| `delegation_targets` | 列出目标别名和描述，不启动模型 |
| `delegate` | 提交 `target`、`prompt`，可用 `session_id` 续接生物会话 |
| `delegation_send` | 向运行中的委派任务（按 `job_id`）补充信息 |
| `delegation_sessions` | 列出该工作区中本服务器拥有的会话、忙碌状态和当前委派任务 |
| `delegation_history` | 分页读取会话活动或当前公开对话快照 |
| `delegation_close` | 停止并关闭本服务器拥有的会话，保留可读历史 |

委派实例以所选工作区为工作目录，会话属于该工作区的运行时，只能用同一个 `workspace_id` 访问。一次典型的生物委派流程如下。以下是 MCP 工具调用示意，不是终端命令：

1. 调用 `delegation_targets(workspace_id="myproject")`，选择目标别名。
2. 调用 `delegate(workspace_id="myproject", target="coder", prompt="调查失败的测试")`，保存返回的 `job_id` 和 `session_id`。前者标识本次执行，后者标识对话；提交在模型执行前返回。
3. 使用 `job_status` / `job_wait` 获取结果，或用 `delegation_history` 查看活动。等待与重试遵循前述 [任务管理规则](#调用工具与管理任务)，无需 `job_promote`。
4. 本轮结束后，用 `delegate(workspace_id="myproject", target="coder", session_id=..., prompt="应用修复")` 续聊。省略 `session_id` 会创建独立对话；不再需要会话时调用 `delegation_close`。

每个生物会话同时接受一个活动委派轮次。忙碌会话会拒绝新任务，而不是把它排队。自动触发轮次也可能使会话忙碌，此时不一定存在 MCP 委派 job ID。

`delegation_sessions` 读取生物的实时状态，包括 `idle`、`paused` 和 `stopped`，不根据目标配置推断状态。遇到忙碌会话时，结合历史查看它正在做什么。

### 补充输入与取消

运行期间，用 `delegation_send` 向活动 `job_id` 补充信息。补充输入不是另一项排队委派。对生物而言，补充输入会先被缓冲，在当前这批工具调用的结果写入对话之后、下一次调用模型之前并入本轮对话。只有委派任务仍在运行时才会接受补充输入；返回结果中 `accepted` 为 `false` 表示没有送达，例如任务已结束或正在取消。处理补充输入时，KT 可能将前台工具转为后台，随后原委派轮次结束。

**生物轮次结束不等于其后台任务全部结束。** 自动活动属于会话历史，不会被当作无关任务的结果。需要停止执行时，根据希望保留的会话状态选择操作：

| 操作 | 停止范围 | 后续是否可以续接 |
| --- | --- | --- |
| 对运行中的生物委派执行 `job_cancel` | 复用 KT stop：停止该生物、触发器及所有由 KT 管理的工具和子代理，包括之前轮次留下的后台工作；等待清理并保留历史 | 同一服务器生命周期内，可显式使用原 `session_id` 续接；取消本身不会自动重启 |
| 对运行中的独立子代理委派执行 `job_cancel` | 只停止该子代理自己的任务范围，并等待原有取消链完成 | 一次性子代理不能续接，后续任务创建新实例 |
| 执行 `delegation_close` | 停止并关闭指定会话，保留可读历史 | 已关闭会话不能续接 |
| 移除工作区或停止 MCP 服务器 | 取消所属任务，结束相关会话的生命周期 | 不自动恢复任务或会话，旧 MCP 句柄不再有效 |

> 对**已完成任务**调用 `job_cancel` 不会产生效果。要停止生物会话中剩余的后台工作，应使用 `delegation_close`。取消不会回滚文件修改，也不承诺回收任意脱离 KT 管理的操作系统进程。

取消生物后，显式续接同一个、本服务器拥有的会话，会从已持久化的会话文件重建运行时（见 [查看历史与会话生命周期](#查看历史与会话生命周期)）。这与“关闭会话”或“重启服务器”不同，不应混为一谈。

### 查看历史与会话生命周期

`delegation_history(workspace_id=..., session_id=..., view="events")` 查看活动；`view="conversation"` 查看公开消息和完整保留的工具结果。两种视图通过 `cursor` 和 `limit`（1–200）分页，但保留与分页方式不同：

| 视图 | 需要注意的限制 |
| --- | --- |
| `events` | 只保留最新 2,000 条事件；用 `truncated` / `earliest_cursor` 报告淘汰情况 |
| `conversation` | 分页读取的是可变快照；压缩或进行中的轮次可能改变偏移量 |

生物会话在显式关闭、所属工作区被移除或服务器停止前保留；取消运行不会删除可供续接的历史。服务器不会连接其他 KT 进程、导入任意已保存的会话，也不会在自身重启后自动恢复任务或会话。

生物持久化使用 `<配置环境>/mcp-serve/sessions/<工作区运行时 instance_id>/` 下的普通 `.kohakutr` 文件。文件保留不代表原 MCP 句柄还能使用：这些句柄只在当前工作区运行时的生命周期内有效。

## 修改配置并使其生效

### 保存配置与重启

再次运行 `setup` 即可修改端点配置。修改已有配置时，未指定的字段保留原值；首次创建时，未指定的可选字段采用默认值。向导中留空保留显示值，输入 `-` 清除可选文件路径。`--clear-config` 和 `--clear-ngrok-config` 分别清除对应的自定义文件路径，恢复默认设置。工作区注册不属于 `setup` 的管理范围，见 [注册与管理工作区](#注册与管理工作区)。

**保存配置不会改变当前运行实例。** 新设置需要停止服务后重新启动才会生效；重复执行 `start` 只会复用当前实例并报告待生效变更，不会悄悄重启。

例如，改用一个准备好的新公网 origin：

```powershell
kt mcp-serve setup --non-interactive --origin https://new-domain.example
kt mcp-serve status
kt mcp-serve url                 # 服务运行时显示当前 URL；停止时显示已保存 URL
kt mcp-serve url --configured    # 显式获取下一次启动使用的 URL
kt mcp-serve stop
kt mcp-serve start
```

修改 origin 不会轮替密钥（轮替密钥使用 `rotate`，见 [密钥泄露或端点记录损坏](#密钥泄露或端点记录损坏)），但重启后需要更新客户端中的连接 URL。切换模式会清除前一个模式的隧道专用配置；传入另一个模式的配置会被拒绝。`openai` 模式不保留 origin，所以从它切换到其他模式时要重新指定 `--origin`。没有这些模式的 KT 版本读不了已保存的 `openai` 或 `cloudflare-quick` 配置；降级之前先切换到其他模式。

### 当前配置与待生效配置

`status` 显示 `active`、`configured`、`pending_changes` 和 `restart_required`，不显示凭据。它们分别用于查看当前运行配置、已保存配置、两者差异及是否需要重启；其中 `tools_revision` 是工具配置内容的摘要。公网就绪检查仍针对当前运行实例。

启动时，端点配置和工具配置的内容会一起写入绑定运行标识的私密 `active.json` 快照。当前实例及其所有隧道重试、以及之后才加载的工作区运行时，都使用这份快照，不会在运行中途采用待生效配置。修改工具配置文件后，`tools_revision` 的差异会出现在 `pending_changes` 中；重启后才生效。

**快照不包含委派目标定义、ngrok 配置文件、Cloudflare 凭证文件与 OpenAI 密钥文件的内容。** 委派目标定义在委派实例创建时读取，修改后影响新创建的实例；隧道的配置文件或凭证文件变更后，可能影响下一次隧道重试。状态比较不侦测这些文件的内容。

### 并发修改

向导会检查配置记录是否在打开后发生变化。如果另一个终端已保存新配置，或者在此期间执行过 `rotate`，本次保存会报冲突并要求重开向导，不覆盖对方修改。所有校验都先于单次原子保存。启动失败会保留新配置并报告错误，不自动回滚。

## 从旧版按工作区端点迁移

旧版本为每个工作区维护独立的端点和密钥，记录保存在 `~/.kohakuterrarium/mcp-serve/<workspace-key>/connection.json`。新版 CLI 不再读取这些记录，也不会自动转换它们；需要用 `migrate` 显式导入：

```powershell
kt mcp-serve migrate --workspace ./my-project --name myproject
kt mcp-serve start
kt mcp-serve url
```

迁移的前提和效果：

- **旧服务必须已经停止。** 新版 CLI 无法停止旧版启动的进程；请在升级前用旧版的 `kt mcp-serve stop --workspace PATH` 停止它。旧服务仍在运行时，迁移会报错并且不做任何修改。 <!-- kt-docs: skip: a command of the old version -->
- **目标配置环境必须为空**：还没有端点配置，也没有注册任何工作区。因此一次只能迁移一个旧工作区；其余旧工作区用 `workspace add` 注册到同一端点即可，它们各自的旧密钥不再使用。
- 旧记录中的 origin、接入模式、端口和 ngrok 设置会被保留；旧工具配置会去掉 `workspace` 字段，转换为 `<配置环境>/mcp-serve/endpoint/migrated-tools.json`。该工作区以 `--name` 指定的名称注册。
- **迁移会生成新密钥**，因此连接 URL 会改变，需要在客户端中更新。旧记录只被读取，不会被修改或删除。

旧记录不在默认位置时，用 `--legacy-state-dir` 指定旧版的 `mcp-serve` 状态目录。

## 故障排查

监督进程和隧道的诊断信息保存在 `<配置环境>/mcp-serve/endpoint/` 下的 `server.log`、`tunnel.log`。排查连接问题时，先查看 `kt mcp-serve status --json`，再结合日志判断。

| 现象 | 检查与处理 |
| --- | --- |
| `start` 返回非零，但本地服务似乎已经运行 | 查看 `state`、`local_ready`、`public_ready`、`tunnel_state` 和最近公网检查时间；区分公网尚未连通、管理通道异常与本地启动失败。若监督进程尚未接管就超时，可增加 `--wait` 后重试 |
| `setup` 成功，但无法从客户端连接 | `setup` 不验证公网连通性。确认入口转发到所选回环端口、服务公网就绪，并确认客户端填写的是完整连接 URL 而不是 origin |
| 本地端口被占用 | 检查占用情况，或用 `setup --port` 保存其他端口；`external` 入口的转发目标也需相应调整，再启动服务。多个配置环境需要使用不同端口 |
| 报错 `Global MCP configuration must be an object without workspace` | 工具配置文件现在是全局的，删除其中的 `workspace` 字段，改用 `workspace add` 注册目录 |
| 工具调用报错 `Unknown workspace` | 名称拼写错误或尚未注册；调用 `workspaces` 查看已注册的名称 |
| `workspaces` 中某个工作区为 `unavailable` | 查看其 `error`：常见原因是目录已被删除或移动、插件加载失败。修复后下一次调用会重新加载；目录已移动时，移除旧注册并重新 `workspace add` |
| `workspace remove` 报错 `Workspace is busy` | 该工作区仍有运行中的调用、任务或未关闭的会话；先完成或关闭它们，或使用 `--force` |
| 报错 `Workspace command outcome is unconfirmed` | 命令可能已经执行；先运行 `workspace list` 确认，再决定是否重试，不要直接重复执行 |
| 状态显示 `degraded`，或报错 `Management unavailable` | 本地管理通道异常；已有工具调用不受影响，但需要停止并重新启动端点后才能执行 `workspace` 命令 |
| 修改配置后没有生效 | 查看 `pending_changes`、`restart_required`，停止后再启动；重复 `start` 不会重启。若改的是委派目标定义或 ngrok 配置文件的内容，状态差异不会检测它 |
| 增加了委派目标，但客户端找不到工具 | 修改目标清单后需要重启服务器，并刷新客户端工具栏表 |
| 后台任务完成后没有收到回复 | 后台完成不会自动唤醒客户端对话；主动调用 `job_status` 或 `job_wait` |
| 委派返回 busy，但没有活动的 MCP 委派 job ID | 生物可能正在处理自动触发轮次；检查 `delegation_sessions` 的实时状态和 `delegation_history` |
| 状态显示 `unresponsive` | 运行状态超过 30 秒未更新，不一定表示工具已停止执行；结合日志判断，原因见 [进程与隧道恢复机制](#进程与隧道恢复机制) |
| 报错 `Invalid saved endpoint` | 端点记录损坏，见 [密钥泄露或端点记录损坏](#密钥泄露或端点记录损坏) |
| `rotate` 报错 `MCP instance lock is busy` | 服务仍在运行，先执行 `stop`；如果已经停止，稍后重试 |
| 重启后旧 `job_id` / `session_id` 不可用 | 服务器重启创建新实例，不自动恢复旧任务或会话；持久化文件与稳定连接 URL 不会延长旧 MCP 句柄的有效期 |

## 访问与隔离边界

完整密钥 URL 是**持有者凭据**，不是 OAuth 或 ChatGPT 账号身份；持有 URL 的人即可访问该端点上所有已注册工作区的工具。`setup` 摘要、状态和生命周期命令的 JSON 输出会隐藏密钥，但人类可读的就绪启动输出和 `url` 命令会主动显示完整 URL。客户端只能查看已注册的工作区，不能远程注册、移除工作区或修改配置。

工作区之间的隔离是**运行状态隔离，不是权限隔离**：每个工作区有独立的任务、文件读取记录和委派会话，但它们运行在同一个进程中、使用同一份密钥，而且 `bash` 等工具本身可以访问工作区以外的路径。不要把不同工作区当作安全边界；需要真正隔离的访问范围时，使用不同的配置环境（不同的密钥和进程），并考虑操作系统层面的隔离。

同一工作区的所有已认证客户端共享该工作区的读取记录、任务，以及委派会话与历史的访问权限。不要把不同客户端或不同对话当作权限隔离边界。

委派实例以所选工作区为工作目录，不同对话共享目录中的文件，不创建 worktree 或文件系统隔离。MCP 不额外增加路径限制；委派目标的工具、插件和自动触发器遵循目标配置，**不受直接 MCP 工具白名单及其策略约束**。需要的运行限制和沙箱策略应配置在目标定义及其插件中。

HTTPS 隧道在服务商处终止 TLS，不应假设服务商无法看到明文。

### 密钥泄露或端点记录损坏

密钥泄露或需要定期更换时，停止服务后用 `rotate` 生成新密钥：

```powershell
kt mcp-serve stop
kt mcp-serve rotate
kt mcp-serve start
kt mcp-serve url
```

`rotate` 替换当前配置环境中端点的密钥，因此对该端点上的所有工作区同时生效；origin、接入模式、端口、配置文件路径和工作区注册都保持不变，其他配置环境不受影响。它只能在服务停止时运行，也不会替你停止服务：实例仍在运行时会报错 `MCP instance lock is busy`，不做任何修改。执行时没有二次确认，完成后服务仍保持停止。轮换只要求已有有效的端点记录，不要求 ngrok 或工具配置等依赖可用。

`rotate` 的普通输出和 `--json` 输出都不包含密钥或连接 URL；用 `url` 获取新 URL，并更新所有客户端。重新启动后，旧 URL 不再通过认证。建议逐条执行上面的命令，确认 `stop` 和 `rotate` 都成功后再继续。使用非默认配置环境时，每条命令都要带上相同的 `--home-dir`。

`setup` 仍然不会更换密钥。如果在轮换前已经打开了 `setup` 向导，保存时会报配置冲突，需要重新运行 `setup`。

端点记录损坏时，`rotate`、`setup` 和其他生命周期命令都会报错 `Invalid saved endpoint; restore it explicitly`。此时按以下步骤重新生成端点：

1. 运行 `kt mcp-serve stop`。必须先停止服务，再移动记录。该命令仍会停止运行中的实例，但结束时可能报错，可以忽略。
2. 将 `<配置环境>/mcp-serve/endpoint/connection.json` 移出原目录作为备份。同目录的 `workspaces.json` 不需要移动，工作区注册会保留。
3. 重新运行 `kt mcp-serve setup`。这相当于首次配置：需要重新提供 origin、模式、端口、`--config` 等设置，保存时会生成新密钥。
4. 运行 `kt mcp-serve start`，在客户端中把旧 URL 替换为新 URL。

如果你有完好的备份，也可以在停止服务后用备份覆盖 `connection.json`，这样会保留原密钥和 URL。如果备份中的密钥可能已经泄露，恢复后应立即运行 `rotate`。工作区注册表本身损坏时，命令会报错 `Invalid workspace registry`；可以同样移走 `workspaces.json`，再用 `workspace add` 重新注册。

## 高级参考

### 命令参数与非交互使用

配置参数属于 **`setup`**，而不是 `start`：

| 命令 | 主要参数 |
| --- | --- |
| `setup` | `--mode`、`--origin`、`--port`、`--config`、`--ngrok-bin`、`--ngrok-config`、`--cloudflared-bin`、`--cloudflare-tunnel-id`、`--cloudflare-credentials`、`--tunnel-client-bin`、`--openai-tunnel-id`、`--openai-key-file`、`--probe-proxy`、`--clear-probe-proxy`、`--clear-config`、`--clear-ngrok-config`、`--non-interactive` |
| `start` / `restart` | `--wait`，仅控制启动等待；`--download`，不询问就下载临时网址需要的 `cloudflared`；`start` 还有 `--temporary`。不接受上述配置参数 |
| `url` | `--configured`，获取下一次启动使用的 URL。`openai` 模式下改为显示要选择的隧道 |
| `rotate` | 无专用参数；仅在服务停止时替换密钥，保留其他设置 |
| `workspace add NAME PATH` / `workspace list` / `workspace remove NAME` | `remove` 支持 `--force` |
| `migrate` | `--workspace PATH`、`--name NAME`（均必填）、`--legacy-state-dir PATH` |
| 所有子命令 | `--home-dir PATH`，选择配置环境；默认使用 `KT_CONFIG_DIR` 或 `~/.kohakuterrarium` |
| 除 `url` 外的所有子命令 | `--json`，输出不含 MCP 密钥的 JSON |

没有已保存的配置时，`start` 使用临时网址。脚本中可显式选择一种接入模式；以下两条是替代方案，不需要连续执行：

```powershell
kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-fixed-domain.example
kt mcp-serve setup --non-interactive --mode external --origin https://your-domain.example
```

非 TTY 输入、`--non-interactive` 或 `--json` 会关闭 `setup` 的所有交互提示；缺少必要参数时返回非零退出码。交互模式下的命令行参数用于预填向导。

各命令的退出码：

| 退出码 | 情况 |
| --- | --- |
| 0 | 命令成功；对 `start` 与 `restart` 而言，表示状态为 `ready` 且已通过公网就绪检查。交互式 `setup` 在确认环节选择不保存时也返回 0 |
| 1 | `start` 或 `restart` 结束时尚未 `ready`（本机服务可能已在运行）；配置、依赖项、锁或进程出错，例如没有已保存配置、另一条生命周期命令仍在运行、`stop` 在 20 秒内未能停止实例、对运行中的端点运行 `rotate`、`workspace` 命令被拒绝或结果未确认；交互式 `setup` 被 Ctrl+C 或 EOF 中断 |
| 2 | 命令行参数不合法 |

使用 `--json` 时，出错的命令输出 `{"error": "..."}`。

保存前会检查 origin 与本机依赖项：解析工具配置、确认能找到所选的托管隧道可执行文件、确认明确指定的 ngrok 配置文件可读取，确认 Cloudflare 凭证与隧道 UUID 相符，以及确认 OpenAI 密钥文件以纯文本存放一把密钥。ngrok 配置文件的内容由 ngrok 在启动时验证，本机端口是否被占用也在启动时检查。

### 进程与隧道恢复机制

后台监督进程为每个配置环境持有操作系统文件锁，单凭旧 PID 不会认定进程归属。停止请求和 `workspace` 管理命令都通过私密本地文件携带当前运行标识，不通过远程管理接口发送；旧的请求不能作用于新一轮实例。管理命令的结果会在本地确认，未确认的命令不会被自动重放。

公开连接故障不会触发随机域名回退，也不会创建新的工具实例。只有临时网址会在它的 `cloudflared` 结束时换成另一个；任务与会话不受影响。托管隧道结束后会以 1–30 秒的有界退避重试；仍在运行的隧道自行处理网络重连。监督进程会定期检查公开端点的实例身份，不下载任务内容。

ngrok 子进程不继承 HTTP 代理环境变量；cloudflared 保留它们，但不继承会冲突的隧道 token 或凭证环境变量；`tunnel-client` 保留连往 OpenAI 的代理，但不从环境继承密钥、目标或监听地址。系统代理不会更改。归属管线让隧道守护进程能在监督进程意外结束时回收自己的子进程。

Windows 上短暂占用文件的读取者可能延迟状态文件的原子更新。此类诊断写入失败不会停止工具执行；运行状态超过 30 秒未更新时会显示为 `unresponsive`，而仍被持有的归属锁会阻止重复启动。

### 委派运行时与团队协作范围

生物使用 KT 无界面 I/O，并保留命名输出和触发器。生态瓶配方不是委派目标：团队任务的关联、完成和取消需要单独的协作协议；内部使用生态瓶承载生物，并不提供这套团队级语义。

### 嵌入 ASGI 应用

`api.mcp_tools.create_app(config, secret=..., port=..., public_origin=...)` 返回 ASGI 应用，支持两种模式：

- **注册工作区模式**：传入不含 `workspace` 的全局工具配置（`GlobalToolsConfig`）和 `registry=WorkspaceRegistry(...)`，可选 `base_dir`。行为与 `kt mcp-serve` 相同，提供 `workspaces` 工具，其他工具需要 `workspace_id`。
- **固定工作区模式**：传入绑定 `workspace` 的 `MCPToolsConfig`，不传 `registry` 和 `base_dir`。只服务这一个目录，不提供 `workspaces` 工具，工具也不接受 `workspace_id`。

运行其 lifespan，并**关闭宿主访问日志**。所有请求（包括发现）都需要精确的密钥路径，或是路径 `/mcp` 加上标头 `KT-MCP-Secret` 中的密钥。SDK 看到的是已脱敏的路径，并校验允许的 Host/Origin。不要挂载未受保护的副本，也不要同时公开 Studio 管理 API。

## 参阅

- [MCP 客户端配置](mcp.md)：将外部 MCP 工具接入生物。
- [生物配置](creatures.md)：定义本地委派目标。
- [子代理](sub-agents.md)：子代理能力与配置。
- [反向代理部署](deployment-reverse-proxy.md)：维护外部 HTTPS 入口。
