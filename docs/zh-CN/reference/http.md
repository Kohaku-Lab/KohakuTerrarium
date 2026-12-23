---
title: HTTP API
summary: kt serve 的 REST 端点与 WebSocket 通道，含 request / response 结构。
tags:
  - reference
  - http
  - api
---

# HTTP 与 WebSocket API

套件内置 FastAPI server (`kt web`、`kt serve`、`python -m kohakuterrarium.api.main`) 暴露的所有 REST 端点与 WebSocket 通道。这个 API 是 Vue SPA 的后端，任何想从程序外控制代理与生态瓶的 client 都可以用它。

Serving 层和会话存储的结构请参见 [会话持久化概念](../concepts/impl-notes/session-persistence.md)。任务导向的用法请参见 [编程方式使用指南](../guides/programmatic-usage.md) 和 [前端布局指南](../guides/frontend-layout.md)。

## Server 配置

- 默认 host：`kt web` 和 `kt serve` 为 `127.0.0.1`；`python -m kohakuterrarium.api.main` 为 `0.0.0.0` (所有网络接口)，没有设置登录时会给出警告。
- 默认 port：`8001` (`kt web` 下面被占用会自动递增)。
- 覆盖：`python -m kohakuterrarium.api.main --host 127.0.0.1 --port 8080 [--reload]`。
- `KT_SESSION_DIR` 覆盖默认会话目录。
- CORS 全开：`allow_origins=["*"]`、所有方法、所有 header。
- 默认不需要登录：能连到这个 server 的人都可以在它的电脑上执行命令。请参见 [身份验证](../guides/authentication.md)。
- 版本字符串：`0.1.0`。没有 `/v1/` URL prefix。
- FastAPI auto-docs：`/docs` (Swagger UI)、`/redoc` (ReDoc)。

当 `create_app(static_dir=Path)` 收到有效的 SPA build 目录时：

- `/assets/*`：带 hash 的 build 资产。
- `/{path}`：SPA fallback，对任何未比对的路径送 `index.html`。
- `/api/*` 与 WebSocket 路由优先。

## Response 惯例

- 状态码：`200` 成功、`400` 输入错误、`404` 资源不存在、`409` 冲突、`500` server error。复制会话、创建生物或模块时是 `201`，关闭工作区时是 `204`。
- Payload 除非另注明，都是 JSON。
- 错误体为 `{"detail": "<message>"}`。Studio 层抛类型化的 `kohakuterrarium.errors` 异常；`api/app.py` 里的单一适配器负责映射（`NotFoundError` → 404、`ConflictError` → 409、`InvalidRequestError`/`ValueError` → 400、其他 `KTError` → 500）。
- 启动、恢复、结束与汇入会话可能需要一段时间。这些路由接受 `wait=false`：回答会是 `202` 和一个 `operation` id，
  之后用同一个请求加上 `operation=<id>` 读取进度，完成时读到结果。不写时，请求会等到完成。
- 设置了管理令牌时，修改设置、包、机器或这份安装的路由需要 `X-Admin-Token` 请求头；见
  [认证](../guides/authentication.md)。

---

## 首次设置

从界面接上模型。没有账号时，打开服务器的人就能设置；有账号时需要管理员身份或管理令牌。`lang` 为 `en`、`zh-TW` 或 `zh-CN`。

| 路由 | 作用 |
|---|---|
| `GET /api/setup` | 设置界面要显示的内容；第一个会话回答之前、也没有推迟设置时 `fresh` 为真，`logins` 列出 KT 正在读取的其他应用的登录，`practice` 是练习文件夹。无权设置的人只会得到 `{audience: "guest", reason, needed, texts}`，`reason` 为 `not_ready`、`admin_first`、`admin_token` 或 `sign_in`，不含任何主机信息。不需登录即可读取。 |
| `POST /api/setup/detect` | 在主机上寻找登录、key 与模型服务器，再返回同样的内容。 |
| `POST /api/setup/connect` | 检查一个选择，模型回答之后才保存。内容：`{kind, provider?, key?, base_url?, model?, same_computer?}`。指定另一个应用的登录，就是允许 KT 读取它。以 JSON 行流式返回：`attempt`、`ping`、`notice`、`check`、`sign_in`、`note`，最后是 `models`、`problem` 或 `done`。关闭连接即取消。 |
| `POST /api/setup/code` | 交出登录页面显示的代码：`{attempt, code}`。 |
| `POST /api/setup/approvals` | 生物改东西之前是否先询问：`{choice}` 为 `ask` 或 `free`。`free` 对正在运行的生物也生效。 |
| `POST /api/setup/start` | 准备第一只生物：`{choice}` 为 `ready` 或 `own`；不填就用设置时接上的那只。返回 `{creature, folder, message}`。 |
| `GET /api/setup/tutorial` | 练习用的会话与当前这一课：`{available, session_id, creature_id, demo, lesson, after, texts}`。 |
| `POST /api/setup/tutorial` | 教学的一步：`{action, demo?, lesson?}`。`start` 打开练习会话，`act` 做这一课的动作，`done` 标记 `lesson` 完成，`next` 到下一课，`leave` 结束，`remove` 删除练习文件夹。返回同样的内容；`act` 之后 `todo` 是 `{session_id, send, open, card}`：要发给生物的消息，或要显示的东西，`card` 为 `{title, lines}`。 |
| `POST /api/setup/answered` | 第一个问题已得到回答。 |
| `POST /api/setup/dismiss`、`POST /api/setup/reopen` | 停止或重新提供设置。 |
| `POST /api/setup/withdraw` | 不再使用另一个程序的登录：`{source}`。 |

## 开放了什么

**设置 → 检查** 的清单；启用账户时需要管理员角色或管理员令牌。不会因为清单里的任何一项而拒绝什么。

| 路由 | |
|---|---|
| `GET /api/audit` | `{findings, silent}`。每一项是 `{id, level, values, items, fix, title, meaning, node}`：`level` 为 `others`（别人能用到）或 `owner`；`items` 指出是哪里；`node` 是已连接的机器，主机本身为空。`silent` 列出没有回应的机器。 |
| `POST /api/audit/ask` | `{node?}` 上的新会话，在生物改动之前先询问。 |
| `POST /api/audit/forget` | 会话对一个始终允许的工具再次询问：`{node?, creature, tool}`。 |
| `PUT /api/auth/admin/registration` | 谁能创建账户，保存在 `config.toml`；需要管理员角色：`{mode}` 为 `open`、`invite_only` 或 `admin_only`。 |

## 运行中的会话

一个会话就是一张关系图：一只生物，或整个生态瓶，从设置或配方启动。`{creature_id}` 可以写生物的 id 或名称。

### 启动、列出与结束

| 方法 + 路径 | 用途 |
|---|---|
| `POST /api/sessions/active/creature` | 启动一只生物。内容：[`SessionStart`](#sessionstart)。返回会话，并带 `status: "running"`。 |
| `POST /api/sessions/active/terrarium` | 启动一份配方，内容相同。 |
| `GET /api/sessions/active` | 所有运行中的会话。机器没有回答时，它的会话以最后已知的状态列出，请求头 `X-KT-Unanswered-Nodes` 写出那台机器。 |
| `GET /api/sessions/active/{session_id}` | 一个会话，用它的 id，或其中一只生物的 id。 |
| `DELETE /api/sessions/active/{session_id}` | 停止会话。它仍然保存着，可以恢复。 |
| `POST /api/sessions/active/{session_id}/end` | 结束对话：停止它，并从打开的对话中删除。 |
| `POST /api/sessions/open/{conversation_id}/end` | 同上，用于可能没有在运行的对话；不会为此恢复它。 |
| `GET /api/sessions/active/{session_id}/creatures` | 会话里的生物。 |
| `POST /api/sessions/active/{session_id}/creatures` | 加入一只生物。内容：[`CreatureAdd`](#creatureadd)。 |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/rename` | 重命名生物：`{name}`。 |
| `POST /api/sessions/active/{session_id}/recipes` | 把一份配方加到运行中的会话：`{config_path}`。 |
| `GET /api/sessions/restore-state` | 服务器重新启动后恢复了哪些会话，哪些没有成功。 |
| `POST /api/sessions/restore-state/retry`、`POST /api/sessions/restore-state/dismiss` | 再试一次其中一个，或不再列出它：`{path}`。 |

会话的内容是 `{"session_id", "name", "creatures", "channels", "created_at", "config_path", "pwd",
"pwd_exists", "has_root", "home_node"}`。`home_node` 是运行它的机器，`_host` 表示服务器自己。

`/api/sessions/active/agents`（一只生物的会话）与 `/api/sessions/active/terrariums`（多只生物的）返回同样的
会话，格式供较旧的客户端使用：

| 方法 + 路径 | |
|---|---|
| `GET \| POST /api/sessions/active/agents` | 列出，或启动：返回 `{"agent_id", ...}`。 |
| `GET \| DELETE /api/sessions/active/agents/{creature_id}` | 读取或停止。 |
| `POST /api/sessions/active/agents/{creature_id}/rename` | 重命名。 |
| `GET \| POST /api/sessions/active/terrariums` | 列出，或启动：返回 `{"terrarium_id", "status"}`。 |
| `GET \| DELETE /api/sessions/active/terrariums/{session_id}` | 读取或停止。 |
| `POST /api/sessions/active/terrariums/{session_id}/rename` | 重命名。 |

### 频道与接线

`{topology}` 代表 `/api/sessions/topology/{session_id}`，`{wiring}` 代表
`/api/sessions/wiring/{session_id}/creatures/{creature_id}`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {topology}/channels` | 会话的频道。 |
| `POST {topology}/channels` | 加入一个。内容：[`ChannelAdd`](#channeladd)。 |
| `GET \| PATCH \| DELETE {topology}/channels/{channel}` | 读取一个；修改 `description` 或 `closed`；删除。删除或切断可能把会话分成两个。 |
| `POST {topology}/channels/{channel}/rename` | 重命名：`{name}`。 |
| `POST {topology}/channels/{channel}/send` | 发送消息。内容：[`ChannelSend`](#channelsend)。返回 `{"message_id", "status": "sent"}`。`held_for` 是当前离线、回来后会收到的机器，`not_delivered_to` 是没有送达的。 |
| `POST {topology}/creatures/{creature_id}/wire` | 让生物收听频道，或在频道上发言。内容：[`WireChannel`](#wirechannel)。 |
| `DELETE {topology}/creatures/{creature_id}/wire` | 取消它，内容相同。 |
| `POST {topology}/connect` | 连接两只生物：`{sender, receiver, channel?}`。来自两个会话的生物会让它们合成一个。 |
| `POST {topology}/disconnect` | 切断连接，内容相同。 |
| `POST /api/sessions/topology/{a_session_id}/merge/{b_session_id}` | 把两个会话合成一个。查询参数：`channel`，要使用的现有频道。返回 `{"session_id", "merged"}`。 |
| `GET \| POST {wiring}/outputs` | 生物的[输出接线](../guides/terrariums.md#输出接线)，或新增一条：`{to, with_content?, prompt?, prompt_format?, allow_self_trigger?}`。 |
| `DELETE {wiring}/outputs/{edge_id}` | 删除一条接线。 |
| `GET {wiring}/sinks`、`DELETE {wiring}/sinks/{sink_id}` | 接在生物上的其他输出。列表永远是空的。 |

### 和生物说话

在下面几张表里，`{creature}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}`。
[聊天 WebSocket](#ws-wssessionssession_idcreaturescreature_idchat) 会流式传输，这些路由不会。

| 方法 + 路径 | 用途 |
|---|---|
| `POST {creature}/chat` | 发送消息并等待完整的回答。内容：[`AgentChat`](#agentchat)。返回 `{"response"}`。 |
| `POST {creature}/input` | 交出消息，不等回答：`{content, event_id, branch_view?}`。生物的机器离线时，回答里会有 `waiting`。 |
| `GET {creature}/input`、`GET /api/sessions/{session_id}/input` | 正在等机器回来的消息，一只生物的或整个会话的。 |
| `DELETE {creature}/input/{event_id}` | 收回一条。已经发送时 `withdrawn` 是 false。 |
| `POST {creature}/command` | 运行 [slash 命令](builtins.md#用户命令)。内容：[`SlashCommand`](#slashcommand)。 |
| `GET {creature}/command-inventory` | 这只生物有的命令与 skill。 |
| `POST {creature}/interrupt` | 停止当前这一轮，生物仍在。写上 `{"send_now": true}` 表示这一轮让给用户的消息，模型会知道哪些请求被中断。返回 `{"status": "interrupted"}`。 |
| `POST {creature}/start`、`POST {creature}/stop` | 启动或停止生物本身。 |

### 重新回答、修改、退回

#### `POST {creature}/regenerate`

用当前的模型与设置重新回答，成为新的分支。新的回答从旧回答的起点开始：问题、中途加入这一轮的消息，以及这一轮较早的
回答都会保留。`turn_index` 或 `target` 可以指定较早的一轮；它之后的各轮不在新的分支里。
这一轮结束时返回
`{"status": "completed", "turn_index", "branch_id", "parent_branch_path", "execution_error", "request_id"}`。

#### `POST {creature}/messages/{msg_idx}/edit`

修改用户的一条消息并重新回答，成为新的分支。内容：[`MessageEdit`](#messageedit)。

- `on_busy: "reject"`（默认）在一轮、压缩、排队的输入或后台作业进行中时返回 409。`on_busy: "clear"`（网页界面使用）会停止
  正在运行的一轮、进行中的压缩，以及被取代的各轮的作业，然后在排队的输入之前回答。较早各轮的作业会继续。
- 这段期间到达的输入会在之后的一轮运行。
- 被拒绝的修改返回 409，内容是 `detail: {"code", "message"}`。
- 回答和 `regenerate` 相同，以上规则也适用于它。`capabilities` 写着 `history_edit: false` 的生物（例如外部 harness）两者都不能用。

#### `POST {creature}/messages/{msg_idx}/rewind`

在一条消息处截断对话，不重新回答。返回 `{"status": "rewound"}`。

### 读取发生过的事

| 方法 + 路径 | 用途 |
|---|---|
| `GET {creature}/history` | 历史的一页。`{creature_id}` 可以是 `ch:<channel>`。查询参数：`limit`、`before`、`after`、`stream`、`history_id`、`since_event_id`；`shared_paths=true` 让每条分支路径只送一次。一次要求整份记录会被拒绝。 |
| `GET {creature}/history/detail` | 页面里只有预览的值：`stream`、`ref`、`history_id`。 |
| `GET {creature}/events/{event_id}` | 一个事件的完整内容，例如工具的全部输出。 |
| `GET {creature}/branches` | 每一轮的分支：`{"turns": [{"turn_index", "branches", "latest_branch"}]}`。 |
| `GET {creature}/subagents/conversation` | 子代理的对话，运行中的或已保存的：`job_id`，或 `name` 与 `run`。 |
| `POST {creature}/subagents/{name}/send` | 写消息给运行中的子代理：`{content, job_id?}`。 |
| `GET {creature}/jobs` | 运行中的作业。 |
| `POST {creature}/tasks/{job_id}/stop` | 停止一个作业。 |
| `POST {creature}/promote/{job_id}` | 让运行中的调用改到后台继续。 |

### 运行中生物的设置

| 方法 + 路径 | 用途 |
|---|---|
| `POST {creature}/model` | 切换模型：`{model}`。 |
| `GET \| PUT {creature}/working-dir` | 工作目录：`{path}`。 |
| `GET {creature}/plugins`、`POST {creature}/plugins/{plugin_name}/toggle` | 插件，以及打开或关闭其中一个：`{enabled}`。[模块](#运行中生物的模块)同时涵盖插件与工具。 |
| `GET \| PUT {creature}/native-tool-options` | 由提供者运行的工具的选项：`{tool, values}`。 |
| `GET {creature}/triggers` | 作用中的触发器：`trigger_id`、`trigger_type`、`running`、`created_at`。 |
| `GET {creature}/system-prompt` | 模型实际收到的 system prompt：`{"text"}`。 |
| `GET {creature}/env` | 它的机器的 `{"pwd", "env"}`，不含看起来像凭证的值。受限账户不能使用。 |
| `GET \| PATCH {creature}/scratchpad` | [记忆](#get--put-apisessionssession_idcreaturescreature_idmemory)，格式是 `{key: value}`；`null` 删除一个键。 |

---

## 目录

已经安装了什么、可以启动什么。用 `on_node` 指定另一台机器。

### 设置、模型与命令

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/catalog/creatures-scan` | 可以启动的生物：`[{"name", "path", "description"}]`。 |
| `GET /api/catalog/terrariums-scan` | 同上，生态瓶。 |
| `GET /api/catalog/models` | 所有设置好的模型，以及能不能使用。 |
| `GET /api/catalog/commands` | Slash 命令：`[{"name", "aliases", "description", "layer"}]`。 |
| `GET /api/catalog/server-info` | `{"cwd", "workdir", "platform"}`。`workdir` 是没有另选文件夹时，新会话开始的位置：有账户时是账户自己的文件夹，否则等于 `cwd`。 |
| `GET /api/catalog/server-info/diagnostics` | 服务器的版本、路径与状态，可以贴进问题报告。 |

### 包与市集

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/catalog/packages` | 本机与已安装的生物、生态瓶与模块。`source` 是 `local` 或包名称。 |
| `POST /api/catalog/packages/install` | 从 git 网址安装：`{url, name?}`。 |
| `POST /api/catalog/packages/uninstall` | 删除：`{name}`。 |
| `POST /api/catalog/packages/{name}/update`、`POST /api/catalog/packages/update-all` | 更新一个，或所有来自 git 的包。 |
| `GET /api/catalog/packages/{name}/files` | 包里的文件。 |
| `GET \| PUT /api/catalog/packages/{name}/files/{path}` | 读取或写入一个：`{content, sha256_expected?}`。写上杂凑值时，之后被改过的文件不会被覆盖。 |
| `GET /api/catalog/registry` | 内附登录文件里列出的保存库。 |
| `GET /api/catalog/marketplace/packages`、`GET /api/catalog/marketplace/packages/{name}` | 所有[来源](../guides/packages.md)的包，或其中一个的详细数据。 |
| `GET /api/catalog/marketplace/search` | 搜索：`q`、`tag`、`author`。 |
| `POST /api/catalog/marketplace/install` | 安装 `{spec, name?, editable?}`，例如 `@kt-biome`。 |
| `POST /api/catalog/marketplace/refresh` | 重新读取所有来源。 |
| `GET \| POST \| DELETE /api/catalog/marketplace/sources` | 列出来源、加入一个（`{url, alias?}`），或删除一个（查询参数 `target`，它的网址或别名）。 |
| `GET /api/registry/extensions`、`GET /api/registry/extensions/{kind}/{name}` | 已安装包带来的模块，或其中一个。 |

### KT 内置的内容

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/catalog/builtins/tools`、`GET /api/catalog/builtins/subagents`、`GET /api/catalog/builtins/triggers`、`GET /api/catalog/builtins/plugins` | 工具、子代理、触发器与插件：内置的、工作区的与包的。 |
| `GET /api/catalog/builtins/inputs`、`GET /api/catalog/builtins/outputs` | 输入与输出模块。 |
| `GET /api/catalog/builtins/tools/{name}/doc`、`GET /api/catalog/builtins/subagents/{name}/doc` | 模型得到的说明。 |
| `GET /api/catalog/builtins/models`、`GET /api/catalog/builtins/embedding_presets` | 模型配置文件与 embedding 默认组。 |
| `GET /api/catalog/builtins/plugin_hooks` | 插件可以使用的[钩子](plugin-hooks.md)。 |
| `GET /api/catalog/skills`、`POST /api/catalog/skills/{name}/toggle` | 工作区的 skill，以及打开或关闭其中一个。 |

### Studio：工作区里的生物与模块

[Studio](../guides/studio.md) 在一个打开的工作区文件夹里工作。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/catalog/workspace`、`GET /api/catalog/workspace/project` | 打开的工作区，以及属于它的内容。 |
| `POST /api/catalog/workspace/open`、`POST /api/catalog/workspace/close` | 打开文件夹（`{path}`），或关闭它。 |
| `GET \| POST /api/catalog/creatures` | 列出生物，或创建一只：`{name, base_config?, description?, starter?, purpose?, model?, fork_from?}`。 |
| `GET \| PUT \| DELETE /api/catalog/creatures/{name}` | 读取、保存（`{config, prompts}`）或删除（`confirm=true`）。 |
| `GET \| PUT /api/catalog/creatures/{name}/prompts/{rel}` | 一个 prompt 文件：`{content}`。 |
| `GET /api/studio/starters`、`POST /api/studio/starters/preview` | 新的生物或模块可以从什么开始，以及会得到哪些文件。 |
| `GET \| POST /api/catalog/modules/{kind}` | 列出一类模块（`tools`、`plugins`……），或创建一个：`{name, template?, plug_into?}`。 |
| `GET \| PUT \| DELETE /api/catalog/modules/{kind}/{name}` | 读取、保存或删除。 |
| `POST /api/catalog/modules/{kind}/{name}/check` | 像生物一样加载保存好的模块：`{"ok", "errors", "loaded"}`。 |
| `GET /api/catalog/modules/{kind}/{name}/wiring` | 生物的设置里怎么写这个模块，以及哪些生物用了它。 |
| `POST /api/catalog/modules/{kind}/{name}/plug`、`POST /api/catalog/modules/{kind}/{name}/unplug` | 把它放进生物或拿出来：`{creatures: [...]}`。 |
| `GET \| PUT /api/catalog/modules/{kind}/{name}/doc` | 它的说明：`{content}`。 |
| `POST /api/catalog/schema` | 模块的选项：`{kind, name?, type?, module?, class_name?}`。 |
| `GET /api/catalog/templates`、`POST /api/catalog/templates/render` | 代码范本，以及填好的一份：`{id, context}`。 |
| `POST /api/catalog/validate/creature`、`POST /api/catalog/validate/module` | 不保存，只检查设置（`{config}`）或源码（`{kind, source}`）。 |
| `POST /api/catalog/manifest/sync` | 把模块写进工作区的 `kohaku.yaml`：`{kind, name}`。 |

`{pkg}` 代表 `/api/studio/packages/{name}`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/studio/packages`、`GET {pkg}` | 已安装的包，以及各自的内容。 |
| `GET {pkg}/creatures`、`GET {pkg}/modules/{kind}`、`GET {pkg}/tools`、`GET {pkg}/plugins`、`GET {pkg}/triggers`、`GET {pkg}/io`、`GET {pkg}/skills` | 其中一类内容。 |
| `GET /api/studio/meta/health`、`GET /api/studio/meta/version` | Studio 有没有回答，以及各部分的版本。 |

### 第二个地址

有些路由在第二个地址上有同样的回答：

| 第二个地址 | 等同于 |
|---|---|
| `/api/configs/creatures`、`/api/configs/terrariums` | `/api/catalog/creatures-scan`、`/api/catalog/terrariums-scan` |
| `/api/configs/…` | `/api/catalog/…`，用于 `models`、`commands` 与 `server-info` |
| `/api/registry/…` | `/api/catalog/packages/…`；`/api/registry/remote` 是 `/api/catalog/registry` |
| `/api/studio/catalog/…` | `/api/catalog/builtins/…` |
| `/api/studio/…` | `/api/catalog/…`，用于 `creatures`、`modules`、`skills`、`templates`、`validate` 与 `workspace` |
| `/api/studio/module_schema`、`/api/studio/workspace/manifest/sync` | `/api/catalog/schema`、`/api/catalog/manifest/sync` |
| `/api/persistence/saved/…` | `/api/sessions/…`，用于列表、`stats`、`disk-usage` 与删除 |
| `/api/persistence/{family}/{session_name}/…` | `/api/sessions/{session_name}/…`，family 是 `artifacts`、`fork`、`history`、`resume` 或 `viewer` |
| `WS /ws/sessions/{session_name}/memory/build` | `WS /ws/sessions/{session_name}/search/build` |

---

## 会话

### `GET /api/sessions`

列出已存的会话。

Query 参数：

| 参数 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `limit` | int | `20` | 最多返回几个。 |
| `offset` | int | `0` | 跳过 N 个。 |
| `search` | str | （无） | 依名字、config、代理、preview 过滤 (不分大小写)。 |
| `refresh` | bool | `false` | 强制重建索引。 |
| `project` | str | （无） | 只列这个项目 id 的会话（见 [项目](#项目-projects)）；`none` = 没有工作文件夹的会话。 |

Response：

```json
{
  "sessions": [
    {
      "name": "...", "filename": "...", "config_type": "agent|terrarium",
      "config_path": "...", "agents": [...], "terrarium_name": "...",
      "status": "...", "created_at": "...", "last_active": "...",
      "preview": "...", "pwd": "...",
      "project": {"id": "p_1a2b3c4d5e6f", "name": "repo-x"}
    }
  ],
  "total": 123,
  "offset": 0,
  "limit": 20
}
```

Side effect：索引在第一次请求或 30 秒过后会重建。

每一行还带 `"project": {"id", "name"}`（该会话所属的项目，见 [项目](#项目-projects)）
或 `null`。开启多用户认证时，列表只读取当前用户自己的会话目录。

### `GET /api/sessions/open`

会话栏：正在运行的 runtime，加上仍标记为打开的已存对话。返回 JSON 数组；每行有
`id`、`conversation_id`、`runtime_id`、`saved_name`、`config_name`、`type`、
`status`、`is_live`、`pwd`、`node_id`、`creatures`、`last_active` 和 `project`
（`{"id", "name"}` 或 `null`，规则与 `GET /api/sessions` 相同），还有 `kept_by`：
Gem 自己住的会话是 `{"kind": "gem", "id"}`，其他是 `null`；`GET /api/sessions` 的行也有。运行中的行另有 `turn`（`state`、
`started_at`、`ended_at`、`creature`，以及正在执行的工具或子代理名称 `job`，没有时为
`null`；状态不明时整个为 `null`）、`waiting`（正在等用户回答的生物名称）与 `asks`（各自的问题：
`creature`、`id`、`tool` 和 `subagent`（不是工具审批时为空），以及 `text`，即调用或问题的第一行，
最多 200 个字符）。所列是该生物最早的一个未答问题，`count` 是它未答问题的总数。

### `DELETE /api/sessions/{session_name}`

删掉一个会话。接受 stem 或完整档名。加上 `?artifacts=true` 时，图片、视频和其他文件也会删除，除非另一个已保存的会话可能还要显示它们；默认保留。运行过该会话的机器上的副本也会删除，其文件遵循同一规则：立即删除，或在该机器回来后删除。

Response：`{"status": "deleted", "name", "files", "artifacts", "node", "node_waits"}`。`artifacts` 是 `none`（没有这类文件）、`kept` 或 `deleted`；`node` 是有副本的机器名（没有则为空），`node_waits` 表示它尚未删除。

### `GET /api/sessions/{session_name}/deletion`

删除会话会涉及什么，用于删除前的确认：`files` 与 `bytes`（图片、视频和其他文件）、`shown_elsewhere`（另一个已保存的会话可能还要显示它们，因此会保留）、`pearls`、`node` 和 `node_away`。

### `POST /api/sessions/{session_name}/resume`

恢复一个已存的会话。

- Response：`{"instance_id", "type": "agent"|"terrarium", "session_name"}`。
- 状态码：`200`、`400` (前缀有歧义)、`404`、`500`。

### `GET /api/sessions/{session_name}/history`

会话 metadata 与可用 target。

- Response：`{"session_name", "meta", "targets"}`，targets 包含代理名称、`"root"`、`"ch:<channel>"`。

### `GET /api/sessions/{session_name}/history/{target}`

只读的已存历程。`target` 要 URL-encode，接受 `"root"`、生物名称、或 `"ch:<channel_name>"`。

- Query：`shared_paths=true` 时每条分支路径只发送一次，放在 `history_page.branch_paths`；每一项是 `[kept, added]`，即前一项的前 `kept` 对再接上 `added`，事件用 `parent_branch_path_ref` 指出自己的路径。
- Response：`{"session_name", "target", "meta", "messages", "events"}`。

### `GET /api/sessions/{session_name}/search`

在已存会话上跑 FTS5 / semantic / hybrid 搜索。

Query 参数：

| 参数 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `q` | str | 必填 | Query。 |
| `mode` | `auto\|fts\|semantic\|hybrid` | `auto` | 搜索模式。 |
| `k` | int | `10` | 最多回几笔。 |
| `agent` | str | （无） | 依代理过滤。 |
| `type` | str，可重复 | （无） | 只要这些类型的事件：`user`、`text`、`tool_call`、`tool_result`、`trigger`、`channel`、`subagent`。其他值返回 `400`。 |
| `tool` | str | （无） | 只要这个工具的调用与结果。 |

Response：`{"session_name", "query", "mode", "k", "count", "results"}`。每笔 result：`{content, round, block, agent, block_type, score, ts, tool_name, channel}`。

Side effect：未建索引的事件会索引起来 (幂等)；代理执行中会用 live embedder，否则从 config 加载。

### `WS /ws/sessions/{session_name}/search/build`

建立会话的搜索索引并发送进度。Query 参数：`embedder`、`model`、`dimensions`、`force`。一个会话同时只能有一次建立。每个 frame 是 `{"phase", "percent", "blocks_indexed", "blocks_total", "agent", "job_id"}`，最后一个是 `{"status": "ok"|"failed"|"cancelled", "error", "stats", "job_id"}`。连接关闭后建立仍会继续。

### `GET /api/jobs/{job_id}`

长时间工作（例如建立索引）的状态：`{"job_id", "operation", "state", "version", "progress", "started_at", "finished_at", "error", "result"}`。`state` 为 `running`、`done`、`failed` 或 `cancelled`；`done` 时才有 `result`。加上 `wait`（秒，最多 20）时，要等到工作比版本 `seen` 更新才返回。结束的工作可读取十分钟；未知的编号返回 `404`。

### `DELETE /api/jobs/{job_id}`

停止执行中的工作，返回它最后的状态。

### `GET /api/sessions/{session_name}/artifacts/{filepath}`

传回存在会话旁边 `<session>.artifacts/` 目录里的文件，例如 `image_gen` 产生的图片。

- `filepath` 相对于那个目录（例如 `generated_images/cat.png`）。
- 绝对路径与 `..` 会以 `400` 拒绝。
- 没有文件或没有这个目录时返回 `404`。
- MIME 类型由文件名推测；`Range` 的用法与 `GET /api/files/raw` 相同。
- 另一台机器上的会话，还没复制过来的文件会从那里读取。

### 查看已保存的会话

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/sessions/stats`、`GET /api/sessions/disk-usage` | 所有会话的统计，以及它们和文件占用的空间。 |
| `GET /api/sessions/{session_name}/summary` | 会话在做什么，以及它的数字。查询参数：`agent`。 |
| `POST /api/sessions/{session_name}/summary/refresh`、`PUT /api/sessions/{session_name}/summary/text` | 重新写摘要，或放上你自己的：`{text}`。 |
| `PUT /api/sessions/{session_name}/title` | 命名：`{title}`。空白文字会清除名称。 |
| `PUT /api/sessions/{session_name}/project` | 移到另一个项目的文件夹：`{project_id}`。移动进行中时返回 `202`。 |
| `GET /api/sessions/{session_name}/exchanges` | 最后几次问答。查询参数：`agent`、`limit`。 |
| `GET /api/sessions/{session_name}/turns` | 每一轮的时间与 token。查询参数：`agent`、`from_turn`、`to_turn`、`limit`、`offset`、`aggregate`。 |
| `GET /api/sessions/{session_name}/timeline` | 每个事件的开始与结束时间。 |
| `GET /api/sessions/{session_name}/events` | 原始事件。查询参数：`agent`、`turn_index`、`types`、`from_ts`、`to_ts`、`limit`、`cursor`。 |
| `GET /api/sessions/{session_name}/history/{target}/detail` | 历史页面里只有预览的值：`stream`、`ref`、`history_id`。 |
| `GET /api/sessions/{session_name}/subagents`、`GET /api/sessions/{session_name}/subagents/conversation` | 子代理的运行纪录，以及其中一次的对话。 |
| `GET /api/sessions/{session_name}/tree` | 它从哪个会话复制而来、有哪些从它复制，以及附加在它上面的代理。 |
| `GET /api/sessions/{session_name}/diff` | 和另一个会话的差异：`other`、`agent`。 |
| `GET /api/sessions/{session_name}/export` | 对话纪录：`format` 是 `md`、`html` 或 `jsonl`。 |
| `GET /api/sessions/{session_name}/artifact-path/{filepath}` | 会话的文件在服务器上的位置。 |
| `POST /api/sessions/{session_name}/fork` | 复制到某个事件为止：`{at_event_id, mutate?, name?}`。会把一个作业切成两半时返回 `409`。 |
| `POST /api/sessions/{session_name}/resume/preflight` | 恢复之前，检查它的工作文件夹还在不在。 |
| `GET /api/sessions/{session_name}/search/status` | 有没有向量索引。 |
| `POST /api/sessions/{session_name}/search/build` | 检查创建索引的请求，并返回负责创建的 WebSocket 地址：`{embedder?, model?, dimensions?, force?}`。 |

---

### 运行中生物的模块

模块是运行中生物可在运行时配置的部分：插件、provider 原生工具（`native_tool`）或一般工具（`tool`）。
`{creature_id}` 接受生物 id、其显示名称，或该生物在会话恢复之前用过的 id。

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/modules`

返回 `{"modules": [...]}`。每个已注册的工具都会列出，包括没有运行时选项的工具。条目格式：

```json
{
  "type": "tool",
  "name": "lab_query",
  "description": "...",
  "schema": {},
  "options": {},
  "enabled": true,
  "origin": {"kind": "mcp", "name": "sandbox-lab", "label": "mcp:sandbox-lab"},
  "configured_options": {}
}
```

- `tool` 与 `native_tool` 条目带有 `origin`。`kind` 为 `builtin`、`package`、`custom`、
  `plugin`、`mcp`、`runtime` 之一；`label` 是显示用格式（`builtin`、`package:kt-biome`、`plugin:ui.apps` 等）。
- 插件、工具与原生工具的 `enabled` 都是布尔值。
- 插件条目另外带有 `priority` 与 `configured_enabled`。

#### `POST /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/toggle`

切换模块。插件的响应为 `{"name", "enabled"}`。对 `tool` / `native_tool`，会为此生物
关闭或开启该工具（对模型隐藏、调用时拒绝、随会话保存），并返回
`{"name": "lab_query", "enabled": false, "warning": ""}`；关闭框架工具（`info`、`skill`、
`send_channel`、`group_send`）时 `warning` 不为空。找不到该类型与名称的模块时返回 404
（provider 原生工具必须使用 `native_tool`）。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options`

读取 `{"type", "name", "schema", "options"}`，或套用 `{"values": {...}}`。没有运行时选项的工具，其 `schema` 为空。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/memory`

生物记忆里的笔记，新的在前：`{"notes": [{"name", "text", "where", "by", "at", "change_id", "secret", "after_web"}]}`。`by` 是 `creature`、`user`，或旧会话留下的 `earlier`；团队与保留的笔记还可能是 `creature:<name>`，保留的文件被手动编辑过则是 `outside`；`secret` 是 `masked`（密钥已被遮住）或 `maybe`（文本里可能有密码），`after_web` 表示写下它之前读过网络内容。`where` 是 `session`、`team` 或 `kept`。笔记之外，`kept` 说明谁共用保留的笔记、放在哪个文件夹：`{"kind": "project" | "creature" | "folder", "name", "path"}`，不能保留时为 `null`；`team` 为 true 表示 graph 里有其他生物会看到团队笔记。

`PUT` 接受 `{"name", "text", "base", "where"}` 并返回笔记；会话的笔记以 `"where": "team"` 或 `"kept"` 保存就会移过去；`text: null` 删除该笔记。带上 `base`（你编辑的那一版的 `change_id`，新笔记用 `""`）时，若笔记在那之后改过就不动它，并放在 `conflict` 返回；不带则一律保存。不能用的名字返回 400。`GET` / `PATCH .../scratchpad` 仍以 `{key: value}` 的形式可用。

#### 由谁建立，以及生成上限

生物带有 `parent_creature_id` 与 `spawn`；频道带有 `creator` 与 `closed`。`spawn` 中，
`limit` 是它下面可以活着多少生物，`child_limit` 是它的新孩子下面可以有多少，
`generation` 是它在这条线的第几代（0：特权），`first` 与 `ratio` 是这条线的规则。
`null` 表示不限。

| 方法 + 路径 | 用途 |
|---|---|
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | 移除一只生物。它的孩子与频道交给它的创建者；加上 `?subtree=true` 会把它下面的全部一起移除。 |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | 变更它的上限：body 为 `limit`（这只生物；特权生物返回 400）、`first` 与／或 `ratio`（整条线）。数量是从 0 起的整数或 `"unlimited"`，`ratio` 为 0 到 1，`"default"` 清除设定。返回 `{"spawn"}`。 |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | 变更频道：body 为 `description` 与／或 `closed`。返回该频道。 |

### 运行中生物的 job

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/jobs/{job_id}/output`

一个运行中或已结束的 job 写出的内容：
`{"job_id", "text", "start", "cursor", "live", "running", "state", "error", "duration"}`。
不带 `after` 时最多返回最后 2,000 行；把上一次的 `cursor` 作为 `after` 就能接着读。
`start` 和 `cursor` 是字节位置；`start` 大于 `after` 表示中间有内容被略过。
输出只在结束时才出现的 job（在 sandbox 中执行的命令、不是命令的工具），`live` 为 false。
job 不存在时返回 404。

---

### 珍珠：生物做出来的东西，带版本

珍珠是生物做的网页（`show_app`）或图片（`canvas_image`）。每次改动都是一个
版本，保存在会话里。`{base}` 代表
`/api/sessions/{session_id}/creatures/{creature_id}/pearls`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {base}` | `{"recorded", "pearls": [{"pearl_id", "kind", "title", "surface", "versions": [...]}]}`，旧版本在前。生物没有会话时 `recorded` 为 `false`。Query `branch_view`：JSON 对象 `{"<turn>": <branch>}`；不给则用生物当前选中的分支。 |
| `GET {base}/{pearl_id}/versions/{version_id}` | 一个版本。网页带有 `html`、`data`、`allowed_hosts` 和 `state`。 |
| `GET {base}/{pearl_id}/versions/{version_id}/content` | 内容文件。内容不会改变，可以缓存。 |
| `GET /api/sessions/{session_id}/pearls` | 一次取得会话中所有生物的列表：`{"creatures": {"<creature_id>": <同 GET {base}>}}`。几秒内读不到的生物不会列出。 |
| `POST {base}/{pearl_id}/versions/{version_id}/restore` | 把该版本追加为最新版本，返回更新后的列表。已经是最新版本时返回 `409`。 |

版本包含 `version_id`、`number`、`title`、`media_type`、`size`、`made_by`
（`creature` 或 `user`）、`made_at` 和 `change`（`kind`：`made`、`edited`、
`replaced`、`updated`、`data` 或 `restored`）。未知版本返回 `404`。每有新版本，
已连接的客户端会收到一个 `pearl_version` 帧。

---

## 项目 (Projects)

项目是某个节点上的一个工作文件夹。会话属于最深的那个项目：项目文件夹等于会话的
`pwd`，或是它在同一节点上的上层文件夹；没有 `pwd` 的会话是 *未归类* (unassigned)。
**发现的**项目来自会话历史（每个不在已存项目里、也不在其他会话文件夹里的不同
`pwd`）。**已存的**项目是用户添加或修改过的，存在配置目录的 `projects.json`
（开启多用户认证时，每个用户一份 `users/<id>/projects.json`）。项目 `id` 是稳定的：
发现的项目被保存后 id 不变。

项目对象 (`P`)：

```json
{
  "id": "p_1a2b3c4d5e6f", "path": "/home/me/repo-x", "node": null,
  "name": "repo-x", "pinned": false, "hidden": false, "saved": false,
  "exists": true, "session_count": 12, "running_count": 1,
  "last_active": "2026-11-20T10:00:00+00:00"
}
```

`node` 为 `null` 表示本机，否则是 worker 节点 id。`name` 默认为文件夹最后一段。
`exists` 表示文件夹在本机是否存在（远程节点为 `null`）。`running_count` 统计运行中的
会话；`session_count` / `last_active` 来自会话索引。

### `GET /api/projects`

- Query：`include_hidden`（bool，默认 `false`）。
- Response：`{"projects": [P, ...], "unassigned": {"session_count",
  "running_count", "last_active"}}`。顺序：置顶在前，然后按 `last_active`
  由新到旧，再按名字。

### `POST /api/projects`

- Body：`{"path": str, "node": str|null, "name": str|null}`。
- Response：`P`（已存）。添加已保存的文件夹会返回该项目（给了 `name` 就改名，
  若被隐藏则重新显示）。
- 本机文件夹不是已存在的绝对路径目录时返回 `400`。

### `PATCH /api/projects/{id}`

- Body：`{"name": str|null, "pinned": bool, "hidden": bool}` 中任意字段。只改传入的
  字段；`"name": null` 恢复默认名。修改发现的项目会将其保存。
- Response：`P`。未知 id 返回 `404`。

### `DELETE /api/projects/{id}`

忘记一个已存项目。不动它的会话；仍有会话的文件夹会以发现的项目重新出现。

- Response：`{"status": "forgotten", "id"}`。没有该 id 的已存项目时返回 `404`。

开启多用户认证时，所有项目路由都跟随请求的用户（不需要 admin token）。

### 项目与会话的顺序

| 方法 + 路径 | 用途 |
|---|---|
| `PUT /api/projects/order` | 一台机器上项目的顺序：`{order, node?, pinned?, include_hidden?}`。 |
| `GET \| PUT /api/projects/{project_id}/session-order` | 一个项目里已保存会话的顺序：`{order: [...]}`。 |

---

## Gem

调用者账号的 [Gem](../guides/gems.md)。开启账号时，未登录得到 401。

| Method + path | 用途 |
|---|---|
| `GET /api/gems` | 账号的所有 Gem：状态、下次醒来、未完成项目、新结果，以及 `ringing`（`id`、`at`、`text`）：已经到通知时间的未读结果。 |
| `POST /api/gems` | 新增一个：`name`、`purpose`、`looks_after`、`creature`、`model`、`color`、`settings`。它立刻醒来。 |
| `GET /api/gems/options` | 节奏、可用的时间写法与默认设置。 |
| `GET \| PATCH \| DELETE /api/gems/{gem_id}` | 读取（含所有设置）、修改给出的字段，或移除。会话留着。 |
| `POST /api/gems/{gem_id}/open` | 加载它的会话；返回可对话的 `session_id` 与 `creature_id`。 |
| `POST /api/gems/{gem_id}/wake` | 立刻叫醒。 |
| `POST /api/gems/{gem_id}/rest` | 休息到第二天早上或 `until`；`end: true` 结束休息。 |
| `GET /api/gems/{gem_id}/diary` | 每次醒来的记录，最新的在前。Query：`limit`、`before`。 |
| `GET \| POST /api/gems/{gem_id}/work` | 它的清单，或新增一项：`what`、`state`、`note`、`wake`。 |
| `PATCH \| DELETE /api/gems/{gem_id}/work/{item_id}` | 修改或移除一项；空的 `wake` 取消它的时间。 |
| `GET /api/gems/{gem_id}/results` | 它告诉用户的结果，最新的在前。 |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` | 标记为已读。 |
| `GET /api/gems/{gem_id}/chat` | 已安装的聊天应用与设置步骤，以及这个 Gem 的机器人：状态、问题、地点、谁会被听到。所有者把代码发给机器人之前有 `pair`（`{code, url}`）。 |
| `POST /api/gems/{gem_id}/chat/links` | 连接机器人：`app`、`token`、`language`。不行时是 400，并用一句话说明该按哪里。 |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` · `DELETE /api/gems/{gem_id}/chat/links/{link_id}` | 再问一次应用并重新连接；或移除机器人与它的 token。 |
| `PATCH \| DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` | 修改 `kind`（`mine`、`group`）、`everybody`、`people`（`{id: 名字}`）、`collect_seconds`（`null`：`mine` 为 2，`group` 为 10）、`shows_typing`；或忘掉这个地点。 |

---

## 共生者

在 KT 外面管理调用者账号的整个 KT 的 Agent，见[共生者](../guides/symbionts.md#整个-kt)。账号和 laboratory host 的规则和 Gem 相同。

| 方法与路径 | 用途 |
|---|---|
| `GET /api/symbionts` | `symbionts`：`id`、`name`、`here`、`waiting`、`last_seen`、`left`、`unread`、`open_work`，已离开的也在内；`invitations`：`guest_id`、`expires_at`。 |
| `POST /api/symbionts/invitations` | 一次性的 `code`，只在这个响应里给，另有 `guest_id` 和 `expires_at`。 |
| `DELETE /api/symbionts/{id}` | 请它离开，或收回邀请；记录保留。 |
| `DELETE /api/symbionts/{id}/record` | 删除已离开的那一位的记录。 |
| `GET /api/symbionts/{id}/timeline` | `entries`（新的在前）和 `more`。查询参数：`limit`、`before`（一个 `seq`）。 |
| `GET /api/symbionts/{id}/work` | 它的清单。 |
| `POST /api/symbionts/{id}/messages` | 用户写给它的话：`text`。 |
| `POST /api/symbionts/{id}/read` | 用户已看过到 `seq` 为止的内容。 |

---

## Drive 记录

[Drive 运行时](../concepts/multi-agent/drive.md)的记录。一个 *session*
就是一个生态瓶图，所以 `{session_id}` 是操作所针对的 graph id。
actor 从已认证的请求推导（单租户调用者是 operator 控制台；L4 用户以
自身身份行动，`admin` 角色授予图权限提升）——绝不从 body 取。列表行
遮蔽 `spec`/`evidence`；detail 只返回给被授权的调用者。这些端点只在
目标生态瓶带 Drive 运行时构建时才存在。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/sessions/{session_id}/drives` | 列出遮蔽后的行。Query：`status`、`kind`、`owner`、`assignee`、`mine`(bool)、`include_terminal`(bool)。 |
| `POST /api/sessions/{session_id}/drives` | 创建一个默认由调用者拥有的 Drive。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}` | 完整 detail（未授权调用者得到遮蔽行）。 |
| `PATCH /api/sessions/{session_id}/drives/{drive_id}` | CAS 检查的非身份 patch（title/spec/priority/…）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/assign` | 指派/重新指派给一个图成员（图权限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/unassign` | 取消指派（图权限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/owner` | 转移所有权边界（经审计）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/transition` | pause/resume/wait/block/cancel，或用 `active` 重新开始一个已取消的。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/propose` | 带证据提议一次终态转换（complete/fail）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/approve` | 批准一个待定的终态提议。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/progress` | 追加一条进度观测（仅追加）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/deliveries` | 投递历史（重试 / 恢复 / 死信）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/progress` | 仅追加的进度观测。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/wake` | 让生物现在就继续做它。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/audit` | 每一次变更，以及是谁做的。 |
| `POST /api/sessions/{session_id}/drives/deliveries/{delivery_id}/replay` | 重放一个死信投递（生成新的投递）。 |

Body 与语义：

- 每个变更 body 都携带 `expected_revision`（`progress` 例外，它仅追加）
  和可选的 `idempotency_key`。陈旧的 revision 是 `409`；用同一个幂等键
  配不同内容也是 `409`。
- detail/响应形状是 service 的 `DriveView` 序列化（record + assignment
  + 派生的 `availability`/`durability` + 按 actor 限定的
  `allowed_actions`）。`pending_proposal_id` 是正在等待审批的终态
  提案，没有则为 null。`status_change` 是 `{"what", "by", "at"}`：什么给了
  Drive 目前的状态（`resumed`、`restarted`、`paused`、`interrupted`、
  `cancelled`……）、actor 与时间；较早写下的记录没有它，为 null。
- `propose` 在策略立即接受时返回更新后的 detail，或在需要验证器/另一个
  审批者定案时返回 `{"proposal_id": ..., "target_status": ..., "pending": true}`——
  然后用那个 `proposal_id` 调用 `approve`。
- Drive 至少一次投递并逻辑去重；没有恰好一次保证，一个被 resume 的尝试
  可能浮现一个恢复警告（见
  [Drive](../concepts/multi-agent/drive.md)）。

### `GET /api/persistence/viewer/{session_name}/drives`

一个 **已保存**（非活）session 的只读持久 Drive 行，直接从 session 的
Drive sidecar（`<name>.kohakutr.drives`）读取而不 resume 它。行是遮蔽的，
且不携带 `allowed_actions`（查看器是只读的）。session 文件不存在则 `404`。

### Drive 端点的状态码

除通用表外，Drive 错误通过 `api/app.py` 的 `DriveError` 适配器映射：

| 状态 | 何时 |
|---|---|
| `409` | revision 冲突 / 幂等冲突 |
| `403` | 权限拒绝（actor 无此能力） |
| `422` | 注册项被禁用 / 不兼容 / 未找到，或无效转换 |
| `404` | Drive / session 未找到 |
| `400` | body 格式错误 |
| `429` | 背压（超出每图 / 每生物限制） |

错误 body 和其他路由一样是 `{"detail": "<message>"}`。

---

## 文件

除 `browse` 外，这里的每个端点都接受 query 参数 `node`：指已连接的哪一台机器的文件。
不带时是本服务器的文件。另一台机器的上传与下载会经由本服务器流式传输。

错误带有 `{"code", "detail"}`：`outside`、`denied` → `403`；`missing`、`not_running` → `404`；
`exists` → `409`；`remote`（那台机器上的 KohakuTerrarium 版本太旧）→ `409`；`too_large` → `413`；
`binary` → `415`；`no_space` → `507`；`invalid`、`directory`、`not_a_folder` → `400`；`failed` → `500`。
对账户未开放的路径，有些会改为返回[认证](../guides/authentication.md)中说明的 `403`。

### `GET /api/files/tree`

嵌套文件树。

Query 参数：`root` (必填)、`depth` (默认 `3`，限制在 `1..10`)。

Response：递回对象 `{"name", "path", "type": "directory"|"file", "children": [...], "size"}`。

### `GET /api/files/browse`

文件系统 UI 用的目录浏览。启用账户时，调用者自己的工作文件夹排在 `roots` 的第一位。

Query 参数：`path` (选用)。

Response：`{"current": {...}, "parent": str|null, "roots": [...], "directories": [...]}`。

在 Windows 上，`roots` 是系统已分配的盘符。不带 `path` 时会逐个检查每个盘，最多等一秒：
没有介质的盘不列出，还没应答的盘照样列出。带 `path` 时只读取该目录，`roots` 沿用之前的检查结果。

### `GET /api/files/read`

读一个文本档。

- Query 参数：`path` (必填)、`session` 与 `creature` (可选，须同时提供)。
- Response：`{"path", "content", "size", "modified", "language"}`。

提供 `session` 与 `creature` 时，读取范围限于该生物：`path` 可以相对于其工作目录，
也可以是该会话的 artifact URL；范围外的路径（经由 `..`、链接、网络共享或 URL）以 `outside` 拒绝，
超过 2 MB 的文本以 `too_large` 拒绝。生物只在发出请求的用户自己的 engine 中查找，
文件在运行该生物的机器上读取。

### `GET /api/files/raw`

返回文件的原始字节与 media type。Query 参数、范围与错误同 `GET /api/files/read`，限定范围时上限为 32 MB，
带 `download=true` 时没有上限。
响应带有 `X-Content-Type-Options: nosniff`；HTML、SVG、XML 另带沙箱化的 `Content-Security-Policy`，
限定范围时 HTML 以 `text/plain` 返回。

- `conversation` 与 `speaker` 指出显示该文件的 session 和生物，文件便在该 session 所在的机器上
  读取；那台机器没有连接时返回 `503`，code 为 `away`。
- `Range` 与 `If-Range` 对本服务器和其他机器的文件都有效：返回 `206` 与所要的部分，文件没有该部分
  时返回 `416`。对其他机器的文件一次要求多个范围时，返回整个文件。文件在传送途中改变时，响应会中断。

### `GET /api/files/space`

还能放下多大的文件；`path` 可以尚不存在。

- Query 参数：`path` (必填)。
- Response：`{"free"}`，单位为字节。

### `POST /api/files/write`

- Body：`FileWrite` (`path`、`content`)。
- Response：`{"success": true, "size"}`。
- Side effect：会自动建父层目录。

### `POST /api/files/upload`

保存请求正文，也就是一个文件的字节。文件在传输完成后才会出现。

- Query 参数：`path` (必填)、`replace` (默认 `false`)。
- Response：`{"success": true, "size"}`。
- 带 `session` 和 `creature` 时，文件是消息的附件，大小不限：`path` 是文件名，存进该生物工作目录的
  `attachments/`，在运行该生物的机器上，不会覆盖同名文件，响应里的 `path` 是那里的完整路径。
- 错误：`path` 已存在且没有设置 `replace` → `409`。没有大小限制；
  磁盘写满时返回 `507`，不留下任何部分文件。

### `POST /api/files/rename`

- Body：`FileRename` (`old_path`、`new_path`)。
- Response：`{"success": true}`。

### `POST /api/files/delete`

删除一个文件，或一个目录及其全部内容。

- Body：`FileDelete` (`path`)。
- Response：`{"success": true}`。

### `POST /api/files/mkdir`

递回 mkdir。

- Body：`FileMkdir` (`path`)。
- Response：`{"success": true}`。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/changes`

列出生物工作目录中与最近一次提交不同的文件，不论是否已暂存，也包含新文件。
在运行该生物的机器上读取；不会改动仓库，也不会执行仓库配置里指定的任何程序。

Query 参数：`root` (选用)：`repos` 中的另一个仓库。

```json
{
  "working_dir": "/work", "root": "/work",
  "base": {"commit": "1a2b…", "branch": "main"}, "reason": null,
  "files": [{"path": "src/a.py", "status": "modified", "kind": "file",
             "added": 3, "removed": 1, "binary": false}],
  "truncated": false,
  "repos": [{"root": "/work", "kind": "main", "branch": "main"}]
}
```

- `status`：`added`、`deleted`、`modified`、`renamed` (附 `old_path`) 或 `conflicted`。
  `kind`：`file`、`symlink` 或 `submodule`。
- 二进制文件与超过 5 MB 的文件，`added` / `removed` 为 `null`。
- `mode_changed: true`：文件模式有变。`readable: false`：文件名不是有效文字，无法用 `diff` 查询。
- `repos` 也列出关联的 worktree、submodule 与嵌套仓库 (`kind`：`main`、`worktree`、`submodule`、`nested`)。
- 没有可比较的对象时，`base` 为 `null`，`reason` 为 `not_a_repository`、`no_git`、
  `no_working_dir`、`timeout`、`unsupported` 或 `failed`。
- 错误：`root` 在工作区之外 → `400`；未知生物 → `404`。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/diff`

逐行列出单个文件的改动。

Query 参数：`path` (必填，相对于 `root`)、`old_path` (重命名前的名称)、`root`、
`context` (默认 `3`：改动前后保留的未改动行数)。

Response：`{"path", "root", "reason", "status", "kind", "added", "removed", "binary", "truncated", "hunks"}`。
每个 hunk 为 `{"old_start", "old_lines", "new_start", "new_lines", "header", "lines"}`，每行为
`{"kind": "context"|"added"|"removed", "old", "new", "text"}`，其中 `old`、`new` 是行号。
行上还可能有 `cr` (以 CRLF 结尾)、`no_newline` (文件末尾没有换行) 或 `cut` (超过 2000 个字符)。
最多返回 5000 行，`truncated` 表示有省略。没有改动的文件 `status` 为 `null`。`reason` 还可能是 `too_large`。

---

## 配置

### API key

#### `GET /api/settings/keys`

回 `{"providers": [{"provider", "backend_type", "env_var", "has_key", "masked_key", "available", "built_in"}]}`。

#### `POST /api/settings/keys`

- Body：`ApiKeyRequest` (`provider`、`key`)。
- Response：`{"status": "saved", "provider"}`。

#### `DELETE /api/settings/keys/{provider}`

Response：`{"status": "removed", "provider"}`。

### Codex

#### `POST /api/settings/codex-login`

在运行 server 的电脑上登录 Codex，完成后才回应；登录页或代码只会在那台电脑上显示。Response：`{"status": "ok", "expires_at"}`。

#### `POST /api/settings/codex-login-stream`

登录 Codex，并告诉用户该做什么；每行一个 JSON 对象。

- Query：`way` = `code` (默认) 或 `browser`；`node` = 某个 worker，worker 一律使用代码。`browser` 用于与 server 在同一台电脑上的页面，因为登录页会回到那里的 1455 或 1457 端口；两个都被占用时会改给代码。
- 事件：`{"event": "browser_url", "url"}` 或 `{"event": "device_code", "verification_url", "user_code", "expires_in"}`，等待期间有 `{"event": "ping"}`，最后是 `{"event": "completed", "expires_at"}` 或 `{"event": "error", "message"}`。
- 关闭连接会结束登录；worker 例外，代码会一直有效，直到过期或开始新的登录。

#### `GET /api/settings/codex-status`

回 `{"authenticated", "expired"?}`。

#### `GET /api/settings/codex-usage`

抓 Codex 过去 14 天的用量。状态：`200`、`401` (token refresh 失败)、`404` (没登入)。

### Backend

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "built_in", "has_token", "available"}]}`。

#### `GET /api/settings/native-tools`

由提供者运行的内置工具：`{"tools": [{"name", "provider_support", "description"}]}`。

#### `POST /api/settings/backends`

- Body：`BackendRequest` (`name`、`backend_type` 默认 `"openai"`、`base_url`、`api_key_env`)。
- Response：`{"status": "saved", "name"}`。

#### `DELETE /api/settings/backends/{name}`

Response：`{"status": "deleted", "name"}`。内置 backend 不能删 (`400`)。

### Profile

#### `GET /api/settings/profiles`

`{"profiles": [...]}`，字段：`name, model, provider, backend_type, base_url, api_key_env, max_context, max_output, temperature, reasoning_effort, service_tier, extra_body`。

#### `POST /api/settings/profiles`

- Body：`ProfileRequest`。
- Response：`{"status": "saved", "name"}`。

#### `DELETE /api/settings/profiles/{provider}/{name}`

Response：`{"status": "deleted", "name"}`。

#### `GET /api/settings/default-model`

`{"default_model"}`。

#### `POST /api/settings/default-model`

- Body：`DefaultModelRequest` (`name`)。
- Response：`{"status": "set", "default_model"}`。

#### `GET /api/settings/models`

同 `GET /api/catalog/models`。

### 工具与插件默认值

#### `GET /api/settings/spawn`、`PUT /api/settings/spawn`

整个 KT 的[生成上限](configuration.md#生成上限)：`{"first": 16, "ratio": 0.5}`。body 放要变更
的值；`null` 恢复默认。变更立刻对运行中的生物生效。设有管理令牌时，`PUT` 需要它。

#### `GET /api/settings/module-defaults`

返回 `{"modules": [...]}`。每项包含 `type`、`name`、`description`、`schema`、
`options` 和 `enabled`；选项合并内置值与已保存的默认值，不改变任何会话。

#### `PUT /api/settings/module-defaults/{module_type}/{name}`

更新单个组件的默认值。`module_type` 为 `tool`、`native_tool` 或 `plugin`。
以下请求体适用于 `plugin/budget`：

```json
{"values": {"walltime_budget": {"hard": 300}}, "enabled": false}
```

- `values` 默认为 `{}`，只更新指定选项字段，保留其他字段和组件；嵌套对象按整个字段替换。
- `enabled` 可选，仅支持插件。
- 默认值只用于新建 Studio 会话；生物显式配置优先，已有会话不变。
- 启用管理员校验时，需要 `X-Admin-Token` 请求头。

返回 `{"options": {...}, "enabled": true | false | null}`。无效选项在保存前拒绝。
错误：`400` 选项无效或组件不支持开关；`401` 管理员令牌缺失或无效；
`404` 组件不存在；`409` 保存冲突，可重试；`422` 请求体格式错误。

### UI prefs

#### `GET /api/settings/ui-prefs`

`{"values": {...}}`。

#### `POST /api/settings/ui-prefs`

- Body：`UIPrefsUpdateRequest` (`values`)。
- Response：`{"values": <合并后>}`。

### MCP

#### `GET /api/settings/mcp`

`{"servers": [...]}`：按存储的原样返回每个条目，`${VAR}` 标记不展开。

#### `POST /api/settings/mcp`

- Body：`MCPServerRequest`。
- Response：`{"status": "saved", "name"}`。

#### `PATCH /api/settings/mcp/{name}`

body 为 `MCPServerPatch`（`MCPServerRequest` 中除 `name` 外的任意字段）。Response：`{"status": "saved", "name", "server"}`。

#### `POST /api/settings/mcp/{name}/test`

连线、列出工具、断开。Response 为 `MCPTestResult`：`{"ok", "error", "tool_count", "elapsed_ms"}`；失败时 `ok: false`，`error` 里是可读的原因（例如 `MCP server sandbox: HTTP 401 Unauthorized from http://host/mcp; check the headers/token`）。

#### `DELETE /api/settings/mcp/{name}`

Response：`{"status": "removed", "name"}`。

### Drive 运行时

经 Studio 设置门面的、节点定向的 [Drive](../concepts/multi-agent/drive.md)
设置（绝不是裸文件编辑）。每个端点取一个可选的 `?node=<id>` query 参数
（缺省 / `_host` = host 自己的 config home；一个已连接的 worker id 路由
到那个 worker 的设置适配器）。读取是开放的；**保存与应用都需要 admin**，
且是刻意分离的操作。见
[`drive-settings.yaml` schema](configuration.md#drive-设置-drive-settingsyaml)。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/settings/drives` | 设置文件视图：可用/已启用注册项 + 加载状态。 |
| `GET /api/settings/drives/config` | 原始已校验设置 + 内容哈希 `revision`。 |
| `GET /api/settings/drives/runtime-status` | 节点上*运行中*的 Drive 运行时快照。 |
| `POST /api/settings/drives/validate` | 校验一份候选设置映射（`{settings}`）。 |
| `PUT /api/settings/drives` | 持久化已校验设置。Admin。Body `{settings, expected_revision}`；陈旧的 `expected_revision` 是 `409`。 |
| `POST /api/settings/drives/apply` | 把已持久化设置应用到活运行时。Admin。 |

- **保存 ≠ 应用。** `PUT` 只写文件（乐观并发检查）。`POST .../apply`
  返回
  `{"result": "applied_live" | "restart_required" | "rejected", "desired_revision", "running_revision", "warnings"}`，
  所以 UI 绝不会声称一个已保存文件正在运行。
- 注册项目录 DTO（在 status 载荷里）携带 `option_schema` /
  `option_defaults` / `prompt_preview` 供设置编辑器使用。
- 可用性是节点特定的，因为包安装是节点特定的；一次设置变更是 operator /
  admin 的控制平面操作，不是普通的 Drive 权限。

### 其他设置

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/settings/backend-types` | backend 可以使用的提供者种类。 |
| `POST /api/settings/backends/{name}/models` | 提供者提供的模型。查询参数：`refresh`、`revalidate`。提供者没有回答、列出的是较旧的列表时，`stale` 是 true。 |
| `POST /api/settings/codex-reset-consume` | 使用 Codex 订阅的一次重设额度：`{idempotency_key?, credit_id?}`。 |
| `GET /api/settings/grok-status`、`GET /api/settings/grok-usage` | 有没有登录 Grok 订阅，以及用了多少。 |
| `GET /api/settings/mcp/{name}/usage` | 哪些已安装的生物与生态瓶写了这个服务器。 |
| `GET \| PUT /api/settings/session-summary` | 会话摘要怎么写。 |
| `GET /api/settings/config-files` | 可以在这里编辑的配置文件。 |
| `GET \| PUT /api/settings/config-files/{name}/content` | 读取或写入一个：`{content, sha256_expected?}`。 |
| `GET \| POST /api/app/secret-store` | API 密钥存放在哪里，以及全部搬过去：`{mode}` 是密钥文件或系统的密钥圈。 |

密钥、Codex 与 Grok 的路由加上 `node=<id>` 时，会询问另一台机器。

---

## 账户与存取

各层怎么运作：[认证](../guides/authentication.md)。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/auth/capabilities` | 客户端需要带上什么。不登录也会回答。 |
| `GET /api/auth/host` | 这台主机的名称，以及送来的登录是否有效。 |
| `POST /api/auth/register`、`POST /api/auth/login`、`POST /api/auth/logout` | 创建账户、登录（`{username, password, client_kind?}`）、退出登录。 |
| `GET /api/auth/me`、`POST /api/auth/me/password` | 账户本身，以及新密码：`{current_password, new_password}`。 |
| `GET /api/auth/access` | 账户是否受限，以及对它开放的文件夹。 |
| `GET \| POST /api/auth/tokens`、`DELETE /api/auth/tokens/{token_id}` | 账户的 API 令牌。 |
| `POST /api/auth/socket-ticket` | 可以打开一个 WebSocket 一次的一次性票据：`{path}`。供不能附上请求头的客户端使用。 |
| `GET \| POST /api/auth/users` | 所有账户，或新增一个：`{username, password, role?, kind?, folders?}`。限管理员。 |
| `PATCH \| DELETE /api/auth/users/{user_id}` | 修改或删除账户。账户变成受限时，它的生物会停止，会话会留下。限管理员。 |
| `GET \| POST /api/auth/invitations`、`DELETE /api/auth/invitations/{invite_id}` | 创建账户的邀请。限管理员。 |
| `GET /api/auth/admin/token-status` | 设置了哪些令牌，以及最后几个字元。限管理员。 |
| `POST /api/auth/admin/rotate-host-token`、`POST /api/auth/admin/rotate-admin-token` | 产生新的令牌，旧的立刻失效。限管理员。 |

### 从其他装置使用

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/remote-access` | KT 是否对其他装置开放、要扫描的 QR code、谁在等待、谁已获准。 |
| `POST /api/remote-access/open`、`POST /api/remote-access/close` | 打开一种方式（`{way}`），或关闭并切断所有装置。 |
| `POST /api/remote-access/code` | 再显示一个 QR code，给另一个装置。 |
| `POST /api/remote-access/pages/code` | 显示一个代码，让另一个网站的页面进来。 |
| `POST /api/remote-access/requests/{request_id}` | 是否让等待的一方进来：`{allow}`。 |
| `DELETE /api/remote-access/devices/{device_id}` | 忘记一个装置，并结束它打开的连接。 |
| `POST /api/remote-access/public` | 来自网际网络的请求能不能不登录就进来：`{allow}`。 |
| `POST \| DELETE /api/remote-access/ways/{way_id}/setup` | 设置固定网址，或在这里忘记它。密钥不会被返回。 |
| `POST /api/remote-access/ways/{way_id}/download`、`POST /api/remote-access/ways/{way_id}/login` | 下载这种方式需要的程式，或打开那家公司的登录页面。 |
| `GET /api/remote-access/self`、`POST /api/remote-access/self/leave` | 询问的页面怎么连到 KT，以及放弃它的配对。 |

### KT 以外的代理作为访客

外部代理通过 [`kt-link`](../guides/symbionts.md) 在会话里工作。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/sessions/{session_id}/guests` | 在场或离开的访客，以及还没用掉的邀请。 |
| `POST /api/sessions/{session_id}/guests/invitations` | 一次性的代码，只在这次回答里出现：`{privileged?}`。 |
| `DELETE /api/sessions/{session_id}/guests/{guest_id}` | 收回邀请，或立刻结束访客的停留。 |
| `GET /api/link/kt-link.py` | 这个程式本身，供没有 KT 的机器使用。 |
| `POST /api/link/join`、`POST /api/link/call` | 程式自己使用的路由。 |

---

## 机器

替这个服务器运行生物的其他电脑；见[Laboratory](../guides/laboratory.md)。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/nodes` | 这台电脑与连着的机器，以及各有多少生物在运行。不允许机器连接时返回 `404`。 |
| `GET /api/nodes/{node_id}/status` | 其中一台机器。 |
| `POST /api/nodes/{node_id}/deploy/creature` | 把生物的文件夹复制到一台机器：`{workspace_path}`。返回 `{"target_path"}`，也就是在那里启动它的路径。 |
| `GET /api/lab/status` | 机器能不能连接、连到哪个地址、有哪些已经连上。`lab_version` 决定它们是否兼容，`kt_version` 可以不同。 |
| `POST /api/lab/clients/{node_id}/disconnect` | 切断一台机器。它可以再连回来。 |
| `POST /api/lab/clients/{node_id}/block` | 切断它，并在服务器重新启动之前不让它进来。 |
| `GET /api/lab/clients/blocklist`、`DELETE /api/lab/clients/blocklist/{node_id}` | 被挡在外面的机器，以及重新允许其中一台。 |
| `POST /api/lab/pairing-tokens/rotate` | 给之后加入的机器使用的新令牌。已连接的不受影响。 |

管理员可以加上 `account=<id>`，代替另一个账户操作。

---

## 这份安装

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/app/state`、`GET /api/app/runtime` | 已安装的版本、使用中的版本，以及应用附带的版本。 |
| `GET \| PUT /api/app/settings` | 发布频道与更新程式的其他设置。 |
| `POST /api/app/check` | 更新会安装什么。 |
| `POST /api/app/feeds/probe` | 频道里适用的版本，最新的在前。 |
| `POST /api/app/update` | 开始更新；返回显示进度的 WebSocket 地址 `/ws/app/update`。 |
| `POST /api/app/rollback` | 回到上一个版本。 |
| `GET /api/app/shims`、`POST /api/app/shims/install`、`POST /api/app/shims/uninstall` | 桌面应用的终端命令：`{add_to_path?}`、`{remove_from_path?}`。 |
| `POST /api/app/open-session` | 把服务器电脑上的 `.kohakutr` 文件加进已保存的会话：`{path}`。返回 `{"session_name"}`。 |

---

## 包的界面

见 [UI 扩展](../guides/ui-extensions.md)。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/extensions/ui` | 已安装的包在网页界面加了什么，以及是否打开。 |
| `PUT /api/extensions/ui/{package}` | 打开或关闭：`{enabled}`；`null` 恢复默认。 |
| `POST /api/extensions/ui/asset-token` | 读取包文件用的短期令牌：`{package}`。 |
| `POST /api/extensions/owner/state`、`POST /api/extensions/owner/call` | 读取界面背后模块的状态，或调用它：`{owner, session_id, creature_id, action, args}`。 |

包自己的路由在 `/api/ext/<package>/` 底下。

---

## 健康状态与数字

| 方法 + 路径 | 用途 |
|---|---|
| `GET /healthz` | 进程有响应。 |
| `GET /readyz` | 可以开始工作；在那之前是 `503`。 |
| `GET /api/metrics/snapshot` | 服务器启动以来的请求、token、工具调用与时间，以及现在运行的内容。 |
| `GET /api/runtime/graph` | 所有运行中的关系图，包含生物、频道与接线。 |
| `GET /api/attach/policies/{creature_id}`、`GET /api/attach/session_policies/{session_id}` | 客户端可以用哪些方式连上一只生物或一个会话。 |

---

## WebSocket 端点

帧是带有 `type` 的 JSON 对象。没有心跳，服务器也不会重连：连接关闭时，请重新连接。关闭代码 `1012` 表示生物的机器离线了。
不能附上请求头的客户端用[一次性票据](#账户与存取)打开 socket。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/chat`

和一只生物说话，并看到它整张关系图在做什么。服务器的每个帧都带有 `source`（这个帧关于哪只生物的名称）与 `ts`。一条
连接就足以涵盖会话里的所有生物：客户端帧里的 `target` 指定另一只。

客户端发送：

- `{"type": "input", "content": str | [part], "target"?, "event_id"?, "branch_view"?}`：消息或 slash 命令。`event_id`
  是你自己给它的 id。
- `{"type": "input_edit", "event_id", "content"}` 与 `{"type": "input_cancel", "event_id"}`：修改或收回还在等待的
  消息。回答（`input_edit_ack`、`input_cancel_ack`）的 `status` 是 `edited`、`cancelled` 或 `already_sent`。
- `{"type": "ui_reply", "event_id", "action_id", "values"?}`：回答问题或审批。回答是 `ui_reply_ack`。
- `client_hello`（`{renderers: {...}}`）、`widget_msg`、`widget_state` 与 `inline_ui_state`：客户端能画哪些
  [小工具](../guides/chat-widgets.md)，以及里面发生的事。

服务器发送：

- 首先是频道里已有的消息（`history: true`），接着每只生物各一个 `activity_type: "session_info"` 的 `activity`：模型、上下文
  大小、token、`capabilities`，以及正在等待的内容。
- `user_input`：一条消息，也包含其他客户端送的。`input_queued`：它在等运行中的这一轮。`input_waits`：它在等离线的机器。
- `processing_start`、`text`（回答的一段）、`processing_end`、`idle`。
- `activity`：工具调用、结果、token 等；见[事件型别](#事件型别)。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`timestamp`。
- `widget`、`widget_state`、`widget_close`、`widget_ack`、`ui_supersede`、`pearl_version`：界面与
  [珍珠](#珍珠生物做出来的东西带版本)。
- `error`：`content` 说明哪里不对。

客户端离开后，这一轮会继续。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/pty`

生物工作目录里的终端，在生物的机器上。受限账户不能使用。

- 客户端发送：`{"type": "input", "data": "ls\n"}` 与 `{"type": "resize", "rows", "cols"}`。
- 服务器发送：`{"type": "output", "data"}` 与 `{"type": "error", "data"}`。

### `WS /ws/sessions/{session_id}/observer`

只有会话的频道消息：`{"type": "channel_message", "channel", "sender", "sender_id", "content", "message_id",
"timestamp"}`。名称可能重复，`sender_id` 不会。

### `WS /ws/sessions/{session_name}/events`

运行中会话的事件，和保存的内容相同。查询参数：`agent`。第一个帧是 `{"type": "subscribed"}`，接着是
`{"type": "event", "key", "event"}`。不在这个服务器上运行的会话会收到 `reason: "not_live"` 的 `error`。

### `WS /ws/runtime/graph`

所有运行中的关系图：`subscribed`、和 `GET /api/runtime/graph` 相同的 `snapshot`，接着是每一次变化（`graph_id`、
`creature_id`、`channel`、`payload`、`version`），以及每条带有 `content_preview` 的 `channel_message`。

### `WS /ws/files/{agent_id}`

对代理工作目录做文件变动监看。

送出：

- `{"type": "ready", "root"}`：watcher 已启动。
- `{"type": "change", "changes": [{"path", "abs_path", "action": "added"|"modified"|"deleted"}]}`：每秒批次一次。隐藏 / 被忽略的目录 (`.git`、`node_modules`、`__pycache__`、`.venv`、`.mypy_cache` 等) 会被过滤。
- `{"type": "error", "text"}`。

### `WS /ws/changes`

告知页面所显示的某个列表已变化，页面随后重新请求对应的普通路由，不必轮询。不发送任何内容。

- 送入：`{watch: [kind, ...]}`，替换当前关注的集合。kind 有
  `runtime_graph`、`active_sessions`、`open_sessions`、`projects`、`metrics`、
  `session:<id>`、`drives:<id>`。未知的 kind 不会出现在应答中。
- 送出：开始关注后发送 `{type: "watching", kinds}`，读取较慢的列表加入时会再发送一次；有变化时发送
  `{type: "changed", kinds}`，最多每 4 秒一次；20 秒没有其他帧时发送 `{type: "alive"}`。
- 列表以连接用户的身份读取，访问范围与各路由相同。

### `WS /ws/logs`

Server 程序 log 档的即时 tail。

送出：

- `{"type": "meta", "path", "pid"}`：连上时送。
- `{"type": "line", "ts", "level", "module", "text"}`：流式。
- `{"type": "error", "text"}`。

Server 会先重播最后 ~200 行，再开始流式新行。

### `WS /ws/daemon/logs`

后台服务器的日志，和 `kt serve logs --follow` 显示的相同：`{"line"}`。查询参数：`lines`（500，最多 5000）、`follow`
（true）、`level`（`INFO`）。受限账户不能使用。

### `WS /ws/app/update`

用 `POST /api/app/update` 开始的更新的进度。

### `WS /ws/extensions/owner`

包界面背后模块的状态变化。

---

## Schema

Request / response 用到的 Pydantic 模型。

### `SessionStart`

| 字段 | 型别 | 必填 | 默认 |
|---|---|---|---|
| `config_path` | str | 是 | 路径或 `@package/...`。 |
| `llm` | str \| None | 否 | 设置里的模型。 |
| `pwd` | str \| None | 否 | 工作目录；不写时是服务器的 `workdir`。 |
| `name` | str \| None | 否 | |
| `on_node` | str \| None | 否 | 机器；不写时是服务器自己。 |
| `watched` | bool | 否 | `false`。有人看着这个会话，可以被询问。 |

### `CreatureAdd`

`config_path` 或 `config_yaml` 说明这是什么生物。

| 字段 | 型别 | 必填 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `config_path` | str \| None | 否 | |
| `config_yaml` | str \| None | 否 | 设置本身。 |
| `listen_channels` | list[str] | 否 | `[]` |
| `send_channels` | list[str] | 否 | `[]` |
| `watched` | bool | 否 | `false`。有人看着这个会话，可以被询问。 |

### `ChannelAdd`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `channel_type` | str | 否 | 兼容旧载荷保留，实际忽略（频道一律广播） |
| `description` | str | 否 | `""` |

### `ChannelSend`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `sender` | str | 否 | `"human"` |

### `WireChannel`

| 字段 | 型别 | 必要 |
|---|---|---|
| `channel` | str | 是 |
| `direction` | `"listen" \| "send"` | 是 |

### `AgentChat`

| 字段 | 型别 | 必要 |
|---|---|---|
| `message` | str \| None | 否 |
| `content` | list[ContentPartPayload] \| None | 否 |

`message` 或 `content` 至少给一个。

### `MessageEdit`

| 字段 | 型别 | 必填 | 默认 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `turn_index` | int \| None | 否 | |
| `user_position` | int \| None | 否 | |
| `target` | object \| None | 否 | 已保存的消息，索引不够用时使用。 |
| `branch_view` | dict \| None | 否 | 每一轮所选的分支。 |
| `request_id` | str \| None | 否 | 同一个 id 只会运行一次。 |
| `on_busy` | `"reject" \| "clear"` | 否 | `"reject"` |

### `SlashCommand`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `command` | str | 是 | |
| `args` | str | 否 | `""` |

### `ModelSwitch`

| 字段 | 型别 | 必要 |
|---|---|---|
| `model` | str | 是 |

### `FileWrite`

| 字段 | 型别 | 必要 |
|---|---|---|
| `path` | str | 是 |
| `content` | str | 是 |

### `FileRename`

| 字段 | 型别 | 必要 |
|---|---|---|
| `old_path` | str | 是 |
| `new_path` | str | 是 |

### `FileDelete`

| 字段 | 型别 | 必要 |
|---|---|---|
| `path` | str | 是 |

### `FileMkdir`

| 字段 | 型别 | 必要 |
|---|---|---|
| `path` | str | 是 |

### Content parts

`ContentPartPayload` 是 `TextPartPayload`、`ImagePartPayload`、`FilePartPayload` 的 discriminated union。

 **`TextPartPayload`**

| 字段 | 型别 | 必要 |
|---|---|---|
| `type` | `"text"` | 是 |
| `text` | str | 是 |

 **`ImageUrlPayload`**

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `url` | str | 是 | |
| `detail` | `"auto" \| "low" \| "high"` | 否 | `"low"` |

 **`ContentMetaPayload`**

| 字段 | 型别 | 必要 |
|---|---|---|
| `source_type` | str \| None | 否 |
| `source_name` | str \| None | 否 |

 **`ImagePartPayload`**

| 字段 | 型别 | 必要 |
|---|---|---|
| `type` | `"image_url"` | 是 |
| `image_url` | ImageUrlPayload | 是 |
| `meta` | ContentMetaPayload \| None | 否 |

 **`FilePayload`**

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `path` | str \| None | 否 | |
| `name` | str \| None | 否 | |
| `content` | str \| None | 否 | |
| `mime` | str \| None | 否 | |
| `data_base64` | str \| None | 否 | |
| `encoding` | `"utf-8" \| "base64" \| None` | 否 | |
| `is_inline` | bool | 否 | `False` |

 **`FilePartPayload`**

| 字段 | 型别 | 必要 |
|---|---|---|
| `type` | `"file"` | 是 |
| `file` | FilePayload | 是 |

### `ScratchpadPatch`

| 字段 | 型别 | 必要 |
|---|---|---|
| `updates` | dict[str, str \| None] | 是 |

`null` 代表删掉该 key。

### `ApiKeyRequest`

| 字段 | 型别 | 必要 |
|---|---|---|
| `provider` | str | 是 |
| `key` | str | 是 |

### `ProfileRequest`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `model` | str | 是 | |
| `provider` | str | 否 | `""` |
| `max_context` | int | 否 | `128000` |
| `max_output` | int | 否 | `16384` |
| `temperature` | float \| None | 否 | |
| `reasoning_effort` | str | 否 | `""` |
| `service_tier` | str | 否 | `""` |
| `extra_body` | dict \| None | 否 | |

### `BackendRequest`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `backend_type` | str | 否 | `"openai"` |
| `base_url` | str | 否 | `""` |
| `api_key_env` | str | 否 | `""` |

### `DefaultModelRequest`

| 字段 | 型别 | 必要 |
|---|---|---|
| `name` | str | 是 |

### `UIPrefsUpdateRequest`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `values` | dict[str, Any] | 否 | `{}` |

### `InstallRequest`

| 字段 | 型别 | 必要 |
|---|---|---|
| `url` | str | 是 |
| `name` | str \| None | 否 |

### `UninstallRequest`

| 字段 | 型别 | 必要 |
|---|---|---|
| `name` | str | 是 |

### `MCPServerRequest`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `transport` | `"stdio"` \| `"streamable_http"` \| `"sse"` \| `"http"`（`sse` 的旧名称）；其他值返回 `422` | 否 | `"stdio"` |
| `command` | str | 否 | `""` |
| `args` | list[str] | 否 | `[]` |
| `env` | dict[str, str] | 否 | `{}` |
| `url` | str | 否 | `""` |
| `headers` | dict[str, str] | 否 | `{}` |
| `connect_timeout` | float \| None | 否 | `None` |

---

## 事件型别

事件会持久化到 `SessionStore`，并通过 WebSocket 流式。每个事件都带 `type`、`source` (来源代理/Creature名称)、`ts` (Unix 秒)。

- `text`：流式文本 chunk。
  - `content: str`。
- `activity`：多种类型，以 `activity_type` 区分，例如 `session_info`、`tool_call`、`tool_result`、`token_usage`、`job_update`、`job_completed`、`model_switch`、`interrupt`、`regenerate`、`edit`、`rewind`、`promote`、`background_result`、`memory_compact`、`memory_search`、`memory_save`。
  - 其他字段视 `activity_type` 而定：`args`、`job_id`、`tools_used`、`result`、`output`、`turns`、`duration`、`task`、`trigger_id`、`event_type`、`channel`、`sender`、`content`、`prompt_tokens`、`completion_tokens`、`total_tokens`、`cached_tokens`、`reasoning_tokens`（仅当提供方上报时）、`round`、`summary`、`messages_compacted`、`session_id`、`model`、`agent_name`、`max_context`、`compact_threshold`、`error_type`、`error`、`messages_cleared`、`background`、`subagent`、`tool`、`interrupted`、`final_state`（`error`、`interrupted`、`cancelled` 或 `not_started`）、`waiting_for`、`waiting_for_tool`、`waiting_for_about`。
- `processing_start`、`processing_end`。
- `user_input`：`content: str | list[dict]`。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`timestamp`。

## 会话存储

会话保存在 `~/.kohakuterrarium/sessions/`，扩展名为 `.kohakutr`（旧的 `.kt` 也支持）。数据表结构和 resume 路径请参见 [会话持久化概念](../concepts/impl-notes/session-persistence.md)。

## 给整合者的补充

- HTTP 聊天会等到完整的回答。要流式传输时，请用聊天 WebSocket。
- 那个 socket 会先发送频道里已有的消息，它们带有 `"history": true`。
- `/ws/files/{agent_id}` 需要有工作目录的生物。
- 终端的大小改变时，请发送 `resize` 帧。

## 延伸阅读

- 概念：[会话持久化概念](../concepts/impl-notes/session-persistence.md)、[边界概念](../concepts/boundaries.md)。
- 指南：[编程方式使用指南](../guides/programmatic-usage.md)、[前端布局指南](../guides/frontend-layout.md)、[会话指南](../guides/sessions.md)。
- 参考：[CLI 参考](cli.md)、[Python API 参考](python.md)、[配置参考](configuration.md)。
