---
title: systemd 部署
summary: 透過內附的 `kt service install` 指令把 KohakuTerrarium 安裝為 systemd 服務。
tags:
  - guides
  - deployment
  - systemd
  - linux
---

# systemd 部署

對於不需要 Docker 的 Linux 主機,KohakuTerrarium 內附可立即使用的 systemd unit。`kt service` 子指令會依據打包的範本渲染 unit 檔、安裝到 `/etc/systemd/system/`、選擇性啟用,並 reload systemd。

## 前置條件

- Linux（systemd ≥ 240 的任意發行版，Ubuntu 20.04+、Debian 11+、Fedora 36+、RHEL 9+ 均可）。
- Python（只有 Python 3.12 以上經過測試），並已安裝 `kohakuterrarium` 與 `kt` / `kt-aio` 指令腳本（在 `PATH` 中）：

  ```bash
  sudo pip install --break-system-packages kohakuterrarium
  # 或
  python3 -m venv /opt/kohakuterrarium
  /opt/kohakuterrarium/bin/pip install kohakuterrarium
  sudo ln -s /opt/kohakuterrarium/bin/kt /usr/local/bin/kt
  sudo ln -s /opt/kohakuterrarium/bin/kt-aio /usr/local/bin/kt-aio
  ```

- root 權限（install / uninstall 會寫入 `/etc/systemd/system/` 與 `/etc/kohakuterrarium/`）。

只想用自己的使用者執行 worker 時，這些都不需要：不加 `sudo` 的 `kt service install --client` 會裝一個[登入時啟動](laboratory.md#登入時啟動-worker)的 worker。

KohakuTerrarium 也可以裝在你自己的 home 裡，例如用一行指令安裝之後。`sudo` 在那裡找不到它，請給完整路徑：`sudo ~/.local/bin/kt service install …`。其他使用者讀不到你的 home，所以這樣的服務以你的身分執行，而不是用它自己的使用者。

## 三種部署模式

同 Docker 指南：AIO、host + worker、分散式。任選其一。

### 模式 1：AIO

一個跑 `kt-aio` 的服務，等價於 AIO Docker 映像：

```bash
sudo kt service install --all \
  --home-dir /var/lib/kohakuterrarium \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-all.service
sudo systemctl status kohakuterrarium-all.service
```

安裝器會寫入：

- `/etc/systemd/system/kohakuterrarium-all.service`：unit 檔
- `/etc/kohakuterrarium/all.env`：`KT_HOST_TOKEN`

後者屬 root、權限 `0600`：token 只在這裡，既不在 unit 裡，也不在行程參數裡。AIO 服務還會把它的 token 寫到自己的 log 和資料夾裡的 `host-token`。

確認健康端點：

```bash
curl http://localhost:8001/healthz
```

### 模式 2：host + 同機 N 個 worker

先安裝一次 host unit,然後為每個 worker 安裝一個 client 實例。client unit 是 instance template（`@.service`）：一份範本,多個實例。

```bash
# 1. 安裝 host unit
sudo kt service install --host \
  --home-dir /var/lib/kohakuterrarium/host \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-host.service

# 2. 讀取安裝器使用的 token(也在 /etc/kohakuterrarium/host.env)
HOST_TOKEN=$(sudo grep KT_HOST_TOKEN /etc/kohakuterrarium/host.env | cut -d= -f2-)

# 3. 安裝兩個 worker 實例
sudo kt service install --client \
  --home-dir /var/lib/kohakuterrarium/workers \
  --host-url ws://127.0.0.1:8100 \
  --host-token "$HOST_TOKEN" \
  --name worker-a
sudo systemctl enable --now kohakuterrarium-client@worker-a.service

sudo kt service install --client \
  --home-dir /var/lib/kohakuterrarium/workers \
  --host-url ws://127.0.0.1:8100 \
  --host-token "$HOST_TOKEN" \
  --name worker-b
sudo systemctl enable --now kohakuterrarium-client@worker-b.service
```

安裝器會寫入：

- `/etc/systemd/system/kohakuterrarium-host.service`
- `/etc/systemd/system/kohakuterrarium-client@.service`（範本）
- `/etc/kohakuterrarium/host.env`
- `/etc/kohakuterrarium/client.env`：共享（URL + token）

`client.env` 承載 `KT_HOST_URL` + `KT_HOST_TOKEN`。對 `--client` 來說，`--home-dir` 是上層目錄：每個 worker 的 home 是其下以 worker 名稱命名的目錄。要為單一 worker 覆寫變數，請自行建立 `/etc/kohakuterrarium/client.<name>.env`；unit 會在它存在時讀取。

### 模式 3：分散式（host 在邊緣 VPS、worker 在他處）

指令同模式 2,只是部署在不同機器。host VPS 上僅安裝 `--host` unit;每個 worker 機器上僅安裝 `--client` 實例,並把 `--host-url wss://your-host/lab` 與共享 token 傳進去。

用 nginx 在 host 的 `8001`（與 `8100` 若直接對外）前面做反向代理，詳見[反向代理指南](deployment-reverse-proxy.md)。

## 強化：範本自帶設定

隨範本出貨的 unit 已套用 systemd 最佳實踐強化：

```ini
[Service]
Type=simple
DynamicUser=yes
StateDirectory=kohakuterrarium-host
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictRealtime=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
NoNewPrivileges=yes
SystemCallArchitectures=native
```

`DynamicUser=yes` 會在啟動時配發暫時 UID;`StateDirectory` 即是該 user 的可寫 home（`/var/lib/kohakuterrarium-host`）。用 `--home-dir` 指定的目錄在 `/var/lib` 底下時也是如此；在別處的目錄會在每次啟動時交給該 UID，並同樣可寫。配合 `ProtectSystem=strict`,該服務在其狀態目錄外沒有任何寫權限：即便被攻破,也無法竄改系統其餘部分。

如需偏離（例如為共用資料集目錄加 `ReadWritePaths=`),請用 `sudo systemctl edit kohakuterrarium-host.service`，不要修改安裝器寫出的檔案,下次 `kt service install --host` 會覆寫你的修改。

## 自訂渲染

用 `--no-install` 時，安裝器只把 unit 與其 env 檔寫到目前目錄：

```bash
kt service install --host --no-install \
  --home-dir /var/lib/kohakuterrarium \
  --host-token TOKEN
cat ./kohakuterrarium-host.service
```

用它稽核安裝器會寫什麼,再把檔案放進你自己的配置管理 repo 中,透過 Ansible / Chef / Salt 散佈,避免在每台機器跑安裝器。

## 更換設定

用另一個 token 或位址再次執行 `kt service install` 會寫入新的設定。執行中的服務在你重新啟動它之前仍用舊的；安裝器會印出重新啟動的指令。同一台電腦的所有 worker 共用 `client.env`：

```bash
sudo systemctl restart 'kohakuterrarium-client@*.service'
```

## 狀態 + log

```bash
sudo systemctl status kohakuterrarium-host.service
sudo journalctl -u kohakuterrarium-host.service -f --output cat
```

`--output cat` 會剝掉 systemd 的逐行 metadata,讓 KohakuTerrarium 的 log 原樣輸出。[token 遮罩過濾器](../reference/cli.md)會在內容進 journal 前將 `?token=...` query 字串與 JSON `"token"` 鍵替換為遮罩，因此 `journalctl` 可直接分享給協助排查的人。

## 解除安裝

```bash
sudo kt service uninstall --client --name worker-b
sudo kt service uninstall --client --name worker-a
sudo kt service uninstall --host
```

每個指令都會停止服務，移除它的 unit 和 `/etc/kohakuterrarium/` 裡的檔案，並詢問是否連同對話紀錄一起移除它的資料夾。worker 共用的 `@.service` 範本與 `client.env` 會隨最後一個 worker 一起移除。

## 故障排除

- **`sudo: kt: command not found`** → `kt` 不在 root 的 `PATH` 上。給出完整路徑（`which kt`），或依上文建立 `/usr/local/bin/` 連結。
- **unit 以 `status=203/EXEC` 失敗** → 服務讀不到 `kt` 或它的 Python，例如其中之一在 `/root` 底下。請把兩者裝在所有使用者都能讀的地方。
- **`/healthz` 200 但 `/readyz` 503 超過 30s** → Lab 傳輸沒綁定。`journalctl -u kohakuterrarium-host -e` 看是否出現 `address already in use`，連接埠 `8100` 可能被佔用。
- **worker 實例連不上** → 查它的設定：`sudo cat /etc/kohakuterrarium/client.env`，以及你自己建立過的 `client.<name>.env`。token 與 URL 必須與 host 一致；改動後請重新啟動 worker。

## 鎖定 API：透過 systemd credentials 啟用 `[auth]`

透過 `packaging/systemd/` 提供的 auth-secrets drop-in,任何 host
unit 都可以變成加鎖主機:

```bash
sudo mkdir -p /etc/systemd/system/kohakuterrarium-host.service.d
sudo cp packaging/systemd/auth-secrets.example.conf \
    /etc/systemd/system/kohakuterrarium-host.service.d/auth.conf

# 提供 credential 檔案(root 所有,權限 0400)。
sudo mkdir -p /etc/kohakuterrarium/credentials
python -c "import secrets;print(secrets.token_hex(32))" | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/host_token
python -c "import secrets;print(secrets.token_hex(32))" | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/admin_token

sudo systemctl daemon-reload
sudo systemctl restart kohakuterrarium-host
```

接著打開網頁：它會要求主機權杖，然後讓你建立第一個管理員。也可以用指令，資料夾是 `--home-dir` 指定的那個：

```bash
sudo env KT_CONFIG_DIR=/var/lib/kohakuterrarium/host kt admin users add operator --role admin
```

drop-in 使用 systemd 的 ``LoadCredential=`` 指令：密鑰讀入 unit
執行時憑證目錄(``%d/...``)並透過 ``KT_AUTH_*_FILE`` 環境變數暴露。
它們永遠不會出現在 ``/proc/<pid>/environ`` 中。

完整的四層模型以及每個 ``kt admin`` 動詞參見
[身份驗證](authentication.md)。

## 另請參閱

- [身份驗證](authentication.md)：四層認證模型 + ``kt admin`` 營運者命令。
- [Docker 部署](deployment-docker.md)：三種模式的容器化版本。
- [反向代理部署](deployment-reverse-proxy.md)：在 `8001` / `8100` 前做 TLS 終止。
- [Laboratory](laboratory.md)：unit 跑起來後,lab-host / lab-client 角色實際做什麼。
