---
title: 开发指南
summary: 面向任务的 how-to 文档：编写生物、将它们组合起来、部署 agent。
tags:
 - guides
 - overview
---

# 开发指南

指南是面向任务的 how-to 文档。每一篇指南都回答一个具体问题：“我该如何设置继承？”、“我该如何把记忆加到生物上？”、“这只生物要如何上线？”。

与教程不同，指南不会从零开始；它默认你已经有一个可运行的 agent 实例，现在需要为它增加功能或调整行为。
它也不同于参考文档；指南的目的在于“帮助你做出更好的选择”，而不是穷举所有字段。

## 入门

- [快速开始指南](getting-started.md)：安装框架、安装 kt-biome、启动一个 agent。
- [模型与密钥](models-and-keys.md)：连接供应商、存放密钥或登录、选择模型。
- [改东西前先询问](asking-before-changes.md)：生物在运行命令或改文件之前要不要先问你。
- [应用的设置](settings.md)：主题、语言、通知、日志文件、文件夹，以及哪些东西对外开放。
- [备份与搬家](back-up-and-move.md)：复制 KT、换新电脑，以及换了位置的文件夹。
- [费用](cost.md)：一个会话花了多少，以及怎么少花一点。
- [终端命令](terminal-commands.md)：一行命令安装、`kt-ui` 与它的启动画面、关掉终端后仍继续的会话。
- [终端界面](ktui.md)：ktui 的页面、按键与命令。

## 编写

- [配置指南](configuration.md)：介绍生物配置的结构、继承、prompt 链以及常用字段。
- [生物指南](creatures.md)：提示词设计、工具与子代理挑选、LLM 配置、发布生物供他人重用。
- [生态瓶指南](terrariums.md)：横向多代理协作，频道、输出接线、特权节点、热插拔、观察。
- [组合代数](composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 agent 与 async callable 串起来。
- [程序化使用指南](programmatic-usage.md)：在你自己的 Python 代码里驱动 `Terrarium`、`Creature`、`Studio` 与底层 `Agent`。
- [Programmatic Drive](programmatic-drive.md)：目标与其他长期工作背后的运行时，从 Python 使用：创建/管理 Drive、提议完成、sidecar 持久化、resume。
- [Studio](studio.md)：目录、身份、会话、存储与编辑器的管理层。
- [Goal](goal.md)：`/goal`：生物会跨越许多轮持续进行、直到达成的事。
- [Drive 身份恢复](drive-identity-recovery.md)：停止会话时 Drive 保留什么，以及超时后怎么再停止一次。
- [Gems](gems.md)：照看你整个 KT、会自己醒来的生物。

## 存续

- [会话与恢复指南](sessions.md)：`.kohakutr` 文件如何工作、如何恢复生物、如何回放对话历史。
- [历史搜索指南](history-search.md)：会话上的 FTS5 + vector 搜索、embedding 供应商、检索模式。

## 扩展

- [插件指南](plugins.md)：lifecycle hook 与 prompt 贡献的用法、组合方式与使用时机。
- [子代理指南](sub-agents.md)：内置与内联专家、运行时预算插件和自动压缩。
- [外部生物](external-creatures.md)：把外部 agent harness 作为生物运行；接口、host 服务、后端绑定。
- [共生者](symbionts.md)：用 `kt-link` 邀请 Claude Code、Codex 或其他 KT 外面的 Agent 进入会话，或让它管理整个 KT。
- [自定义模块指南](custom-modules.md)：自定义输入、触发器、工具、输出、子代理的写法与注册。
- [MCP 指南](mcp.md)：连接 Model Context Protocol 服务器，把它们的工具暴露给生物。
- [MCP 服务器](mcp-server.md)：向外部 MCP 客户端提供 KT 工具和本地任务委派。
- [浏览器](browser.md)：`browser` 插件：真正的 Chromium、它的六个工具、网络策略、sandbox 与 permgate。
- [电脑操作](computer-use.md)：让生物操作屏幕：Docker、WSL 里或 Linux 上你的屏幕旁边的自己的屏幕、后台的 Windows 程序，或 Android 手机。

## 发布与部署

- [画布](canvas.md)：查看、比较与保存生物做出来的网页、文档、代码与图片。
- [提案](proposals.md)：回答生物的问题，看它交出来的东西，指出要改的地方。
- [贴纸](stickers.md)：发送贴纸、让 Gems 用贴纸回答，以及制作自己的贴纸包。
- [聊天小工具](chat-widgets.md)：行内 UI、生物怎么使用 `canvas`，以及包的小工具渲染器。
- [UI 扩展](ui-extensions.md)：在网页界面加入自己的标签页、面板与渲染器。
- [包指南](packages.md)：通过 `kt install` 安装、`kohaku.yaml` manifest、`@pkg/` 参照、发布你自己的包。
- [服务部署指南](serving.md)：`kt serve` 提供的 HTTP API + WebSocket + Web Dashboard、`kt app` 提供桌面版。
- [在外面使用](use-from-outside.md)：用手机使用你的 KT，以二维码配对。
- [认证](authentication.md)：主机令牌、管理令牌与用户账户。
- [Laboratory 指南](laboratory.md)：多节点部署：`kt serve start --mode lab-host` + `kt lab-client`、每工作节点凭据、多节点生态瓶、集群 resume。
- [Docker 部署](deployment-docker.md)：三种 compose 模式（AIO、host + worker、分布式），均基于 GHCR 官方镜像。
- [systemd 部署](deployment-systemd.md)：通过 `kt service install` 安装为加固后的 systemd 服务。
- [反向代理部署](deployment-reverse-proxy.md)：TLS 终止的 nginx 与 Cloudflare Tunnel 配置。
- [桌面应用](desktop-app.md)：已安装的应用与 `kt app`、终端命令、本地服务如何受保护、首次运行的放行。
- [VS Code](vscode.md)：在代码旁边和生物一起工作，从编辑器安装与启动。
- [包管理器](package-managers.md)：用 apt、dnf、winget 或 Homebrew 安装与更新。
- [应用更新](app-update.md)：桌面应用与一行安装怎么更新自己。
- [前端布局](frontend-layout.md)：网页界面里一个会话的各个页面。
- [同时看两个对话](multi-chat.md)：在第一个对话旁边打开第二个。
- [拆分标签页](split-tabs.md)：并排多个标签页。
- [网页聊天的 slash 命令](web-chat-slash-commands.md)
- [CLI 与 UI 对照](cli-and-ui-equivalents.md)：每个 `kt` 命令在网页界面的位置。
- [Rich CLI](cli-multi-creature.md)：较早的行内前端。
- [示例指南](examples.md)：内置示例生物、生态瓶、代码的阅读指引，建议先看哪些、为什么。
