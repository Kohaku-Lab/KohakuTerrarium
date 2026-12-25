---
title: 给你的主机加锁
summary: 一步步替你的 KT 主机加上登录：从“局域网谁都能用”到“家人各自登录、只有我能改设置”。
tags:
  - tutorials
  - auth
  - deployment
---

# 给你的主机加锁

**问题：** 你想从别的设备使用 KT，所以用 `kt serve start --host 0.0.0.0` 启动。
现在局域网上任何人都能打开 `http://你的IP:8001`，用你的模型，花你的钱。
没有加 `--host` 的话，只有运行它的那台电脑连得到。

做完之后，主机只有你允许的人能用。级别有四个，一级比一级严，
每一级都是照着贴几行命令。选符合你情况的那一级就好。

**先决条件：** 已经安装 `kt`，能运行 `kt serve start`。

这一页只有命令。想知道每一层挡住什么、为什么这样设计，看
[登录与令牌](../guides/authentication.md)。

---

## 挑选你的级别

| 你想要 | 对应级别 |
|---|---|
| 自己电脑上的桌面应用，什么都不想设置 | **Level 0**（默认，什么都不用做） |
| 只有知道共用密码的人能连进来 | **Level 1**：主机令牌 |
| 朋友可以聊天，只有我能改密钥、装包 | **Level 2**：管理员密码 |
| 家里每个人各自登录，看不到彼此的对话 | **Level 3**：多个用户 |

每一级都包含前一级。够用了就停在那里。

---

## Level 0：桌面应用，默认就够了

**什么都不用做。** 桌面应用只听 `127.0.0.1`，网络上的人连不到。
能登录你这台电脑的人，才能用它。

试试看：

```bash
kt app                    # 开启桌面窗口
# 在局域网的另一台电脑上：
curl http://你的局域网IP:8001/api/auth/capabilities
# → connection refused（桌面应用没有对局域网开放）
```

以后如果要运行 `kt serve start --host 0.0.0.0`，请做 Level 1。

---

## Level 1：主机令牌（5 分钟）

之后每个 API 请求都要带上 `Authorization: Bearer <token>`。
从同一台电脑（`127.0.0.1`）来的默认不用，所以桌面应用不必输入令牌。

### 步骤 1：生成令牌

```bash
kt admin set-host-token
# host_token saved (length 64 chars).
# written to: /home/you/.kohakuterrarium/config.toml
```

这会生成 32 个随机字节，写进 `config.toml` 的 `[auth] host_token`。

### 步骤 2：重启服务器

```bash
kt serve restart
# （还没启动的话，直接 kt serve start --host 0.0.0.0）
```

重启会沿用启动时的地址。当时没有加 `--host` 的话，别的电脑连不进来：先 `kt serve stop`，再
`kt serve start --host 0.0.0.0`。

### 步骤 3：验证

在另一台电脑上：

```bash
curl http://你的局域网IP:8001/api/sessions/active
# → 401 Unauthorized
```

带上正确的令牌：

```bash
TOKEN=$(kt admin show-host-token)
curl -H "Authorization: Bearer $TOKEN" http://你的局域网IP:8001/api/sessions/active
# → 200 OK
```

### 步骤 4：把令牌发给朋友

用安全的方式把 `$TOKEN` 交给他们，例如 Signal 或 1Password 的分享。
拿到的人就能用网页或 `curl` 连进来。网页上把它叫做**服务器令牌**。

### 关掉 loopback 旁路（生产环境在反向代理后面）

前面有 nginx 或 Caddy 时，从互联网来的请求看起来也像是从同一台电脑
来的。请编辑 `~/.kohakuterrarium/config.toml`：

```toml
[auth]
host_token = "..."          # 已经有了
loopback_bypass = false     # 加上这一行
```

重新启动。之后连 `127.0.0.1` 都要令牌。

### 令牌泄露后轮换

```bash
kt admin rotate-host-token   # 生成新的
kt serve restart             # 已经连上的会断开，要用新的令牌
```

---

## Level 2：管理员密码（再加 5 分钟）

有主机令牌的朋友现在能聊天，但也能打开设置，
改掉你的 OpenAI 密钥。所以再加一个密码，改设置时才会用到。

### 步骤 1：生成管理员令牌

```bash
kt admin set-admin-token
# admin_token saved (length 64 chars).
```

重新启动服务器。

### 步骤 2：现在哪些路由被关卡

没有带 `X-Admin-Token: <admin_token>`，这些就不能用：

- `POST /api/settings/keys`：新增或修改供应商的密钥
- `POST /api/settings/profiles`：模型设置
- `POST /api/settings/mcp`：登记 MCP 服务器
- `POST /api/registry/install`：安装包
- `PUT /api/settings/config-files/{name}/content`：直接改配置文件

其他的照常可以用（看、聊天、会话）：

- `/api/auth/capabilities`、`/me`、`/sessions/*`、聊天 WS

### 步骤 3：验证

```bash
HOST=$(kt admin show-host-token)
ADMIN="..."   # ~/.kohakuterrarium/config.toml 里的 admin_token

# 朋友尝试改 key → 401
curl -X POST http://localhost:8001/api/settings/keys \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"provider":"openai","key":"sk-..."}'
# → 401 {"detail": {"error": "admin_required", ...}}

# 你带管理员令牌 → 200
curl -X POST http://localhost:8001/api/settings/keys \
  -H "Authorization: Bearer $HOST" \
  -H "X-Admin-Token: $ADMIN" \
  -H "Content-Type: application/json" \
  -d '{"provider":"openai","key":"sk-..."}'
```

<a id="步骤-4分享主机令牌保留管理员令牌"></a>

### 步骤 4：主机令牌给朋友，管理员令牌自己留着

把 `$HOST` 给朋友，**不要**给 `$ADMIN`。页面问**服务器令牌**时，
粘贴主机令牌就好；他们要保存设置时，页面会问管理员令牌，那只有你有。

---

## Level 3：多用户（再加 10 分钟）

每个人用自己的名称和密码登录，各有各的会话、
标签页和偏好设置。密钥、模型设置、MCP 服务器和
装好的包还是大家共用，由管理员设置一次就好。

**设置** → **账号** → **这个 KT 有好几个人用** 可以在网页上完成步骤 1 和 2，不用重新启动，见
[在网页上启用账号](../guides/authentication.md#在网页上启用账户)。用文件的做法：

### 步骤 1：编辑 config.toml

```toml
[auth]
host_token = "..."              # 已经有了
admin_token = "..."             # 已经有了
multi_user = "required"         # ← 加上
registration = "invite_only"    # ← 加上（或 "admin_only" / "open"）
loopback_bypass = false         # 前面有反向代理时才要
```

重新启动服务器。

<a id="步骤-2创建第一个管理员用户"></a>

### 步骤 2：建立第一个管理员账号

```bash
kt admin users add operator --role admin
# Password: ************
# Confirm password: ************
# user created: id=1 username=operator role=admin kind=-
```

账号存在 `~/.kohakuterrarium/auth.db`（SQLite，密码以 bcrypt 哈希）。

<a id="步骤-3邀请家庭成员"></a>

### 步骤 3：邀请家人

替每个人生成一份邀请：

```bash
kt admin invitations create --role user --expires-in-hours 168
# invitation created (id=1, role=user, kind=trusted):
#   token: 9f3a8b7e2c1d4f5a6b9c8e7d2f1a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a
#   expires_at: 2026-05-29T12:00:00+00:00
```

把每一份邀请用安全的方式交给那个人。每份只能用一次，也可以设置期限。

<a id="步骤-4家庭成员注册"></a>

### 步骤 4：家人注册

把带着邀请的链接给他们：

```
http://你的主机:8001/#invite=9f3a8b...
```

打开后先输入主机令牌（页面上叫**服务器令牌**），再选自己的用户名与密码；以后就用这组名称
与密码登录。你也可以在页面上建立邀请：按左下角设置旁边的**管理**图标，
再选**邀请**，它会直接显示完整的链接。

脚本可以用 `curl` 注册与登录：

```bash
curl -X POST http://你的主机:8001/api/auth/register \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"他们选的密码","invitation_token":"9f3a8b..."}'

curl -X POST http://你的主机:8001/api/auth/login \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"他们选的密码"}' \
  -c alice-cookies.txt
```

这样创建的账号可以执行命令，因此能读到主机上的所有东西。创建邀请时加上 `--limited`，
账号就不能执行命令；参见[账号能做什么](../guides/authentication.md#第-4-层用户账户)。

<a id="步骤-5验证隔离"></a>

### 步骤 5：看看是不是真的分开了

每个人在磁盘上有自己的一块：

```
~/.kohakuterrarium/
├── auth.db
├── api_keys.yaml           # 共用，由管理员管理
├── llm_profiles.yaml       # 共享
├── mcp_servers.yaml        # 共享
└── users/
    ├── 1/                  # operator
    │   ├── ui_prefs.json
    │   └── sessions/
    │       └── *.kohakutr  # operator 的对话
    └── 2/                  # alice
        ├── ui_prefs.json
        └── sessions/
            └── *.kohakutr  # alice 的对话，operator 看不到
```

<a id="把现有会话迁到你的用户命名空间"></a>

### 把原本的会话搬到你的账号

主机原本只有你一个人用，现在想把以前的对话留在新账号里：

```bash
kt admin migrate --from-shared-state --to-user operator --dry-run
# （只列出会搬什么，不动任何文件）

kt admin migrate --from-shared-state --to-user operator
# 把网页的偏好设置、项目与会话
# 移到 users/<operator-id>/
```

请先停止服务器：开着的会话不会被搬走。

---

## 常用操作

<a id="禁用一个用户比如孩子发现了密码"></a>

### 停用一个人（例如孩子发现了密码）

```bash
kt admin users disable alice
#   (dropped 2 active session(s))
# user 'alice' disabled
```

他会马上被登出，之后也登录不了，直到你运行 `kt admin users enable alice`。

<a id="删除用户"></a>

### 删除一个人

```bash
kt admin users delete alice --yes
# user 'alice' deleted (id=2).
# note: per-user dir /home/you/.kohakuterrarium/users/2 kept (rm -rf to discard the user's sessions / prefs).
```

他的文件**不会**一起删掉。不想留的话，自己把那个文件夹删除。

### 提升 / 降级管理员

```bash
kt admin users grant alice    # alice → 管理员
kt admin users demote alice   # alice → 普通用户
```

最后一个管理员不能降级，也不能停用，免得你把自己锁在外面。

<a id="列出主机上的人"></a>

### 看有哪些人

```bash
kt admin users list
# ID    USERNAME                  ROLE      ACTIVE    LAST_LOGIN                        KIND
# ----------------------------------------------------------------------------------------------------
# 1     operator                  admin     yes       2026-05-22T14:32:01+00:00         -
# 2     alice                     user      yes       2026-05-22T13:50:11+00:00         trusted
# 3     bob                       user      no        -                                 limited
```

<a id="重置密码管理员"></a>

### 重设密码（管理员）

```bash
kt admin users reset-password alice
# New password: ************
# Confirm password: ************
#   (dropped 1 active session(s))
# user 'alice' has a new password
```

账号与会话都保留；这个人需要重新登录。

---

<a id="部署专属配方"></a>

## 依部署方式放令牌

四个级别的设置都一样，不同的只是令牌放在哪里。

<a id="docker-compose通过-secrets-文件传递"></a>

### Docker compose：用 secrets 文件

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
      - "127.0.0.1:8001:8001"   # 前面放反向代理处理 TLS
secrets:
  host_token:  { file: ./secrets/host_token }
  admin_token: { file: ./secrets/admin_token }
volumes:
  kt-config:
```

启动之前，先生成一次 secret 文件：

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/host_token
openssl rand -hex 32 > secrets/admin_token
chmod 600 secrets/*
sudo chown -R 1000 secrets     # KT 在容器里用这个用户运行
docker compose up -d
docker compose exec kohakuterrarium kt admin users add operator --role admin
```

KT 必须读得到这些文件，否则令牌就当作没有设置，日志里会说明。

完整的 Compose 示例在 [Docker 部署](../guides/deployment-docker.md)。

### systemd：通过 `LoadCredential=`

先用 `sudo kt service install --host --home-dir /var/lib/kohakuterrarium/host` 装好服务，
做法见 [systemd 部署](../guides/deployment-systemd.md)。下面的命令给它加上令牌。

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

# 安装服务时用 --home-dir 指定的文件夹。
sudo kt admin users add operator --role admin --home-dir /var/lib/kohakuterrarium/host
```

这样用 `LoadCredential=` 传进去，令牌就不会出现在 `/proc/<pid>/environ`。
见 [systemd 部署](../guides/deployment-systemd.md)。

---

## 速查表

<a id="环境变量覆盖最高优先级覆盖-configtoml"></a>

### 环境变量（最优先，会盖过 config.toml）

```bash
export KT_AUTH_HOST_TOKEN="..."           # 或 KT_AUTH_HOST_TOKEN_FILE=/path
export KT_AUTH_ADMIN_TOKEN="..."          # 或 KT_AUTH_ADMIN_TOKEN_FILE=/path
export KT_AUTH_MULTI_USER=required        # off | optional | required
export KT_AUTH_REGISTRATION=invite_only   # open | invite_only | admin_only
export KT_AUTH_LOOPBACK_BYPASS=0          # 0 = 始终要令牌
```

<a id="前端发送的请求格式"></a>

### 前端怎么发出这些令牌

| 发出的样子 | 是什么 |
|---|---|
| `Authorization: Bearer <host_token>` | L1（主机令牌） |
| `Cookie: kt_session=<id>` | L4（登录的人，HTTP） |
| `Authorization: Bearer <api_token>` | L4（个人的 API 令牌，给 CLI 或手机） |
| `X-Admin-Token: <admin_token>` | L3（管理员才能做的事） |
| WS `Sec-WebSocket-Protocol: kt-token.<host_token>` | L1（WebSocket） |
| WS `?kt_ticket=<ticket>` | 每一层都可以：给地址不同的网页开一个 WebSocket（只能用一次，30 秒内） |
| WS `?token=<host_token>`（备用） | L1（WebSocket，会写进日志） |

<a id="探测启用了哪些层无需认证"></a>

### 看主机开了哪些层（不用登录）

```bash
curl http://你的主机:8001/api/auth/capabilities
```

它会说每一层有没有开启，脚本可以用它来判断。

---

## 可能出错的情况

| 现象 | 原因 | 修复 |
|---|---|---|
| 每个调用都是 `401 unauthorized` | 主机令牌不对，或没有带 | 运行 `kt admin show-host-token`，再比对一次 |
| 保存设置时 `401 admin_required` | 开了 Level 2，但没有带 `X-Admin-Token` | 带上管理员令牌 |
| 改了登录设置后，浏览器一直重新连接 | 浏览器存着旧的令牌 | 清掉网站数据，或重新粘贴令牌 |
| `/me` 回 `multi_user_disabled` | 没有开账号，`/me` 就没有意义 | 开启账号，或不要调用 `/me` |
| 注册时 `invitation_invalid` | 邀请已经用过或过期 | 再生成一份 |
| `kt admin set-host-token` 说 “TOML shape ... cannot preserve” | 你的 `config.toml` 最上层直接写了值，或有嵌套的表 | 把那些值移到某个 `[section]` 下面 |
| 没有人是管理员了 | 唯一的管理员被降级 | 在主机的终端运行 `kt admin users grant <name>`，不用连接也能用 |

---

## 接下来

- 网页支持上面每一级：服务器要求时，它会请你登录或输入管理员令牌；
  每台主机的令牌存在主机列表里。脚本可以用 `curl` 加 cookie，
  或用 `Authorization: Bearer` 带上 API 令牌。

整个设计、挡得住什么、挡不住什么，见
[登录与令牌](../guides/authentication.md)。
