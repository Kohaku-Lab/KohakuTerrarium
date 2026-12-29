---
title: 反向代理與 TLS
summary: 用 nginx 或 Cloudflare Tunnel 給 KT 伺服器一個加密的公開位址。
tags:
  - guides
  - deployment
  - nginx
  - tls
  - cloudflare
---

# 反向代理與 TLS 部署

KohakuTerrarium 伺服器本身不加密。只在自己信任的區域網路用沒關係，其他情況都應該在前面放一個反向代理，由它處理 TLS，也由它決定哪個網域送到哪裡。

這一頁有兩種做法：

1. **nginx**：TLS 憑證自己管（Let's Encrypt 和 `certbot`）。
2. **Cloudflare Tunnel**：加密交給 Cloudflare，你的電腦完全不用開對外的連接埠。

兩種都行，挑你熟的。

<a id="你要代理的內容"></a>

## 要轉送什麼

主機有兩個連接埠：

| 連接埠 | 提供的服務 | URL 路徑 |
|---|---|---|
| `8001` | Studio Web UI + REST + chat WebSocket | `/`、`/api/*`、`/ws/*`、`/healthz`、`/readyz` |
| `8100` | worker 連線（WebSocket） | `/lab`（每個請求都會升級成 WebSocket） |

每台 worker 和主機之間是**一條一直開著的 WebSocket**。所以 proxy 要：

- 轉送 `Connection` 和 `Upgrade` 標頭（WebSocket 的常見做法）。
- 不要緩衝回應，收到什麼馬上送出去。
- `/lab` 不要設逾時，連線開好幾天很正常。

<a id="方案-1nginx"></a>

## 做法 1：nginx

`examples/deployment/nginx-host.conf` 是完整的設定檔，可以直接拿來改。主要部分：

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
        proxy_set_header X-Forwarded-Host $host;
        # 網頁的聊天要用 WebSocket
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        # 回答是一點一點送來的，不能緩衝
        proxy_buffering off;
        proxy_read_timeout 1h;
        # 上傳的檔案可能超過 nginx 預設允許的 1 MB。
        client_max_body_size 0;
    }

    # 給 worker 連的，每台 worker 一條一直開著的連線
    location = /lab {
        proxy_pass http://kt_lab;
        proxy_http_version 1.1;
        proxy_set_header Host $host;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection $connection_upgrade;
        proxy_buffering off;
        # 一直開著的連線不能逾時
        proxy_read_timeout 24h;
        proxy_send_timeout 24h;
    }

    # 給負載平衡看的：重新啟動時先不送請求過來
    location = /healthz { proxy_pass http://kt_http/healthz; access_log off; }
    location = /readyz  { proxy_pass http://kt_http/readyz;  access_log off; }
}
```

不管用哪一種 proxy，都要像上面這樣由它自己設定 `X-Forwarded-Host`，不要把訪客送來的值轉給 KT。

然後在 worker 那邊，把 `KT_HOST_URL` 改成公開的加密位址：

```
KT_HOST_URL=wss://kt.example.com/lab
```

### 取得憑證

```bash
sudo certbot --nginx -d kt.example.com --redirect --hsts
```

certbot 會自己安排續期。

<a id="限制-studio-僅-vpn-存取"></a>

### 網頁只給 VPN 用

沒設[登入](authentication.md)時，連得到 `8001` 的人都看得到網頁，而且 KT 會拒絕送到公開主機名稱的請求。讓 proxy 決定誰能進來的話，請跑 `kt serve tunnel allow-public`，見[來自網際網路的請求](authentication.md#來自網際網路的請求)。用 [`kt-link`](symbionts.md) 的 agent 自己帶著代碼或金鑰：讓 `/api/link/` 不必通過 proxy 的登入。建議這樣做：`/` 和 `/api/*` 只讓 WireGuard 或 Tailscale 連（或用 `allow … deny all;` 限固定 IP），`/lab` 對外開給 worker。兩種可以寫在同一個 `server { }`，`location` 分開就好：

```nginx
location / {
    allow 10.0.0.0/8;     # WireGuard 的網段
    allow 100.64.0.0/10;  # Tailscale 的網段
    deny all;
    proxy_pass http://kt_http;
    # ... 標頭同上
}
```

<a id="方案-2cloudflare-tunnel"></a>

## 做法 2：Cloudflare Tunnel

用 Cloudflare Tunnel 時，你的電腦不用開任何對外連接埠：`cloudflared` 從你的電腦連到 Cloudflare，請求沿著這條連線送進來。

```bash
# 1. 登入
cloudflared tunnel login
cloudflared tunnel create kt-host
# 2. 把網域指到這條 tunnel
cloudflared tunnel route dns kt-host kt.example.com
```

tunnel 的設定（`/etc/cloudflared/config.yml`）：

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

裝成服務：

```bash
sudo cloudflared service install
sudo systemctl enable --now cloudflared
```

### 注意事項

- Cloudflare 的 DNS 紀錄要打開橘色雲朵（proxied），WebSocket 才能用。灰色雲朵（DNS-only）不會走 tunnel。
- 免費方案的 WebSocket 閒置 100 秒就會被斷。worker 會自己重連，但 log 裡偶爾有 `connection reset by peer`。受不了的話用付費方案或做法 1。

<a id="驗證"></a>

## 確認可以用

從外面的網路執行：

```bash
# 測試網頁和 /readyz
curl -fsS https://kt.example.com/readyz

# 測試 worker 的連線（應該回答升級成 WebSocket）
curl -sS -i --http1.1 --max-time 3 -H "Connection: Upgrade" -H "Upgrade: websocket" \
     -H "Sec-WebSocket-Version: 13" -H "Sec-WebSocket-Key: $(openssl rand -base64 16)" \
     https://kt.example.com/lab
# 應該看到 HTTP/1.1 101 Switching Protocols。之後 curl 會等著，3 秒後結束。
```

<a id="強化清單"></a>

## 安全檢查清單

- [x] 只用 HTTPS：HTTP 一律 `301` 轉過去。
- [x] TLS 1.2 以上、最好 1.3，關掉過時的加密方式。
- [x] 確定沒有頁面還用 HTTP 後再開 HSTS（`Strict-Transport-Security`），certbot 的 `--hsts` 可以直接加。
- [x] 網頁（`8001` 的 `/` 和 `/api/*`）只讓信任的網路連，或前面加一層要登入的 proxy。
- [x] `/lab` 只讓 worker 那幾台連得到；知道它們的對外 IP 就按 IP 限制。
- [x] 用 Cloudflare 時在 `/lab` 關掉 Bot Fight Mode，不然 worker 連線會被當機器人擋掉。

## 另請參閱

- [用 Docker 部署](deployment-docker.md)：proxy 後面的服務跑在 container 裡。
- [用 systemd 部署](deployment-systemd.md)：proxy 後面的服務直接裝在系統上。
- [使用多台電腦](laboratory.md)：主機和 worker 怎麼用。
