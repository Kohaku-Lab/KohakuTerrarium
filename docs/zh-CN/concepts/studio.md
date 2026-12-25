---
title: Studio
summary: 生态瓶引擎之上的管理层：目录、身份、对话、持久化、连接策略和编辑器。
tags:
  - concepts
  - studio
  - architecture
---

# Studio

## 它是什么

**Studio** 是 `Terrarium` 运行时引擎之上的管理层。它不是 UI，也不是又一个 Agent。它是一套共享的 Python 接口，把每个 UI 和自动化脚本原本都得自己再写一遍的事接过来：

- 查包和内置组件的**目录**；
- LLM 配置档、API 密钥、MCP、界面偏好这些**身份**状态；
- 在 `Terrarium` 引擎上管运行中**对话的生命周期**；
- 已保存对话的**持久化**：列出、继续、分支、历史、导出；
- 实时的**连接策略**（attach policy）：IO 聊天、频道观察、轨迹、日志、工作区文件、pty；
- Studio **编辑器**：工作区里生物和模块的增删改查与脚手架。

Python 门面是 `kohakuterrarium.Studio`。HTTP API、网页界面、`kt` 命令和你自己的代码，都应该走同一套 Studio 操作，而不是各自复制目录、对话、设置的逻辑。

<a id="层级栈"></a>

## 分层

写代码时记住三个门面就够了：

| 门面 | 层 | 管什么 |
|---|---|---|
| `Agent` / 生物内部 | 生物 | 一个 LLM 控制器，带工具、触发器、子代理、插件、记忆、I/O。 |
| `Terrarium` | 运行时引擎 | 活着的生物、团队拓扑、频道、输出转发、热插拔、引擎事件。 |
| `Studio` | 管理层 | 目录、身份、运行中对话、已保存对话、连接策略、编辑器流程。 |

下层不导入上层：

- 生物的代码不知道有 `Terrarium` 或 `Studio`。
- `Terrarium` 托管生物，但不知道 `Studio`、HTTP 或 CLI。
- `Studio` 包着一个 `Terrarium` 引擎（传 `engine=`，或让 `Studio()` 自己建一个），在上面加管理语义。它的状态按实例隔离：两个引擎上的两个 Studio 从不共享对话注册表。
- `api/`、`cli/` 和前端都是 Studio 上的适配器。Studio 自己抛带类型的 `kohakuterrarium.errors` 异常；只有 `api/` 适配器把它们翻成 HTTP 状态码。

整个结构就是：一个运行时引擎、一个管理层、几个很薄的 UI 适配器。

## 为什么需要 Studio

有 Studio 之前，同一份职责散在好几个地方：

- 列出包的逻辑，`kt list` 和网页路由里各有一份；
- 配置档、密钥、MCP 的逻辑散在 `kt config`、`kt model`、`kt login` 和 `/api/settings`；
- 运行中的 Agent 和生态瓶各有一套路由，生命周期逻辑重复；
- 已保存对话的查看、导出、对比、继续代码，和运行时建对话的代码各是各的；
- WebSocket 的聊天、日志、文件、终端端点各有自己的连接策略。

有了 Studio，每件事只有一份实现。CLI 打印终端样式的输出，HTTP API 序列化成 JSON，前端画面板，但干活的全是 Studio。

<a id="studio-的会话-vs-terrarium-的图"></a>

## Studio 里的对话和生态瓶里的团队

`Terrarium` 管的是**团队**（graph）：活着的生物组成的连通分量。单独一只生物是一个团队，一群生物组队也是一个团队。把两个团队连起来会合并它们；断开连接可能拆分。

当用户或 UI 在管理一个团队时，Studio 把它叫作**对话**（session）。对话句柄带着：

- `session_id`：就是 graph id；`name`：列表里显示的名字；
- `has_root`：有没有哪只生物是团队的 root；
- 给 UI 标签页和单只生物操作用的生物摘要；
- Studio 关心的元数据，比如配置路径、工作目录和创建时间。

所以公开的运行中对话 API 用 `/api/sessions/{sid}/creatures/{cid}/...` 这种 URL：对生物的操作总是限定在拥有它的那个团队（也就是对话）里。

已保存的对话不一样：它们是磁盘上的 `.kohakutr` 文件。Studio 的持久化能列出它们、在运行中的引擎里继续它们、开分支，还能生成事后查看器要用的数据。

<a id="被托管的设置归属"></a>

## 托管设置归谁管

有些运行时能力由部署和运维 KT 的人配置，而不是由配方或生物配置决定。[Drive 运行时](multi-agent/drive.md)是目前的例子，正好说明归属规则。

引擎靠**依赖注入**：`Terrarium` 接受显式的 `drive_config` / `drive_registrations` / `drive_store` 参数，从不读 `~/.kohakuterrarium`，也不向 Studio 要任何东西。**托管设置归 Studio 管**：它加载并校验设置文件（[`drive-settings.yaml`](../reference/configuration.md#drive-设置-drive-settingsyaml)），和已安装注册项的目录合到一起，解析出一份明确的配置，由经过 Studio 的构建路径注入到它建的引擎里。

```text
web / CLI / TUI adapter
  -> Studio settings + catalog
  -> resolve explicit Drive arguments
  -> Terrarium(drive_config=..., drive_registrations=...)
  -> creature injection
```

这个方向带来几个结果：

- 用代码调用时可以完全绕过 Studio，直接传对象（见[从 Python 使用 Drive](../guides/programmatic-drive.md)）。把一个现成的引擎传给 `Studio(engine=...)`，绝不会用设置文件覆盖这个引擎显式给定的配置。
- 保存设置和把设置应用到运行中的引擎是**两个**带类型的操作，所以 UI 能如实报告 `applied_live` / `restart_required` / `rejected`，而不是假装存下的文件已经在生效。
- HTTP 路由和网页的设置面板走同一个 Studio 门面；它们不是另一个设置所有者。

<a id="挂载策略"></a>

## 连接策略

不是每只生物都是聊天机器人。监控生物可能没有用户输入；调度生物可能只打日志；多 Agent 团队需要的可能是频道观察器，而不是聊天框。Studio 把**运行**一只生物和把 UI **连接**上去分开。

连接策略回答的是：“对这只运行中的生物或这个对话，哪种实时视图或控制面说得通？”

| 策略 | 形态 | 用途 |
|---|---|---|
| IO 聊天 | 读写流 | 对话型生物。 |
| 频道观察 | 只读流 | 查看团队频道里的消息，不打扰收听者。 |
| 轨迹 | 只读流 | 引擎事件、轮次、拓扑变化、工具活动。 |
| 日志 | 只读流 | 进程和运行时日志。 |
| 工作区文件 | 浏览 / 监视 | 文件面板和编辑器刷新。 |
| PTY | 读写终端 | 连到生物工作目录的 Shell。 |

网页界面通过 HTTP / WebSocket 适配器提供这些。`Studio.attach` 命名空间目前只公布有哪些策略可用；更多面向程序的流式辅助函数可以放在那里，运行时引擎不用改。

<a id="别把-studio-和-web-仪表盘混为一谈"></a>

## 别把 Studio 和网页界面搞混

网页界面是 UI。Studio 是网页界面调用的 Python 管理层。不起 Web 服务器也能用 Studio：

```python
from kohakuterrarium import Studio

async with Studio() as studio:
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print(session.session_id)
```

也可以运行网页界面，它在同一套 Studio / Terrarium 概念之上挂载 FastAPI 路由和 WebSocket 端点：

```bash
kt web
```

两条路是同一个道理：Studio 管理对话，Terrarium 运行生物。

## 该用哪一层

- 要对单只生物的模块、事件队列、输出处理器或测试脚手架做完全的底层控制时，直接用 **`Agent`**。
- 要运行时拓扑（添加生物、连接频道、热插拔、观察引擎事件）时，用 **`Terrarium`**。
- 做 UI、服务、自动化或脚本，需要包、设置、运行中对话、已保存对话、连接策略、编辑器这些面向用户的管理能力时，用 **`Studio`**。

<a id="另请参阅"></a>

## 另见

- [生态瓶](multi-agent/terrarium.md)：Studio 包着的运行时引擎。
- [从 Python 使用](../guides/programmatic-usage.md)：怎么嵌入 `Studio` 和 `Terrarium`。
- [Studio](../guides/studio.md)：按任务组织的示例。
- [Python API](../reference/python.md)：签名和命名空间一览。
