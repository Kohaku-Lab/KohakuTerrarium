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

裝完開一個新的終端機才找得到 `kt`。

## macOS

適用 Apple 晶片：

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

## 更新和移除

`kt` 用哪個套件管理工具裝的，就用它更新；Linux 上的桌面應用程式也是。`kt self-update` 和「設定」→ **版本與更新** 會告訴你有沒有新版本、要下哪一行指令。

用 winget 或 Homebrew 裝的桌面應用程式和發佈頁面上的是同一個，會[自己更新](app-update.md)；`winget upgrade` 和 `brew upgrade` 不會把它換回舊版。

| | 更新 | 移除 |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

用 apt、dnf 或 Homebrew 安裝的話，背景執行中的 KT 伺服器更新後仍是啟動時的舊版本，請跑 `kt serve restart`。

用 winget 的話，更新 `KohakuLab.kt` 之前要先把 KT 結束掉：關掉終端機裡開著的每一個 `kt`，再跑 `kt serve stop`，更新完用 `kt serve start` 開回來。`winget upgrade --all` 也一樣。只要還有 KT 在執行，winget 就換不掉它的檔案，會停在「Access is denied」，而且 `kt` 指令會整個不見。遇到這種情況，在 PowerShell 裡把還在跑的結束掉，再更新一次就好，對話紀錄和設定不受影響：

```powershell
Get-Process | Where-Object Path -like "*KohakuLab.kt*" | Stop-Process
winget upgrade --id KohakuLab.kt
```

桌面應用程式不用做這些事：它的安裝程式會自己結束背景伺服器，之後再啟動。在應用程式的終端機裡開著的 KT，它也會一併關掉。

移除前請先跑 `kt self-uninstall`：它會移除背景伺服器、登入啟動和 KT 下載的東西，最後列出這張表裡的指令。對話紀錄、設定和金鑰留在 `~/.kohakuterrarium`；加 `--purge` 連它們一起刪。[詳細說明](terminal-commands.md#移除-kt以後再回來)。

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
