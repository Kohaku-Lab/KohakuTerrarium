---
title: KohakuTerrarium 文档
summary: KohakuTerrarium 的全部文档，按你想做的事来找。
tags:
  - overview
  - docs
---

# KohakuTerrarium 文档

KohakuTerrarium 用来运行 Agent：在你的工作目录里干活的一只、在一个聊天室里商量的一个团队，或者在你不在时替你照看事情的一只。
你可以在网页、应用、终端、编辑器和手机上用它。

<img class="when-light" src="pictures/chat-window-light.webp#gh-light-mode-only" alt="KT 的一个对话：左边是列表，中间是聊天内容" width="800">
<img class="when-dark" src="pictures/chat-window-dark.webp#gh-dark-mode-only" alt="KT 的一个对话：左边是列表，中间是聊天内容" width="800">

**[KT 里有什么](whats-in-kt.md)**：一页列出全部内容，标出 3.0 新增的部分。

## 你想做什么？

| 你想 | 从这里看起 |
|---|---|
| 装好，跑出第一个结果 | [快速开始](guides/getting-started.md) |
| 认识网页和应用 | [认识界面](guides/interface.md) · [聊天](guides/conversation.md) · [等你决定](guides/proposals.md) |
| 让几只生物一起干活 | [生态瓶](guides/terrariums.md) · [关系图](guides/graph.md) · [频道聊天室](guides/channel-rooms.md) |
| 把 Claude Code、Codex 或 agy 接进来 | [连接 Agent](guides/connect-agents.md) |
| 不在的时候有人照看 | [Gems](guides/gems.md) · [目标和自己往下干的活](guides/goal.md) |
| 做一只自己的生物 | [Studio](guides/raising-creatures.md) · [手动做第一只生物](tutorials/first-creature.md) |
| 在手机上用，或放到服务器上 | [在外面使用](guides/use-from-outside.md) · [用服务器提供 KT](guides/serving.md) |
| 在终端里干活 | [终端界面](guides/ktui.md) · [全部命令](reference/cli.md) |
| 在 Python 程序里用 | [从 Python 使用](guides/programmatic-usage.md) · [Python API](reference/python.md) |
| 改 KT 本身 | [开发指南](dev/README.md) · [内部机制](dev/internals.md) · [测试](dev/testing.md) |

## 几个词

| 词 | 是什么 |
|---|---|
| **生物** | 一个 Agent：带指令的模型、工具、子代理，还有叫醒它的东西 |
| **生态瓶** | 生物住的地方。连在一起的几只是一个团队，画成一张关系图 |
| **频道** | 一个聊天室，每个收听者都读得到里面发的内容 |
| **对话** | 一只生物或一个团队说过的、做过的、花掉的，存在一个文件里 |
| **珍珠** | 生物做出来的网页、文档、图片或视频 |
| **Gems** | 照看你的 KT、自己醒来的生物 |
| **Studio** | 做生物的地方 |

更多词见[术语表](concepts/glossary.md)。

## 使用指南

一页讲一件事怎么做。每页一句话介绍见[使用指南](guides/README.md)。

- **从这里开始**：[快速开始](guides/getting-started.md) · [各种安装和设置方式](guides/setting-up.md) · [KT 能在哪里运行](guides/where-it-runs.md) · [模型与密钥](guides/models-and-keys.md) · [改东西前先询问](guides/asking-before-changes.md) · [从 2.2 到 3.0](guides/from-2-to-3.md)
- **页面和应用**：[认识界面](guides/interface.md) · [聊天](guides/conversation.md) · [把文件交给生物](guides/giving-files.md) · [语音](guides/voice.md) · [贴纸](guides/stickers.md) · [频道聊天室](guides/channel-rooms.md) · [关系图](guides/graph.md) · [工作区](guides/workspace.md) · [页面里的终端](guides/terminal-in-the-page.md) · [等你决定](guides/proposals.md) · [画布和珍珠](guides/canvas.md) · [Studio：养一只生物](guides/raising-creatures.md) · [检查器和保存的对话](guides/inspector.md) · [在手机和平板上用 KT](guides/phone-and-tablet.md) · [设置](guides/settings.md) · [按键和读屏软件](guides/keyboard.md)
- **不用盯着的活**：[Gems](guides/gems.md) · [目标和自己往下干的活](guides/goal.md) · [电脑操作](guides/computer-use.md) · [浏览器](guides/browser.md) · [在服务器或容器里工作](guides/work-elsewhere.md)
- **团队**：[生态瓶](guides/terrariums.md) · [一只生物分化成两只](guides/become-two.md) · [连接 Claude Code、Codex、agy 等](guides/connect-agents.md) · [共生者](guides/symbionts.md) · [外部生物](guides/external-creatures.md)
- **对话、费用和维护**：[对话与继续](guides/sessions.md) · [历史搜索](guides/history-search.md) · [费用](guides/cost.md) · [把副本送给别人](guides/give-a-copy.md) · [备份与搬家](guides/back-up-and-move.md) · [应用更新](guides/app-update.md)
- **终端、应用和编辑器**：[终端界面](guides/ktui.md) · [终端命令](guides/terminal-commands.md) · [在脚本里用 KT](guides/scripts.md) · [页面、ktui 和 kt 里的同一件事](guides/cli-and-ui-equivalents.md) · [rich CLI](guides/cli-multi-creature.md) · [桌面应用](guides/desktop-app.md) · [VS Code](guides/vscode.md)
- **其他设备和服务器**：[在外面使用](guides/use-from-outside.md) · [使用多台机器](guides/laboratory.md) · [用服务器提供 KT](guides/serving.md) · [登录与 Token](guides/authentication.md) · [Docker](guides/deployment-docker.md) · [systemd](guides/deployment-systemd.md) · [反向代理与 TLS](guides/deployment-reverse-proxy.md) · [包管理器](guides/package-managers.md) · [公司与学校网络](guides/company-networks.md) · [下载不动时](guides/downloads.md)
- **自己动手做**：[做一只生物](guides/creatures.md) · [配置文件](guides/configuration.md) · [自定义模块](guides/custom-modules.md) · [插件](guides/plugins.md) · [子代理](guides/sub-agents.md) · [MCP](guides/mcp.md) · [MCP 服务器](guides/mcp-server.md) · [扩展包](guides/packages.md) · [聊天小组件](guides/chat-widgets.md) · [UI 扩展](guides/ui-extensions.md)
- **从 Python 使用**：[从 Python 使用](guides/programmatic-usage.md) · [用 Python 编排流程](guides/composition.md) · [用 Python 操作 Studio](guides/studio.md) · [给程序用的对话记录文件](guides/session-files.md) · [从 Python 使用 Drive](guides/programmatic-drive.md) · [把 Drive 还给它的生物](guides/drive-identity-recovery.md) · [示例](guides/examples.md)

## 教程

一步步来，从零做到能用。

- [从这里开始](tutorials/start-here.md)
- **生物**：[从零做一只生物](tutorials/creature-from-scratch.md) · [第一只生物](tutorials/first-creature.md) · [行为该放在哪里](tutorials/thinking-in-modules.md) · [第一个触发器](tutorials/first-trigger.md)
- **团队**：[第一个生态瓶](tutorials/first-terrarium.md)
- **扩展**：[第一个自定义工具](tutorials/first-custom-tool.md) · [第一个插件](tutorials/first-plugin.md)
- **扩展包**：[在 Studio 做第一个扩展包](tutorials/first-package-in-studio.md) · [手动做第一个扩展包](tutorials/first-package.md) · [分享扩展包](tutorials/sharing-a-package.md)
- **更多**：[第一次从 Python 使用](tutorials/first-python-embedding.md) · [给你的主机加锁](tutorials/locking-down-your-host.md)

## 概念

为什么这样运作：[总览](concepts/README.md) · [基础概念](concepts/foundations/README.md) · [模块](concepts/modules/README.md) ·
[多只生物](concepts/multi-agent/README.md) · [Python 原生](concepts/python-native/README.md) · [用法模式](concepts/patterns.md) ·
[适用范围](concepts/boundaries.md) · [实现笔记](concepts/impl-notes/README.md)

## 参考

每个字段、选项和函数签名。

- [`kt` 命令](reference/cli.md)
- [配置文件参考](reference/configuration.md)
- [内置工具、子代理、输入和输出](reference/builtins.md)
- [内置插件](reference/builtin-plugins.md)和[插件 hook](reference/plugin-hooks.md)
- [Python API](reference/python.md)
- [HTTP API](reference/http.md)

## 源代码在哪里

每个文件夹都有自己的 `README.md`。

```
src/kohakuterrarium/

  一只生物
  core/             Agent 本体：事件、控制器、轮次、对话、工具、任务、压缩
  bootstrap/        按配置组装出 Agent 的各个部分
  modules/          扩展要实现的接口：输入、输出、工具、触发器、子代理、命令、插件、聊天软件
  builtins/         内置的工具、子代理、输入、输出、插件和命令
  builtin_skills/   内置工具的说明文字，模型需要时再读
  skills/           用户、项目和扩展包里的技能
  llm/              模型服务：供应商、预设、价格、密钥、重试
  parsing/          没有原生工具调用的模型，从文字里解析工具调用
  prompt/           按分段拼出系统提示词
  commands/         用文本格式的生物所用的框架命令
  mcp/              生物使用的 MCP 服务器

  屏幕和地点
  browser/          生物的浏览器
  computer/         生物干活的桌面：Linux、Windows、macOS、Android
  screen/           把桌面或浏览器实时显示给用户
  hypha/            生物在这里，工具在别处：SSH、容器、主动连过来的机器

  多只生物和多台机器
  terrarium/        引擎：关系图、频道、交接线、配方、Drive
  laboratory/       主机和 worker 之间的连线
  machines/         这条连线两端运行的东西
  session/          保存的对话：存储、历史、继续、搜索

  管理 KT
  studio/           目录、身份、对话、编辑器、Gems、共生者、聊天软件
  packages/         安装、查找和读取扩展包；市场
  package_check/    检查扩展包、生物或配方能不能用
  looks/            生物用哪个形象
  stickers/         贴纸包

  入口
  api/              服务器：HTTP、WebSocket、账号、其他设备
  cli/              终端里的命令 kt
  terminal/         终端里的几套界面
  serving/          Web 服务器和桌面应用这两个程序
  hosting/          这台电脑上的 KT：安装、开机启动、隧道
  launcher/         打包版应用的启动、版本和更新
  mcp_server/       把 KT 当 MCP 服务器
  external/         参与到对话里的 KT 外部 Agent
  link/             kt-link，这些 Agent 用的命令
  compose/          给你自己代码用的 >>、&、|、*

  底层
  utils/            日志、文件、进程、路径
  testing/          测试用的脚本化模型、记录器和构造器
  app_icons/        应用图标

src/kohakuterrarium-frontend/   网页（Vue）
packaging/desktop/              桌面应用（Tauri）
extensions/vscode/              VS Code 扩展
examples/                       可以照抄的生物、团队、插件和程序
docs/                           这些文档
site/                           官网
```

现成的生物和团队单独放在一个扩展包里：[`kt-biome`](https://github.com/Kohaku-Lab/kt-biome)。
