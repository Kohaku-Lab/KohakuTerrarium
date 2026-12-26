---
title: 用 systemd 部署
summary: 用自带的 `kt service install` 命令，把 KohakuTerrarium 装成 systemd 服务。
tags:
  - guides
  - deployment
  - systemd
  - linux
---

# 用 systemd 部署

有些 Linux 主机上用 Docker 太重了，KohakuTerrarium 为此带了可以直接安装的 systemd unit。`kt service` 子命令用包里的模板生成 unit 文件，装进 `/etc/systemd/system/`，可以顺手设成开机启动，然后重新加载 systemd。

<a id="前置条件"></a>

## 需要什么

- Linux（任何用 systemd ≥ 240 的发行版：Ubuntu 20.04+、Debian 11+、Fedora 36+、RHEL 9+ 都行）。
- 一个 Python 环境（只测试过 Python 3.12 及以上），装了 `kohakuterrarium` 包，`PATH` 里能找到 `kt` 和 `kt-aio` 两个命令。wheel 可以装到系统里，也可以装进一个在 `PATH` 上的 venv：

  ```bash
  sudo pip install --break-system-packages kohakuterrarium
  # OR
  python3 -m venv /opt/kohakuterrarium
  /opt/kohakuterrarium/bin/pip install kohakuterrarium
  sudo ln -s /opt/kohakuterrarium/bin/kt /usr/local/bin/kt
  sudo ln -s /opt/kohakuterrarium/bin/kt-aio /usr/local/bin/kt-aio
  ```

- 安装和卸载要用 root，因为要写 `/etc/systemd/system/` 和 `/etc/kohakuterrarium/`。

如果 worker 就用你自己的用户来跑，这些都用不着：不加 `sudo` 运行 `kt service install --client`，装出来的 worker 会[在你登录时启动](laboratory.md#登录时自动启动-worker)。

KohakuTerrarium 也可能装在你自己的主目录里，比如用一行命令安装之后。这种情况下 `sudo` 找不到它，要写完整路径：`sudo ~/.local/bin/kt service install …`。别的用户读不了你的主目录，所以这样装出来的服务以你的身份运行，不会另建一个专用用户。

<a id="三种部署模式"></a>

## 三种部署方式，和 Docker 指南对应

Docker 的三种部署方式这里同样适用：AIO、主机加 worker、分开部署。选一种。

<a id="模式-1aio"></a>

### 方式 1：AIO

一个服务跑 `kt-aio`，相当于 AIO 的 Docker 镜像：

```bash
sudo kt service install --all \
  --home-dir /var/lib/kohakuterrarium \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-all.service
sudo systemctl status kohakuterrarium-all.service
```

安装时会写这两个文件：

- `/etc/systemd/system/kohakuterrarium-all.service`：unit 文件
- `/etc/kohakuterrarium/all.env`：`KT_HOST_TOKEN`

第二个文件归 root 所有，权限是 `0600`。Token 只放在这里，unit 文件里和进程参数里都没有。AIO 服务还会把 Token 写进自己的日志，以及它文件夹里的 `host-token`。

用健康检查接口确认一下：

```bash
curl http://localhost:8001/healthz
```

网页只有这台电脑能打开。要让别的电脑也能连，先设置[登录](authentication.md)，再把 `KT_HTTP_HOST=0.0.0.0` 写进 `/etc/kohakuterrarium/all.env`（方式 2 是 `host.env`），然后重新启动服务。前面有同一台机器上的反向代理时，不需要这样做。worker 用的端口 `8100` 其他机器连得到，要有 Token 才能进来。

<a id="模式-2host--同机-n-个-worker"></a>

### 方式 2：同一台机器上跑主机和几个 worker

主机的 unit 装一次，然后每个 worker 装一个 client 实例。client 的 unit 是实例模板（`@.service`）：一份模板，开多个实例。

```bash
# 1. Install the host unit.
sudo kt service install --host \
  --home-dir /var/lib/kohakuterrarium/host \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-host.service

# 2. Note the token the installer used (also in /etc/kohakuterrarium/host.env).
HOST_TOKEN=$(sudo grep KT_HOST_TOKEN /etc/kohakuterrarium/host.env | cut -d= -f2-)

# 3. Install two worker instances.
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

安装时会写这些文件：

- `/etc/systemd/system/kohakuterrarium-host.service`
- `/etc/systemd/system/kohakuterrarium-client@.service`（模板）
- `/etc/kohakuterrarium/host.env`
- `/etc/kohakuterrarium/client.env`：所有 worker 共用（主机地址和 Token）

`client.env` 里是 `KT_HOST_URL` 和 `KT_HOST_TOKEN`。装 `--client` 时，`--home-dir` 指的是上一级目录：每个 worker 的主目录是它下面和 worker 同名的那个文件夹。想只给某一个 worker 改变量，自己建一个 `/etc/kohakuterrarium/client.<name>.env`，这个文件存在时 unit 会读它。

<a id="模式-3分布式host-在边缘-vpsworker-在别处"></a>

### 方式 3：分开部署（主机在边缘 VPS，worker 在别处）

命令和方式 2 一样，只是分在不同机器上执行。主机那台 VPS 只装 `--host` unit；每台 worker 机器只装 `--client` 实例，带上 `--host-url wss://your-host/lab` 和共用的 Token。

主机的 `8001` 端口（如果 Lab WebSocket 也直接对外，还有 `8100`）前面放一个 nginx，见[反向代理指南](deployment-reverse-proxy.md)。

<a id="加固模板自带的设置"></a>

## 安全加固：模板里已经做了什么

自带的 unit 模板默认就按 systemd 的最佳实践做了加固：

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

`DynamicUser=yes` 在服务启动时分配一个临时 UID；`StateDirectory` 就是这个用户可写的主目录（`/var/lib/kohakuterrarium-host`）。用 `--home-dir` 指定的文件夹如果在 `/var/lib` 下面，也是同样的处理；在别处的文件夹，每次启动时会交给这个 UID，同样可写。再加上 `ProtectSystem=strict`，服务除了自己的状态目录，文件系统上哪儿都写不了。就算它被攻破，也改不动系统的其他部分。

需要放宽时（比如加一行 `ReadWritePaths=` 给共享数据目录），用 `sudo systemctl edit kohakuterrarium-host.service`。不要直接改安装时写出的文件，下次运行 `kt service install --host` 会把你的修改覆盖掉。

<a id="自定义渲染"></a>

## 自己改生成的 unit

加上 `--no-install`，unit 和它的 env 文件只写到当前目录，别的什么都不动：

```bash
kt service install --host --no-install \
  --home-dir /var/lib/kohakuterrarium \
  --host-token TOKEN
cat ./kohakuterrarium-host.service
```

这样可以先看看会写出什么，再把文件放进你自己的配置管理仓库，用 Ansible、Chef 或 Salt 下发，不用在每台机器上跑一遍安装。

<a id="更换设置"></a>

## 换设置

换一个 Token 或地址，再运行一次 `kt service install`，新设置就写进去了。正在运行的服务要重启后才用新的，重启命令会打印出来。没有重新指定的 Token、文件夹、地址和端口都保持原样，你自己加在 `/etc/kohakuterrarium/` 里的设置也会留着。例外是 2.2 写的 `--host 0.0.0.0`：那是 2.2 的默认值，不会沿用，安装时会告诉你。同一台机器上的所有 worker 共用 `client.env`：

```bash
sudo systemctl restart 'kohakuterrarium-client@*.service'
```

<a id="状态--日志"></a>

## 状态和日志

```bash
sudo kt service status --host
sudo journalctl -u kohakuterrarium-host.service -f --output cat
```

`kt service status` 最后一行会说谁能打开网页。

`--output cat` 去掉 systemd 给每行加的元数据，KohakuTerrarium 的日志按原样显示。写进 journal 之前，[Token 过滤器](../reference/cli.md)会把 `?token=...` 查询串和 JSON 里的 `"token"` 键都打码，所以排查问题时可以放心把 `journalctl` 的输出发给别人。

## 卸载

```bash
sudo kt service uninstall --client --name worker-b
sudo kt service uninstall --client --name worker-a
sudo kt service uninstall --host
```

每条命令停掉服务，删掉它的 unit 和它在 `/etc/kohakuterrarium/` 里的文件，并问你要不要把存着对话记录的文件夹也删掉。worker 共用的 `@.service` 模板和 `client.env`，跟最后一个 worker 一起删。

<a id="故障排查"></a>

## 排查问题

- **`sudo: kt: command not found`** → root 的 `PATH` 里没有 `kt`。写完整路径（`which kt` 能查到），或者按上面的做法链接到 `/usr/local/bin/`。
- **unit 启动失败，`status=203/EXEC`** → 服务可能读不到 `kt` 或它用的 Python，比如其中一个装在 `/root` 下面。两个都装到所有用户可读的位置。
- **`/healthz` 返回 200，但 `/readyz` 超过 30 秒还是 503** → Lab 传输层没绑定上。用 `journalctl -u kohakuterrarium-host -e` 查有没有 `address already in use`，端口 `8100` 可能被占了。
- **worker 实例连不上** → 检查每个实例的配置：`sudo cat /etc/kohakuterrarium/client.env`，如果建过 `client.<name>.env` 也一起看。Token 和地址必须和主机一致，改完重启 worker。

<a id="锁定-api通过-systemd-credentials-启用-auth"></a>

## 给 API 上锁：通过 systemd credentials 打开 `[auth]`

`packaging/systemd/` 下有一个传入认证密钥的 drop-in 配置，任何主机 unit 装上它就锁住了：

```bash
sudo mkdir -p /etc/systemd/system/kohakuterrarium-host.service.d
sudo curl -fsSL -o /etc/systemd/system/kohakuterrarium-host.service.d/auth.conf \
    https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/packaging/systemd/auth-secrets.example.conf

# Provision credential files (root-owned, mode 0400).
sudo mkdir -p /etc/kohakuterrarium/credentials
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/host_token
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/admin_token

sudo systemctl daemon-reload
sudo systemctl restart kohakuterrarium-host
```

然后打开网页：它先要主机 Token，再让你创建第一个管理员。命令行也能做同样的事，文件夹就用 `--home-dir` 指定的那个：

```bash
sudo kt admin users add operator --role admin --home-dir /var/lib/kohakuterrarium/host
```

这个 drop-in 用的是 systemd 的 `LoadCredential=` 指令：密钥被载入 unit 运行时的凭据目录（`%d/...`），再通过 `KT_AUTH_*_FILE` 环境变量告诉 KT。它们不会出现在 `/proc/<pid>/environ` 里。

完整的四层认证模型和所有 `kt admin` 子命令，见[登录与 Token](authentication.md)。

## 另请参阅

- [登录与 Token](authentication.md)：四层认证模型和管理员用的 `kt admin` 命令。
- [用 Docker 部署](deployment-docker.md)：这三种方式的容器版。
- [反向代理与 TLS](deployment-reverse-proxy.md)：在 `8001`、`8100` 前面终结 TLS。
- [使用多台机器](laboratory.md)：unit 跑起来之后，lab-host 和 lab-client 这两个角色做什么。
