---
title: 套件管理工具（apt、dnf、winget、Homebrew）
summary: 用 apt、dnf、winget 或 Homebrew 安裝、更新與移除 KohakuTerrarium，以及和其他安裝方式的差別。
tags:
  - guides
  - install
  - update
---

# 套件管理工具

有兩個套件，可以同時安裝，並共用 `~/.kohakuterrarium` 裡的工作階段與設定。

| 套件 | 內容 |
|---|---|
| `kt` | `kt`、`kt-ui`、`kt-cli`、`kt-tui`、`kt-link` 指令，以及用 `kt serve` 開啟的網頁 |
| `kohakuterrarium` | [桌面應用程式](desktop-app.md) |

## Debian 與 Ubuntu

適用於 Ubuntu 22.04、Debian 12 或更新版本，x64 與 arm64。先加入來源，只需要做一次：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium.sources
sudo apt update
```

再安裝其中一個，或兩個都裝：

```sh
sudo apt install kt
sudo apt install kohakuterrarium
```

## Fedora

適用於 x64 與 arm64。先加入來源，只需要做一次：

```sh
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium.repo
```

```sh
sudo dnf install kt
sudo dnf install kohakuterrarium
```

第一次安裝時，dnf 會顯示我們用來簽署套件的金鑰，並詢問是否接受。

## Windows

適用於 x64，只裝給目前的使用者，不需要系統管理員權限：

```powershell
winget install KohakuLab.kt
winget install KohakuLab.KohakuTerrarium
```

裝完請開一個新的終端機，才找得到 `kt`。

## macOS

適用於 Apple 晶片：

```sh
brew install kohaku-lab/tap/kt
brew install --cask kohaku-lab/tap/kohakuterrarium
```

## 更新與移除

`kt` 用哪個套件管理工具安裝，就由它更新；Linux 上的桌面應用程式也一樣。`kt self-update` 與 設定 → **版本與更新** 會告訴你有沒有新版本，以及該執行哪一行指令。

用 winget 或 Homebrew 安裝的桌面應用程式和發佈頁面上的是同一個，會[自己更新](app-update.md)；`winget upgrade` 與 `brew upgrade` 不會把它換回較舊的版本。

| | 更新 | 移除 |
|---|---|---|
| apt | `sudo apt update && sudo apt install --only-upgrade kt` | `sudo apt remove kt` |
| dnf | `sudo dnf upgrade --refresh kt` | `sudo dnf remove kt` |
| winget | `winget upgrade --id KohakuLab.kt` | `winget uninstall --id KohakuLab.kt` |
| Homebrew | `brew update && brew upgrade kt` | `brew uninstall kt` |

在背景執行的 KT 伺服器會繼續使用啟動時的版本：更新後請執行 `kt serve restart`。

請先執行 `kt self-uninstall`：它會移除背景伺服器、登入啟動和 KT 下載的東西，最後寫出這張表裡的指令。工作階段、設定與金鑰留在 `~/.kohakuterrarium`；加上 `--purge` 會連它們一起移除。[詳細說明](terminal-commands.md#移除-kt以後再回來)。

從發佈頁面下載的 `.deb` 或 `.rpm` 也能用，但要先加入上面的來源，才會得到更新。只需要一個指令，之後 KT 就會跟著系統一起更新。套件不會自己加入來源：`kt self-update` 與設定 → **版本與更新** 會顯示這個指令。

KT 2 的桌面應用程式把更新放在你的家目錄裡。改由 apt 或 dnf 安裝之後，這些副本就不再使用了：設定 → **檔案** → **KT 的舊版本** 會顯示它們的大小，並可以刪除。

可以用版本號安裝較舊的版本，例如 `sudo apt install --allow-downgrades kt=3.0.0` 或 `sudo dnf downgrade kt-3.0.0`。來源會保留最新的五個版本。

## 每日建置版

apt 與 dnf 也有每日建置版的來源，請用它取代上面的來源：

```sh
sudo curl -fsSLo /etc/apt/sources.list.d/kohakuterrarium-nightly.sources https://terrarium.kohaku-lab.org/apt/kohakuterrarium-nightly.sources
sudo curl -fsSLo /etc/yum.repos.d/kohakuterrarium-nightly.repo https://terrarium.kohaku-lab.org/rpm/kohakuterrarium-nightly.repo
```

## KT 裝了兩份的時候

[一行安裝](terminal-commands.md)會把自己的 `kt` 放在你的家目錄。如果同時也裝了套件，終端機會執行 PATH 裡排在前面的那一個。`kt --version` 與 `kt doctor` 會列出找到的每一個 `kt`，以及各自的移除方式。

## 延伸閱讀

- [快速開始](getting-started.md)：其他安裝方式
- [應用更新](app-update.md)：不透過套件管理工具時，KT 怎麼更新自己
