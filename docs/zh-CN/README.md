---
title: KohakuTerrarium 文档
summary: 概念、指南、参考、教程和开发笔记的总入口。
tags:
  - overview
  - docs
---
# KohakuTerrarium 文档

KohakuTerrarium 是一个做 Agent 的框架。用它做出来的是能干活的 Agent，不只是给大模型套层壳。

它是分层的。最核心的单位是**生物**：一只独立的 Agent，有自己的控制器、工具、子代理、触发器、提示词和输入输出。生物可以单独运行，可以继承另一只生物，也可以打进包里分发。**生态瓶**是承载生物的运行时引擎：单独一只生物，就是只有它自己的团队；几只生物用频道连起来，就是一个团队。团队结构变了，拓扑、对话记录和热插拔这些账都由引擎来管。**Studio** 是引擎之上的管理框架，负责包目录、身份（模型配置、API 密钥、MCP）、进行中对话的生命周期、已保存的对话记录、连接后的数据流，以及工作区编辑器。网页仪表盘、桌面应用和 `kt` 命令行都只是接在 Studio 上的一层适配。整套东西全是 Python，哪一层都能嵌进你自己的代码。

文档分四类：教程手把手带你做，指南教你完成具体的事，概念讲背后的思路，参考用来查所有细节。按你现在的情况挑着看。

<a id="选择你的路径"></a>

## 从哪里开始

| 你是…… | 从这里看起 |
|---|---|
| **在评估这个项目** | [快速开始](guides/getting-started.md) · [什么是 Agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **用命令行或网页仪表盘** | [快速开始](guides/getting-started.md) · [用服务器提供 KT](guides/serving.md) · [命令行参考](reference/cli.md) |
| **要做一只生物** | [做一只生物](guides/creatures.md) · [配置文件](guides/configuration.md) · [自定义模块](guides/custom-modules.md) |
| **要嵌进 Python 程序** | [从 Python 使用](guides/programmatic-usage.md) · [组合代数](guides/composition.md) · [Python API](reference/python.md) |
| **想给框架贡献代码** | [开发指南](dev/README.md) · [框架内部机制](dev/internals.md) · [测试](dev/testing.md) |

<a id="文档结构"></a>

## 有哪些文档

<a id="tutorials"></a>

### 教程

一步步跟着学。

- [从这里开始](tutorials/start-here.md)
- [从零做一只生物](tutorials/creature-from-scratch.md)
- [行为该放在哪里](tutorials/thinking-in-modules.md)
- [第一个触发器](tutorials/first-trigger.md)
- [第一只生物](tutorials/first-creature.md)
- [第一个生态瓶](tutorials/first-terrarium.md)
- [第一次从 Python 使用](tutorials/first-python-embedding.md)
- [第一个自定义工具](tutorials/first-custom-tool.md)
- [第一个插件](tutorials/first-plugin.md)
- [第一个包](tutorials/first-package.md)
- [在 Studio 做第一个包](tutorials/first-package-in-studio.md)
- [分享包](tutorials/sharing-a-package.md)
- [给你的主机加锁](tutorials/locking-down-your-host.md)

<a id="guides"></a>

### 使用指南

按“这件事怎么做”来写。完整列表见[使用指南](guides/README.md)。

**入门**

- [快速开始](guides/getting-started.md)：安装、登录、运行第一只生物、继续对话、打开网页界面。
- [模型与密钥](guides/models-and-keys.md)：连接供应商，保存密钥或登录，选模型。
- [改东西前先询问](guides/asking-before-changes.md)：生物运行命令或改文件之前，要不要先问你。
- [在服务器或容器里工作](guides/work-elsewhere.md)：生物留在这里，命令和文件在另一台电脑：通过 SSH、在容器里，或在自己连到 KT 的机器上。
- [应用的设置](guides/settings.md)：主题、语言、通知、日志文件、文件夹，以及对别人开放了什么。
- [备份与搬家](guides/back-up-and-move.md)：复制 KT、换新电脑、处理挪了地方的文件夹。
- [费用](guides/cost.md)：一个对话花了多少，怎么省着花。
- [终端界面](guides/ktui.md)：ktui 的页面、按键和命令。
- [终端命令](guides/terminal-commands.md)：一行命令安装、`kt` 和它的启动界面、终端关了也不断的对话。
- [在脚本里使用 KT](guides/scripts.md)：从 shell 脚本、CI、cron 或 PowerShell 交给生物一个任务，拿到回答和退出码。
- [桌面应用](guides/desktop-app.md)：安装版应用和 `kt app`、终端命令、本地服务器怎么保护、第一次运行时的系统放行。
- [VS Code](guides/vscode.md)：生物就在代码旁边，在编辑器里安装和启动。
- [画布](guides/canvas.md)：查看、比较、留存生物做出的网页、文档、代码和图片。
- [提案](guides/proposals.md)：回答生物的提问，看它交上来的东西，告诉它哪里要改。
- [贴纸](guides/stickers.md)：发贴纸、让 Gems 用贴纸回你、做一套自己的贴纸包。
- [语音](guides/voice.md)：在输入框语音输入（也可以用自己电脑上的模型），回答还能朗读给你听。
- [对话与继续](guides/sessions.md)：`.kohakutr` 文件、继续对话、压缩。
- [历史搜索](guides/history-search.md)：embedding 供应商、全文检索（FTS）与向量搜索、`search_history` 工具。

**自己干活的生物**

- [Gems](guides/gems.md)：照看你整个 KT、会自己醒来的生物。
- [Drive 与 /goal](guides/goal.md)：一件要让生物跨很多轮一直做、直到达成目标的工作。
- [电脑操作](guides/computer-use.md)：给生物一块自己的屏幕，可以在 Docker、WSL 里，或者在 Linux 上开在你的屏幕旁边。
- [浏览器](guides/browser.md)：`browser` 插件：一个真正的 Chromium、它的六个工具、网络策略、沙箱和 permgate。
- [连接 Claude Code、Codex、agy 等](guides/connect-agents.md)：让 KT 在团队里启动一个、让它加入某个对话，或者让它管理 KT；什么时候用哪种。
- [共生者](guides/symbionts.md)：用 `kt-link` 把 Claude Code、Codex 或 KT 之外的其他 Agent 请进对话，或者让它管理整个 KT。
- [外部生物](guides/external-creatures.md)：把外部的 Agent harness 当生物运行：接口、宿主服务、后端绑定。

**从其他设备访问、部署到服务器**

- [在外面使用](guides/use-from-outside.md)：手机扫二维码配对，在手机上用你的 KT。
- [用服务器提供 KT](guides/serving.md)：`kt web`、`kt app`、`kt serve` 守护进程。
- [登录与 Token](guides/authentication.md)：主机 Token、管理员 Token 和用户账号。
- [使用多台机器](guides/laboratory.md)：多节点部署：`kt serve start --mode lab-host` 加 `kt lab-client`、每个 worker 单独的凭据、跨节点的生态瓶、整个集群继续对话。
- [用 Docker 部署](guides/deployment-docker.md)：三套 compose 方案（AIO、主机 + worker、分布式），用官方 GHCR 镜像。
- [用 systemd 部署](guides/deployment-systemd.md)：用 `kt service install` 装成做过安全加固的 systemd 服务。
- [反向代理与 TLS](guides/deployment-reverse-proxy.md)：用 nginx 和 Cloudflare Tunnel 做 TLS 终结的几种配法。

**自己动手做**

- [养一只生物](guides/raising-creatures.md)：在 Studio 里说清生物该做什么、试一试、指出哪里不对，然后运行。
- [做一只生物](guides/creatures.md)：组成结构、继承、提示词文件、接上工具和子代理、打包。
- [生态瓶](guides/terrariums.md)：运行单只生物和多只生物团队的运行时引擎。
- [配置文件](guides/configuration.md)：按“这个怎么配”整理的做法。
- [自定义模块](guides/custom-modules.md)：编写工具、输入、输出、触发器和子代理。
- [插件](guides/plugins.md)：生命周期 hook，以及往提示词里加内容。
- [子代理](guides/sub-agents.md)：内置的和内联定义的专职子代理、运行时预算插件、自动压缩。
- [MCP](guides/mcp.md)：给单个 Agent 注册 MCP 服务器，或者全局注册。
- [包](guides/packages.md)：`kohaku.yaml` 清单、安装方式、发布。
- [UI 扩展](guides/ui-extensions.md)：包自带的设置页和浮层窗口、owner RPC、共享控件，以及对对话中工作情况的观察。

**从 Python 使用**

- [从 Python 使用](guides/programmatic-usage.md)：在代码里嵌入 `Terrarium`、`Studio`、`Creature` 和更底层的 `Agent` 对象。
- [组合代数](guides/composition.md)：在 Python 里用 `>>`、`&`、`|`、`*` 搭流水线。
- [Studio](guides/studio.md)：管理层，管包目录、身份、对话、持久化、连接和编辑器。
- [从 Python 使用 Drive](guides/programmatic-drive.md)：长期工作背后的运行时：在 Python 里创建和管理 Drive、申报完成、sidecar 持久化、恢复。
- [示例](guides/examples.md)：`examples/` 下每个文件夹演示了什么。

<a id="concepts"></a>

### 核心概念

讲思路：为什么是这样。概念文档教的是背后的模型，不是字段清单；它假定你想弄明白，而不只是把东西配起来。

- [总览](concepts/README.md)
- [基础概念](concepts/foundations/README.md)
- [模块](concepts/modules/README.md)：控制器、输入、触发器、工具、子代理、输出、频道、插件、记忆、对话。
- [多只生物](concepts/multi-agent/README.md)：生态瓶、特权生物、频道拓扑、随时变化的团队。
- [Python 原生](concepts/python-native/README.md)：Agent 就是 Python 里的值，还有组合代数。
- [用法模式](concepts/patterns.md)：插件里套 Agent、工具里套 Agent，以及类似的用法。
- [适用范围](concepts/boundaries.md)：什么时候可以不理会这套抽象，什么时候这个框架不合适。
- [实现笔记](concepts/impl-notes/README.md)：流式解析、提示词聚合和其他内部细节。

<a id="reference"></a>

### 参考

事无巨细，用来查。

- [命令行参考](reference/cli.md)：每个 `kt` 命令和选项。
- [配置文件参考](reference/configuration.md)：每个配置字段、类型和默认值。
- [HTTP API](reference/http.md)：REST 和 WebSocket 端点。
- [Python API](reference/python.md)：类、方法和协议。
- [内置功能](reference/builtins.md)：自带的全部工具、子代理和 I/O 模块。
- [内置插件](reference/builtin-plugins.md)：sandbox、budget、permgate、compact.auto 的参考。
- [插件 hook](reference/plugin-hooks.md)：每个 hook 的签名。

<a id="development"></a>

### 开发

给改框架本身的人看。

- [开发指南](dev/README.md)
- [测试](dev/testing.md)
- [框架内部机制](dev/internals.md)
- [前端架构](dev/frontend.md)

<a id="代码库地图"></a>

## 源代码在哪里

源码按运行时子系统划分，而不是按读者想做的事划分。每个子包里的 `README.md` 说明它内部怎么分工、依赖方向是什么。

```
src/kohakuterrarium/
  core/             Agent runtime, controller, executor, events, environment
  bootstrap/        Initialization factories for LLM, tools, I/O, triggers
  cli/              CLI command handlers (UI tier over Studio services)
  packages/         Low-tier package install, manifest, @pkg resolution helpers
  terrarium/        Runtime engine: creatures, graph topology, channels, hot-plug
  studio/           Management layer: catalog, identity, sessions, persistence, attach, editors
  builtins/         Built-in tools, sub-agents, I/O modules, TUI, user commands
  builtin_skills/   Markdown skill manifests for on-demand tool and sub-agent docs
  session/          Session store, migrations, history search, embeddings
  serving/          Web / desktop launch helpers
  api/              FastAPI HTTP and WebSocket adapters over Studio + Terrarium
  modules/          Protocols for tools, inputs, outputs, triggers, sub-agents
  llm/              LLM providers, profiles, API key management
  parsing/          Tool-call parsing and streaming
  prompt/           Prompt assembly, aggregation, plugins, skill loading
  testing/          Test infrastructure

src/kohakuterrarium-frontend/   Vue web frontend
kt-biome (separate repo)     Showcase package: creatures, terrariums, plugins
examples/                       Runnable examples
docs/                           This tree
```

<a id="这份文档的承诺"></a>

## 每种文档该做到的事

- **指南**告诉你某件事怎么做。
- **概念**告诉你它为什么这样运作。
- **参考**告诉你有哪些东西。
- **教程**带你从零做出第一个能用的成果。

要是哪一页冒出“全面”“强大”“无缝”这类词，那页多半过时了，欢迎提 PR。
