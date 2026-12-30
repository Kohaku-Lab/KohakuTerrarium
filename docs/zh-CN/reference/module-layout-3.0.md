---
title: 3.0 的模块位置
summary: 3.0 里哪些模块搬了家，插件、工具和扩展包里的 import 怎么改。
tags:
  - reference
  - migration
---

# 3.0 的模块位置

3.0 按分层整理了 `src/kohakuterrarium/`：一个包只导入自己这一层和下面的层（见[依赖图](../dev/dependency-graph.md)）。新增了三个包：`terminal/`（终端里的各种界面）、`machines/`（机器之间那条连接两头运行的部分）和 `hosting/`（KT 在这台电脑上的部分）。2.2 里换了位置的模块，用旧路径仍然能找到：导入拿到的就是同一个东西，日志里记一次新路径。下次改这个扩展包的时候再换成新路径就行。

## 没变的

扩展包一般依赖的那些路径保持不变：`modules.*`、`builtins.tool_catalog`、`builtins.tools.*`（`send_message` 除外）、`builtins.inputs`、`builtins.outputs`、`bootstrap.*`、`core.events`、`core.termination`、`llm.*` 供应商、`utils.logging`、`utils.config_dir`、`utils.refusal`、`testing.*`，以及 `kohakuterrarium` 本身导出的全部内容。

保存下来的对话记录、Drive 和设置里没有写到任何搬走的模块。你自己的配置如果用 `module:` 指向 KT 里的某个类，写旧路径也照样能用。

## 变了的路径

| 之前 | 之后 |
|---|---|
| `builtins.cli_rich`, `builtins.tui`, `builtins.ktui` | `terminal.rich`, `terminal.textual`, `terminal.ktui` |
| `terrarium.engine.cli` | `terminal.launch` |
| `cli.select`, `cli.picker` | `terminal.select` |
| `laboratory.adapters` | `machines.answers` |
| `serving.process_metrics` | `hosting.process_metrics` |
| `cli.shims`, `cli.version` | `hosting.installs.shims`, `hosting.installs.version` |
| `core.conversation.{continuation,media,snapshot,source}` | `session.conversation.*` |
| `core.agent.history.message_history` | `session.conversation.message_history` |
| `core.mcp_registry` | `core.config.mcp_servers` |
| `core.{event_inbox,pending_input}` | `core.incoming.{inbox,pending}` |
| `llm.tools.build` | `core.tools.schemas` |
| `session.store.records.artifacts` | `llm.media.stored` |
| `terrarium.creature.host_resources`, `terrarium.creature.ids` | `core.host_resources`, `session.creature_ids` |
| `builtins.plugins.goal` | `terrarium.drive.goal_plugin` |
| `builtins.tools.send_message` | `terrarium.tools.send_message` |
| `builtins.user_commands.{drives,spawn}` | `terrarium.commands.{drives,spawn}` |
| `studio.sessions.drives.drives` | `terrarium.drive.service.calls` |
| `studio.persistence.{artifacts,resume}` | `studio.persistence.artifacts.folder`, `.resume.resume` |
| `utils.timeouts`, `utils.interpreter` | `utils.timing.timeouts`, `utils.process.interpreter` |
| `modules.sandbox.host_api` | `utils.network.host_api` |

所有路径都相对于 `kohakuterrarium`。完整的对照表在 [`utils/former/places.json`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/utils/former/places.json)；表里没有的，在 `src/kohakuterrarium/` 下按类名或函数名搜索。

面向 3.0 的扩展包，要在 `kohaku.yaml` 里写 `framework: ">=3.0.0,<4.0.0"`，依赖里写 `kohakuterrarium>=3.0.0`。

## 行为上的变化

- `SubAgentManager` 多了一个参数 `init_plugins`，也就是加载它的子代理插件的那个函数。Agent 会自己传入；如果你在代码里自己创建 manager，而某个子代理带插件，就传入 `kohakuterrarium.bootstrap.plugins.init_plugins`。
- `/drives`、`/spawn` 和 `/unsent` 只在有引擎运行的地方提供。不经引擎创建的 `Agent` 没有这几个命令。
- 不往任何地方写东西的输出模块，用属性 `discards` 声明这一点。
