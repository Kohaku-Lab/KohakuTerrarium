---
title: KT 在哪裡跑
summary: KT 能跑在哪些電腦上、生物能在哪裡工作、你從哪裡連它：網頁、應用程式、終端機、VS Code、手機、聊天軟體、script 或另一個 agent。
tags:
  - guides
  - install
  - remote
---

# KT 在哪裡跑

一個 KT 跑在你的一台電腦上。它的生物在那裡工作，也能到別的地方工作：伺服器上、container 裡、第二台電腦上、自己的螢幕上。下面每一種裝置和程式都連得到同一批對話，而且可以同時用好幾個。

| 你從這裡連 | KT 跑在 | 生物工作的地方 |
|---|---|---|
| 瀏覽器、桌面應用程式、終端機、VS Code | Windows、macOS、Linux | 那台電腦的某個資料夾 |
| 手機、平板 | 伺服器、Docker 裡 | 透過 SSH 連的伺服器上、container 裡 |
| Discord、Telegram、QQ | Android 手機 | 其他裝了 KT 的電腦上，合成一個團隊 |
| script、HTTP、Python | | 桌面上、Windows 或 Mac 的程式裡、Android 手機上 |
| Claude Code、Codex、ChatGPT 和其他 agent | | 瀏覽器裡 |

每一欄的項目都能自由搭配：KT 在你桌上的電腦，生物在伺服器上工作，你用手機回答它。

## 跑 KT 的電腦

| 系統 | 安裝方式 |
|---|---|
| Windows x64 | [一行指令](terminal-commands.md#用一行指令安裝)、[桌面應用程式](desktop-app.md)（`.exe`、`.msi`）、[winget](package-managers.md#windows)、pip |
| macOS 11 以上、Apple 晶片 | 一行指令、桌面應用程式（`.dmg`）、[Homebrew](package-managers.md#macos)、pip |
| Linux x64 和 arm64，glibc 2.28 以上 | 一行指令、桌面應用程式（`.AppImage`、`.deb`、`.rpm`）、[apt](package-managers.md#debian-與-ubuntu)、[dnf](package-managers.md#fedora)、pip |
| Intel 的 Mac、Alpine Linux | [pip、pipx 或 uv](terminal-commands.md#改用-pippipx-或-uv)，Python 3.10 以上 |
| Docker，amd64 和 arm64 | [全部包在一起的 image，或主機和 worker 分開](deployment-docker.md) |
| Android 8 以上 | [App](use-from-outside.md#android-app)：KT 跑在手機上，或打開你電腦上的網頁 |

每一種的對話、設定和套件都在同一個資料夾 `~/.kohakuterrarium`，可以[整個複製到另一台電腦](back-up-and-move.md)。不開視窗時，KT 可以當[背景伺服器](serving.md#kt-serve)繼續跑（能設成登入時啟動），或留在桌面應用程式的[系統匣](desktop-app.md#系統匣和提醒)裡。

## 生物在哪裡工作

| 地點 | 那邊需要什麼 | 怎麼做 |
|---|---|---|
| 跑 KT 那台電腦的資料夾 | 什麼都不用 | 在**新對話**裡選，或在那個資料夾裡打 `kt` |
| 透過 SSH 連的伺服器 | 你的 SSH 登入；KT 和金鑰留在這裡 | 新對話的**在哪裡工作**、`/at`、`kt run --at`（[說明](work-elsewhere.md)） |
| 這台電腦上的 container | Docker | 同上；KT 替你開一個 |
| 沒有 SSH，或在路由器後面的電腦 | 在那邊貼一行指令 | 同上，選**自己連過來的電腦** |
| 你的另一台電腦，手機也行 | KT | [設定 → **電腦**](laboratory.md)：同一隊的生物分散在好幾台電腦上 |
| 有視窗的程式 | 背景裡的 Windows 或 macOS 程式、Linux 桌面、Android 手機、第二個 Windows 座位 | 設定 → **電腦和瀏覽器**（[說明](computer-use.md)） |
| 網站 | KT 保留的瀏覽器，裡面有你的登入 | 同一頁（[說明](browser.md)） |

「地點」只放一隻生物的工具要用的東西。加入的「電腦」放的是整隻生物，也可以有自己的模型和登入。[什麼時候用哪一種](work-elsewhere.md#地點和多台電腦的差別)。

## 你從哪裡連

| 從哪裡 | 怎麼開始 |
|---|---|
| 瀏覽器：Chrome 或 Edge 97、Firefox 104、Safari 16.4 以上 | `kt web` 或 `kt serve start`；網頁在 `http://127.0.0.1:8001` |
| [桌面應用程式](desktop-app.md) | 打開它 |
| [終端機](ktui.md) | `kt`；對話跑在伺服器上時用 [`kt attach`](terminal-commands.md#關掉終端機後還繼續的對話)，在別台電腦上也行 |
| [VS Code](vscode.md) | 裝擴充功能 **KohakuTerrarium**：網頁就在程式碼旁邊 |
| [手機或平板](use-from-outside.md) | 設定 → **手機與遠端**：掃 code、核對數字 |
| [Discord、Telegram 或 QQ](gems.md#在-discord-裡) | 把 bot 接到一隻 Gems |
| [用講的](voice.md) | 每個訊息框都有麥克風 |
| [script 或 CI](scripts.md) | `kt run --task "…"`，有 `--json` 和 exit code |
| [你自己的程式](programmatic-usage.md) | Python，或 [HTTP 和 WebSocket](../reference/http.md) |
| [Claude Code、Codex、agy 或其他 agent](connect-agents.md) | 把 `kt link invite` 給的文字貼給它 |
| [ChatGPT、Claude 或其他 MCP client](use-from-outside.md#讓-agent-使用這台電腦) | 設定 → **手機與遠端** → **agent**，或 `kt mcp-serve` |

從別的網路連進來，可以用臨時網址、你自己的網域或 ngrok，每一種 KT 都能幫你設好（[連線方式](use-from-outside.md#連線方式)）。在讓別人連得到你的 KT 之前，先[設登入](authentication.md)。

## 延伸閱讀

- [終端機指令](terminal-commands.md)：安裝、更新、移除。
- [使用多台電腦](laboratory.md)：一個團隊跨好幾台電腦。
- [用伺服器提供 KT](serving.md)：啟動和停止伺服器。
- [公司網路](company-networks.md)和[下載](downloads.md)：proxy、鏡像站、連不到 GitHub 的時候。
