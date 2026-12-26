---
title: 給你的主機加鎖
summary: 一步步替你的 KT 主機加上登入：從「區網誰都能用」到「家人各自登入、只有我能改設定」。
tags:
  - tutorials
  - auth
  - deployment
---

# 給你的主機加鎖

**問題：** 你想從別的裝置使用 KT，所以用 `kt serve start --host 0.0.0.0` 啟動。現在區網上任何人都能打開 `http://你的IP:8001`，用你的模型，花你的錢。沒有加 `--host` 的話，只有執行它的那台電腦連得到。

做完之後，主機只有你允許的人能用。級別有四個，一級比一級嚴，每一級都是照著貼幾行指令。選符合你情況的那一級就好。

**先決條件：** 已經安裝 `kt`，能執行 `kt serve start`。

這一頁只有指令。想知道每一層擋住什麼、為什麼這樣設計，看[登入與 token](../guides/authentication.md)。

---

## 挑選你的級別

| 你想要 | 對應級別 |
|---|---|
| 自己電腦上的桌面應用程式，什麼都不想設定 | **Level 0**（預設，什麼都不用做） |
| 只有知道共用密碼的人能連進來 | **Level 1**：主機 token |
| 朋友可以聊天，只有我能改金鑰、裝套件 | **Level 2**：管理員密碼 |
| 家裡每個人各自登入，看不到彼此的對話 | **Level 3**：多個使用者 |

每一級都包含前一級。夠用了就停在那裡。

---

## Level 0：桌面應用程式，預設就夠了

**什麼都不用做。** 桌面應用程式只聽 `127.0.0.1`，網路上的人連不到。能登入你這台電腦的人，才能用它。

試試看：

```bash
kt app                    # 開啟桌面視窗
# 在區網的另一台電腦上：
curl http://你的區網IP:8001/api/auth/capabilities
# → connection refused（桌面應用程式沒有對區網開放）
```

以後如果要執行 `kt serve start --host 0.0.0.0`，請做 Level 1。

---

## Level 1：主機 token（5 分鐘）

之後每個 API 請求都要帶上 `Authorization: Bearer <token>`。從同一台電腦（`127.0.0.1`）來的預設不用，所以桌面應用程式不必輸入 token。

### 步驟 1：產生 token

```bash
kt admin set-host-token
# host_token 已儲存（64 個字元）。
# 寫在 /home/you/.kohakuterrarium/config.toml
```

這會產生 32 個隨機位元組，寫進 `config.toml` 的 `[auth] host_token`。

### 步驟 2：重啟伺服器

```bash
kt serve restart
# （還沒啟動的話，直接 kt serve start --host 0.0.0.0）
```

重啟會沿用啟動時的位址。當時沒有加 `--host` 的話，別的電腦連不進來：先 `kt serve stop`，再 `kt serve start --host 0.0.0.0`。

### 步驟 3：驗證

在另一台電腦上：

```bash
curl http://你的區網IP:8001/api/sessions/active
# → 401 Unauthorized
```

帶上正確的 token：

```bash
TOKEN=$(kt admin show-host-token)
curl -H "Authorization: Bearer $TOKEN" http://你的區網IP:8001/api/sessions/active
# → 200 OK
```

### 步驟 4：把 token 發給朋友

用安全的方式把 `$TOKEN` 交給他們，例如 Signal 或 1Password 的分享。拿到的人就能用網頁或 `curl` 連進來。網頁上把它叫做**伺服器 token**。

### 關掉 loopback 旁路（生產環境在反向代理後面）

前面有 nginx 或 Caddy 時，從網際網路來的請求看起來也像是從同一台電腦來的。請編輯 `~/.kohakuterrarium/config.toml`：

```toml
[auth]
host_token = "..."          # 已經有了
loopback_bypass = false     # 加上這一行
```

重新啟動。之後連 `127.0.0.1` 都要 token。

### token 洩漏後輪換

```bash
kt admin rotate-host-token   # 產生新的
kt serve restart             # 已經連上的會斷線，要用新的 token
```

---

## Level 2：管理員密碼（再加 5 分鐘）

有主機 token 的朋友現在能聊天，但也能打開設定，改掉你的 OpenAI 金鑰。所以再加一個密碼，改設定時才會用到。

### 步驟 1：產生管理員 token

```bash
kt admin set-admin-token
# admin_token 已儲存（64 個字元）。
# 寫在 /home/you/.kohakuterrarium/config.toml
```

重新啟動伺服器。

### 步驟 2：現在哪些 route 會被擋

沒有帶 `X-Admin-Token: <admin_token>`，這些就不能用：

- `POST /api/settings/keys`：新增或修改供應商的金鑰
- `POST /api/settings/profiles`：模型設定
- `POST /api/settings/mcp`：登記 MCP 伺服器
- `POST /api/registry/install`：安裝套件
- `PUT /api/settings/config-files/{name}/content`：直接改設定檔

其他的照常可以用（看、聊天、對話）：

- `/api/auth/capabilities`、`/me`、`/sessions/*`、聊天 WS

### 步驟 3：驗證

```bash
HOST=$(kt admin show-host-token)
ADMIN="..."   # ~/.kohakuterrarium/config.toml 裡的 admin_token

# 朋友嘗試改 key → 401
curl -X POST http://localhost:8001/api/settings/keys \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"provider":"openai","key":"sk-..."}'
# → 401 {"detail": {"error": "admin_required", ...}}

# 你帶管理員 token → 200
curl -X POST http://localhost:8001/api/settings/keys \
  -H "Authorization: Bearer $HOST" \
  -H "X-Admin-Token: $ADMIN" \
  -H "Content-Type: application/json" \
  -d '{"provider":"openai","key":"sk-..."}'
```

<a id="步驟-4分享主機權杖保留管理員權杖"></a>

### 步驟 4：主機 token 給朋友，管理員 token 自己留著

把 `$HOST` 給朋友，**不要**給 `$ADMIN`。頁面問**伺服器 token**時，貼上主機 token 就好；他們要儲存設定時，頁面會問管理員 token，那只有你有。

---

## Level 3：多使用者（再加 10 分鐘）

每個人用自己的名稱和密碼登入，各有各的對話、分頁和偏好設定。金鑰、模型設定、MCP 伺服器和裝好的套件還是大家共用，由管理員設定一次就好。

**設定** → **帳號** → **這個 KT 有好幾個人用** 可以在網頁上完成步驟 1 和 2，不用重新啟動，見[在網頁上啟用帳號](../guides/authentication.md#在網頁啟用帳號功能)。用檔案的做法：

### 步驟 1：編輯 config.toml

```toml
[auth]
host_token = "..."              # 已經有了
admin_token = "..."             # 已經有了
multi_user = "required"         # ← 加上
registration = "invite_only"    # ← 加上（或 "admin_only" / "open"）
loopback_bypass = false         # 前面有反向代理時才要
```

重新啟動伺服器。

<a id="步驟-2建立第一個管理員使用者"></a>

### 步驟 2：建立第一個管理員帳號

```bash
kt admin users add operator --role admin
# 密碼：************
# 再輸入一次密碼：************
# 已建立帳號 operator（id 1，角色 admin，類型 -）。
```

帳號存在 `~/.kohakuterrarium/auth.db`（SQLite，密碼以 bcrypt 雜湊）。

<a id="步驟-3邀請家庭成員"></a>

### 步驟 3：邀請家人

替每個人產生一份邀請：

```bash
kt admin invitations create --role user --expires-in-hours 168
# 已建立邀請 1（角色 user，類型 trusted）。
#   token:  9f3a8b7e2c1d4f5a6b9c8e7d2f1a4b5c6d7e8f9a0b1c2d3e4f5a6b7c8d9e0f1a
#   有效到: 2026-05-29 12:00
#   把 token 給對方：可以用來註冊一個帳號。
```

把每一份邀請用安全的方式交給那個人。每份只能用一次，也可以設定期限。

<a id="步驟-4家庭成員註冊"></a>

### 步驟 4：家人註冊

把帶著邀請的連結給他們：

```
http://你的主機:8001/#invite=9f3a8b...
```

打開後先輸入主機 token（頁面上叫**伺服器 token**），再選自己的使用者名稱與密碼；以後就用這組名稱與密碼登入。你也可以在頁面上建立邀請：按左下角設定旁邊的**管理**圖示，再選**邀請**，它會直接顯示完整的連結。

腳本可以用 `curl` 註冊與登入:

```bash
curl -X POST http://你的主機:8001/api/auth/register \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"他們選的密碼","invitation_token":"9f3a8b..."}'

curl -X POST http://你的主機:8001/api/auth/login \
  -H "Authorization: Bearer $HOST" \
  -H "Content-Type: application/json" \
  -d '{"username":"alice","password":"他們選的密碼"}' \
  -c alice-cookies.txt
```

這樣建立的帳號可以執行指令，因此能讀到主機上的所有東西。建立邀請時加上 `--limited`，帳號就不能執行指令；參見[帳號能做什麼](../guides/authentication.md#第-4-層使用者帳號)。

<a id="步驟-5驗證隔離"></a>

### 步驟 5：看看是不是真的分開了

每個人在磁碟上有自己的一塊：

```
~/.kohakuterrarium/
├── auth.db
├── api_keys.yaml           # 共用，由管理員管理
├── llm_profiles.yaml       # 共用
├── mcp_servers.yaml        # 共用
└── users/
    ├── 1/                  # operator
    │   ├── ui_prefs.json
    │   ├── ui_prefs_devices.json
    │   └── sessions/
    │       └── *.kohakutr  # operator 的對話
    └── 2/                  # alice
        ├── ui_prefs.json
        ├── ui_prefs_devices.json
        └── sessions/
            └── *.kohakutr  # alice 的對話，operator 看不到
```

<a id="把現有工作階段遷到你的使用者命名空間"></a>

### 把原本的對話搬到你的帳號

主機原本只有你一個人用，現在想把以前的對話留在新帳號裡：

```bash
kt admin migrate --from-shared-state --to-user operator --dry-run
# （只列出會搬什麼，不動任何檔案）

kt admin migrate --from-shared-state --to-user operator
# 把網頁的偏好設定、專案和對話
# 移到 users/<operator-id>/
```

請先停止伺服器：開著的對話不會被搬走。

---

## 常用操作

<a id="停用一個使用者比如孩子發現了密碼"></a>

### 停用一個人（例如孩子發現了密碼）

```bash
kt admin users disable alice
# 已在 2 台裝置上登出。
# alice 不能再登入了。
```

他會馬上被登出，之後也登入不了，直到你執行 `kt admin users enable alice`。

<a id="刪除使用者"></a>

### 刪除一個人

```bash
kt admin users delete alice --yes
# 已刪除帳號 alice。
# 它的紀錄和設定還在 /home/you/.kohakuterrarium/users/2。沒有人要的話，可以刪掉這個資料夾。
```

他的檔案**不會**一起刪掉。不想留的話，自己把那個資料夾刪除。

### 提升 / 降級管理員

```bash
kt admin users grant alice    # alice → 管理員
kt admin users demote alice   # alice → 普通使用者
```

最後一個管理員不能降級，也不能停用，免得你把自己鎖在外面。

<a id="列出主機上的人"></a>

### 看有哪些人

```bash
kt admin users list
# id  名稱      角色   能登入  上次登入          種類
# --  --------  -----  ------  ----------------  -------
# 1   operator  admin  是      2026-05-22 14:32  -
# 2   alice     user   是      2026-05-22 13:50  trusted
# 3   bob       user   否      -                 limited
```

### 重設密碼（管理員）

```bash
kt admin users reset-password alice
# 新密碼：************
# 再輸入一次密碼：************
# 已在一台裝置上登出。
# alice 的密碼已更新。
```

帳號與對話都保留；這個人需要重新登入。

---

<a id="部署專屬配方"></a>

## 依部署方式放 token

四個級別的設定都一樣，不同的只是 token 放在哪裡。

<a id="docker-compose透過-secrets-檔案傳遞"></a>

### Docker compose：用 secrets 檔案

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
      - "127.0.0.1:8001:8001"   # 前面放反向代理處理 TLS
secrets:
  host_token:  { file: ./secrets/host_token }
  admin_token: { file: ./secrets/admin_token }
volumes:
  kt-config:
```

啟動之前，先產生一次 secret 檔案：

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/host_token
openssl rand -hex 32 > secrets/admin_token
chmod 600 secrets/*
sudo chown -R 1000 secrets     # KT 在容器裡用這個使用者執行
docker compose up -d
docker compose exec kohakuterrarium kt admin users add operator --role admin
```

KT 必須讀得到這些檔案，否則 token 就當作沒有設定，log 裡會說明。

完整的 Compose 範例在 [Docker 部署](../guides/deployment-docker.md)。

### systemd：透過 `LoadCredential=`

先用 `sudo kt service install --host --home-dir /var/lib/kohakuterrarium/host` 裝好服務，做法見 [systemd 部署](../guides/deployment-systemd.md)。下面的指令替它加上 token。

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

# 安裝服務時用 --home-dir 指定的資料夾。
sudo kt admin users add operator --role admin --home-dir /var/lib/kohakuterrarium/host
```

這樣用 `LoadCredential=` 傳進去，token 就不會出現在 `/proc/<pid>/environ`。見 [systemd 部署](../guides/deployment-systemd.md)。

---

## 速查表

<a id="環境變數覆寫最高優先級覆寫-configtoml"></a>

### 環境變數（最優先，會蓋過 config.toml）

```bash
export KT_AUTH_HOST_TOKEN="..."           # 或 KT_AUTH_HOST_TOKEN_FILE=/path
export KT_AUTH_ADMIN_TOKEN="..."          # 或 KT_AUTH_ADMIN_TOKEN_FILE=/path
export KT_AUTH_MULTI_USER=required        # off | optional | required
export KT_AUTH_REGISTRATION=invite_only   # open | invite_only | admin_only
export KT_AUTH_LOOPBACK_BYPASS=0          # 0 = 一律要 token
```

<a id="前端傳送的請求格式"></a>

### 前端怎麼送出這些 token

| 送出的樣子 | 是什麼 |
|---|---|
| `Authorization: Bearer <host_token>` | L2（主機 token） |
| `Cookie: kt_session=<id>` | L4（登入的人，HTTP） |
| `Authorization: Bearer <api_token>` | L4（個人的 API token，給 CLI 或手機） |
| `X-Admin-Token: <admin_token>` | L3（管理員才能做的事） |
| WS `Sec-WebSocket-Protocol: kt-token.<host_token>` | L2（WebSocket） |
| WS `?kt_ticket=<ticket>` | 每一層都可以：給位址不同的網頁開一個 WebSocket（只能用一次，30 秒內） |
| WS `?token=<host_token>`（備用） | L2（WebSocket，會寫進 log） |

<a id="探測啟用了哪些層無需認證"></a>

### 看主機開了哪些層（不用登入）

```bash
curl http://你的主機:8001/api/auth/capabilities
```

它會說每一層有沒有開啟，腳本可以用它來判斷。

---

## 可能出錯的情況

| 現象 | 原因 | 修復 |
|---|---|---|
| 每個呼叫都是 `401 unauthorized` | 主機 token 不對，或沒有帶 | 執行 `kt admin show-host-token`，再比對一次 |
| 儲存設定時 `401 admin_required` | 開了 Level 2，但沒有帶 `X-Admin-Token` | 帶上管理員 token |
| 改了登入設定後，瀏覽器一直重新連線 | 瀏覽器存著舊的 token | 清掉網站資料，或重新貼上 token |
| `/me` 回 `multi_user_disabled` | 沒有開帳號，`/me` 就沒有意義 | 開啟帳號，或不要呼叫 `/me` |
| 註冊時 `invitation_invalid` | 邀請已經用過或過期 | 再產生一份 |
| `kt admin set-host-token` 說 “TOML shape ... cannot preserve” | 你的 `config.toml` 最上層直接寫了值，或有巢狀的表 | 把那些值移到某個 `[section]` 底下 |
| 沒有人是管理員了 | 唯一的管理員被降級 | 在主機的終端機執行 `kt admin users grant <name>`，不用連線也能用 |

---

## 接下來

- 網頁支援上面每一級：伺服器要求時，它會請你登入或輸入管理員 token；每台主機的 token 存在主機清單裡。腳本可以用 `curl` 加 cookie，或用 `Authorization: Bearer` 帶上 API token。

整個設計、擋得住什麼、擋不住什麼，見[登入與 token](../guides/authentication.md)。
