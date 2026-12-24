---
title: 身份验证
summary: 四个可选的身份验证层（主机令牌、管理员密码、用户账户）在 API 服务器边界堆叠。按部署形态配置；默认全部关闭。
tags:
  - guides
  - deployment
  - authentication
---

# 身份验证

KohakuTerrarium 默认以无身份验证模式运行，适合桌面应用在 loopback
上运行，操作系统用户即是信任边界。其他场景（局域网主机、家庭服务器、
互联网暴露的部署）有四个可选的身份验证层在 API 服务器上堆叠。每一层
都通过 ``[auth]`` 配置节段选择性启用；默认值保留单用户开放主机行为。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行、文件 |
|---|---|---|
| 设置或更换主机令牌 | **管理** → **安全** | `kt admin set-host-token`、`kt admin rotate-host-token` |
| 设置或更换管理员令牌 | **管理** → **安全** | `kt admin set-admin-token` |
| 启用或停用账户 | **设置** → **账户** | `config.toml` 的 `multi_user`、`KT_AUTH_MULTI_USER` |
| 添加账户、选择它能做什么 | **管理** → **用户** | `kt admin users add`、`trust`、`limit` |
| 给忘记密码的人设新密码 | | `kt admin users reset-password` |
| 让别人自己创建账户 | **管理** → **邀请** | `kt admin invitations create` |
| 让应用连到另一台服务器 | 侧边栏的服务器名称 → **添加服务器** | |

启用账户时，管理员才看得到 **管理**。ktui 不能设置这些。

## 四个层级

| 层级 | 关卡 | 使用场景 |
|---|---|---|
| **L1** 主机选择 | 仅前端：应用连接哪个后端 | 总是启用（打包应用内置） |
| **L2** 主机令牌 | "客户端是否被允许连接此主机？" | 局域网 / 互联网暴露的主机 |
| **L3** 管理员令牌 | "调用者是否被允许修改主机配置？" | 你希望家人使用主机但不给配置权限 |
| **L4** 用户账户 | "请求作用于哪个用户的会话 / UI 偏好？" | 多用户共享主机 |

各层可以组合。锁定配置的多用户家庭服务器同时启用 L2 + L3 + L4；
单用户局域网主机只启用 L2；默认桌面什么都不启用。

## 架构不变量

身份验证完全位于 API 服务器边界（``api/auth/``）。引擎、Studio、
terrarium runtime 和 session store 对用户、令牌、主机**毫不知情**。
当 L4 启用时，每个已认证请求会路由到其账户的节点：一个 ``Terrarium`` 引擎、
它的 worker 和它的会话文件夹。引擎本身保持单租户。节点不会因为闲置而停止，仍有
生物或 worker 的节点也绝不会停止：超过十个节点时，只会停止最久未使用且两者都
没有的节点，否则保留所有节点。

这意味着 CLI（``kt run``、``kt list``、``kt resume``）和内嵌 TUI
在所有身份验证模式下保持不变；只有 FastAPI 服务器进行多路复用。

## 配置

所有配置都在 ``<config_dir>/config.toml`` 的 ``[auth]`` 节段下：

```toml
[auth]
host_token = ""                   # 空字符串 = 关闭
admin_token = ""                  # 空字符串 = 关闭
multi_user = "off"                # off | optional | required
registration = "admin_only"       # open | invite_only | admin_only
loopback_bypass = true            # 127.0.0.1 跳过 L2
session_expire_hours = 2160       # 登录 90 天没使用才失效
session_idle_minutes = 0          # 0 = 不按空闲过期
bcrypt_rounds = 12                # 密码哈希成本因子
refuse_public_without_login = true  # 见“来自互联网的请求”
```

环境变量覆盖（最高优先级）：

| 环境变量 | 含义 |
|---|---|
| ``KT_AUTH_HOST_TOKEN`` | L2 令牌（内联） |
| ``KT_AUTH_HOST_TOKEN_FILE`` | 从文件读取 L2 令牌（Docker / systemd secrets） |
| ``KT_AUTH_ADMIN_TOKEN`` | L3 令牌（内联） |
| ``KT_AUTH_ADMIN_TOKEN_FILE`` | 从文件读取 L3 令牌 |
| ``KT_AUTH_MULTI_USER`` | ``off`` / ``optional`` / ``required`` |
| ``KT_AUTH_REGISTRATION`` | ``open`` / ``invite_only`` / ``admin_only`` |
| ``KT_AUTH_LOOPBACK_BYPASS`` | ``0`` / ``1`` |
| ``KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN`` | ``0`` / ``1`` |
| ``KT_AUTH_SESSION_EXPIRE_HOURS`` | 登录可以闲置几小时 |
| ``KT_AUTH_SESSION_IDLE_MINUTES`` | 几分钟没有使用就结束登录；``0`` = 不会 |
| ``KT_AUTH_BCRYPT_ROUNDS`` | 密码哈希的成本系数 |
| ``KT_AUTH_DB`` | 账户数据库的路径，取代 ``<config_dir>/auth.db`` |

``*_FILE`` 变体的存在是为了让密钥通过 Docker ``secrets:`` 挂载或
systemd ``LoadCredential=`` 指令传递，因此它们永远不会出现在
``/proc/<pid>/environ`` 中。

## 来自互联网的请求

没有设置登录时，KT 会响应所有能连到它的人。同一台机器上的隧道程序会让互联网上的所有人
都能连到。因此，带有隧道或公开代理特征（例如公开的主机名）的请求会被 KT 拒绝（403），
除非设置了以下其中一项：

- 主机令牌
- 用户账户，且 ``multi_user = "required"``

家庭网络、VPN 地址，以及 ``my-pc``、``my-pc.local`` 这类名称不受影响。要用手机连到 KT，
请使用[在外面使用](use-from-outside.md)，不要自己架设隧道。

如果有其他机制检查访客，例如 Cloudflare Access、反向代理上的登录或 IP 允许列表，请在
电脑上的 **设置 → 手机与远程** 按 **我自己有保护**，或运行 `kt serve tunnel allow-public`。
两者都会写入这项设置：

```toml
[auth]
refuse_public_without_login = false
```

### 其他网站的网页

你电脑上的浏览器不管显示哪个网站，也都能连到 KT。因此在同样的条件下，如果网页的地址
（``Origin`` 头）是公开的名称或地址，而且不是请求所连的地址，KT 也会拒绝它的请求和
WebSocket（403，``page_not_allowed``）；没有地址的网页（``Origin: null``）也一样。没有
``Origin`` 的请求（程序），以及 ``localhost``、家庭网络或 VPN 地址、``my-pc.local`` 这类名称
的网页，都会得到响应。

另一个 KT 的网页用代码放行，见
[其他 KohakuTerrarium 的网页](use-from-outside.md#其他-kohakuterrarium-的网页)。之后它会在
``X-KT-Page-Key`` 头中发送自己的密钥；KT 只存储密钥的哈希值。这把密钥只对那个网站有效。

如果反向代理转发请求时改掉了浏览器中的 ``Host``，KT 自己的网页看起来就像别的网站。请让代理
保留 ``Host``；如果代理会检查访客，也可以按 **我自己有保护**。

### 隧道后面的主机令牌

``loopback_bypass`` 也不适用于来自互联网的请求：经由同一台机器上的隧道时，一律需要主机
令牌。

## 发现主机启用了什么

```
GET /api/auth/capabilities                   （无需认证）
```

前端在任何其他 API 调用之前先访问这个端点，以了解需要提示什么。
响应不包含任何密钥，只有启用标志 + 模式元数据：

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

一个共享密钥控制每一个 ``/api/*`` 和 ``/ws/*`` 请求。

```bash
# 生成 + 存储新的 host_token。
kt admin set-host-token
# 轮换已有的令牌（效果相同；别名）：
kt admin rotate-host-token
```

令牌写入 ``<config_dir>/config.toml``。客户端通过以下方式提供：

- HTTP：``Authorization: Bearer <token>``
- WebSocket：``Sec-WebSocket-Protocol: kt-token.<token>``（首选，
  不会泄漏到代理日志中）**或** ``?token=<token>`` 查询字符串
  （便于 curl 使用的回退方案）。

**网页在另一个地址时的 WebSocket。** 浏览器打开 WebSocket 时不能带登录标头，cookie
也不会发送到另一个地址。所以网页先用普通的、已登录的请求
``POST /api/auth/socket-ticket``（内容是 ``{"path": "/ws/..."}``）拿一张票，再用
``?kt_ticket=<ticket>`` 打开 WebSocket。一张票只能用一次、只能用于那个路径、30 秒内
有效，权限和拿票的请求相同：host token、用户账号和 admin token。服务器的日志里
看不到它。

**在浏览器里输入令牌。** 服务器需要令牌时，网页会立刻询问，验证之后保存在浏览器里。
这台服务器和其他服务器的令牌都在“服务器”里更改：从侧边栏底部打开，手机上则从设置打开。

``GET /api/auth/host`` 会告诉带着 host token 的请求：服务器的名称和版本、谁已登录、
送来的 admin token 是否正确。它还会设置一个 cookie，供网页里的图片和下载使用，因为
浏览器加载它们时不带标头。这个 cookie 由令牌推导而来，脚本读不到，只能读取
（``GET`` 和 ``HEAD``），不能更改任何东西，令牌更换后就失效。

**Loopback 旁路。** 默认情况下，来自 ``127.0.0.1`` / ``::1`` 的请求
跳过 L2（``loopback_bypass = true``）。这让桌面应用使用顺畅：你的
应用不需要知道令牌就能与自己捆绑的主机通信。“这台电脑
从不询问”也包括在它的浏览器里开着的每个页面，其他网站的页面也算；
“设置 → 安全检查”会列出这一点。开关是 ``<config_dir>/config.toml`` 里的
``loopback_bypass``（或 ``KT_AUTH_LOOPBACK_BYPASS=0``）。想让这台电脑也要
令牌，就设为 ``false``；在反向代理后的生产部署中一定要这样设：

```toml
[auth]
host_token = "..."
loopback_bypass = false
```

**CORS 预检。** ``OPTIONS`` 请求无条件通过 L2，使跨域浏览器能够在
发送实际（已认证）请求之前完成预检。

## 第 3 层：管理员令牌

第二个共享密钥**仅**控制配置修改路由：添加 LLM 密钥、注册 MCP
服务器、安装软件包、编辑模型 / 配置文件。读取访问和对话使用不被控制。

```bash
kt admin set-admin-token
```

客户端在相关路由上通过 ``X-Admin-Token: <token>`` 提供。来自 L3
的 401 响应携带 ``X-Auth-Required: admin``，前端据此区分"需要管理员
密码"和"需要登录"。

这就是**家庭服务器**模式：拥有主机令牌的人可以对话 / 读取配置；
只有持有管理员令牌的运营者可以修改 LLM 配置文件或安装软件包。启用用户账户（第 4 层）后，
admin 角色的账户不需要管理员令牌。

## 第 4 层：用户账户

带隔离会话、UI 偏好和 API 令牌的按用户账户。

```toml
[auth]
multi_user = "required"           # 每个 /api/* 都需要登录
registration = "invite_only"
```

使用 ``required`` 时，无论服务器以哪种模式运行，每个 ``/api/*`` 请求和每个
``/ws/*`` 连接都需要登录。未登录时返回 401 和 ``X-Auth-Required: user``。例外是
``/api/auth/capabilities``、``login``、``logout``、``register``，以及软件包带签名的
UI 文件。带管理员令牌的请求访问大多数主机级路由时不需要登录，但列出、对话或控制会话仍需登录。worker 用 lab 令牌加入，
不使用账户。使用 ``optional`` 时，匿名调用者也可以使用主机。

**影响整个主机的更改只限运营者。** 启用账户时（``required`` 或 ``optional``），没有
admin 角色的用户会被拒绝：

- 受管理员令牌保护的设置（LLM 密钥和配置文件、MCP 服务器、软件包）：需要 admin 角色
  或管理员令牌。
- 断开、阻止 worker 或向其部署，轮换配对令牌，更改或执行应用更新，以及启用或停用
  skill：需要 admin 角色或管理员令牌。

三种注册模式：

| 模式 | 自助注册 | 新用户来自 |
|---|---|---|
| ``open`` | 是 | ``POST /api/auth/register``（任何人） |
| ``invite_only`` | 是，需令牌 | 管理员在管理页面创建一次性链接，或用 ``kt admin invitations create`` 生成令牌 |
| ``admin_only`` | 否 | 管理员运行 ``kt admin users add <username>`` |

所有用户共用的设置（密钥、模型、包、MCP 服务器、更新）只显示给有权修改的人。

**身份验证形态：**

- **Web（同源）**：``POST /api/auth/login`` 设置 ``HttpOnly`` +
  ``SameSite=Lax`` Cookie。浏览器在每个后续请求中发送它。
- **打包应用 / CLI / 跨源 Web**：``POST /api/auth/tokens`` 生成长期
  API 令牌（创建时仅显示一次）。客户端通过
  ``Authorization: Bearer <token>`` 提供。

**密码不正确时。** 同一个用户名连续五次密码不正确都不用等。之后每再试一次，
要等的时间比上一次多 5 秒，最多一分钟，页面会倒数秒数。账户不会被锁定：等完之后，
正确的密码马上可以登录，次数重新计算。等待期间的尝试会收到 429 和 ``Retry-After``。
KT 只在内存里记录次数。已经登录的人不受影响。

**按用户数据布局：**

```
<config_dir>/
├── auth.db
├── api_keys.yaml          # 共享，管理员维护
├── llm_profiles.yaml      # 共享，管理员维护
├── mcp_servers.yaml       # 共享，管理员维护
└── users/
    └── <user_id>/
        ├── ui_prefs.json
        ├── projects.json
        ├── gems/
        ├── work/          # 用户自己的文件夹
        └── sessions/
            └── <session-name>.kohakutr
```

LLM 密钥、配置文件和 MCP 服务器是**共享的**（管理员只需要管理一次）。其他账户能看到有哪些
MCP 服务器，看不到它们的参数、环境变量和请求头。
会话和 UI 偏好是**按用户**的。

**工作文件夹。** 每个账户都有自己的文件夹 ``users/<user_id>/work``，首次使用时创建。
在这台服务器上新建会话时，如果没有选择其他文件夹，就从这里开始；它也排在文件夹选择器的
第一位。在会话的文件列表中可以新建、上传、下载、重命名和删除文件。没有启用账户时，
新会话从服务器的工作目录开始。

**Studio 项目。** 每个账户在 Studio 中有自己打开的项目，打开项目不会改变别人看到的内容。
已安装的包里的生物和模块是大家共用的：编辑页会写明这一点，也有按钮可以复制它。受限账户按**做一份我自己的**，它就会复制到这个账户自己的项目里。
其他账户共用服务器的本地项目，所以他们看到的按钮是**做一份来修改**，复制出来的大家都看得到。
两个账户可以打开同一个文件夹，也包括服务器的本地项目。

**会话名称。** 请求中的会话名称指用户自己的会话。运营者还可以按名称打开共享会话文件夹中的
会话，自己的会话优先。已保存会话的列表会向运营者显示所有这些会话。lab 主机的用户能看到
并打开自己启动的共享会话，不能打开其他账户启动的会话。没有记录账户的旧会话可以用完整名称
打开。合并后的会话属于启动过其中任一部分的每个用户。
在任何模式下，用户的新会话都保存在自己的文件夹中。

**账户的 worker。** 在接受 worker 的主机上（设置 → **机器**，或 ``kt serve start --mode lab-host``），
每个 worker 属于一个账户，只有该账户能看到它、它的生物和它的会话。由 worker 出示的
令牌决定：主令牌（``--lab-token``）属于第一个启用的管理员。管理员在设置 → **机器** 的
**名称与启动…** 里为其他账户复制命令，或用
``POST /api/lab/pairing-tokens/rotate?account=<user_id>`` 为其他账户创建令牌，它保存在
``users/<user_id>/worker-token``。新令牌不会断开已连接的 worker。
``GET /api/lab/status`` 和 ``/api/lab/clients/…`` 也接受 ``?account=<user_id>``，管理员可以查看、
断开和阻止每个账户的 worker。

**请求中的路径。** 启用账户时，没有 admin 角色或管理员令牌的用户不能指定
``<config_dir>``、会话文件夹或账户数据库中的路径：在其中读取、写入、列出、监视、移动
或启动生物都会被拒绝（403 ``host_path_refused``）。允许的是用户自己的
``users/<user_id>/``、本地项目、默认工作文件夹，以及读取已安装的软件包。主机文件系统的
其余部分对受信任的账户开放。

**信任账户和受限账户。** 账户可以做什么由管理员在创建账户时或在邀请中决定，之后可以在
账户列表中更改：

| | 信任（默认） | 受限 |
|---|---|---|
| 文件夹 | 全部 | 自己的工作文件夹、自己的 Studio 项目，以及你指定的文件夹 |
| 命令、终端、自己的代码 | 可以 | 不可以 |
| 服务器日志、环境变量 | 可以 | 不可以 |
| [电脑操作](computer-use.md#账户)、[共用的浏览器](browser.md#多用户主机)和其中的登录 | 只有管理员 | 不可以 |

信任账户实际上能读取主机上的所有内容，因为它的生物以服务器的系统账户运行命令。
在有这个选项之前就存在的账户都是信任账户，通过开放注册创建的账户也是。管理员什么都能做。
**管理 → 安全** 列出谁能接触到什么。

文件夹每行一个，或用 ``--folder`` 指定。``laptop: /home/me/code`` 表示已连接机器
``laptop`` 上的文件夹。

```bash
kt admin users add guest --limited --folder /srv/team
kt admin users limit guest --folder /srv/team --folder "laptop: /home/me/code"
kt admin users trust guest
kt admin invitations create --limited
```

受限账户的生物没有：

- ``bash`` 和 ``python`` 工具、以程序形式启动的 MCP 服务器，以及本身作为程序运行的模型；
- 来自生物自己文件夹的工具、插件、触发器和命令；
- 已安装软件包中的同类部分，除非其类声明 ``runs_code = False``；
- 自己文件夹中的配置里的环境变量、``api_key_env`` 和 ``base_url``。它们使用服务器上
  设置好的模型。

生物的其他部分照常工作，文件工具只在开放的文件夹中使用。其他对未开放文件夹的请求返回
403 ``folder_not_open``；终端、日志和环境变量返回 403 ``limited_account``。

更改文件夹立即生效。账户变为受限时，正在运行的生物会停止，会话仍会保留。变为信任时，
所有文件夹立即开放，命令在此之后打开的会话中可以使用。在账户列表中做的更改还会结束该账户
已打开的连接，包括终端；页面会以新的权限重新连接。
用 ``kt admin`` 做的修改，运行中的服务器几秒内就会生效。

账户停用期间无法登录，它的生物也不会运行。保存的内容都会保留；重新启用后，原本在运行的会话会恢复。

## 在网页上启用账户

**设置** → **账户** → **这个 KT 有好几个人用** 会询问名称和密码，并创建第一个管理员。之后打开 KT 的
每个人都要登录（`multi_user = "required"`）。正在运行的东西会停一下，然后自己继续；已连接的机器会重新加入；
不用重新启动。接着由管理员在 **管理** → **用户** 创建其他账户，或邀请别人，并在那里选择每个账户可以做什么。
要加入另一个账户的机器，管理员可以在设置 → **机器** 取得带有那个账户通行码的命令。

同一处的 **停用账号** 会取消登录：打开 KT 的人都能看到和更改所有东西。使用账户之前的东西会回到原处。
用账户创建的会话继续保存在 `users/<user_id>/sessions`，再次启用账户时就会出现。

如果以前有过账户，现在这里的东西会归最早的管理员。请用管理员的名称和密码登录，或取一个新名称，再增加一位管理员。

可以更改服务器的人才看得到这里：没有账户也没有管理员令牌时是每个人，否则是管理员和持有管理员令牌的人。
如果 KT 启动时设置了 `KT_AUTH_MULTI_USER`，就由它决定，网页只会说明这一点。网页上的更改立即生效；
`config.toml` 或 `KT_AUTH_*` 环境变量的更改在服务器下次启动时生效。

## 引导配方

用命令行新搭建家庭服务器：

```bash
# 1. 生成身份验证密钥。
kt admin set-host-token
kt admin set-admin-token

# 2. 编辑 <config_dir>/config.toml 设置 multi_user + registration：
#    [auth]
#    multi_user = "required"
#    registration = "invite_only"

# 3. 创建第一个管理员（会询问密码；网页上也可以做）。
kt admin users add operator --role admin

# 4. 为家庭成员生成邀请。
kt admin invitations create --role user --expires-in-hours 168

# 5. 启动服务器。
kt serve start --host 0.0.0.0
```

把链接 ``<KT 的地址>/#invite=<令牌>`` 发给每位家庭成员，打开后就能取名字、设密码。
在管理页面创建的邀请会直接显示成这条链接。

坐在服务器那台电脑前的人，或持有主机令牌或管理员令牌的人，可以在网页上创建第一个管理员。
如果你自己的代理没有表明自己是代理（没有 `X-Forwarded-For` 之类的头），每个访客看起来都像坐在
那台电脑前：请在把代理开放给别人之前先创建第一个管理员，或设置主机令牌并加上
`loopback_bypass = false`。

`kt admin` 也能列出、停用和删除账户，指定管理员，撤销邀请，见 [`kt admin`](../reference/cli.md#kt-admin)。
它使用 `~/.kohakuterrarium`。如果服务器启动时另外指定了文件夹（`--home-dir` 或 `KT_CONFIG_DIR`），
请指定同一个文件夹：

```bash
kt admin users add operator --role admin --home-dir /srv/kt
```

还没有管理员的服务器会在它的终端显示完整的命令。

## 把现有单用户主机迁移到多用户

要求账号时，第一个管理员拥有原本就在的东西：会话、Gems、Symbiont 与机器。文件留在原处；再把账号关掉时，所有人又都能使用它们。

要把会话、项目和网页的偏好设置交给另一个账号，就搬过去：

```bash
kt admin migrate --from-shared-state --to-user NAME --dry-run   # 只说会搬什么
kt admin migrate --from-shared-state --to-user NAME
```

请先停止 KT：开着的会话不会被搬走，命令会说是哪些。原本在运行的会话、Gems 与 Symbiont，
会在 KT 再次启动时于新位置恢复。

## 加密原语

| 用途 | 原语 |
|---|---|
| 密码哈希 | bcrypt（成本因子可配置；默认 12） |
| API 令牌哈希 | SHA3-512（单向、快速查找） |
| 会话 ID 生成 | ``secrets.token_urlsafe(32)``（256 位） |
| 令牌 / 管理员比较 | ``secrets.compare_digest``（常量时间） |

API 令牌和邀请由 CSPRNG 生成并以哈希形式存储，DB 泄漏无法被重放。

## 威胁模型

**设置 → 安全检查** 列出主机现在开放的内容，例如别人不用登录就能连到的服务器、开放的注册，每一项都有一个按钮。`kt doctor` 会打印同一份清单；服务器要求账号时，只打印这台机器本身开放的事。

| 威胁 | 防御层 |
|---|---|
| 局域网邻居扫描端口并调用 API | L2 |
| 室友使用共享主机改你的 LLM 配置文件 | L3 或 L4 |
| 两位家庭成员的对话历史互相污染 | L4 |
| URL 中的令牌通过 referer / 代理日志泄漏 | WS 子协议认证 |

身份验证**不**防御：

- 拥有 ``<config_dir>/`` shell 访问权限的用户：他们能读取 ``auth.db``
  （bcrypt 哈希；离线破解是标准成本）以及每位用户的会话文件。身份
  验证是 API 边界，不是操作系统边界。
- 其生物拥有未沙箱化的 shell 或文件工具的受信任用户，或打开生物终端的用户：它们以
  服务器的系统账户运行，能读取同样的文件，包括其他用户的文件夹。
- 侧信道攻击（时序、流量分析），不在范围内。

## TLS

框架**不**自己终止 TLS。运营者在前面放置反向代理
（Caddy / nginx / Traefik）来处理 HTTPS。参见
[反向代理部署](deployment-reverse-proxy.md)。

## 参见

- [Docker 部署](deployment-docker.md)：通过 ``secrets:`` 挂载
  传递 ``[auth]`` 配置
- [systemd 部署](deployment-systemd.md)：通过 ``LoadCredential=``
  命令传递 ``[auth]`` 配置
- [反向代理部署](deployment-reverse-proxy.md)：TLS 终止 +
  CORS 白名单用于托管的静态前端
