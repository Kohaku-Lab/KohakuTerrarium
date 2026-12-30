---
title: 给你的主机加锁
summary: 一步步给你的 KT 主机加上登录：从“局域网里谁都能用”到“家人各自登录，只有我能改设置”。
tags:
  - tutorials
  - auth
  - deployment
---

# 给你的主机加锁

**问题：** 你想在别的设备上用 KT，于是用 `kt serve start --host 0.0.0.0` 启动了它。结果局域网里谁都能打开 `http://你的IP:8001`，用你的模型，花你的钱。不加 `--host` 的话，只有跑着它的那台电脑能访问。

**做完之后：** 只有你允许的人能用这台主机。一共四个级别，一级比一级严，每一级都只要复制几条命令。挑适合你的那一级就行。

**前提：** 装好了 `kt`，并且已经能运行 `kt serve start`。

如果只想查参考文档（四层模型、威胁模型、密码学），看[登录与 Token](../guides/authentication.md)。这篇教程不讲原理，只给命令。

---

## 选一个级别

| 你想要 | 级别 |
|---|---|
| 在自己电脑上用桌面应用，不做任何设置，也不被打扰 | **Level 0**（默认，什么都不用做） |
| 只有知道共用密码的人能连进来 | **Level 1**：主机 Token |
| 朋友能聊天、能用主机；只有我能改模型密钥、装包 | **Level 2**：管理员密码 |
| 家里每个人有自己的登录账号，对话互相隔开 | **Level 3**：多用户 |

每一级都建立在前一级之上。够用了就停在那一级。

---

## Level 0：桌面应用，默认就够了

**什么都不用做。** 桌面应用只监听 `127.0.0.1`，网络上的任何东西都连不到它。信任边界就是你的操作系统账号。

试一下：

```bash
kt app                    # opens the desktop window
# from another machine on your LAN:
curl http://YOUR_LAN_IP:8001/api/auth/capabilities
# → connection refused (the desktop never bound to LAN)
```

以后只要开始用 `kt serve start --host 0.0.0.0`，就直接做 Level 1。

---

## Level 1：主机 Token（5 分钟）

这一级开始，主机要求每个 API 请求都带上 `Authorization: Bearer <token>`。本机回环地址（`127.0.0.1`）默认仍然放行，所以桌面应用不用输 Token 也照常能用。

### 第 1 步：生成 Token

```bash
kt admin set-host-token
# host_token is saved (64 characters).
# Written to /home/you/.kohakuterrarium/config.toml
```

这条命令生成 32 个随机字节，写进 `config.toml` 的 `[auth] host_token`。

### 第 2 步：重启服务器

```bash
kt serve restart
# (or just kt serve start --host 0.0.0.0 if not running yet)
```

重启会沿用服务器启动时的地址。如果当时没加 `--host`，别的电脑访问不到它：先 `kt serve stop`，再 `kt serve start --host 0.0.0.0`。

### 第 3 步：验证

在另一台机器上：

```bash
curl http://YOUR_LAN_IP:8001/api/sessions/active
# → 401 Unauthorized
```

带上正确的 Token：

```bash
TOKEN=$(kt admin show-host-token)
curl -H "Authorization: Bearer $TOKEN" http://YOUR_LAN_IP:8001/api/sessions/active
# → 200 OK
```

### 第 4 步：把 Token 发给朋友

用安全的渠道把 `$TOKEN` 发给对方（比如 Signal 消息或 1Password 分享）。拿到 Token 的人就能用网页端或 `curl` 连进来，网页端要的是**服务器 Token**。

### 关掉回环地址放行（生产环境，前面有反向代理）

如果前面挂着 nginx / Caddy，那些看起来来自“回环地址”的流量其实是从互联网转进来的。编辑 `~/.kohakuterrarium/config.toml`：

```toml
[auth]
host_token = "..."          # already there
loopback_bypass = false     # add this
```

重启。之后连 `127.0.0.1` 也要带 Token。

### Token 泄露了就换一个

```bash
kt admin rotate-host-token   # generates a new one
kt serve restart             # existing clients drop, need the new token
```

---

## Level 2：管理员密码（再花 5 分钟）

拿着主机 Token 的朋友现在能聊天了，但也能打开设置，改掉你的 OpenAI 密钥。所以再加一个密码，只有改设置时才会要它。

### 第 1 步：生成管理员 Token

```bash
kt admin set-admin-token
# admin_token is saved (64 characters).
# Written to /home/you/.kohakuterrarium/config.toml
```

重启服务器。

### 第 2 步：现在哪些操作受限

下面这些路由，不带 `X-Admin-Token: <admin_token>` 就会被拒绝：

- `POST /api/settings/keys`：添加或修改模型的 API 密钥
- `POST /api/settings/profiles`：模型配置
- `POST /api/settings/mcp`：登记 MCP 服务器
- `POST /api/registry/install`：安装包
- `PUT /api/settings/config-files/{name}/content`：直接编辑配置文件

下面这些不带它也照常能用（只读、聊天、对话都不受影响）：

- `/api/auth/capabilities`、`/me`、`/sessions/*` 下的一切，以及聊天的 WS

### 第 3 步：验证

```bash
HOST=$(kt admin show-host-token)
ADMIN="..."   # admin_token in ~/.kohakuterrarium/config.toml

# Friend trying to set a key → 401
curl -X POST http://localhost:8001/api/settings/keys \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"provider":"openai","key":"sk-..."}'
# → 401 {"detail": {"error": "admin_required", ...}}

# You with the admin token → 200
curl -X POST http://localhost:8001/api/settings/keys \
  -H "Authorization: Bearer $HOST" \
  -H "X-Admin-Token: $ADMIN" \
  -H "Content-Type: application/json" \
  -d '{"provider":"openai","key":"sk-..."}'
```

<a id="步骤-4分享主机令牌保留管理员令牌"></a>

### 第 4 步：主机 Token 给朋友，管理员 Token 自己留着

把 `$HOST` 给朋友，别把 `$ADMIN` 给他们。网页端要**服务器 Token** 时，他们粘贴主机 Token；保存设置时网页会要管理员 Token，而这个只有你有。

---

## Level 3：多用户（再花 10 分钟）

现在每个人用自己的用户名和密码登录。对话、标签页和界面偏好都归到各自的账号下。共享资源（模型密钥、模型配置、MCP 服务器、装好的扩展包）仍然大家共用，由管理员统一管一份。

**设置** → **账号** → **多人共用这个 KT** 可以在网页上完成第 1、2 步，而且不用重启，见[在网页上启用账号](../guides/authentication.md#在网页上启用账号)。改文件的做法如下。

### 第 1 步：编辑 config.toml

```toml
[auth]
host_token = "..."              # already set
admin_token = "..."             # already set
multi_user = "required"         # ← new
registration = "invite_only"    # ← new (or "admin_only" / "open")
loopback_bypass = false         # turn off if behind a proxy
```

重启服务器。

<a id="步骤-2创建第一个管理员用户"></a>

### 第 2 步：创建第一个管理员账号

```bash
kt admin users add operator --role admin
# Password: ************
# The same password again: ************
# The account operator is there (id 1, role admin, kind -).
```

账号写在 `~/.kohakuterrarium/auth.db` 里（sqlite，密码做 bcrypt 哈希）。

<a id="步骤-3邀请家庭成员"></a>

### 第 3 步：邀请家人

给每个人生成一个邀请 Token：

```bash
kt admin invitations create --role user --expires-in-hours 168
# Invitation 1 is there (role user, kind trusted).
#   token:       9f3a8b7e2c1d4f5a6b9c8e7d2f1a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a
#   valid until: 2026-05-29 12:00
# Give the token to the person: it is good for making one account.
```

用安全的渠道把各自的 Token 发给对方。每个 Token 只能用一次，还可以设有效期。

<a id="步骤-4家庭成员注册"></a>

### 第 4 步：家人注册

给每个人发一个带 Token 的链接：

```
http://YOUR_HOST:8001/#invite=9f3a8b...
```

打开后是注册页面，在这里起用户名、设密码。页面会先要主机 Token（那里叫**服务器 Token**）。之后他们就用这组用户名和密码在这里登录。你也可以直接在网页上创建邀请：点左下角设置旁边的**管理**图标，再点**邀请**，页面会显示拼好的链接。

脚本则用 `curl` 注册和登录：

```bash
curl -X POST http://YOUR_HOST:8001/api/auth/register \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"their-chosen-password","invitation_token":"9f3a8b..."}'

curl -X POST http://YOUR_HOST:8001/api/auth/login \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"their-chosen-password"}' \
  -c alice-cookies.txt
```

这样创建的账号可以执行命令，而通过命令能读到主机上的一切。创建邀请时加上 `--limited`，得到的就是不能执行命令的账号；见[账号能做什么](../guides/authentication.md#第-4-层用户账号)。

<a id="步骤-5验证隔离"></a>

### 第 5 步：确认确实隔开了

每个用户在磁盘上有自己的一块：

```
~/.kohakuterrarium/
├── auth.db
├── api_keys.yaml           # shared; admin sees + manages
├── llm_profiles.yaml       # shared
├── mcp_servers.yaml        # shared
└── users/
    ├── 1/                  # operator
    │   ├── ui_prefs.json
    │   ├── ui_prefs_devices.json
    │   └── sessions/
    │       └── *.kohakutr  # operator's chats
    └── 2/                  # alice
        ├── ui_prefs.json
        ├── ui_prefs_devices.json
        └── sessions/
            └── *.kohakutr  # alice's chats; operator can't see them
```

<a id="把现有会话迁到你的用户命名空间"></a>

### 把原有的对话迁到你的账号下

如果你之前一直一个人用这台主机，想把已有的对话归到新账号下：

```bash
kt admin migrate --from-shared-state --to-user operator --dry-run
# (shows what would move; safe, no changes)

kt admin migrate --from-shared-state --to-user operator
# moves the preferences of the page, the projects and the sessions
# into users/<operator-id>/
```

先停掉服务器：正开着的对话不会被搬走。

---

## 常用操作

<a id="禁用一个用户比如孩子发现了密码"></a>

### 停用某个用户（比如被家里孩子知道了密码）

```bash
kt admin users disable alice
# Signed out on 2 devices.
# alice cannot sign in any more.
```

这个用户的登录状态立刻失效，之后也登不上，直到你运行 `kt admin users enable alice` 重新启用。

<a id="删除用户"></a>

### 删除用户

```bash
kt admin users delete alice --yes
# The account alice is deleted.
# Its sessions and settings are still in /home/you/.kohakuterrarium/users/2. Delete that folder if nobody needs them.
```

磁盘上的目录是**故意**不删的。想把数据清掉，自己 `rm -rf`。

### 升为 / 降为管理员

```bash
kt admin users grant alice    # alice → admin
kt admin users demote alice   # alice → user
```

CLI 不允许降级或停用最后一个可用的管理员，免得你把自己锁在外面。

<a id="列出主机上的人"></a>

### 看主机上有哪些人

```bash
kt admin users list
# id  name      role   can sign in  last login        kind
# --  --------  -----  -----------  ----------------  -------
# 1   operator  admin  yes          2026-05-22 14:32  -
# 2   alice     user   yes          2026-05-22 13:50  trusted
# 3   bob       user   no           -                 limited
```

<a id="重置密码管理员"></a>

### 重置密码（管理员操作）

```bash
kt admin users reset-password alice
# New password: ************
# The same password again: ************
# Signed out on one device.
# alice has a new password.
```

账号和对话都保留，但这个人得重新登录。

---

<a id="部署专属配方"></a>

## 按部署方式来

上面四个级别在哪里都是同一套设置，不同的只是 Token 怎么放进去。

<a id="docker-compose通过-secrets-文件传递"></a>

### Docker compose：用文件传 secrets

```yaml
services:
  kohakuterrarium:
    image: ghcr.io/kohaku-lab/kohakuterrarium:latest
    environment:
      KT_AUTH_HOST_TOKEN_FILE: /run/secrets/host_token
      KT_AUTH_ADMIN_TOKEN_FILE: /run/secrets/admin_token
      KT_AUTH_MULTI_USER: "required"
      KT_AUTH_REGISTRATION: "invite_only"
      KT_AUTH_LOOPBACK_BYPASS: "0"
    secrets:
      - host_token
      - admin_token
    volumes:
      - kt-config:/home/kt/.kohakuterrarium
    ports:
      - "127.0.0.1:8001:8001"   # reverse proxy in front for TLS
secrets:
  host_token:  { file: ./secrets/host_token }
  admin_token: { file: ./secrets/admin_token }
volumes:
  kt-config:
```

secret 文件只需要生成一次：

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/host_token
openssl rand -hex 32 > secrets/admin_token
chmod 600 secrets/*
sudo chown -R 1000 secrets     # KT runs as this user in the container
docker compose up -d
docker compose exec kohakuterrarium kt admin users add operator --role admin
```

KT 得能读到这些文件，否则就当没设置 Token，日志里会写明。

完整的 Compose 示例见 [用 Docker 部署](../guides/deployment-docker.md)。

### systemd：用 `LoadCredential=` 传 secrets

下面是在 `sudo kt service install --host --home-dir /var/lib/kohakuterrarium/host` 装好的服务上追加配置；装服务这第一步见 [用 systemd 部署](../guides/deployment-systemd.md)。

```bash
sudo mkdir -p /etc/systemd/system/kohakuterrarium-host.service.d
sudo curl -fsSL -o /etc/systemd/system/kohakuterrarium-host.service.d/auth.conf \
    https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/packaging/systemd/auth-secrets.example.conf

sudo mkdir -p /etc/kohakuterrarium/credentials
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/host_token
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/admin_token

sudo systemctl daemon-reload
sudo systemctl restart kohakuterrarium-host

# The folder that --home-dir named when the service was installed.
sudo kt admin users add operator --role admin --home-dir /var/lib/kohakuterrarium/host
```

这个 drop-in 用的是 `LoadCredential=`，所以 secrets 不会出现在 `/proc/<pid>/environ` 里。见 [用 systemd 部署](../guides/deployment-systemd.md)。

---

## 速查表

<a id="环境变量覆盖最高优先级覆盖-configtoml"></a>

### 环境变量覆盖（优先级最高，盖过 config.toml）

```bash
export KT_AUTH_HOST_TOKEN="..."           # or KT_AUTH_HOST_TOKEN_FILE=/path
export KT_AUTH_ADMIN_TOKEN="..."          # or KT_AUTH_ADMIN_TOKEN_FILE=/path
export KT_AUTH_MULTI_USER=required        # off | optional | required
export KT_AUTH_REGISTRATION=invite_only   # open | invite_only | admin_only
export KT_AUTH_LOOPBACK_BYPASS=0          # 0 = always require token
```

<a id="前端发送的请求格式"></a>

### 前端发什么

| 传输形式 | 带的是什么 |
|---|---|
| `Authorization: Bearer <host_token>` | L2（主机 Token） |
| `Cookie: kt_session=<id>` | L4（用户登录状态，HTTP 路由） |
| `Authorization: Bearer <api_token>` | L4（用户的 API Token，给 CLI / 手机用） |
| `X-Admin-Token: <admin_token>` | L3（管理员操作） |
| WS `Sec-WebSocket-Protocol: kt-token.<host_token>` | WebSocket 上的 L2 |
| WS `?kt_ticket=<ticket>` | 所有层级，用于别的地址上的网页开一个 socket（一次性，30 秒） |
| WS `?token=<host_token>`（备用方式） | WebSocket 上的 L2（日志里看得到） |

<a id="探测启用了哪些层无需认证"></a>

### 查主机开了哪些层（不需要认证）

```bash
curl http://YOUR_HOST:8001/api/auth/capabilities
```

返回每一层是否启用。shell 脚本和前端的连接状态机都用得上。

---

## 可能出什么问题

| 现象 | 原因 | 解决 |
|---|---|---|
| 每个请求都返回 `401 unauthorized` | 主机 Token 不对，或没带 | 重新运行 `kt admin show-host-token`，仔细核对请求头 |
| 保存设置时报 `401 admin_required` | 开了 L3，但请求没带 `X-Admin-Token` | 加上管理员 Token 请求头 |
| 改了认证设置后，浏览器没完没了地重连 | localStorage 里的 Token 和新配置对不上 | 清掉浏览器存储，或重新粘贴 Token |
| 访问 `/me` 返回 `multi_user_disabled` | L4 没开，`/me` 没有意义 | 要么启用 L4，要么别再调 `/me` |
| 注册时报 `invitation_invalid` | 邀请 Token 已经用过或过期 | 重新生成一个邀请 |
| `kt admin set-host-token` 失败，报 “TOML shape ... cannot preserve” | `config.toml` 里有顶层标量或嵌套表 | 把散在顶层的键挪到某个 `[section]` 下面 |
| 自己丢了管理员权限 | 唯一的管理员被降级了 | 在任意 shell 里运行 `kt admin users grant <name>`，离线也能用 |

---

## 接下来

- 上面这些层级网页端全都支持：服务器要求时，它会让你登录或输入管理员 Token，主机列表会记住每台主机的 Token。脚本用 `curl` 加 cookie，或者用 `Authorization: Bearer` 带 API Token。

想看架构、威胁模型和这么设计的原因，读[登录与 Token](../guides/authentication.md)。
