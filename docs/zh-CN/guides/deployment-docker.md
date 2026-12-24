---
title: 用 Docker 部署
summary: 用 Docker compose 运行 KohakuTerrarium 的三种方式：一个容器全包、主机加上同一台电脑的 worker，以及主机和 worker 分开放。
tags:
  - guides
  - deployment
  - docker
---

# Docker 部署

KohakuTerrarium 在 GHCR 上有三个官方镜像：

| 镜像 | 用途 | 端口 |
|---|---|---|
| `ghcr.io/kohaku-lab/kohakuterrarium` | **AIO**：主机和一个 worker 都在同一个容器里 | `8001`（网页）、`8100`（给 worker 连） |
| `ghcr.io/kohaku-lab/kohakuterrarium-host` | 只有主机（网页和 API） | `8001`、`8100` |
| `ghcr.io/kohaku-lab/kohakuterrarium-client` | 只有 worker，由它连到主机 | 不开放端口 |

三个都在发布时用 cosign 签名。要确认拿到的是真的：

```bash
cosign verify ghcr.io/kohaku-lab/kohakuterrarium:latest \
  --certificate-identity-regexp 'https://github.com/Kohaku-Lab/KohakuTerrarium/.github/workflows/release.yml@.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

下面用到的 compose 文件都在原始码的 `examples/deployment/` 里。挑最接近你情况的一份来改就好。

<a id="模式-1aio单容器"></a>

## 方式 1：AIO（一个容器）

最小的部署：一个容器，主机和一个 worker 在里面，全部数据存在同一个卷。

```yaml
# examples/deployment/compose-all.yml
services:
  kt:
    image: ghcr.io/kohaku-lab/kohakuterrarium:${KT_VERSION:-latest}
    ports:
      - "8001:8001"   # Studio web UI + API
      - "8100:8100"   # 可选，要让其他机器的 worker 连进来才需要
    environment:
      # 没有设置时会自动生成一个，并写进日志
      KT_HOST_TOKEN: "${KT_HOST_TOKEN:-}"
    volumes:
      - kt-data:/home/kt/.kohakuterrarium

volumes:
  kt-data: {}
```

启动：

```bash
docker compose -f examples/deployment/compose-all.yml up -d
docker compose -f examples/deployment/compose-all.yml logs -f kt
```

启动后，日志一开始就会写出令牌：

```
[aio] Lab token: 8a3f7c…
[aio] Token also written to: /home/kt/.kohakuterrarium/host-token
[aio] To add external workers, run kohaku/client with:
[aio]   KT_HOST_URL=ws://<this-host>:8100 KT_HOST_TOKEN=8a3f7c…
```

打开 `http://localhost:8001`，会看到一台已经连上的 worker，叫 `local-1`。

<a id="何时使用-aio"></a>

### 什么时候用 AIO

- 在一台机器上开发或试用，不想规划好几台机器。
- 你想把整套东西包成一个容器交给别人。
- 展示：一行 `docker run` 就好。

<a id="局限"></a>

### 限制

- 用不到其他机器的 CPU 和内存。
- 容器里的 worker 和主机共用文件和登录，没有隔开。

<a id="模式-2host--n-个同机-worker"></a>

## 方式 2：主机加上同一台电脑的几个 worker

想让每个 worker 各自独立（自己的模型登录、自己的资源），但不需要好几台机器时，用这一种。令牌放在 Docker secret 里，所以 `docker inspect` 看不到。

```yaml
# examples/deployment/compose-host-clients.yml（节选）
services:
  host:
    image: ghcr.io/kohaku-lab/kohakuterrarium-host:${KT_VERSION:-latest}
    ports: ["8001:8001"]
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

生成令牌后启动：

```bash
cd examples/deployment
mkdir -p secrets
openssl rand -hex 24 > secrets/kt_host_token
chmod 600 secrets/kt_host_token
docker compose -f compose-host-clients.yml up -d
```

`secrets` 文件夹放在 compose 文件旁边。KT 在容器里用 id 1000 的用户运行，它必须读得到这些文件。如果你用的是别的用户（例如服务器上的 root），请运行 `sudo chown -R 1000 secrets`。

<a id="为何两个-worker-能找到-host"></a>

### worker 怎么找到主机

两个 worker 的 `KT_HOST_URL` 都写**服务名称** `host`，Docker 会在 compose 的网络里找到它。worker 要连的端口因此不必对外开放，对外的只有网页的 `8001`。

<a id="扩容"></a>

### 再加几个 worker

照样加上 `worker-c`、`worker-d`，各有自己的 `KT_CLIENT_NAME` 和卷。每个 worker 有自己的 `~/.kohakuterrarium/`，所以模型设置和密钥可以各不相同。

<a id="模式-3分布式host-在边缘-vpsworker-在家中机器"></a>

## 方式 3：主机在云端，worker 在家里

把主机放在有固定公开地址的小型云端主机上，worker 放在有 GPU 或模型额度的机器上。worker 只需要连得到主机的那一个 WebSocket 地址。

<a id="host-端边缘-vps"></a>

### 主机这边（云端）

```yaml
# examples/deployment/compose-distributed-host.yml
services:
  host:
    image: ghcr.io/kohaku-lab/kohakuterrarium-host:${KT_VERSION:-latest}
    ports:
      - "127.0.0.1:8001:8001"  # 只有本机连得到，前面由 nginx 接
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

在 `8001` 和 `8100` 前面放 nginx 或 Cloudflare Tunnel 来处理 TLS。nginx 的完整设置见[反向代理](deployment-reverse-proxy.md)。

<a id="worker-端家中机器"></a>

### worker 这边（家里的机器）

```yaml
# examples/deployment/compose-distributed-client.yml
services:
  worker:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    environment:
      KT_HOST_URL: wss://kt-host.example.com/lab
      KT_HOST_TOKEN: "${KT_HOST_TOKEN}"  # 粘贴主机的令牌
      KT_CLIENT_NAME: home-gpu-1
    volumes:
      - kt-worker-home-data:/home/kt/.kohakuterrarium
volumes:
  kt-worker-home-data: {}
```

经过互联网时请用 `wss://`（有加密）。`ws://` 也连得上，但途中的人读得到令牌、对话和模型登录：令牌只证明 worker 是谁，不会把内容加密。

<a id="健康检测"></a>

## 检查是否正常

主机和 AIO 的镜像在网页的端口上有 `/healthz` 和 `/readyz`，可以用在：

- Docker 的 `HEALTHCHECK`（这两个镜像已经设好）。
- Kubernetes 的 liveness 和 readiness 检查。
- 反向代理判断要不要把请求送过来，例如重新启动期间先不送。

`/healthz` 表示程序活着。`/readyz` 表示 worker 已经可以连进来，负载均衡请看这一个。

<a id="持久化状态"></a>

## 要保留的数据

每个容器都要有一个可以写入的卷，挂在 `/home/kt/.kohakuterrarium`。里面有：

- 模型设置和 API 密钥（`api_keys.yaml`、`llm_profiles.yaml`）
- MCP 服务器（`mcp_servers.yaml`）
- Codex OAuth token（`codex-auth.json`）
- Session store（`sessions/*.kohakutr`）
- 主机自动生成的令牌（`host-token`）

像对待数据库的文件夹一样对待它：要备份，需要时把磁盘加密，也不要让两台主机共用。

## 升级

正式使用时请把 `KT_VERSION` 设成一个版本，例如 `KT_VERSION=3.0.0`，不要用 `latest`。先看过发行说明，改好版本，再运行：

```bash
docker compose pull
docker compose up -d
```

Compose 会重新创建每个服务。主机重新启动时 worker 会断开，之后自己连回来。

<a id="锁定-apiauth-配置"></a>

## 限制谁能使用：`[auth]` 设置

上面任何一种方式都可以加上登录和令牌，用 Docker secret 提供。可以直接用的示例：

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
      KT_AUTH_LOOPBACK_BYPASS: "0"   # 前面有代理，来自本机的请求不一定是你
    secrets:
      - host_token
      - admin_token
    volumes:
      - kt-config:/home/kt/.kohakuterrarium
    ports:
      - "127.0.0.1:8001:8001"        # 只有本机连得到，前面由 Caddy 接
    restart: unless-stopped

secrets:
  host_token:  { file: ./secrets/host_token }
  admin_token: { file: ./secrets/admin_token }

volumes:
  kt-config:
```

启动之前，先在主机上生成这些文件：

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/host_token
openssl rand -hex 32 > secrets/admin_token
chmod 600 secrets/*
sudo chown -R 1000 secrets     # KT 在容器里用这个用户运行
```

KT 必须读得到这些文件，否则令牌就当作没有设置，日志里会说明。

接着打开网页：它会要求主机令牌，然后让你创建第一个管理员。也可以用命令：

```bash
docker compose exec kohakuterrarium kt admin users add operator --role admin
```

AIO 镜像内置的 worker 会等到有管理员之后再连接，并归该管理员所有。

四层各是什么、`kt admin` 的所有命令（`set-host-token`、`set-admin-token`、`invitations create` 等），以及网页怎么知道启用了哪几层，见[登录与令牌](authentication.md)。

## 故障排查

- **worker 一直没有出现** → 看 worker 容器的日志。`lab-client: missing required configuration` 是少了令牌或地址；`connection refused` 是 `KT_HOST_URL` 写错了。
- **主机的日志一直出现 `rejecting client: auth failed`** → worker 的令牌和主机的不一样。重新生成一个，两边都换掉。
- **`/healthz` 回 200，`/readyz` 却回 503** → worker 要连的端口还没打开。等一下，或看主机的日志。
- **浏览器的每个请求都是 401** → 设了主机令牌，但这个浏览器还没有输入。打开网页时会要求你输入；自己写的程序要送 `Authorization: Bearer`。

## 另请参阅

- [登录与令牌](authentication.md)：四层保护和 `kt admin` 命令。
- [用 systemd 部署](deployment-systemd.md)：不用容器的做法。
- [反向代理与 TLS](deployment-reverse-proxy.md)：主机放在互联网上时的加密。
- [使用多台机器](laboratory.md)：主机和 worker 怎么用。
