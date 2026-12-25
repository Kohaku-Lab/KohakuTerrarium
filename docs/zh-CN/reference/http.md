---
title: HTTP API
summary: kt serve 的 REST 和 WebSocket，以及请求和回应长什么样子。
tags:
  - reference
  - http
  - api
---

# HTTP 与 WebSocket API

包内置 FastAPI server (`kt web`、`kt serve`、`python -m kohakuterrarium.api.main`) 如何从程序使用：对话、返回的内容与聊天协议。所有路由的清单在[另一页](http-routes.md)。这个 API 是 Vue SPA 的后端，任何想从程序外控制代理与生态瓶的 client 都可以用它。

会话怎么保存，见[会话持久化](../concepts/impl-notes/session-persistence.md)。怎么用，见[从 Python 使用](../guides/programmatic-usage.md)和[前端版面](../guides/frontend-layout.md)。

## Server 配置

- 默认 host：`kt web` 和 `kt serve` 为 `127.0.0.1`；`python -m kohakuterrarium.api.main` 为 `0.0.0.0` (所有网络接口)，没有设置登录时会给出警告。
- 默认 port：`8001` (`kt web` 下面被占用会自动递增)。
- 覆盖：`python -m kohakuterrarium.api.main --host 127.0.0.1 --port 8080 [--reload]`。
- `KT_SESSION_DIR` 覆盖默认会话目录。
- CORS 全开：`allow_origins=["*"]`、所有方法、所有 header。
- 默认不需要登录：能连到这个 server 的人都可以在它的电脑上执行命令。请参见 [登录与令牌](../guides/authentication.md)。
- 版本字符串：`0.1.0`。没有 `/v1/` URL prefix。
- FastAPI auto-docs：`/docs` (Swagger UI)、`/redoc` (ReDoc)。

当 `create_app(static_dir=Path)` 收到有效的 SPA build 目录时：

- `/assets/*`：网页的文件，名称里有哈希值。
- `/{path}`：SPA fallback，对任何未比对的路径送 `index.html`。
- `/api/*` 与 WebSocket 路由优先。

## Response 惯例

- 状态码：`200` 成功、`400` 输入错误、`404` 资源不存在、`409` 冲突、`500` server error。复制会话、创建生物或模块时是 `201`，关闭工作区时是 `204`。
- `404` 带有标头 `X-KT-Unknown-Route: <版本>` 时，表示这个版本的 KT 没有这条路由；没有这个标头的 `404` 说的是要找的东西不存在。
- Studio 的路由在最后打开的工作区里工作（`POST /api/studio/workspace/open`），每个账号一个。标头 `X-KT-Folder`（百分号编码的路径）只为该次请求指定另一个，因此多个窗口可以各用各的工作区。
- Payload 除非另注明，都是 JSON。
- 错误体为 `{"detail": "<message>"}`。Studio 层抛类型化的 `kohakuterrarium.errors` 异常；`api/app.py` 里的单一适配器负责映射（`NotFoundError` → 404、`ConflictError` → 409、`InvalidRequestError`/`ValueError` → 400、其他 `KTError` → 500）。
- 该做事的机器没有回应时，错误体是 `{"code", "detail", "machine"}`，没有人知道事情做了没有：`machine_lost` (`502`，它不在了)、`machine_slow` (`504`，太久没有回应，可能还会完成)。`machine_starting` (`503`) 表示什么都还没做。启动时的 code 是 `start_cut_off` 与 `start_slow`，生物加入会话时是 `add_cut_off` 与 `add_slow`。`machine` 为 `_host` 时，是这台电脑上运行生物的进程；KT 会自己重新启动它。它一再结束而停下时，返回 `503` 和 `{"code": "node_stopped", "detail", "time"}`，`time` 是下次再试的时间。
- 启动、恢复、结束与导入会话可能需要一段时间。这些路由接受 `wait=false`：回答会是 `202` 和一个 `operation` id，
  之后用同一个请求加上 `operation=<id>` 读取进度，完成时读到结果。不写时，请求会等到完成。
- 设置了管理令牌时，修改设置、包、机器或这份安装的路由需要 `X-Admin-Token` 请求头；见
  [登录与令牌](../guides/authentication.md)。

---

## 一次对话，一步一步来

不需要客户端程序库。以下是一次完整对话用到的路由；其他全部列在 [HTTP 路由](http-routes.md)。

```bash
KT=http://127.0.0.1:8001
post() { curl -s -X POST "$KT$1" -H 'Content-Type: application/json' -d "$2"; }

# 可以启动什么：每只生物的名称、路径与说明
curl -s $KT/api/catalog/creatures-scan

# 在一个文件夹里启动一只；回答里有 session_id
post /api/sessions/active/creature \
  '{"config_path": "@kt-biome/creatures/general", "pwd": "/home/me/project"}'

# 提问并等待回答：{"response": "..."}
post /api/sessions/$SESSION/creatures/general/chat '{"message": "What is in this folder?"}'

# 读取发生过的事，包含工具调用
curl -s "$KT/api/sessions/$SESSION/creatures/general/history?limit=50"

# 停止它；它仍然保存着
curl -s -X DELETE $KT/api/sessions/active/$SESSION

# 之后：打开的对话与它们的 saved_name，然后接着做其中一个
curl -s $KT/api/sessions/open
post /api/sessions/$SAVED_NAME/resume '{}'
```

- 想在回答写出来的同时看到它，或回答问题与审批，请用
  [聊天 WebSocket](#ws-wssessionssession_idcreaturescreature_idchat)，不要用 `chat`。
- 有登录时，用 `Authorization: Bearer <token>` 发送主机令牌；账号有自己的令牌。见
  [登录与令牌](../guides/authentication.md)。

第二只生物加入会话，再用一个频道连接两者：

```bash
post /api/sessions/active/$SESSION/creatures \
  '{"name": "reviewer", "config_path": "@kt-biome/creatures/researcher"}'
post /api/sessions/topology/$SESSION/channels '{"name": "review"}'
post /api/sessions/topology/$SESSION/creatures/general/wire \
  '{"channel": "review", "direction": "send"}'
post /api/sessions/topology/$SESSION/creatures/reviewer/wire \
  '{"channel": "review", "direction": "listen"}'
post /api/sessions/topology/$SESSION/channels/review/send '{"content": "Look at the last change."}'
```

---

## 运行中的会话

一个会话就是一张关系图：一只生物，或整个生态瓶，从设置或配方启动。`{creature_id}` 可以写生物的 id 或名称。

### 启动、列出与结束

| 方法 + 路径 | 用途 |
|---|---|
| `POST /api/sessions/active/creature` | 启动一只生物。内容：[`SessionStart`](#sessionstart)。返回会话，并带 `status: "running"`。负责启动的机器没有回应时，code 为 `start_cut_off` 或 `start_slow`（见 [Response 惯例](#response-惯例)）：如果启动了，机器回来或做完后它就会出现在列表里。 |
| `POST /api/sessions/active/terrarium` | 启动一份配方，内容相同。 |
| `GET /api/sessions/active` | 所有运行中的会话：`[{"session_id", "name", "running", "creatures", "node_id", "machines", "last_known", "parts_away"}]`，其中 `creatures` 是数量，`machines` 是会话所在的所有机器。回答得慢、没有回答或不在的机器不会让其他人等：它的会话以最后已知的状态列出，`last_known` 写出那台机器，不在的机器也写在 `parts_away` 里。响应头 `X-KT-Unanswered-Nodes` 写出没有回答的机器。 |
| `GET /api/sessions/active/{session_id}` | 一个会话，用它的 id，或其中一只生物的 id。 |
| `DELETE /api/sessions/active/{session_id}` | 停止会话。它仍然保存着，可以恢复。 |
| `POST /api/sessions/active/{session_id}/end` | 结束对话：停止它，并从打开的对话中删除。 |
| `POST /api/sessions/open/{conversation_id}/end` | 同上，用于可能没有在运行的对话；不会为此恢复它。 |
| `GET /api/sessions/active/{session_id}/creatures` | 会话在所有机器上的生物。机器离线的生物带有 `away_since`（从 epoch 起的秒数，不知道时为 0）和 `held`：机器回来后会对它做什么（`stop`、`kill`、`pause` 或空）。会话没能在自己的机器上恢复的生物带有 `return_failed`：`{error, again_at, path}`，`again_at` 是从 epoch 起的秒数，不会自动再试时为 `null`。图以及 `GET /api/sessions` 的各行和 `parts` 也有它。 |
| `POST /api/sessions/active/{session_id}/creatures` | 加入一只生物。内容：[`CreatureAdd`](#creatureadd)。没有回应时与启动相同，code 为 `add_cut_off` 或 `add_slow`。 |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/rename` | 重命名生物：`{name}`。 |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/look` | 替生物换形象：`{look}`，KT 内置形象的 id，或 `GET /api/looks` 里的一个。没有这个形象时返回 400，并列出有哪些。 |
| `POST /api/sessions/active/{session_id}/recipes` | 把一份配方加到运行中的会话：`{config_path}`。 |
| `GET /api/sessions/restore-state` | 服务器重新启动后恢复了哪些会话，哪些没有成功。`rows` 中带有 `failed`（原因；`said` 是页面各语言的说法）的没能恢复，`title` 是会话的名字；属于其他机器的还有 `node_id`、生物的 `names` 和 `again_at`。 |
| `POST /api/sessions/restore-state/retry`、`POST /api/sessions/restore-state/dismiss` | 再试一次其中一个，或不再列出它：`{path}`。 |

会话的内容是 `{"session_id", "name", "生物", "频道", "created_at", "config_path", "pwd",
"pwd_exists", "has_root", "home_node"}`。`home_node` 是运行它的机器，`_host` 表示服务器自己。

### 频道与接线

`{topology}` 代表 `/api/sessions/topology/{session_id}`，`{wiring}` 代表
`/api/sessions/wiring/{session_id}/creatures/{creature_id}`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {topology}/channels` | 会话的频道。`attention` 是为它设置的[消息什么时候读](configuration.md#频道消息什么时候读)，没有就是 `null`；`members` 用生物的 id。`attendance` 依时间列出谁加入和离开：`{creature_id, name, ts, joined}`。 |
| `POST {topology}/channels` | 加入一个。内容：[`ChannelAdd`](#channeladd)。 |
| `GET \| PATCH \| DELETE {topology}/channels/{channel}` | 读取一个；修改 `description`、`closed` 或 `attention`；删除。删除或切断可能把会话分成两个。 |
| `POST {topology}/channels/{channel}/rename` | 重命名：`{name}`，团队的每台机器上都会改，离线的机器回来后再改。名字已被其他频道或生物使用时返回 409 `name_taken`。 |
| `POST {topology}/channels/{channel}/send` | 发送消息。内容：[`ChannelSend`](#channelsend)。返回 `{"message_id", "status": "sent"}`。`held_for` 是当前离线、回来后会收到的机器，`not_delivered_to` 是没有送达的。 |
| `POST {topology}/creatures/{creature_id}/wire` | 让生物收听频道，或在频道上发言。内容：[`WireChannel`](#wirechannel)。 |
| `DELETE {topology}/creatures/{creature_id}/wire` | 取消它，内容相同。频道上的其他生物照旧；没有其他东西把它留在会话里的生物，会在自己的会话里继续。 |
| `POST {topology}/connect` | 连接两只生物：`{sender, receiver, channel?}`。来自两个会话的生物会让它们合成一个，名称沿用接收方的会话；用户取的名称优先于 KT 自动取的。 |
| `POST {topology}/disconnect` | 接收的一方不再听到发送的一方，内容相同。还有其他生物在收听的频道，发送的一方会留着。 |
| `POST /api/sessions/topology/{a_session_id}/merge/{b_session_id}` | 把两个会话合成一个。查询参数：`channel`，要使用的现有频道；再给 `creature`（会话 b 的一只生物）和 `direction`（`send` 或 `listen`），就只把这只生物接到会话 a 的频道上，而且只接这一个方向。不给 `creature` 时，两个会话各取一只生物相连。返回 `{"session_id", "merged"}`。 |
| `GET \| POST {wiring}/outputs` | 生物的[输出接线](../guides/terrariums.md#输出接线)，或新增一条：`{to, with_content?, prompt?, prompt_format?, allow_self_trigger?}`。 |
| `DELETE {wiring}/outputs/{edge_id}` | 删除一条接线。 |
| `GET {wiring}/sinks`、`DELETE {wiring}/sinks/{sink_id}` | 接在生物上的其他输出。列表永远是空的。 |

### 和生物说话

在下面几张表里，`{creature}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}`。
[聊天 WebSocket](#ws-wssessionssession_idcreaturescreature_idchat) 会流式传输，这些路由不会。

| 方法 + 路径 | 用途 |
|---|---|
| `POST {creature}/chat` | 发送消息并等待完整的回答。内容：[`AgentChat`](#agentchat)。返回 `{"response"}`。 |
| `POST /api/sessions/{session_id}/task` | 交付一件任务给用户会对话的那只生物，等它和它的团队做完。逐行返回 JSON：`news`、`ping`，最后是带有 `answer` 与 `status` 的 `done`。生物所在的机器断线时（`news`：`away`、`back`），回答会等它回来。关闭连接就收回任务。 |
| `POST {creature}/input` | 交出消息，不等回答：`{content, event_id, branch_view?, answers?}`。`answers` 是在这条消息之前给的回答，也就是 `ui_reply` 与 `widget_msg` 帧，会先于消息生效。生物的机器离线时，回答里会有 `waiting`。 |
| `POST {creature}/input/answers` | 只交出对问题的回答，不带消息，生物的机器离线时也可以：`{answers}`，帧与上面相同。`waiting` 列出正在等机器的回答：`{event_id, action_id, values, machine, ...}`。 |
| `GET {creature}/input`、`GET /api/sessions/{session_id}/input` | 正在等机器回来的内容，一只生物的或整个会话的：`inputs` 是消息，`answers` 是对问题的回答。 |
| `DELETE {creature}/input/{event_id}` | 收回一条。已经发送时 `withdrawn` 是 false。 |
| `DELETE {creature}/input/answers/{event_id}` | 收回正在等待的、对问题 `event_id` 的回答。 |
| `POST {creature}/command` | 运行 [slash 命令](builtins.md#用户命令)。内容：[`SlashCommand`](#slashcommand)。 |
| `GET {creature}/command-inventory` | 这只生物有的命令与 skill，描述也有其他语言（`description_i18n`）。 |
| `POST {creature}/interrupt` | 停止当前这一轮，生物仍在。写上 `{"send_now": true}` 表示这一轮让给用户的消息，模型会知道哪些请求被中断；把 `true` 换成一条排队消息的 `event_id`，只发送那一条，其他继续排队。返回 `{"status": "interrupted"}`。 |
| `POST {creature}/start`、`POST {creature}/stop` | 启动或停止生物本身。 |

### 重新回答、修改、退回

#### `POST {creature}/regenerate`

用当前的模型与设置重新回答，成为新的分支。新的回答从旧回答的起点开始：问题、中途加入这一轮的消息，以及这一轮较早的
回答都会保留。`turn_index` 或 `target` 可以指定较早的一轮；它之后的各轮不在新的分支里。
这一轮结束时返回
`{"status": "completed", "turn_index", "branch_id", "parent_branch_path", "execution_error", "request_id"}`。

#### `POST {creature}/messages/{msg_idx}/edit`

修改用户的一条消息并重新回答，成为新的分支。内容：[`MessageEdit`](#messageedit)。

- `on_busy: "reject"`（默认）在一轮、压缩、排队的输入或后台任务进行中时返回 409。`on_busy: "clear"`（网页界面使用）会停止
  正在运行的一轮、进行中的压缩，以及被取代的各轮的任务，然后在排队的输入之前回答。较早各轮的任务会继续。
- 这段期间到达的输入会在之后的一轮运行。
- 被拒绝的修改返回 409，内容是 `detail: {"code", "message"}`。
- 回答和 `regenerate` 相同，以上规则也适用于它。`capabilities` 写着 `history_edit: false` 的生物（例如外部 harness）两者都不能用。`become_two: false` 表示它不能[分化成两只](../guides/become-two.md)。

#### `POST {creature}/messages/{msg_idx}/rewind`

在一条消息处截断对话，不重新回答。返回 `{"status": "rewound"}`。

### 读取发生过的事

| 方法 + 路径 | 用途 |
|---|---|
| `GET {creature}/history` | 历史的一页。`{creature_id}` 可以是 `ch:<channel>`。查询参数：`limit`、`before`、`after`、`stream`、`history_id`、`since_event_id`；`shared_paths=true` 让每条分支路径只送一次。会话文件无法写入时 `saving` 为 false。一次要求整份记录会被拒绝。 |
| `GET {creature}/history/detail` | 页面里只有预览的值：`stream`、`ref`、`history_id`。 |
| `GET {creature}/events/{event_id}` | 一个事件的完整内容，例如工具的全部输出。 |
| `GET {creature}/branches` | 每一轮的分支：`{"turns": [{"turn_index", "branches", "latest_branch"}]}`。 |
| `GET {creature}/subagents/conversation` | 子代理的对话，运行中的或已保存的：`job_id`，或 `name` 与 `run`。 |
| `POST {creature}/subagents/{name}/send` | 写消息给运行中的子代理：`{content, job_id?}`。 |
| `GET {creature}/jobs` | 运行中的任务。 |
| `POST {creature}/tasks/{job_id}/stop` | 停止一个任务。 |
| `POST {creature}/promote/{job_id}` | 让运行中的调用改到后台继续。 |
| `POST {creature}/shell-lines` | 在生物的文件夹、它所在的机器上运行用户的一行 shell 命令：`{id, line}`，`id` 由你自己取，同一个 `id` 再来一次不会重跑。返回 `machine` 与 `folder`。受限的账号不能用，下面两个也是。 |
| `GET {creature}/shell-lines/{id}?after=` | 从第 `after` 个字符起的输出：`{start, text, cursor, running}`，结束时还有 `code`、`stopped` 或 `error`。会等几秒，看有没有新的内容。十分钟没有人来问的命令会被结束。 |
| `DELETE {creature}/shell-lines/{id}` | 结束它和它启动的一切。 |

### 运行中生物的设置

| 方法 + 路径 | 用途 |
|---|---|
| `POST {creature}/model` | 切换模型：`{model}`。 |
| `GET \| PUT {creature}/pictures` | [画图的模型](#get-apisettingspictures)：`{model, last_pictures}`；`null` 表示按配置文件或“设置”，没写的不变。返回 `{has}`；有这个工具的生物另有 `model`、`name`、`works`、`whose`（`here`、`creature`、`settings`、`nobody`）、`last_pictures`、`last_whose` 和 `references`。 |
| `GET \| PUT {creature}/working-dir` | 工作文件夹：`{path, with_unused}`。 `with_unused` 让旁边在同一文件夹、还没开始工作的生物一起换。 |
| `GET {creature}/plugins`、`POST {creature}/plugins/{plugin_name}/toggle` | 插件，以及打开或关闭其中一个：`{enabled}`。[模块](#运行中生物的模块)同时涵盖插件与工具。 |
| `GET \| PUT {creature}/native-tool-options` | 由供应商运行的工具的选项：`{tool, values}`。 |
| `GET {creature}/triggers` | 作用中的触发器：`trigger_id`、`trigger_type`、`running`、`created_at`、`prompt`、`next_at`（秒）和 `time`：触发的时间，写法和配置文件相同；不看时钟的是 `null`。 |
| `POST {creature}/triggers` | [定时提醒](../guides/creatures.md#定时提醒)：`{prompt, every_minutes \| hourly_at \| daily_at, days}`。返回 `{id, when, at, prompt}`。 |
| `PUT \| DELETE {creature}/triggers/{trigger_id}` | 换掉其中一个的时间或内容（内容格式相同），或移除它。 |
| `GET {creature}/system-prompt` | 模型实际收到的系统提示词：`{"text"}`。 |
| `GET {creature}/env` | 它的机器的 `{"pwd", "env"}`，不含看起来像凭据的值。受限账号不能使用。 |
| `GET \| PATCH {creature}/scratchpad` | [记忆](#get--put-apisessionssession_idcreaturescreature_idmemory)，格式是 `{key: value}`；`null` 删除一个键。 |

---

## 首次设置

从界面连接模型。没有账号时，打开服务器的人就能设置；有账号时需要管理员身份或管理令牌。`lang` 为 `en`、`zh-TW`、`zh-CN`、`ja`、`ko` 或 `de`。

| 路由 | 作用 |
|---|---|
| `GET /api/setup` | 设置界面要显示的内容；第一个会话回答之前、也没有推迟设置时 `fresh` 为真，`logins` 列出 KT 正在读取的其他应用的登录，`practice` 是练习文件夹，`lessons_over` 表示用户已经上完课。无权设置的人只会得到 `{audience: "guest", reason, needed, texts}`，`reason` 为 `not_ready`、`admin_first`、`admin_token` 或 `sign_in`，不含任何主机信息。不需登录即可读取。 |
| `POST /api/setup/detect` | 在主机上寻找登录、key 与模型服务器，再返回同样的内容。 |
| `POST /api/setup/connect` | 检查一个选择，模型回答之后才保存。内容：`{kind, provider?, key?, base_url?, model?, api?, same_computer?}`。指定另一个应用的登录，就是允许 KT 读取它。以 JSON 行流式返回：`attempt`、`ping`、`notice`、`check`、`sign_in`、`note`，最后是 `models`、`problem` 或 `done`。关闭连接即取消。 |
| `POST /api/setup/code` | 交出登录页面显示的代码：`{attempt, code}`。 |
| `POST /api/setup/approvals` | 生物改东西之前是否先询问：`{choice}` 为 `ask` 或 `free`。`free` 对正在运行的生物也生效。 |
| `POST /api/setup/start` | 准备第一只生物：`{choice}` 为 `ready` 或 `own`；不填就用设置时连接的那只。返回 `{creature, folder, message}`。 |
| `GET /api/setup/offers` | `{offers}`：KT 推荐、这里还没装、在这台主机上用得到，而且这位用户没有收起的包，每个是 `{package, program, kind, state, title, detail, button, ...}`。`kind` 是 `starter` 或 `program`，`program` 这时是它在 `/api/programs` 的 id；`state` 是 `missing`，包随 KT 附上时是 `ready`。 |
| `POST /api/setup/offers/{package}` | 安装其中一个：`{offer, problem}`，其中一个是 null。 |
| `DELETE /api/setup/offers/{package}` | 不再向这位用户提起它。 |
| `GET /api/setup/tutorial` | 练习用的会话与当前这一课：`{available, session_id, creature_id, demo, lesson, after, texts}`。 |
| `POST /api/setup/tutorial` | 教学的一步：`{action, demo?, lesson?}`。`start` 打开练习会话，`act` 做这一课的动作，`done` 标记 `lesson` 完成，`next` 到下一课，`leave` 结束（之后开始下一个会话时，练习会话会结束，那次回应里的 `put_away` 是它的 id；重启后也不会再回来，但留在历史里），`remove` 删除练习文件夹。返回同样的内容；`act` 之后 `todo` 是 `{session_id, send, open, card}`：要发给生物的消息，或要显示的东西，`card` 为 `{title, lines}`。 |
| `POST /api/setup/answered` | 第一个问题已得到回答。 |
| `POST /api/setup/dismiss`、`POST /api/setup/reopen` | 停止或重新提供设置。 |
| `GET /api/programs` | 可以当生物的 Claude Code、Codex 和 Antigravity，每个是 `{id, name, detail, about, usable, asks_sign_in, installs, package, page, command, terms, button}`：在不在那台机器上、有没有登录。查询参数：`lang`、`node`（一台已连接的机器）。 |
| `POST /api/programs/{program}/prepare` | 缺少包时安装，检查程序，并返回启动它的生物所需的 `{creature, models: [{id, name}], model}`；要用户先做的事以 `{problem}` 返回，和首次设置相同。`program` 是 `claude-code`、`codex` 或 `agy`。不会问任何模型。查询参数：`lang`、`node`。 |
| `GET`、`POST`、`DELETE /api/programs/{program}/kept`、`POST .../kept/stop` | 在手机的 KT App 里，用于 `claude-code` 和 `agy`：查看程序的进度；安装、更新到最新版本或继续；删除；中断下载。都返回 `{kept: {version, newer, size, stage, done, total, begun, fault, expects: {download, size}}, signing_in}`。`stage` 是 `asking`、`fetching`、`unpacking`、`trying` 或空字符串。`GET /api/programs` 的每一行也有同样的 `kept`，在电脑上是 `null`，这时这些路由返回 404。 |
| `DELETE /api/programs/{program}/sign-in` | 同样在那里：结束在终端里等待登录的程序，见 [`WS /ws/programs/{program}/sign-in`](#ws-wsprogramsprogramsign-in)。返回相同。 |
| `POST /api/setup/withdraw` | 不再使用另一个程序的登录：`{source}`。 |
| `GET /api/lessons` | 用户看过哪些页面演示：`{new, way, seen}`。`new`：KT 第一次询问时，他还没有已保存的会话。`way`：他想先要什么，`creature`、`gem` 或空字符串。`seen`：演示的 id。 |
| `POST /api/lessons/way` | 用户想先要什么：`{way}`。 |
| `POST /api/lessons/{lesson}` | 一个演示开始，并算作看过：`{by_itself}`。返回 `{begins}`；想自己打开但已经看过时为 false。 |

## 开放了什么

**设置 → 安全检查** 的清单；启用账号时需要管理员角色或管理员令牌。不会因为清单里的任何一项而拒绝什么。

| 路由 | |
|---|---|
| `GET /api/audit` | `{findings, silent, coming}`。每一项是 `{id, level, values, items, fix, title, meaning, node}`：`level` 为 `others`（别人能用到）或 `owner`；`items` 指出是哪里；随 KohakuTerrarium 附带且没有改过的包带有 `brought`；`node` 是已连接的机器，主机本身为空。`silent` 列出没有回应的机器，`coming` 列出回答还在路上的机器：再问一次就有。 |
| `POST /api/audit/ask` | `{node?}` 上的新会话，在生物改动之前先询问。 |
| `POST /api/audit/forget` | 会话对一个始终允许的工具再次询问：`{node?, creature, tool}`。 |
| `PUT /api/auth/admin/registration` | 谁能创建账号，保存在 `config.toml`；需要管理员角色：`{mode}` 为 `open`、`invite_only` 或 `admin_only`。 |

## 会话

### `GET /api/sessions`

列出已存的会话。

Query 参数：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `limit` | int | `20` | 最多返回几个。 |
| `offset` | int | `0` | 跳过 N 个。 |
| `search` | str |（无）| 标题、摘要、路径、生物和说过的话里的字。 |
| `read` | bool | `false` | 配合 `search`：花大约一秒，读还没有搜索过的会话里说过的话。 |
| `after`、`before` | str |（无）| ISO 时间：最后活动在 `after` 当时或之后、`before` 之前。 |
| `creature` | str |（无）| 只列有这个名字的生物的会话。 |
| `gems` | bool | `true` | `false` 会略过 Gems 自己住的会话。 |
| `refresh` | bool | `false` | 强制重建索引。 |
| `hidden` | bool | `true` | `false` 会略过用户隐藏、而且没有在运行也没有在提问的会话。 |
| `studio` | bool | `false` | `true` 也列出 Studio 养生物用的会话。 |
| `pinned_first` | bool | `false` | 置顶的会话排在前面，其中的顺序照要求的排序。 |
| `project` | str | （无） | 只列这个项目 id 的会话（见 [项目](#项目-projects)）；`none` = 没有工作文件夹的会话。 |

Response：

```json
{
  "sessions": [
    {
      "name": "...", "filename": "...", "config_type": "agent|terrarium",
      "config_path": "...", "agents": ["..."], "terrarium_name": "...",
      "status": "...", "created_at": "...", "last_active": "...",
      "preview": "...", "pwd": "...",
      "project": {"id": "p_1a2b3c4d5e6f", "name": "repo-x"},
      "kept_by": null
    }
  ],
  "total": 123,
  "offset": 0,
  "limit": 20
}
```

Side effect：索引在第一次请求或 30 秒过后会重建。

每一行还带 `"project": {"id", "name", "above"}`（该会话所属的项目，见 [项目](#项目-projects)）
或 `null`。启用多用户验证时，列表只读取当前用户自己的会话目录。

有 `search` 时，回应带有 `unread`：还有几个会话说过的话没有读过；用 `read=true` 再问，直到它是 0。因为说过的话而找到的行带有 `said`：`{"text", "agent", "turn"}`，也就是那个地方，否则是 `null`。

响应的 `hidden` 是符合、但被略过的会话有几个：没有 `studio=true` 时是 Studio 的，`hidden=false` 时再加上用户隐藏的。项目、`stats` 和 `choices` 一律不算 Studio 的会话。

### `GET`、`PUT /api/sessions/marks`

当前用户置顶与隐藏的会话，以名称表示：`{"pinned": [str, ...], "hidden": [str, ...]}`。两者都返回它。

- `PUT` 的 Body：`{"names": [str, ...], "pinned": bool, "hidden": bool}`。只会改变有送出的字段。分布在多台机器上的会话，要给出所有部分的名称。

### `GET /api/sessions/choices`

列表可以缩小到哪些范围：`{"oldest": "<ISO 时间>" 或 null, "creatures": [{"name", "count"}]}`，出现在最多会话的生物排在前面。

### `POST /api/sessions/import`

存下别人给你的会话。Body 就是文件本身：会话文件，或 `GET .../file?whole=true` 做出的 zip。Query：`name`，文件原本的名字。

- Response：`{"name"}`，新的会话。
- 状态码：`200`、`400`（文件不是会话）。

### `GET /api/sessions/{session_name}/file`

以单个文件取得会话，运行中也可以；损坏的文件照原样提供。加上 `whole=true` 时以标题命名，图片和其他文件会一起放进 zip。

### `POST /api/sessions/{session_name}/fork`

把会话到某一处为止的内容复制成新的会话。

- Body：`at_turn`，配合 `agent`（默认是主要生物）和 `branch`（那一轮有多个版本时选哪一个）；或 `at_event_id`。可另加 `name` 和 `mutate`（`{"kind", "args"}`）。
- Response：`{"session_id", "fork_point", "path", "name", "on_node", "missing", "machines_missing"}`；用 `name` 打开新的会话，在 `on_node` 这台机器上（空的就是这台）。
- 跨好几台机器的团队会整个复制：每一部分留在自己的机器上，都到同一时刻为止。`at_event_id` 指的是所问会话里的事件。回答说的是那个会话的副本。
- 新的会话里是那一处当时的团队：之后才加入的不在，之后才离开的在；频道、接线、名称和建立者也都是当时的。
- `missing` 是当时在团队里、或可能在，却没能放进新会话的生物，因为原来的会话来自较旧的 KT，对它们知道得不够。`machines_missing` 是团队的文件已经不在的机器。新的会话里也会写明。
- 状态码：`201`、`400`（没有这个位置）、`404`、`409`（有工作正跨过那一处，或另一台机器最后写的还没送到这里）。

### `GET /api/sessions/open`

会话栏：正在运行的运行时，加上仍标记为打开的已存对话。返回 JSON 数组；每行有
`id`、`conversation_id`、`runtime_id`、`saved_name`、`config_name`、`type`、
`status`、`is_live`、`pwd`、`node_id`、`creatures`、`last_active` 和 `project`
（`{"id", "name", "above"}` 或 `null`，规则与 `GET /api/sessions` 相同），还有 `kept_by`：
Gems 自己住的会话是 `{"kind": "gem", "id"}`，其他是 `null`；`GET /api/sessions` 的行也有。`also_in` 是团队在其他机器上的生物所在的其他项目的 id：这样的项目不会再算一次、也不会再列一次这个会话。那里的行还有 `studio`：Studio 养生物或团队用的会话是 `{"creature", "folder", "part", "now", "team"}`，`part` 是 `trial`、`keeper` 或 `compared`，`now` 表示 Studio 正在用它继续，`team` 表示 `creature` 是团队的名称；其他是 `null`。清单用 `title`、`summary`、`preview`（最先说的话）里第一个有内容的称呼会话，与 `GET /api/sessions` 相同，都没有就用 `config_name`。运行中的行另有 `turn`（`state`、
`started_at`、`ended_at`、`creature`，以及正在执行的工具或子代理名称 `job`，没有时为
`null`；状态不明时整个为 `null`）、`waiting`（正在等用户回答的生物名称）与 `asks`（各自的问题：
`creature`、`id`、`tool` 和 `subagent`（不是工具审批时为空），以及 `text`，即调用或问题的第一行，
最多 200 个字符；调用有文件、生物或频道的名称时，写在 `args`，每项 `{name, value}`）。所列是该生物最早的一个未答问题，`count` 是它未答问题的总数。生物所在的机器不在时，它的问题以 `away_at` 写明那台机器；回答会在这里等到机器回来。Studio 的行（`kept_by.kind` 是 `studio`）另有 `called`，即在那里说话的生物要显示的名字：`{"keeper": "tea-friend"}`。比较中的行还有 `generation`，即在那里说话的是哪一代：`{"id", "at", "by", "why", "now"}`。运行中的团队有一部分所在的机器不在时，`parts_away` 列出这些机器；`turn` 只说其余部分的状态。

加上 `?since=<mark>` 时，回答是 `{"mark", "whole", "rows", "gone"}`：带有该 `mark` 的那次回答之后有变化的列，以及已经不在的每一列的 `id`。`mark` 为空或无法识别时是完整列表（`whole` 为真）。`?told=true` 供刚从 `/ws/changes` 得知变化的一方使用：列表可以和那则通知一样新。

### `GET /api/sidebar`

网页侧栏显示的内容，一次回答：`{"open", "projects", "recent"}`，分别与 `GET /api/sessions/open?since=`、`GET /api/projects` 以及 `GET /api/sessions?gems=false` 最新的 `?recent=`（12）列相同。`projects` 无法读取时是 `null`。

### `DELETE /api/sessions/{session_name}`

删掉一个会话。接受 stem 或完整档名。加上 `?artifacts=true` 时，图片、视频和其他文件也会删除，除非另一个已保存的会话可能还要显示它们；默认保留。每台运行过该会话的机器上的副本也会删除，其文件遵循同一规则：立即删除，或在该机器回来后删除。正在恢复到其机器上的会话同样会删除：先结束恢复，再删除。并入它的会话会一起删除，`joined` 是它们的名称。

Response：`{"status": "deleted", "name", "files", "artifacts", "node", "node_waits", "joined"}`。`artifacts` 是 `none`（没有这类文件）、`kept` 或 `deleted`；`node` 是有副本的机器名，多台以逗号分隔（没有则为空）；`node_waits` 为真时，只列出尚未删除副本的机器。

### `POST /api/sessions/delete`

一次删除多个会话：`{"names": [...], "artifacts": false}`。每一个都按 `DELETE /api/sessions/{session_name}?team=true` 的方式删除；其中一个删不掉，不影响其他的。几个会话都显示的图片，不会为了同时被删除的会话而保留。

Response：`{"deleted": [名称], "joined": [名称], "failed": [{"name", "error"}], "artifacts", "desks_left", "node", "node_waits"}`。`POST /api/sessions/deletion`（`{"names": [...]}`）回答删除前的确认：把 `GET /api/sessions/{session_name}/deletion` 的内容加总，其中 `files` 与 `bytes` 只计算会被删除的文件，`shown_elsewhere` 表示还有其他文件会保留。

### `GET /api/sessions/{session_name}/deletion`

删除会话会涉及什么，用于删除前的确认：`files` 与 `bytes`（图片、视频和其他文件）、`shown_elsewhere`（另一个已保存的会话可能还要显示它们，因此会保留）、`pearls`、`joined`（并入它、会一起删除的会话的标题）、`node`（有副本的机器）和 `node_away`（为真时 `node` 只列出不在线的机器）。

### `GET /api/sessions/left-files`

会话留在磁盘上、已不属于任何已保存会话的文件：`{"items", "files", "bytes"}`，最大的排在最前。每一项有 `id`、`kind`、`name`、`title`（会话的名称，没有时是摘要或说的第一句话；已删除的则为空）、`creature`、`files`、`bytes`、`last_changed`、`maybe_shown` 和 `samples`（最多四张图片，形式为 `{"session", "artifact"}`）。`kind` 是 `deleted_session`；如果会话已在新文件里继续，而最初的会话文件已经不在，剩下的旧副本则是 `before_upgrade`。`maybe_shown` 为真时，另一个已保存的会话可能还会显示其中一些。

### `POST /api/sessions/left-files/delete`

删除 `{"ids": [...]}` 所列各项的文件。返回新的列表，没能删除的 id 在 `kept` 里。

### `GET /api/sessions/old-files`

已在旁边的新文件里继续的会话（`s.kohakutr` 旁边有 `s.kohakutr-v4`）留下的旧文件：`{"items", "bytes"}`，最大的排在最前。每一项有 `id`、`name`、`title` 和 `creature`（同上）、`bytes` 和 `last_active`（会话的）。KT 2.x 要靠旧文件才能打开会话，新文件损坏时 KT 也用它修复。旧文件后来又被写入过的会话不会列出。

### `POST /api/sessions/old-files/delete`

删除 `{"ids": [...]}` 所列各项的旧文件，会话本身保留。删除前会先把每个新文件完整读一遍。返回新的列表和 `kept`：`{"id", "name", "reason"}`，`reason` 是 `in_use`（正在使用）、`changed`（旧版 KT 写入过旧文件）或 `damaged`（新文件已损坏）。

### `GET /api/app/old-copies`

这台电脑上 KT 自己可以不要的东西：`{"items", "bytes"}`。每项有 `id`、`kind`、`version`、`path` 和 `bytes`。`kind` 是 `kept`（更新之后留着、可以回去的 KT）、`release`（由 apt 或 dnf 安装之前的 KT）或 `libraries`（包为另一个 Python 装的库，`version` 是那个 Python 的版本）。仅限管理员。

### `POST /api/app/old-copies/delete`

删除 `{"ids": [...]}` 所列各项。返回新的列表，`kept` 是仍有程序在使用而留下的 id。

### `POST /api/sessions/{session_name}/resume`

恢复一个已存的会话，以及团队中机器已连接的其他成员。

- Body：`on_node` 是你选择的机器。省略时，团队成员在自己的机器上恢复，其他会话在主机上恢复。
- Response：`{"instance_id", "type": "agent"|"terrarium", "session_name"}`。`absent` 列出团队中机器不在线的
  生物，格式与会话中的生物相同，并带有 `away_since`；机器回来后它们会加入。
- 状态码：`200`、`400` (前缀有歧义)、`404`、`500`。

### `GET /api/sessions/{session_name}/history`

会话的基本数据，以及可以打开哪些对话和频道。

- Response：`{"session_name", "meta", "summary", "preview", "targets"}`，targets 包含代理名称、`"root"`、`"ch:<channel>"`。`summary` 是会话的摘要，`preview` 是没有名字也没有摘要的会话里第一句说的话。

### `GET /api/sessions/{session_name}/history/{target}`

只读的已存历程。`target` 要 URL-encode，接受 `"root"`、生物名称、或 `"ch:<channel_name>"`。

- Query：`shared_paths=true` 时每条分支路径只发送一次，放在 `history_page.branch_paths`；每一项是 `[kept, added]`，即前一项的前 `kept` 对再接上 `added`，事件用 `parent_branch_path_ref` 指出自己的路径。
- Response：`{"session_name", "target", "meta", "messages", "events"}`。

### `GET /api/sessions/{session_name}/search`

在已存会话上跑 FTS5 / semantic / hybrid 搜索。

Query 参数：

| 参数 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `q` | str | 必填 | Query。 |
| `mode` | `auto\|fts\|semantic\|hybrid` | `auto` | 搜索模式。 |
| `k` | int | `10` | 最多回几笔。 |
| `agent` | str | （无） | 依代理过滤。 |
| `type` | str，可重复 | （无） | 只要这些类型的事件：`user`、`text`、`tool_call`、`tool_result`、`trigger`、`channel`、`subagent`。其他值返回 `400`。 |
| `tool` | str | （无） | 只要这个工具的调用与结果。 |

Response：`{"session_name", "query", "mode", "k", "count", "results", "warning"?}`；`warning` 说明为什么只用关键字搜索。每笔 result：`{content, round, block, agent, block_type, score, ts, tool_name, channel}`。

Side effect：未建索引的事件会索引起来 (幂等)；代理执行中会用 live embedder，否则从 config 加载。

### `WS /ws/sessions/{session_name}/search/build`

建立会话的搜索索引并发送进度。Query 参数：`embedder`、`model`、`dimensions`、`force`。一个会话同时只能有一次建立。每个 frame 是 `{"phase", "percent", "blocks_indexed", "blocks_total", "agent", "job_id"}`，最后一个是 `{"status": "ok"|"failed"|"cancelled", "error", "stats", "job_id"}`。连接关闭后建立仍会继续。

### `GET /api/jobs/{job_id}`

长时间工作（例如建立索引）的状态：`{"job_id", "operation", "state", "version", "progress", "started_at", "finished_at", "error", "result"}`。`state` 为 `running`、`done`、`failed` 或 `cancelled`；`done` 时才有 `result`。加上 `wait`（秒，最多 20）时，要等到工作比版本 `seen` 更新才返回。结束的工作可读取十分钟；未知的编号返回 `404`。

### `DELETE /api/jobs/{job_id}`

停止执行中的工作，返回它最后的状态。

### `GET /api/sessions/{session_name}/artifacts/{filepath}`

传回存在会话旁边 `<session>.artifacts/` 目录里的文件，例如 `image_gen` 产生的图片。加上 `small=true` 时，静态图片以每边最多 720 px 的 WebP 传回；本来就小或无法缩小的照原样传回。

- `filepath` 相对于那个目录（例如 `generated_images/cat.png`）。
- 绝对路径与 `..` 会以 `400` 拒绝。
- 没有文件或没有这个目录时返回 `404`。
- MIME 类型由文件名推测；`Range` 的用法与 `GET /api/files/raw` 相同。
- 另一台机器上的会话，还没复制过来的文件会从那里读取。

### 运行中生物的模块

模块是运行中生物可在运行时配置的部分：插件、供应商原生工具（`native_tool`）或一般工具（`tool`）。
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

打开或关闭模块：`{"enabled": true}` 或 `{"enabled": false}` 是它应有的状态，没有请求体时则翻转。插件的响应为 `{"name", "enabled"}`。对 `tool` / `native_tool`，会为此生物
关闭或开启该工具（对模型隐藏、调用时拒绝、随会话保存），并返回
`{"name": "lab_query", "enabled": false, "warning": ""}`；关闭框架工具（`info`、`skill`、
`send_channel`、`group_send`）时 `warning` 不为空。找不到该类型与名称的模块时返回 404
（供应商原生工具必须使用 `native_tool`）。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options`

读取 `{"type", "name", "schema", "options"}`，或套用 `{"values": {...}}`。没有运行时选项的工具，其 `schema` 为空。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/memory`

生物记忆里的笔记，新的在前：`{"notes": [{"name", "text", "where", "by", "at", "change_id", "secret", "after_web", "earlier"}]}`。`by` 是 `creature`、`user`，或旧会话留下的 `earlier`；团队与保留的笔记还可能是 `creature:<name>`，保留的文件被手动编辑过则是 `outside`；`secret` 是 `masked`（密钥已被遮住）或 `maybe`（文本里可能有密码），`after_web` 表示写下它之前读过网络内容。`where` 是 `session`、`team` 或 `kept`。笔记之外，`kept` 说明谁共用保留的笔记、放在哪个文件夹：`{"kind": "project" | "creature" | "folder", "name", "path", "unread", "former"}`，不能保留时为 `null`。`unread` 是读不了的文件名，`former`（`[{"name", "folder", "notes"}]`）是旁边文件夹已经不在的项目（只在这个项目没有保留的笔记时），`POST .../memory/take-over` 带 `{"folder"}` 就接过它的笔记；`team` 为 true 表示图里有其他生物会看到团队笔记。`earlier` 为 true 表示笔记以前写过别的内容，`gone`（`[{"name", "where", "by", "at"}]`）是已删除的笔记；`GET .../memory/earlier?name=&where=` 取得两者以前的内容，新的在前：`{"texts": [...]}`。`PUT` 的回答里，`stale`（`[{"words", "name", "where"}]`）是还写着被换掉内容的其他笔记。

`PUT` 接受 `{"name", "text", "base", "where"}` 并返回笔记；会话的笔记以 `"where": "team"` 或 `"kept"` 保存就会移过去；这两种笔记以 `"where": "session"` 保存、`base` 带自己的 `change_id`，就会移进这个会话；`text: null` 删除该笔记。带上 `base`（你编辑的那一版的 `change_id`，新笔记用 `""`）时，若笔记在那之后改过就不动它，并放在 `conflict` 返回；不带则一律保存。不能用的名字返回 400。`GET` / `PATCH .../scratchpad` 仍以 `{key: value}` 的形式可用。

#### 由谁建立，以及生成上限

生物带有 `parent_creature_id` 与 `spawn`；频道带有 `creator` 与 `closed`。`spawn` 中，
`limit` 是它下面可以活着多少生物，`child_limit` 是它的新孩子下面可以有多少，
`generation` 是它在这条线的第几代（0：特权），`first` 与 `ratio` 是这条线的规则。
`null` 表示不限。

| 方法 + 路径 | 用途 |
|---|---|
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | 移除一只生物。它的孩子与频道交给它的创建者；加上 `?subtree=true` 会把它下面的全部一起移除。回应中的 `waiting` 列出要等机器回来才会移除的生物（`name`、`machine`）。 |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | 变更它的上限：body 为 `limit`（这只生物；特权生物返回 400）、`first` 与／或 `ratio`（整条线）。数量是从 0 起的整数或 `"unlimited"`，`ratio` 为 0 到 1，`"default"` 清除设定。返回 `{"spawn"}`。 |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | 变更频道：body 为 `description`、`closed` 与／或 `attention`。`attention` 只改写到的字段，成员也是；`null` 拿掉一个。返回该频道。 |
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | 发送消息：body 为 `content`、`sender`（默认 `"human"`）与 `reply_to`（所回复消息的 id）。带上 `message_id`（消息应有的 id）时，重复发送的消息只算一次。返回 `message_id`，以及尚未收到的机器 `held_for` / `not_delivered_to`。 |
| `GET /api/sessions/rooms` | 每个运行中的会话与频道：最新一条消息 `last`、用户还没读的数量 `new` 与从哪条开始 `first_new`，以及 `decisions` 的数量。`waits_for` 按消息写出不在的机器，它们回来后才收到。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/read` | 用户读到了 `message_id`；不给就是全部已读。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/read-now` | 让生物现在就读在频道里等着它们的消息：body 为 `creatures`（它们的 id）；没写就是所有生物。返回 `readers`，也就是有东西可读的生物名字。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/stop` | 一次停下全部成员。它们在那之前互相说的话，会等到下一条不是队友写的消息才读。 |
| `GET /api/sessions/rooms/{session_id}/{channel}/decisions` | 决定了事情的消息，新的在前。对 `…/decisions/{message_id}` 用 `PUT` 加上标记，用 `DELETE` 取消。 |
| `GET /api/sessions/rooms/{session_id}/{channel}/find?q=` | 内容或写的人含有 `q` 每个词的最新消息，最多 `limit` 条。 |
| `GET /api/sessions/{session_id}/creatures/ch:{channel}/history` | 频道消息的一页；`around=<message_id>` 返回包含该消息的那一页。回复其他消息的消息带有 `reply_to` 与 `quote`（`sender`、`sender_id` 与前 120 个字符）。 |

### 一只生物分化成两只

新的那只有什么，见[使用指南](../guides/become-two.md)。`{creature}` 代表
`/api/sessions/{session_id}/creatures/{creature_id}`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {creature}/bud` | 分化之前要知道的事：`{"cannot", "name", "folder", "same_folder"}`。`cannot` 是空的，或说明为什么不能：`outside`、`program`、`unsaved` 或 `older`。`name` 是它会得到的名字，`folder` 是这只生物的文件夹。`same_folder` 是空的，或说明为什么没有项目的副本：`not_a_repository`、`no_git`、`no_commit`、`sandbox` 或 `limited`。 |
| `POST {creature}/bud` | 分化。字段都可以省略：`name`；`turn` 与 `branch`（从哪个回答之后开始，不给就是到现在为止的一切）；`folder`（`own` 或 `same`，不给时能有副本就用副本）；`task`（对新的那只说的话）；`word`（对原来那只说的话）。返回 `{"creature_id", "session_id", "name", "bud_of", "folder", "branch", "carried", "left"}`。`carried` 是还没 commit 就带过去的文件数，`left` 是太大而没带的新文件数。 |
| `POST {creature}/give-back` | 分化出来的那只写下原来那只该知道的事，交给它，然后离开。立刻返回原来那只的 `{"creature_id", "name"}`，不等它做完。 |

从另一只分化出来的生物，状态里有 `bud_of`：那只的 `{"creature_id", "name"}`。那只已经不在团队里时，`creature_id` 是空的。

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

珍珠是生物用 `canvas` 做的网页、文档、代码或图片，它生成的图片，或用户留下的
内容。每次改动都是一个版本，保存在会话里。`{base}` 代表
`/api/sessions/{session_id}/creatures/{creature_id}/pearls`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {base}` | `{"recorded", "pearls": [{"pearl_id", "kind", "title", "surface", "versions": [...]}]}`，旧版本在前。生物没有会话时 `recorded` 为 `false`。Query `branch_view`：JSON 对象 `{"<turn>": <branch>}`；不给则用 生物当前选中的分支。 |
| `GET {base}/saved-as` | 这些珍珠在 `/api/pearls` 里使用的 `session` 与 `creature`。团队分布在多台机器时，每台机器各有自己的文件。 |
| `GET {base}/{pearl_id}/versions/{version_id}` | 一个版本。网页带有 `html`、`data`、`allowed_hosts` 和 `state`，文档和代码带有 `text`。 |
| `GET {base}/{pearl_id}/versions/{version_id}/content` | 内容文件。内容不会改变，可以缓存。 |
| `POST {base}/{pearl_id}/versions/{version_id}/errors` | `{"errors": [{"message", "line"}]}`，用户打开的页面发生的脚本错误（`version_id` 可以是 `latest`；行号未知时 `line` 为 0）。生物在下一次请求时读到。返回 `{"told"}`，较早的版本为 `false`。 |
| `GET /api/sessions/{session_id}/pearls` | 一次取得会话中所有生物的列表：`{"creatures": {"<creature_id>": <同 GET {base}>}}`。几秒内读不到的生物不会列出。 |
| `GET /api/pearls` | 所有已保存会话里每颗珍珠的最新版本，最近修改的在前：`{"pearls", "sessions", "projects", "total", "cut", "unread"}`。好几个会话里没有改过的副本是同一行，`in_sessions` 列出全部；`in_text` 是 `search` 中只有珍珠内容才有的词，这时 `excerpt` 从找到的地方开始；标题有这些词的在前，完整的词排在词的一部分之前；`title_only` 只搜索标题。页面只算读者看得到的文字。每份内容搜索前 200,000 字；`cut` 是更长而没有找到的珍珠数。`projects` 是有珍珠的项目。查询参数：`search`、`kind`、`project`（id 或 `none`）、`limit`（默认 60，最多 1000）、`offset`，以及先查找新会话文件的 `refresh`。`unread` 是这次来不及读取的会话数；再请求一次就会接着读。 |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}` | 一颗珍珠，用 `GET /api/pearls` 中该行的 `session` 和 `creature` 指定，不论会话是否在运行，也不会启动任何东西。`{"creature", "pearl", "state", "running", "machine", "away", "session"}`：`pearl` 带有版本，格式同下方的 `GET {base}`；`state` 是网页保存的状态；`running` 是可用于运行中路由的 `{session, creature}`，没在运行时为 `null`；`away` 表示拥有会话的 `machine` 不在线；`session` 是它的行。 |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}`、`…/content` | 一个版本与它的内容文件，同下方的 `GET {base}/{pearl_id}/versions/{version_id}`。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions` | 加上用户的版本：`{"based_on", "content", "title"}`。运行中的生物会自己加入；否则写进已保存的会话（在拥有它的机器上），生物会在下一条消息时知道。返回该生物的列表。已有更新的版本时为 `409`，机器不在线时为 `503`，另一个程序正开着会话时为 `423`。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}/restore` | 把那个版本加为最新版，应答相同。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/state` | 把 `{"state": {...}}` 并入网页保存的状态。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/messages` | 从网页发送 `{"name", "data", "origin"}` 给它的生物；会话没在运行时为 `400`。 |
| `DELETE /api/pearls/{session_name}/{creature_name}/{pearl_id}` | 用同样的名称删除，不论会话是否在运行；另一个程序正开着会话时为 `423`。返回 `node` 与 `node_waits`：为真时，`node` 中的机器不在线或没有回应，会在回来后从自己的副本里删除它。 |
| `POST {base}/{pearl_id}/versions/{version_id}/restore` | 把该版本追加为最新版本，返回更新后的列表。已经是最新版本时返回 `409`。 |
| `POST {base}/{pearl_id}/versions` | 追加用户自己的版本。Body `{"based_on": "<version_id>", "content"?, "title"?}`，返回更新后的列表。`based_on` 不是最新版本时返回 `409`，不保存任何内容。 |
| `POST {base}` | 新建珍珠。Body `{"kind", "title", "content"}`；图片用 `{"kind": "image", "artifact"}`，`artifact` 是会话 artifacts 中图片的路径。返回更新后的列表和新的 `pearl_id`。已有珍珠包含该图片时返回那个珍珠。 |
| `DELETE {base}/{pearl_id}` | 删除珍珠和它的所有版本，返回剩下的列表。每个列表里的 `deleted` 把已删除的 `pearl_id` 对应到它原有的 artifacts。聊天保留它的记录，生物在下一次请求时得知。没有这颗珍珠时返回 `404`。 |

版本包含 `version_id`、`number`、`title`、`artifact`、`media_type`、`size`、`made_by`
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
  "running_count", "last_active"}}`。顺序：置顶在前；每一组里先是没有指定位置的项目
  （按 `last_active` 由新到旧，再按名字），然后是其他项目，按保存的顺序。项目的 `above` 是能与同名项目区分的上层文件夹（或它的机器），没有同名项目时为空。

### `PUT /api/projects/order`

- Body：`{"order": [{"id", "path", "node"}, ...], "node": str|null, "pinned": bool,
  "include_hidden": bool}`：同一个节点、同一个置顶组里显示的所有项目。发现的项目需要
  `path` 和 `node`，并会因此保存下来。
- Response：同 `GET /api/projects`。列表不完整时 `400`，id 不存在时 `404`。

### `GET`、`PUT /api/projects/{id}/session-order`

项目里已保存会话的顺序，以名称表示：`{"order": [str, ...]}`。第一次 `GET` 会按会话
生成，最近用过的在前。

### `PUT /api/sessions/{name}/project`

把会话移到一个项目；它的生物从此在那个文件夹工作。

- Body：`{"project_id": str}`。
- Response：`{"pwd", "project", "pwd_change_pending", "pwd_change_error"}`；要等一轮结束才
  移动时是 `202`。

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

开启多用户认证时，所有项目路由都跟随请求的用户（不需要 admin 令牌）。

---

## 节点进程

进程启动期间，关于生物的请求会等待；进程停下时返回 `503`。

### `GET /api/node`

生物在服务器里运行时为 `{"separate": false, "state": "ready"}`。否则 `state` 是
`starting`、`ready`、`busy`、`restarting` 或 `stopped`，并带有 `since`（秒）、`crashes`、
`exit_code`、`left_out`（没有重新打开的会话）和 `next_try`（KT 何时再启动停下的进程，
自 1970 年起的秒数，否则为 `null`）。`busy` 的进程没有回应的时间比 `KT_LOOP_END_SECONDS` 还多
10 秒时，`hangs` 为 true；页面这时会提供重新启动，被结束的轮次等用户决定。两种情况都有 `disk_full`：KT 的磁盘是否满了、只能读取。`WS /ws/changes` 以 `node` 这一类通知变化。

### `POST /api/node/start`、`POST /api/node/restart`

立刻启动停下的进程，或关闭它的会话并在新进程里打开。两者的回应与 `GET /api/node` 相同；生物
在服务器里运行时为 `409`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on`

让生物接着做被中断的轮次（其轮次状态带有 `"cut_off": true`）。Response：
`{"going": bool}`，没有这样的轮次时为 `false`。

`{"more": true}` 会超过结束这一轮的上限继续做，例如插件 `budget` 的 `cost_budget`；没有这样的上限时，回答与没有可继续的轮次时相同。

### `POST /api/sessions/{session_id}/go-on`

让会话里被 KT 某次重启中断的生物全部接着做。Body `{"id"}`：`GET /api/sessions/open` 里 `cut_off`
其中一条（`{id, creatures, at, crashed}`，只有运行生物的进程结束时 `crashed` 为 `true`）的 id。Response：`{"going": [名称]}`，已经没有在等的时为空。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/outage`

结束生物对模型服务的等待。Body `{"stop": bool}`：`false`（默认）立刻再问一次，`true` 不再尝试。Response：`{"waited": bool}`，没有在等时为 `false`。等待期间，生物的 `turn` 带有 `"outage": {"service", "at", "try", "of", "who"}`：下次尝试的时间、第几次、总共几次（0：没有上限），以及在等的子代理，没有则为空字符串。`waits_since`（或 null）与 `waited_s` 说明轮次里有多少时间不是在工作。聊天 socket 以 `service_outage` frame 发送同样的内容，等待结束时为 `null`。

服务收到请求 20 秒还没有开始回答，不算这种等待。聊天 socket 在列表有变时以 `service_silence` frame 发送 `"silence": [{"service", "waits_since", "how", "job"}]`，全部都有回答后为空列表；`session_info` 也带有它。`how` 是 `silent`、`works`（服务有送来动静）、`thinks`，或立刻发送的 `again`：服务没有回答，正在再问一次，`try` 与 `of` 的意思同上；`job` 是提问的子代理的 job id，生物自己的请求则为空字符串。

## Gems

调用者账号的 [Gems](../guides/gems.md)。开启账号时，未登录得到 401。

| Method + path | 用途 |
|---|---|
| `GET /api/gems` | 账号的所有 Gems：状态、下次醒来、未完成项目、新结果，以及 `ringing`（`id`、`at`、`text`）：已经到通知时间的未读结果。 |
| `POST /api/gems` | 新增一个：`name`、`purpose`、`looks_after`、`creature`、`model`、`look`、`settings`。它立刻醒来。 |
| `GET /api/gems/options` | 节奏、可用的时间写法与默认设置。 |
| `GET /api/gems/options/month?model=&gem=` | 每种节奏用 `model` 一个月大约用多少：`rhythms` 有 `tokens` 与 `usd`（用订阅或不知道价格时为 null）。`measured`：按 `gem` 这只 Gems 最近几天实际用的算，否则是估计。 |
| `GET \| PATCH \| DELETE /api/gems/{gem_id}` | 读取（含所有设置）、修改给出的字段，或移除。会话留着。 |
| `POST /api/gems/{gem_id}/open` | 加载它的会话；返回可对话的 `session_id` 与 `creature_id`。 |
| `GET /api/gems/{gem_id}/used` | 最近七天的 `days`、`tokens` 与费用：它自己的会话和它开的会话。 |
| `POST /api/gems/{gem_id}/wake` | 立刻叫醒。 |
| `POST /api/gems/{gem_id}/rest` | 休息到第二天早上或 `until`；`end: true` 结束休息。 |
| `GET /api/gems/{gem_id}/diary` | 每次醒来的记录，最新的在前。Query：`limit`、`before`。 |
| `GET \| POST /api/gems/{gem_id}/work` | 它的清单，或新增一项：`what`、`state`、`note`、`wake`。 |
| `PATCH \| DELETE /api/gems/{gem_id}/work/{item_id}` | 修改或移除一项；空的 `wake` 取消它的时间。 |
| `GET /api/gems/{gem_id}/results` | 它告诉用户的结果，最新的在前。 |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` | 标记为已读。 |
| `GET /api/gems/{gem_id}/chat` | 已安装的聊天应用与设置步骤，以及这个 Gems 的机器人：状态、问题、地点、谁会被听到。所有者把代码发给机器人之前有 `pair`（`{code, url}`）。 |
| `GET /api/gems/{gem_id}/chat/symbols` · `GET /api/gems/{gem_id}/chat/symbols/picture` | 它的聊天应用里的表情与贴纸（`[{token, key}]`），以及其中一个（`key`）的原图。 |
| `POST /api/gems/{gem_id}/chat/links` | 连接机器人：`app`、`token`、`language`。不行时是 400，并用一句话说明该按哪里。 |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` · `DELETE /api/gems/{gem_id}/chat/links/{link_id}` | 再问一次应用并重新连接；或移除机器人与它的令牌。 |
| `PATCH \| DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` | 修改 `kind`（`mine`、`group`）、`everybody`、`people`（`{id: 名字}`）、`collect_seconds`（`null`：`mine` 为 2，`group` 为 10）、`shows_typing`；或忘掉这个地点。 |
| `GET /api/looks` | 账号替生物和 Gems 做的图，`{looks, limits}`：`id`（用在 `look`）、`name`、`color`、`pictures`、`loops`、`version`，以及文件的大小限制。 |
| `POST /api/looks/drafts` | 开始做一个。内容是放好图的 zip 文件，或空的。每次回答都是整份草稿：`id`、`parts`（每张图的 `file`、`fault`、`notes`）、`missing`、`unused`、`look`。`fault`（`code`、`text`）说明 zip 文件为什么不能用。 |
| `PUT \| DELETE /api/looks/drafts/{draft}/{part}` | 把内容当成其中一张图（`still`、`work`、`wait`、`idle`、`sleep`、`face`；`?name=` 是文件名），或把它拿掉。 |
| `POST /api/looks` | 留下草稿：`{draft, name}`。 |
| `GET /api/looks/{look}/{picture}.webp` | 一组图或草稿里的一张，由 KT 重新画过。 |
| `DELETE /api/looks/{look}` | 删除；`gems` 是每只用过它的 Gems 换成的新图。 |

---

## 共生者

在 KT 外面管理调用者账号的整个 KT 的 Agent，见[共生者](../guides/symbionts.md#整个-kt)。账号和 laboratory host 的规则和 Gems 相同。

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

[驱力](../concepts/multi-agent/drive.md)的记录。一个 *会话*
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
| `PATCH /api/sessions/{session_id}/drives/{drive_id}` | 修改内容（title、spec、priority……），要附上目前的 revision。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/assign` | 指派/重新指派给一个图成员（图权限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/unassign` | 取消指派（图权限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/owner` | 转移所有权边界（经审计）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/transition` | 暂停、继续、等待、受阻或取消；`active` 也能重新开始已取消的。 |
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
  提案，没有则为 null。`goes_on_at` 是最近几个回合没有进展的 Drive 何时继续，
  没有则为 null。`waits_for` 列出它的生物交出去、它正在等的工作，每项是
  `{"kind", "name"}`，kind 为 `creature`、`subagent`、`tool`、`command`（没有名称）
  或 `machine`（现在问不到的机器）；没有在等时为空。`status_change` 是 `{"what", "by", "at"}`：什么给了
  Drive 目前的状态（`resumed`、`restarted`、`paused`、`interrupted`、
  `cancelled`……）、actor 与时间；较早写下的记录没有它，为 null。
- `propose` 在策略立即接受时返回更新后的 detail，或在需要验证器/另一个
  审批者定案时返回 `{"proposal_id": ..., "target_status": ..., "pending": true}`——
  然后用那个 `proposal_id` 调用 `approve`。
- Drive 至少一次投递并逻辑去重；没有恰好一次保证，一个被恢复的尝试
  可能浮现一个恢复警告（见
  [驱力](../concepts/multi-agent/drive.md)）。

### `GET /api/persistence/viewer/{session_name}/drives`

一个 **已保存**（非活）会话的只读持久 Drive 行，直接从会话的
Drive sidecar（`<name>.kohakutr.drives`）读取而不恢复它。行是遮蔽的，
且不携带 `allowed_actions`（查看器是只读的）。会话文件不存在则 `404`。

### Drive 端点的状态码

除通用表外，Drive 错误通过 `api/app.py` 的 `DriveError` 适配器映射：

| 状态 | 何时 |
|---|---|
| `409` | revision 冲突 / 幂等冲突 |
| `403` | 权限拒绝（actor 无此能力） |
| `422` | 注册项被停用 / 不兼容 / 未找到，或无效转换 |
| `404` | Drive / 会话未找到 |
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
对账号未开放的路径，有些会改为返回[登录与令牌](../guides/authentication.md)中说明的 `403`。

### `GET /api/files/tree`

嵌套文件树。

Query 参数：`root` (必填)、`depth` (默认 `3`，限制在 `1..10`)。

Response：递回对象 `{"name", "path", "type": "directory"|"file", "children": [...], "size"}`。

### `GET /api/files/find`

用名称或路径的一部分查找文件夹下的文件，最多 30 个，最相符的在前。不含隐藏文件和 git 忽略的文件。文件名会保留半分钟。

查询参数：`root`（必填）、`query`。

响应：`{"children": [{"path", "name"}]}`；`name` 是 `root` 之下的路径。

### `GET /api/files/browse`

文件系统 UI 用的目录浏览。启用账号时，调用者自己的工作文件夹排在 `roots` 的第一位。
`node` 指定一台已连接的机器，列出那台机器的文件夹，而不是这台服务器的。

Query 参数：`path` (选用)、`node` (选用)。

Response：`{"current": {...}, "parent": str|null, "roots": [...], "directories": [...]}`。

在 Windows 上，`roots` 是系统已分配的盘符。不带 `path` 时会逐个检查每个盘，最多等一秒：
没有介质的盘不列出，还没应答的盘照样列出。带 `path` 时只读取该目录，`roots` 沿用之前的检查结果。

### `GET /api/files/read`

读一个文本档。

- Query 参数：`path` (必填)、`session` 与 `creature` (可选，须同时提供)。
- Response：`{"path", "content", "size", "modified", "language"}`。

提供 `session` 与 `creature` 时，读的是该生物所指的文件：`path` 可以相对于其工作文件夹，
也可以是该会话的 artifact URL；也可以在工作文件夹之外，只要调用者能读那里的文件。
工作文件夹以外的网络共享以 `outside` 拒绝，URL 以 `invalid` 拒绝，超过 2 MB 的文本以 `too_large` 拒绝。生物只在发出请求的用户自己的 engine 中查找，
文件在运行该生物的机器上读取。

### `GET /api/files/raw`

返回文件的原始字节与 media type。Query 参数与错误同 `GET /api/files/read`，生物的文件上限为 32 MB，
带 `download=true` 时没有上限。
响应带有 `X-Content-Type-Options: nosniff`；HTML、SVG、XML 另带沙盒化的 `Content-Security-Policy`，
生物的 HTML 以 `text/plain` 返回。

- `conversation` 与 `speaker` 指出显示该文件的会话和生物，文件便在该会话所在的机器上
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
- 带 `session` 和 `creature` 时，文件存进该生物的工作文件夹，在运行该生物的机器上，大小不限：`path` 是文件名，
  `folder` 是目录里的文件夹 (默认 `attachments`，`.` 是工作文件夹本身)。不会覆盖同名文件，响应里的 `path`
  是那里的完整路径。`folder` 在工作文件夹之外时会被拒绝。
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

列出生物工作文件夹中与最近一次提交不同的文件，不论是否已暂存，也包含新文件。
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

### `POST /api/sessions/{session_id}/creatures/{creature_id}/undo`

撤销生物用文件工具改过的行，或再做一次。生物运行中才能用，在它所在的机器上进行；生物在下一次输入时得知。

Body：`{"changes": [...], "again": false, "texts": {}}`。`changes` 是工具结果的 `change` 字段，旧的在前；每个可带 `only`，
也就是要处理的位置编号 (新文件是位置 `0`；要再做一次时，`made` 需要它的 `text`)。`texts` 是开着但未保存的文件内容，以路径为键。

Response：`{"done": ["<change id>:<number>"], "refused": [{"key", "path", "reason"}], "texts": {path: text}}`。
`texts` 是撤销后的未保存内容。`reason` 为 `changed` (那几行已经不一样)、`unclear` (同样的行出现多次)、`unsaved`、`missing`、
`exists`、`denied` 或 `lost` (改动没有保存)。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/undone`

Response：`{"undone": ["<change id>:<number>"]}`，目前已撤销的位置。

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

抓 Codex 过去 14 天的用量。状态：`200`、`401` (Token refresh 失败)、`404` (没登录)。

### Backend

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "provider_name", "provider_native_tools", "built_in", "has_token", "available", "model_fields"}]}`。`model_fields` 列出发往它的请求会带 `max_output`、`temperature`、`reasoning_effort`、`service_tier` 之中的哪些。

#### `GET /api/settings/native-tools`

由供应商运行的内置工具：`{"tools": [{"name", "provider_support", "description"}]}`。

#### `POST /api/settings/backends`

- Body：`BackendRequest` (`name`、`backend_type` 默认 `"openai"`、`base_url`、`api_key_env`、`provider_name`、`provider_native_tools`)。
- Response：`{"status": "saved", "name"}`。

#### `PUT /api/settings/backends/{name}/outage`

修改供应商的[服务没有响应时](configuration.md#服务没有响应时)怎么做。Admin。

- Body：`enabled`、`tries`（0 表示没有上限）、`first_wait`（秒）中的任何几项；`{}` 回到默认值。
- Response：`{"name", "outage": {"enabled", "tries", "first_wait"}}`。`GET /api/settings/backends` 的每一行都有同样的 `outage`。

#### `DELETE /api/settings/backends/{name}`

删除用户自己的供应商及其 key。内置后端不能删 (`400`)。

- Query：`presets`（默认 `false`）。设为 `true` 时，该供应商的 preset 会一起删除；如果默认模型、子代理模型或子生物模型用的是其中一个，这些设置也会一起清除。不设时 preset 会留在列表中并带有 `provider_missing: true`，等重新添加同名供应商后就能继续使用。
- Response：`{"status": "deleted", "name", "presets": [], "kept_presets": [], "without_model": []}`。`presets` 是已删除的 preset，`kept_presets` 是现在没有供应商的 preset，格式都是 `provider/name`。`without_model` 列出每个指向这些 preset、现在找不到模型的设置，格式为 `{"kind", "name", "model"}`；`kind` 是 `default`、`subagent`、`child`、`summary`、`plugin`、`tool` 或 `gem`。
- 运行中的会话会保留它现有的模型。

### Profile

#### `GET /api/settings/profiles`

`{"profiles": [...]}`，字段：`name, model, provider, backend_type, base_url, api_key_env, max_context, max_output, temperature, reasoning_effort, service_tier, extra_body`。

#### `POST /api/settings/profiles`

- Body：`ProfileRequest`。`takes` 是 `image`、`audio`、`video` 的列表，写模型除了文字还收什么；`null` 表示由 KT 判断。`price` 是用户付的价格 `{input, output, cached?, cache_write?}`，每百万 Token 的美元；`null` 表示用 KT 知道的价格。省略则各自维持原样。
- Response：`{"status": "saved", "name"}`。

#### `DELETE /api/settings/profiles/{provider}/{name}`

Response：`{"status": "deleted", "name"}`。

#### `GET /api/settings/default-model`

`{"default_model"}`。

#### `POST /api/settings/default-model`

- Body：`DefaultModelRequest` (`name`)。
- Response：`{"status": "set", "default_model"}`。

#### `GET /api/settings/compact-model`

`{"compact_model"}`。空字符串表示每只生物自己的模型。

#### `POST /api/settings/compact-model`

- Body：`DefaultModelRequest` (`name`；空的表示生物自己的模型)。
- Response：`{"status": "set", "compact_model"}`。

#### `GET /api/settings/compact-idle`

`{"tokens", "default"}`：闲置的对话从多少 token 起压缩，`0` 表示从不；以及网页上的开关会设置的数字。

#### `PUT /api/settings/compact-idle`

- Body：`{"tokens": 150000}`；`0` 表示关闭。
- Response：与 `GET` 相同。
- 不是 0 以上的整数时返回 400。

#### `GET /api/settings/pictures`

`{"model", "last_pictures", "usual", "models", "providers"}`。`model` 是默认的画图模型，写成 `provider/model`；空字符串表示由 `usual` 来画。`last_pictures` 是 `-1` 时由生物决定。`models` 列出每个模型的 `available`、`format` 和它做得到什么。

#### `PUT /api/settings/pictures`

- Body：`{"model", "last_pictures"}`；没写的不变，`null` 表示取消。
- Response：与 `GET` 相同。供应商不存在或张数超过 16 时返回 400。

#### `POST /api/settings/pictures/models`

- Body：`{"provider", "model", "format"}`；`format` 是 `openai`、`gemini`，或留空，用那个供应商平常的方式。
- Response：这个模型在 `models` 里的那一行。

#### `DELETE /api/settings/pictures/models`

移除你添加的模型：`?provider=&model=`。

#### `GET /api/settings/models`

同 `GET /api/catalog/models`。

#### `GET /api/settings/prices`

- Query：`model`，选择器（`provider/preset@variation`）或模型 id。
- Response：`{model, provider, subscription, price, own, long, long_above, source, read_on}`。`price`
  是每百万 Token 的美元单价 `{input, cached, cache_write, output}`，不知道价格时为 `null`。`own` 表示价格是用户填的。
  `long` 是输入超过 `long_above` 个 Token 的请求单价。`subscription` 表示由固定方案支付。
  `source` 是价目页，`read_on` 是读取日期。

### 工具与插件默认值

#### `GET /api/settings/spawn`、`PUT /api/settings/spawn`

整个 KT 的[生成上限](configuration.md#生成上限)：`{"first": 16, "ratio": 0.5}`。body 放要变更
的值；`null` 恢复默认。变更立刻对运行中的生物生效。设有管理令牌时，`PUT` 需要它。

#### `GET /api/settings/attention`、`PUT /api/settings/attention`

整个 KT 里[频道消息什么时候读](configuration.md#频道消息什么时候读)：
`{"mode", "quiet_seconds", "messages", "pause_seconds", "active_turns"}`。body 放要改的值，
`null` 回到默认。设了管理 token 时，`PUT` 需要它。

#### `GET /api/settings/node`、`PUT /api/settings/node`

[生物在哪里运行](configuration.md#节点进程-nodejson)：`{"process": "same" | "separate",
"idle_minutes", "can_separate", "from_environment"}`。`from_environment` 是优先于设置的 `KT_NODE_PROCESS`
的值，没有则为 `null`。`PUT` 的 body 放要变更的值：`process` 或
`idle_minutes`；`null` 恢复默认。下次启动服务器时生效。
设有管理令牌时，`PUT` 需要它。

#### `GET /api/settings/logs`、`PUT /api/settings/logs`

KT 几天后删除[自己的日志](configuration.md#日志文件-logsjson)：`{"keep_days": 30}`，`0` 表示不删。
`PUT` 的 body 里 `null` 恢复默认；不是 0 以上的整数则返回 `400`。设有管理令牌时，`PUT` 需要它。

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

`{"values": {...}}`。`kt.everywhere` 记录 Gems 或外部 Agent 为用户的每个浏览器设置了哪些值：键，以及设置的时间（毫秒）。

#### `POST /api/settings/ui-prefs`

- Body：`UIPrefsUpdateRequest` (`values`)。
- Response：`{"values": <合并后>}`。

### MCP

#### `GET /api/settings/mcp`

`{"servers": [...]}`：按存储的原样返回每个条目，`${VAR}` 标记不展开。这条和下面的路由都接受 `node`，
即一台已连接电脑的名称，指的就是那台电脑的服务器。

#### `POST /api/settings/mcp/read`

读懂服务器的 README 给其他程序的内容。body 为 `{"text"}`；response 为
`{"servers": [...], "blanks": [{"server", "field", "key", "value"}]}`，`blanks` 是留给用户填的地方。
不会保存任何东西。文字里没有服务器时返回 400。

#### `POST /api/settings/mcp`

- Body：`MCPServerRequest`。
- Response：`{"status": "saved", "name"}`。

#### `PATCH /api/settings/mcp/{name}`

body 为 `MCPServerPatch`（`MCPServerRequest` 中除 `name` 外的任意字段）。`based_on` 是修改时所依据的列表条目：服务器在此期间已变更时返回 409，不保存。Response：`{"status": "saved", "name", "server"}`。

#### `POST /api/settings/mcp/{name}/test`

连接、列出工具、断开。可选的 body 和 `PATCH` 的字段相同，只试用而不保存。没有 `connect_timeout` 时，程序有三分钟，地址有 20 秒。Response 为 `MCPTestResult`：`{"ok", "error", "tool_count", "tools", "elapsed_ms"}`；失败时 `ok: false`。KT 知道原因时，`error` 的第一行说明那是什么意思（`sandbox (MCP) does not let KT in without a valid sign-in.`），接着是细节（例如 `MCP server sandbox: HTTP 401 Unauthorized from http://host/mcp; check the headers/token`）。

#### `DELETE /api/settings/mcp/{name}`

Response：`{"status": "removed", "name"}`。

### Drive 运行时

经 Studio 设置门面的、节点定向的 [驱力](../concepts/multi-agent/drive.md)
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

## 其他路由

[HTTP 路由](http-routes.md) 列出每个路由与它的字段：目录、包与 Studio、查看已保存的会话、账号、从其他装置使用、
机器、更新、健康状态。用途写在指南里：[Studio](../guides/studio.md)、[包](../guides/packages.md)、
[登录与令牌](../guides/authentication.md)、[使用多台机器](../guides/laboratory.md)、[UI 扩展](../guides/ui-extensions.md)。

- 属于另一台机器的请求，用 `on_node` 或 `node` 指定那台机器。
- 有些路由在第二个地址上有同样的回答。新的客户端请用第一个：

| 第二个地址 | 等同于 |
|---|---|
| `/api/configs/creatures`、`/api/configs/terrariums` | `/api/catalog/creatures-scan`、`/api/catalog/terrariums-scan` |
| `/api/configs/…` | `/api/catalog/…`，用于 `models`、`commands` 与 `server-info` |
| `/api/registry/…` | `/api/catalog/packages/…` |
| `/api/studio/catalog/…` | `/api/catalog/builtins/…` |
| `/api/studio/…` | `/api/catalog/…`，用于 `creatures`、`modules`、`skills`、`templates`、`validate` 与 `workspace` |
| `/api/studio/module_schema`、`/api/studio/workspace/manifest/sync` | `/api/catalog/schema`、`/api/catalog/manifest/sync` |
| `/api/persistence/saved/…` | `/api/sessions/…`，用于列表、`stats`、`disk-usage` 与删除 |
| `/api/persistence/{family}/{session_name}/…` | `/api/sessions/{session_name}/…`，family 是 `artifacts`、`fork`、`history`、`resume` 或 `viewer` |
| `WS /ws/sessions/{session_name}/memory/build` | `WS /ws/sessions/{session_name}/search/build` |

---

## WebSocket 端点

帧是带有 `type` 的 JSON 对象。没有心跳，服务器也不会重连：连接关闭时，请重新连接。关闭代码 `1012` 表示生物的机器离线了；原因为 `team changed` 时，表示会话在另一台机器上多了或少了生物。
不能附上请求头的客户端先取得一次性票据：`POST /api/auth/socket-ticket`，内容是 `{"path": "/ws/..."}`，再用
`?kt_ticket=<ticket>` 打开 socket。见[登录与令牌](../guides/authentication.md)。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/chat`

和一只生物说话，并看到它整张关系图在做什么。服务器的每个帧都带有 `source`（这个帧关于哪只生物的名称）与 `ts`。一条
连接就足以涵盖会话里的所有生物：客户端帧里的 `target` 指定另一只。

客户端发送：

- `{"type": "input", "content": str | [part], "target"?, "event_id"?, "branch_view"?, "language"?}`：消息或 slash 命令。`event_id`
  是你自己给它的 id，每条消息都用新的。如果连接在你收到对应的 `user_input` 之前断开，就用同一个 id 再发一次：同一个 id，生物
  只会收下一次。Slash 命令以 `language` 的语言回答，与 [`SlashCommand`](#slashcommand) 相同。
- `{"type": "input_edit", "event_id", "content"}` 与 `{"type": "input_cancel", "event_id"}`：修改或收回还在等待的
  消息。回答（`input_edit_ack`、`input_cancel_ack`）的 `status` 是 `edited`、`cancelled` 或 `already_sent`。
- `{"type": "input_send", "event_id"}`：发送等待列表里带有 `unsent: true` 的消息。KT 在它被处理之前就停止了。
  `input_cancel` 会收回它。
- `{"type": "ui_reply", "event_id", "action_id", "values"?}`：回答问题或审批。回答是 `ui_reply_ack`，`status` 为 `accepted`、`superseded`（已在别处回答）或 `unknown`（已经没有人在等这个回答）。
- `client_hello`（`{renderers: {...}}`）、`widget_msg`、`widget_state` 与 `inline_ui_state`：客户端能画哪些
  [小工具](../guides/chat-widgets.md)，以及里面发生的事。带着你自己取的 `confirm` 时，`widget_msg` 不管来几次都只算一次，
  而且每一条都会得到带着同一个 `confirm` 与 `status` 的 `widget_ack`。
- `{"type": "ping"}`：回答是 `{"type": "pong"}`。手机断网一阵子之后，留着的连接可能已经传不了任何东西，这样就能发现。

连接会在你已经接上生物之后才打开：这时再读取历史，两者之间就不会漏掉任何东西。如果某台机器三秒没有回应，连接会先打开，之后才送来
`{"type": "attached"}`：收到时再读一次历史。

加上 `?groups=1` 时，同时准备好的帧会合成一条消息 `{"type": "frames", "frames": [...]}`，顺序不变；只有一个帧时就照原样送来。
不加的话，每个帧各是一条消息。有好几只生物同时在写时请加上：客户端处理每条消息都要花时间。

服务器发送：

- 首先是频道里已有的消息（`history: true`），接着每只生物各一个 `activity_type: "session_info"` 的 `activity`：模型、上下文
  大小、Token、`capabilities`、正在等待的内容，以及 `given`：模型会收到文件的哪些部分，即 `pictures`（看不看得到图片）、
  `sound`、`video`（收不收得到声音、视频本身）、`frames`（收不收得到视频截取的图片）、`converts`（能不能打开各种录音与视频；不能时，`formats` 和 `played_bytes` 是 WAV 和 MP3 以外原样发送的声音格式与大小上限，`converter_mb` 是为其余格式要下载多少，没有可下载的就是 0）、
  `whole_text`、`lines`、`line_chars`（文字在这么多字节、行数、每行字符以内给全文）和 `read_bytes`（超过就只告诉它位置）。
- `user_input`：一条消息，也包含其他客户端送的。`input_queued`：它在等运行中的这一轮。`input_waits`：它在等离线的机器。
- `processing_start`、`text`（回答的一段：最先的几个字立刻送来，之后是模型在大约 50 毫秒内写的）、`processing_end`、`idle`。
- `activity`：工具调用、结果、Token 等；见[事件类型](#事件型别)。
- `tool_args_progress`：模型还在写的工具调用：`index`、`name`、`chars`。`canvas` 另有 `draft`：`kind`、`title`、`pearl`
  （要修改的那一颗）和 `text`，即第 `part` 段，接在前面各段之后；第 0 段表示文字重新开始。`whole: true` 时 `text` 是到目前为止的
  全部，给较晚连上的客户端。这些帧不会保存。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`reply_to`、`quote`、`timestamp`。
- `widget`、`widget_state`、`widget_close`、`widget_ack`、`ui_supersede`、`pearl_version`：界面与
  [珍珠](#珍珠生物做出来的东西带版本)。
- `error`：`content` 说明哪里不对。

客户端离开后，这一轮会继续。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/pty`

生物工作文件夹里的终端，在生物的机器上。受限账号不能使用。

- 客户端发送：`{"type": "input", "data": "ls\n"}` 与 `{"type": "resize", "rows", "cols"}`。
- 服务器发送：`{"type": "output", "data"}` 与 `{"type": "error", "data"}`。

### `WS /ws/programs/{program}/sign-in`

在手机的 KT App 里，用于 `claude-code` 和 `agy`：程序本身要求登录的终端。帧和生物的终端相同，
最后是 `{"type": "ended", "code"}`，带程序的退出代码：登录成功是 0。客户端离开后程序会继续等 30 分钟，
下一个客户端会再看到同一个问题。KT 不保存输入的任何内容。

### `WS /ws/sessions/{session_id}/observer`

只有会话的频道消息：`{"type": "channel_message", "频道", "sender", "sender_id", "content", "message_id",
"timestamp"}`。名称可能重复，`sender_id` 不会。

### `WS /ws/sessions/{session_name}/events`

运行中会话的事件，和保存的内容相同。查询参数：`agent`。第一个帧是 `{"type": "subscribed"}`，接着是
`{"type": "event", "key", "event"}`。不在这个服务器上运行的会话会收到 `reason: "not_live"` 的 `error`。

### `WS /ws/runtime/graph`

所有运行中的关系图：`subscribed`、和 `GET /api/runtime/graph` 相同的 `snapshot`，接着是每一次变化（`graph_id`、
`creature_id`、`channel`、`payload`、`version`），以及每条带有 `content_preview` 的 `channel_message`。

### `WS /ws/files/{agent_id}`

对代理工作文件夹做文件变动监看。

送出：

- `{"type": "ready", "root"}`：watcher 已启动。
- `{"type": "change", "changes": [{"path", "abs_path", "action": "added"|"modified"|"deleted"}]}`：每秒批次一次。隐藏 / 被忽略的目录 (`.git`、`node_modules`、`__pycache__`、`.venv`、`.mypy_cache` 等) 会被过滤。
- `{"type": "error", "text"}`。

### `WS /ws/changes`

告知页面所显示的某个列表已变化，页面随后重新请求对应的普通路由，不必轮询。不发送内容，只有每个列表的戳记；连接中断后，
戳记与先前相同的列表不必重新读取。

- 送入：`{watch: [kind, ...]}`，替换当前关注的集合。kind 有
  `runtime_graph`、`active_sessions`、`open_sessions`、`projects`、`metrics`、
  `session:<id>`、`drives:<id>`、`drive:<session>/<drive>`、`guests:<id>`、`pearl:<session>/<creature>/<pearl>`（以保存的名称，各自编码）、`modules:<session>/<creature>`（它的工具和插件、设置，以及现在能做什么）、`triggers:<session>/<creature>`、`memory:<session>/<creature>`、`prefs`（为用户的每个浏览器设置的值）、`settings`（整个 KT 的设置，包括密钥和服务的登录）、`accounts`（调用者看得到的账号、邀请和登录）、`audit`、`returns`（其他机器上没能恢复的会话）、`packages`（已安装的包）、`saved_sessions`（列表中已保存会话的内容，不含最后使用时间）、`pearls`（所有已保存会话的珍珠）、`node`、`nodes`、`remote_access`、`joining`（包括被封锁的机器）、`gems`、`symbionts`、`gem:<id>` 和 `symbiont:<id>`（该页面所显示的内容）、`held`（在这里等着不在的机器的消息和回答）。未知的 kind 不会出现在应答中。
- 送出：开始关注后发送 `{type: "watching", kinds, stamps}`，读取较慢的列表加入时会再发送一次；有变化时发送
  `{type: "changed", kinds, stamps}`（`stamps`：`{kind: 文字}`）；20 秒没有其他帧时发送 `{type: "alive"}`。每 4 到 16 秒读取其来源有变化的列表，大约每分钟读取全部一次；用户能设置的（`modules`、`triggers`、`memory`、`accounts`、`audit`、`settings`、`packages`、`prefs`、`joining`、`projects`、`session:<id>`）在会改变东西的请求完成时就读取，前五个除此之外大约一分钟读一次；会话开始、结束或成员改变时，也会读取 `projects` 和 `saved_sessions`；任何一台机器上的
  轮次开始、询问用户、继续或结束时，也会读取 `open_sessions` 和 `session:<id>`，最多每半秒一次。
- 列表以连接用户的身份读取，访问范围与各路由相同。

### `WS /ws/page`

打开着的页面告诉该账号的管理者（Gems、外部 Agent）用户在哪里，并显示它们用 `kt_point` 指出的地方。不含用户输入的内容。

- 送入：其中一项改变时 `{type: "here", place, layout, language, visible}`；
  `{type: "answer", ask, controls}` 或 `{type: "answer", ask, shown}`；用户每走一步
  `{type: "guide", guide, at, ended}`（`ended` 为空、`done` 或 `closed`）；链接 `/?open=PLACE&point=ID` 的指引用
  `{type: "take", guide}` 取得。
- 送出：`{type: "look", ask}` 询问画面上有哪些有名称的控件；`{type: "point", ask?, guide, steps, lesson}`，步骤为
  `{control, text, done, unless?}`。回应 `take` 时没有 `ask`；指引已不存在时没有步骤。
  `lesson` 是 KT 自己的演示的 id，文字由页面自己提供；不是演示时为空字符串。

### `WS /ws/logs`

服务器的日志行；生物[在自己的进程里](configuration.md#节点进程-nodejson)运行时，也包含调用者的节点进程，按时间排序。

送出：

- `{"type": "meta", "source", "path"}`：每个文件送一次；`source` 是 `server` 或 `creatures`。
- `{"type": "line", "source", "ts", "level", "module", "text"}`：流式。
- `{"type": "error", "text"}`。

先重播每个文件的最后 ~200 行，再开始流式新行。会跟随最近三个节点进程的文件，所以崩溃的那个最后写了什么也看得到。文件在写下第一行时才创建，在那之前只送 `meta`。有账号时，服务器的日志行只送给管理员。

### `WS /ws/daemon/logs`

后台服务器的日志，和 `kt serve logs --follow` 显示的相同：`{"line"}`。查询参数：`lines`（500，最多 5000）、`follow`
（true）、`level`（`INFO`）。有账号时只有管理员能用。

### `WS /ws/app/update`

用 `POST /api/app/update` 开始的更新的进度。

### `WS /ws/extensions/owner`

包界面背后模块的状态变化。

---

## Schema

Request / response 用到的 Pydantic 模型。

### `SessionStart`

| 字段 | 类型 | 必填 | 默认 |
|---|---|---|---|
| `config_path` | str | 是 | 路径或 `@package/...`。 |
| `llm` | str \| None | 否 | 设置里的模型。 |
| `pwd` | str \| None | 否 | 工作文件夹；不写时是服务器的 `workdir`。 |
| `name` | str \| None | 否 | |
| `on_node` | str \| None | 否 | 机器；不写时是服务器自己。 |
| `name_suggested` | bool | 否 | `false`。`name` 由客户端自动产生，不是用户输入的。 |
| `watched` | bool | 否 | `false`。有人看着这个会话，可以被询问。 |

### `CreatureAdd`

`config_path` 或 `config_yaml` 说明这是什么生物。

| 字段 | 类型 | 必填 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `config_path` | str \| None | 否 | |
| `config_yaml` | str \| None | 否 | 设置本身。 |
| `llm` | str | 否 | `""`。不用设置里的模型，改用 `provider/name`。 |
| `listen_channels` | list[str] | 否 | `[]` |
| `send_channels` | list[str] | 否 | `[]` |
| `watched` | bool | 否 | `false`。有人看着这个会话，可以被询问。 |

### `ChannelAdd`

| 字段 | 类型 | 必要 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `channel_type` | str | 否 | 兼容旧载荷保留，实际忽略（频道一律广播） |
| `description` | str | 否 | `""` |

### `ChannelSend`

| 字段 | 类型 | 必要 | 默认 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `sender` | str | 否 | `"human"` |
| `reply_to` | `str \| None` | 否 | `null` |
| `message_id` | str | 否 | `""` |

### `WireChannel`

| 字段 | 类型 | 必要 |
|---|---|---|
| `channel` | str | 是 |
| `direction` | `"listen" \| "send"` | 是 |

### `AgentChat`

| 字段 | 类型 | 必要 |
|---|---|---|
| `message` | str \| None | 否 |
| `content` | list[ContentPartPayload] \| None | 否 |

`message` 或 `content` 至少给一个。

### `MessageEdit`

| 字段 | 类型 | 必填 | 默认 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `turn_index` | int \| None | 否 | |
| `user_position` | int \| None | 否 | |
| `target` | object \| None | 否 | 已保存的消息，索引不够用时使用。 |
| `branch_view` | dict \| None | 否 | 每一轮所选的分支。 |
| `request_id` | str \| None | 否 | 同一个 id 只会运行一次。 |
| `on_busy` | `"reject" \| "clear"` | 否 | `"reject"` |

### `SlashCommand`

| 字段 | 类型 | 必要 | 默认 |
|---|---|---|---|
| `command` | str | 是 | |
| `args` | str | 否 | `""` |
| `language` | str | 否 | `"en"` |

内置命令以 `language` 的语言回答：`en`、`zh-TW`、`zh-CN`、`ja`、`de` 或 `ko`。其他值为英文。

### `ModelSwitch`

| 字段 | 类型 | 必要 |
|---|---|---|
| `model` | str | 是 |

### `FileWrite`

| 字段 | 类型 | 必要 |
|---|---|---|
| `path` | str | 是 |
| `content` | str | 是 |

### `FileRename`

| 字段 | 类型 | 必要 |
|---|---|---|
| `old_path` | str | 是 |
| `new_path` | str | 是 |

### `FileDelete`

| 字段 | 类型 | 必要 |
|---|---|---|
| `path` | str | 是 |

### `FileMkdir`

| 字段 | 类型 | 必要 |
|---|---|---|
| `path` | str | 是 |

### Content parts

`ContentPartPayload` 是 `TextPartPayload`、`ImagePartPayload`、`FilePartPayload` 其中一种，依 `type` 分辨。

 **`TextPartPayload`**

| 字段 | 类型 | 必要 |
|---|---|---|
| `type` | `"text"` | 是 |
| `text` | str | 是 |

 **`ImageUrlPayload`**

| 字段 | 类型 | 必要 | 默认 |
|---|---|---|---|
| `url` | str | 是 | |
| `detail` | `"auto" \| "low" \| "high"` | 否 | `"low"` |

 **`ContentMetaPayload`**

| 字段 | 类型 | 必要 |
|---|---|---|
| `source_type` | str \| None | 否 |
| `source_name` | str \| None | 否 |

 **`ImagePartPayload`**

| 字段 | 类型 | 必要 |
|---|---|---|
| `type` | `"image_url"` | 是 |
| `image_url` | ImageUrlPayload | 是 |
| `meta` | ContentMetaPayload \| None | 否 |

 **`FilePayload`**

| 字段 | 类型 | 必要 | 默认 |
|---|---|---|---|
| `path` | str \| None | 否 | |
| `name` | str \| None | 否 | |
| `content` | str \| None | 否 | |
| `mime` | str \| None | 否 | |
| `data_base64` | str \| None | 否 | |
| `encoding` | `"utf-8" \| "base64" \| None` | 否 | |
| `is_inline` | bool | 否 | `False` |

 **`FilePartPayload`**

| 字段 | 类型 | 必要 |
|---|---|---|
| `type` | `"file"` | 是 |
| `file` | FilePayload | 是 |

`mime` 是 `application/vnd.kt.pointing+json` 的文件，表示用户在画布上指着的地方。它的 `content` 是 JSON 对象
`{"pearl_id", "title", "kind", "version", "place": {"element", "text", "lines": [from, to], "box": [left, top, right, bottom], "of"}}`；
`place` 的字段都可以省略，`box` 是占宽和高的比例（0 到 1），以 `of` 指的东西（`page`、`canvas`、`img` 或 `video`）为准。

同一种 part 放在消息的最前面，就表示这条消息在回复对话里的哪一条：
`{"target": "message", "by": "creature"|"user", "turn", "text", "chosen", "name", "files", "tools", "after"}`。
`text` 是那条消息的开头（160 个字符就够），有 `chosen: true` 时则是被选中的那一段。
除了 `target` 和 `by` 都可以省略：`name` 是写那条消息的另一个人，`files` 和 `tools` 是没有文字的消息里有什么，
`after` 是它前面那条用户消息的开头。模型只会读到用这些写成的一行。

### `ScratchpadPatch`

| 字段 | 类型 | 必要 |
|---|---|---|
| `updates` | dict[str, str \| None] | 是 |

`null` 代表删掉该 key。

### `ApiKeyRequest`

| 字段 | 类型 | 必要 |
|---|---|---|
| `provider` | str | 是 |
| `key` | str | 是 |

### `ProfileRequest`

| 字段 | 类型 | 必要 | 默认 |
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

| 字段 | 类型 | 必要 | 默认 |
|---|---|---|---|
| `name` | str | 是 | |
| `backend_type` | str | 否 | `"openai"` |
| `base_url` | str | 否 | `""` |
| `api_key_env` | str 或 null | 否 | `null`：保留已保存的值，`backend_type` 改变时除外 |
| `provider_name` | str | 否 | `""` |
| `provider_native_tools` | list[str] | 否 | `[]` |

### `DefaultModelRequest`

| 字段 | 类型 | 必要 |
|---|---|---|
| `name` | str | 是 |

### `UIPrefsUpdateRequest`

| 字段 | 类型 | 必要 | 默认 |
|---|---|---|---|
| `values` | dict[str, Any] | 否 | `{}` |

### `InstallRequest`

| 字段 | 类型 | 必要 |
|---|---|---|
| `url` | str | 是 |
| `name` | str \| None | 否 |

### `UninstallRequest`

| 字段 | 类型 | 必要 |
|---|---|---|
| `name` | str | 是 |

### `MCPServerRequest`

| 字段 | 类型 | 必要 | 默认 |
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

事件会持久化到 `SessionStore`，并通过 WebSocket 流式传输。每个事件都带 `type`、`source` (来源代理/生物名称)、`ts` (Unix 秒)。

- `text`：流式文字 chunk。
  - `content: str`。
- `activity: assistant_message_edited`：`post_llm_call` 插件改写最终的助手消息时发出。
- `activity`：多种类型，以 `activity_type` 区分，例如 `session_info`、`tool_start`、`tool_done`、`tool_error`、`token_usage`、`subagent_start`、`subagent_done`、`trigger_fired`、`background_result`、`compact_start`、`compact_complete`、`processing_error`。
  - 其他字段视 `activity_type` 而定：`args`、`job_id`、`tools_used`、`result`、`output`、`turns`、`duration`、`task`、`trigger_id`、`event_type`、`channel`、`sender`、`content`、`prompt_tokens`、`completion_tokens`、`total_tokens`、`cached_tokens`、`reasoning_tokens`（仅在供应商报告时）、`round`、`summary`、`messages_compacted`、`notes_chars`（`summary` 结尾有多少字符是记忆的笔记）、`because`（`idle` 表示在生物闲置时压缩）、`session_id`、`model`、`agent_name`、`max_context`、`compact_threshold`、`error_type`、`error`、`messages_cleared`、`background`、`subagent`、`tool`、`interrupted`、`final_state`（`error`、`interrupted`、`cancelled` 或 `not_started`）、`waiting_for`、`waiting_for_tool`、`waiting_for_about`、`returns_at`、`refusal`。
  - 模型的服务拒绝时有 `refusal`：`kind`（`key`、`sign_in`、`credit`、`limit`、`model`、`region`、`context`、`content`、`picture`、`size`、`address`、`busy`、`away` 或 `refused`）、`service`、`provider`、`model`、`said`（服务的原话）、`page`（账号充值的页面）与 `own`（地址是用户自己填的）。空的字段不会出现。
- `processing_start`、`processing_end`。
- `user_input`：`content: str | list[dict]`。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`reply_to`、`quote`、`timestamp`。

## 会话存储

会话保存在 `~/.kohakuterrarium/sessions/`，扩展名为 `.kohakutr`（旧的 `.kt` 也支持）。数据表结构和恢复路径请参见 [会话持久化概念](../concepts/impl-notes/session-persistence.md)。

## 给整合者的补充

- HTTP 聊天会等到完整的回答。要流式传输时，请用聊天 WebSocket。
- 那个 socket 会先发送频道里已有的消息，它们带有 `"history": true`。
- `/ws/files/{agent_id}` 需要有工作文件夹的生物。
- 终端的大小改变时，请发送 `resize` 帧。

## 延伸阅读

- 概念：[会话持久化概念](../concepts/impl-notes/session-persistence.md)、[边界概念](../concepts/boundaries.md)。
- 指南：[编程方式使用指南](../guides/programmatic-usage.md)、[前端布局指南](../guides/frontend-layout.md)、[会话指南](../guides/sessions.md)。
- 参考：[命令行参考](cli.md)、[Python API 参考](python.md)、[配置参考](configuration.md)。
