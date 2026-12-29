---
title: 反向代理与 TLS
summary: 在 `kt serve start --mode lab-host` 前面用 nginx 或 Cloudflare Tunnel 做反向代理的配置。
tags:
  - guides
  - deployment
  - nginx
  - tls
  - cloudflare
---

# 反向代理与 TLS 部署

KohakuTerrarium 主机默认监听的是明文 HTTP 和明文 WebSocket。只要不是单一的可信局域网，前面就该放一个反向代理，负责 TLS 终结、按主机名路由和 HTTP/2 多路复用。

本页讲两种生产环境做法：

1. **nginx**：TLS 证书归你自己管（Let's Encrypt，用 `certbot`）。
2. **Cloudflare Tunnel**：TLS 由 Cloudflare 终结，源站不开任何公网端口。

两种都行，看你怎么运维。

<a id="你要代理的内容"></a>

## 要代理什么

主机上有两个上游端口：

| 端口 | 提供什么 | URL 路径 |
|---|---|---|
| `8001` | Studio 网页 + REST + 聊天 WebSocket | `/`、`/api/*`、`/ws/*`、`/healthz`、`/readyz` |
| `8100` | Lab WebSocket：worker 的控制通道 | `/lab`（所有请求都升级为 WebSocket） |

每个 worker 的 Lab 连接是**一条长期保持的 WebSocket**。反向代理必须：

- 带上升级用的 `Connection` 和 `Upgrade` 头（标准 WebSocket 流程）。
- 关掉响应缓冲：Lab 帧一到就要立刻送到 worker。
- 不在 Lab 路径上设请求超时：连接活几天是正常的。

<a id="方案-1nginx"></a>

## 做法 1：nginx

自带模板 `examples/deployment/nginx-host.conf` 是一份完整的起点，下面是节选：

```nginx
# /etc/nginx/sites-available/kohakuterrarium.conf
upstream kt_http {
    server 127.0.0.1:8001;
    keepalive 32;
}

upstream kt_lab {
    server 127.0.0.1:8100;
    keepalive 32;
}

map $http_upgrade $connection_upgrade {
    default upgrade;
    "" close;
}

server {
    listen 80;
    listen [::]:80;
    server_name kt.example.com;
    location /.well-known/acme-challenge/ { root /var/www/letsencrypt; }
    location / { return 301 https://$host$request_uri; }
}

server {
    listen 443 ssl http2;
    listen [::]:443 ssl http2;
    server_name kt.example.com;

    ssl_certificate     /etc/letsencrypt/live/kt.example.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/kt.example.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers on;

    # Studio UI + REST + chat WebSockets.
    location / {
        proxy_pass http://kt_http;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_set_header X-Forwarded-Host $host;
        # WebSocket upgrade headers; Studio's chat WS uses them.
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        # Streaming responses must not be buffered.
        proxy_buffering off;
        proxy_read_timeout 1h;
        # Uploads may be larger than the 1 MB that nginx allows by itself.
        client_max_body_size 0;
    }

    # Lab: worker control plane.  Single long-lived WS per worker.
    location = /lab {
        proxy_pass http://kt_lab;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_buffering off;
        # Don't time out long-lived WSs.
        proxy_read_timeout 24h;
        proxy_send_timeout 24h;
    }

    # Use /readyz so the LB withdraws traffic during a restart.
    location = /healthz { proxy_pass http://kt_http/healthz; access_log off; }
    location = /readyz  { proxy_pass http://kt_http/readyz;  access_log off; }
}
```

不管用哪种反向代理，都要像上面这样由它自己设置 `X-Forwarded-Host`，不要把访问者发来的值转给 KT。

然后在 worker 上，把 `KT_HOST_URL` 指向公网的 TLS 地址：

```
KT_HOST_URL=wss://kt.example.com/lab
```

<a id="取得证书"></a>

### 申请证书

```bash
sudo certbot --nginx -d kt.example.com --redirect --hsts
```

续期用的 cron 或 systemd timer 由 certbot 自动写好。

<a id="限制-studio-仅-vpn-访问"></a>

### 只让 VPN 里的人访问 Studio

没有设[登录](authentication.md)时，连得上 `8001` 端口的人都能看到界面；而用公网域名发来的请求，KT 会拒绝。如果你打算让反向代理的访问规则充当登录，运行 `kt serve tunnel allow-public`，见[来自互联网的请求](authentication.md#来自互联网的请求)。用 [`kt-link`](symbionts.md) 的 Agent 自己带着邀请码或密钥：让 `/api/link/` 不用过反向代理的登录这一关。推荐的做法是：`/` 和 `/api/*` 只能通过 WireGuard / Tailscale 访问（固定 IP 也可以用 `allow … deny all;`），`/lab` 对公网开放，让 worker 连得进来。两者可以放在同一个 `server { }` 块里，分开写 `location` 就行：

```nginx
location / {
    allow 10.0.0.0/8;     # WireGuard subnet
    allow 100.64.0.0/10;  # Tailscale subnet
    deny all;
    proxy_pass http://kt_http;
    # ... headers as above
}
```

<a id="方案-2cloudflare-tunnel"></a>

## 做法 2：Cloudflare Tunnel

用 Cloudflare Tunnel，源站不开公网端口就能对外提供服务。`cloudflared` 守护进程主动连到 Cloudflare 的边缘节点，再通过这条已经建好的隧道响应请求。

```bash
# 1. Authenticate
cloudflared tunnel login
cloudflared tunnel create kt-host
# 2. DNS: point a hostname at the tunnel
cloudflared tunnel route dns kt-host kt.example.com
```

然后写隧道配置（`/etc/cloudflared/config.yml`）：

```yaml
tunnel: kt-host
credentials-file: /etc/cloudflared/<tunnel-uuid>.json

ingress:
  - hostname: kt.example.com
    path: ^/lab$
    service: ws://127.0.0.1:8100
  - hostname: kt.example.com
    service: http://127.0.0.1:8001
  - service: http_status:404
```

装成服务运行：

```bash
sudo cloudflared service install
sudo systemctl enable --now cloudflared
```

<a id="注意事项"></a>

### 要注意的地方

- Cloudflare 的 WebSocket 支持要求那条 DNS 记录打开橙色云朵（proxied）。灰色云朵（DNS-only）不走隧道。
- 免费套餐的 WebSocket 空闲超过 100 秒会被 Cloudflare 断开。worker 会自动重连，但日志里会时不时出现 `connection reset by peer`。付费套餐的限制更宽；如果连接必须稳定长活，用做法 1。

<a id="验证"></a>

## 验证

从网络外部执行：

```bash
# Studio UI + /readyz over TLS
curl -fsS https://kt.example.com/readyz

# Worker WS; should accept the upgrade
curl -sS -i --http1.1 --max-time 3 -H "Connection: Upgrade" -H "Upgrade: websocket" \
     -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: $(openssl rand -base64 16)" \
     https://kt.example.com/lab
# Expect: HTTP/1.1 101 Switching Protocols. curl then waits and stops after 3 seconds.
```

<a id="加固清单"></a>

## 安全加固清单

- [x] 只走 HTTPS；HTTP 监听用 `301` 跳到 HTTPS。
- [x] TLS 1.2 以上（优先 1.3）；禁用老旧加密套件。
- [x] 确认没有混合内容的调用方之后，打开 HSTS（`Strict-Transport-Security`）；用 certbot 的 `--hsts` 参数固化下来。
- [x] Studio（`8001` 端口的 `/` 和 `/api/*`）只允许可信网络访问，或者前面放一个带身份验证的代理。
- [x] Lab 路径（`/lab`）只让 worker 机器访问；worker 都在同一个 NAT 后面时，按来源 IP 限制。
- [x] Cloudflare：在 Lab 路径上关掉“Bot Fight Mode”（Python 客户端的 WebSocket 握手会触发它的判定规则）。

## 另请参阅

- [用 Docker 部署](deployment-docker.md)：反向代理后面跑的是什么。
- [用 systemd 部署](deployment-systemd.md)：直接装在系统上的另一种做法。
- [使用多台机器](laboratory.md)：Lab WebSocket 里传的是什么。
