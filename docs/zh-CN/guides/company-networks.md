---
title: 公司与学校网络
summary: 在代理后面、网络有自己的证书、没有直接的互联网，或主文件夹在网络共享上时使用 KT。
tags:
  - guides
  - install
  - network
---

# 公司与学校网络

KT 会使用系统的代理与证书，多数这类网络不需要任何设置。这一页给其余的情况。

`kt doctor` 会说明 KT 找到了什么：“通往互联网”那一行写出使用中的代理，检查结果下面列出互联网上哪些地方连不到，以及原因。

## 代理

KT 按这个顺序寻找代理：

1. 环境变量 `HTTPS_PROXY`、`HTTP_PROXY`、`ALL_PROXY`。`NO_PROXY` 写出不经过代理的对象，用逗号分隔：主机、域名（包括它下面的全部），或 `10.0.0.0/8` 这样的网段。
2. 系统的设置：Windows（也包括公司的设置脚本）、macOS，或使用 GNOME 设置的 Linux 桌面。

KT 下载和询问的一切都走这条路，它启动的 `git`、`pip`、`uv`、MCP 服务器与外面的 Agent 也一样。连到这台电脑自己时从不经过代理。

`socks5://` 地址也可以用，这时由代理查询主机名。

**需要用户名和密码的代理**：写进地址里，特殊字符用 `%` 编码（`@` 是 `%40`）：

```sh
export HTTPS_PROXY=http://name:password@proxy.example:3128
```

```powershell
$env:HTTPS_PROXY = "http://name:password@proxy.example:3128"
```

这样设置的变量只在这个终端里有效。要让新的终端也有，把这一行写进 shell 启动时读的文件（`~/.profile`、`~/.zshrc`），在 Windows 上则写进你账号的环境变量。一行安装会说出哪些还没有保存。

一行安装也用同一个变量。在 Windows 上，它还会用你的 Windows 账号登录系统设置的代理。

**需要 Windows 账号的代理**（NTLM、Kerberos）：在电脑上运行一个替你登录的小程序，例如 Px 或 Cntlm，再把 `HTTPS_PROXY` 指向它。

## 证书

有些网络会打开加密连接，再用自己的证书重新加密。除了公开的证书，KT 也接受系统所接受的证书，所以 IT 部门给的证书文件应该放进系统的证书库：

| 系统 | 做法 |
|---|---|
| Windows | 打开文件，选“安装证书”，放进“受信任的根证书颁发机构”。只为自己的账号安装不需要管理员 |
| macOS | 加进“钥匙串访问”，并设为“始终信任” |
| Debian、Ubuntu | 把 `.crt` 复制到 `/usr/local/share/ca-certificates/`，再运行 `sudo update-ca-certificates` |
| Fedora | 复制到 `/etc/pki/ca-trust/source/anchors/`，再运行 `sudo update-ca-trust` |

没有权限这样做时，`SSL_CERT_FILE` 可以指定一个文件，里面是所有要接受的证书。KT 就只接受这些，并让它启动的程序也这样做。这个文件必须是 PEM 格式：以 `-----BEGIN CERTIFICATE-----` 开头的文本。所以除非网络会打开每一个连接，否则这个文件也要包含公开的证书。

## 网络拦下的地址

许多网络对不允许的网站会改为显示自己的页面。KT 这时会说“这个网络不让 KT 连到 …”。管理网络的人可以放行这些地址：

| 地址 | 谁需要它 |
|---|---|
| `github.com`、`*.githubusercontent.com` | 安装、更新、包库，以及包本身 |
| `pypi.org`、`files.pythonhosted.org` | KT 的包所需要的 Python 包 |
| 供应商的地址，例如 `api.openai.com` | 模型 |
| `auth.openai.com`、`chatgpt.com` | 用 ChatGPT 登录，以及它的模型 |

## 镜像，以及没有直接的互联网

只能连到内部地址时，KT 可以全部从那里取得：

| 内容 | 设置 |
|---|---|
| 一行安装 | `KT_INSTALL_BASE`：放着发布文件的文件夹地址 |
| 更新 | 安装时的 `KT_FEED_URL`，或“设置 > 版本与更新”里的自定义地址，见[应用更新](app-update.md) |
| Python 包，也包括[浏览器](browser.md)用的 | `PIP_INDEX_URL` 或 pip 设置里的 `index-url`；使用 uv 时是 `UV_DEFAULT_INDEX` |
| KT 的包 | `KT_MARKETPLACE_SOURCES`，见[包](packages.md)；git 的 `insteadOf` 把 GitHub 的地址转到你们自己的服务器 |
| 浏览器用的 Chromium | `PLAYWRIGHT_DOWNLOAD_HOST` |
| [贴纸](stickers.md) | `KT_STICKERS_URL` |
| 用 npm 安装的程序 | npm 自己的 `registry` 设置 |
| 内部网络里的模型 | 有自己地址的供应商，见[模型与密钥](models-and-keys.md)。设了代理时，`NO_PROXY` 要写上它的主机 |

`kt doctor` 询问的是你设置的镜像，而不是它们所代替的地址。

git 的 `insteadOf` 例如：

```sh
git config --global url."https://git.example/mirror/".insteadOf https://github.com/
```

## 主文件夹在网络共享上

KT 的文件夹可以放在 NFS 或 SMB 共享上。在那里它写数据库时不用预写日志（WAL），会话的索引与搜索数据则放在这台电脑上，因为它们可以重新生成。

Linux 上的 SMB 共享必须用 `nobrl` 选项挂载。没有它，共享就无法锁定文件，KT 的数据库不能用，错误信息会说明这一点。不能改挂载方式时，把文件夹放在这台电脑上：

```sh
export KT_CONFIG_DIR=/var/tmp/$USER/kohakuterrarium
```

同一个会话一次只在一台电脑上使用。

## 没有管理员权限

一行安装、虚拟环境里的 `pip`，以及[桌面应用](desktop-app.md)的 `.exe`，都只装进你自己的文件夹。

## 不经过代理的部分

- 自动检测代理（WPAD），以及 macOS 与 Linux 上的设置脚本：请在那里设置 `HTTPS_PROXY`。
- `ssh` 的 git 地址：请用 `https` 的地址。
- [从外面使用](use-from-outside.md)的 Cloudflare 隧道，它需要直接连到 7844 端口。
- [历史搜索](history-search.md)从 Hugging Face 取得的模型只认环境变量，或 Windows、macOS 设置里直接写出的代理。
