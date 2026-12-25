---
title: 在外面使用
summary: 用手机或平板使用电脑上的 KT，或让 ChatGPT 这类 Agent 使用电脑。开关会打开一个有检查的入口，扫描二维码配对设备，核对数字后允许它。
tags:
  - guides
  - deployment
  - mobile
  - phone
  - remote
---

# 在外面使用

这一页说明怎么在手机、平板或另一台电脑上使用你的 KT，以及怎么[让 ChatGPT 这类 Agent 使用这台电脑](#让-agent-使用这台电脑)。生物仍在这台电脑上运行；要让生物也在第二台电脑上运行，请看 [使用多台机器](laboratory.md)。

在家里走自己的网络，出门在外走 Cloudflare 或 ngrok，见[连接方式](#连接方式)。

电脑上的开关会为其他设备打开一个网址。用手机扫描二维码、核对数字，再允许手机。整个过程不需要密码。

这个开关默认是关闭的。KT 重新启动后，只有原本开着的[固定网址](#连接方式)会自动再打开。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 打开或关闭 | 设置 → **手机与远程** | | `kt serve tunnel`、`kt serve tunnel close` |
| 选择另一种连接方式 | 设置 → **手机与远程** | | `kt serve tunnel --way <way>` |
| 允许新的设备 | 电脑上或配对过的设备上的询问 | | `kt serve tunnel` 的询问 |
| 查看与删除设备 | 设置 → **手机与远程** → **已配对的设备** | | `kt serve tunnel status`、`kt serve tunnel remove <id>` |
| 让 ChatGPT 这类 Agent 进来、看它做了什么、删除它 | 设置 → **手机与远程** → **Agent** | | [`kt mcp-serve`](mcp-server.md) |

## 打开

1. 在电脑上打开 **设置 → 手机与远程**，按 **家庭网络** 旁的 **打开**。KT 会先确认没有配对就进不来，再显示二维码。
2. 用手机的相机扫描二维码，手机会显示一组数字。
3. 电脑会询问是否允许这部手机。核对数字后按允许。配对过的设备和登录的管理员的网页也会询问，所以人在外面也能加入新设备。
   如果关掉这个问题，手机最多再等五分钟；可以到设置的同一处回答。

在终端中（例如通过 SSH）：

```bash
kt serve tunnel                  # 打开、打印二维码、询问是否允许手机
kt serve tunnel status           # 网址与已配对的设备
kt serve tunnel remove <id>      # 移除设备
kt serve tunnel close            # 关闭
kt serve tunnel --way ngrok      # 用家庭网络以外的方式打开
kt serve tunnel allow-public     # KT 没有登录时，放行你自己的隧道
kt serve tunnel refuse-public    # 改回拒绝
kt serve tunnel page             # 让另一个 KT 的网页使用这个 KT
```

KT 必须正在运行（`kt serve start` 或桌面应用）。KT 需要登录时这些命令也能用：它们使用配置文件夹中只有你能读取的密钥文件。

二维码的有效时间是 5 分钟，只能用于一台设备。输入错误五次后就会失效。

### 放到主屏幕

把 KT 添加到手机或平板的主屏幕，打开时就没有浏览器的地址栏：

- **iPhone、iPad**：在 Safari 点 **分享**，再点 **添加到主屏幕**。主屏幕上的 KT 算是另一台设备，
  第一次打开时会问代码：在电脑上按 **显示二维码**，输入那八个字。要收 KT 的通知也要用这个方式。
- **Android**：在 Chrome 的菜单点 **添加到主屏幕**。它沿用 Chrome 已经完成的配对。

请用[固定网址](#连接方式)或在家庭网络这样做。临时网址每次打开都不一样，图标之后就打不开了。

### KT 关着时的通知

生物在等你回答、你交代的一轮做完，或 [Gems](gems.md) 有结果时，就算网页关着、手机锁着，手机也能通知你。在那部手机上打开
设置 → **通知**，开启 **KT 关着时也通知**；点 **试试看** 会马上发一条。**回复完成时**和 **Gems 有结果时**可以各自关掉。点通知会打开那个问题，回答是在 KT 里，不在通知上。

- 网页必须用 `https` 网址：你在 Cloudflare 上自己的域名、ngrok，或你自己的代理服务器。在运行 KT 的那台电脑上，
  浏览器不需要。家庭网络没有 `https`，从那里进来的手机收不到通知，页面上会说明。临时网址在重新打开前都能用，之后点通知就打不开了。
- iPhone 和 iPad（iOS 16.4 以上）只有[主屏幕上](#放到主屏幕)的 KT 能用：请在那里开启。
- 在一台设备上回答后，其他设备上的通知会消失。KT 正开在你眼前的那台设备不会收到通知。有人正在别的设备上看着的问题，要等他没回答就离开才会发出。
- 浏览器在推送服务的地址变了，会自己告诉 KT，没有开着网页也一样。
- 关掉、移除（任何一台设备的同一页都能移除）、在那里登出，或移除配对之后，那台设备就不会再收到任何东西。

**别人看得到什么。** 在你开启之前，KT 不会传任何东西给推送服务。开启之后，每条通知都会经过浏览器厂商的推送服务：
Chrome 是 Google，Firefox 是 Mozilla，Safari 是 Apple，Edge 是 Microsoft。它看得到你电脑的网络地址、消息是给哪个订阅的、
何时发出，以及大概多长。它读不到内容：内容是为你的浏览器加密的（Web Push，RFC 8291）。KT 以项目的网址作为发件人，
不含任何关于你的资料。密钥和设备列表放在[配置文件夹](settings.md)的 `push` 里。

## 连接方式

| 方式 | 网址 | 加密 |
|---|---|---|
| 家庭网络 | `http://<电脑的地址>:8031` | 否 |
| Cloudflare 临时网址（实验功能） | `https://<随机的词>.trycloudflare.com` | 是，到 Cloudflare 为止 |
| Cloudflare 上你自己的域名 | `https://<你取的名称>` | 是，到 Cloudflare 为止 |
| ngrok | 你的 ngrok 账号的固定网址 | 是，到 ngrok 为止 |

**家庭网络** 给同一个 Wi-Fi 或有线网络上的设备使用。连接没有加密：同一个网络上的其他人可能看到内容，并复制配对信息。请只在信任的网络上使用。如果手机连不到电脑，请确认电脑的防火墙允许 Python 在专用网络上接受连接。

**Cloudflare 临时网址**在任何地方都能用，不需要账号。在终端中：
`kt serve tunnel --way cloudflare-quick`。

- 需要 Cloudflare 的程序 `cloudflared`。KT 会从 Cloudflare 在 GitHub 上的发布页下载
  （20 到 56 MB），指纹和公布的相同才会启动。你自己安装的 `cloudflared` 会直接使用。
- 每次都是新的网址。关闭、KT 重新启动或 `cloudflared` 结束时网址就失效，设备要重新配对。
  没有人使用时不会自动关闭。
- 所有内容都会经过 Cloudflare，它看得到。
- Cloudflare 提供这种网址是为了测试，不保证一直能用，同时最多 200 个请求，并适用
  [它的条款](https://www.cloudflare.com/website-terms/)。

**Cloudflare 上你自己的域名**网址不会变，配对过的设备不用重新配对。需要 Cloudflare 账号（免费的就可以），你的域名由它管理，也需要上面说的 `cloudflared`。在终端中：`kt serve tunnel --way cloudflare-fixed`。

1. 按 **设置**，再按 **登录**。电脑的浏览器会打开 Cloudflare 的页面，在那里选择你的域名。`cloudflared` 会把登录信息存在你用户的 `.cloudflared` 文件夹。已经有的登录信息会直接使用。
2. 输入还没用过的名称，例如 `kt.example.com`。KT 会在你的账号里创建隧道和 DNS 记录，不会取代已经存在的记录。

**ngrok** 的网址也不会变。请自己[安装 ngrok](https://ngrok.com/download)，KT 不会下载它。在终端中：`kt serve tunnel --way ngrok`。

1. 按 **设置**，粘贴[你账号的密钥](https://dashboard.ngrok.com/get-started/your-authtoken)。KT 把它存在配置文件夹，不会再显示。
2. 网址留空就使用账号的免费网址，也可以输入付费方案的网址。

ngrok 的免费方案每月有上限（20,000 个请求和 1 GB），第一次打开前会先显示提醒页。

两种固定网址都一样：

- 原本开着的网址，在 KT 启动时和连接中断后会自动再打开，按 **关闭** 就不会。
- 如果 `kt mcp-serve` 也开着同一个网址，两边都会说明，见[两个程序用同一个网址](mcp-server.md#两个程序用同一个网址)。
- 两个 KT 服务器共用同一个配置文件夹时，只有一个会打开这个网址；它停止后由另一个接手。
- 所有内容都会经过该公司，它看得到。
- **重新设置**（`kt serve tunnel forget <way>`）会关闭网址，并从 KT 移除它的设置和设备。隧道和 DNS 记录会留在你的 Cloudflare 账号，登录信息会留在 `.cloudflared`。KT 下次会再使用同一个隧道，不再需要的东西请在那里删除。

## 配对过的设备能做什么

你在电脑上能做的所有事：终端、API key、账号、MCP 服务器、更新，这个开关本身，以及允许新设备。所以请只允许你愿意把键盘交给它的设备。

设备如果关闭自己正在用的网址，或改用其他方式，就会断开，直到有人再打开。网址关闭时，还开着的页面会说明；只是连接中断时，会自动再连上。

如果 KT 有[用户账号](authentication.md)，会先配对，再登录。

每个有账号的人都能带自己的手机进来：管理员开着网址时，**设置 → 手机与远程**会显示代码和网址，自己核对数字后允许，也在那里删除。手机能做的，就是登录的那个账号能做的；打开、关闭和设置网址仍然只有管理员可以。没有开着的网址时，会显示页面自己的网址，在同一个网络里可以使用。

## 已配对的设备

列表会显示每台设备，以及它上次使用的时间。**移除** 会让它立刻断开。设备会一直保持配对，直到你移除它；90 天没有使用的会标示出来。在设备上使用 **设置 → 手机与远程 → 解除配对** 也有相同效果。

## 让 agent 使用这台电脑

ChatGPT、Claude、Claude Code，和其他支持 MCP 的 Agent，都能在这台电脑的文件夹里工作：读写文件、执行命令。全部都在 **设置 → 手机与远程 → Agent**，不需要终端。

1. 选一个或多个文件夹。Agent 执行的命令也碰得到电脑的其他地方；文件夹是它工作的位置，不是围墙。
2. 选 Agent 怎么连到这台电脑，也就是[连接方式](#连接方式)里能从互联网连进来的那几种。这里没有家庭网络，因为登录需要加密的网址。
3. 按 **打开**。页面会显示网址，和 ChatGPT、Claude 等 Agent 的步骤。
4. Agent 会打开一个有数字的页面，电脑也会显示同一个数字并询问，按 **允许**。每个 Agent 只要一次。

按下 **打开** 或 **显示步骤** 后的 15 分钟内，询问会自动跳出来；之后则列在同一个页面上。一个请求最多等十分钟。

| Agent | 怎么进来 |
|---|---|
| ChatGPT、claude.ai | 照页面上的步骤粘贴网址，再按允许 |
| Claude Code | `claude mcp add --transport http kt <网址>`，再用 `/mcp` 登录 |
| 不会登录的 Agent | **其他 → 生成网址**：专用、含钥匙的网址。拿到这个网址的人就进得来 |

你的账号要能加入自己的服务器：

- ChatGPT：[商务、企业和教育方案](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta)确定能用；商务方案要由管理员或所有者加入。其他方案 OpenAI 没有说明：在 `chatgpt.com/plugins` 按 **+**，没有 **Add custom MCP server** 就是你的账号还不能用。不用到设置里找开发者模式，用不到它。
- Claude：[每个方案都可以，免费方案一个](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)。Team 和 Enterprise 要由所有者先加入。

**临时网址**每次都不同。KT 结束或连接中断后，要在 ChatGPT 或 Claude 里移除 KT、用新网址重新加入，再允许一次。用你自己的域名或 ngrok 时，重新启动后会自动再打开，不会再问。

**OpenAI 的隧道**只给 ChatGPT 用，没有公开网址。这是实验功能：用 OpenAI 的程序和替身服务试过，还没有用真的账号试过。

1. 在 OpenAI 平台创建一条[隧道](https://platform.openai.com/settings/organization/tunnels)，和一把有隧道 **Read**、**Use** 权限的[密钥](https://platform.openai.com/settings/organization/api-keys)。
2. 下载 [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) 并解压。KT 不会代为下载。在 Mac 上请先在终端里运行一次：macOS 可能要你先允许它运行。
3. 选 **OpenAI 的隧道**，填隧道的代号、密钥，和程序的位置。KT 把密钥存在配置文件夹，不会再显示。然后按 **打开**。
4. 在 ChatGPT 的 **Connection** 选 **Tunnel**，不用贴网址。

这里没有登录，所以也不会询问：在 OpenAI 能使用这条隧道的人就进得来。ChatGPT 和其他 Agent 一样有自己的一行；**移除** 也会关闭隧道。请让页面和 `kt mcp-serve` 各用一条隧道：共用一条时，OpenAI 可能把请求送到[其中任何一边](mcp-server.md#两个程序用同一个网址)，两边都会说明。

每个允许过的 Agent 自己一行，看得到上次使用的时间。**详情** 列出 KT 启动后最近的 50 次调用，还有两个开关：

| 开关 | Agent 得到什么 |
|---|---|
| **使用屏幕** | 在[电脑操作](computer-use.md)选的地方有自己的桌面 |
| **管理 KT** | 整个 KT，和管理 KT 的[共生者](symbionts.md)一样：会话、生物，和它们的问题 |

改了之后，要在 ChatGPT 或 Claude 里刷新 KT 的工具，它们不会自己看。**移除** 会立刻把一个 Agent 挡在外面，结束它启动的命令，并删除那些命令的结果，要再允许才能回来。**关闭** 会对所有 Agent 这样做。

每个 Agent 只看得到自己那些命令的结果。别的 Agent 的命令，它只看得到现在正在执行的，看不到输出；挡到它时，它可以停掉。使用同一把密钥的脚本算作同一个 Agent。

手机和 Agent 是分开的：两边各自打开和关闭。它们可以用同一种连接方式、共用网址，也可以各用一种。Agent 碰不到 KT 自己的页面；只开给 Agent 的网址，配对过的手机也进不来。

[`kt mcp-serve`](mcp-server.md) 在终端里做同样的事，不需要 KT 服务器。两者用同一份文件夹列表，也可以同时开着，各有自己的网址；同一个固定网址则由先打开的那一个使用。

## 其他 KohakuTerrarium 的网页

一个 KT 的网页可以使用另一个 KT：在它的服务器列表中按 **添加服务器**。如果网页来自互联网，例如 `https://kt.example.com`，而你要添加的 KT 没有登录，那个 KT 会等你允许这个网页后才响应。否则你打开的任何网站都能使用你的电脑。自己网络上的网页不需要任何步骤。

1. 在你要使用的 KT 的电脑上打开 **设置 → 手机与远程**，在 **允许另一个网页** 按 **显示代码**（终端中是 `kt serve tunnel page`）。
2. 在另一个网页上，把这个 KT 添加为服务器，并输入代码。
3. 电脑会询问是否允许这个网站。核对数字后按允许。

如果输入另一个网页的网址（`kt serve tunnel page https://kt.example.com`），还会得到一个已填好代码的链接；其他设备连得到这个 KT 时，也会有二维码。

代码的有效时间是 5 分钟，只能用于一个网页。网站无法自己让电脑弹出询问，它必须有代码。允许的范围只有那个浏览器中的那个网站，它会列在 **已配对的设备** 中，按 **移除** 会立刻断开。它能做的事和配对过的设备一样。

桌面应用没有这种代码：它只响应自己的窗口。

设置了[主机令牌或必须登录的账号](authentication.md)，或按过 **我已自行保护** 之后，网页都不需要代码。

## 如何保护

- 网址通往一个独立的端口，每个请求都会先检查。KT 自己的端口不会对外开放。
- 没有配对的设备不管请求哪个路径，都只会得到配对页面。
- 显示二维码前，KT 会像陌生人一样连到自己的网址，之后每 30 分钟再试一次。如果进得去，就会关闭网址。
- KT 只存储设备密钥的哈希值。

## 前面再加一道 Cloudflare 的登录

用自己的域名时，可以让 Cloudflare 先要求登录，才看得到 KT（Cloudflare Access，属于 Zero Trust）。这不是必要的：KT 自己会检查每个请求。

1. 先在 KT 打开这个网址。
2. 到 [dash.cloudflare.com](https://dash.cloudflare.com) 打开 **Zero Trust**。第一次要取团队名称并选方案；免费方案也会要你填付款资料，但不收费。
3. **Access controls → Applications → Create new application → Self-hosted and private → Add public hostname**，选 KT 的网址。
4. 新增一条规则，动作选 **Allow**，对象选 **Emails**，填你自己的邮箱。
5. 也给 Agent 用的话，再打开这个应用：**Edit → Destinations → Manage public paths**，加入 `/agents/*` 和 `/.well-known/*`。这些路径只由 KT 检查；有数字的那个页面仍在登录后面。

KT 检查自己的网址时认得 Cloudflare 的登录，会让网址继续开着。

## 自己架设的隧道

没有设置登录时，KT 会拒绝从互联网来的请求，例如经由你自己运行的 `cloudflared` 或 `ngrok`。否则任何知道网址的人都能使用你的电脑。请见[来自互联网的请求](authentication.md#来自互联网的请求)。

如果你的隧道或代理已经会检查谁能进来，请在这种请求被拒绝后，到电脑上的 **设置 → 手机与远程** 按 **我已自行保护**。没有屏幕的服务器请运行 `kt serve tunnel allow-public`。按 **改回拒绝** 就会复原。
