---
title: 用 Docker 部署
summary: 用 Docker compose 运行 KohakuTerrarium 的三种方式：一个容器全包、主机加同机 worker、主机和 worker 分开部署。
tags:
  - guides
  - deployment
  - docker
---

# 用 Docker 部署

KohakuTerrarium 在 GHCR 上提供三个官方镜像：

| 镜像 | 用途 | 端口 |
|---|---|---|
| `ghcr.io/kohaku-lab/kohakuterrarium` | **AIO**：一个容器里装着 lab 主机和内置 worker | `8001`（HTTP）、`8100`（Lab WS） |
| `ghcr.io/kohaku-lab/kohakuterrarium-host` | 只有 lab 主机（Studio + 网页界面） | `8001`、`8100` |
| `ghcr.io/kohaku-lab/kohakuterrarium-client` | 只有 worker（主动连到某台主机） | （只有出站连接） |

三个镜像都用发布工作流的 OIDC 身份做了 cosign keyless 签名。验证方法：

```bash
cosign verify ghcr.io/kohaku-lab/kohakuterrarium:latest \
  --certificate-identity-regexp 'https://github.com/Kohaku-Lab/KohakuTerrarium/.github/workflows/release.yml@.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

下面用到的 compose 文件在源码树的 `examples/deployment/` 里。挑最接近你情况的一份，复制出来改。

<a id="模式-1aio单容器"></a>

## 方式 1：AIO（单个容器）

最小的部署：一个容器，主机和一个 worker 共用同一个 Python 解释器，所有数据存在一个卷上。

```yaml
# examples/deployment/compose-all.yml
services:
  kt:
    image: ghcr.io/kohaku-lab/kohakuterrarium:${KT_VERSION:-latest}
    ports:
      - "127.0.0.1:8001:8001"   # Studio web UI + API
      - "8100:8100"   # Lab; optional, only needed for external workers
    environment:
      # If omitted, the entrypoint generates one and logs it to stderr.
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

日志开头就是 Token：

```
[aio] Lab token: 8a3f7c…
[aio] Token also written to: /home/kt/.kohakuterrarium/host-token
[aio] To add external workers, run kohaku/client with:
[aio]   KT_HOST_URL=ws://<this-host>:8100 KT_HOST_TOKEN=8a3f7c…
```

打开 `http://localhost:8001`，Studio 界面里能看到一个已连接的 worker，叫 `local-1`。

网页只有这台电脑能打开。把 `"127.0.0.1:8001:8001"` 写成 `"8001:8001"`，就会开放给这台电脑的所有网络；请先设置[登录](authentication.md)。

<a id="何时使用-aio"></a>

### 什么时候用 AIO

- 单机上做开发或预发布，不需要规划集群。
- 想要一套开箱即用的东西，打成一个容器交付。
- 做演示：一条 `docker run` 就全有了。

<a id="局限"></a>

### 限制

- 能用的上限就是一个容器的 CPU 和内存，扩不上去。
- 内置 worker 和主机容器共用文件系统和凭据存储，worker 之间没有隔离。

<a id="模式-2host--n-个同机-worker"></a>

## 方式 2：主机加同一台机器上的 N 个 worker

适合想让 worker 进程互相隔离（各用各的模型凭据、各算各的），但不需要放到不同机器上的情况。共享 Token 用 Docker secret 传，`docker inspect` 里看不到。

```yaml
# examples/deployment/compose-host-clients.yml (abridged)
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

Token 生成一次，然后启动整套服务：

```bash
cd examples/deployment
mkdir -p secrets
openssl rand -hex 24 > secrets/kt_host_token
chmod 600 secrets/kt_host_token
docker compose -f compose-host-clients.yml up -d
```

`secrets` 目录和 compose 文件放在一起。KT 在容器里用 id 为 1000 的用户运行，它必须读得到这些文件：如果你是别的用户（比如服务器上的 root），运行 `sudo chown -R 1000 secrets`。

<a id="为何两个-worker-能找到-host"></a>

### 两个 worker 怎么连上主机

两个 worker 的 `KT_HOST_URL` 都指向**服务名** `host`，Docker 内置的 DNS 在 compose 网络里解析它。worker 连主机不需要主机服务发布任何端口；对外发布的 `8001` 只是给 Studio 界面的。

<a id="扩容"></a>

### 扩容

照样加 `worker-c`、`worker-d` 这样的块，各配自己的 `KT_CLIENT_NAME` 和命名卷。每个 worker 有自己的 `~/.kohakuterrarium/`，所以 LLM 配置和 API 密钥可以各不相同。

<a id="模式-3分布式host-在边缘-vpsworker-在家中机器"></a>

## 方式 3：分开部署：主机在公网 VPS，worker 在家里

主机放在一台有固定公网地址的小 VPS 上，worker 放在有 GPU 或 API 额度的机器上。worker 只需要能连上 Lab 的 WebSocket。

<a id="host-端边缘-vps"></a>

### 主机这边（公网 VPS）

```yaml
# examples/deployment/compose-distributed-host.yml
services:
  host:
    image: ghcr.io/kohaku-lab/kohakuterrarium-host:${KT_VERSION:-latest}
    ports:
      - "127.0.0.1:8001:8001"  # bind to loopback; nginx fronts it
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

在端口 `8001` / `8100` 前面放 nginx（或 Cloudflare Tunnel）处理 TLS。nginx 的完整配置见[反向代理指南](deployment-reverse-proxy.md)。

<a id="worker-端家中机器"></a>

### worker 这边（家里的机器）

```yaml
# examples/deployment/compose-distributed-client.yml
services:
  worker:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    environment:
      KT_HOST_URL: wss://kt-host.example.com/lab
      KT_HOST_TOKEN: "${KT_HOST_TOKEN}"  # paste the host's token
      KT_CLIENT_NAME: home-gpu-1
    volumes:
      - kt-worker-home-data:/home/kt/.kohakuterrarium
volumes:
  kt-worker-home-data: {}
```

走公网请用 `wss://`（TLS WebSocket）。`ws://` 地址也能连，但沿途的人能读到 Token、对话内容和模型登录信息：共享 Token 只用来认证 worker，不给通道加密。

<a id="健康检测"></a>

## 健康检查

主机镜像和 AIO 镜像在 HTTP 端口上提供 `/healthz` 和 `/readyz`；worker 镜像没有 HTTP 端口。可以用在：

- Docker 的 `HEALTHCHECK`（这两个镜像已经配好）。
- Kubernetes 的存活和就绪探针。
- 反向代理对上游的健康检查（滚动重启时让 nginx 先不往这边转流量）。

`/healthz` 表示“进程活着”。`/readyz` 表示“lab 传输层已经监听、能接客户端了”；负载均衡决定要不要把它摘掉，看这个。

<a id="持久化状态"></a>

## 要持久化的数据

每个容器都需要一个可写的卷挂在 `/home/kt/.kohakuterrarium`。这个目录里有：

- LLM 配置和 API 密钥（`api_keys.yaml`、`llm_profiles.yaml`）
- MCP 服务器注册信息（`mcp_servers.yaml`）
- Codex OAuth token（`codex-auth.json`）
- 对话记录（`sessions/*.kohakutr`）
- 主机生成的 Token（`host-token`）

把它当生产数据库目录对待：要备份，按你的威胁模型需要做静态加密，不要让多台主机共用。

## 升级

生产环境把 `KT_VERSION` 固定为某个版本，比如 `KT_VERSION=3.0.0`，不要用 `latest`。先读发行说明里的不兼容变更，改版本号，然后：

```bash
docker compose pull
docker compose up -d
```

Compose 逐个重建各个服务；配好了就绪检查时，主机完全启动之后 worker 才重新连上。

<a id="锁定-apiauth-配置"></a>

## 限制 API 访问：`[auth]` 配置

以上任何一种部署方式，只要通过 Docker secret 加上四层认证配置，就变成一个多用户、访问受限的主机。示例：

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
      KT_AUTH_LOOPBACK_BYPASS: "0"   # proxy in front; loopback ≠ trust
    secrets:
      - host_token
      - admin_token
    volumes:
      - kt-config:/home/kt/.kohakuterrarium
    ports:
      - "127.0.0.1:8001:8001"        # bind to localhost; Caddy in front
    restart: unless-stopped

secrets:
  host_token:  { file: ./secrets/host_token }
  admin_token: { file: ./secrets/admin_token }

volumes:
  kt-config:
```

启动之前，先在宿主机上生成 secret 文件：

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/host_token
openssl rand -hex 32 > secrets/admin_token
chmod 600 secrets/*
sudo chown -R 1000 secrets     # KT runs as this user in the container
```

KT 必须读得到这些文件，否则 Token 按没设置处理，日志里会说明。

然后打开页面：它会要主机 Token，再让你创建第一个管理员。用命令行也一样：

```bash
docker compose exec kohakuterrarium kt admin users add operator --role admin
```

AIO 镜像里的内置 worker 会一直等到有了管理员，然后归这个管理员所有。

完整的四层模型、全部命令行子命令（``kt admin set-host-token`` / ``set-admin-token`` / ``invitations create`` 等），以及前端的连接状态机怎么探测启用了哪些，见[登录与 Token](authentication.md)。

## 故障排查

- **少了一个 worker**（`/api/nodes` 里没有） → 看 worker 容器日志里有没有 `This worker lacks:`（没给 Token）或 `connection refused`（`KT_HOST_URL` 写错了）。
- **主机日志反复出现 `rejecting client: auth failed`** → worker 的 Token 和主机的不一致。重新生成，把 secret 文件重新分发一遍。
- **`/healthz` 返回 200，但 `/readyz` 返回 503** → 主机还在启动 Lab 传输层。等一等，或查主机日志。
- **浏览器每个请求都是 401** → 设置了 ``host_token``，而这个浏览器还没发送过它。页面问的时候输入即可；程序则要发 ``Authorization: Bearer <token>``。

## 延伸阅读

- [登录与 Token](authentication.md)：四层认证模型和 ``kt admin`` 的运维命令。
- [用 systemd 部署](deployment-systemd.md)：同样几种部署方式，不用容器。
- [反向代理与 TLS](deployment-reverse-proxy.md)：分开部署时在哪里终结 TLS。
- [使用多台机器](laboratory.md)：lab 主机和 lab 客户端这两个角色到底是什么。
