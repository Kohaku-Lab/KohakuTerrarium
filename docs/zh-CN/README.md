---
title: KohakuTerrarium 文档说明
summary: KohakuTerrarium 是一个用于构建真正 Agent 的框架，而不只是 LLM 包装器。
tags:
  - overview
  - docs
---
# KohakuTerrarium 文档说明

KohakuTerrarium 是一个用于构建真正 Agent 的框架，而不只是 LLM 包装器。

其中的一级抽象是 **生物**：一种可独立运行的代理，拥有自己的控制器、工具、子代理、触发器、提示词以及输入/输出。生物可以独立运行、继承自另一只生物，或随套件一同发布。**生态瓶** 是承载生物的运行引擎：一只生物就是只有一个节点的图，一队生物是用频道接起来的图。只用一只生物时，你不必直接操作引擎；要管理成员、接线与会话时再学它。所有内容都以 Python 实现，你可以把其中任何部分嵌入自己的代码中。

这份文档分为四个层次：tutorials（教程）、guides（任务导向）、concepts（心智模型）和 reference（完整查询）。请根据你当前所处的阶段选择合适的内容。

## 选择你的路径

| 你现在是... | 从这里开始 |
|---|---|
| **正在评估这个项目** | [快速开始](guides/getting-started.md) · [什么是 Agent](concepts/foundations/what-is-an-agent.md) · [`kt-biome`](https://github.com/Kohaku-Lab/kt-biome) |
| **正在使用 CLI / 仪表板** | [快速开始](guides/getting-started.md) · [服务部署](guides/serving.md) · [CLI 参考](reference/cli.md) |
| **正在创建生物** | [生物](guides/creatures.md) · [配置](guides/configuration.md) · [自定义模块](guides/custom-modules.md) |
| **正在嵌入到 Python** | [以编程方式使用](guides/programmatic-usage.md) · [组合](guides/composition.md) · [Python API](reference/python.md) |
| **正在为框架本身做贡献** | [开发指南](dev/README.md) · [框架内部机制](dev/internals.md) · [测试](dev/testing.md) |

## 文档结构

### Tutorials

循序渐进的学习路径。

- [从这里开始](tutorials/start-here.md)
- [从零做一只生物](tutorials/creature-from-scratch.md)
- [行为该放在哪里](tutorials/thinking-in-modules.md)
- [第一个 Trigger](tutorials/first-trigger.md)
- [第一只生物](tutorials/first-creature.md)
- [第一个生态瓶（Terrarium）](tutorials/first-terrarium.md)
- [第一次 Python 嵌入](tutorials/first-python-embedding.md)
- [第一个自定义工具](tutorials/first-custom-tool.md)
- [第一个插件](tutorials/first-plugin.md)
- [第一个包](tutorials/first-package.md)
- [在 Studio 做第一个包](tutorials/first-package-in-studio.md)
- [分享包](tutorials/sharing-a-package.md)
- [给你的主机加锁](tutorials/locking-down-your-host.md)

### Guides

任务导向文档：“我要如何完成 X”。完整列表在[使用指南](guides/README.md)。

**第一步**

- [快速开始指南](guides/getting-started.md)：安装框架、安装 kt-biome、启动一个 agent。
- [模型与密钥](guides/models-and-keys.md)：连接供应商、存放密钥或登录、选择模型。
- [改东西前先询问](guides/asking-before-changes.md)：生物在运行命令或改文件之前要不要先问你。
- [应用的设置](guides/settings.md)：主题、语言、通知、日志文件、文件夹，以及哪些东西对外开放。
- [备份与搬家](guides/back-up-and-move.md)：复制 KT、换新电脑，以及换了位置的文件夹。
- [费用](guides/cost.md)：一个会话花了多少，以及怎么少花一点。
- [终端界面](guides/ktui.md)：ktui 的页面、按键与命令。
- [终端命令](guides/terminal-commands.md)：一行命令安装、`kt-ui` 与它的启动画面、关掉终端后仍继续的会话。
- [桌面应用](guides/desktop-app.md)：已安装的应用与 `kt app`、终端命令、本地服务如何受保护、首次运行的放行。
- [VS Code](guides/vscode.md)：在代码旁边和生物一起工作，从编辑器安装与启动。
- [画布](guides/canvas.md)：查看、比较与保存生物做出来的网页、文档、代码与图片。
- [提案](guides/proposals.md)：回答生物的问题，看它交出来的东西，指出要改的地方。
- [贴纸](guides/stickers.md)：发送贴纸、让 Gems 用贴纸回答，以及制作自己的贴纸包。
- [会话与恢复指南](guides/sessions.md)：`.kohakutr` 文件如何工作、如何恢复生物、如何回放对话历史。
- [历史搜索指南](guides/history-search.md)：会话上的 FTS5 + vector 搜索、embedding 供应商、检索模式。

**自己工作的生物**

- [Gems](guides/gems.md)：照看你整个 KT、会自己醒来的生物。
- [驱力与 /goal](guides/goal.md)：生物会跨越许多轮持续进行、直到达成目标的事。
- [电脑操作](guides/computer-use.md)：生物自己的屏幕，在 Docker、WSL 里，或 Linux 上你的屏幕旁边。
- [浏览器](guides/browser.md)：`browser` 插件：真正的 Chromium、它的六个工具、网络策略、sandbox 与 permgate。
- [共生者](guides/symbionts.md)：用 `kt-link` 邀请 Claude Code、Codex 或其他 KT 外面的 Agent 进入会话，或让它管理整个 KT。
- [外部生物](guides/external-creatures.md)：把外部 agent harness 作为生物运行；接口、host 服务、后端绑定。

**从其他设备与在服务器上**

- [在外面使用](guides/use-from-outside.md)：用手机使用你的 KT，以二维码配对。
- [服务部署指南](guides/serving.md)：`kt serve` 提供的 HTTP API + WebSocket + Web Dashboard、`kt app` 提供桌面版。
- [认证](guides/authentication.md)：主机令牌、管理令牌与用户账户。
- [Laboratory 指南](guides/laboratory.md)：多节点部署：`kt serve start --mode lab-host` + `kt lab-client`、每工作节点凭据、多节点生态瓶、集群 resume。
- [Docker 部署](guides/deployment-docker.md)：三种 compose 模式（AIO、host + worker、分布式），均基于 GHCR 官方镜像。
- [systemd 部署](guides/deployment-systemd.md)：通过 `kt service install` 安装为加固后的 systemd 服务。
- [反向代理部署](guides/deployment-reverse-proxy.md)：TLS 终止的 nginx 与 Cloudflare Tunnel 配置。

**打造自己的**

- [生物指南](guides/creatures.md)：提示词设计、工具与子代理挑选、LLM 配置、发布生物供他人重用。
- [生态瓶指南](guides/terrariums.md)：横向多代理协作，频道、输出接线、特权节点、热插拔、观察。
- [配置指南](guides/configuration.md)：介绍生物配置的结构、继承、prompt 链以及常用字段。
- [自定义模块指南](guides/custom-modules.md)：自定义输入、触发器、工具、输出、子代理的写法与注册。
- [插件指南](guides/plugins.md)：lifecycle hook 与 prompt 贡献的用法、组合方式与使用时机。
- [子代理指南](guides/sub-agents.md)：内置与内联专家、运行时预算插件和自动压缩。
- [MCP 指南](guides/mcp.md)：连接 Model Context Protocol 服务器，把它们的工具暴露给生物。
- [包指南](guides/packages.md)：通过 `kt install` 安装、`kohaku.yaml` manifest、`@pkg/` 参照、发布你自己的包。
- [UI 扩展](guides/ui-extensions.md)：在网页界面加入自己的标签页、面板与渲染器。

**从 Python 使用**

- [程序化使用指南](guides/programmatic-usage.md)：在你自己的 Python 代码里驱动 `Terrarium`、`Creature`、`Studio` 与底层 `Agent`。
- [组合代数](guides/composition.md)：用 Python 的 `>>`、`&`、`|`、`*` 把 agent 与 async callable 串起来。
- [Studio](guides/studio.md)：目录、身份、会话、存储与编辑器的管理层。
- [Programmatic Drive](guides/programmatic-drive.md)：长期工作背后的运行时，从 Python 使用：创建/管理 Drive、提议完成、sidecar 持久化、resume。
- [示例指南](guides/examples.md)：内置示例生物、生态瓶、代码的阅读指引，建议先看哪些、为什么。

### Concepts

心智模型，解释事情为什么会这样。Concept 文档讲的是模型，而不是字段清单；它假设你希望理解原理，而不只是完成配置。

- [概览](concepts/README.md)
- [基础概念](concepts/foundations/README.md)
- [模块](concepts/modules/README.md)：controller、input、trigger、tool、sub-agent、output、channel、plugin、memory、session。
- [多代理](concepts/multi-agent/README.md)：生态瓶、特权节点、动态图、channel topology。
- [Python 原生](concepts/python-native/README.md)：将代理视为 Python 值，以及组合代数。
- [模式](concepts/patterns.md)：agent-inside-plugin、agent-inside-tool 及相关用法。
- [边界](concepts/boundaries.md)：何时应忽略这层抽象，以及何时这个框架并不适合。
- [实现说明](concepts/impl-notes/README.md)：流解析、提示词聚合和其他内部细节。

### Reference

完整查询资料。

- [CLI 参考](reference/cli.md)：每个 `kt` 命令与标志。
- [配置参考](reference/configuration.md)：每个配置字段、类型与默认值。
- [HTTP API](reference/http.md)：REST 与 WebSocket 端点。
- [Python API](reference/python.md)：类、方法与协议。
- [内置项目录](reference/builtins.md)：所有内置工具、子代理和 I/O 模块。
- [内置插件](reference/builtin-plugins.md)：sandbox、budget、permgate、compact.auto 的参考。
- [插件钩子](reference/plugin-hooks.md)：每个 hook 的签名。

### Development

提供给框架贡献者。

- [开发指南](dev/README.md)
- [测试](dev/testing.md)
- [框架内部机制](dev/internals.md)
- [前端架构](dev/frontend.md)

## 代码库地图

源码按运行时子系统组织，而不是按读者意图分类。每个子包中的包内 `README.md` 都会说明其职责和依赖方向。

```
src/kohakuterrarium/
  core/             Agent 运行时、controller、executor、events、environment
  bootstrap/        LLM、tools、I/O、triggers 的初始化工厂
  cli/              CLI 命令（Studio 服务之上的界面）
  packages/         包的安装、manifest 与 @pkg 解析
  terrarium/        运行时引擎：生物、图的拓扑、频道、热插拔
  studio/           管理层：目录、身份、会话、存储、attach、编辑器
  builtins/         内置工具、子代理、I/O 模块、TUI、用户命令
  builtin_skills/   供按需文档化工具与子代理使用的 Markdown skill 清单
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
docs/                           本目录树
```

## 这份文档的承诺

- **Guides** 告诉你如何完成 X。
- **Concepts** 告诉你为什么 X 会这样运行。
- **Reference** 告诉你有哪些 X。
- **Tutorials** 带你从零做出第一个可用的 X。

如果某个页面写着 “comprehensive”“powerful” 或 “seamless”，那它大概率已经过时了。欢迎提 PR。
