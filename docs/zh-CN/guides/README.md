---
title: 使用指南
summary: 怎么完成某件事：做生物、让它们一起工作、给别人用、放上服务器。
tags:
 - guides
 - overview
---

# 使用指南

每一份指南回答一个问题，例如“怎么从现成的生物改起？”、“怎么找回以前说过的话？”、“怎么从手机使用？”。

还没有用过的话，先看[教程](../tutorials/README.md)。要查每一个字段，看[参考](../reference/README.md)；指南只讲怎么选、怎么做。

<a id="入门"></a>

## 第一步

- [快速开始](getting-started.md)：安装 KT 与 kt-biome，跑起第一只生物。
- [模型与密钥](models-and-keys.md)：连接供应商、存放密钥或登录、选择模型。
- [改东西前先询问](asking-before-changes.md)：生物在运行命令或改文件之前要不要先问你。
- [应用的设置](settings.md)：主题、语言、通知、日志、文件夹，以及哪些东西对外开放。
- [备份与搬家](back-up-and-move.md)：复制 KT、换新电脑，以及换了位置的文件夹。
- [费用](cost.md)：一个会话花了多少，以及怎么少花一点。
- [终端命令](terminal-commands.md)：一行命令安装、`kt-ui` 与它的启动画面、关掉终端后仍继续的会话。
- [在脚本里使用 KT](scripts.md)：从 shell 脚本、CI、cron 或 PowerShell 交给生物一件任务，取得回答与退出码。
- [终端界面](ktui.md)：ktui 的页面、按键与命令。

<a id="编写"></a>

## 做生物，让它们工作

- [配置文件](configuration.md)：依你想做的事，说明生物的配置文件怎么写。
- [养一只生物](raising-creatures.md)：在 Studio 说出它要做什么、试用、说哪里不对，然后运行。
- [做一只生物](creatures.md)：写提示词、选工具、子代理和模型，再分享给别人。
- [生态瓶](terrariums.md)：让好几只生物一起工作：频道、输出接线，以及在运行中增加或减少成员。
- [一只生物分化成两只](become-two.md)：第二只知道第一只知道的一切，并有项目自己的一份副本。
- [组合代数](composition.md)：用 `>>`、`&`、`|`、`*` 把 Agent 和函数串起来。
- [从 Python 使用](programmatic-usage.md)：在自己的程序里运行生物。
- [从 Python 使用驱力](programmatic-drive.md)：创建和管理驱力，以及恢复之后会怎样。
- [Studio](studio.md)：在程序里管理包、模型、密钥和会话。
- [驱力与 /goal](goal.md)：交给生物一件要做好几轮、做到达成目标为止的事。
- [驱力与身份](drive-identity-recovery.md)：停止会话时驱力留下什么，以及超时后怎么再停止一次。
- [Gems](gems.md)：照看你整个 KT、会自己醒来的生物。

<a id="存续"></a>

## 保存与找回

- [会话与恢复](sessions.md)：`.kohakutr` 文件里有什么、怎么恢复生物、怎么回看对话。
- [历史搜索](history-search.md)：用关键字或意思搜索以前的对话。

<a id="扩展"></a>

## 加上新的能力

- [插件](plugins.md)：不改工具，就能在调用前后加上自己的规则，或在提示词里加内容。
- [子代理](sub-agents.md)：内置的和自己写的子代理、它们的额度和压缩。
- [连接 Claude Code、Codex、agy 等](connect-agents.md)：由 KT 在团队里启动、让它进一个会话，或让它管理 KT；什么时候用哪一种。
- [外部生物](external-creatures.md)：把别的 Agent 程序当成 KT 的生物。
- [共生者](symbionts.md)：用 `kt-link` 邀请 Claude Code、Codex 或其他 KT 外面的 Agent 进入会话，或让它管理整个 KT。
- [自定义模块](custom-modules.md)：自己写工具、触发器、输入、输出和子代理。
- [MCP](mcp.md)：把 MCP 服务器接到生物，使用它们的工具。
- [MCP 服务器](mcp-server.md)：让别的程序使用 KT 的工具，或把工作交给 KT。
- [浏览器](browser.md)：让生物用真正的浏览器，以及它能连到哪些网站。
- [电脑操作](computer-use.md)：让生物操作画面：它自己的屏幕（在 Docker、WSL 里，或 Linux 上你的屏幕旁边）、后台的 Windows 程序，或 Android 手机。

<a id="发布与部署"></a>

## 界面、分享与部署

- [画布](canvas.md)：查看、比较与保存生物做出来的网页、文档、代码与图片。
- [提案](proposals.md)：回答生物的问题，看它交出来的东西，指出要改的地方。
- [贴纸](stickers.md)：发送贴纸、让 Gems 用贴纸回答，以及制作自己的贴纸包。
- [聊天小工具](chat-widgets.md)：回答里的图表和按钮、生物怎么使用 `canvas`，以及包自己的小工具。
- [从 2.2 到 3.0](from-2-to-3.md)：为 2.2 写的包、生物或程序要改什么。
- [UI 扩展](ui-extensions.md)：在网页界面加入自己的标签页和面板。
- [包](packages.md)：安装包，以及发布自己的。
- [用服务器提供 KT](serving.md)：用 `kt web`、`kt app` 或 `kt serve` 打开网页界面和 API。
- [在外面使用](use-from-outside.md)：用手机扫 QR code，使用你的 KT。
- [登录与令牌](authentication.md)：谁能用、谁能改设置：主机令牌、管理员令牌和用户账号。
- [使用多台机器](laboratory.md)：让一个 KT 用好几台机器，生物可以在不同的机器上一起工作。
- [用 Docker 部署](deployment-docker.md)：三种现成的 compose 设置，用官方的镜像。
- [用 systemd 部署](deployment-systemd.md)：用 `kt service install` 装成系统服务。
- [反向代理与 TLS](deployment-reverse-proxy.md)：用 nginx 或 Cloudflare Tunnel 加上 HTTPS。
- [桌面应用](desktop-app.md)：安装好的应用与 `kt app`、第一次打开时系统的警告、终端命令，以及本机服务怎么受到保护。
- [VS Code](vscode.md)：在代码旁边和生物一起工作，从编辑器安装与启动。
- [包管理器](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安装与更新。
- [公司与学校网络](company-networks.md)：代理、网络自己的证书、镜像、主文件夹在网络共享上。
- [应用更新](app-update.md)：桌面应用与一行安装怎么更新自己。
- [前端版面](frontend-layout.md)：网页界面里，一个会话有哪些页面。
- [同时看两个对话](multi-chat.md)：在第一个对话旁边打开第二个。
- [把文件交给生物](giving-files.md)：图片、文档和其他文件，模型各会收到什么。
- [把副本送给别人](give-a-copy.md)：把会话或珍珠送给同一台服务器上的另一个账号。
- [并排显示标签页](split-tabs.md)：并排多个标签页。
- [网页聊天的 slash 命令](web-chat-slash-commands.md)
- [命令行与网页对照](cli-and-ui-equivalents.md)：每个 `kt` 命令在网页上的位置。
- [较早的命令行界面](cli-multi-creature.md)：`kt run --mode cli`。
- [示例](examples.md)：附带的生物、生态瓶与代码示例，先看哪个、为什么。
