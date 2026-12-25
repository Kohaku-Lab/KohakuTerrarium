---
title: KohakuTerrarium 文档
summary: 从这里找到教程、指南、概念说明、参考和开发文档。
tags:
  - overview
  - docs
---
# KohakuTerrarium 文档

KohakuTerrarium 是用来打造 Agent 的框架：Agent 会自己决定下一步、调用工具、记得做过的事，而不只是把模型包一层。

基本单位是**生物**：一只能独立运作的 Agent，有自己的模型、工具、子代理、触发器、提示词和输入输出。它可以单独运行，可以从另一只改起，也可以放进包给别人。**生态瓶**让生物活着、一起工作：它记住谁连着谁、有哪些会话，生物中途加入或离开也由它处理。**Studio** 在它上面，管理包、模型和密钥、进行中和存下的会话；网页界面、桌面应用和 `kt` 命令都通过它做事。只用一只生物时，这些你都不用管。全部都是 Python，任何一层都能放进你自己的程序。

文档分成四种：教程带你一步一步做，指南回答“我要怎么做某件事”，概念说明为什么是这样，参考列出每个字段、命令和方法。

<a id="选择你的路径"></a>

## 从哪里开始

| 你想…… | 看这些 |
|---|---|
| **想先了解这个项目** | [快速开始](guides/getting-started.md) · [什么是 Agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **使用命令或网页界面** | [快速开始](guides/getting-started.md) · [用服务器提供 KT](guides/serving.md) · [CLI 参考](reference/cli.md) |
| **自己做生物** | [生物](guides/creatures.md) · [配置文件](guides/configuration.md) · [自定义模块](guides/custom-modules.md) |
| **放进自己的 Python 程序** | [从 Python 使用](guides/programmatic-usage.md) · [组合代数](guides/composition.md) · [Python API](reference/python.md) |
| **帮忙开发框架本身** | [开发指南](dev/README.md) · [框架内部机制](dev/internals.md) · [测试](dev/testing.md) |

<a id="文档结构"></a>

## 有哪些文档

<a id="tutorials"></a>

### 教程

一步一步跟着做。

- [从这里开始](tutorials/start-here.md)
- [从零做一只生物](tutorials/creature-from-scratch.md)
- [行为该放在哪里](tutorials/thinking-in-modules.md)
- [第一个 Trigger](tutorials/first-trigger.md)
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

“我要怎么做某件事”。这里列出常用的，全部在[使用指南](guides/README.md)。

**第一步**

- [快速开始](guides/getting-started.md)：安装 KT 与 kt-biome，跑起第一只生物。
- [模型与密钥](guides/models-and-keys.md)：连接供应商、存放密钥或登录、选择模型。
- [改东西前先询问](guides/asking-before-changes.md)：生物在运行命令或改文件之前要不要先问你。
- [应用的设置](guides/settings.md)：主题、语言、通知、日志、文件夹，以及哪些东西对外开放。
- [备份与搬家](guides/back-up-and-move.md)：复制 KT、换新电脑，以及换了位置的文件夹。
- [费用](guides/cost.md)：一个会话花了多少，以及怎么少花一点。
- [终端界面](guides/ktui.md)：ktui 的页面、按键与命令。
- [终端命令](guides/terminal-commands.md)：一行命令安装、`kt-ui` 与它的启动画面、关掉终端后仍继续的会话。
- [在脚本里使用 KT](guides/scripts.md)：从 shell 脚本、CI、cron 或 PowerShell 交给生物一件任务，取得回答与退出码。
- [桌面应用](guides/desktop-app.md)：安装好的应用与 `kt app`、第一次打开时系统的警告、终端命令，以及本机服务怎么受到保护。
- [VS Code](guides/vscode.md)：在代码旁边和生物一起工作，从编辑器安装与启动。
- [画布](guides/canvas.md)：查看、比较与保存生物做出来的网页、文档、代码与图片。
- [提案](guides/proposals.md)：回答生物的问题，看它交出来的东西，指出要改的地方。
- [贴纸](guides/stickers.md)：发送贴纸、让 Gems 用贴纸回答，以及制作自己的贴纸包。
- [会话与恢复](guides/sessions.md)：`.kohakutr` 文件里有什么、怎么恢复生物、怎么回看对话。
- [历史搜索](guides/history-search.md)：用关键字或意思搜索以前的对话。

**自己工作的生物**

- [Gems](guides/gems.md)：照看你整个 KT、会自己醒来的生物。
- [驱力与 /goal](guides/goal.md)：交给生物一件要做好几轮、做到达成目标为止的事。
- [电脑操作](guides/computer-use.md)：生物自己的屏幕，在 Docker、WSL 里，或 Linux 上你的屏幕旁边。
- [浏览器](guides/browser.md)：让生物用真正的浏览器，以及它能连到哪些网站。
- [连接 Claude Code、Codex、agy 等](guides/connect-agents.md)：由 KT 在团队里启动、让它进一个会话，或让它管理 KT；什么时候用哪一种。
- [共生者](guides/symbionts.md)：用 `kt-link` 邀请 Claude Code、Codex 或其他 KT 外面的 Agent 进入会话，或让它管理整个 KT。
- [外部生物](guides/external-creatures.md)：把别的 Agent 程序当成 KT 的生物。

**从其他装置使用，或放在服务器上**

- [在外面使用](guides/use-from-outside.md)：用手机扫 QR code，使用你的 KT。
- [用服务器提供 KT](guides/serving.md)：用 `kt web`、`kt app` 或 `kt serve` 打开网页界面和 API。
- [登录与令牌](guides/authentication.md)：谁能用、谁能改设置：主机令牌、管理员令牌和用户账号。
- [使用多台机器](guides/laboratory.md)：让一个 KT 用好几台机器，生物可以在不同的机器上一起工作。
- [用 Docker 部署](guides/deployment-docker.md)：三种现成的 compose 设置，用官方的镜像。
- [用 systemd 部署](guides/deployment-systemd.md)：用 `kt service install` 装成系统服务。
- [反向代理与 TLS](guides/deployment-reverse-proxy.md)：用 nginx 或 Cloudflare Tunnel 加上 HTTPS。

**自己动手做**

- [养一只生物](guides/raising-creatures.md)：在 Studio 说出它要做什么、试用、说哪里不对，然后运行。
- [做一只生物](guides/creatures.md)：写提示词、选工具、子代理和模型，再分享给别人。
- [生态瓶](guides/terrariums.md)：让好几只生物一起工作：频道、输出接线，以及在运行中增加或减少成员。
- [配置文件](guides/configuration.md)：依你想做的事，说明生物的配置文件怎么写。
- [自定义模块](guides/custom-modules.md)：自己写工具、触发器、输入、输出和子代理。
- [插件](guides/plugins.md)：不改工具，就能在调用前后加上自己的规则，或在提示词里加内容。
- [子代理](guides/sub-agents.md)：内置的和自己写的子代理、它们的额度和压缩。
- [MCP](guides/mcp.md)：把 MCP 服务器接到生物，使用它们的工具。
- [包](guides/packages.md)：安装包，以及发布自己的。
- [UI 扩展](guides/ui-extensions.md)：在网页界面加入自己的标签页和面板。

**从 Python 使用**

- [从 Python 使用](guides/programmatic-usage.md)：在自己的程序里运行生物。
- [组合代数](guides/composition.md)：用 `>>`、`&`、`|`、`*` 把 Agent 和函数串起来。
- [Studio](guides/studio.md)：在程序里管理包、模型、密钥和会话。
- [从 Python 使用驱力](guides/programmatic-drive.md)：创建和管理驱力，以及恢复之后会怎样。
- [示例](guides/examples.md)：附带的生物、生态瓶和程序，先看哪个、为什么。

<a id="concepts"></a>

### 核心概念

说明为什么是这样，想弄懂原理时再来看。

- [概览](concepts/README.md)
- [基础概念](concepts/foundations/README.md)
- [模块](concepts/modules/README.md)：生物由哪些部分组成。
- [多只生物](concepts/multi-agent/README.md)：什么时候用子代理，什么时候用好几只生物。
- [Python 原生](concepts/python-native/README.md)：Agent 就是 Python 对象，可以组合起来。
- [用法模式](concepts/patterns.md)：把 Agent 放进插件、放进工具，以及类似的用法。
- [适用范围](concepts/boundaries.md)：什么时候不必照这套做法，什么时候不适合用这个框架。
- [实现笔记](concepts/impl-notes/README.md)：怎么解析模型的输出、怎么组成提示词，以及其他内部细节。

<a id="reference"></a>

### 参考

需要确切的写法时来查。

- [命令行](reference/cli.md)：每一个 `kt` 命令和选项。
- [配置文件](reference/configuration.md)：每一个字段、类型和默认值。
- [HTTP API](reference/http.md)：REST 和 WebSocket。
- [Python API](reference/python.md)：类和方法。
- [内置功能](reference/builtins.md)：所有内置的工具、子代理、触发器、输入和输出。
- [内置插件](reference/builtin-plugins.md)：sandbox、budget、permgate、compact.auto 等插件的选项。
- [插件 hook](reference/plugin-hooks.md)：每个 hook 什么时候运行、收到什么。

<a id="development"></a>

### 开发

给一起开发框架的人。

- [开发指南](dev/README.md)
- [测试](dev/testing.md)
- [框架内部机制](dev/internals.md)
- [前端架构](dev/frontend.md)

<a id="代码库地图"></a>

## 源代码在哪里

每个文件夹里的 `README.md` 说明它负责什么、依赖谁。

```
src/kohakuterrarium/
  core/             Agent 运行时、controller、executor、events、environment
  bootstrap/        LLM、tools、I/O、triggers 的初始化工厂
  cli/              CLI 命令（Studio 服务之上的界面）
  packages/         包的安装、manifest 与 @pkg 解析
  terrarium/        运行时引擎：生物、图的拓扑、频道、热插拔
  studio/           管理层：目录、身份、会话、存储、attach、编辑器
  builtins/         内置工具、子代理、I/O 模块、TUI、用户命令
  builtin_skills/   内置工具与子代理的说明文档，需要时才加载
  session/          会话存储、格式转换、历史搜索、embeddings
  serving/          网页与桌面的启动辅助
  api/              Studio 与 Terrarium 之上的 FastAPI HTTP 与 WebSocket 接口
  modules/          tools、inputs、outputs、triggers、sub-agents 的协议
  llm/              LLM 供应商、profiles、API 密钥管理
  parsing/          工具调用解析与流式处理
  prompt/           提示词组装、聚合、plugins、skill 加载
  testing/          测试基础设施

src/kohakuterrarium-frontend/   Vue Web 前端
kt-biome (separate repo)        展示用包：creatures、terrariums、plugins
examples/                       可运行示例
docs/                           这份文档
```

<a id="这份文档的承诺"></a>

## 每种文档该做到的事

- **教程**带你从零做出一个能用的东西。
- **指南**告诉你怎么完成一件事。
- **概念**告诉你它为什么是这样。
- **参考**告诉你有哪些东西。

如果某一页写着 "comprehensive"、"powerful" 或 "seamless"，它大概已经过时了。欢迎提 PR。
