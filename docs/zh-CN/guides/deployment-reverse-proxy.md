---
title: 反向代理与 TLS
summary: 用 nginx 或 Cloudflare Tunnel 让 KT 的服务器有加密的公开地址。
tags:
  - guides
  - deployment
  - nginx
  - tls
  - cloudflare
---

# 反向代理与 TLS 部署

KohakuTerrarium 的服务器本身不加密。只在自己信任的区域网络里用没有关系，除此之外都应该在前面放一个反向代理，由它处理 TLS，也由它决定哪个网域送到哪里。

这一页有两种做法：

1. **nginx**：TLS 凭据由你自己管理（Let's Encrypt 和 `certbot`）。
2. **Cloudflare Tunnel**：加密交给 Cloudflare，你的机器不必对外开放任何端口。

两种都可以，选你熟悉的。

<a id="你要代理的内容"></a>

## 要转送什么

主机有两个端口：

| 端口 | 提供的服务 | URL 路径 |
|---|---|---|
| `8001` | Studio Web UI + REST + chat WebSocket | `/`、`/api/*`、`/ws/*`、`/healthz`、`/readyz` |
| `8100` | worker 连接（WebSocket） | `/lab`（每个请求都会升级成 WebSocket） |

每台 worker 和主机之间是**一条一直开着的 WebSocket**。所以代理要：

- 转送 `Connection` 和 `Upgrade` 标头（WebSocket 的一般做法）。
- 不要缓冲回应，收到什么就马上发出去。
- 不要在 `/lab` 设置超时，连接开着好几天是正常的。

<a id="方案-1nginx"></a>

## 做法 1：nginx

`examples/deployment/nginx-host.conf` 是完整的配置文件，可以直接拿来改。主要部分：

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

    # Studio UI + REST + chat WebSocket
    location / {
        proxy_pass http://kt_http;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # 网页的聊天要用 WebSocket
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        # 回答是一点一点送来的，不能缓冲
        proxy_buffering off;
        proxy_read_timeout 1h;
        # 上传的文件可能超过 nginx 默认允许的 1 MB。
        client_max_body_size 0;
    }

    # 给 worker 连的，每台 worker 一条一直开着的连接
    location = /lab {
        proxy_pass http://kt_lab;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_buffering off;
        # 一直开着的连接不能超时
        proxy_read_timeout 24h;
        proxy_send_timeout 24h;
    }

    # 给负载均衡看的：重启时先不送请求过来
    location = /healthz { proxy_pass http://kt_http/healthz; access_log off; }
    location = /readyz  { proxy_pass http://kt_http/readyz;  access_log off; }
}
```

然后在 worker 那边，把 `KT_HOST_URL` 改成公开的加密地址：

```
KT_HOST_URL=wss://kt.example.com/lab
```

### 取得证书

```bash
sudo certbot --nginx -d kt.example.com --redirect --hsts
```

certbot 会自己安排续期。

<a id="限制-studio-仅-vpn-访问"></a>

### 网页只给 VPN 使用

没有设置[登录](authentication.md)时，连得到 `8001` 的人都看得到网页，而且 KT 会拒绝送到公开主机名称的请求。如果由代理决定谁能进来，请运行 `kt serve tunnel allow-public`，见[来自互联网的请求](authentication.md#来自互联网的请求)。建议这样做：`/` 和 `/api/*` 只让 WireGuard 或 Tailscale 连（或用 `allow … deny all;` 限定固定 IP），`/lab` 对外开放给 worker。两者可以放在同一个 `server { }` 里，只要 `location` 分开写：

```nginx
location / {
    allow 10.0.0.0/8;     # WireGuard 的网段
    allow 100.64.0.0/10;  # Tailscale 的网段
    deny all;
    proxy_pass http://kt_http;
    # ... 头部同上
}
```

<a id="方案-2cloudflare-tunnel"></a>

## 做法 2：Cloudflare Tunnel

用 Cloudflare Tunnel 时，你的机器不必对外开放任何端口：`cloudflared` 从你的机器连到 Cloudflare，请求再经过这条连接送进来。

```bash
# 1. 登录
cloudflared tunnel login
cloudflared tunnel create kt-host
# 2. 把域名指到这条隧道
cloudflared tunnel route dns kt-host kt.example.com
```

隧道的设置（`/etc/cloudflared/config.yml`）：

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

装成服务：

```bash
sudo cloudflared service install
sudo systemctl enable --now cloudflared
```

### 注意事项

- Cloudflare 的 DNS 记录要打开橘色云朵（proxied），WebSocket 才能用。灰色云朵（DNS-only）不会经过隧道。
- 免费方案的 WebSocket 空闲 100 秒就会被断开。worker 会自己连回来，但日志里偶尔会有 `connection reset by peer`。不能接受的话，用付费方案或做法 1。

<a id="验证"></a>

## 确认可以用

从外面的网络运行：

```bash
# 测试网页和 /readyz
curl -fsS https://kt.example.com/readyz

# 测试 worker 的连接（应该回答升级成 WebSocket）
curl -sS -i --http1.1 --max-time 3 -H "Connection: Upgrade" -H "Upgrade: websocket" \
     -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: $(openssl rand -base64 16)" \
     https://kt.example.com/lab
# 应该看到 HTTP/1.1 101 Switching Protocols。之后 curl 会等着，3 秒后结束。
```

<a id="加固清单"></a>

## 安全检查列表

- [x] 只用 HTTPS：HTTP 一律用 `301` 转过去。
- [x] TLS 1.2 以上，最好是 1.3，并关掉过时的加密方式。
- [x] 确定没有页面还用到 HTTP 之后，再打开 HSTS（`Strict-Transport-Security`），certbot 的 `--hsts` 可以直接加上。
- [x] 网页（端口 `8001` 的 `/` 和 `/api/*`）只让信任的网络连，或在前面加上会要求登录的代理。
- [x] `/lab` 只让 worker 的机器连得到；知道它们的对外 IP 时，依 IP 限制。
- [x] 用 Cloudflare 时，在 `/lab` 关掉 Bot Fight Mode，不然 worker 的连接会被当成机器人拦下。

## 另请参阅

- [用 Docker 部署](deployment-docker.md)：代理后面的服务，用容器运行。
- [用 systemd 部署](deployment-systemd.md)：代理后面的服务，直接装在系统上。
- [使用多台机器](laboratory.md)：主机和 worker 怎么用。
