---
title: 登录与 Token
summary: "给别人访问得到的 KT 加登录：大家共用一个 Token，或者开账号，每人有自己的对话、设置和权限。"
tags:
  - guides
  - deployment
  - authentication
---

# 登录与 Token

在自己的电脑上用，KT 不需要登录。一旦别人访问得到它，就给它加一个：大家共用一个 Token，或者开账号，每个人有自己的对话、设置、文件夹和权限。

| 你的情况 | 要设什么 |
|---|---|
| KT 在你自己的电脑上，从手机或笔记本访问 | 这里什么都不用设：[给设备配对](use-from-outside.md) |
| 只有你一个人用的服务器，在局域网里或代理后面 | **主机 Token** |
| 几个人共用的服务器 | **账号**：设置 → **账号** → **多人共用这个 KT**（[详见](#在网页上启用账号)） |
| 有些人只能聊天，不能改密钥、模型和扩展包 | 账号，或在主机 Token 之外再设一个**管理员 Token** |

默认全部关闭，每一项都可以单独打开。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行、文件 |
|---|---|---|
| 设置或更换主机 Token | **管理** → **安全** | `kt admin set-host-token`、`kt admin rotate-host-token` |
| 设置或更换管理员 Token | **管理** → **安全** | `kt admin set-admin-token` |
| 启用或停用账号 | **设置** → **账号** | `config.toml` 里的 `multi_user`、`KT_AUTH_MULTI_USER` |
| 添加账号、决定它能做什么 | **管理** → **账号** | `kt admin users add`、`trust`、`limit` |
| 给忘了密码的人设新密码 | **管理** → **账号** → **新密码** | `kt admin users reset-password` |
| 让大家自己注册账号 | **管理** → **邀请** | `kt admin invitations create` |
| 让应用连到另一台服务器 | 侧边栏里的服务器名称 → **添加服务器** | |

启用账号后，管理员才能看到**管理**。这些在 ktui 里都设置不了。

在网页上改的立即生效。改 `config.toml` 或 `KT_AUTH_*` 变量，要下次启动服务器才生效。`config.toml` 写坏了也不会改变谁能进来：**设置** → **安全检查**会指出要改哪一行。

<a id="四个层级"></a>

## 四层

| 层 | 管什么 | 什么时候用 |
|---|---|---|
| **L1** 选择主机 | 只在前端：应用连哪个后端 | 一直有（打包的应用自带） |
| **L2** 主机 Token（页面上叫“服务器 Token”） | “这个客户端到底能不能访问这台主机？” | 局域网主机或暴露到互联网的主机 |
| **L3** 管理员 Token | “这个请求能不能改主机的配置？” | 想让家人用这台主机，但不给改配置的权限 |
| **L4** 用户账号 | “这个请求用谁的对话和界面偏好？” | 多人共用一台主机 |

这几层可以叠着用。多人共用、配置要锁住的家用服务器，打开 L2 + L3 + L4；只有你一个人用的局域网主机，只开 L2；默认的桌面应用什么都不开。

<a id="架构不变量"></a>

## 登录管到哪里

认证全部放在 API 服务器的边界上（``api/auth/``）。引擎、Studio、生态瓶运行时和记录存储**完全**不知道有用户、Token 或主机这回事。启用 L4 后，用户之间靠路由隔离：每个通过认证的请求被送到它那个账号的节点，节点里有一个 ``Terrarium`` 引擎、它的 worker 和记录文件夹。引擎本身仍然是单租户的。节点不会因为空闲就被停掉，里面有生物或 worker 时也不会停：节点超过十个时，服务器只停掉最久没用、且既没有生物也没有 worker 的那一个，其余的都保留。

所以在任何认证模式下，命令行（``kt run``、``kt list``、``kt resume``）和内嵌的 TUI 都照原样工作，只有 FastAPI 服务器做多路分流。

## 配置

都写在 ``<config_dir>/config.toml`` 的 ``[auth]`` 段里：

```toml
[auth]
host_token = ""                   # off if empty
admin_token = ""                  # off if empty
multi_user = "off"                # off | optional | required
registration = "admin_only"       # open | invite_only | admin_only
loopback_bypass = true            # 127.0.0.1 skips L2 only
session_expire_hours = 2160       # a login unused for 90 days ends
session_idle_minutes = 0          # 0 = no idle expiry
bcrypt_rounds = 12                # password hash cost factor
contact = ""                      # whom to ask, shown on the login page
refuse_public_without_login = true  # see "Requests from the internet"
```

环境变量可以覆盖配置文件，优先级最高：

| 环境变量 | 含义 |
|---|---|
| ``KT_AUTH_HOST_TOKEN`` | L2 Token（直接写值） |
| ``KT_AUTH_HOST_TOKEN_FILE`` | 从文件读 L2 Token（Docker / systemd secrets） |
| ``KT_AUTH_ADMIN_TOKEN`` | L3 Token（直接写值） |
| ``KT_AUTH_ADMIN_TOKEN_FILE`` | 从文件读 L3 Token |
| ``KT_AUTH_MULTI_USER`` | ``off`` / ``optional`` / ``required`` |
| ``KT_AUTH_REGISTRATION`` | ``open`` / ``invite_only`` / ``admin_only`` |
| ``KT_AUTH_LOOPBACK_BYPASS`` | ``0`` / ``1`` |
| ``KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN`` | ``0`` / ``1`` |
| ``KT_AUTH_SESSION_EXPIRE_HOURS`` | 一次登录最长可以闲置多少小时 |
| ``KT_AUTH_SESSION_IDLE_MINUTES`` | 多少分钟没使用就结束登录；``0`` = 永不 |
| ``KT_AUTH_BCRYPT_ROUNDS`` | 密码哈希的代价因子 |
| ``KT_AUTH_DB`` | 账号数据库的路径，用来代替 ``<config_dir>/auth.db`` |

有 ``*_FILE`` 版本，是为了让密钥通过 Docker 的 ``secrets:`` 挂载或 systemd 的 ``LoadCredential=`` 指令送进来，这样它们不会出现在 ``/proc/<pid>/environ`` 里。

## 来自互联网的请求

没设登录时，谁能连到 KT，KT 就回应谁。同一台机器上只要跑着一个隧道程序，这个“谁”就成了整个互联网。别人能连到的 KT，要靠登录来保护。没设登录时，KT 多挡一层：带着隧道或公开代理痕迹的请求（比如用公网域名访问），KT 会拒绝（403），除非设置了下面任意一项：

- 主机 Token
- 用户账号，且 ``multi_user = "required"``

家庭网络、VPN 地址，还有 ``my-pc``、``my-pc.local`` 这类名字不受影响。桌面版更严：没设登录时，它只回应自己的窗口，以及你一个一个放行的网址；其他名字都拒绝，Tailscale 的名字也算。Agent 用的 [`kt-link`](symbionts.md) 在哪里都不会被拒绝，因为它带着邀请码或密钥。想用手机连 KT，用[在外面使用](use-from-outside.md)，别自己搭隧道。

如果另有东西在检查访问者，比如 Cloudflare Access、你的反向代理上的登录，或 IP 允许列表，就在那台电脑上打开**设置 → 手机与远程**，点**我已自行保护**，或者运行 `kt serve tunnel allow-public`。两种做法写的都是这项设置：

```toml
[auth]
refuse_public_without_login = false
```

放行后，浏览器里开着的网站只要知道这个网址，也进得来。桌面版不看这项设置：在桌面版点 **我已自行保护**，只放行刚才被拒绝的那一个网址，点旁边的**移除**就收回。用命令的话也要写上网址：`kt serve tunnel allow-public my-pc.tail1234.ts.net`。放行的网址存在 `app_names`：

```toml
[auth]
app_names = ["my-pc.tail1234.ts.net"]
```

你的反向代理要保留 `Host`，或用 `X-Forwarded-Host` 带上原来的名字，而且它监听的端口要和桌面版的不同。

### 其他网站的网页

你电脑上的浏览器也能连到 KT，不管它正开着哪个网站。所以在同样的条件下，如果一个网页的地址（`Origin` 请求头）是公网域名或公网地址，而且和请求发往的地址不一样，KT 会拒绝它的请求和 WebSocket（403，`page_not_allowed`）；没有地址的网页（`Origin: null`）同样拒绝。不带 `Origin` 的请求（程序发的），以及 `localhost`、家庭或 VPN 地址、``my-pc.local`` 这类名字上的网页，KT 照常响应。

另一个 KT 的网页要凭配对码放行，见[其他 KohakuTerrarium 的网页](use-from-outside.md#其他-kohakuterrarium-的网页)。之后它在 ``X-KT-Page-Key`` 请求头里带上自己的密钥，KT 只保存这个密钥的哈希。这个密钥只对那个网站有效。

反向代理转发请求时如果把 ``Host`` 换成了和浏览器里不一样的值，KT 自己的网页看起来就像别的网站。让代理保留 ``Host``；如果代理本身会检查访问者，也可以点**我已自行保护**。

<a id="隧道后面的主机令牌"></a>

### 隧道后面的主机 Token

``loopback_bypass`` 对来自互联网的请求同样不起作用：经过本机隧道进来的请求，一律要主机 Token。

<a id="发现主机启用了什么"></a>

## 查看主机开了哪些认证

```
GET /api/auth/capabilities                   (no auth required)
```

前端在调用任何其他 API 之前先请求它，才知道要让你输入什么。回应里没有任何密钥，只有各项是否启用和模式信息：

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

## 第 2 层：主机 Token

所有 ``/api/*`` 和 ``/ws/*`` 请求都要带同一个共享密钥。

```bash
# Generate + store a new host_token.
kt admin set-host-token
# rotates an existing one (same effect; alias):
kt admin rotate-host-token
```

Token 写进 ``<config_dir>/config.toml``。客户端这样带上它：

- HTTP：``Authorization: Bearer <token>``
- WebSocket：``Sec-WebSocket-Protocol: kt-token.<token>``（推荐，不会漏进代理日志），**或**用查询参数 ``?token=<token>``（方便 curl 的备选方式）。

**网页在另一个地址时的 socket。** 浏览器发 WebSocket 时不能带登录请求头，cookie 也发不到别的地址。所以网页界面先用一个普通的、已登录的请求申请一张票据：``POST /api/auth/socket-ticket``，内容是 ``{"path": "/ws/..."}``，再用 ``?kt_ticket=<ticket>`` 打开 socket。票据只能用一次，只对那个路径有效，30 秒内有效，它给 socket 的权限和申请它的请求一样：主机 Token、用户账号和管理员 Token。服务器日志里不会出现它。

**在浏览器里输入 Token。** 服务器要 Token 的网页会马上向你要，验证通过后存进浏览器的存储。这台服务器和其他服务器的 Token 都在“服务器”里修改，从侧边栏底部打开，手机上从设置里打开。

``GET /api/auth/host`` 会告诉带着主机 Token 的调用者：服务器的名称和版本、当前登录的是谁、送来的管理员 Token 对不对。它还会设置一个 cookie，给网页里的图片和下载用，浏览器加载这些东西时不带请求头。这个 cookie 是从 Token 算出来的，脚本读不到，只能读（``GET`` 和 ``HEAD``）不能改任何东西，Token 一换就失效。

**本机免 Token。** 默认情况下，来自 ``127.0.0.1`` / ``::1`` 的请求跳过 L2（``loopback_bypass = true``）。这让桌面应用用起来没有阻碍：它连自带的主机时不需要知道 Token。“从不向这台电脑要 Token”包括这台电脑上浏览器里打开的每一个网页，别的网站的网页也算；**设置 → 安全检查**里会写明这一点。开关是 ``<config_dir>/config.toml`` 里的 ``loopback_bypass``（或 ``KT_AUTH_LOOPBACK_BYPASS=0``）。设为 ``false``，这台电脑也要 Token；放在反向代理后面的生产部署一定要这样设：

```toml
[auth]
host_token = "..."
loopback_bypass = false
```

**CORS 预检。** ``OPTIONS`` 请求无条件通过 L2，跨源的浏览器才能完成预检，再发出真正带认证的请求。

## 第 3 层：管理员 Token

第二个共享密钥**只**管会改配置的接口：添加 LLM 密钥、登记 MCP 服务器、安装包、编辑模型和 profile。读取和聊天不受限制。

```bash
kt admin set-admin-token
```

客户端在相关接口上用 ``X-Admin-Token: <token>`` 带上它。L3 返回的 401 带 ``X-Auth-Required: admin``，前端据此区分“要管理员密码”和“要登录”。

这就是**家用服务器**的用法：拿到主机 Token 的人可以聊天、看配置；只有掌握管理员 Token 的运维者能改 LLM profile、装包。开了用户账号（第 4 层）之后，管理员角色的账号不需要管理员 Token。

<a id="第-4-层用户账户"></a>

## 第 4 层：用户账号

每个人一个账号，对话、界面偏好和 API Token 互相隔离。

```toml
[auth]
multi_user = "required"           # require login on every /api/*
registration = "invite_only"
```

设为 ``required`` 时，服务器无论哪种模式，每个 ``/api/*`` 请求和 ``/ws/*`` 连接都要登录，否则返回 401 和 ``X-Auth-Required: user``。例外是 ``/api/auth/capabilities``、``login``、``logout``、``register``，以及扩展包的带签名的界面文件。带管理员 Token 的请求访问大多数全主机接口不用登录，但列出对话、在对话里聊天或控制对话仍然要登录。worker 加入时用的是 lab Token（页面上叫“通行码”），不是账号。设为 ``optional`` 时，匿名调用者也能用这台主机。

**影响整台主机的改动只有运维者能做。** 账号启用时（``required`` 或 ``optional``），没有管理员角色的用户会被拒绝：

- 管理员 Token 保护的设置（LLM 密钥和 profile、MCP 服务器、扩展包）：需要管理员角色或管理员 Token。
- 断开、封锁 worker 或向它们部署，更换配对 Token（通行码），修改或执行应用更新，启用或停用技能：需要管理员角色或管理员 Token。

三种注册模式：

| 模式 | 能否自己注册 | 新用户怎么来 |
|---|---|---|
| ``open`` | 能 | ``POST /api/auth/register``（任何人） |
| ``invite_only`` | 能，但要邀请 Token | 管理员在管理页面生成一次性链接，或用 ``kt admin invitations create`` 生成 Token |
| ``admin_only`` | 不能 | 管理员运行 ``kt admin users add <username>`` |

所有用户共用的设置（密钥、模型、扩展包、MCP 服务器、更新），只有能改它们的人看得到。

**认证方式：**

- **网页（同源）**：``POST /api/auth/login`` 设置一个 ``HttpOnly`` + ``SameSite=Lax`` 的 cookie，之后浏览器在每个请求里带上它。
- **打包应用、命令行、跨源网页**：``POST /api/auth/tokens`` 生成一个长期有效的 API Token（只在创建时显示一次）。客户端用 ``Authorization: Bearer <token>`` 带上它。

**密码输错。** 同一个用户名连续输错五次不受任何限制。之后每多试一次，要比上一次多等 5 秒，最多等一分钟，页面会倒数。账号不会锁定：等完之后，输对密码马上能进，计数重新开始。等待期间的尝试会收到 429 和 ``Retry-After``。次数只记在内存里。已经登录的人不受影响。

**每个用户的数据放在哪里：**

```
<config_dir>/
├── auth.db
├── api_keys.yaml          # SHARED; admin-managed
├── llm_profiles.yaml      # SHARED; admin-managed
├── mcp_servers.yaml       # SHARED; admin-managed
└── users/
    └── <user_id>/
        ├── ui_prefs.json
        ├── ui_prefs_devices.json
        ├── projects.json
        ├── gems/
        ├── work/          # the user's own folder
        ├── project/       # the user's own Studio project
        ├── given.json     # what others gave this user
        └── sessions/
            └── <session-name>.kohakutr
```

LLM 密钥、profile 和 MCP 服务器是**全员共享**的（管理员管一份就行）。其他账号能看到有哪些 MCP 服务器，但看不到它们的参数、环境变量和请求头。对话和界面偏好**按用户分开**。

**工作目录。** 每个账号有自己的目录 ``users/<user_id>/work``，第一次用到时创建。这台服务器上的新对话默认从这里开始，除非另选目录；选目录时它排在最前面。在对话的“文件”列表里可以新建、上传、下载、重命名和删除文件。没有账号时，新对话从服务器的工作目录开始。

**Studio 项目。** 每个账号有自己的 Studio 项目 ``users/<user_id>/project``，其他账号看不到里面的内容。第一个管理员用的是服务器上的本地项目。其他人也能在 Studio 的**服务器的项目**下打开它：里面的生物人人可用，受信任的账号还能改。已安装包里的生物或模块是大家共用的，编辑页会说明这一点，并给一个复制按钮：点**做一份我自己的**，复制到自己的项目里。第一个管理员看到的按钮是**做一份来修改**，因为这份复制出来的东西大家都看得到。生物用工具改了扩展包里的文件时，会被告知这个文件属于那个扩展包。

**发送副本。** 在**历史**里对话的菜单上，或在珍珠上，点**发一份副本给…**，就能把它发给这台服务器上的另一个人。副本归对方所有，在对方自己的目录里工作，两边之间不留任何通道。每个有账号的人都能看到其他账号的名称。哪些东西会带过去、哪些留下，见[把副本送给别人](give-a-copy.md)。用 API 也一样：``POST /api/sessions/<name>/give``，内容是 ``{"to": "name"}``；回应里的 ``left``、``pictures`` 和 ``away`` 说明哪些没带过去。

**对话名称。** 请求里写的对话名称指用户自己的对话。运维者还能按名称打开共享记录文件夹里的对话，查找顺序排在自己的后面。保存的对话列表里，运维者能看到这些全部。lab 主机上的用户能看到并打开自己启动的共享对话，看不到别的账号启动的。没记录账号的旧对话，用完整名称打开。合并过的对话，启动过其中任何一部分的人都算有份。任何模式下，用户的新对话都存在用户自己的目录里。

**账号的 worker。** 接受 worker 的主机上（设置 → **机器**，或 ``kt serve start --mode lab-host``），每个 worker 属于一个账号，只有这个账号看得到它、它上面的生物和对话。归谁由 worker 出示的 Token 决定：主 Token（``--lab-token``）属于第一个启用中的管理员。要给别的账号的机器配命令，管理员在设置 → **机器** 的**名称与启动…** 里复制，或用 ``POST /api/lab/pairing-tokens/rotate?account=<user_id>`` 生成那个账号的 Token，它存在 ``users/<user_id>/worker-token``。换新 Token 不会断开已经连上的 worker。``GET /api/lab/status`` 和 ``/api/lab/clients/…`` 也支持 ``?account=<user_id>``，管理员由此可以查看、断开和封锁每个账号的 worker。

**请求里的路径。** 账号启用时，没有管理员角色、也没有管理员 Token 的用户，不能在请求里指定 ``<config_dir>``、记录文件夹或账号数据库里的路径：在那里读、写、列目录、监视、移动、启动生物都会被拒绝（403 ``host_path_refused``）。可以用的是用户自己的 ``users/<user_id>/``、本地项目、默认工作目录，以及读取已安装的扩展包。主机文件系统的其余部分，对受信任的账号仍然开放。

**受信任和受限的账号。** 账号能做什么，由管理员在创建账号或邀请时决定，之后还可以在账号列表里改：

| | 信任（默认） | 受限 |
|---|---|---|
| 文件夹 | 全部 | 自己的工作目录、自己的 Studio 项目和你指定的文件夹 |
| 命令、终端、自带代码 | 可以 | 不可以 |
| 自己生物的日志、环境变量 | 可以 | 不可以 |
| 服务器日志（记着每个人做了什么） | 只有管理员 | 不可以 |
| [电脑操作](computer-use.md#账号)、[共享浏览器](browser.md#多用户主机)及其登录状态 | 只有管理员 | 不可以 |

受信任的账号实际上能读到主机上的一切，因为它的生物是以服务器的系统账号执行命令的。在有这个选项之前就存在的账号算受信任账号，开放注册来的账号也是。管理员什么都能做。所有受信任的账号共用同一份[可以工作的服务器和容器](work-elsewhere.md)列表，也共用那个系统账号的 SSH 登录。**管理 → 安全**列出谁能碰到什么。

文件夹一行写一个，或者用 ``--folder`` 指定。``laptop: /home/me/code`` 指已连接的机器 ``laptop`` 上的文件夹。

```bash
kt admin users add guest --limited --folder /srv/team
kt admin users limit guest --folder /srv/team --folder "laptop: /home/me/code"
kt admin users trust guest
kt admin invitations create --limited
```

受限账号的生物用不了这些：

- ``bash`` 和 ``python`` 工具、要启动一个程序的 MCP 服务器，以及本身就是一个独立程序的模型；
- 生物自己文件夹里的工具、插件、触发器和命令；
- 已安装包里的同类东西，除非它的类写了 ``runs_code = False``；
- 自己文件夹里的配置写的环境变量、``api_key_env`` 和 ``base_url``。它们只用服务器上设好的模型。

生物的其他功能都正常，文件工具只能在开放的文件夹里用。其他请求如果指向没开放的文件夹，返回 403 ``folder_not_open``；访问终端、日志和环境变量返回 403 ``limited_account``。

改文件夹立即生效。账号改为受限时，它正在运行的生物会停下，对话仍然保存着。改为受信任时，所有文件夹马上开放，命令则要在之后打开的对话里才能用。账号的任何改动都会结束它已打开的连接（终端也在内），网页会带着新权限重新连接。用 ``kt admin`` 做的改动，几秒内就会传到正在运行的服务器。

账号停用期间，没人能用它登录，它的生物也不运行。保存下来的东西都在，账号重新启用时，原本在运行的对话会回来。

<a id="在网页上启用账户"></a>

## 在网页上启用账号

**设置** → **账号**里的**多人共用这个 KT**会让你填用户名和密码，创建第一个管理员。从这时起，打开 KT 的每个人都要登录（`multi_user = "required"`）。正在运行的东西会停一下，然后自己继续；连着的机器会重新加入；不需要重启。之后管理员在**管理** → **账号**里创建其他账号或邀请别人，并在那里决定每个账号能做什么。给别的账号接机器时，设置 → **机器**会给管理员带那个账号通行码的命令。

同一个地方的**停用账号**会把登录去掉：之后谁打开 KT 都能看、能改所有东西。启用账号之前就有的东西回到原样。用账号创建的对话仍然保存在 `users/<user_id>/sessions` 里，重新启用账号后又会显示。

以前用过账号的话，现在这里的东西归最早的那位管理员。用某位管理员的用户名和密码登录，或者换一个新用户名，再添一位管理员。

能改服务器设置的人才看得到这一项：既没有账号也没有管理员 Token 时是所有人；否则是管理员和持有管理员 Token 的人。KT 启动时设置了 `KT_AUTH_MULTI_USER` 的话，以它为准，网页只告诉你这一点。

<a id="引导配方"></a>

## 从头搭一台家用服务器

用命令行从零开始：

```bash
# 1. Generate auth secrets.
kt admin set-host-token
kt admin set-admin-token

# 2. Edit <config_dir>/config.toml to set multi_user + registration:
#    [auth]
#    multi_user = "required"
#    registration = "invite_only"

# 3. Create the first administrator (it asks for a password; the page can do it too).
kt admin users add operator --role admin

# 4. Generate invitations for family members.
kt admin invitations create --role user --expires-in-hours 168

# 5. Start the server.
kt serve start --host 0.0.0.0
```

给每位家人发一条链接 ``<address of KT>/#invite=<token>``，打开就是让他们起用户名、设密码的页面。在管理页面创建的邀请直接显示成这种链接。

在服务器那台电脑上操作的人，或者有主机 Token 或管理员 Token 的人，可以在网页上创建第一个管理员。如果前面是你自己的代理，而它不表明自己是代理（没有 `X-Forwarded-For` 之类的请求头），每个访问者看起来都像是在那台电脑上操作：要么在把代理开放给别人之前先创建第一个管理员，要么设置主机 Token 并把 `loopback_bypass` 设为 `false`。

`kt admin` 还能列出、停用和删除账号、指定管理员、撤销邀请，见 [`kt admin`](../reference/cli.md#kt-admin)。它操作的是 `~/.kohakuterrarium`。服务器启动时用了自己的目录（`--home-dir` 或 `KT_CONFIG_DIR`），这里也要指定同一个：

```bash
kt admin users add operator --role admin --home-dir /srv/kt
```

还没有管理员的服务器会在控制台打印出完整的命令。

## 有人忘了密码，或者要离开

管理员在**管理** → **账号**里给他们设一个**新密码**。他们的浏览器要重新登录；他们的生物继续运行，API Token 保留。之后他们可以在**设置** → **账号**里自己改密码。

自己在那里改密码时，其他所有浏览器上的登录立即结束。同一页的**你在哪些地方登录**列出每个浏览器、手机和程序，以及上次使用时间，可以一个个结束。API Token 和程序在改密码后照样能进；KT 会说明有多少个，也可以在那里结束它们。

**管理** → **安全** → **可以问谁**里可以写一行自己的话，比如姓名和电话。它会显示在登录页，以及 KT 提示需要找管理员的地方。能打开页面的人都看得到。配置里对应 ``contact``。

退出登录时，浏览器里打了字还没发送的内容，以及没保存的文件和珍珠的改动都会清掉，下一个用这个浏览器的人看不到。同一个 KT 的其他已打开标签页会重新加载，显示登录页。登录过期则什么都不会清。

磁盘满了的时候，人们仍然能登录。这样的登录只记在内存里，直到 KT 停止；一有空间就会保存下来。**设置** → **安全检查**会告诉管理员有多少个这样的登录。

账号一停用，它和它的生物、Gems 立即停下，重新启用后原样回来。删除的账号回不来，但它的对话和文件仍在 ``users/<user_id>/`` 里，除管理员外谁都打不开。**设置** → **文件**向管理员显示每个人占了多少磁盘空间，也包括已删除账号的文件夹；没人需要时，自己把这样的文件夹删掉。

<a id="把现有单用户主机迁移到多用户"></a>

## 从单人使用改成多人使用

必须登录（`required`）时，原来的东西都归第一个管理员：对话、Gems、共生者、worker、项目、置顶和归档的对话、网页设置，还有 Studio 里的生物和与它们的对话。记录文件留在原处。以后停用账号，大家又能看到全部内容，状态是管理员留下的样子。

要把对话、项目、网页偏好和 Studio 里的对话交给另一个账号，就把它们迁过去：

```bash
kt admin migrate --from-shared-state --to-user NAME --dry-run   # says what it would move
kt admin migrate --from-shared-state --to-user NAME
```

先停掉 KT：打开着的对话不会被搬走，命令会告诉你是哪些。原本在运行的对话、Gems 和共生者，在 KT 再次启动时从新位置恢复运行。

<a id="加密原语"></a>

## 用到的密码学算法

| 用途 | 算法 |
|---|---|
| 密码哈希 | bcrypt（代价因子可配置，默认 12） |
| API Token 哈希 | SHA3-512（单向，查找快） |
| Session ID 生成 | ``secrets.token_urlsafe(32)``（256 位） |
| Token / 管理员密钥比较 | ``secrets.compare_digest``（恒定时间） |

API Token 和邀请用密码学安全随机数生成器（CSPRNG）生成，只存哈希，所以数据库泄露了也没法拿去重放。

<a id="威胁模型"></a>

## 威胁模型

**设置 → 安全检查**列出这台主机当前有哪些地方是敞开的，比如别人不用登录就能访问的服务器、开放注册，每一项都带一个处理按钮。`kt doctor` 打印同样的清单；对必须登录的服务器，只打印机器本身仍然敞开的部分。

| 威胁 | 靠什么防住 |
|---|---|
| 局域网里的人扫到端口后直接调 API | L2 |
| 室友用共享主机时换掉你的 LLM profile | L3 或 L4 |
| 两个家人的聊天记录串在一起 | L4 |
| URL 里的 Token 经 referer 或代理日志泄露 | WebSocket 子协议认证 |

认证**防不住**这些：

- 能用 shell 访问 ``<config_dir>/`` 的人：可以读 ``auth.db``（里面是 bcrypt 哈希，离线破解是常规成本），**也**能读每个用户的记录文件。认证守的是 API 边界，不是操作系统边界。
- 受信任的用户：他们的生物带着没有沙箱的 shell 或文件工具，或者他们打开生物的终端，这些都以服务器的系统账号运行，读得到同样的文件，包括别人的目录。
- 侧信道攻击（时间、流量分析）：不在考虑范围内。

## TLS

框架**不**自己处理 TLS。运维者在前面放一个反向代理（Caddy / nginx / Traefik）提供 HTTPS，见[反向代理与 TLS](deployment-reverse-proxy.md)。

<a id="参见"></a>

## 延伸阅读

- [用 Docker 部署](deployment-docker.md)：通过 ``secrets:`` 挂载给 ``[auth]`` 配置
- [用 systemd 部署](deployment-systemd.md)：通过 ``LoadCredential=`` 指令给 ``[auth]`` 配置
- [反向代理与 TLS](deployment-reverse-proxy.md)：TLS 终结，以及静态前端放在别处时的 CORS 允许列表
