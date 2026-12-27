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

这些包从 KT 3.0 起提供；winget 上的要等微软审核通过后才有。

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

开一个新终端就能找到 `kt`。它和[一行命令安装](terminal-commands.md)装的是同一个，只是在 Windows 的应用列表里多了一项。第二行装的是桌面应用，它也能带来这些命令：**设置 → 桌面应用 → 终端命令**。

## macOS

Apple 芯片：

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

<a id="更新与卸载"></a>

## 更新和卸载

`kt` 是哪个包管理器装的，就由哪个更新；Linux 上桌面应用也一样。`kt self-update` 和设置 → **版本与更新** 会告诉你有没有新版本、用哪条命令装。

winget 或 Homebrew 装的桌面应用，以及 winget 装的 `kt`，和发布页上的是同一个：它们[自己更新](app-update.md)，`winget upgrade` 或 `brew upgrade` 不会把它们退回旧版本。

| | 更新 | 卸载 |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

在后台运行的 KT 服务器，重启之前一直是旧版本。新版本装好后，它的网页会提示，并带一个重启按钮；在终端里则运行 `kt serve restart`。

用 winget 和 Homebrew 时，在重启之前不会出错：开着的服务器或 `kt` 在结束之前，一直保留自己那个版本的文件。apt 和 dnf 会直接替换正在运行的服务器的文件，所以重启之前有些功能可能出错。`pip`、`pipx` 和 `uv` 也一样。

桌面应用的安装程序会自己重启后台服务器。在应用的终端里开着的 KT，它也会一并关掉。

卸载前先运行 `kt self-uninstall`（`winget uninstall` 会自己运行它）：它去掉后台服务器、登录时启动项和 KT 下载过的东西，最后执行这张表里的命令。对话记录、设置和密钥仍留在 `~/.kohakuterrarium`；加 `--purge` 才一并删掉。[详细说明](terminal-commands.md#卸载-kt以后再回来)。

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

## 为其他包管理器打包 KT

这一节写给要为 AUR、Nix、Gentoo、Void 等制作 KT 包的人，例如拿我们的 `.deb` 重新打包。KT 靠一个文件知道自己是包管理器装的：`installed-by.json`，和 `python` 文件夹放在一起；`kt` 的在 `/usr/lib/kt`，桌面应用的在 `/usr/lib/KohakuTerrarium`。

```json
{"manager": "external", "package": "kt-bin"}
```

有了它，KT 就不会自己更新：它运行你的包带来的版本，并告诉用户，更新、修复和卸载都由外部的包管理器负责。没有这个文件，KT 会绕过你的包，在用户的主目录里自己更新。

| 字段 | 内容 |
|---|---|
| `manager` | `external`，或包管理器的名称，例如 `pacman`。只有 `apt`、`dnf`、`zypper`、`brew` 代表我们自己的包，会显示它们的命令，所以不要留着我们 `.deb` 里的 `apt` |
| `package` | 你的包名 |
| `name` | 可选：显示给用户看的包管理器名称 |
| `update`、`repair`、`remove` | 可选：更新、修复、卸载的命令。KT 只会显示，不会执行；`{package}` 会换成包名 |

如果没有一条命令适用于所有人，就不要写。用我们的 `.deb` 做的 `PKGBUILD` 可以这样写：

```sh
depends=(glibc ca-certificates)
options=('!strip' '!debug')
install=kt-bin.install
package() {
  bsdtar -xf data.tar.* -C "$pkgdir"
  bsdtar -xOf control.tar.* ./prerm > "$pkgdir/usr/lib/kt/before-removal"
  cat > "$pkgdir/usr/lib/kt/installed-by.json" <<'END'
{"manager": "external", "package": "kt-bin", "name": "pacman (AUR)", "remove": "sudo pacman -R {package}"}
END
}
```

旁边再放一个 `kt-bin.install`：

```sh
pre_remove() {
  sh /usr/lib/kt/before-removal remove
}
```

其他部分请保持原样：

- `installed-by.json`、`python`、`bootstrap`、`release` 要放在同一个文件夹里。`/usr/bin` 里的命令写着这个文件夹的路径；桌面应用必须放在 `/usr/lib/KohakuTerrarium`。
- 不要对程序做 strip（上面的 `!strip`；`makepkg` 默认会做），否则 KT 的 Python 无法启动。
- Python 文件都已经编译好，之后有没有改过，Python 不会检查。如果你修改了某个文件，请重新编译它，并把新的文件大小写进那个库的 `RECORD`，否则 `kt doctor` 会说它损坏了。
- 我们包里的 `prerm` 会结束后台的 KT 服务器，让它先存好对话记录。请在卸载包之前用参数 `remove` 运行它，更新时不要运行；`kt-bin.install` 做的就是这件事。

## 延伸阅读

- [快速开始](getting-started.md)：其他安装方式
- [应用更新](app-update.md)：没有包管理器时 KT 怎么更新自己
