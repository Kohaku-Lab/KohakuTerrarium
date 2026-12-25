---
title: 3.0 的模块位置
summary: 3.0 把哪些模块搬到哪里，插件、工具与包的 import 怎么改。
tags:
  - reference
  - migration
---

# 3.0 的模块位置

3.0 按分层整理 `src/kohakuterrarium/`：一个包只导入自己这一层与下面各层（见[依赖图](../dev/dependency-graph.md)）。新增三个包：`terminal/`（终端里的界面）、`machines/`（机器之间连接两端运行的部分）与 `hosting/`（这台电脑上的 KT）。没有兼容层：旧路径会出现 `ModuleNotFoundError`。

## 没有变的

包所依赖的路径不变：`modules.*`、`builtins.tool_catalog`、除了 `send_message` 以外的 `builtins.tools.*`、`builtins.inputs`、`builtins.outputs`、`bootstrap.*`、`core.events`、`core.termination`、`llm.*` 的提供者、`utils.logging`、`utils.config_dir`、`utils.refusal`、`testing.*`，以及 `kohakuterrarium` 本身导出的一切。

已保存的会话、drive 与设置都没有写到搬动过的模块。只有你自己的配置用 `module:` 指到 KT 的类时，才可能需要改路径。

## 改变的路径

| 之前 | 之后 |
|---|---|
| `builtins.cli_rich`, `builtins.tui`, `builtins.ktui` | `terminal.rich`, `terminal.textual`, `terminal.ktui` |
| `terrarium.engine.cli` | `terminal.launch` |
| `cli.select`, `cli.picker` | `terminal.select` |
| `laboratory.adapters`, `laboratory.node` | `machines.answers`, `machines.node` |
| `serving.at_login`, `serving.tunnel`, `serving.process_metrics` | `hosting.at_login`, `hosting.tunnel`, `hosting.process_metrics` |
| `cli.installs`, `cli.shims`, `cli.version` | `hosting.installs.installs`, `hosting.installs.shims`, `hosting.installs.version` |
| `core.conversation.{continuation,media,snapshot,source}` | `session.conversation.*` |
| `core.agent.history.message_history` | `session.conversation.message_history` |
| `core.agent.history.settings` | `core.config.settings` |
| `core.mcp_registry` | `core.config.mcp_servers` |
| `core.{event_inbox,pending_input,ways}` | `core.incoming.{inbox,pending,ways}` |
| `core.outage` | `core.recovery.outage` |
| `llm.tools.build` | `core.tools.schemas` |
| `session.store.records.artifacts` | `llm.media.stored` |
| `terrarium.creature.host_resources`, `terrarium.creature.ids` | `core.host_resources`, `session.creature_ids` |
| `builtins.plugins.goal` | `terrarium.drive.goal_plugin` |
| `builtins.tools.send_message` | `terrarium.tools.send_message` |
| `builtins.user_commands.{drives,spawn,unsent}` | `terrarium.commands.{drives,spawn,unsent}` |
| `studio.sessions.drives.drives` | `terrarium.drive.service.calls` |
| `studio.persistence.{artifacts,resume,teams}` | `studio.persistence.artifacts.folder`, `.resume.resume`, `.teams.teams` |
| `utils.{text,language,template}` | `utils.wording.{carried,language,template}` |
| `utils.{clock,timeouts}` | `utils.timing.{clock,timeouts}` |
| `utils.{process_identity,process_job,interpreter}` | `utils.process.{identity,job,interpreter}` |
| `utils.{host_api,lan_address,local_port}` | `utils.network.{host_api,lan_address,local_port}` |

所有路径都相对于 `kohakuterrarium`。其他的请在 `src/kohakuterrarium/` 下搜索类或函数的名称。

给 3.0 的包在 `kohaku.yaml` 写 `framework: ">=3.0.0,<4.0.0"`，依赖写 `kohakuterrarium>=3.0.0`。

## 改变的行为

- `SubAgentManager` 多了 `init_plugins`：加载其子代理插件的函数。agent 会传入它；自己创建 manager 的程序，若子代理有插件，就传入 `kohakuterrarium.bootstrap.plugins.init_plugins`。
- `/drives`、`/spawn` 与 `/unsent` 只在有 engine 运行时提供；不经 engine 创建的 `Agent` 没有这些命令。
- 不写到任何地方的输出模块，用属性 `discards` 表明。
