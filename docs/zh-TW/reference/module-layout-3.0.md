---
title: 3.0 的模組位置
summary: 3.0 把哪些模組搬到哪裡，外掛、工具與套件的 import 怎麼改。
tags:
  - reference
  - migration
---

# 3.0 的模組位置

3.0 依分層整理 `src/kohakuterrarium/`：一個套件只匯入自己這一層與下面各層（見[相依圖](../dev/dependency-graph.md)）。新增三個套件：`terminal/`（終端機裡的介面）、`machines/`（機器之間連線兩端執行的部分）與 `hosting/`（這台電腦上的 KT）。沒有相容層：舊路徑會出現 `ModuleNotFoundError`。

## 沒有變的

套件所依賴的路徑不變：`modules.*`、`builtins.tool_catalog`、除了 `send_message` 以外的 `builtins.tools.*`、`builtins.inputs`、`builtins.outputs`、`bootstrap.*`、`core.events`、`core.termination`、`llm.*` 的提供者、`utils.logging`、`utils.config_dir`、`utils.refusal`、`testing.*`，以及 `kohakuterrarium` 本身匯出的一切。

已儲存的工作階段、drive 與設定都沒有寫到搬動過的模組。只有你自己的設定用 `module:` 指到 KT 的類別時，才可能需要改路徑。

## 改變的路徑

| 之前 | 之後 |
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

所有路徑都相對於 `kohakuterrarium`。其他的請在 `src/kohakuterrarium/` 下搜尋類別或函式的名稱。

給 3.0 的套件在 `kohaku.yaml` 寫 `framework: ">=3.0.0,<4.0.0"`，相依套件寫 `kohakuterrarium>=3.0.0`。

## 改變的行為

- `SubAgentManager` 多了 `init_plugins`：載入其子代理外掛的函式。agent 會傳入它；自己建立 manager 的程式，若子代理有外掛，就傳入 `kohakuterrarium.bootstrap.plugins.init_plugins`。
- `/drives`、`/spawn` 與 `/unsent` 只在有 engine 執行時提供；不經 engine 建立的 `Agent` 沒有這些指令。
- 不寫到任何地方的輸出模組，用屬性 `discards` 表明。
