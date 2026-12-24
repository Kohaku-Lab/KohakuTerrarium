---
title: KohakuTerrarium 文档说明
summary: 教程、指南、概念、参考与开发说明的首页。
tags:
  - overview
  - docs
---
# KohakuTerrarium 文档说明

KohakuTerrarium 是用来打造 Agent 的框架：Agent 会自己决定下一步、调用工具、记得做过的事，而不只是把模型包一层。

其中的一级抽象是 **生物**：一种可独立运行的 Agent，拥有自己的控制器、工具、子代理、触发器、提示词以及输入/输出。生物可以独立运行、继承自另一只生物，或随包一同发布。**生态瓶** 是承载生物的运行引擎：一只生物就是只有一个节点的图，一队生物是用频道接起来的图。只用一只生物时，你不必直接操作引擎；要管理成员、接线与会话时再学它。所有内容都以 Python 实现，你可以把其中任何部分嵌入自己的代码中。
基本单位是**生物**：一只能独立运行的 Agent，有自己的控制器、工具、子代理、触发器、提示词与输入输出。生物可以单独运行、继承另一只生物，或随包一起发布。**生态瓶**是承载生物的运行引擎：只有一只生物时，就是只有一个节点的图；一队生物，是用频道连起来的图。引擎记住谁连着谁、有哪些会话，生物中途加入或离开也由它处理。**Studio** 是引擎上面的管理层：包、模型与密钥、进行中与存下来的会话。网页界面、桌面应用与 `kt` 命令都通过它做事。只用一只生物时，你不必直接碰引擎。全部都是 Python，任何一层都能放进你自己的程序。
文档分成四种：教程带你一步一步做，指南回答“我要怎么完成某件事”，概念说明为什么是这样，参考列出每个字段、命令与方法。

## 选择你的路径

| 你现在是... | 从这里开始 |
|---|---|
| **想先了解这个项目** | [快速开始](guides/getting-started.md) · [什么是 Agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **使用命令或网页界面** | [快速开始](guides/getting-started.md) · [用服务器提供 KT](guides/serving.md) · [CLI 参考](reference/cli.md) |
| **自己做生物** | [生物](guides/creatures.md) · [配置文件](guides/configuration.md) · [自定义模块](guides/custom-modules.md) |
| **放进自己的 Python 程序** | [从 Python 使用](guides/programmatic-usage.md) · [组合代数](guides/composition.md) · [Python API](reference/python.md) |
| **帮忙开发框架本身** | [开发指南](dev/README.md) · [框架内部机制](dev/internals.md) · [测试](dev/testing.md) |

## 文档结构

### Tutorials

一步一步跟着做。

- [第一只生物](tutorials/first-creature.md)
- [第一个生态瓶](tutorials/first-terrarium.md)
- [第一次 Python 嵌入](tutorials/first-python-embedding.md)
- [第一个自定义工具](tutorials/first-custom-tool.md)
- [第一个插件](tutorials/first-plugin.md)
- [第一个包](tutorials/first-package.md)
- [在 Studio 做第一个包](tutorials/first-package-in-studio.md)
- [分享包](tutorials/sharing-a-package.md)
- [给你的主机加锁](tutorials/locking-down-your-host.md)

### Guides

“我要怎么完成某件事”。完整列表在[使用指南](guides/README.md)。

**第一步**

- [快速开始](guides/getting-started.md)：安装 KT 与 kt-biome，跑起第一只生物。
- [模型与密钥](guides/models-and-keys.md)：连接供应商、存放密钥或登录、选择模型。
- [改东西前先询问](guides/asking-before-changes.md)：生物在运行命令或改文件之前要不要先问你。
- [应用的设置](guides/settings.md)：主题、语言、通知、日志、文件夹，以及哪些东西对外开放。
- [备份与搬家](guides/back-up-and-move.md)：复制 KT、换新电脑，以及换了位置的文件夹。
- [费用](guides/cost.md)：一个会话花了多少，以及怎么少花一点。
- [终端界面](guides/ktui.md)：ktui 的页面、按键与命令。
- [终端命令](guides/terminal-commands.md)：一行命令安装、`kt-ui` 与它的启动画面、关掉终端后仍继续的会话。
- [桌面应用](guides/desktop-app.md)：安装好的应用与 `kt app`、第一次打开时系统的警告、终端命令，以及本机服务怎么受到保护。
- [VS Code](guides/vscode.md)：在代码旁边和生物一起工作，从编辑器安装与启动。
- [画布](guides/canvas.md)：查看、比较与保存生物做出来的网页、文档、代码与图片。
- [提案](guides/proposals.md)：回答生物的问题，看它交出来的东西，指出要改的地方。
- [贴纸](guides/stickers.md)：发送贴纸、让 Gems 用贴纸回答，以及制作自己的贴纸包。
- [会话与恢复](guides/sessions.md)：`.kohakutr` 文件里有什么、怎么恢复生物、怎么回看对话。
- [历史搜索](guides/history-search.md)：用关键字或语义搜索以前的会话，以及 embedding 供应商。

**自己工作的生物**

- [Gems](guides/gems.md)：照看你整个 KT、会自己醒来的生物。
- [驱力与 /goal](guides/goal.md)：生物会跨越许多轮持续进行、直到达成目标的事。
- [电脑操作](guides/computer-use.md)：生物自己的屏幕，在 Docker、WSL 里，或 Linux 上你的屏幕旁边。
- [浏览器](guides/browser.md)：`browser` 插件：真正的 Chromium、六个工具，以及能连到哪些网站。
- [共生者](guides/symbionts.md)：用 `kt-link` 邀请 Claude Code、Codex 或其他 KT 外面的 Agent 进入会话，或让它管理整个 KT。
- [外部生物](guides/external-creatures.md)：把 KT 外面的 Agent 程序当成生物运行：接口、KT 提供给它的服务、与后端的连接。

**从其他设备与在服务器上**

- [在外面使用](guides/use-from-outside.md)：用手机使用你的 KT，以二维码配对。
- [用服务器提供 KT](guides/serving.md)：`kt serve` 提供 HTTP API、WebSocket 与网页界面，`kt app` 打开桌面版。
- [登录与令牌](guides/authentication.md)：主机令牌、管理员令牌与用户账号。
- [Laboratory](guides/laboratory.md)：一个 KT 用好几台机器：`kt serve start --mode lab-host` 与 `kt lab-client`、每台机器的凭据、分散在多台机器的生态瓶与恢复。
- [Docker 部署](guides/deployment-docker.md)：三种 compose 配置（全部在一起、host 加 worker、分布式），都用 GHCR 上的官方镜像。
- [systemd 部署](guides/deployment-systemd.md)：用 `kt service install` 装成权限收紧的 systemd 服务。
- [反向代理部署](guides/deployment-reverse-proxy.md)：由 nginx 或 Cloudflare Tunnel 处理 TLS 的配置。

**打造自己的**

- [编写生物](guides/creatures.md)：写提示词、挑选工具与子代理、选择模型，以及发布给别人用。
- [生态瓶](guides/terrariums.md)：让好几只生物一起工作：频道、输出接线、特权节点、运行中增减成员、观察。
- [配置文件](guides/configuration.md)：生物配置文件的结构、继承、提示词怎么拼接、日常会用到的字段。
- [自定义模块](guides/custom-modules.md)：写自己的输入、触发器、工具、输出与子代理，并接到生物上。
- [插件](guides/plugins.md)：有哪些 hook、怎么在提示词里加内容、什么时候该用插件。
- [子代理](guides/sub-agents.md)：内置的与写在配置文件里的子代理、它们的额度与自动压缩。
- [MCP](guides/mcp.md)：连接 Model Context Protocol 服务器，让生物使用它们的工具。
- [包](guides/packages.md)：用 `kt install` 安装、`kohaku.yaml` 怎么写、`@pkg/` 引用、发布自己的包。
- [UI 扩展](guides/ui-extensions.md)：在网页界面加入自己的标签页、面板与渲染器。

**从 Python 使用**

- [从 Python 使用](guides/programmatic-usage.md)：在自己的程序里使用 `Terrarium`、`Creature`、`Studio` 与底层的 `Agent`。
- [组合代数](guides/composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 Agent 和 async 函数串起来。
- [Studio](guides/studio.md)：管理包、模型与密钥、会话、存档与编辑器的那一层。
- [从 Python 使用驱力](guides/programmatic-drive.md)：建立与管理驱力、提议完成、它们怎么存下来，以及恢复之后会怎样。
- [示例](guides/examples.md)：附带的生物、生态瓶与代码示例，先看哪个、为什么。

### Concepts

说明事情为什么是这样。这里讲的是想法，不是字段清单；想弄懂原理时再来看。

- [概览](concepts/README.md)
- [基础概念](concepts/foundations/README.md)
- [模块](concepts/modules/README.md)：控制器、输入、触发器、工具、子代理、输出、频道、插件、记忆、会话。
- [多只生物](concepts/multi-agent/README.md)：生态瓶、特权节点、会变动的图、频道怎么连。
- [Python 原生](concepts/python-native/README.md)：Agent 就是 Python 对象，以及组合代数。
- [用法模式](concepts/patterns.md)：把 Agent 放进插件、放进工具，以及类似的用法。
- [适用范围](concepts/boundaries.md)：什么时候可以不理会这套想法，什么时候不适合用这个框架。
- [实现说明](concepts/impl-notes/README.md)：怎么解析流式输出、怎么组成提示词，以及其他内部细节。

### Reference

每一项都列出来，用来查。

- [CLI 参考](reference/cli.md)：每一个 `kt` 命令与选项。
- [配置文件参考](reference/configuration.md)：每一个字段、类型与默认值。
- [HTTP API](reference/http.md)：REST 与 WebSocket 端点。
- [Python API](reference/python.md)：类、方法与协议。
- [内置项目](reference/builtins.md)：所有内置工具、子代理与输入输出模块。
- [内置插件](reference/builtin-plugins.md)：sandbox、budget、permgate、compact.auto 等插件的选项。
- [插件 hook](reference/plugin-hooks.md)：每个 hook 的签名。

### Development

给一起开发框架的人。

- [开发指南](dev/README.md)
- [测试](dev/testing.md)
- [框架内部机制](dev/internals.md)
- [前端架构](dev/frontend.md)

## 代码库地图

源码按运行时的子系统分文件夹，不照读者的目的分。每个子包里的 `README.md` 说明它负责什么、依赖谁。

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

## 这份文档的承诺

- **教程**带你从零做出第一个能用的东西。
- **指南**告诉你怎么完成一件事。
- **概念**告诉你它为什么是这样。
- **参考**告诉你有哪些东西。

如果某一页写着 "comprehensive"、"powerful" 或 "seamless"，它大概已经过时了。欢迎提 PR。
