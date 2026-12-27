---
title: 使用指南
summary: 按“这件事怎么做”来写：编写生物、让它们组队、把 Agent 交付给别人用。
tags:
 - guides
 - overview
---

# 使用指南

这里的文档按你要做的事来组织，给运行 KohakuTerrarium、用它开发和扩展它的人看。

想弄懂背后的思路，看[概念](../concepts/README.md)。要查确切的字段、命令行选项和函数签名，看[参考](../reference/README.md)。想有人带着走第一遍，看[教程](../tutorials/README.md)。

<a id="入门"></a>

## 从这里开始

- [快速开始](getting-started.md)：安装、登录、运行第一只生物、继续对话、打开网页界面。
- [模型与密钥](models-and-keys.md)：连接供应商，保存密钥或登录，选模型。
- [改东西前先询问](asking-before-changes.md)：生物运行命令或改文件之前，要不要先问你。
- [在服务器或容器里工作](work-elsewhere.md)：生物留在这里，命令和文件在另一台电脑：通过 SSH、在容器里，或在自己连到 KT 的机器上。
- [应用的设置](settings.md)：主题、语言、通知、日志文件、文件夹，以及对别人开放了什么。
- [备份与搬家](back-up-and-move.md)：复制 KT、换新电脑、处理挪了地方的文件夹。
- [费用](cost.md)：一个对话花了多少，怎么省着花。
- [终端命令](terminal-commands.md)：一行命令安装、`kt` 和它的启动界面、终端关了也不断的对话。
- [在脚本里使用 KT](scripts.md)：从 shell 脚本、CI、cron 或 PowerShell 交给生物一个任务，拿到回答和退出码。
- [终端界面](ktui.md)：ktui 的页面、按键和命令。
- [养一只生物](raising-creatures.md)：在 Studio 里说清生物该做什么、试一试、指出哪里不对，然后运行。
- [做一只生物](creatures.md)：组成结构、继承、提示词文件、接上工具和子代理、打包。
- [生态瓶](terrariums.md)：运行单只生物和多只生物团队的运行时引擎。
- [Studio](studio.md)：管理层，管包目录、身份、对话、持久化、连接和编辑器。
- [对话与继续](sessions.md)：`.kohakutr` 文件、继续对话、压缩。

<a id="编写"></a> <a id="扩展"></a>

## 编写与配置

- [配置文件](configuration.md)：按“这个怎么配”整理的做法。
- [插件](plugins.md)：生命周期 hook，以及往提示词里加内容。
- [子代理](sub-agents.md)：内置的和内联定义的专职子代理、运行时预算插件、自动压缩。
- [连接 Claude Code、Codex、agy 等](connect-agents.md)：让 KT 在团队里启动一个、让它加入某个对话，或者让它管理 KT；什么时候用哪种。
- [外部生物](external-creatures.md)：把外部的 Agent harness 当生物运行：接口、宿主服务、后端绑定。
- [共生者](symbionts.md)：用 `kt-link` 把 Claude Code、Codex 或 KT 之外的其他 Agent 请进对话，或者让它管理整个 KT。
- [自定义模块](custom-modules.md)：编写工具、输入、输出、触发器和子代理。
- [MCP](mcp.md)：给单个 Agent 注册 MCP 服务器，或者全局注册。
- [MCP 服务器](mcp-server.md)：把 KT 的工具和本地委派开放给外部 MCP 客户端。
- [浏览器](browser.md)：`browser` 插件：一个真正的 Chromium、它的六个工具、网络策略、沙箱和 permgate。
- [电脑操作](computer-use.md)：给生物用的屏幕：它自己的一块（在 Docker、WSL 里，或者在 Linux 上开在你的屏幕旁边）、后台的 Windows 程序，或者一部 Android 手机。
- [包](packages.md)：`kohaku.yaml` 清单、安装方式、发布。
- [从 2.2 到 3.0](from-2-to-3.md)：为 2.2 写的包、生物或程序，作者要改哪些地方。
- [UI 扩展](ui-extensions.md)：包自带的设置页和浮层窗口、owner RPC、共享控件，以及对对话中工作情况的观察。

## 多只生物与组合

- [生态瓶](terrariums.md)：频道、特权生物、热插拔、观察者，以及 `Terrarium` 运行时类。
- [一只生物分化成两只](become-two.md)：第二只生物知道第一只知道的一切，并且有一份自己的项目副本。
- [Studio](studio.md)：用 `Studio` 类管理进行中的对话和保存下来的状态。
- [组合代数](composition.md)：在 Python 里用 `>>`、`&`、`|`、`*` 搭流水线。
- [从 Python 使用](programmatic-usage.md)：在代码里嵌入 `Terrarium`、`Studio`、`Creature` 和更底层的 `Agent` 对象。
- [从 Python 使用 Drive](programmatic-drive.md)：长期工作背后的运行时：在 Python 里创建和管理 Drive、申报完成、sidecar 持久化、恢复。
- [把 Drive 还给它的生物](drive-identity-recovery.md)：停止对话时 Drive 会保留什么，以及超时后怎么再停一次。
- [Drive 与 /goal](goal.md)：一件要让生物跨很多轮一直做、直到达成目标的工作。
- [Gems](gems.md)：照看你整个 KT、会自己醒来的生物。

<a id="存续"></a>

## 保存与搜索

- [对话与继续](sessions.md)：对话怎么持久化、怎么继续。
- [历史搜索](history-search.md)：embedding 供应商、全文检索（FTS）与向量搜索、`search_history` 工具。

<a id="发布与部署"></a>

## 部署到别处运行

- [用服务器提供 KT](serving.md)：`kt web`、`kt app`、`kt serve` 守护进程。
- [在外面使用](use-from-outside.md)：手机扫二维码配对，在手机上用你的 KT。
- [登录与 Token](authentication.md)：主机 Token、管理员 Token 和用户账号。
- [使用多台机器](laboratory.md)：多节点部署：`kt serve start --mode lab-host` 加 `kt lab-client`、每个 worker 单独的凭据、跨节点的生态瓶、整个集群继续对话。
- [用 Docker 部署](deployment-docker.md)：三套 compose 方案（AIO、主机 + worker、分布式），用官方 GHCR 镜像。
- [用 systemd 部署](deployment-systemd.md)：用 `kt service install` 装成做过安全加固的 systemd 服务。
- [反向代理与 TLS](deployment-reverse-proxy.md)：用 nginx 和 Cloudflare Tunnel 做 TLS 终结的几种配法。
- [桌面应用](desktop-app.md)：安装版应用和 `kt app`、终端命令、本地服务器怎么保护、第一次运行时的系统放行。
- [VS Code](vscode.md)：生物就在代码旁边，在编辑器里安装和启动。
- [包管理器](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安装和更新。
- [公司与学校网络](company-networks.md)：网络代理、内网证书、镜像源、主目录放在网络共享上。
- [下载不动时](downloads.md)：GitHub 或 PyPI 连不上或很慢时怎么办，以及怎么选下载来源。
- [应用更新](app-update.md)：桌面应用和一行命令装的版本怎么自己更新。
- [前端布局](frontend-layout.md)：网页仪表盘里一个对话有哪些页面。
- [同时看两个对话](multi-chat.md)：在第一个对话旁边再开一个。
- [把文件交给生物](giving-files.md)：图片、文档和其他文件，模型各能拿到什么。
- [把副本送给别人](give-a-copy.md)：把一个对话或一颗珍珠发给同一台服务器上的另一个账号。
- [并排显示标签页](split-tabs.md)：几个标签页并排摆。
- [网页聊天的斜杠命令](web-chat-slash-commands.md)
- [命令行与网页对照](cli-and-ui-equivalents.md)：每个 `kt` 命令在网页界面上的对应位置。
- [较早的命令行界面（rich CLI）](cli-multi-creature.md)：更早的那套内联式终端界面。
- [画布](canvas.md)：查看、比较、留存生物做出的网页、文档、代码和图片。
- [提案](proposals.md)：回答生物的提问，看它交上来的东西，告诉它哪里要改。
- [贴纸](stickers.md)：发贴纸、让 Gems 用贴纸回你、做一套自己的贴纸包。
- [语音](voice.md)：在输入框语音输入（也可以用自己电脑上的模型），回答还能朗读给你听。
- [聊天小组件](chat-widgets.md)：回答里的内联界面、生物怎么用 `canvas`，以及给包用的小组件渲染器。

## 看代码学

- [示例](examples.md)：`examples/` 下每个文件夹演示了什么。

## 延伸阅读

- [概念](../concepts/README.md)：为什么这样运作。
- [参考](../reference/README.md)：事无巨细，用来查。
- [开发](../dev/README.md)：给框架本身贡献代码。
