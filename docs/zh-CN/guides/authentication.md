---
title: 登录与令牌
summary: 谁能用这个 KT、谁能改它的设置：主机令牌、管理员令牌、用户账号，以及来自互联网的请求。默认都没有打开。
tags:
  - guides
  - deployment
  - authentication
---

# 登录与令牌

KT 默认不需要登录，只有这台电脑能用。要让家里的其他人、别的装置或互联网上的人使用时，可以加上登录。这里有四层，都可以单独打开，写在配置文件的 ``[auth]`` 里；一层都不打开，就和原来一样。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行、文件 |
|---|---|---|
| 设置或更换主机令牌 | **管理** → **安全** | `kt admin set-host-token`、`kt admin rotate-host-token` |
| 设置或更换管理员令牌 | **管理** → **安全** | `kt admin set-admin-token` |
| 启用或停用账号 | **设置** → **账号** | `config.toml` 的 `multi_user`、`KT_AUTH_MULTI_USER` |
| 添加账号、选择它能做什么 | **管理** → **账号** | `kt admin users add`、`trust`、`limit` |
| 给忘记密码的人设新密码 | **管理** → **账号** → **新密码** | `kt admin users reset-password` |
| 让别人自己创建账号 | **管理** → **邀请** | `kt admin invitations create` |
| 让应用连到另一台服务器 | 侧边栏的服务器名称 → **添加服务器** | |

启用账号时，管理员才看得到 **管理**。ktui 不能设置这些。

<a id="四个层级"></a>

## 四层

| 层 | 它在问什么 | 什么时候需要 |
|---|---|---|
| **L1** 选择服务器 | 应用要连到哪一个 KT | 一直都有，在应用里选 |
| **L2** 主机令牌 | 你可以连到这个 KT 吗？ | 别的装置连得到它时 |
| **L3** 管理员令牌 | 你可以改它的设置吗？ | 想让家人使用，但不能改设置 |
| **L4** 用户账号 | 你是谁？会话是谁的？ | 好几个人一起用 |

可以同时用好几层。好几个人用、又不想被乱改的家用服务器，打开 L2、L3、L4；只有自己从别的装置连，打开 L2 就够；只在这台电脑上用，什么都不用开。

<a id="架构不变量"></a>

## 登录只管 HTTP API

登录只在 API 这一层（``api/auth/``）检查，引擎和会话文件不知道什么是用户。有账号时，每个账号各有自己的引擎、worker 和会话文件夹，请求会送到那个人的引擎。账号的引擎有生物或 worker 时不会停；同时超过十个时，才会停掉最久没用、里面什么都没有的。

所以在命令行用 ``kt run``、``kt list``、``kt resume`` 或 ktui，从来不需要登录。

## 配置

都写在 ``<config_dir>/config.toml`` 的 ``[auth]`` 里：

```toml
[auth]
host_token = ""                   # 空的 = 不使用
admin_token = ""                  # 空的 = 不使用
multi_user = "off"                # off | optional | required
registration = "admin_only"       # open | invite_only | admin_only
loopback_bypass = true            # 这台电脑不用主机令牌
session_expire_hours = 2160       # 90 天没使用才需要重新登录
session_idle_minutes = 0          # 0 = 不使用这项限制
bcrypt_rounds = 12                # 密码哈希的强度
contact = ""                      # 可以问谁，会显示在登录页
refuse_public_without_login = true  # 见“来自互联网的请求”
```

也可以用环境变量，它们优先于配置文件：

| 环境变量 | 作用 |
|---|---|
| ``KT_AUTH_HOST_TOKEN`` | 主机令牌 |
| ``KT_AUTH_HOST_TOKEN_FILE`` | 从文件读取主机令牌（Docker、systemd 的 secrets） |
| ``KT_AUTH_ADMIN_TOKEN`` | 管理员令牌 |
| ``KT_AUTH_ADMIN_TOKEN_FILE`` | 从文件读取管理员令牌 |
| ``KT_AUTH_MULTI_USER`` | ``off`` / ``optional`` / ``required`` |
| ``KT_AUTH_REGISTRATION`` | ``open`` / ``invite_only`` / ``admin_only`` |
| ``KT_AUTH_LOOPBACK_BYPASS`` | ``0`` / ``1`` |
| ``KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN`` | ``0`` / ``1`` |
| ``KT_AUTH_SESSION_EXPIRE_HOURS`` | 登录可以闲置几小时 |
| ``KT_AUTH_SESSION_IDLE_MINUTES`` | 几分钟没有使用就结束登录；``0`` = 不会 |
| ``KT_AUTH_BCRYPT_ROUNDS`` | 密码哈希的强度 |
| ``KT_AUTH_DB`` | 账号数据库的路径，取代 ``<config_dir>/auth.db`` |

用 ``*_FILE`` 时，可以通过 Docker 的 ``secrets:`` 或 systemd 的 ``LoadCredential=`` 提供令牌，它就不会出现在 ``/proc/<pid>/environ`` 里。

## 来自互联网的请求

没有设置登录时，连得到 KT 的人都能用它。只要这台机器上有一个隧道程序，互联网上的所有人就都连得到。所以看起来是从隧道或公开的代理来的请求（例如用公开的网域名称），KT 会拒绝（403），除非设置了以下其中一项：

- 主机令牌
- 用户账号，且 ``multi_user = "required"``

家庭网络、VPN 地址，以及 ``my-pc``、``my-pc.local`` 这类名称不受影响。要用手机连到 KT，
请使用[在外面使用](use-from-outside.md)，不要自己架设隧道。

如果有其他机制检查访客，例如 Cloudflare Access、反向代理上的登录或 IP 允许列表，请在
电脑上的 **设置 → 手机与远程** 按 **我已自行保护**，或运行 `kt serve tunnel allow-public`。
两者都会写入这项设置：

```toml
[auth]
refuse_public_without_login = false
```

### 其他网站的网页

你的浏览器连得到 KT，所以你打开的任何网站也连得到。因此在同样的情况下，KT 会拒绝从公开网站的网页送来的请求和 WebSocket（403，``page_not_allowed``），除非那个网页就是从请求所连的地址打开的。没有网址的网页（``Origin: null``）也一样。程序送来的（没有 ``Origin``），以及从 ``localhost``、家中或 VPN 的地址、``my-pc.local`` 这类名称打开的网页，都可以用。

要让另一个 KT 的网页可以用，给它一个代码，见[其他 KohakuTerrarium 的网页](use-from-outside.md#其他-kohakuterrarium-的网页)。之后它会用 ``X-KT-Page-Key`` 发出自己的密钥，这把密钥只对那个网站有效，KT 只存它的哈希值。

反向代理如果改掉了 ``Host``，KT 自己的网页看起来就像别的网站。请让代理保留 ``Host``；代理自己会检查访客时，也可以按 **我自己有挡**。

<a id="隧道后面的主机令牌"></a>

### 用隧道时，一定要主机令牌

从互联网来的请求不算“这台电脑”，就算隧道程序在同一台机器上也一样，所以 ``loopback_bypass`` 对它们没有作用。

<a id="发现主机启用了什么"></a>

## 查询打开了哪几层

```
GET /api/auth/capabilities                   （不需要登录）
```

网页打开时先问这个，才知道要请你输入什么。回答里只有打开了什么，没有任何令牌：

```json
{
  "schema": 1,
  "auth": {
    "host_token":  { "enabled": true,  "loopback_bypass": true },
    "admin_token": { "enabled": true },
    "multi_user":  { "enabled": true,  "mode": "required",
                      "registration": "invite_only" }
  }
}
```

## 第 2 层：主机令牌

所有的 ``/api/*`` 和 ``/ws/*`` 请求都要带着这个令牌。

```bash
# 生成并存下新的主机令牌。
kt admin set-host-token
# 换一个新的（和上面一样）：
kt admin rotate-host-token
```

它写在 ``<config_dir>/config.toml``。程序这样发出：

- HTTP：``Authorization: Bearer <token>``
- WebSocket：``Sec-WebSocket-Protocol: kt-token.<token>``（建议，不会留在代理的日志里），**或**网址后面加 ``?token=<token>``（用 curl 时比较方便）。

**网页在另一个地址时的 WebSocket。** 浏览器打开 WebSocket 时不能带令牌，也不会送 cookie 到别的地址。所以网页先用一般的请求 ``POST /api/auth/socket-ticket``（内容是 ``{"path": "/ws/..."}``）拿一张票，再用 ``?kt_ticket=<ticket>`` 打开 WebSocket。一张票只能用一次，只能用在那个路径，30 秒内有效，权限和拿票的人一样。服务器的日志里看不到它。

**在浏览器里输入令牌。** 需要时网页会直接问你，确认正确后存在浏览器里。之后要改，打开侧边栏底部的“服务器”（手机上在设置里），这台和其他服务器的令牌都在那里。

``GET /api/auth/host`` 会回答：服务器的名称和版本、现在登录的是谁、送来的管理员令牌对不对。它也会设置一个 cookie，让网页能加载图片和下载文件。这个 cookie 只能读取（``GET`` 和 ``HEAD``），网页里的代码看不到它，换了令牌就失效。

**这台电脑不用令牌。** 默认情况下，来自 ``127.0.0.1`` 和 ``::1`` 的请求不需要主机令牌（``loopback_bypass = true``），所以桌面应用打开就能用。这也包括这台电脑的浏览器里打开的每个页面，别的网站也算；“设置 → 安全检查”会列出这一点。想让这台电脑也要令牌，在 ``<config_dir>/config.toml`` 把 ``loopback_bypass`` 设为 ``false``（或设置 ``KT_AUTH_LOOPBACK_BYPASS=0``）。放在反向代理后面时一定要这样设：

```toml
[auth]
host_token = "..."
loopback_bypass = false
```

**CORS 的预先检查。** ``OPTIONS`` 请求不需要令牌，因为浏览器会先送它，才送真正的请求。

## 第 3 层：管理员令牌

第二个令牌，**只**管会改设置的请求：加入模型的密钥、MCP 服务器、安装包、修改模型。看和聊天都不需要它。

```bash
kt admin set-admin-token
```

程序用 ``X-Admin-Token: <token>`` 发出。缺少它时返回 401 和 ``X-Auth-Required: admin``，网页就知道该请你输入管理员令牌，而不是请你登录。

适合**家用服务器**：有主机令牌的人可以聊天、看设置，只有持有管理员令牌的人可以改模型和安装包。有账号（第 4 层）时，管理员的账号不需要这个令牌。

## 第 4 层：用户账户

每个人用自己的账号登录，各有自己的会话、界面设置和 API 令牌。

```toml
[auth]
multi_user = "required"           # 都要登录才能用
registration = "invite_only"
```

设为 ``required`` 时，所有的 ``/api/*`` 和 ``/ws/*`` 都要登录，否则返回 401 和 ``X-Auth-Required: user``。异常是 ``/api/auth/capabilities``、``login``、``logout``、``register``，以及包的页面文件。带着管理员令牌时，大多数关于整个服务器的请求不用登录，但会话仍然要。worker 用自己的令牌加入，不用账号。设为 ``optional`` 时，不登录也能用。

**影响所有人的事，只有管理员能做。** 有账号时（``required`` 或 ``optional``），其他人不能：

- 改模型和密钥、MCP 服务器、包；
- 中断或封锁 worker、把东西部署过去、换掉它的令牌，更新 KT，打开或关掉技能。

新的账号从哪里来：

| 设置 | 可以自己注册吗 | 怎么得到账号 |
|---|---|---|
| ``open`` | 可以 | 任何人都能注册（``POST /api/auth/register``） |
| ``invite_only`` | 要有邀请 | 管理员在管理页创建只能用一次的链接，或用 ``kt admin invitations create`` |
| ``admin_only`` | 不行 | 管理员运行 ``kt admin users add <username>`` |

大家共用的设置（密钥、模型、包、MCP 服务器、更新），只有能改的人看得到。

**怎么登录：**

- **浏览器**：``POST /api/auth/login`` 设置一个 cookie（``HttpOnly``、``SameSite=Lax``），之后浏览器会自己带上。
- **应用、命令行、其他地址的网页**：用 ``POST /api/auth/tokens`` 创建一个长期的 API 令牌，只显示这一次，之后用 ``Authorization: Bearer <token>`` 发出。

**密码不正确时。** 连续错五次都不用等。之后每错一次，要等的时间多 5 秒，最多一分钟，页面会倒数。账号不会锁住：等完输入正确的密码就能登录，次数也重新算。还在等的时候再试会收到 429 和 ``Retry-After``。已经登录的人不受影响；次数只记在内存里。

**文件放在哪里：**

```
<config_dir>/
├── auth.db
├── api_keys.yaml          # 共用，由管理员管理
├── llm_profiles.yaml      # 共用，由管理员管理
├── mcp_servers.yaml       # 共用，由管理员管理
└── users/
    └── <user_id>/
        ├── ui_prefs.json
        ├── projects.json
        ├── gems/
        ├── work/          # 这个人自己的文件夹
        ├── project/       # 这个人自己的 Studio 项目
        └── sessions/
            └── <session-name>.kohakutr
```

密钥、模型和 MCP 服务器是**共用的**，管理员设置一次就好。其他人看得到有哪些 MCP 服务器，看不到它们的参数、环境变量和标头。会话和界面设置则是**每个人各自的**。

**工作文件夹。** 每个账号有自己的文件夹 ``users/<user_id>/work``，第一次用到时创建。新的会话没有选别的文件夹时，就在这里工作，选文件夹时它也排在最前面。在会话的文件列表里可以新增、上传、下载、重新命名和删除文件。没有账号时，从服务器的工作文件夹开始。

**Studio 项目。** 每个账号有自己的 Studio 项目 ``users/<user_id>/project``，别的账号看不到里面的东西。第一个管理员用的则是服务器的本机项目。其他人在 Studio 选**服务器的项目**也能打开它，里面的生物大家都能用，信任账号还能修改。包里的生物和模块是大家共用的，编辑页会写明，也有按钮可以复制：**做一份我自己的**会复制到自己的项目里。第一个管理员的按钮是**做一份来修改**，因为复制出来的大家都看得到。

**看得到谁的会话。** 每个人看到的是自己的，新的也存在自己的文件夹里。管理员还看得到共用文件夹里的，名称相同时先用自己的。在接受 worker 的主机上，每个人看得到自己启动、存在共用文件夹里的，看不到别人的。没有记下是谁启动的旧会话，写出完整名称就能打开。合并过的会话，每个启动过其中一部分的人都看得到。

**送一份给别人。** 在**历史**里会话的菜单，或在珍珠上按**送一份给…**，输入对方的用户名，就能把副本送给同一个服务器上的人。会话会连同整段对话、图片和文件一起送，珍珠只送最新的版本，不含对话。副本会出现在对方的历史或珍珠里，写着是谁送的，从此就是对方的：之后任何一方修改、接着做或删除，都不会影响另一方，两个人之间也不会留下任何通道。送出之前的花费算在送的人身上。如果对方不能打开那个生物或文件夹，就会在对方自己的工作文件夹里继续。对话或珍珠从工作文件夹里取用的图片和视频会跟着副本一起送，每个最大 32 MB；如果它们在没有连接的机器上，你会被告知没有送到。你写的消息在那里仍然是你的：上面是你的名字，收到的人写的才是他自己的。API 是 ``POST /api/sessions/<name>/give``，内容为 ``{"to": "name"}``；响应里的 ``away`` 是缺了图片的那台机器。

**每个账号的 worker。** 在接受 worker 的主机上（设置 → **机器**，或 ``kt serve start --mode lab-host``），每个 worker 属于一个账号，只有那个人看得到它和上面的生物、会话。属于谁，看它用哪个令牌加入：主令牌（``--lab-token``）属于最早的管理员。要替别人加入机器，管理员在设置 → **机器** 的 **名称与启动…** 复制那个人的命令，或用 ``POST /api/lab/pairing-tokens/rotate?account=<user_id>`` 创建令牌，它存在 ``users/<user_id>/worker-token``。创建新的令牌不会让连着的 worker 断开。``GET /api/lab/status`` 和 ``/api/lab/clients/…`` 也可以加上 ``?account=<user_id>``，管理员能看、中断和封锁每个人的 worker。

**不能碰的文件夹。** 有账号时，管理员以外的人不能读写 ``<config_dir>``、会话文件夹和账号数据库，也不能在里面启动生物（403 ``host_path_refused``）。可以用的是自己的 ``users/<user_id>/``、本机项目、默认的工作文件夹，也可以读已安装的包。电脑上的其他地方，信任账号都能用。

**信任账号和受限账号。** 管理员创建账号或邀请时决定，之后可以在账号列表里改：

| | 信任（默认） | 受限 |
|---|---|---|
| 文件夹 | 全部 | 自己的工作文件夹和 Studio 项目，以及你指定的文件夹 |
| 运行命令、终端、自己写的代码 | 可以 | 不可以 |
| 自己的生物的日志、环境变量 | 可以 | 不可以 |
| 服务器的日志，里面有每个人做了什么 | 只有管理员 | 不可以 |
| [电脑操作](computer-use.md#账户)、[共用的浏览器](browser.md#多用户主机)和其中的登录 | 只有管理员 | 不可以 |

信任账号其实读得到这台电脑上的所有东西，因为它的生物是用服务器的系统账号运行命令。旧版本留下的账号，和自己注册的账号，都是信任账号。**管理 → 安全性** 会列出谁碰得到什么。

文件夹一行写一个，或用 ``--folder``。``laptop: /home/me/code`` 是指连着的机器 ``laptop`` 上的文件夹。

```bash
kt admin users add guest --limited --folder /srv/team
kt admin users limit guest --folder /srv/team --folder "laptop: /home/me/code"
kt admin users trust guest
kt admin invitations create --limited
```

受限账号的生物不能使用：

- ``bash`` 和 ``python``、要在这台电脑上启动程序的 MCP 服务器，以及本身是一个程序的模型；
- 生物自己文件夹里的工具、插件、触发器和命令；
- 包里的这些东西，除非类写了 ``runs_code = False``；
- 设置里自己写的环境变量、``api_key_env`` 和 ``base_url``。它们只用服务器上设置好的模型。

其他的都照常，文件工具只能用在开放的文件夹。用到没有开放的文件夹时返回 403 ``folder_not_open``，用到终端、日志和环境变量时返回 403 ``limited_account``。

改了文件夹马上生效。改成受限时，正在运行的生物会停下，会话都还在；改成信任时，所有文件夹马上可以用，命令则要在之后打开的会话里才能用。在网页上改的，那个人打开的连接和终端会中断，页面会用新的权限重新连上；用 ``kt admin`` 改的，几秒内生效。

停用账号之后，那个人不能登录，生物也不会运行，但东西都还在。重新启用后，原本在运行的会话会回来。

## 在网页上启用账户

**设置** → **账号** → **这个 KT 有好几个人用** 会问你名称和密码，创建第一个管理员。之后每个人都要登录（`multi_user = "required"`）。正在运行的东西会停一下再继续，连着的机器会重新加入，不用重新启动。接着管理员在 **管理** → **账号** 创建其他账号或邀请别人，并选择每个人可以做什么。别人的机器要加入时，在设置 → **机器** 复制有那个账号令牌的命令。

同一个地方的 **停用账号** 会取消登录：之后打开 KT 的人都看得到、也改得了所有东西。启用账号之前的东西会回到原处；用账号创建的会话还存在 `users/<user_id>/sessions`，再次启用账号时就会出现。

如果以前有过账号，现在这里的东西会归最早的管理员。请用那位管理员的名称和密码登录，或取一个新名称，再加一位管理员。

只有能改服务器设置的人看得到这里：没有账号也没有管理员令牌时是每个人，否则是管理员和有管理员令牌的人。启动时设置了 `KT_AUTH_MULTI_USER` 的话，由它决定，网页只会说明。在网页上改的马上生效；改 `config.toml` 或 `KT_AUTH_*` 要重新启动服务器。

<a id="引导配方"></a>

## 用命令行架一个家用服务器

从头开始：

```bash
# 1. 生成令牌。
kt admin set-host-token
kt admin set-admin-token

# 2. 编辑 <config_dir>/config.toml，设置 multi_user 和 registration：
#    [auth]
#    multi_user = "required"
#    registration = "invite_only"

# 3. 创建第一个管理员（会问密码；在网页上也可以做）。
kt admin users add operator --role admin

# 4. 为家人创建邀请。
kt admin invitations create --role user --expires-in-hours 168

# 5. 启动服务器。
kt serve start --host 0.0.0.0
```

把链接 ``<KT 的地址>/#invite=<令牌>`` 传给每个人，打开后就能取名字、设密码。在管理页创建的邀请，直接就是这样的链接。

坐在那台电脑前的人，或有主机令牌或管理员令牌的人，可以在网页上创建第一个管理员。如果前面有一个代理，而它没有加上 `X-Forwarded-For` 之类的标头，每个人看起来都像坐在那台电脑前：请先创建第一个管理员，或设置主机令牌并加上 `loopback_bypass = false`，再开放给别人。

`kt admin` 也能列出、停用和删除账号、指定管理员、收回邀请，见 [`kt admin`](../reference/cli.md#kt-admin)。它用的是 `~/.kohakuterrarium`。服务器启动时指定了别的文件夹（`--home-dir` 或 `KT_CONFIG_DIR`）的话，这里也要指定同一个：

```bash
kt admin users add operator --role admin --home-dir /srv/kt
```

服务器还没有管理员时，会在终端打印出完整的命令。

<a id="把现有单用户主机迁移到多用户"></a>

## 有人忘记密码，或者不再使用

管理员在**管理** → **账号**按**新密码**，替那个人设一个。对方的浏览器要重新登录，生物照常运行，API 令牌也还能用。之后可以自己在**设置** → **账号**更改。

自己在那里更改密码时，其他所有浏览器的登录会马上结束。同一页的**你在哪些地方登录**列出每个浏览器、手机和程序，以及上次使用的时间，可以一个一个结束。API 令牌和程序换了密码也还能进来；KT 会说还有几个，也在那里结束。

**管理** → **安全** → **可以问谁**可以写一行自己的话，例如名字和电话。它会出现在登录页，以及 KT 说需要管理员的地方，打得开页面的人都看得到。配置文件里是 ``contact``。

登出时，在这个浏览器里打了但没有发送的内容，以及还没保存的文件和珍珠的修改，都会移除，下一个用这个浏览器的人不会看到。同一个 KT 的其他标签页会重新加载，显示登录画面。登录过期则不会移除任何东西。

磁盘满的时候，大家仍然可以登录。这样的登录会留在内存里直到 KT 停止，一有空间就会保存；**设置** → **安全检查**会告诉管理员有几个。

停用的账号马上停下，生物和 Gems 也一起停，重新启用后全部回来。删除的账号回不来，但会话和文件还在 ``users/<user_id>/``，除了管理员谁也打不开。管理员在**设置** → **文件**看得到每个人占了多少磁盘空间，已删除账号留下的文件夹也在里面；没有人需要时，可以自己把那个文件夹删掉。

## 原本一个人用，现在要好几个人用

启用账号后，原本的东西归第一个管理员：会话、Gems、共生者、机器、项目、置顶和隐藏的会话、网页的设置，还有 Studio 里的生物和跟它们的对话。会话的文件不会移动；再把账号关掉时，大家又都能用，内容是管理员留下的样子。

要把会话、项目、网页的设置和 Studio 里的对话交给另一个账号，就搬过去：

```bash
kt admin migrate --from-shared-state --to-user NAME --dry-run   # 只说会搬什么
kt admin migrate --from-shared-state --to-user NAME
```

请先停止 KT：打开着的会话不会搬走，命令会说是哪些。原本在运行的会话、Gems 和共生者，会在 KT 再次启动时从新的地方继续。

<a id="加密原语"></a>

## 用了哪些加密方式

| 用途 | 方式 |
|---|---|
| 密码 | bcrypt（强度可以设置，默认 12） |
| API 令牌 | 只存 SHA3-512 哈希值 |
| 登录的 ID | ``secrets.token_urlsafe(32)``（256 位元） |
| 比较令牌 | ``secrets.compare_digest``（花的时间都一样，猜不出来） |

API 令牌和邀请是随机生成的，数据库里只有哈希值，就算数据库外流也不能拿来登录。

<a id="威胁模型"></a>

## 挡得住什么，挡不住什么

**设置 → 安全检查** 会列出这个 KT 现在有哪些地方是开放的，例如别人不用登录就连得到、任何人都能注册，每一项都有一个按钮可以处理。`kt doctor` 会打印出同一份列表；服务器需要登录时，只打印出关于这台机器本身的。

| 发生什么 | 哪一层挡住 |
|---|---|
| 同一个网络里的人找到端口，直接调用 API | L2 |
| 室友用共用的服务器时改了你的模型设置 | L3 或 L4 |
| 两个人的对话混在一起 | L4 |
| 网址里的令牌留在代理的日志里 | 用子协定发出 WebSocket 的令牌 |

**挡不住**：

- 能在那台电脑上读 ``<config_dir>/`` 的人。他们看得到 ``auth.db``（里面是密码的 bcrypt 哈希值）和每个人的会话文件。登录管的是 API，不是操作系统。
- 信任账号：它的生物能运行命令，也能打开终端，用的是服务器的系统账号，所以读得到同样的文件，包括别人的文件夹。
- 靠量时间或观察流量来猜的攻击。

## TLS

KT 自己**不**处理 HTTPS，请在前面放一个反向代理（Caddy、nginx、Traefik），见[反向代理与 TLS](deployment-reverse-proxy.md)。

<a id="参见"></a>

## 延伸阅读

- [用 Docker 部署](deployment-docker.md)：用 ``secrets:`` 提供令牌。
- [用 systemd 部署](deployment-systemd.md)：用 ``LoadCredential=`` 提供令牌。
- [反向代理与 TLS](deployment-reverse-proxy.md)：HTTPS，以及页面放在别处时的 CORS 设置。
