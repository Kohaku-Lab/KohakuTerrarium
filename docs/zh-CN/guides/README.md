---
title: 使用指南
summary: "用 KohakuTerrarium 做具体的事：页面和应用、生物和团队、对话、终端、服务器，以及自己动手做扩展。"
tags:
  - guides
  - overview
---

# 使用指南

一页讲一件事怎么做。想一页看全有什么：[KT 里有什么](../whats-in-kt.md)。
想从头一步步跟着做：[教程](../tutorials/README.md)。想弄懂为什么这样运作：[概念](../concepts/README.md)。要查每个字段和命令行选项：
[参考](../reference/README.md)。

## 从这里开始

- [快速开始](getting-started.md)：安装、连接模型、交给它第一个任务。
- [各种安装和设置方式](setting-up.md)：所有安装方式、设置时会问什么，以及 KT 启动不了怎么办。
- [KT 能在哪里运行](where-it-runs.md)：装在哪些电脑上、生物在哪里干活、你从哪里访问。
- [模型与密钥](models-and-keys.md)：订阅、密钥、自己电脑上的模型，默认用哪个。
- [改东西前先询问](asking-before-changes.md)：生物运行命令或改文件之前，要不要先问你。
- [从 2.2 到 3.0](from-2-to-3.md)：为 2.2 写的扩展包、生物或程序，作者要改哪些地方。

## 页面和应用

- [认识界面](interface.md)：左侧列表、标签页、`Ctrl+K` 搜索、首页实验室。
- [聊天](conversation.md)：发消息、它干活时接着指挥、撤销一轮、分支、两个并排、命令。
- [把文件交给生物](giving-files.md)：图片、文档、声音和视频，模型各能拿到什么。
- [语音](voice.md)：对着输入框说话，让回答读出来。
- [贴纸](stickers.md)：发贴纸、让 Gems 用贴纸回你、做一套自己的贴纸包。
- [频道聊天室](channel-rooms.md)：在一个聊天室里和整个团队说话。
- [关系图](graph.md)：把团队画成图，边干活边改接线。
- [工作区](workspace.md)：文件、编辑器、生物改过的地方、就某几行提问。
- [页面里的终端](terminal-in-the-page.md)：开在生物工作目录里的 shell，在它所在的机器上。
- [等你决定](proposals.md)：批准、提问、选择和做完的活，汇在一张清单里。
- [画布和珍珠](canvas.md)：生物做出的网页、文档、图片和视频。
- [Studio：养一只生物](raising-creatures.md)：靠聊天做出一只生物，试一试，改它的组成部分。
- [检查器和保存的对话](inspector.md)：时间线上的每一轮、费用、搜索、比较；状态和调试。
- [在手机和平板上用 KT](phone-and-tablet.md)：拇指就能操作的同一个 KT。
- [设置](settings.md)：每一个分区，以及哪些只跟着某台设备。
- [按键和读屏软件](keyboard.md)：页面上的全部快捷键。

## 不用盯着的活

- [Gems](gems.md)：照看你整个 KT、会自己醒来的生物。
- [目标和自己往下干的活](goal.md)：一件要让生物跨很多轮一直做、直到达成目标的工作。
- [电脑操作](computer-use.md)：给生物用的屏幕：Linux、Windows、macOS、Android。
- [浏览器](browser.md)：给生物一个真正的浏览器，用你给它的登录状态。
- [在服务器或容器里工作](work-elsewhere.md)：生物在这边，命令和文件在那边。

## 团队

- [生态瓶](terrariums.md)：几只生物组成一个团队：频道、交接线、配方。
- [一只生物分化成两只](become-two.md)：第二只知道第一只知道的一切。
- [连接 Claude Code、Codex、agy 等](connect-agents.md)：放进团队、放进对话，或者让它管理 KT。
- [共生者](symbionts.md)：用 `kt-link` 把 KT 外面的 Agent 请进来。
- [外部生物](external-creatures.md)：把另一个 Agent 程序当生物运行。

## 对话、费用和维护

- [对话与继续](sessions.md)：生物为什么停了、继续、项目、压缩、搬走对话。
- [历史搜索](history-search.md)：按词或按语义找回说过的话。
- [费用](cost.md)：一个对话花了多少，怎么省着花。
- [把副本送给别人](give-a-copy.md)：把一个对话或一颗珍珠发给另一个账号。
- [备份与搬家](back-up-and-move.md)：复制 KT、换新电脑、处理挪了地方的文件夹。
- [应用更新](app-update.md)：桌面应用和一行命令装的版本怎么自己更新。

## 终端、应用和编辑器

- [终端界面](ktui.md)：ktui 的页面、按键和命令。
- [终端命令](terminal-commands.md)：`kt`、它的启动界面、终端关了也不断的对话。
- [在脚本里用 KT](scripts.md)：从 shell 脚本、CI 或 cron 交给生物一个任务。
- [页面、ktui 和 kt 里的同一件事](cli-and-ui-equivalents.md)：每件要做的事在三处各在哪里。
- [较早的命令行界面（rich CLI）](cli-multi-creature.md)：更早的那套内联式终端界面。
- [桌面应用](desktop-app.md)：托盘、快捷键、多窗口、终端命令。
- [VS Code](vscode.md)：生物就在代码旁边。

## 其他设备和服务器

- [在外面使用](use-from-outside.md)：手机扫二维码配对，在手机上用你的 KT。
- [使用多台机器](laboratory.md)：几台电脑合成一个 KT。
- [用服务器提供 KT](serving.md)：`kt web`、`kt app`、`kt serve` 守护进程。
- [登录与 Token](authentication.md)：主机 Token、管理员 Token 和用户账号。
- [用 Docker 部署](deployment-docker.md)：用官方镜像的 compose 方案。
- [用 systemd 部署](deployment-systemd.md)：把 KT 装成 Linux 服务。
- [反向代理与 TLS](deployment-reverse-proxy.md)：前面放 nginx 和 Cloudflare Tunnel。
- [包管理器（apt、dnf、winget、Homebrew）](package-managers.md)。
- [公司与学校网络](company-networks.md)：网络代理、证书、镜像源。
- [下载不动时](downloads.md)：选文件从哪里下载。

## 自己动手做

- [做一只生物](creatures.md)：生物的文件夹：配置、提示词、工具、继承。
- [配置文件](configuration.md)：按“这个怎么配”整理的做法。
- [自定义模块](custom-modules.md)：自己写工具、触发器、输入、输出和子代理。
- [插件](plugins.md)：在一轮里插手：hook 和往提示词里加内容。
- [子代理](sub-agents.md)：生物内部的专职帮手。
- [MCP](mcp.md)：接入其他程序的工具。
- [MCP 服务器](mcp-server.md)：把 KT 的工具开放给其他程序。
- [扩展包](packages.md)：安装、制作和分享。
- [聊天小组件](chat-widgets.md)：回答里的可交互界面，以及你自己的渲染器。
- [UI 扩展](ui-extensions.md)：扩展包自带的设置页和浮层。

## 从 Python 使用

- [从 Python 使用](programmatic-usage.md)：在你自己的程序里用 `Terrarium`、`Studio`、`Creature` 和 `Agent`。
- [用 Python 编排流程](composition.md)：一只接一只、同时、不行换一个、再来一次、对每一项都做。
- [用 Python 操作 Studio](studio.md)：一个类管目录、对话、设置和编辑器。
- [给程序用的对话记录文件](session-files.md)：`.kohakutr` 里有什么、`SessionReader`、HTTP 上的历史。
- [从 Python 使用 Drive](programmatic-drive.md)：创建并查看长时间的工作。
- [把 Drive 还给它的生物](drive-identity-recovery.md)：停止对话时 Drive 保留什么。
- [示例](examples.md)：`examples/` 下每个文件夹演示了什么。
