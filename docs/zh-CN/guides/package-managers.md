---
title: 包管理器（apt、dnf、winget、Homebrew）
summary: 用 apt、dnf、winget 或 Homebrew 安装、更新、卸载 KohakuTerrarium，以及和其他安装方式有什么不同。
tags:
  - guides
  - install
  - update
---

# 包管理器

一共两个包。可以同时装，它们共用 `~/.kohakuterrarium` 里的对话记录和设置。

| 包 | 装到什么 |
|---|---|
| `kt` | `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` 这些命令，外加用 `kt serve` 打开的网页 |
| `kohakuterrarium` | [桌面应用](desktop-app.md) |

## Debian 和 Ubuntu

适用于 Ubuntu 22.04、Debian 12 及更新版本，x64 和 arm64。软件源添加一次即可：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium.sources
sudo apt update
```

然后装一个或两个：

```sh
sudo apt install kt
sudo apt install kohakuterrarium
```

## Fedora

x64 和 arm64。软件源添加一次即可：

```sh
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium.repo
```

```sh
sudo dnf install kt
sudo dnf install kohakuterrarium
```

第一次安装时，dnf 会列出给我们的包签名的密钥，问你是否接受。

## Windows

x64，只装给当前用户，不需要管理员权限：

```powershell
winget install KohakuLab.kt
winget install KohakuLab.KohakuTerrarium
```

装完开一个新终端，才能找到 `kt`。

## macOS

Apple 芯片：

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

<a id="更新与卸载"></a>

## 更新和卸载

`kt` 是哪个包管理器装的，就由哪个更新；Linux 上桌面应用也一样。`kt self-update` 和设置 → **版本与更新** 会告诉你有没有新版本、用哪条命令装。

winget 或 Homebrew 装的桌面应用和发布页上的是同一个：它[自己更新](app-update.md)，`winget upgrade` 或 `brew upgrade` 不会把它退回旧版本。

| | 更新 | 卸载 |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

用 apt、dnf 或 Homebrew 安装的，后台运行着的 KT 服务器在更新后仍是启动时的旧版本：运行一下 `kt serve restart`。

用 winget 的，更新 `KohakuLab.kt` 之前要先让 KT 退出：关掉终端里开着的每一个 `kt`，再运行 `kt serve stop`，更新完用 `kt serve start` 启动回来。`winget upgrade --all` 也是如此。只要还有 KT 在运行，winget 就替换不了它的文件：它会报“Access is denied”停下来，`kt` 命令也没了。这时在 PowerShell 里结束还在运行的进程，再更新一次即可，对话记录和设置不受影响：

```powershell
Get-Process | Where-Object Path -like "*KohakuLab.kt*" | Stop-Process
winget upgrade --id KohakuLab.kt
```

桌面应用不需要这些操作：它的安装程序会自己结束后台服务器，并重新启动它。在应用的终端里开着的 KT，它也会一并关掉。

卸载前先运行 `kt self-uninstall`：它去掉后台服务器、登录时启动项和 KT 下载过的东西，最后执行这张表里的命令。对话记录、设置和密钥仍留在 `~/.kohakuterrarium`；加 `--purge` 才一并删掉。[详细说明](terminal-commands.md#卸载-kt以后再回来)。

从发布页下载的 `.deb` 或 `.rpm` 也能用。在你添加上面的软件源之前没有东西会更新它；添加只要一条命令，之后 KT 随系统一起更新。包不会自己添加软件源：`kt self-update` 和设置 → **版本与更新** 会给出这条命令。

KT 2 的桌面应用把更新下来的版本放在你的主目录里。改用 apt 或 dnf 装 KT 之后，这些副本就不再使用：设置 → **文件** → **KT 的旧版本** 显示它们占多大，并可以删除。

旧版本可以按版本号安装，例如 `sudo apt install --allow-downgrades kt=3.0.0` 或 `sudo dnf downgrade kt-3.0.0`。软件源保留最新的五个版本。

<a id="每日构建版"></a>

## 每日构建（Nightly）

apt 和 dnf 还有一个提供每日构建的软件源。用它替换上面那个：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium-nightly.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium-nightly.sources
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium-nightly.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium-nightly.repo
```

## KT 装了两份时

[一行命令安装](terminal-commands.md)会把它自己的 `kt` 放进你的主目录。如果同时还装了包，终端运行的是 PATH 里排在前面的那个。`kt --version` 和 `kt doctor` 会列出找到的每一个 `kt` 以及各自怎么删。

## 延伸阅读

- [快速开始](getting-started.md)：其他安装方式
- [应用更新](app-update.md)：没有包管理器时 KT 怎么更新自己
