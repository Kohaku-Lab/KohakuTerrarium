---
title: 用 systemd 部署
summary: 用 `kt service install` 把 KohakuTerrarium 装成 Linux 的系统服务，开机就运行。
tags:
  - guides
  - deployment
  - systemd
  - linux
---

# systemd 部署

不想用 Docker 的 Linux 主机，可以把 KohakuTerrarium 装成 systemd 服务。`kt service` 会写好 unit 文件、放进 `/etc/systemd/system/`、重新加载 systemd，需要时也设成开机启动。

<a id="前置条件"></a>

## 需要什么

- Linux（systemd ≥ 240 的任意发行版，Ubuntu 20.04+、Debian 11+、Fedora 36+、RHEL 9+ 均可）。
- Python（只有 Python 3.12 以上经过测试），装好 `kohakuterrarium`，而且 `PATH` 里找得到 `kt` 和 `kt-aio`：

  ```bash
  sudo pip install --break-system-packages kohakuterrarium
  # 或
  python3 -m venv /opt/kohakuterrarium
  /opt/kohakuterrarium/bin/pip install kohakuterrarium
  sudo ln -s /opt/kohakuterrarium/bin/kt /usr/local/bin/kt
  sudo ln -s /opt/kohakuterrarium/bin/kt-aio /usr/local/bin/kt-aio
  ```

- root 权限，因为要写入 `/etc/systemd/system/` 和 `/etc/kohakuterrarium/`。

只想用自己的用户运行 worker 时，这些都不需要：不加 `sudo` 运行 `kt service install --client`，就会装一个[登录时启动](laboratory.md#登录时启动工作节点)的 worker。

KohakuTerrarium 也可以装在你自己的家目录里，例如用一行命令安装时就是这样。这时 `sudo` 找不到它，请写完整路径：`sudo ~/.local/bin/kt service install …`。别的用户读不到你的家目录，所以这样装的服务会用你的身分运行，没有自己的用户。

<a id="三种部署模式"></a>

## 三种方式

和 Docker 的三种一样，选一种就好。

<a id="模式-1aio"></a>

### 方式 1：AIO

一个服务，运行 `kt-aio`，和 AIO 镜像相同：

```bash
sudo kt service install --all \
  --home-dir /var/lib/kohakuterrarium \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-all.service
sudo systemctl status kohakuterrarium-all.service
```

会写入两个文件：

- `/etc/systemd/system/kohakuterrarium-all.service`：服务的 unit 文件
- `/etc/kohakuterrarium/all.env`：`KT_HOST_TOKEN`

第二个文件属于 root，权限是 `0600`。令牌只写在这里，unit 文件和进程的参数里都没有。AIO 服务还会把令牌写进自己的日志，以及自己文件夹里的 `host-token`。

看看它是否正常：

```bash
curl http://localhost:8001/healthz
```

<a id="模式-2host--同机-n-个-worker"></a>

### 方式 2：主机加上同一台电脑的几个 worker

先装主机的服务，再为每个 worker 装一个。worker 的 unit 是模板（`@.service`），一份模板可以开好几个。

```bash
# 1. 安装主机
sudo kt service install --host \
  --home-dir /var/lib/kohakuterrarium/host \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-host.service

# 2. 看安装时生成的令牌（也在 /etc/kohakuterrarium/host.env）
HOST_TOKEN=$(sudo grep KT_HOST_TOKEN /etc/kohakuterrarium/host.env | cut -d= -f2-)

# 3. 安装两个 worker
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

会写入这些文件：

- `/etc/systemd/system/kohakuterrarium-host.service`
- `/etc/systemd/system/kohakuterrarium-client@.service`（模板）
- `/etc/kohakuterrarium/host.env`
- `/etc/kohakuterrarium/client.env`：所有 worker 共用的主机地址和令牌

`client.env` 里是 `KT_HOST_URL` 和 `KT_HOST_TOKEN`。用 `--client` 时，`--home-dir` 是上一层的文件夹：每个 worker 的数据放在它下面、以 worker 命名的文件夹里。只想改某一个 worker 的变量，就自己创建 `/etc/kohakuterrarium/client.<name>.env`，有这个文件时服务会读它。

<a id="模式-3分布式host-在边缘-vpsworker-在别处"></a>

### 方式 3：主机在云端，worker 在别的地方

命令和方式 2 一样，只是在不同的机器上运行：云端主机只装 `--host`，放 worker 的机器只装 `--client`，并给它 `--host-url wss://your-host/lab` 和同一个令牌。

主机的 `8001` 前面放 nginx，`8100` 要让互联网连到时也一样，见[反向代理](deployment-reverse-proxy.md)。

<a id="加固模板自带的设置"></a>

## 安全设置

装好的 unit 已经照 systemd 的建议限制了服务能做的事：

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

`DynamicUser=yes` 表示每次启动时给服务一个暂时的用户，`StateDirectory` 是它唯一能写的文件夹（`/var/lib/kohakuterrarium-host`）。用 `--home-dir` 指定的文件夹在 `/var/lib` 下面时也是这样；在别处的话，每次启动时会交给这个用户，同样可以写。再加上 `ProtectSystem=strict`，服务在这个文件夹以外什么都不能写，就算被人攻破也改不了系统的其他部分。

要改设置，例如用 `ReadWritePaths=` 加一个共用的文件夹，请用 `sudo systemctl edit kohakuterrarium-host.service`。不要直接改装好的文件，下次运行 `kt service install --host` 会盖掉。

<a id="自定义渲染"></a>

## 只看文件，不安装

加上 `--no-install`，文件只会写到目前的文件夹：

```bash
kt service install --host --no-install \
  --home-dir /var/lib/kohakuterrarium \
  --host-token TOKEN
cat ./kohakuterrarium-host.service
```

可以先看看会写什么，或把文件放进你自己的设置库，用 Ansible、Chef、Salt 发到每台机器。

<a id="更换设置"></a>

## 换令牌或地址

用新的令牌或地址再运行一次 `kt service install`。运行中的服务要重新启动才会用新的，命令会印在画面上。同一台电脑的所有 worker 共用 `client.env`：

```bash
sudo systemctl restart 'kohakuterrarium-client@*.service'
```

<a id="状态--日志"></a>

## 状态和日志

```bash
sudo systemctl status kohakuterrarium-host.service
sudo journalctl -u kohakuterrarium-host.service -f --output cat
```

`--output cat` 只显示 KohakuTerrarium 自己写的内容，不加上 systemd 的字段。写进日志之前，[令牌会先遮住](../reference/cli.md)：`?token=...` 和 JSON 里的 `"token"` 都看不到内容，所以可以放心把 `journalctl` 的输出交给帮你找问题的人。

## 卸载

```bash
sudo kt service uninstall --client --name worker-b
sudo kt service uninstall --client --name worker-a
sudo kt service uninstall --host
```

这些命令会停止服务，移除它的 unit 和 `/etc/kohakuterrarium/` 里的文件，并问你要不要连同对话一起移除它的文件夹。worker 共用的 `@.service` 模板和 `client.env`，在移除最后一个 worker 时一起移除。

## 故障排查

- **`sudo: kt: command not found`** → root 的 `PATH` 里没有 `kt`。写完整路径（用 `which kt` 查），或照上面创建 `/usr/local/bin/` 的链接。
- **服务以 `status=203/EXEC` 失败** → 服务读不到 `kt` 或它的 Python，例如装在 `/root` 下面。请装在所有用户都读得到的地方。
- **`/healthz` 回 200，`/readyz` 超过 30 秒还是 503** → worker 要连的端口没有打开。用 `journalctl -u kohakuterrarium-host -e` 看有没有 `address already in use`，`8100` 可能被别的程序用了。
- **worker 连不上** → 看它的设置：`sudo cat /etc/kohakuterrarium/client.env`，以及你自己创建的 `client.<name>.env`。地址和令牌要和主机的一样，改完请重新启动 worker。

<a id="锁定-api通过-systemd-credentials-启用-auth"></a>

## 限制谁能使用：用 systemd 提供密码档

`packaging/systemd/` 里有一份附加设置，加上之后，主机就要求令牌和登录：

```bash
sudo mkdir -p /etc/systemd/system/kohakuterrarium-host.service.d
sudo curl -fsSL -o /etc/systemd/system/kohakuterrarium-host.service.d/auth.conf \
    https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/packaging/systemd/auth-secrets.example.conf

# 放进密码文件（属于 root，权限 0400）。
sudo mkdir -p /etc/kohakuterrarium/credentials
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/host_token
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/admin_token

sudo systemctl daemon-reload
sudo systemctl restart kohakuterrarium-host
```

接着打开网页：它会要求主机令牌，然后让你创建第一个管理员。也可以用命令，文件夹就是 `--home-dir` 指定的那个：

```bash
sudo kt admin users add operator --role admin --home-dir /var/lib/kohakuterrarium/host
```

这份设置用 systemd 的 `LoadCredential=` 把密码档交给服务，KT 再从 `KT_AUTH_*_FILE` 知道文件在哪里。密码不会出现在 `/proc/<pid>/environ` 里。

四层各是什么、`kt admin` 的所有命令，见[登录与令牌](authentication.md)。

## 另请参阅

- [登录与令牌](authentication.md)：四层保护和 `kt admin` 命令。
- [用 Docker 部署](deployment-docker.md)：同样三种方式，用容器。
- [反向代理与 TLS](deployment-reverse-proxy.md)：在 `8001`、`8100` 前面加上加密。
- [使用多台机器](laboratory.md)：主机和 worker 怎么用。
