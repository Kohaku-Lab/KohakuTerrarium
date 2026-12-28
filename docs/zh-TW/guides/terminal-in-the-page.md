---
title: 網頁裡的終端機
summary: 聊天旁邊開一個真正的 shell，位置在生物的工作資料夾，跑在生物工作的那台電腦、伺服器或容器上。
tags:
  - guides
  - interface
  - terminal
---

# 網頁裡的終端機

聊天旁邊給你自己用的 shell，開在生物工作的資料夾：跑它寫的測試、看 `git log`、把它做好的伺服器啟動起來。

<img class="when-light" src="../../en/pictures/terminal-light.webp#gh-light-mode-only" alt="左邊是團隊的聊天，右邊是開在生物 Lead 資料夾裡的終端機" width="800">
<img class="when-dark" src="../../en/pictures/terminal-dark.webp#gh-dark-mode-only" alt="左邊是團隊的聊天，右邊是開在生物 Lead 資料夾裡的終端機" width="800">

## 怎麼打開

按[浮動面板](conversation.md#the-dock)的 `···` → **終端機**，或按 `Ctrl+K` 打 *terminal*。團隊的話，用上面的選單挑要開誰的資料夾。

用的是你帳號的 shell，Windows 上是 PowerShell。顏色、寬字元、連結，以及 `vim`、`htop` 這類全螢幕程式都能用。

## 跑在哪裡

跟著生物走：這台電腦、[另一台電腦](laboratory.md)，或 [SSH 伺服器、容器](work-elsewhere.md)。KT 就在那裡、那個資料夾開 shell。

這個 shell 是你專用的。你在裡面打的東西生物看不到；要讓它知道的，貼到聊天裡，或用 `@` 指名檔案。

## 按鍵

- 游標在終端機裡時，按鍵都給它，包括 `Ctrl` 加數字。按一下 `Ctrl+Alt` 再放開，按鍵就交還給網頁。
- 手機和平板上，`Esc`、`Tab`、`Ctrl+C` 和方向鍵做成按鈕排在下面。
- shell 結束後，按**連線**開一個新的。

[限定只能用某些資料夾](authentication.md)的帳號沒有終端機。

## 延伸閱讀

- [終端機介面](ktui.md)：在終端機裡用 KT。
- [工作區](workspace.md)
