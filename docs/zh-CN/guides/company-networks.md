---
title: 公司与学校网络
summary: 在网络代理后面、网络用自己的证书、连不上外网，或主目录在网络共享上时怎么用 KT。
tags:
  - guides
  - install
  - network
---

# 公司与学校网络

KT 直接用系统的网络代理和证书，这类网络大多什么都不用设。这一页是给剩下的情况看的。

`kt doctor` 会告诉你 KT 发现了什么：“互联网连接”那一行写着正在用的网络代理；检查结果下面列出互联网上哪些地方连不到，为什么连不到。

<a id="代理"></a>

## 网络代理

KT 按这个顺序找网络代理：

1. 环境变量：`HTTPS_PROXY`、`HTTP_PROXY`、`ALL_PROXY`。`NO_PROXY` 写哪些目标不走网络代理：主机、域名（含它下面的所有子域名），或 `10.0.0.0/8` 这样的网段，用逗号分隔。
2. 系统设置：Windows（公司下发的设置脚本也算）、macOS，或用 GNOME 设置的 Linux 桌面。

KT 下载和请求的所有东西都走这条路，它启动的 `git`、`pip`、`uv`、MCP 服务器和 Agent 也一样。访问本机永远不经过网络代理。

`socks5://` 地址也能用，这时域名由网络代理解析。

**网络代理要用户名和密码**：写进地址里，特殊字符用 `%` 编码（`@` 写成 `%40`）：

```sh
export HTTPS_PROXY=http://name:password@proxy.example:3128
```

```powershell
$env:HTTPS_PROXY = "http://name:password@proxy.example:3128"
```

这样设的变量只在当前终端有效。要让新开的终端也有，把这一行写进 shell 启动时读取的文件（`~/.profile`、`~/.zshrc`）；Windows 上写进你账号的环境变量。一行安装会告诉你哪些还没保存下来。

一行安装读的是同一个变量。在 Windows 上，它还会用你的 Windows 账号登录系统设置里的网络代理。

**网络代理要用你的 Windows 账号**（NTLM、Kerberos）：在你电脑上跑一个替你登录的小工具，比如 Px 或 Cntlm，再把 `HTTPS_PROXY` 指向它。

## 证书

有些网络会解开加密连接，再用它自己的证书重新加密。KT 除了认公开证书，系统认的证书它也认。所以 IT 部门给你的证书文件，应该装进系统的证书库：

| 系统 | 做法 |
|---|---|
| Windows | 打开文件，选“安装证书”，放进“受信任的根证书颁发机构”。只给自己的账号装不需要管理员 |
| macOS | 在“钥匙串访问”里添加，并设为“始终信任” |
| Debian、Ubuntu | 把 `.crt` 复制到 `/usr/local/share/ca-certificates/`，再执行 `sudo update-ca-certificates` |
| Fedora | 复制到 `/etc/pki/ca-trust/source/anchors/`，再执行 `sudo update-ca-trust` |

没有权限做这些时，可以用 `SSL_CERT_FILE` 指定一个文件，里面放所有要信任的证书。这样 KT 就只认这些证书，并让它启动的程序也只认这些。文件必须是 PEM 格式，即以 `-----BEGIN CERTIFICATE-----` 开头的文本。所以除非这个网络会解开每一个连接，否则这个文件里还得包含公开证书。

## 网络拦下的地址

很多网络会用自己的页面替换掉不允许访问的网站。这时 KT 会说“这个网络不让 KT 连到 …”。让网络管理员放行这些地址：

| 地址 | 谁要用 |
|---|---|
| `github.com`、`*.githubusercontent.com` | 安装、更新、扩展包的资源库，以及扩展包本身 |
| `pypi.org`、`files.pythonhosted.org` | KT 的扩展包需要的 Python 包 |
| 你的供应商的地址，比如 `api.openai.com` | 模型 |
| `auth.openai.com`、`chatgpt.com` | 用 ChatGPT 登录，以及它的模型 |

<a id="镜像以及没有直接的互联网"></a>

## 镜像源，以及连不上外网

只能访问内网地址时，KT 可以全部从内网取：

| 内容 | 设置 |
|---|---|
| 一行安装 | `KT_INSTALL_BASE`：存放某个版本发布文件的文件夹地址 |
| 更新 | 安装时用 `KT_FEED_URL`，或在设置里填自定义镜像，见[应用更新](app-update.md#自定义更新源镜像--离线服务器) |
| Python 包，包括[浏览器](browser.md)要用的 | `PIP_INDEX_URL` 或 pip 设置里的 `index-url`；用 uv 时是 `UV_DEFAULT_INDEX` |
| KT 的扩展包 | `KT_MARKETPLACE_SOURCES`：见[扩展包](packages.md)；git 的 `insteadOf` 把 GitHub 的地址转到你们自己的服务器 |
| 浏览器用的 Chromium | `PLAYWRIGHT_DOWNLOAD_HOST` |
| [贴纸](stickers.md) | `KT_STICKERS_URL` |
| [在这台电脑上听写](voice.md)的模型 | 模型用 `HF_ENDPOINT`；运行模型的程序跟 Python 包从同一个地方下载 |
| 用 npm 安装的程序 | npm 自己的 `registry` 设置 |
| 内网里的模型 | 填了自定义地址的供应商：见[模型与密钥](models-and-keys.md)。设了网络代理时，`NO_PROXY` 要写上它的主机 |

`kt doctor` 检查的是你设置的镜像，不是被它们替代的原地址。

git 的 `insteadOf` 例如：

```sh
git config --global url."https://git.example/mirror/".insteadOf https://github.com/
```

<a id="主文件夹在网络共享上"></a>

## 主目录在网络共享上

KT 的文件夹可以放在 NFS 或 SMB 共享上。在那种位置，它写数据库时不用预写日志（WAL），对话的索引和搜索数据则放在本机，因为这些可以重新生成。

Linux 上的 SMB 共享必须带 `nobrl` 选项挂载。不带的话，共享无法给文件加锁，KT 的数据库用不了，错误信息里会说明。改不了挂载方式时，把文件夹放到本机：

```sh
export KT_CONFIG_DIR=/var/tmp/$USER/kohakuterrarium
```

同一个对话，一次只在一台电脑上用。

## 没有管理员权限

一行安装、虚拟环境里的 `pip`，以及[桌面应用](desktop-app.md)的 `.exe`，都只装到你自己的目录里。

<a id="不经过代理的部分"></a>

## 不经过网络代理的部分

- 网络代理的自动发现（WPAD），以及 macOS 和 Linux 上的设置脚本。这些情况请设 `HTTPS_PROXY`。
- `ssh` 协议的 git 地址。改用 `https` 地址。
- [在外面使用](use-from-outside.md)用的 Cloudflare 隧道，它需要能直连 7844 端口。
- [历史搜索](history-search.md)从 Hugging Face 下载模型时，只认环境变量，或 Windows、macOS 设置里直接填的网络代理。
