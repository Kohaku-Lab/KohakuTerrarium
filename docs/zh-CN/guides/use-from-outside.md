---
title: 在外面使用
summary: 用手机或平板连电脑上的 KT，或让 ChatGPT 这类 Agent 使用这台电脑。打开开关就有一个带把关的网址，扫二维码配对设备，核对数字后允许它。
tags:
  - guides
  - deployment
  - mobile
  - phone
  - remote
---

# 在外面使用

这一页讲怎么在手机、平板或另一台电脑上用你的 KT，以及怎么[让 ChatGPT 这类 Agent 使用这台电脑](#让-agent-使用这台电脑)。生物还是在这台电脑上运行；想让它们也在第二台电脑上运行，见[使用多台机器](laboratory.md)。

在家走你自己的网络，出门走 Cloudflare 或 ngrok，见[连接方式](#连接方式)。

在电脑上打开一个开关，就给其他设备开了一个网址。你用手机扫二维码、核对数字，再允许这部手机。全程不用密码。

开关默认是关的。KT 重启后，只有之前开着的[固定网址](#连接方式)会自己重新打开。

## 在哪里设置

| 要做什么 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 打开或关闭 | 设置 → **手机与远程** | | `kt serve tunnel`、`kt serve tunnel close` |
| 换一种连接方式 | 设置 → **手机与远程** | | `kt serve tunnel --way <way>` |
| 允许新设备 | 电脑上或已配对设备上弹出的询问 | | `kt serve tunnel` 里的询问 |
| 查看、移除设备 | 设置 → **手机与远程** → **已配对的设备** | | `kt serve tunnel status`、`kt serve tunnel remove <id>` |
| 让 ChatGPT 这类 Agent 进来、看它做了什么、移除它 | 设置 → **手机与远程** → **Agent** | | [`kt mcp-serve`](mcp-server.md) |

## 打开

1. 在电脑上打开 **设置 → 手机与远程**，点 **家庭网络** 旁边的 **打开**。KT 先确认没配对的设备进不来，然后显示二维码。
2. 用手机相机扫码。手机上会出现一个数字。
3. 电脑会问要不要允许这部手机。核对数字后允许。已配对的设备，以及登录了的管理员的页面，也会弹出同样的询问，所以人在外面也能添加设备。把询问关掉的话，手机最多再等五分钟；可以到设置的同一个地方回答。

在终端里（比如通过 SSH）：

```bash
kt serve tunnel                  # open, print the QR code, ask about the phone
kt serve tunnel status           # address and paired devices
kt serve tunnel remove <id>      # remove a device
kt serve tunnel close            # close it
kt serve tunnel --way ngrok      # open another way than the home network
kt serve tunnel allow-public     # let your own tunnel in without a login of KT
kt serve tunnel refuse-public    # undo that
kt serve tunnel page             # let the page of another KT use this one
```

KT 得在运行中（`kt serve start` 或桌面应用）。KT 要求登录时这些命令也能用：它们用配置目录里一个只有你能读的密钥文件。

一个配对码 5 分钟内有效，只能配对一台设备。输错五次就作废。

<a id="android-app"></a>

### Android 应用

应用一次只显示一个 KT，第一次启动时问你它跑在哪里：

- **连到我的电脑**：KT 跑在电脑上，用电脑的文件和程序，Claude Code 和 Antigravity 也能用，手机只当屏幕。应用一启动就打开相机：按上面的步骤在电脑上打开家庭网络，把二维码对进取景框；或者选 **改为输入网址**，填网址和八个字符的配对码。电脑上还没装 KT 的话，应用里有那行安装命令，可以发给自己。核对数字，在电脑上允许这部手机。
- **在这部手机上运行**：KT 和生物都在应用里跑，文件存在手机上。应用自带 bash 和 Git，Claude Code 和 Antigravity 也可以[装在里面](connect-agents.md#在-android-app-里不用电脑)。电脑上的其他程序这里没有，生物也没有浏览器可用。

第一页顶部有一行写着 KT 跑在哪里。点它就能换；设置 → **手机与远程** → **KT 在哪里运行** 也行。两边都保持原样，应用打开上次用的那个。用的是电脑时，KT 不在手机上运行。

在应用里保存的东西，不管是文件、图片还是对话，都进手机的“下载”文件夹。输入框旁边的 **+** 可以添加手机里的文件、图片和照片。

电脑没响应时，应用会告诉你，并让你先用手机上的；电脑一响应，它自己切回去。用手机的相机应用扫码，会在浏览器里打开，而不是在这个应用里：两边的配对是分开的。

不管 KT 跑在电脑还是手机上，应用还带来这些：

- **能直接回答的通知**：在设置 → **通知** 里开启。通知上写着谁在问、有哪些选项，点一个或自己输入都行。应用没在运行也发得出去；电脑连不上时，回答会等到连上再发。需要你允许的事和交上来的成果要进 KT 决定。生物在做你交代的事、你又不在应用里时，会有一条静音通知写着谁在做、做了多久。
- **分享**：在任何应用点分享，选 KT，或直接选第一排的生物；选中文字后，菜单里有 **交给 KohakuTerrarium**。内容会放进输入框，由你发送。
- **桌面和快速设置**：设置 → **手机与远程** 可以添加小组件（显示谁在等你）、把一只生物放到桌面（点一下就打开对话），还有一个写给 KT 的图块。长按 KT 的图标会列出最近用过的生物。
- **用说的**：输入框里的麦克风会打开手机自带的语音输入，听到的字放进输入框。KT 本身听不到声音。

对话里的角色会跟着手机倾斜；在 Android 设置里打开 **移除动画** 后就不动了。

### 放到主屏幕

把 KT 添加到手机或平板的主屏幕，打开时就没有浏览器的地址栏和工具栏：

- **iPhone、iPad**：在 Safari 里点 **共享**，再点 **添加到主屏幕**。主屏幕上的 KT 算一台独立的设备，所以第一次打开会要一次配对码：在电脑上点 **显示二维码**，输入那八个字符。要收 KT 的通知也得走这种方式。
- **Android**：在 Chrome 菜单里点 **添加到主屏幕**。它沿用 Chrome 的配对。

请在[固定网址](#连接方式)或家庭网络下这么做。临时网址每次打开都换一个，图标点开就连不上了。

### KT 关着时的通知

页面关着、手机锁着的时候，手机也能告诉你：某只生物在等你回答、你让它做的一轮做完了、你的 [Gems](gems.md#它怎么告诉你) 查到了什么，或有人[给了你一份副本](give-a-copy.md)。在那部手机上打开设置 → **通知**，开启 **KT 关着时也通知**；点 **试试看** 马上发一条。点通知会打开那个问题。**回复完成时**、**Gems 有结果时**，以及服务器上有其他账号时的 **有人给你发副本时**，都能单独关掉。用浏览器时要进 KT 回答；用 [Android 应用](#android-app) 可以直接在通知上回答。

- Android 应用不需要 `https`，家庭网络也行。用浏览器时，页面需要 `https` 网址：Cloudflare 上你自己的域名、ngrok，或你自己的反向代理。KT 所在电脑上的浏览器不需要。家庭网络没有 `https`，从那里进来的手机收不到通知，页面上会说明。临时网址在重新打开之前能用，之后点通知就打不开了。
- iPhone 和 iPad（iOS 16.4 及以上）只有[主屏幕上](#放到主屏幕)的 KT 支持通知：在那里开启。
- 在一台设备上回答后，其他设备上的通知会撤掉。KT 正开在你眼前的那台设备不会收到。有人正在另一台设备上打开看着的问题，要等他没回答就离开才会发出。
- 浏览器在推送服务上的地址变了，会自己告诉 KT，没开着页面也一样。
- 几个服务器共用一个 KT 目录，比如桌面应用和 `kt serve`？任何一个里发生的事，设备只收到一次。点开通知打开的是你开启通知时用的那个服务器：新内容在那里就能看；问题要等对应的对话不再开在另一个服务器上，才能回答。
- 关掉通知、移除设备（任何设备的同一页面都能移除）、在那台设备上退出登录，或移除它的配对之后，它就再也收不到任何东西。

**别人能看到什么。** 开启之前，KT 不向任何推送服务发东西。开启之后，每条通知都经过浏览器厂商的推送服务：Chrome 走 Google，Firefox 走 Mozilla，Safari 走 Apple，Edge 走 Microsoft。Android 应用走的也是 Google；手机没有 Google 服务时，装了 [ntfy](https://ntfy.sh) 这类支持 UnifiedPush 的应用就由它发送。KT 跑在手机上时，通知不会离开手机。推送服务能看到你电脑的公网地址、消息发给哪个订阅、什么时候发的、大概多长。正文它读不了：已经为你的浏览器加密过（Web Push，RFC 8291）。发件人一栏 KT 填的是项目网址，不带任何关于你的信息。密钥和设备列表存在[配置目录](settings.md)的 `push` 文件夹里。

## 连接方式

| 方式 | 网址 | 是否加密 |
|---|---|---|
| 家庭网络 | `http://<电脑的地址>:8031` | 否 |
| Cloudflare 临时网址（实验功能） | `https://<随机单词>.trycloudflare.com` | 是，到 Cloudflare 为止 |
| Cloudflare 上你自己的域名 | `https://<你选的名称>` | 是，到 Cloudflare 为止 |
| ngrok | 你 ngrok 账号的固定网址 | 是，到 ngrok 为止 |

**家庭网络** 给同一个 Wi-Fi 或有线网络上的设备用。连接不加密：网络里的别人能偷看内容、复制配对信息。只在你信任的网络上用。手机连不到电脑时，检查一下电脑的防火墙有没有允许 Python 在专用网络上接受连接。

**Cloudflare 临时网址** 在哪儿都能用，不需要账号。在终端里：`kt serve tunnel --way cloudflare-quick`。

- 需要 Cloudflare 的程序 `cloudflared`。KT 从 Cloudflare 在 GitHub 上的发布页下载（20 到 56 MB），指纹和公布的一致才启动。你自己装过的 `cloudflared` 直接用。
- 网址每次都是新的。关掉它、KT 重启、或 `cloudflared` 退出，网址就失效，设备要重新配对。没人用的时候它不会自己关。
- 所有内容都经过 Cloudflare，它读得到。
- Cloudflare 提供这种网址是给测试用的，不保证一直可用，同时最多 200 个请求。适用[它的条款](https://www.cloudflare.com/website-terms/)。

**Cloudflare 上你自己的域名** 网址不变，配对过的设备一直有效。你需要一个 Cloudflare 账号（免费的就够），由它管理你的某个域名，还要有上面说的 `cloudflared`。在终端里：`kt serve tunnel --way cloudflare-fixed`。

1. 点 **设置**，再点 **登录**。电脑的浏览器里会打开 Cloudflare 的页面，在那里选你的域名。`cloudflared` 把登录信息存在你用户目录的 `.cloudflared` 文件夹里；已经有登录信息就直接用。
2. 填一个还没被占用的名称，比如 `kt.example.com`。KT 在你账号里建好隧道和 DNS 记录，绝不覆盖已有的记录。

**ngrok** 的网址也不变。[自己安装 ngrok](https://ngrok.com/download)，KT 不会帮你下载。在终端里：`kt serve tunnel --way ngrok`。

1. 点 **设置**，粘贴[你账号的密钥](https://dashboard.ngrok.com/get-started/your-authtoken)。KT 把它存在配置目录里，之后不再显示。
2. 网址留空就用账号的免费网址，也可以填付费套餐的网址。

ngrok 免费套餐每月有限额（20,000 个请求和 1 GB），并且首次访问前会显示一个提示页。

两种固定网址都是这样：

- 之前开着的网址，在 KT 启动时和断线后会自己重新打开。点 **关闭** 才停掉。
- `kt mcp-serve` 也开着同一个网址时，两边都会提示，见[两个程序用同一个网址](mcp-server.md#两个程序用同一个网址)。
- 两个 KT 服务器共用一个配置目录时，只有一个打开这个网址；第一个停了，另一个接手。
- 所有内容都经过那家公司，它读得到。
- **重新设置**（`kt serve tunnel forget <way>`）会关掉网址，并从 KT 里移除它的设置和设备。隧道和 DNS 记录还留在你的 Cloudflare 账号里，登录信息还在 `.cloudflared`。下次起名时 KT 会沿用那条隧道；不需要的东西到那边删掉。

## 配对的设备能做什么

你在电脑上能做的，它全能做：终端、API 密钥、账号、MCP 服务器、更新，还有这个开关本身，包括允许新设备。所以只允许那些你敢把键盘交给它的设备。

设备要是关掉了自己正在用的网址，或换了另一种连接方式，就等于把自己踢下线了，得有人重新打开。还开着的页面在网址关闭时会提示；只是掉线的话，它会自己连回来。

KT 开了[账号](authentication.md)时，先配对，再登录。

有账号的人各带各的手机：管理员开着网址时，**设置 → 手机与远程** 会给他们显示配对码和网址，他们自己核对数字、允许手机，也在那里移除。手机能做什么，取决于它登录的账号；打开、关闭和设置网址仍然只归管理员。没有网址开着时，页面显示它自己的网址，在同一个网络里能用。

## 已配对的设备

列表显示每台设备和它最后一次连上的时间。**移除** 立刻断开它。不移除就一直保持配对；90 天没用过的会标出来。在设备本身上点 **设置 → 手机与远程 → 解除配对**，效果一样。

## 让 Agent 使用这台电脑

ChatGPT、Claude、Claude Code 和其他支持 MCP 的 Agent，可以在这台电脑的文件夹里干活：读写文件、运行命令。全部在 **设置 → 手机与远程 → Agent** 里操作，不需要终端。

1. 选一个或几个文件夹。Agent 运行的命令也碰得到电脑的其他地方；文件夹只是它干活的位置，不是围墙。
2. 选 Agent 怎么连进来：[连接方式](#连接方式)里通向互联网的那几种。家庭网络不在选项里，因为登录需要加密网址。
3. 点 **打开**。页面上显示网址，以及 ChatGPT、Claude 等各自的步骤。
4. Agent 打开一个带数字的页面，电脑上显示同一个数字并询问，点 **数字相同，允许**。每个 Agent 只需一次。

点 **打开** 或 **显示步骤** 后的 15 分钟内，询问会自己弹出来；过了这段时间，它就是同一页面上的一行。发起请求的 Agent 最多等十分钟。

| Agent | 怎么接进来 |
|---|---|
| ChatGPT、claude.ai | 在页面步骤指的地方粘贴网址，然后允许它 |
| Claude Code | `claude mcp add --transport http kt <address>`，再用 `/mcp` 登录 |
| 不支持登录的 Agent | **其他 → 生成网址**：一个它专用、带密钥的网址。拿到这个网址的人就进得来 |

你的账号要有权添加自己的服务器：

- ChatGPT：[Business、Enterprise 和 Edu](https://help.openai.com/en/articles/12584461-developer-mode-and-mcp-apps-in-chatgpt-beta) 确定可以；Business 要由管理员或所有者添加。其他套餐 OpenAI 没说明：在 `chatgpt.com/plugins` 点 **+**，没有 **Add custom MCP server** 就说明你的账号还不行。不用去设置里找开发者模式，用不着。
- Claude：[所有套餐都可以，免费套餐能加一个](https://support.claude.com/en/articles/11175166-get-started-with-custom-connectors-using-remote-mcp)。Team 和 Enterprise 要先由所有者添加。

**临时网址** 每次都换。KT 停了或连接断了之后，在 ChatGPT 或 Claude 里删掉 KT，用新网址重新添加，再允许一次。用你自己的域名或 ngrok，网址重启后自己重新打开，也不会再问任何人。

**OpenAI 的隧道** 是只给 ChatGPT 用的方式，不需要公开网址。这是实验功能：用 OpenAI 的程序加一个模拟它服务的替身试过，没用真实账号试过。

1. 在 OpenAI Platform 上创建一条[隧道](https://platform.openai.com/settings/organization/tunnels)，和一个带隧道 **Read**、**Use** 权限的[密钥](https://platform.openai.com/settings/organization/api-keys)。
2. 下载 [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) 并解压，KT 不会帮你下载。Mac 上先在终端里启动它一次：macOS 可能会先问能不能让它运行。
3. 选 **OpenAI 的隧道**，填隧道 ID、密钥和程序所在位置。KT 把密钥存在配置目录里，之后不再显示。然后点 **打开**。
4. 在 ChatGPT 里，**Connection** 下面选 **Tunnel**，不用粘贴网址。

这种方式没人登录，所以也不会询问：在 OpenAI 那边能用这条隧道的人就进得来。ChatGPT 和其他 Agent 一样占一行；**移除** 同时关掉隧道。网页上开的这个和 `kt mcp-serve` 各配一条隧道：两边共用一条时，OpenAI 可能把请求发给[任意一边](mcp-server.md#两个程序用同一个网址)，两边都会提示。

每个允许过的 Agent 占一行，显示上次使用时间。**详情** 列出 KT 启动以来它最近的 50 次调用，还有两个开关：

| 开关 | Agent 得到什么 |
|---|---|
| **使用屏幕** | 在[电脑操作](computer-use.md)选定的地方有一个自己的桌面 |
| **管理 KT** | 整个 KT，和管理 KT 的[共生者](symbionts.md)一样：对话、生物、它们的提问 |

改了开关之后，在 ChatGPT 或 Claude 里刷新一下 KT 的工具；它们不会自己去查。**移除** 立刻把这个 Agent 挡在外面，结束它启动的命令并删掉结果，要再允许才能回来。**关闭** 对所有 Agent 这样做。

每个 Agent 只能看到自己命令的结果。别人的命令，它只能看到现在正在跑哪些，看不到输出，挡了它的路时可以停掉。用同一个密钥的脚本算同一个 Agent。

手机和 Agent 是两套：各开各的、各关各的。可以走同一种连接方式，这时共用网址；也可以走两种。Agent 永远碰不到 KT 自己的页面；只对 Agent 开放的网址上，配对过的手机也是陌生人。

[`kt mcp-serve`](mcp-server.md) 在终端里做同样的事，不需要 KT 服务器。两边用同一份文件夹列表，也能同时开着、各有各的网址；同一个固定网址归先打开它的那个。

## 其他 KohakuTerrarium 的网页

一个 KT 的页面可以使用另一个 KT：在它的服务器列表里点 **添加服务器**。如果页面来自互联网，比如 `https://kt.example.com`，而要添加的 KT 没有登录，那个 KT 在你允许这个页面之前不会理它。否则你访问的任何网站都能用你的电脑。自己网络里的页面什么都不用做。

1. 在要被使用的那个 KT 所在的电脑上，打开 **设置 → 手机与远程**，在 **允许另一个网页** 处点 **显示配对码**（终端里是 `kt serve tunnel page`）。
2. 在另一个页面上，把这个 KT 添加成服务器，输入配对码。
3. 电脑会问要不要允许这个网站。核对数字后允许。

如果你填了另一个页面的网址（`kt serve tunnel page https://kt.example.com`），还会得到一个打开它并自动填好配对码的链接；其他设备能访问这个 KT 时，还会有一个二维码。

配对码 5 分钟内有效，只能给一个页面用。网站自己没法让询问弹出来：它得有配对码。页面只在那个浏览器里被允许，列在 **已配对的设备** 下面，**移除** 立刻切断。它能做的事和配对的设备一样。

桌面应用没有这种配对码：除了自己的窗口，它不响应任何网页。

设了[主机 Token 或强制账号](authentication.md)，或点过 **我已自行保护** 之后，任何页面都不需要配对码。

## 它是怎么把关的

- 网址指向一个专用端口，每个请求都在那里检查。KT 自己监听的端口从不对外暴露。
- 没配对的设备，不管请求什么路径，都只拿到配对页面。
- 显示配对码之前，KT 像陌生人一样访问一次自己的网址，之后每 30 分钟再访问一次。进得去就关掉网址。
- KT 只保存设备密钥的哈希值。

## 前面再加一层 Cloudflare 登录

用你自己的域名时，可以让 Cloudflare 在任何人看到 KT 之前先要求登录（Cloudflare Access，Zero Trust 的一部分）。不是必须的：KT 自己就会检查每个请求。

1. 先在 KT 里打开网址。
2. 到 [dash.cloudflare.com](https://dash.cloudflare.com) 打开 **Zero Trust**。第一次会让你起团队名、选套餐；免费套餐也要填付款信息，但不收费。
3. **Access controls → Applications → Create new application → Self-hosted and private → Add public hostname**：选 KT 的网址。
4. 添加一条策略，动作选 **Allow**，对象选 **Emails**，填你自己的邮箱。
5. 要给 Agent 用，再打开这个应用：**Edit → Destinations → Manage public paths**，添加 `/agents/*` 和 `/.well-known/*`。这两处只由 KT 自己检查；带数字的那个页面仍然挡在登录后面。

KT 访问自己的网址时认得出 Cloudflare 的登录，会让网址继续开着。

## 你自己运行的隧道

没设登录时，KT 拒绝经过隧道（比如你自己的 `cloudflared` 或 `ngrok`）或用公网域名过来的请求。这不能代替登录：要让别人能连到，请先设登录，否则任何知道网址的人都能用你的电脑。见[来自互联网的请求](authentication.md#来自互联网的请求)。

如果你的隧道或代理本身已经控制谁能进来，在这种请求被拒绝过之后，到电脑上打开 **设置 → 手机与远程**，点 **我已自行保护**。没有屏幕的服务器上运行 `kt serve tunnel allow-public`。**改回拒绝** 撤销它。
