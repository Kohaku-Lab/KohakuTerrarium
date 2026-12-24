---
title: 包管理器（apt、dnf、winget、Homebrew）
summary: 用 apt、dnf、winget 或 Homebrew 安装、更新与卸载 KohakuTerrarium，以及和其他安装方式的区别。
tags:
  - guides
  - install
  - update
---

# 包管理器

有两个包，可以同时安装，并共享 `~/.kohakuterrarium` 里的会话与设置。

| 包 | 内容 |
|---|---|
| `kt` | `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` 命令，以及用 `kt serve` 打开的网页 |
| `kohakuterrarium` | [桌面应用](desktop-app.md) |

## Debian 与 Ubuntu

适用于 Ubuntu 22.04、Debian 12 或更新版本，x64 与 arm64。先添加软件源，只需要做一次：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium.sources
sudo apt update
```

再安装其中一个，或两个都装：

```sh
sudo apt install kt
sudo apt install kohakuterrarium
```

## Fedora

适用于 x64 与 arm64。先添加软件源，只需要做一次：

```sh
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium.repo
```

```sh
sudo dnf install kt
sudo dnf install kohakuterrarium
```

第一次安装时，dnf 会显示我们用来签名的密钥，并询问是否接受。

## Windows

适用于 x64，只装给当前用户，不需要管理员权限：

```powershell
winget install KohakuLab.kt
winget install KohakuLab.KohakuTerrarium
```

装完请打开一个新的终端，才找得到 `kt`。

## macOS

适用于 Apple 芯片：

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

## 更新与卸载

`kt` 用哪个包管理器安装，就由它更新；Linux 上的桌面应用也一样。`kt self-update` 与 设置 → **版本与更新** 会告诉你有没有新版本，以及该运行哪一行命令。

用 winget 或 Homebrew 安装的桌面应用和发布页面上的是同一个，会[自己更新](app-update.md)；`winget upgrade` 与 `brew upgrade` 不会把它换回较旧的版本。

| | 更新 | 卸载 |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

在后台运行的 KT 服务器会继续使用启动时的版本：更新后请运行 `kt serve restart`。

请先运行 `kt self-uninstall`：它会移除后台服务器、登录启动和 KT 下载的东西，最后给出这张表里的命令。会话、设置与密钥留在 `~/.kohakuterrarium`；加上 `--purge` 会连它们一起删除。[详细说明](terminal-commands.md#卸载-kt以后再回来)。

从发布页面下载的 `.deb` 或 `.rpm` 也能用，但要先添加上面的软件源，才会得到更新。只需一条命令，之后 KT 就会随系统一起更新。包不会自己添加软件源：`kt self-update` 与设置 → **版本与更新** 会显示这条命令。

KT 2 的桌面应用把更新放在你的主目录里。改由 apt 或 dnf 安装之后，这些副本就不再使用了：设置 → **文件** → **KT 的旧副本** 会显示它们的大小，并可以删除。

可以用版本号安装较旧的版本，例如 `sudo apt install --allow-downgrades kt=3.0.0` 或 `sudo dnf downgrade kt-3.0.0`。软件源会保留最新的五个版本。

## 每日构建版

apt 与 dnf 也有每日构建版的软件源，请用它代替上面的软件源：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium-nightly.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium-nightly.sources
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium-nightly.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium-nightly.repo
```

## KT 装了两份的时候

[一行安装](terminal-commands.md)会把自己的 `kt` 放在你的主目录。如果同时也装了包，终端会运行 PATH 里排在前面的那一个。`kt --version` 与 `kt doctor` 会列出找到的每一个 `kt`，以及各自的卸载方式。

## 延伸阅读

- [快速开始](getting-started.md)：其他安装方式
- [应用更新](app-update.md)：不通过包管理器时，KT 怎么更新自己
