---
title: 套件管理工具（apt、dnf、winget、Homebrew）
summary: 用 apt、dnf、winget 或 Homebrew 安裝、更新、移除 KohakuTerrarium，以及和其他安裝方式差在哪。
tags:
  - guides
  - install
  - update
---

# 套件管理工具

有兩個套件，可以一起裝，共用 `~/.kohakuterrarium` 裡的對話紀錄和設定。

這些套件從 KT 3.0 開始提供；winget 要等微軟審核通過才有。

| 套件 | 內容 |
|---|---|
| `kt` | `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` 指令，以及用 `kt serve` 打開的網頁 |
| `kohakuterrarium` | [桌面應用程式](desktop-app.md) |

## Debian 與 Ubuntu

適用 Ubuntu 22.04、Debian 12 或更新版本，x64 和 arm64。先加來源，只要做一次：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium.sources
sudo apt update
```

接著裝其中一個，或兩個都裝：

```sh
sudo apt install kt
sudo apt install kohakuterrarium
```

## Fedora

適用 x64 和 arm64。先加來源，只要做一次：

```sh
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium.repo
```

```sh
sudo dnf install kt
sudo dnf install kohakuterrarium
```

第一次安裝時，dnf 會顯示我們簽套件用的金鑰，問你要不要接受。

## Windows

適用 x64，只裝給目前使用者，不用管理員權限：

```powershell
winget install KohakuLab.kt
winget install KohakuLab.KohakuTerrarium
```

裝完開一個新的終端機就找得到 `kt`。它和[一行指令安裝](terminal-commands.md)裝的是同一套，只是 Windows 的應用程式清單裡多一個項目。第二行裝的是桌面應用程式，它也能提供這些指令：「設定」→ **桌面應用程式** → **終端機指令**。

## macOS

適用 Apple 晶片：

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

## 更新和移除

`kt` 用哪個套件管理工具裝的，就用它更新；Linux 上的桌面應用程式也是。`kt self-update` 和「設定」→ **版本與更新** 會告訴你有沒有新版本、要下哪一行指令。

用 winget 或 Homebrew 裝的桌面應用程式，以及用 winget 裝的 `kt`，和發佈頁面上的是同一個，會[自己更新](app-update.md)；`winget upgrade` 和 `brew upgrade` 不會把它們換回舊版。

| | 更新 | 移除 |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

在背景執行的 KT 伺服器，重新啟動之前都還是舊版本。新版本裝好後，它的頁面會告訴你，並提供重新啟動的按鈕；在終端機裡則是 `kt serve restart`。

用 winget 和 Homebrew 的話，在那之前不會有東西壞掉：開著的伺服器或 `kt` 會一直用它那個版本的檔案，直到結束。apt 和 dnf 會換掉執行中伺服器的檔案，所以在你重新啟動之前，有些功能可能會失敗。`pip`、`pipx` 和 `uv` 也一樣。

桌面應用程式的安裝程式會自己重新啟動背景伺服器，也會關掉在應用程式終端機裡開著的 KT。

移除前請先跑 `kt self-uninstall`（`winget uninstall` 會自己做這件事）：它會移除背景伺服器、登入啟動和 KT 下載的東西，最後列出這張表裡的指令。對話紀錄、設定和金鑰留在 `~/.kohakuterrarium`；加 `--purge` 連它們一起刪。[詳細說明](terminal-commands.md#移除-kt以後再回來)。

發佈頁面下載的 `.deb` 或 `.rpm` 也能用，但要先加上面的來源才會收到更新。只要一行指令，之後 KT 就跟著系統一起更新。套件不會自己加來源：`kt self-update` 和「設定」→ **版本與更新** 會顯示這行指令。

KT 2 的桌面應用程式把更新放在你的家目錄。改用 apt 或 dnf 安裝後，那些副本不再使用：「設定」→ **檔案** → **KT 的舊版本** 會顯示它們多大，也可以刪掉。

用版本號可以裝舊版，例如 `sudo apt install --allow-downgrades kt=3.0.0` 或 `sudo dnf downgrade kt-3.0.0`。來源保留最新的五個版本。

## 每日建置版

apt 和 dnf 也有每日建置版來源，用它取代上面的來源：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium-nightly.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium-nightly.sources
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium-nightly.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium-nightly.repo
```

## 裝了兩份 KT 時

[一行指令安裝](terminal-commands.md)會把它自己的 `kt` 放在你的家目錄。如果也裝了套件，終端機執行 PATH 裡排前面的那個。`kt --version` 和 `kt doctor` 會列出找到的每一個 `kt`，以及各自怎麼移除。

## 延伸閱讀

- [快速開始](getting-started.md)：其他安裝方式
- [應用程式更新](app-update.md)：沒透過套件管理工具時，KT 怎麼自己更新
