---
title: 用 systemd 部署
summary: 用 `kt service install` 把 KohakuTerrarium 裝成 Linux 系統服務，開機就跑。
tags:
  - guides
  - deployment
  - systemd
  - linux
---

# systemd 部署

不想用 Docker 的 Linux 主機，可以把 KohakuTerrarium 裝成 systemd 服務。`kt service` 會寫好 unit 檔、放進 `/etc/systemd/system/`、重新載入 systemd，需要時也設成開機啟動。

<a id="前置條件"></a>

## 需要什麼

- Linux（systemd ≥ 240 的任意發行版，Ubuntu 20.04+、Debian 11+、Fedora 36+、RHEL 9+ 都行）。
- Python（只有 3.12 以上測過），裝好 `kohakuterrarium`，而且 `PATH` 裡找得到 `kt` 和 `kt-aio`：

  ```bash
  sudo pip install --break-system-packages kohakuterrarium
  # 或
  python3 -m venv /opt/kohakuterrarium
  /opt/kohakuterrarium/bin/pip install kohakuterrarium
  sudo ln -s /opt/kohakuterrarium/bin/kt /usr/local/bin/kt
  sudo ln -s /opt/kohakuterrarium/bin/kt-aio /usr/local/bin/kt-aio
  ```

- root 權限，因為要寫入 `/etc/systemd/system/` 和 `/etc/kohakuterrarium/`。

只想用自己的帳號跑 worker 時，這些都不需要：不加 `sudo` 跑 `kt service install --client`，就裝一個[登入時啟動](laboratory.md#登入時啟動-worker)的 worker。

KohakuTerrarium 也可以裝在你的家目錄，例如用一行指令安裝的就是。這時 `sudo` 找不到它，請寫完整路徑：`sudo ~/.local/bin/kt service install …`。別的使用者讀不到你的家目錄，所以這樣裝的服務用你的身分跑，沒有自己的使用者。

<a id="三種部署模式"></a>

## 三種方式

跟 Docker 的三種一樣，選一種。

<a id="模式-1aio"></a>

### 方式 1：AIO

一個服務跑 `kt-aio`，跟 AIO image 一樣：

```bash
sudo kt service install --all \
  --home-dir /var/lib/kohakuterrarium \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-all.service
sudo systemctl status kohakuterrarium-all.service
```

會寫兩個檔案：

- `/etc/systemd/system/kohakuterrarium-all.service`：服務的 unit 檔
- `/etc/kohakuterrarium/all.env`：`KT_HOST_TOKEN`

第二個檔案屬於 root，權限 `0600`。token 只寫在這裡，unit 檔和 process 參數裡都沒有。AIO 服務也會把 token 寫進自己的 log，以及自己資料夾裡的 `host-token`。

看看它是否正常：

```bash
curl http://localhost:8001/healthz
```

網頁只有這台電腦打得開。要讓別的電腦也能連，先設[登入](authentication.md)，再把 `KT_HTTP_HOST=0.0.0.0` 寫進 `/etc/kohakuterrarium/all.env`（方式 2 是 `host.env`），然後重新啟動服務。如果前面是同一台電腦上的反向代理，就不需要這樣做。worker 用的連接埠 `8100` 則是其他電腦本來就連得到，要有 token 才進得來。

<a id="模式-2host--同機-n-個-worker"></a>

### 方式 2：主機加上同一台電腦的幾個 worker

先裝主機的服務，再替每個 worker 裝一個。worker 的 unit 是範本（`@.service`），一份範本能開好幾個。

```bash
# 1. 安裝主機
sudo kt service install --host \
  --home-dir /var/lib/kohakuterrarium/host \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-host.service

# 2. 看安裝時產生的 token（也在 /etc/kohakuterrarium/host.env）
HOST_TOKEN=$(sudo grep KT_HOST_TOKEN /etc/kohakuterrarium/host.env | cut -d= -f2-)

# 3. 安裝兩個 worker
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

會寫這些檔案：

- `/etc/systemd/system/kohakuterrarium-host.service`
- `/etc/systemd/system/kohakuterrarium-client@.service`（範本）
- `/etc/kohakuterrarium/host.env`
- `/etc/kohakuterrarium/client.env`：所有 worker 共用的主機位址和 token

`client.env` 裡是 `KT_HOST_URL` 和 `KT_HOST_TOKEN`。用 `--client` 時，`--home-dir` 是上一層資料夾：每個 worker 的資料放在它底下以 worker 命名的資料夾。只想改某一個 worker 的變數，就自己建 `/etc/kohakuterrarium/client.<name>.env`，服務看到有這個檔就讀。

<a id="模式-3分散式host-在邊緣-vpsworker-在他處"></a>

### 方式 3：主機在雲端，worker 在別的地方

指令跟方式 2 一樣，只是在不同電腦上跑：雲端主機只裝 `--host`，放 worker 的電腦只裝 `--client`，並給它 `--host-url wss://your-host/lab` 和同一個 token。

主機的 `8001` 前面放 nginx；`8100` 要給網際網路連時也一樣，見[反向代理](deployment-reverse-proxy.md)。

<a id="強化範本自帶設定"></a>

## 安全設定

裝好的 unit 已經照 systemd 的建議限制服務能做的事：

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

`DynamicUser=yes` 是每次啟動給服務一個臨時使用者，`StateDirectory` 是它唯一能寫的資料夾（`/var/lib/kohakuterrarium-host`）。`--home-dir` 指的資料夾在 `/var/lib` 底下時也一樣；在別處的話，每次啟動時交給這個使用者，同樣能寫。再加上 `ProtectSystem=strict`，服務在這個資料夾以外什麼都不能寫，就算被攻破也改不了系統其他部分。

要改設定（例如用 `ReadWritePaths=` 加一個共用資料夾），用 `sudo systemctl edit kohakuterrarium-host.service`。不要直接改裝好的檔案，下次跑 `kt service install --host` 會蓋掉。

<a id="自訂渲染"></a>

## 只看檔案，不安裝

加 `--no-install`，檔案只寫到目前資料夾：

```bash
kt service install --host --no-install \
  --home-dir /var/lib/kohakuterrarium \
  --host-token TOKEN
cat ./kohakuterrarium-host.service
```

可以先看會寫什麼，或放進自己的設定庫，用 Ansible、Chef、Salt 發到每台電腦。

<a id="更換設定"></a>

## 換 token 或位址

用新的 token 或位址再跑一次 `kt service install`。執行中的服務要重啟才會用新的，指令會印在畫面上。沒有重新指定的 token、資料夾、位址和連接埠都照舊，`/etc/kohakuterrarium/` 裡你自己加的設定也會留著。例外是 2.2 寫的 `--host 0.0.0.0`：那是 2.2 的預設值，不會沿用，安裝時會告訴你。同一台電腦的所有 worker 共用 `client.env`：

```bash
sudo systemctl restart 'kohakuterrarium-client@*.service'
```

<a id="狀態--log"></a>

## 狀態和 log

```bash
sudo kt service status --host
sudo journalctl -u kohakuterrarium-host.service -f --output cat
```

`kt service status` 輸出的最後一行會寫誰打得開網頁。

`--output cat` 只顯示 KohakuTerrarium 自己寫的內容，不加 systemd 的欄位。寫進 log 前 [token 會先遮掉](../reference/cli.md)：`?token=...` 和 JSON 裡的 `"token"` 都看不到，所以可以放心把 `journalctl` 輸出交給幫你查問題的人。

## 解除安裝

```bash
sudo kt service uninstall --client --name worker-b
sudo kt service uninstall --client --name worker-a
sudo kt service uninstall --host
```

這些指令停掉服務、移除它的 unit 和 `/etc/kohakuterrarium/` 裡的檔案，並問你要不要連對話一起刪掉它的資料夾。worker 共用的 `@.service` 範本和 `client.env`，在移除最後一個 worker 時一起拿掉。

## 故障排除

- **`sudo: kt: command not found`** → root 的 `PATH` 裡沒有 `kt`。寫完整路徑（用 `which kt` 查），或照上面建 `/usr/local/bin/` 的連結。
- **服務以 `status=203/EXEC` 失敗** → 服務讀不到 `kt` 或它的 Python（例如裝在 `/root` 底下）。裝在所有使用者讀得到的地方。
- **`/healthz` 回 200，`/readyz` 超過 30 秒還是 503** → worker 要連的埠沒開。`journalctl -u kohakuterrarium-host -e` 看有沒有 `address already in use`，`8100` 可能被別的程式占了。
- **worker 連不上** → 看它的設定：`sudo cat /etc/kohakuterrarium/client.env`，以及你自己建的 `client.<name>.env`。位址和 token 要跟主機一樣，改完重啟 worker。

<a id="鎖定-api透過-systemd-credentials-啟用-auth"></a>

## 限制誰能用：用 systemd 給密碼檔

`packaging/systemd/` 裡有一份附加設定，加上後主機就要求 token 和登入：

```bash
sudo mkdir -p /etc/systemd/system/kohakuterrarium-host.service.d
sudo curl -fsSL -o /etc/systemd/system/kohakuterrarium-host.service.d/auth.conf \
    https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/packaging/systemd/auth-secrets.example.conf

# 放進密碼檔（屬於 root，權限 0400）。
sudo mkdir -p /etc/kohakuterrarium/credentials
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/host_token
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/admin_token

sudo systemctl daemon-reload
sudo systemctl restart kohakuterrarium-host
```

接著打開網頁：它會要主機 token，然後讓你建第一個管理員。也可以用指令，資料夾就是 `--home-dir` 指的那個：

```bash
sudo kt admin users add operator --role admin --home-dir /var/lib/kohakuterrarium/host
```

這份設定用 systemd 的 `LoadCredential=` 把密碼檔交給服務，KT 再從 `KT_AUTH_*_FILE` 知道檔案在哪。密碼不會出現在 `/proc/<pid>/environ`。

四層各是什麼、`kt admin` 的所有指令，見[登入與 token](authentication.md)。

## 延伸閱讀

- [登入與 token](authentication.md)：四層保護和 `kt admin` 指令。
- [用 Docker 部署](deployment-docker.md)：同樣三種方式，用 container。
- [反向代理與 TLS](deployment-reverse-proxy.md)：在 `8001`、`8100` 前面加上加密。
- [使用多台電腦](laboratory.md)：主機和 worker 怎麼用。
