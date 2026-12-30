---
title: 下载不动时
summary: GitHub、PyPI 或其他来源连不上或很慢（例如在中国大陆）时 KT 会怎么做，以及怎么自己选下载来源。
tags:
  - guides
  - install
  - network
---

# 下载不动时

有些地方连不上 GitHub、PyPI 或 Google 的服务器，或者速度只有每秒几 KB。这时 KT 会自己换一个地方下载。如果这些来源在你的网络上都很快，一切照旧，也不会多访问任何地方。

有代理可用的话，KT 会按系统的设置走代理，不用改这一页的任何东西，见[公司与学校网络](company-networks.md)。

`kt doctor` 会测量各个来源，告诉你哪些慢：

```sh
kt doctor
```

## KT 自己会做的事

1. 先访问官方来源。
2. 六秒内没有响应，或每秒不到 100 KB 时，KT 会测量它知道的其他来源。有明显更快的就换过去，从文件断开的地方接着下载。
3. 它会记住当前网络适合哪个来源，一天内都从那里开始。换到别的网络，又会从官方来源开始。

| 下载什么 | 其他来源 |
|---|---|
| Python 库，包括浏览器、图片、声音和语音用的 | 华为云、阿里云、腾讯云、清华大学（TUNA）的 PyPI 镜像站 |
| [浏览器](browser.md)用的 Chromium、给其他电脑用的 Python | npmmirror |
| 新版本列表、扩展包市场和里面的扩展包、安装脚本、贴纸、模型价格 | KT 自己的网站 `terrarium.kohaku-lab.org` |
| 语音模型 Whisper large v3 turbo | ModelScope（魔搭） |

**选 `automatic` 时，镜像站没法偷改文件。** KT 会用官方或自己网站上的 SHA-256 校验镜像站发来的文件。对不上的就丢掉，换别的地方下载。列表本身没有这种数字可以校验，所以只从 GitHub 或 KT 自己的网站获取；较旧的列表也不会让版本倒退。`pip` 自己查找的库，由 KT 的网站转发 PyPI 的列表和校验值，文件则来自镜像站。镜像站自己的列表，只有你选了 `china` 才会用。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 选文件从哪里下载 | 设置 → **版本与更新** → **下载来源** | `ctrl+k` → **下载来源** | `kt config downloads set kind <automatic\|official\|china>` |
| 自己指定网址 | 同一张卡片 → **自己指定的网址** | | `kt config downloads set own <https://START/=https://MIRROR/>` |
| 看每个来源有多快 | | | `kt doctor` |

## 自己选来源

| 选项 | 作用 |
|---|---|
| `automatic` | 就是上面说的方式 |
| `official` | 只用官方来源，再慢也不换 |
| `china` | 先用中国大陆的镜像站，最后才用官方来源 |

只想在当前终端生效时：

```sh
export KT_DOWNLOAD_SOURCES=china
```

设置了环境变量时，以它为准。

### 自己指定的网址

想用 KT 不知道的镜像站，就写明它替代哪个网址。凡是以那个网址开头的下载，都会先访问它，`git` 也一样：

```sh
kt config downloads set own https://github.com/=https://mirror.example/github/
```

可以一次写多个，用空格隔开；在网页上则是一行一个。你指定的镜像站也会提供列表，所以请只填信得过的。

你给 `pip` 或 `uv` 配过镜像源（index）的话，不管 KT 用的是哪一个，所有库都从那里下载，不会再访问别的地方。完全不能访问外网时要设置哪些东西，见[公司与学校网络](company-networks.md)。

## 连不上 GitHub 时怎么安装

一行命令安装会自动找能用的来源：Python 来自 npmmirror，KT 和它的库来自 PyPI 的镜像站，列表和校验值来自 KT 自己的网站。设置 `KT_DOWNLOAD_SOURCES=china` 就不用先等 GitHub：

```sh
export KT_DOWNLOAD_SOURCES=china
curl -fsSL https://terrarium.kohaku-lab.org/install.sh | sh
```

```powershell
$env:KT_DOWNLOAD_SOURCES = "china"
irm https://terrarium.kohaku-lab.org/install.ps1 | iex
```

有 Python 3.10 以上的话，也可以用 `pip` 安装：

```sh
pip install -i https://terrarium.kohaku-lab.org/get/pypi/huawei/ kohakuterrarium
```

这样 KT 本身来自它自己的网站，新版本一发布就有；它的库则来自华为云的镜像站。两者都会核对 PyPI 的校验值。想用别的镜像站，把 `huawei` 换成 `aliyun`、`tencent` 或 `tuna`。它们收到新库的时间更晚，有时差好几个小时，这时 `pip` 会对其中一个报 `404`。

KT 本身就带了几只生物，所以装好之后不用再下载什么就能启动 `kt`。

## 没有其他来源的东西

- **语音模型 Qwen3-ASR 和 Breeze** 只放在 Hugging Face。`HF_ENDPOINT` 可以指定镜像站，但目前知道的几个都会把大文件跳转回 Hugging Face。请改用 Whisper large v3 turbo，或交给[云端服务听写](voice.md)，这台电脑上就不需要模型。
- **桌面应用，以及 apt、dnf、winget、Homebrew 的软件包**都放在 GitHub。
- **Docker 镜像**放在 GitHub 的 `ghcr.io`。
- **其他公司的程序**，例如 Claude Code，KT 不会代为下载，请按它们自己的说明安装。
- **直接用 Git 网址安装、市场里没有的扩展包**，只能从那个网址下载。
- **模型本身。** 请用你那里连得到的供应商，见[模型与密钥](models-and-keys.md)。
