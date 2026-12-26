---
title: 用 Docker 部署
summary: 用 Docker compose 跑 KohakuTerrarium 的三種方式：一個 container 全包、主機加同一台電腦上的 worker，以及主機和 worker 分開放。
tags:
  - guides
  - deployment
  - docker
---

# Docker 部署

KohakuTerrarium 在 GHCR 上有三個官方 image：

| image | 用途 | 連接埠 |
|---|---|---|
| `ghcr.io/kohaku-lab/kohakuterrarium` | **AIO**：主機和一個 worker 都在同一個 container 裡 | `8001`（網頁）、`8100`（給 worker 連） |
| `ghcr.io/kohaku-lab/kohakuterrarium-host` | 只有主機（網頁和 API） | `8001`、`8100` |
| `ghcr.io/kohaku-lab/kohakuterrarium-client` | 只有 worker，由它連到主機 | 不開放連接埠 |

三個在發佈時都用 cosign 簽章。要確認拿到的是真的：

```bash
cosign verify ghcr.io/kohaku-lab/kohakuterrarium:latest \
  --certificate-identity-regexp 'https://github.com/Kohaku-Lab/KohakuTerrarium/.github/workflows/release.yml@.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

下面用到的 compose 檔都在原始碼的 `examples/deployment/`。挑最接近你情況的一份改就好。

<a id="模式-1aio單容器"></a>

## 方式 1：AIO（一個 container）

最小的部署：一個 container，主機和一個 worker 在裡面，資料全存在同一個 volume。

```yaml
# examples/deployment/compose-all.yml
services:
  kt:
    image: ghcr.io/kohaku-lab/kohakuterrarium:${KT_VERSION:-latest}
    ports:
      - "127.0.0.1:8001:8001"   # Studio web UI + API
      - "8100:8100"   # 選填，要讓其他電腦的 worker 連進來才需要
    environment:
      # 沒有設定時會自動產生一個，並寫進 log
      KT_HOST_TOKEN: "${KT_HOST_TOKEN:-}"
    volumes:
      - kt-data:/home/kt/.kohakuterrarium

volumes:
  kt-data: {}
```

啟動：

```bash
docker compose -f examples/deployment/compose-all.yml up -d
docker compose -f examples/deployment/compose-all.yml logs -f kt
```

啟動後 log 開頭就寫 token：

```
[aio] Lab token: 8a3f7c…
[aio] Token also written to: /home/kt/.kohakuterrarium/host-token
[aio] To add external workers, run kohaku/client with:
[aio]   KT_HOST_URL=ws://<this-host>:8100 KT_HOST_TOKEN=8a3f7c…
```

打開 `http://localhost:8001`，會看到一台已經連上的 worker，叫 `local-1`。

網頁只有這台電腦打得開。把 `"127.0.0.1:8001:8001"` 寫成 `"8001:8001"`，這台電腦接到的每個網路就都連得進來；請先設[登入](authentication.md)。

<a id="何時使用-aio"></a>

### 什麼時候用 AIO

- 在一台電腦上開發或試用，不想規劃好幾台。
- 想把整套包成一個 container 交給別人。
- 展示：一行 `docker run` 就好。

<a id="局限"></a>

### 限制

- 用不到其他電腦的 CPU 和記憶體。
- container 裡的 worker 和主機共用檔案和登入，沒有隔開。

<a id="模式-2host--n-個同機-worker"></a>

## 方式 2：主機加上同一台電腦的幾個 worker

想讓每個 worker 各自獨立（自己的模型登入、自己的資源），但不需要好幾台電腦時用這種。token 放在 Docker secret，`docker inspect` 看不到。

```yaml
# examples/deployment/compose-host-clients.yml（節錄）
services:
  host:
    image: ghcr.io/kohaku-lab/kohakuterrarium-host:${KT_VERSION:-latest}
    ports: ["127.0.0.1:8001:8001"]
    secrets: [kt_host_token]
    environment:
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
    volumes:
      - kt-host-data:/home/kt/.kohakuterrarium
    healthcheck:
      test: ["CMD", "wget", "-q", "-O-", "http://127.0.0.1:8001/readyz"]
      interval: 10s
      timeout: 3s
      retries: 5

  worker-a:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    depends_on:
      host: { condition: service_healthy }
    secrets: [kt_host_token]
    environment:
      KT_HOST_URL: ws://host:8100
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
      KT_CLIENT_NAME: worker-a
    volumes:
      - kt-worker-a-data:/home/kt/.kohakuterrarium

  worker-b:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    depends_on:
      host: { condition: service_healthy }
    secrets: [kt_host_token]
    environment:
      KT_HOST_URL: ws://host:8100
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
      KT_CLIENT_NAME: worker-b
    volumes:
      - kt-worker-b-data:/home/kt/.kohakuterrarium

secrets:
  kt_host_token:
    file: ./secrets/kt_host_token
```

產生 token 後啟動：

```bash
cd examples/deployment
mkdir -p secrets
openssl rand -hex 24 > secrets/kt_host_token
chmod 600 secrets/kt_host_token
docker compose -f compose-host-clients.yml up -d
```

`secrets` 資料夾放在 compose 檔旁邊。KT 在 container 裡用 id 1000 的使用者跑，它要讀得到這些檔案。你用別的使用者（例如伺服器上的 root）的話，跑 `sudo chown -R 1000 secrets`。

<a id="為何兩個-worker-找得到-host"></a>

### worker 怎麼找到主機

兩個 worker 的 `KT_HOST_URL` 都寫**服務名稱** `host`，Docker 在 compose 網路裡找得到它。所以 worker 連的埠不用對外開，對外只有網頁的 `8001`。

<a id="擴充"></a>

### 再加幾個 worker

照樣加 `worker-c`、`worker-d`，各有自己的 `KT_CLIENT_NAME` 和 volume。每個 worker 有自己的 `~/.kohakuterrarium/`，模型設定和金鑰可以各不相同。

<a id="模式-3分散式host-在邊緣-vpsworker-在家中機器"></a>

## 方式 3：主機在雲端，worker 在家裡

主機放在有固定公開位址的小型雲端主機，worker 放在有 GPU 或模型額度的電腦上。worker 只要連得到主機那一個 WebSocket 位址。

<a id="host-端邊緣-vps"></a>

### 主機這邊（雲端）

```yaml
# examples/deployment/compose-distributed-host.yml
services:
  host:
    image: ghcr.io/kohaku-lab/kohakuterrarium-host:${KT_VERSION:-latest}
    ports:
      - "127.0.0.1:8001:8001"  # 只有本機連得到，前面由 nginx 接
      - "127.0.0.1:8100:8100"
    environment:
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
    secrets: [kt_host_token]
    volumes:
      - kt-host-data:/home/kt/.kohakuterrarium
secrets:
  kt_host_token:
    file: ./secrets/kt_host_token
volumes:
  kt-host-data: {}
```

在 `8001` 和 `8100` 前面放 nginx 或 Cloudflare Tunnel 處理 TLS。nginx 完整設定見[反向代理](deployment-reverse-proxy.md)。

<a id="worker-端家中機器"></a>

### worker 這邊（家裡的電腦）

```yaml
# examples/deployment/compose-distributed-client.yml
services:
  worker:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    environment:
      KT_HOST_URL: wss://kt-host.example.com/lab
      KT_HOST_TOKEN: "${KT_HOST_TOKEN}"  # 貼上主機的 token
      KT_CLIENT_NAME: home-gpu-1
    volumes:
      - kt-worker-home-data:/home/kt/.kohakuterrarium
volumes:
  kt-worker-home-data: {}
```

走網際網路時請用 `wss://`（有加密）。`ws://` 也連得上，但路上的人讀得到 token、對話和模型登入：token 只證明 worker 是誰，不加密內容。

<a id="健康檢測"></a>

## 檢查是否正常

主機和 AIO image 在網頁埠上有 `/healthz` 和 `/readyz`，可以用在：

- Docker 的 `HEALTHCHECK`（這兩個 image 已經設好）。
- Kubernetes 的 liveness 和 readiness 檢查。
- 反向代理判斷要不要把請求送過來，例如重啟期間先不送。

`/healthz` 表示程式活著。`/readyz` 表示 worker 可以連進來了，負載平衡看這個。

<a id="持久化狀態"></a>

## 要保留的資料

每個 container 都要有一個可寫的 volume，掛在 `/home/kt/.kohakuterrarium`。裡面有：

- 模型設定和 API 金鑰（`api_keys.yaml`、`llm_profiles.yaml`）
- MCP 伺服器（`mcp_servers.yaml`）
- Codex OAuth token（`codex-auth.json`）
- Session store（`sessions/*.kohakutr`）
- 主機自動產生的 token（`host-token`）

像對資料庫資料夾那樣對它：要備份、需要時磁碟加密，也不要讓兩台主機共用。

## 升級

正式使用時把 `KT_VERSION` 設成固定版本，例如 `KT_VERSION=3.0.0`，不要用 `latest`。先看發行說明、改版本，再執行：

```bash
docker compose pull
docker compose up -d
```

Compose 一次重建一個服務。有設好 readiness 健康檢查的話，主機完全啟動後 worker 才重新連上。

<a id="鎖定-apiauth-設定"></a>

## 限制誰能用：`[auth]` 設定

上面任何一種方式都可以加登入和 token，用 Docker secret 給。可以直接用的範例：

```yaml
# compose.yml
services:
  kohakuterrarium:
    image: ghcr.io/kohaku-lab/kohakuterrarium:${KT_VERSION:-latest}
    environment:
      KT_AUTH_HOST_TOKEN_FILE: /run/secrets/host_token
      KT_AUTH_ADMIN_TOKEN_FILE: /run/secrets/admin_token
      KT_AUTH_MULTI_USER: "required"
      KT_AUTH_REGISTRATION: "invite_only"
      KT_AUTH_LOOPBACK_BYPASS: "0"   # 前面有 proxy，來自本機的請求不一定是你
    secrets:
      - host_token
      - admin_token
    volumes:
      - kt-config:/home/kt/.kohakuterrarium
    ports:
      - "127.0.0.1:8001:8001"        # 只有本機連得到，前面由 Caddy 接
    restart: unless-stopped

secrets:
  host_token:  { file: ./secrets/host_token }
  admin_token: { file: ./secrets/admin_token }

volumes:
  kt-config:
```

啟動前先在主機上產生這些檔案：

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/host_token
openssl rand -hex 32 > secrets/admin_token
chmod 600 secrets/*
sudo chown -R 1000 secrets     # KT 在容器裡用這個使用者執行
```

KT 要讀得到這些檔案，否則 token 當作沒設，log 會說。

接著打開網頁：它會要主機 token，然後讓你建第一個管理員。也可以用指令：

```bash
docker compose exec kohakuterrarium kt admin users add operator --role admin
```

AIO image 內建的 worker 會等到有管理員之後才連線，歸那位管理員。

四層各是什麼、`kt admin` 的所有指令（`set-host-token`、`set-admin-token`、`invitations create` 等），以及網頁怎麼知道啟用了哪幾層，見[登入與 token](authentication.md)。

## 故障排除

- **worker 一直沒出現** → 看 worker container 的 log。`This worker lacks:` 是少了主機位址、token 或名稱；`connection refused` 是 `KT_HOST_URL` 寫錯。
- **主機 log 一直出現 `rejecting client: auth failed`** → worker 的 token 和主機不一樣。重新產生一個，兩邊都換。
- **`/healthz` 回 200、`/readyz` 卻回 503** → worker 要連的埠還沒開。等一下，或看主機的 log。
- **瀏覽器每個請求都 401** → 設了主機 token 但這個瀏覽器還沒輸入。打開網頁時會要你輸入；自己寫的程式要送 `Authorization: Bearer`。

## 另請參閱

- [登入與 token](authentication.md)：四層保護和 `kt admin` 指令。
- [用 systemd 部署](deployment-systemd.md)：不用 container 的做法。
- [反向代理與 TLS](deployment-reverse-proxy.md)：主機放在網際網路上時的加密。
- [使用多台電腦](laboratory.md)：主機和 worker 怎麼用。
