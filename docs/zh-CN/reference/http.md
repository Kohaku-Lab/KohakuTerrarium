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

- 状态码：`200` 成功、`400` 输入错误、`404` 资源不存在、`409` 冲突、`500` server error。不用 `201`。
- Payload 除非另注明，都是 JSON。
- 错误体为 `{"detail": "<message>"}`。Studio 层抛类型化的 `kohakuterrarium.errors` 异常；`api/app.py` 里的单一适配器负责映射（`NotFoundError` → 404、`ConflictError` → 409、`InvalidRequestError`/`ValueError` → 400、其他 `KTError` → 500）。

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

## Terrarium

### `POST /api/terrariums`

从 config 路径建一个生态瓶并启动。

- Body：`TerrariumCreate` (`config_path`、选用 `llm`、`pwd`、`watched`)。
- Response：`{"terrarium_id": str, "status": "running"}`。
- 状态：`200`、`400`。
- Side effect：生出生态瓶、初始化特权 `root:` 节点、启动生物、设了就开 session store。

### `GET /api/terrariums`

列出所有执行中的生态瓶，回一个状态对象 array (形状同下面的单一 terrarium GET)。

### `GET /api/terrariums/{terrarium_id}`

回 `TerrariumStatus`：`terrarium_id`、`name`、`running`、`creatures` (name → status dict)、`channels` (频道名称清单)。

### `DELETE /api/terrariums/{terrarium_id}`

停下并清理生态瓶。Response：`{"status": "stopped"}`。Side effect：所有生物停掉、频道清掉、session store 关闭。

### `POST /api/terrariums/{terrarium_id}/channels`

执行期加一条频道。

- Body：`ChannelAdd` (`name`、`description`；`channel_type` 仅为兼容旧载荷而保留，实际被忽略，所有频道都是广播)。
- Response：`{"status": "created", "channel": <name>}`。

### `GET /api/terrariums/{terrarium_id}/channels`

列频道：`[{"name", "type", "description"}]`。

### `POST /api/terrariums/{terrarium_id}/channels/{channel_name}/send`

往频道塞一则消息。

- Body：`ChannelSend` (`content` 可以是 `str` 或 `list[ContentPartPayload]`、`sender` 默认 `"human"`)。
- Response：`{"message_id": str, "held_for"?: [str], "not_delivered_to"?: [str], "status": "sent"}`。`held_for` 是消息正在等待的机器，`not_delivered_to` 是没有送达的机器；没有时省略。
- Side effect：消息写入历程、listener 触发 `on_send` callback。

### `POST /api/terrariums/{terrarium_id}/chat/{target}`

非流式 chat。`target` 可以是 `"root"` 或生物名称。

- Body：`AgentChat` (`message` 或 `content`)。
- Response：`{"response": <完整文本>}`。

### `GET /api/terrariums/{terrarium_id}/history/{target}`

读对话与事件日志。`target` 是 `"root"`、生物名称、或 `"ch:<channel_name>"` (频道历程)。优先用 SessionStore，失败就 fallback 到记忆体 log。

- Response：`{"terrarium_id", "target", "messages": [...], "events": [...], "is_processing": bool}`。频道历程 target 会返回 `messages`，且 `is_processing` 为 `false`。

### `GET /api/terrariums/{terrarium_id}/scratchpad/{target}`

回目标代理的草稿区，形式是 `{key: value}`。

### `PATCH /api/terrariums/{terrarium_id}/scratchpad/{target}`

- Body：`ScratchpadPatch` (`updates: {key: value | null}`；`null` 表示删除)。
- Response：更新后的草稿区。

### `GET /api/terrariums/{terrarium_id}/triggers/{target}`

列出活着的 remote trigger：`[{"trigger_id", "trigger_type", "running", "created_at"}]`。

### `GET /api/terrariums/{terrarium_id}/plugins/{target}`

列出已加载的插件与启用状态。

### `POST /api/terrariums/{terrarium_id}/plugins/{target}/{plugin_name}/toggle`

切换插件启用状态。Response：`{"name", "enabled"}`。启用时会调用 `load_pending()`。

### `GET /api/terrariums/{terrarium_id}/env/{target}`

回 `{"pwd", "env"}`；env 里含有 `secret`、`key`、`token`、`password`、`pass`、`private`、`auth`、`credential` 等字样 (不分大小写) 的 key 会被滤掉。

### `GET /api/terrariums/{terrarium_id}/system-prompt/{target}`

回 `{"text": <组装后的 system prompt>}`。

---

## 生物 (在生态瓶内)

### `GET /api/terrariums/{terrarium_id}/creatures`

生物名称到状态 dict 的 map。

### `POST /api/terrariums/{terrarium_id}/creatures`

执行期加一只生物。

- Body：`CreatureAdd` (`name`、`config_path`、`listen_channels`、`send_channels`)。
- Response：`{"creature": <name>, "status": "running"}`。

### `DELETE /api/terrariums/{terrarium_id}/creatures/{name}`

移除一只生物。Response：`{"status": "removed"}`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/interrupt`

打断生物当前的回合，但不终止生物本身。可选 body：`{"send_now": true}` 表示这个回合为用户的消息让路，模型会得知哪些请求被打断；不带它时只是停止回合。Response：`{"status": "interrupted"}`。

### `GET /api/terrariums/{terrarium_id}/creatures/{name}/jobs`

执行中与排队中的背景 job。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/tasks/{job_id}/stop`

取消执行中的背景 job。Response：`{"status": "cancelled", "job_id"}`。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/promote/{job_id}`

把一个 direct task 升级到背景队列。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/model`

不重启切换生物的 LLM。

- Body：`ModelSwitch` (`model`)。
- Response：`{"status": "switched", "creature", "model"}`。

### `POST /api/terrariums/{terrarium_id}/creatures/{name}/wire`

替生物加一条 listen 或 send 绑定。

- Body：`WireChannel` (`channel`、`direction` = `"listen"` 或 `"send"`)。
- Response：`{"status": "wired"}`。

---

## 独立代理

### `POST /api/agents`

在任何生态瓶之外建一个代理并启动。

- Body：`AgentCreate` (`config_path`、选用 `llm`、`pwd`、`watched`)。
- Response：`{"agent_id", "status": "running"}`。

### `GET /api/agents`

列出执行中的代理。

### `GET /api/agents/{agent_id}`

回 `{"agent_id", "name", "model", "running", "is_processing", ...}`。status payload 也包含工具/子代理与 context 细节，以及 `capabilities: {"history_edit": bool}`：`false` 表示该生物不能重新生成、编辑或回退历史（例如外部 harness 生物）。缺少该字段表示支持。

### `DELETE /api/agents/{agent_id}`

停下代理。Response：`{"status": "stopped"}`。

### `POST /api/agents/{agent_id}/interrupt`

打断当前处理。

### `POST /api/agents/{agent_id}/regenerate`

用目前 model/settings 重跑上一则 assistant 回应。新回应从旧回应开始的地方接续：提问、中途加入该回合的消息以及该回合较早的回应都会保留。可选 body 字段 `turn_index` 与 `target` 可指定较早的回合，规则相同，其后的回合不会进入新的 branch。Response：`{"status": "regenerating"}`。

- 可选 body 字段 `on_busy`：`"reject"`（默认）或 `"clear"`，含义见下方编辑路由。

### `POST /api/agents/{agent_id}/messages/{msg_idx}/edit`

改一则 user message 并从该点重播。

- Body：`MessageEdit` (`content`，可选 `on_busy`)。
- Response：`{"status": "edited"}`。
- Side effect：从 `msg_idx` 截断历程、注入新消息、重播。
- `on_busy: "reject"`（默认）在有回合进行中、正在压缩、有排队输入或后台任务运行时返回 409。`on_busy: "clear"`（网页端使用）会先停掉进行中的回合，取消正在进行的压缩和被替换回合启动的任务，然后排在排队输入之前重跑；更早回合启动的任务继续运行。
- 两种模式下，准备重跑期间到达的输入都会等重跑完成后，在之后的回合中运行。
- 被拒绝的历史修改返回 409，`detail` 为 `{"code", "message"}`；其他冲突的 `detail` 仍是字符串。

### `POST /api/agents/{agent_id}/messages/{msg_idx}/rewind`

只截断对话，不重跑。Response：`{"status": "rewound"}`。

### `POST /api/agents/{agent_id}/promote/{job_id}`

把 direct task 升级到背景。

### `GET /api/agents/{agent_id}/plugins`

列插件与状态。

### `POST /api/agents/{agent_id}/plugins/{plugin_name}/toggle`

启用/停用插件。Response：`{"name", "enabled"}`。

### `GET /api/agents/{agent_id}/jobs`

列背景 job。

### `POST /api/agents/{agent_id}/tasks/{job_id}/stop`

取消背景 job。

### `GET /api/agents/{agent_id}/history`

回 `{"agent_id", "events": [...], "is_processing": bool}`。事件流包含 sibling branches；client 可本地 replay 当前 branch，或调用 `/branches` 取得 compact branch map。

### `GET /api/agents/{agent_id}/branches`

回 branch navigator 使用的逐 turn branch metadata：
`{"agent_id": str, "turns": [{"turn_index": int, "branches": [int], "latest_branch": int}]}`。

### `POST /api/agents/{agent_id}/model`

切换代理 LLM。

- Body：`ModelSwitch` (`model`)。
- Response：`{"status": "switched", "model"}`。

### `POST /api/agents/{agent_id}/command`

执行一个 user slash 指令 (例如 `model`、`status`)。

- Body：`SlashCommand` (`command`、选用 `args`)。
- Response：随指令而定。

### `POST /api/agents/{agent_id}/chat`

非流式 chat。

- Body：`AgentChat`。
- Response：`{"response": <完整文本>}`。

### `GET /api/agents/{agent_id}/scratchpad`

回草稿区 key-value map。

### `PATCH /api/agents/{agent_id}/scratchpad`

- Body：`ScratchpadPatch`。
- Response：更新后的草稿区。

### `GET /api/agents/{agent_id}/triggers`

活着的trigger：`[{trigger_id, trigger_type, running, created_at}]`。

### `GET /api/agents/{agent_id}/env`

回 `{"pwd", "env"}`，敏感字段会滤掉。

### `GET /api/agents/{agent_id}/system-prompt`

回 `{"text": <system prompt>}`。

---

## Config 探索

### `GET /api/configs/creatures`

列出可发现的生物 config：`[{"name", "path", "description"}]`。路径可能是绝对路径或套件参照。

### `GET /api/configs/terrariums`

列出可发现的生态瓶 config (形状同上)。

### `GET /api/configs/server-info`

回 `{"cwd", "workdir", "platform"}`。`workdir` 是没有选择其他文件夹时新会话开始的位置：
启用账户时是账户自己的工作文件夹，否则与 `cwd` 相同。

### `GET /api/configs/models`

列出每个设好的 LLM model/profile 与可用状态。

### `GET /api/configs/commands`

列 slash 指令：`[{"name", "aliases", "description", "layer"}]`。

---

## Registry 与套件管理

### `GET /api/registry`

扫本地目录与已安装套件。回 `[{"name", "type", "description", "model", "tools", "path", "source", ...}]`。`source` 是 `"local"` 或套件名。

### `GET /api/registry/remote`

从内附的 `registry.json` 回 `{"repos": [...]}`。

### `POST /api/registry/install`

- Body：`InstallRequest` (`url`、选用 `name`)。
- Response：`{"status": "installed", "name"}`。

### `POST /api/registry/uninstall`

- Body：`UninstallRequest` (`name`)。
- Response：`{"status": "uninstalled", "name"}`。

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
旧路径 `/api/sessions/{session_name}/memory/search` 仍可使用。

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
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | 发送消息：body 为 `content`、`sender`（默认 `"human"`）与 `reply_to`（所回复消息的 id）。返回 `message_id`，以及尚未收到的机器 `held_for` / `not_delivered_to`。 |
| `GET /api/sessions/{session_id}/creatures/ch:{channel}/history` | 频道消息的一页；`around=<message_id>` 返回包含该消息的那一页。回复其他消息的消息带有 `reply_to` 与 `quote`（`sender`、`sender_id` 与前 120 个字符）。 |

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
版本，保存在会话里。基础路径是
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

---

## 节点进程

进程启动期间，关于生物的请求会等待；进程停下时返回 `503`。

### `GET /api/node`

生物在服务器里运行时为 `{"separate": false, "state": "ready"}`。否则 `state` 是
`starting`、`ready`、`busy`、`restarting` 或 `stopped`，并带有 `since`（秒）、`crashes`、
`exit_code` 和 `left_out`（没有重新打开的会话）。`WS /ws/changes` 以 `node` 这一类通知变化。

### `POST /api/node/start`、`POST /api/node/restart`

启动停下的进程，或关闭它的会话并在新进程里打开。两者的回应与 `GET /api/node` 相同；生物
在服务器里运行时为 `409`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on`

让生物接着做被中断的回合（其回合状态带有 `"cut_off": true`）。Response：
`{"going": bool}`，没有这样的回合时为 `false`。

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
- 同一时间只进行一次登录：新的登录会结束先前的，先前的会收到 `error` 事件。
- 关闭连接会结束登录；worker 例外，代码会一直有效，直到过期或开始新的登录。

#### `GET /api/settings/codex-status`

回 `{"authenticated", "expired"?}`。

#### `GET /api/settings/codex-usage`

抓 Codex 过去 14 天的用量。状态：`200`、`401` (token refresh 失败)、`404` (没登入)。

### Backend

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "built_in", "has_token", "available"}]}`。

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

#### `DELETE /api/settings/profiles/{name}`

Response：`{"status": "deleted", "name"}`。

#### `GET /api/settings/default-model`

`{"default_model"}`。

#### `POST /api/settings/default-model`

- Body：`DefaultModelRequest` (`name`)。
- Response：`{"status": "set", "default_model"}`。

#### `GET /api/settings/models`

同 `GET /api/configs/models`。

### 工具与插件默认值

#### `GET /api/settings/spawn`、`PUT /api/settings/spawn`

整个 KT 的[生成上限](configuration.md#生成上限)：`{"first": 16, "ratio": 0.5}`。body 放要变更
的值；`null` 恢复默认。变更立刻对运行中的生物生效。设有管理令牌时，`PUT` 需要它。

#### `GET /api/settings/node`、`PUT /api/settings/node`

[生物在哪里运行](configuration.md#节点进程-nodejson)：`{"process": "same" | "separate",
"can_separate", "from_environment"}`。`from_environment` 是优先于设置的 `KT_NODE_PROCESS`
的值，没有则为 `null`。`PUT` 的 body 是 `{"process"}`；`null` 恢复默认。下次启动服务器时生效。
设有管理令牌时，`PUT` 需要它。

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

---

## WebSocket 端点

所有 WebSocket 端点都是双向的，走标准 upgrade (没有自定义 header 或 subprotocol)。Client 收到一串 JSON frame，可以送 input frame。Server 出错会关连线；没有自动重连、没有 heartbeat，client 自己负责。

### `WS /ws/terrariums/{terrarium_id}`

整个生态瓶 (root + 生物 + 频道) 的统一事件流。

送入 frame：

- `{"type": "input", "target": "root"|<creature>, "content": str|list[dict], "message"?: str}`：把 input 排进目标队列。Server 用 `{"type": "idle", "source": <target>, "ts": float}` 回应。
- 其他 message type 会被忽略。

送出 frame：

- `{"type": "activity", "activity_type": ..., "source", "ts", ...}`：activity type 包含 `session_info`、`tool_call`、`tool_result`、`token_usage`、`job_update`、`job_completed` 等等 (见 [事件型别](#事件型别))。
- `{"type": "text", "content", "source", "ts"}`：流式文本 chunk。
- `{"type": "processing_start", "source", "ts"}`。
- `{"type": "processing_end", "source", "ts"}`。
- `{"type": "channel_message", "source": "channel", "channel", "sender", "sender_id", "content", "message_id", "reply_to", "quote", "timestamp", "ts", "history"?: bool}`：重播连线前的旧消息时 `history` 为 `true`。
- `{"type": "error", "content", "source"?, "ts"}`。
- `{"type": "idle", "source"?, "ts"}`。

生命周期：

- 连线立刻接受；生态瓶不存在 → upgrade 前 `404`。
- 先重播频道历程。
- 之后即时流式事件。
- Client 关闭是 graceful；清理时会卸下输出并移除 callback。

### `WS /ws/creatures/{agent_id}`

独立代理的事件流。

送入 frame：`{"type": "input", "content": str|list[dict], "message"?: str}`。

送出 frame：跟生态瓶流一样的 `activity` / `text` / `processing_*` / `error` / `idle` 家族。第一个事件一定是 `{"type": "activity", "activity_type": "session_info", "source", "model", "agent_name", "ts"}`。

### `WS /ws/agents/{agent_id}/chat`

较单纯的 request-response chat 通道。

送入：`{"message": str}`。

送出：`{"type": "text", "content"}`、`{"type": "done"}`、`{"type": "error", "content"}`。

会跨多个回合保持开启。

### `WS /ws/terrariums/{terrarium_id}/channels`

生态瓶的只读频道 feed。

送出：`{"type": "channel_message", "channel", "sender", "content", "message_id", "timestamp"}`。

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

### `WS /ws/terminal/{agent_id}`

代理工作目录下的互动式 PTY。

送入：

- `{"type": "input", "data": str}`：shell 输入 (要送出请在尾端加 `\n`)。
- `{"type": "resize", "rows": int, "cols": int}`。

送出：

- `{"type": "output", "data": str}` (UTF-8；不合法序列会被替换)。
- `{"type": "error", "data": str}`。

实作：

- Unix：`pty.openpty()` + fork + exec。
- Windows 配 `winpty`：ConPTY。
- Fallback：没有 PTY 的纯 pipe。
- 连上时送一个初始 `{"type": "output", "data": ""}`。
- 清理时：SIGTERM 然后 SIGKILL。

### `WS /ws/terminal/terrariums/{terrarium_id}/{target}`

跟每只代理的 terminal 一样，但在生态瓶里解析生物名或 `"root"`。

---

## Schema

Request / response 用到的 Pydantic 模型。

### `TerrariumCreate`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `config_path` | str | 是 | |
| `llm` | str \| None | 否 | |
| `pwd` | str \| None | 否 | |
| `watched` | bool | 否 | 有人看着，可以询问。 |

### `TerrariumStatus`

| 字段 | 型别 | 必要 |
|---|---|---|
| `terrarium_id` | str | 是 |
| `name` | str | 是 |
| `running` | bool | 是 |
| `creatures` | dict | 是 |
| `channels` | list | 是 |

### `CreatureAdd`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `config_path` | str | 是 | |
| `listen_channels` | list[str] | 否 | `[]` |
| `send_channels` | list[str] | 否 | `[]` |
| `watched` | bool | 否 | 有人看着，可以询问。 |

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

### `AgentCreate`

| 字段 | 型别 | 必要 | 默认 |
|---|---|---|---|
| `config_path` | str | 是 | |
| `llm` | str \| None | 否 | |
| `pwd` | str \| None | 否 | |
| `watched` | bool | 否 | 有人看着，可以询问。 |

### `AgentChat`

| 字段 | 型别 | 必要 |
|---|---|---|
| `message` | str \| None | 否 |
| `content` | list[ContentPartPayload] \| None | 否 |

`message` 或 `content` 至少给一个。

### `MessageEdit`

| 字段 | 型别 | 必要 |
|---|---|---|
| `content` | str | 是 |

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

- HTTP chat 端点是非流式的。要流式请用对应的 WebSocket。
- `/ws/terrariums/{id}` 与 `/ws/terrariums/{id}/channels` 连上时都会带频道历程；旧消息 frame 会带 `"history": true`。
- `/ws/files/{agent_id}` 需要代理有工作目录。
- Terminal client 在本地 terminal resize 时必须送 `resize` frame。

## 延伸阅读

- 概念：[会话持久化概念](../concepts/impl-notes/session-persistence.md)、[边界概念](../concepts/boundaries.md)。
- 指南：[编程方式使用指南](../guides/programmatic-usage.md)、[前端布局指南](../guides/frontend-layout.md)、[会话指南](../guides/sessions.md)。
- 参考：[CLI 参考](cli.md)、[Python API 参考](python.md)、[配置参考](configuration.md)。
