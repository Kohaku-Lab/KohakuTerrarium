---
title: 使用指南
summary: 怎么完成某件事：做生物、让它们一起工作、发布与部署。
tags:
 - guides
 - overview
---

# 使用指南

每一篇指南回答一个具体的问题：“怎么继承另一只生物？”、“怎么让生物记住东西？”、“怎么放上服务器？”。

教程从零开始，指南不会：这里假设你已经有一只能用的生物，现在想加点什么或改点什么。
要查每一个字段，请看[参考](../reference/README.md)；指南只讲怎么选、怎么做。

## 入门

- [快速开始](getting-started.md)：安装 KT 与 kt-biome，跑起第一只生物。
- [模型与密钥](models-and-keys.md)：连接供应商、存放密钥或登录、选择模型。
- [改东西前先询问](asking-before-changes.md)：生物在运行命令或改文件之前要不要先问你。
- [应用的设置](settings.md)：主题、语言、通知、日志、文件夹，以及哪些东西对外开放。
- [备份与搬家](back-up-and-move.md)：复制 KT、换新电脑，以及换了位置的文件夹。
- [费用](cost.md)：一个会话花了多少，以及怎么少花一点。
- [终端命令](terminal-commands.md)：一行命令安装、`kt-ui` 与它的启动画面、关掉终端后仍继续的会话。
- [终端界面](ktui.md)：ktui 的页面、按键与命令。

## 编写

- [配置文件](configuration.md)：生物配置文件的结构、继承、提示词怎么拼接、日常会用到的字段。
- [编写生物](creatures.md)：写提示词、挑选工具与子代理、选择模型，以及发布给别人用。
- [生态瓶](terrariums.md)：让好几只生物一起工作：频道、输出接线、特权节点、运行中增减成员、观察。
- [组合代数](composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 Agent 和 async 函数串起来。
- [从 Python 使用](programmatic-usage.md)：在自己的程序里使用 `Terrarium`、`Creature`、`Studio` 与底层的 `Agent`。
- [从 Python 使用驱力](programmatic-drive.md)：建立与管理驱力、提议完成、它们怎么存下来，以及恢复之后会怎样。
- [Studio](studio.md)：管理包、模型与密钥、会话、存档与编辑器的那一层。
- [驱力与 /goal](goal.md)：生物会跨越许多轮持续进行、直到达成目标的事。
- [驱力与身份](drive-identity-recovery.md)：停止会话时驱力留下什么，以及超时后怎么再停止一次。
- [Gems](gems.md)：照看你整个 KT、会自己醒来的生物。

## 存续

- [会话与恢复](sessions.md)：`.kohakutr` 文件里有什么、怎么恢复生物、怎么回看对话。
- [历史搜索](history-search.md)：用关键字或语义搜索以前的会话，以及 embedding 供应商。

## 扩展

- [插件](plugins.md)：有哪些 hook、怎么在提示词里加内容、什么时候该用插件。
- [子代理](sub-agents.md)：内置的与写在配置文件里的子代理、它们的额度与自动压缩。
- [外部生物](external-creatures.md)：把 KT 外面的 Agent 程序当成生物运行：接口、KT 提供给它的服务、与后端的连接。
- [共生者](symbionts.md)：用 `kt-link` 邀请 Claude Code、Codex 或其他 KT 外面的 Agent 进入会话，或让它管理整个 KT。
- [自定义模块](custom-modules.md)：写自己的输入、触发器、工具、输出与子代理，并接到生物上。
- [MCP](mcp.md)：连接 Model Context Protocol 服务器，让生物使用它们的工具。
- [MCP 服务器](mcp-server.md)：向外部 MCP 客户端提供 KT 工具和本地任务委派。
- [浏览器](browser.md)：`browser` 插件：真正的 Chromium、六个工具，以及能连到哪些网站。
- [电脑操作](computer-use.md)：让生物操作画面：它自己的屏幕（在 Docker、WSL 里，或 Linux 上你的屏幕旁边）、后台的 Windows 程序，或 Android 手机。

## 发布与部署

- [画布](canvas.md)：查看、比较与保存生物做出来的网页、文档、代码与图片。
- [提案](proposals.md)：回答生物的问题，看它交出来的东西，指出要改的地方。
- [贴纸](stickers.md)：发送贴纸、让 Gems 用贴纸回答，以及制作自己的贴纸包。
- [聊天小工具](chat-widgets.md)：回答里的界面、生物怎么使用 `canvas`，以及包自己的小工具。
- [UI 扩展](ui-extensions.md)：在网页界面加入自己的标签页、面板与渲染器。
- [包](packages.md)：用 `kt install` 安装、`kohaku.yaml` 怎么写、`@pkg/` 引用、发布自己的包。
- [用服务器提供 KT](serving.md)：`kt serve` 提供 HTTP API、WebSocket 与网页界面，`kt app` 打开桌面版。
- [在外面使用](use-from-outside.md)：用手机使用你的 KT，以二维码配对。
- [登录与令牌](authentication.md)：主机令牌、管理员令牌与用户账号。
- [Laboratory](laboratory.md)：一个 KT 用好几台机器：`kt serve start --mode lab-host` 与 `kt lab-client`、每台机器的凭据、分散在多台机器的生态瓶与恢复。
- [Docker 部署](deployment-docker.md)：三种 compose 配置（全部在一起、host 加 worker、分布式），都用 GHCR 上的官方镜像。
- [systemd 部署](deployment-systemd.md)：用 `kt service install` 装成权限收紧的 systemd 服务。
- [反向代理部署](deployment-reverse-proxy.md)：由 nginx 或 Cloudflare Tunnel 处理 TLS 的配置。
- [桌面应用](desktop-app.md)：安装好的应用与 `kt app`、第一次打开时系统的警告、终端命令，以及本机服务怎么受到保护。
- [VS Code](vscode.md)：在代码旁边和生物一起工作，从编辑器安装与启动。
- [包管理器](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安装与更新。
- [应用更新](app-update.md)：桌面应用与一行安装怎么更新自己。
- [前端布局](frontend-layout.md)：网页界面里一个会话的各个页面。
- [同时看两个对话](multi-chat.md)：在第一个对话旁边打开第二个。
- [拆分标签页](split-tabs.md)：并排多个标签页。
- [网页聊天的 slash 命令](web-chat-slash-commands.md)
- [CLI 与 UI 对照](cli-and-ui-equivalents.md)：每个 `kt` 命令在网页界面的位置。
- [Rich CLI](cli-multi-creature.md)：较早的行内前端。
- [示例](examples.md)：附带的生物、生态瓶与代码示例，先看哪个、为什么。
