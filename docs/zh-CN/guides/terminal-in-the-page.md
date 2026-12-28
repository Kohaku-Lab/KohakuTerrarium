---
title: 页面里的终端
summary: 聊天旁边一个真正的 shell，开在生物的工作目录里；生物在哪台电脑、服务器或容器上干活，它就开在哪里。
tags:
  - guides
  - interface
  - terminal
---

# 页面里的终端

聊天旁边给你自己用的 shell，开在生物干活的文件夹里：跑一下它写的测试、看看 `git log`、启动它搭好的服务。

<img class="when-light" src="../../en/pictures/terminal-light.webp#gh-light-mode-only" alt="左边是团队的聊天，右边是开在生物 Lead 工作目录里的终端" width="800">
<img class="when-dark" src="../../en/pictures/terminal-dark.webp#gh-dark-mode-only" alt="左边是团队的聊天，右边是开在生物 Lead 工作目录里的终端" width="800">

## 打开

在[浮动面板](conversation.md#the-dock)里点 `···` → **终端**，或者按 `Ctrl+K` 搜*终端*。团队里可以在终端顶部的菜单里选开在谁的文件夹。

用的是你账号的 shell，Windows 上是 PowerShell。颜色、宽字符、链接，以及 `vim`、`htop` 这类全屏程序都能正常用。

## 开在哪里

生物在哪里干活就开在哪里：这台电脑、另一台[机器](laboratory.md)，或者 [SSH 服务器、容器](work-elsewhere.md)。KT 在那边的那个文件夹里打开 shell。

这个终端是你一个人的。里面敲的东西生物看不到；想让它知道的，粘到聊天里，或者用 `@` 指定文件。

## 按键

- 焦点在终端里时按键都归终端，包括 `Ctrl` 加数字。按一下 `Ctrl+Alt` 再松开，按键就交还给页面。
- 手机和平板上，终端下方有 `Esc`、`Tab`、`Ctrl+C` 和方向键的按钮。
- 原来的 shell 结束后，点**连接**开一个新的。

[限定了文件夹的账号](authentication.md)没有终端。

## 相关页面

- [终端界面](ktui.md)：整个 KT 在终端里用。
- [工作区](workspace.md)
