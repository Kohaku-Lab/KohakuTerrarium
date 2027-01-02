---
title: HTTP API
summary: kt serve 的 REST 接口和 WebSocket 通道，以及请求和响应的结构。
tags:
  - reference
  - http
  - api
---

# HTTP 与 WebSocket API

这一页讲怎么从程序里用包内置的 FastAPI 服务器（`kt web`、`kt serve`、`python -m kohakuterrarium.api.main`）：对话、回答和聊天协议。全部路由的清单在[单独一页](http-routes.md)。Vue SPA 用的就是这套 API，任何想在进程外面控制 Agent 和生态瓶的客户端也都能用。

服务层的结构和对话记录怎么存，看[对话记录持久化](../concepts/impl-notes/session-persistence.md)。按任务上手，看[从 Python 使用](../guides/programmatic-usage.md)和[认识界面](../guides/interface.md)。

## 服务器配置

- 默认主机：不管怎么启动都是 `127.0.0.1`。`--host 0.0.0.0` 开放给所有网络接口，没设登录时启动会发出警告。
- 默认端口：`8001`（`kt web` 下如果被占用，会自动往后加）。
- 要改的话：`python -m kohakuterrarium.api.main --host 0.0.0.0 --port 8080 [--reload]`。
- `KT_SESSION_DIR` 改默认的记录目录。
- CORS 响应头允许所有来源、方法和请求头。服务器没有登录保护时，其他网站的网页发来的请求仍然会被拒绝，除非那个页面已经[放行](../guides/authentication.md#其他网站的网页)。
- 默认不要求登录：能连到服务器的人都能在它那台电脑上执行命令。见[登录与 Token](../guides/authentication.md)。
- schema 里的版本就是 KT 的版本。URL 没有 `/v1/` 前缀。
- FastAPI 自动生成的文档：`/docs`（Swagger UI）、`/redoc`（ReDoc）。

用 `create_app(static_dir=Path)` 并传入构建好的 SPA 目录时：

- `/assets/*`：带哈希的构建产物。
- `/{path}`：SPA 兜底，没匹配到的路径都返回 `index.html`。
- `/api/*` 和 WebSocket 路由优先。

## 响应约定

- 状态码：`200` 成功，`400` 输入有误，`404` 资源不存在，`409` 冲突，`500` 服务器出错。给对话开分支、创建生物或模块返回 `201`，关闭工作区返回 `204`。
- 带响应头 `X-KT-Unknown-Route: <version>` 的 `404`，是说这个版本的 KT 根本没有这条路由；不带这个头的 `404`，说的是你要的东西不存在。
- Studio 的路由在最近一次打开的工作区里干活（`POST /api/studio/workspace/open`），每个账号一个。请求头 `X-KT-Folder`（百分号编码的路径）只为这一个请求另指一个目录，这样几个窗口可以各用各的。
- 除非另有说明，请求和响应都是 JSON。
- 错误响应体是 `{"detail": "<message>"}`。Studio 层抛带类型的 `kohakuterrarium.errors` 异常，由 `api/app.py` 里唯一的适配器映射成状态码（`NotFoundError` → 404，`ConflictError` → 409，`InvalidRequestError`/`ValueError` → 400，其他 `KTError` → 500）。
- 该干活的那台机器没有回应时，响应体是 `{"code", "detail", "machine"}`，这时谁也不知道事情做没做：`machine_lost`（`502`，机器离线了），`machine_slow`（`504`，耗时太长，事情仍可能做完）。`machine_starting`（`503`）表示还什么都没做。启动时的 code 是 `start_cut_off` 和 `start_slow`，生物加入对话时是 `add_cut_off` 和 `add_slow`。`machine` 为 `_host` 时，指的是在这台电脑上运行生物的进程，KT 会自己把它重启。它一再退出、于是被停下的那段时间里，返回 `503` 和 `{"code": "node_stopped", "detail", "time"}`，`time` 是下次尝试的时间。
- 启动、继续、结束、导入对话都可能很慢。这些路由接受 `wait=false`：先返回 `202` 和一个 `operation` id，之后发同样的请求、加上 `operation=<id>` 查进度，完成后拿到结果。不带它时，请求会一直等。
- 设了管理员 Token 后，改设置、扩展包、机器或这份安装的路由要带 `X-Admin-Token` 请求头，见[登录与 Token](../guides/authentication.md)。

---

## 一次对话，一步步来

不需要任何客户端库。下面是一次完整对话用到的路由，其他路由见 [HTTP 路由](http-routes.md)。

```bash
KT=http://127.0.0.1:8001
post() { curl -s -X POST "$KT$1" -H 'Content-Type: application/json' -d "$2"; }

# What can be started: name, path and description of each creature
curl -s $KT/api/catalog/creatures-scan

# Start one in a folder; the answer has the session_id
post /api/sessions/active/creature \
  '{"config_path": "@kt-biome/creatures/general", "pwd": "/home/me/project"}'

# Ask, and wait for the answer: {"response": "..."}
post /api/sessions/$SESSION/creatures/general/chat '{"message": "What is in this folder?"}'

# Read what happened, tool calls included
curl -s "$KT/api/sessions/$SESSION/creatures/general/history?limit=50"

# Stop it; it stays saved
curl -s -X DELETE $KT/api/sessions/active/$SESSION

# Later: open conversations with their saved_name, and go on with one
curl -s $KT/api/sessions/open
post /api/sessions/$SAVED_NAME/resume '{}'
```

- 想边生成边看回答，或者要回答问题、允许或拒绝操作，就用[聊天 WebSocket](#ws-wssessionssession_idcreaturescreature_idchat)，不要用 `chat`。
- 设了登录时，把主机 Token 放在 `Authorization: Bearer <token>` 里发；账号有自己的 Token。见[登录与 Token](../guides/authentication.md)。

下面让第二只生物加入对话，再用一个频道把两只连起来：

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

## 运行中的对话

一个对话就是一个团队：一只生物，或者整个生态瓶，从配置或配方启动。`{creature_id}` 写生物的 id 或名字都行。

### 启动、列出和结束

| 方法 + 路径 | 用途 |
|---|---|
| `POST /api/sessions/active/creature` | 启动一只生物。请求体：[`SessionStart`](#sessionstart)。返回对话，带 `status: "running"`。负责启动的机器没回应时，code 是 `start_cut_off` 或 `start_slow`（见[响应约定](#响应约定)）：如果其实启动成功了，等机器回来或做完，它就会出现在列表里。 |
| `POST /api/sessions/active/terrarium` | 启动一个配方，请求体相同。 |
| `GET /api/sessions/active` | 所有运行中的对话：`[{"session_id", "name", "running", "creatures", "node_id", "machines", "last_known", "parts_away"}]`，其中 `creatures` 是数量，`machines` 是这个对话所在的全部机器。某台机器慢、没回应或离线，都不会让别人等：列出的是它最后一次运行的内容，`last_known` 里写着这台机器，离线的还写进 `parts_away`。响应头 `X-KT-Unanswered-Nodes` 列出没给回应的机器。 |
| `GET /api/sessions/active/{session_id}` | 单个对话，用它的 id 或其中某只生物的 id 查。 |
| `DELETE /api/sessions/active/{session_id}` | 停掉对话。记录还在，之后可以继续。 |
| `POST /api/sessions/active/{session_id}/end` | 结束对话：停掉它，并从打开的对话列表里拿掉。 |
| `POST /api/sessions/open/{conversation_id}/end` | 同上，用于可能没在运行的对话，不会为此先把它启动起来。 |
| `GET /api/sessions/active/{session_id}/creatures` | 这个对话里的生物，包括所有机器上的。机器离线的生物带 `away_since`（自 epoch 起的秒数，不知道时为 0）和 `held`：机器回来后要对它做什么（`stop`、`kill`、`pause` 或空）。没能在自己机器上接回对话的生物带 `return_failed`：`{error, again_at, path}`，`again_at` 是自 epoch 起的秒数，不会自动重试时为 `null`。关系图和 `GET /api/sessions` 的各行及 `parts` 里也有这个字段。 |
| `POST /api/sessions/active/{session_id}/creatures` | 加一只生物。请求体：[`CreatureAdd`](#creatureadd)。没回应时和启动一样，返回 `add_cut_off` 或 `add_slow`。 |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/rename` | 给生物改名：`{name}`。 |
| `POST /api/sessions/active/{session_id}/creatures/{creature_id}/look` | 给生物换个形象：`{look}`，填 KT 内置形象的 id，或 `GET /api/looks` 返回的某一个。没有这个形象时返回 400，并列出有哪些。 |
| `POST /api/sessions/active/{session_id}/recipes` | 把一个配方应用到运行中的对话：`{config_path}`。 |
| `GET /api/sessions/restore-state` | 服务器重启后接回了哪些，哪些没接上。`rows` 中带 `failed`（失败原因；`said` 是页面各语言的说法）的那些没回来，`title` 是对话的名字；在别的机器上的还带 `node_id`、生物的 `names` 和 `again_at`。 |
| `POST /api/sessions/restore-state/retry`、`POST /api/sessions/restore-state/dismiss` | 对其中某个对话再试一次，或不再列出它：`{path}`。 |

一个对话的结构是 `{"session_id", "name", "creatures", "channels", "created_at", "config_path", "pwd", "pwd_exists", "has_root", "home_node"}`。`home_node` 是运行它的机器，`_host` 表示服务器自己这台。

### 生物在哪里工作

[生物的工具](../guides/work-elsewhere.md)工作的地点。开了账号时，每个账号有自己的列表。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/places` | `{places, callers, image}`：保存过的地点、自己连过来的机器，以及新容器用的镜像。 |
| `POST /api/places`, `DELETE /api/places/{name}` | 保存地点：`{name, text, for_accounts?, made_here?}`；查询参数 `was` 是要改的那一条。从列表去掉；加 `clean=true` 会先清掉 KT 在那边留下的东西。 |
| `POST /api/places/check` | 地点有没有回应：发 `{text}`，得到 `{ok: true, about, ms}`，或带 `code` 的 `{ok: false, reason}`。这台电脑第一次连的服务器，`reason.key` 是它的指纹。 |
| `POST /api/places/know-host` | 接受那个指纹：发 `{text, key}`，回应和 `check` 一样。如果服务器这时显示的密钥不同，或和以前的不同，就会拒绝。 |
| `GET \| POST /api/places/containers` | 这台电脑的容器；用 `{image?}` 做一个新的，是一件后台工作。 |
| `POST /api/places/calls`, `GET /api/places/calls/{code}`, `DELETE /api/places/callers/{name}` | 给要自己连过来的机器粘贴的那一行（`{name?, address?}`，`address` 是那台机器连得到的 KT 网址）；它用过了没有；断开这样的机器。 |
| `GET /api/places/package-tools` | 某个配置（`config_path`）里，要打开 `package_tools_here` 才能在别处用的工具。 |
| `PUT /api/sessions/{session_id}/creatures/{creature_id}/place` | 让运行中的生物去某个地点工作：`{works_at, folder?, package_tools_here?}`；`works_at` 留空就回到这里。`POST …/place/again` 重新连接。 |

### 频道和转发

`{topology}` 代表 `/api/sessions/topology/{session_id}`，`{wiring}` 代表 `/api/sessions/wiring/{session_id}/creatures/{creature_id}`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {topology}/channels` | 对话里的频道。`attention` 是给它设的[消息什么时候读](configuration.md#频道消息什么时候读)，没设就是 `null`；其中的 `members` 以生物 id 为键。`attendance` 按时间先后列出谁加入、谁离开：`{creature_id, name, ts, joined}`。 |
| `POST {topology}/channels` | 新建一个。请求体：[`ChannelAdd`](#channeladd)。 |
| `GET \| PATCH \| DELETE {topology}/channels/{channel}` | 查看一个频道；改它的 `description`、`closed` 或 `attention`；删掉它。删频道或断开连接可能把对话拆成两个。 |
| `POST {topology}/channels/{channel}/rename` | 改名：`{name}`，团队的每台机器上都改，离线的回来后补改。名字已被别的频道或生物占用时返回 409 `name_taken`。 |
| `POST {topology}/channels/{channel}/send` | 发一条消息。请求体：[`ChannelSend`](#channelsend)。返回 `{"message_id", "status": "sent"}`。`held_for` 是离线、回来后会收到的机器，`not_delivered_to` 是没送到的机器。 |
| `POST {topology}/creatures/{creature_id}/wire` | 让生物收听某个频道或在上面发言。请求体：[`WireChannel`](#wirechannel)。 |
| `DELETE {topology}/creatures/{creature_id}/wire` | 撤掉上面的连接，请求体相同。频道上的其他生物照常；如果对话里没有别的东西留住这只生物，它会转到自己单独的对话里继续。 |
| `POST {topology}/connect` | 连接两只生物：`{sender, receiver, channel?}`。分属两个对话的生物连起来后两个对话合成一个，沿用接收方对话的名字；人取的名字优先于 KT 起的。如果团队里有机器暂时还收不到某个频道，本接口以及新接频道、合并对话的响应都会在 `not_heard_yet` 里给出该频道的名称；KT 会自动重试。 |
| `POST {topology}/disconnect` | 接收方不再听到发送方，请求体相同。如果频道上还有别人在收听，发送方仍留在频道上。 |
| `POST /api/sessions/topology/{a_session_id}/merge/{b_session_id}` | 把两个对话合成一个。查询参数：`channel`，要用的现有频道；再带上 `creature`（对话 b 里的一只）和 `direction`（`send` 或 `listen`）时，只把这只生物按这一个方向接到对话 a 的频道上。不带 `creature` 时，两个对话各取一只生物连起来。返回 `{"session_id", "merged"}`。 |
| `GET \| POST {wiring}/outputs` | 生物的[输出转发](../guides/terrariums.md#输出转发)；或者新建一条：`{to, with_content?, prompt?, prompt_format?, allow_self_trigger?}`。 |
| `DELETE {wiring}/outputs/{edge_id}` | 删掉一条转发。 |
| `GET {wiring}/sinks`、`DELETE {wiring}/sinks/{sink_id}` | 挂在生物上的其他输出。列表永远是空的。 |

### 和生物说话

下面几张表里，`{creature}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}`。[聊天 WebSocket](#ws-wssessionssession_idcreaturescreature_idchat) 是流式的，这些路由不是。

| 方法 + 路径 | 用途 |
|---|---|
| `POST {creature}/chat` | 发一条消息，等完整回答。请求体：[`AgentChat`](#agentchat)。返回 `{"response"}`。 |
| `POST /api/sessions/{session_id}/task` | 把一件任务交给用户平时对话的那只生物，等它和它的团队做完。按行返回 JSON：`news`、`ping`，最后是带 `answer` 和 `status` 的 `done`。生物所在机器离线时（`news`：`away`、`back`），回答会等机器回来。关掉连接就收回任务。 |
| `POST {creature}/input` | 把消息交过去，不等回答：`{content, event_id, branch_view?, answers?}`。`answers` 是在这条消息之前给出的 `ui_reply` 和 `widget_msg` 帧，先于消息生效。生物所在机器离线时，响应里有 `waiting`。 |
| `POST {creature}/input/answers` | 只提交对问题的回答，不带消息，机器离线时也可以：`{answers}`，帧格式同上。`waiting` 列出正在等机器的那些：`{event_id, action_id, values, machine, ...}`。 |
| `GET {creature}/input`、`GET /api/sessions/{session_id}/input` | 正在等机器的东西，单只生物的或整个对话的：`inputs` 是消息，`answers` 是对问题的回答。 |
| `DELETE {creature}/input/{event_id}` | 撤回一条。已经在发送路上时 `withdrawn` 为 false。 |
| `DELETE {creature}/input/answers/{event_id}` | 撤回对问题 `event_id` 的、还在等待的回答。 |
| `POST {creature}/command` | 运行一条 [slash 命令](builtins.md#用户命令)。请求体：[`SlashCommand`](#slashcommand)。 |
| `GET {creature}/command-inventory` | 这只生物有哪些命令和技能，说明也有其他语言版本（`description_i18n`）。 |
| `POST {creature}/interrupt` | 停掉当前这一轮，生物还在。带 `{"send_now": true}` 时，这一轮给用户的一条消息让路，并告诉模型哪些请求被打断了；把 `true` 换成某条排队中消息的 `event_id`，就只发那一条，其余继续排队。返回 `{"status": "interrupted"}`。 |
| `POST {creature}/start`、`POST {creature}/stop` | 启动或停止生物本身。 |

### 重新回答、修改、回退

#### `POST {creature}/regenerate`

用当前的模型和设置重新回答，开一个新分支。新回答从旧回答开始的地方接起：问题、中途并进这一轮的消息、这一轮更早的回答都保留。`turn_index` 或 `target` 指定更早的某一轮，它之后的轮次不进新分支。这一轮结束时才返回：`{"status": "completed", "turn_index", "branch_id", "parent_branch_path", "execution_error", "request_id"}`。

#### `POST {creature}/messages/{msg_idx}/edit`

改用户的一条消息并回答它，开一个新分支。请求体：[`MessageEdit`](#messageedit)。

- `on_busy: "reject"`（默认）：有一轮正在跑、正在压缩、有排队中的输入或后台任务时返回 409。`on_busy: "clear"`（网页界面用的就是它）会停掉正在跑的这一轮、正在进行的压缩和被替换掉的那些轮次的任务，然后抢在排队中的输入之前回答。更早轮次的任务照常跑。
- 这期间新来的输入放到之后的轮次里处理。
- 修改被拒绝时返回 409，带 `detail: {"code", "message"}`。
- 返回内容和 `regenerate` 一样，上面的规则同样适用。`capabilities` 写着 `history_edit: false` 的生物（例如外部 harness）这两个操作都做不了。`become_two: false` 表示它不能[分化成两只](../guides/become-two.md)。

#### `POST {creature}/messages/{msg_idx}/rewind`

把对话从某条消息处截断，不重新回答。返回 `{"status": "rewound"}`。

### 读取发生过的事

| 方法 + 路径 | 用途 |
|---|---|
| `GET {creature}/history` | 历史记录的一页。`{creature_id}` 可以写成 `ch:<channel>`。查询参数：`limit`、`before`、`after`、`stream`、`history_id`、`since_event_id`；`shared_paths=true` 时每条分支路径只发一次。记录文件写不进去期间 `saving` 为 false。一次要整份记录的请求会被拒绝。 |
| `GET {creature}/calls/{job_id}` | 一次调用的全部内容：`{name, args, output, error, cut}`。工具省略了内容时，`cut` 是 `{left_out, path, here}`；`here` 为真时，用 `?at=0` 分段读取完整输出的文件，每段是 `{text, next, size}`。`inside`（调用的 id）指的是这个 job 的子代理里的调用。保存的对话用 `/api/sessions/{session_name}/calls/{job_id}?agent=`。 |
| `GET {creature}/history/detail` | 页面上只显示了预览的某个值：`stream`、`ref`、`history_id`。 |
| `GET {creature}/events/{event_id}` | 单个事件的完整内容，例如某个工具的全部输出。 |
| `GET {creature}/branches` | 每一轮的分支：`{"turns": [{"turn_index", "branches", "latest_branch"}]}`。 |
| `GET {creature}/subagents/conversation` | 子代理的对话内容，运行中的或已保存的：`job_id`，或者 `name` 和 `run`。 |
| `POST {creature}/subagents/{name}/send` | 给运行中的子代理发话：`{content, job_id?}`。 |
| `GET {creature}/jobs` | 正在跑的任务。 |
| `POST {creature}/tasks/{job_id}/stop` | 停掉一个任务。 |
| `GET /api/sessions/{id}/left-running` | 命令结束后还在运行的程序，比如测试用的服务器：`id`、`node`、`command`、`creature`、`since`，生物是否还在（`here`）、对话是否开着（`open`）。对话已关闭的会出现在每一份列表里，之前的 KT 留下的也一样。 |
| `POST /api/sessions/{id}/left-running/{left_id}/end?node=` | 停掉其中一个。 |
| `POST {creature}/promote/{job_id}` | 让正在跑的调用转到后台继续。 |
| `POST {creature}/shell-lines` | 在生物的目录里、它所在的机器上执行用户敲的一行 shell 命令：`{id, line}`，`id` 由你自己起，同一个 `id` 再发一次什么也不会执行。返回 `machine` 和 `folder`。受限账号不能用，下面两条也一样。 |
| `GET {creature}/shell-lines/{id}?after=` | 从第 `after` 个字符起的输出：`{start, text, cursor, running}`，结束时还有 `code`、`stopped` 或 `error`。会等几秒看有没有新内容。十分钟没人来问的命令会被结束。 |
| `DELETE {creature}/shell-lines/{id}` | 结束它以及它启动的东西。 |

### 运行中生物的设置

| 方法 + 路径 | 用途 |
|---|---|
| `POST {creature}/model` | 换模型：`{model}`。 |
| `GET \| PUT {creature}/pictures` | [画图用的模型](#get-apisettingspictures)：`{model, last_pictures}`；`null` 表示跟随配置或设置，没写的字段不变。返回 `{has}`；带这个工具的生物还有 `model`、`name`、`works`、`whose`（`here`、`creature`、`settings`、`nobody`）、`last_pictures`、`last_whose` 和 `references`。 |
| `GET \| PUT {creature}/working-dir` | 工作目录：`{path, with_unused}`。`with_unused` 让旁边在同一个目录、还没开始干活的生物也跟着换。 |
| `GET {creature}/plugins`、`POST {creature}/plugins/{plugin_name}/toggle` | 查看插件，开关其中一个：`{enabled}`。[模块](#运行中生物的模块)把插件和工具合在一起管。 |
| `GET \| PUT {creature}/native-tool-options` | 由供应商那边运行的工具的选项：`{tool, values}`。 |
| `GET {creature}/triggers` | 正在生效的触发器：`trigger_id`、`trigger_type`、`running`、`created_at`、`prompt`、`next_at`（秒）和 `time`：触发时间，写法和配置里一样，不看时间的触发器为 `null`。 |
| `POST {creature}/triggers` | [定时提醒](../guides/creatures.md#定时提醒)：`{prompt, every_minutes \| hourly_at \| daily_at, days}` · `{prompt, what, which, between, days}`。返回 `{id, when, at, prompt}`。 |
| `PUT \| DELETE {creature}/triggers/{trigger_id}` | 给它的某个时间换时间或内容（请求体同上），或者取消它。 |
| `GET {creature}/system-prompt` | 模型实际拿到的系统提示词：`{"text"}`。 |
| `GET {creature}/env` | 它所在机器的 `{"pwd", "env"}`，看起来像凭据的值会去掉。受限账号不能用。 |
| `GET \| PATCH {creature}/scratchpad` | [记忆](#get--put-apisessionssession_idcreaturescreature_idmemory)，以 `{key: value}` 呈现；`null` 删掉一个键。 |

---

## 首次设置

在界面上添加供应商。没开账号时，打开服务器的人就能设置；开了账号时需要管理员角色或管理员 Token。`lang` 取 `en`、`zh-TW`、`zh-CN`、`ja`、`ko` 或 `de`。

| 路由 | 作用 |
|---|---|
| `GET /api/setup` | 设置界面要显示的内容；模型已经能回答、首次设置还有问题没问完时 `fresh` 为真，开始页还要问“你想怎么开始？”时 `beginning` 为真，`logins` 列出 KT 在读取的其他应用的登录，`practice` 是练习文件夹，`lessons_over` 表示用户已经上完了课。无权做设置的调用方只拿到 `{audience: "guest", reason, needed, texts}`，`reason` 是 `not_ready`、`admin_first`、`admin_token` 或 `sign_in`，不包含主机的任何信息。不登录也能访问。 |
| `POST /api/setup/detect` | 在主机上找登录、密钥和模型服务器，返回同样的内容。 |
| `POST /api/setup/connect` | 检查一个选项，模型答上来之后才保存。请求体：`{kind, provider?, key?, base_url?, model?, api?, same_computer?, signed_in?, way?}`。指名另一个应用的登录，就等于允许 KT 读它。按行流式返回 JSON：`attempt`、`ping`、`notice`、`check`、`sign_in`、`note`，最后是 `models`、`problem` 或 `done`。`problem` 的每个动作和 `models` 都用 `set` 带着下一次请求的字段：`signed_in` 沿用已有的登录，`way` 是 `browser`、`code` 或 `paste`。`problem` 的 `said` 是服务的回复。`done` 的 `model` 是答上来的模型；原本就有能用的默认模型或起始生物时，两者都保持原样，`stays` 为 true；`creature` 是新的起始生物。关掉连接后会继续；新的尝试会取代它。请求体里的 `after` 是上一次的 `attempt`，沿用它的密钥。 |
| `GET /api/setup/connect`、`DELETE /api/setup/connect` | 从头读取现有尝试的同样内容；没有时返回 404。`DELETE` 停掉它，或收起它的结果；带 `?attempt=` 时只处理那一个。`GET /api/setup` 的 `attempt` 是 `{id, request}`（不含密钥）或 null。 |
| `POST /api/setup/code` | 提交登录页上显示的验证码，或它最后停在的网址：`{attempt, code}`。 |
| `POST /api/setup/approvals` | 生物改东西之前要不要先问：`{choice}` 是 `ask`、`free`，或 `later`（保持原样）。`free` 对正在运行的生物也生效。 |
| `POST /api/setup/start` | 准备第一只生物：`{choice}` 是 `ready` 或 `own`；不带就用设置时连接出来的那只。返回 `{creature, folder, message, waits}`；`waits` 是还在为它安装的扩展包，没有时是空串。 |
| `GET /api/setup/installs`、`POST`、`DELETE /api/setup/installs/{name}` | KT 替用户安装、还没连接好的东西，`GET /api/setup` 里也有：`{installs}`，每项是 `{id, name, package, state, stage, done, total, hidden, signing_in, signs_in_here, command, text, fault, problem}`。`state` 是 `installing`、`waiting`、`failed`、`sign_in` 或 `ready`；`name` 是 `/api/programs` 里的程序或 `kt-biome`。`POST` 安装或继续，`DELETE` 停止。不需要开着页面，重启后会继续。旁边的 `starter` 是 `kt-biome` 目前的推荐内容。 |
| `POST /api/setup/quiet` | 从开始页拿掉一行：`{about}` 是 `begin`（你想怎么开始）或某个安装的 `id`。 |
| `GET /api/setup/offers` | `{offers}`：KT 推荐、这里还没装、这台主机用得上、这个用户也没关掉的扩展包，每项是 `{package, program, kind, state, title, detail, button, ...}`。`kind` 是 `starter` 或 `program`，后者的 `program` 是它在 `/api/programs` 里的 id；`state` 是 `missing`，KT 自带的扩展包则是 `ready`。 |
| `POST /api/setup/offers/{package}` | 安装其中一个：`{offer, problem}`，两者有一个是 null。 |
| `DELETE /api/setup/offers/{package}` | 以后别再向这个用户提它。 |
| `GET /api/setup/tutorial` | 练习对话和当前这一课：`{available, session_id, creature_id, demo, lesson, after, texts}`。 |
| `POST /api/setup/tutorial` | 走教程的一步：`{action, demo?, lesson?}`。`start` 开一个练习对话，`act` 执行这一课的操作，`done` 把 `lesson` 记为完成，`next` 进下一课，`leave` 结束教程（它的对话在下一个对话启动时结束，那次启动的响应里用 `put_away` 给出，重启后也不会回来；它仍留在历史里），`remove` 删掉练习文件夹。返回同样的内容；`act` 之后 `todo` 是 `{session_id, send, open, card}`：要发给生物的消息，或者要展示的东西，其中 `card` 是 `{title, lines}`。 |
| `POST /api/setup/answered` | 第一个问题已经得到回答。 |
| `POST /api/setup/dismiss`、`POST /api/setup/reopen` | 停止或重新开始提供设置。 |
| `GET /api/programs` | 能当生物用的 Claude Code、Codex 和 Antigravity，每项是 `{id, name, detail, about, usable, asks_sign_in, installs, package, page, command, terms, button}`：机器上有没有装、登录了没有。查询参数：`lang`、`node`（一台已连接的机器）。 |
| `POST /api/programs/{program}/prepare` | 缺扩展包时安装，检查程序，返回启动这类生物需要的 `{creature, models: [{id, name}], model}`；用户得先做的事以 `{problem}` 返回，和设置时一样。`program` 是 `claude-code`、`codex` 或 `agy`。不会向任何模型发问。查询参数：`lang`、`node`。 |
| `GET`、`POST`、`DELETE /api/programs/{program}/kept`、`POST .../kept/stop` | 手机上的 KT 应用里，针对 `claude-code` 和 `agy`：查程序准备到哪一步；安装、更新到最新版或继续其中任一步；删除；中断下载。都返回 `{kept: {version, newer, size, stage, done, total, begun, fault, expects: {download, size}}, signing_in}`。`stage` 是 `asking`、`fetching`、`unpacking`、`trying`、`waiting`（等网络，原因在 `fault`）或空串。`GET /api/programs` 的每一行带同样的 `kept`，在电脑上是 `null`，这时这些路由返回 404。 |
| `DELETE /api/programs/{program}/sign-in` | 同样是手机上：结束在终端里等登录的那个程序，见 [`WS /ws/programs/{program}/sign-in`](#ws-wsprogramsprogramsign-in)。返回内容相同。 |
| `POST /api/setup/withdraw` | 不再使用另一个应用的登录：`{source}`。 |
| `GET /api/lessons` | 用户看过页面上哪些小课程：`{new, way, seen}`。`new`：KT 第一次问时他们还没有任何保存的对话。`way`：`creature`、`gem` 或空，即他们想先要什么。`seen`：课程 id。 |
| `POST /api/lessons/way` | 用户想先要什么：`{way}`。 |
| `POST /api/lessons/{lesson}` | 开始一节课并记为已看：`{by_itself}`。返回 `{begins}`，如果它想自己弹出但已经看过，则为 false。 |

## 哪些东西对外开放

**设置 → 安全检查** 里的那份清单；开了账号时需要管理员角色或管理员 Token。清单里查出什么都不会让任何操作被拒绝。

| 路由 | |
|---|---|
| `GET /api/audit` | `{findings, silent, coming}`。每条是 `{id, level, values, items, fix, title, meaning, node}`：`level` 为 `others`（别人能用到）或 `owner`；`items` 指出问题在哪里，随 KohakuTerrarium 附带且没改过的扩展包标为 `brought`；`node` 是某台已连接的机器，主机本身为空。`silent` 列出没回应的机器，`coming` 列出回应还在路上的机器：过会儿再问。 |
| `POST /api/audit/ask` | 让 `{node?}` 上的新对话在生物改东西之前先问。 |
| `POST /api/audit/forget` | 让某个对话对它一直允许的某个工具重新发问：`{node?, creature, tool}`。 |
| `PUT /api/auth/admin/registration` | 谁可以注册账号，保存在 `config.toml` 里；需要管理员角色：`{mode}` 为 `open`、`invite_only` 或 `admin_only`。 |

## 对话记录

### `GET /api/sessions`

列出保存下来的对话。

查询参数：

| 参数 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `limit` | int | `20` | 最多返回几个。 |
| `offset` | int | `0` | 跳过前 N 个。 |
| `search` | str | （无） | 标题、摘要、路径、生物和说过的话里的词。 |
| `read` | bool | `false` | 配合 `search`：花大约一秒，读一读还没有任何搜索读过的对话里说过的话。 |
| `after`、`before` | str | （无） | ISO 时间：最后活动时间从 `after` 起、早于 `before`。 |
| `creature` | str | （无） | 只要里面有这个名字的生物的对话。 |
| `gems` | bool | `true` | `false` 时不列 Gems 自己住的对话。 |
| `refresh` | bool | `false` | 列出前先让索引和磁盘对上（增量，按指纹比差异）。同时到来的刷新合并处理：一批请求最多扫描两次，每次刷新都能反映它到达之前的改动。 |
| `hidden` | bool | `true` | `false` 时不列用户隐藏、且既没在运行也没在提问的对话。 |
| `studio` | bool | `false` | `true` 时连 Studio 养生物用的对话也列出来。 |
| `pinned_first` | bool | `false` | 置顶的对话排在前面，彼此按请求的顺序。 |
| `project` | str | （无） | 只要这个项目 id 下的对话（见[项目](#项目)）；`none` = 没有工作目录的对话。 |

响应：

```json
{
  "sessions": [
    {
      "name": "...", "filename": "...", "config_type": "agent|terrarium",
      "config_path": "...", "agents": ["..."], "terrarium_name": "...",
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

副作用：第一次请求时，或过了 30 秒后，会重建索引。

每一行还有 `"project": {"id", "name", "above"}`（这个对话所属的项目，见[项目](#项目)）或 `null`；[Gems](../guides/gems.md) 住着的对话还有 `"kept_by": {"kind": "gem", "id"}`，否则是 `null`。Studio 正在里面养生物或团队的对话有 `"studio": {"creature", "folder", "part", "now", "team"}`：`part` 是 `trial`、`keeper` 或 `compared`，`now` 表示 Studio 正在用它继续，`team` 表示 `creature` 是一个团队的名字；其他行这个字段是 `null`。开启多用户认证时，列表只读当前用户自己的记录目录。

带 `search` 的响应里有 `unread`：还有多少个对话的内容没读过；带 `read=true` 再问，直到它变成 0。靠说过的话找到的行带 `said`：`{"text", "agent", "turn"}`，指出那句话的位置，否则为 `null`。

响应里的 `hidden` 是符合条件但没列出来的对话数：没带 `studio=true` 时是 Studio 的那些，`hidden=false` 时还包括用户隐藏的。项目、`stats` 和 `choices` 从不把 Studio 的对话算进去。

### `GET`、`PUT /api/sessions/marks`

当前用户置顶和隐藏的对话，用对话名表示：`{"pinned": [str, ...], "hidden": [str, ...]}`。两个方法都返回它。

- `PUT` 的请求体：`{"names": [str, ...], "pinned": bool, "hidden": bool}`。只改传了的标记。分在几台机器上的对话，要给出所有部分的名字。

### `GET /api/sessions/choices`

列表可以按哪些条件筛：`{"oldest": "<ISO time>" or null, "creatures": [{"name", "count"}]}`，出现对话最多的生物排在前面。

### `POST /api/sessions/import`

导入别人给你的对话记录。请求体就是文件本身：记录文件，或者 `GET .../file?whole=true` 生成的 zip 包。查询参数：`name`，文件原来的名字。

- 响应：`{"name"}`，新对话的名字。
- 状态码：`200`、`400`（这个文件不是对话记录）。

### `GET /api/sessions/{session_name}/file`

把对话作为一个文件取走，运行中也可以；损坏的文件原样给出。带 `whole=true` 时用标题命名，图片和其他文件一起打进 zip。

### `POST /api/sessions/{session_name}/fork`

把一个对话复制到某处为止，生成一个新对话。

- 请求体：`at_turn` 配合 `agent`（默认主生物）和 `branch`（这一轮有多个版本时选哪个），或者 `at_event_id`；可选 `name` 和 `mutate`（`{"kind", "args"}`）。
- 响应：`{"session_id", "fork_point", "path", "name", "on_node", "missing", "machines_missing"}`；新对话用 `name` 在 `on_node` 这台机器上打开（空表示本机）。
- 分在几台机器上的团队整体复制：各部分留在各自的机器上，都截到同一时刻。`at_event_id` 按你请求的那个对话来数，响应说的也是它的副本。
- 新对话里是那一处当时的团队：之后才加入的不在，之后离开的还在；频道、转发、名字和创建者也都是当时的。
- `missing` 是当时在团队里、或可能在，却没进新对话的生物，因为原对话出自较旧版本的 KT，记的信息不够。`machines_missing` 是团队文件已经不存在的机器。新对话里也会写明这一点。
- 状态码：`201`、`400`（没有这个位置）、`404`、`409`（有任务跨过了那个位置，或另一台机器最后写的内容还没传到这里）。

### `GET /api/sessions/open`

对话栏用的数据：正在运行的实例，加上仍标记为打开的已保存对话。返回 JSON 数组，每行有 `id`、`conversation_id`、`runtime_id`、`saved_name`、`config_name`、`type`、`status`、`is_live`、`pwd`、`node_id`、`creatures`、`last_active` 和 `project`（`{"id", "name", "above"}` 或 `null`，规则和 `GET /api/sessions` 一样），以及同样含义的 `kept_by`。`also_in` 是团队里在其他机器上干活的生物所属的其他项目 id：这样的项目不会把这个对话再数一次、再列一次。列表用 `title`、`summary`、`preview`（最先说的话）里第一个有内容的给对话命名，和 `GET /api/sessions` 一样，都没有就用 `config_name`；运行中的对话没有标题时，另外两者可能只有一个。运行中的行还有 `turn`（`state`、`started_at`、`ended_at`、`creature`，以及 `job`，即正在运行的工具或子代理名，没有时为 `null`；状态不明时整个字段为 `null`）、`waiting`（正在等用户回答的生物名字）和 `asks`（每只生物的问题：`creature`、`id`、`tool` 和 `subagent`（不是工具确认时为空），以及 `text`，即这次调用或这个问题的第一行，最多 200 个字符；调用涉及文件、生物或频道时，`args`（每项 `{name, value}`）写出名称）。这里给的是该生物最早的那个未回答问题，`count` 是它一共有几个。生物所在机器离线时，问题里用 `away_at` 写出那台机器；回答会留在这里，等机器回来再送过去。`parts_away` 列出运行中团队里离线的那部分所在的机器，`turn` 只反映其余部分。`last_known` 列出这个对话里连着但现在没有回话的机器，所以它们那部分按上次的样子显示。Studio 保管的行（`kept_by.kind` 为 `studio`）有 `called`，是在那里说话的生物要显示的名字：`{"keeper": "tea-friend"}`。对比中的行还有 `generation`，是说话的那只生物的代次：`{"id", "at", "by", "why", "now"}`。

带 `?since=<mark>` 时返回 `{"mark", "whole", "rows", "gone"}`：比起给出这个 `mark` 的那次响应有变化的行，以及每个消失行的 `id`。`mark` 为空或不认识时给完整列表（`whole` 为真）。`?told=true` 给刚从 `/ws/changes` 得知有变化的一方用：列表允许和那条通知一样旧。

### `GET /api/sidebar`

网页侧边栏要显示的内容，一次给全：`{"open", "projects", "recent"}`，分别等于 `GET /api/sessions/open?since=`、`GET /api/projects` 和 `GET /api/sessions?gems=false` 最新的 `?recent=`（12）行。读不到时 `projects` 为 `null`。

### `DELETE /api/sessions/{session_name}`

删除一个对话记录。接受不带扩展名的名字或完整文件名。对话连同图片、视频和其他文件会先移到“最近删除”，在设定的天数内可以用 `aside` 里的 id [恢复](#get-apisessionsdeleted)。天数是 0 时马上删掉，`aside` 为空；其他文件只有带 `?artifacts=true` 才一起删，另一个保存的对话可能还要显示时会保留。永久删除时，运行过它的每台机器上的副本也会删掉，副本的文件按同样规则处理：马上删，或者等机器回来再删。正在回到自己机器上的对话一样能删：先让它回来的过程结束。并进它的对话跟着一起删，`joined` 里是它们的名字。

响应：`{"status": "deleted", "name", "files", "artifacts", "node", "node_waits", "joined", "aside", "frees"}`。`frees` 是磁盘剩余不到 1 GB 时，永久删除能腾出的字节数，其他时候是 0。`?for_good=true` 不管设了几天都马上删掉。`artifacts` 是 `none`（本来就没有）、`kept` 或 `deleted`；`node` 是有副本的机器名，逗号分隔（没有副本时为空）。`node_waits` 为真时，它列出的是还没删掉自己那份的机器。

### `POST /api/sessions/delete`

一次删除多个对话：`{"names": [...], "artifacts": false}`。每个都按 `DELETE /api/sessions/{session_name}?team=true` 删除；某一个删不掉不影响其他的。几个对话共同显示的图片，不会为了也要被删的对话而保留。

响应：`{"deleted": [names], "joined": [names], "failed": [{"name", "error"}], "artifacts", "desks_left", "node", "node_waits", "aside", "frees"}`，`aside` 是 id 的列表。请求体也可以带 `for_good`。`POST /api/sessions/deletion` 带 `{"names": [...]}` 回答删除前要确认的内容：把 `GET /api/sessions/{session_name}/deletion` 给出的东西加起来，其中 `files` 和 `bytes` 只算真正会删掉的，`shown_elsewhere` 表示还有别的文件，会留下。

### `GET /api/sessions/{session_name}/deletion`

删除某个对话会牵涉什么，供删除前确认：`files` 和 `bytes`（它的图片、视频和其他文件）、`shown_elsewhere`（另一个保存的对话可能要显示它们，所以会保留）、`pearls`、`joined`（并进它、会一起删掉的对话标题）、`node`（有副本的机器）、`node_away`（为真时 `node` 只列离线的机器）、`days`（之后几天内可以恢复）和 `frees`（同 `DELETE` 的响应）。

### `GET /api/sessions/deleted`

还能恢复的已删除对话，最近删的在前：`{"items", "total", "bytes", "days"}`。`?limit=`（100，最多 10000）和 `?offset=` 选页，`total` 和 `bytes` 计算全部。每项有 `id`、`name`、`title`、`joined`（并入它、随它一起保存在这里的对话数）、`bytes`、`deleted_at` 和 `until`（1970 年起的秒数）。`days` 是删掉的对话保留几天。

### `POST /api/sessions/deleted/restore`

恢复 `{"ids": [...]}` 里的各项：`{"restored": [{"id", "name", "was", "title"}], "failed": [{"id", "title", "error"}]}`。`name` 是对话现在的名字；原来的名字（`was`）已有别的对话在用时会不同，旧链接这时打开的是那一个。一项都不在时返回 `404`。

### `POST /api/sessions/deleted/delete`

永久删除 `{"ids": [...]}` 里的各项，`{"ids": null}` 是全部。返回新的列表；正在使用、因此留着的标题在 `failed` 里。

### `PUT /api/sessions/deleted/days`

`{"days": n}`，0 到 3650：删掉的对话保留几天，已经在里面的也照算。0 表示马上删掉。只有管理员能改；返回新的列表。

### `GET /api/sessions/left-files`

对话留在磁盘上、但没有任何保存的对话认领的文件：`{"items", "files", "bytes"}`，按大小从大到小。每项有 `id`、`kind`、`name`、`title`（对话的名字，没有就用摘要或最先说的话；已删除的对话为空）、`creature`、`files`、`bytes`、`last_changed`、`maybe_shown` 和 `samples`（最多四张图，格式 `{"session", "artifact"}`）。`kind` 是 `deleted_session`，或者 `before_upgrade`：对话已经在新文件里继续、原来的文件没了，剩下的旧副本。`maybe_shown` 为真时，另一个保存的对话可能还在显示其中一些。

### `POST /api/sessions/left-files/delete`

删掉 `{"ids": [...]}` 里各项的文件。返回新的列表，没删掉的 id 在 `kept` 里。

### `GET /api/sessions/old-files`

已经在旁边的新文件里继续的对话留下的旧记录文件（`s.kohakutr` 旁边有 `s.kohakutr-v4`）：`{"items", "bytes"}`，从大到小。每项有 `id`、`name`、`title` 和 `creature`（含义同上）、`bytes` 和 `last_active`（指这个对话）。KT 2.x 要靠旧文件才能打开对话，新文件损坏时 KT 也用旧文件修复它。旧文件后来又被写过的对话不会列出来。

### `POST /api/sessions/old-files/delete`

删掉 `{"ids": [...]}` 里各项的旧文件，对话本身保留。删之前先把每个新文件完整读一遍。返回新列表和 `kept`：`{"id", "name", "reason"}`，`reason` 是 `in_use`、`changed`（旧版 KT 写过旧文件）或 `damaged`（新文件坏了）。

### `GET /api/sessions/bud-copies`

服务器所在电脑上，[芽体](../guides/become-two.md)工作用的 Git 项目副本：`{"items", "count", "bytes"}`，从大到小。`count` 和 `bytes` 是全部副本的，`items` 只列没有被打开着的对话使用的。每项有 `id`、`path`、`name`、`project`、`branch`、`bytes`、`made`（1970 年以来的秒数）、`session`（有保存的对话在用）和 `title`（列表里怎么称呼那个对话）。

### `POST /api/sessions/bud-copies/delete`

删掉 `{"ids": [...]}` 里的副本和它们的分支。返回新列表，`kept` 是留下来的 id：里面有改动还没合并，或者有程序在用。

### `GET /api/app/old-copies`

这台电脑上 KT 自己用不着了、可以删的东西：`{"items", "bytes"}`。每项有 `id`、`kind`、`version`、`path` 和 `bytes`。`kind` 是 `kept`（更新后留下来供回退的 KT）、`release`（apt 或 dnf 装它之前的 KT）或 `libraries`（扩展包用的、给另一个 Python 装的库；`version` 是那个 Python 的版本）。仅限管理员。

### `POST /api/app/old-copies/delete`

删掉 `{"ids": [...]}` 里的各项。返回新列表，还有程序在用的项 id 在 `kept` 里。

### `POST /api/sessions/{session_name}/resume`

继续一个保存的对话，团队里所在机器已连接的成员一起继续。

- 请求体：`on_node` 是你选的机器。不带时，团队成员在各自的机器上继续，其他对话在主机上继续。
- 响应：`{"instance_id", "type": "agent"|"terrarium", "session_name"}`。`absent` 列出团队中机器离线的生物，格式同对话里的生物行，带 `away_since`；机器回来后它们会加入。
- 状态码：`200`、`400`（前缀有歧义）、`404`、`500`。

### `GET /api/sessions/{session_name}/history`

对话的元数据和可查看的目标。

- 响应：`{"session_name", "meta", "summary", "preview", "targets"}`，`targets` 里有 Agent 名、`"root"` 和 `"ch:<channel>"`。`summary` 是对话的摘要，`preview` 是既没名字也没摘要的对话里最先说的那句话。

### `GET /api/sessions/{session_name}/history/{target}`

只读的已保存记录。`target` 要做 URL 编码，可以是 `"root"`、生物名或 `"ch:<channel_name>"`。

- 查询参数：`shared_paths=true` 时每条分支路径只发一次，放在 `history_page.branch_paths` 里（见对话指南）。
- 响应：`{"session_name", "target", "meta", "messages", "events"}`。

### `GET /api/sessions/{session_name}/search`

在保存的对话里做 FTS5 / semantic / hybrid 搜索。

查询参数：

| 参数 | 类型 | 默认值 | 说明 |
|---|---|---|---|
| `q` | str | 必填 | 查询内容。 |
| `mode` | `auto\|fts\|semantic\|hybrid` | `auto` | 搜索方式。 |
| `k` | int | `10` | 最多返回几条。 |
| `agent` | str | （无） | 按 Agent 过滤。 |
| `type` | str，可重复 | （无） | 只要这些类型的事件：`user`、`text`、`tool_call`、`tool_result`、`trigger`、`channel`、`subagent`。其他值返回 `400`。 |
| `tool` | str | （无） | 只要这个工具的调用和结果。 |

响应：`{"session_name", "query", "mode", "k", "count", "results", "warning"?}`。`warning` 说明这次为什么只按关键词搜。每条结果是 `{content, round, block, agent, block_type, score, ts, tool_name, channel}`。

副作用：还没建索引的事件会被建上索引（重复执行没有影响）；Agent 在运行时用它现成的 embedder，否则按配置加载。

### `WS /ws/sessions/{session_name}/search/build`

给一个对话建搜索索引，并发送进度。查询参数：`embedder`、`model`、`dimensions`、`force`。一个对话同时只能建一次。每帧是 `{"phase", "percent", "blocks_indexed", "blocks_total", "agent", "job_id"}`，最后一帧是 `{"status": "ok"|"failed"|"cancelled", "error", "stats", "job_id"}`。socket 断开后构建照常进行。

### `GET /api/jobs/{job_id}`

耗时操作（例如建索引）的状态：`{"job_id", "operation", "state", "version", "progress", "started_at", "finished_at", "error", "result"}`。`state` 是 `running`、`done`、`failed` 或 `cancelled`；`done` 时才有 `result`。带 `wait`（秒，最多 20）时，等任务比版本 `seen` 更新了才返回。结束的任务还能读十分钟；不认识的 id 返回 `404`。

### `DELETE /api/jobs/{job_id}`

停掉正在跑的任务，返回它最后的状态。

### `GET /api/sessions/{session_name}/artifacts/{filepath}`

返回存在对话旁边 `<session>.artifacts/` 目录里的二进制文件。带 `small=true` 时，静态图片会转正，并给成每边不超过 720 px 的 WebP（在手机上运行的 KT 给 JPEG 或 PNG）；本来就小或没法缩小的原样给。

- `filepath` 相对于那个 artifacts 根目录（例如 `generated_images/cat.png`）。
- 绝对路径和目录穿越（`..`）返回 `400`。
- 对话的 artifacts 或文件不存在时返回 `404`。
- MIME 类型按文件名推断；`Range` 的行为和 `GET /api/files/raw` 一样。
- 对话在别的机器上、artifact 还没拷过来时，直接从那台机器读。

`image_gen` 之类工具存下来的生成图片，就是通过这个 HTTP 接口读的。

### 运行中生物的模块

模块是运行中生物身上可以在运行时配置的部分：插件、供应商原生工具（`native_tool`）或普通工具（`tool`）。`{creature_id}` 可以是生物 id、显示名，或它在对话继续之前用过的 id。

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/modules`

返回 `{"modules": [...]}`。所有注册的工具都列出，没有运行时选项的也在内。每项长这样：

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

- `tool` 和 `native_tool` 项有 `origin`。`kind` 是 `builtin`、`package`、`custom`、`plugin`、`mcp`、`runtime` 之一；`label` 是显示用的写法（`builtin`、`package:kt-biome`、`plugin:ui.apps` 等）。
- 插件、工具和原生工具的 `enabled` 都是布尔值。
- 插件项还带 `priority` 和 `configured_enabled`。

#### `POST /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/toggle`

开关一个模块：`{"enabled": true}` 或 `{"enabled": false}` 表示要变成的状态；不带请求体就取反。插件返回 `{"name", "enabled"}`。对 `tool` / `native_tool`，是在这只生物上关掉或打开这个工具（模型看不到、调用会被拒绝、随对话保存），返回 `{"name": "lab_query", "enabled": false, "warning": ""}`；关掉框架工具（`info`、`skill`、`send_channel`、`group_send`）时 `warning` 非空。没有这个类型和名字的模块时返回 404（供应商原生工具必须用 `native_tool`）。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/modules/{module_type}/{name}/options`

读取 `{"type", "name", "schema", "options"}`，或者应用 `{"values": {...}}`。没有运行时选项的工具 `schema` 为空。

#### `GET` / `PUT /api/sessions/{session_id}/creatures/{creature_id}/memory`

生物记忆里的笔记，新的在前：`{"notes": [{"name", "text", "where", "by", "at", "change_id", "secret", "after_web", "earlier"}]}`。`by` 是 `creature`、`user`，旧对话留下的笔记是 `earlier`；团队笔记和保留笔记还可能是 `creature:<name>`，保留笔记的文件被手动改过则是 `outside`；`secret` 是 `masked`（里面的密钥被替换掉了）或 `maybe`（文字里可能有密码）；`after_web` 表示它是在读过网页内容之后写的。`where` 是 `session`、`team` 或 `kept`。笔记之外，`kept` 说明谁共用保留笔记、它们放在哪个文件夹：`{"kind": "project" | "creature" | "folder", "name", "path", "unread", "former"}`，不能保留任何笔记时为 `null`。`unread` 是读不出笔记的文件名，`former`（`[{"name", "folder", "notes"}]`）是旁边那些文件夹已经不在的项目，只在本项目没有保留笔记时给出；`POST .../memory/take-over` 带 `{"folder"}` 就把它们的笔记接过来。团队里还有别人能看到团队笔记时 `team` 为 true。`earlier` 为 true 表示这条笔记以前写的是别的内容，`gone`（`[{"name", "where", "by", "at"}]`）是已删除的笔记，带谁在什么时候删的。`GET .../memory/earlier?name=&where=` 返回两者以前的文字，新的在前：`{"texts": [...]}`，每项结构和笔记一样。

`PUT` 接受 `{"name", "text", "base", "where"}`，返回笔记列表。把对话笔记用 `"where": "team"` 或 `"kept"` 保存，它就挪过去；这两种笔记用 `"where": "session"` 保存、`base` 填它自己的 `change_id`，就挪进这个对话；`text: null` 删掉笔记。带 `base`（你编辑的那一版的 `change_id`，新笔记填 `""`）时，如果笔记在这之后变过，就不动它，把它放在 `conflict` 里返回；不带 `base` 则一律保存。`stale`（`[{"words", "name", "where"}]`）列出还写着被新文字替换掉内容的其他笔记。用不了的名字返回 400。`GET` / `PATCH .../scratchpad` 照旧以 `{key: value}` 的形式工作。

#### 谁创建了谁，以及帮手数量上限

生物带 `parent_creature_id` 和 `spawn`；频道带 `creator` 和 `closed`。`spawn` 里，`limit` 是它下面最多能同时存活几只生物，`child_limit` 是它新建的帮手下面能有几只，`generation` 是它在这一支里的代次（0：特权生物），`first` 和 `ratio` 是这一支的规则。`null` 表示不限。

| 方法 + 路径 | 用途 |
|---|---|
| `DELETE /api/sessions/active/{session_id}/creatures/{creature_id}` | 移除一只生物。它的帮手和频道交给创建它的生物；带 `?subtree=true` 时它下面的全部一起移除。响应里的 `waiting` 逐个列出（`name`、`machine`）要等机器回来才会移除的生物，`copies` 列出因为芽体留下成果而保留的项目副本（`name`、`folder`、`branch`）。 |
| `PUT /api/sessions/active/{session_id}/creatures/{creature_id}/spawn` | 改它的上限：请求体是 `limit`（这只生物；特权生物返回 400）、`first` 和/或 `ratio`（整支）。数量填 0 以上的数或 `"unlimited"`，`ratio` 在 0 到 1 之间，`"default"` 清掉某一项。返回 `{"spawn"}`。 |
| `PATCH /api/sessions/topology/{session_id}/channels/{channel}` | 改频道：请求体是 `description`、`closed` 和/或 `attention`。`attention` 只改写到的字段，成员里的也一样；`null` 去掉一项。返回频道。 |
| `POST /api/sessions/topology/{session_id}/channels/{channel}/send` | 发消息：请求体是 `content`、`sender`（默认 `"human"`）和 `reply_to`（被回复消息的 id）。带 `message_id`（指定消息的 id）时，重复发送只算一次。返回 `message_id`，没收到它的机器列在 `held_for` / `not_delivered_to` 里。 |
| `GET /api/sessions/rooms` | 每个运行中对话和频道的情况：`last` 最后一条消息，从 `first_new` 起有多少条对用户是 `new`，以及有多少条 `decisions`。`waits_for` 按消息列出离线、回来后才能收到的机器。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/read` | 用户读到了 `message_id`；不带就是全部已读。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/read-now` | 让生物现在就读频道里等着它们的消息：请求体 `creatures` 是生物 id，不带就是所有生物。返回 `readers`，即有东西可读的那些生物名。 |
| `POST /api/sessions/rooms/{session_id}/{channel}/stop` | 一次停掉所有成员。在那之前它们互相说的话，要等下一条不是队友发的消息来了才读。 |
| `GET /api/sessions/rooms/{session_id}/{channel}/decisions` | 定下了事情的消息，新的在前。对 `…/decisions/{message_id}` 用 `PUT` 打上标记，用 `DELETE` 取消。 |
| `GET /api/sessions/rooms/{session_id}/{channel}/find?q=` | 内容或发送者里含 `q` 中每个词的最新消息，最多 `limit` 条。 |
| `GET /api/sessions/{session_id}/creatures/ch:{channel}/history` | 频道消息的一页；`around=<message_id>` 返回显示这条消息的那一页。回复别人消息的消息带 `reply_to` 和 `quote`（`sender`、`sender_id` 和前 120 个字符）。已知是哪个模型写的，就带 `model`（`provider/name[@options]`）。 |

### 一只生物分化成两只

第二只生物（芽体）带着什么，见[指南](../guides/become-two.md)。`{creature}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {creature}/bud` | 分化前要知道的：`{"cannot", "name", "folder", "same_folder"}`。`cannot` 为空表示可以，否则是原因：`outside`、`program`、`unsaved` 或 `older`。`name` 是新生物会得到的名字，`folder` 是这只生物的目录。`same_folder` 为空，否则是没法给项目复制一份的原因：`not_a_repository`、`no_git`、`no_commit`、`sandbox` 或 `limited`。 |
| `POST {creature}/bud` | 执行分化。字段都可以省：`name`；`turn` 和 `branch`（从哪个回答之后开始，不给就是目前为止的全部）；`folder`（`own` 或 `same`，不给则能复制就复制一份）；`task`（交给芽体的话）；`word`（对原来那只说的话）。返回 `{"creature_id", "session_id", "name", "bud_of", "folder", "branch", "carried", "left"}`。`carried` 是没提交就带过去的文件数，`left` 是太大没带过去的新文件数。 |
| `POST {creature}/give-back` | 芽体写下原来那只应该知道的内容，交给它，然后离开。马上返回原来那只的 `{"creature_id", "name"}`，不等它做完。 |

从别的生物分化出来的生物，状态里有 `bud_of`：那一只的 `{"creature_id", "name"}`。那只已经不在团队里时 `creature_id` 为空。

### 运行中生物的任务

#### `GET /api/sessions/{session_id}/creatures/{creature_id}/jobs/{job_id}/output`

正在跑或已经结束的任务写出的内容：`{"job_id", "text", "start", "cursor", "live", "running", "state", "error", "duration"}`。不带 `after` 时最多给最后 2,000 行；把上次的 `cursor` 作为 `after` 传回就接着往下读。`start` 和 `cursor` 是字节位置，`start` 大于 `after` 说明中间有输出被省掉了。输出要等结束才出现的任务（沙箱里的命令、不是命令的工具），`live` 为 false。任务不存在返回 404。

---

### 珍珠：生物做出来的东西，带版本

珍珠是生物用 `canvas` 做的页面、文档、代码或图片，它生成的图片，或者用户保留下来的东西。每次改动都是一个版本，保存在对话里。`{base}` 代表 `/api/sessions/{session_id}/creatures/{creature_id}/pearls`。

| 方法 + 路径 | 用途 |
|---|---|
| `GET {base}` | `{"recorded", "pearls": [{"pearl_id", "kind", "title", "surface", "versions": [...]}]}`，版本旧的在前。没有对话记录的生物 `recorded` 为 `false`。查询参数 `branch_view`：JSON 对象 `{"<turn>": <branch>}`；不带就用生物当前选中的分支。 |
| `GET {base}/saved-as` | 这些珍珠在 `/api/pearls` 里对应的 `session` 和 `creature`。团队分在几台机器上时，每台有自己的文件。 |
| `GET {base}/{pearl_id}/versions/{version_id}` | 某个版本。页面带 `html`、`data`、`allowed_hosts` 和 `state`，文档或代码带 `text`。 |
| `GET {base}/{pearl_id}/versions/{version_id}/content` | 内容文件。它不会变，可以缓存。 |
| `POST {base}/{pearl_id}/versions/{version_id}/errors` | `{"errors": [{"message", "line"}]}`，用户打开着的页面里的脚本错误（`version_id` 可以写 `latest`；行号未知时 `line` 为 0）。生物在下一次请求时读到。返回 `{"told"}`，对较早的版本是 `false`。 |
| `GET /api/sessions/{session_id}/pearls` | 一次拿到对话里所有生物的珍珠列表：`{"creatures": {"<creature_id>": <as GET {base}>}}`。几秒内读不出来的生物不列。 |
| `GET /api/pearls` | 所有保存对话里每颗珍珠的最新版本，最近改过的在前：`{"pearls", "sessions", "projects", "total", "cut", "unread"}`。几个对话里没改过的副本合成一行，`in_sessions` 列出全部；`in_text` 是 `search` 里只在珍珠正文中找到的词，这时 `excerpt` 从词所在处开始；标题里有这些词的排前面，整词匹配排在部分匹配前面；`title_only` 只搜标题。页面只算读者能看到的文字。每段文字只搜前 200,000 个字符；超过这个长度、又没匹配上的，计进 `cut`。`projects` 是有珍珠的项目。查询参数：`search`、`kind`、`project`（id 或 `none`）、`limit`（默认 60，最多 1000）、`offset`，以及 `refresh`（先找新的记录文件）。`unread` 是这次响应的时间内没读到的对话数；再请求一次会接着读。 |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}` | 单颗珍珠，用它在 `GET /api/pearls` 行里的 `session` 和 `creature` 定位，对话在不在运行都行，不会启动任何东西。`{"creature", "pearl", "state", "running", "machine", "away", "session"}`：`pearl` 带版本列表，格式同下面的 `GET {base}`；`state` 是页面保存的状态；`running` 是走运行中路由要用的 `{session, creature}`，没有则为 `null`；`away` 表示拥有这个对话的 `machine` 是否没连上；`session` 是它那一行。 |
| `GET /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}`、`…/content` | 单个版本和它的内容文件，同下面的 `GET {base}/{pearl_id}/versions/{version_id}`。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions` | 追加用户的版本：`{"based_on", "content", "title"}`。运行中的生物自己把它加上；否则写进拥有这个对话的机器上的记录，生物在收到下一条消息时得知。返回这只生物的列表。已经有更新版本时返回 `409`，机器离线时 `503`，别的程序正打开着这个对话时 `423`。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/versions/{version_id}/restore` | 把那个版本作为最新版本追加上去，响应方式相同。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/state` | 把 `{"state": {...}}` 合并进页面保存的状态。 |
| `POST /api/pearls/{session_name}/{creature_name}/{pearl_id}/messages` | 从页面向它的生物发 `{"name", "data", "origin"}`；对话没在运行时返回 `400`。 |
| `DELETE /api/pearls/{session_name}/{creature_name}/{pearl_id}` | 按这些名字删除它，对话在不在运行都可以；别的程序正打开着这个对话时 `423`。返回 `node` 和 `node_waits`：后者为真时，`node` 里的机器离线或没回应，回来后会从自己的副本里删掉它。 |
| `POST {base}/{pearl_id}/versions/{version_id}/restore` | 把那个版本作为最新版本追加上去；返回更新后的列表。它本来就是最新版时返回 `409`。 |
| `POST {base}/{pearl_id}/versions` | 追加用户自己的版本。请求体 `{"based_on": "<version_id>", "content"?, "title"?}`；返回更新后的列表。`based_on` 不是最新版本时返回 `409`，什么也不保存。 |
| `POST {base}` | 新建一颗珍珠。请求体 `{"kind", "title", "content"}`，图片则是 `{"kind": "image", "artifact"}`，`artifact` 填对话 artifacts 里某张图片的路径；返回带新 `pearl_id` 的更新列表。如果已经有一颗同类珍珠装着这份内容，就返回那一颗。 |
| `DELETE {base}/{pearl_id}` | 删掉珍珠和它的所有版本；返回剩下的列表。每个列表里 `deleted` 把删掉的 `pearl_id` 对应到它原有的 artifacts。聊天里的记录保留，生物在下一次请求时得知。珍珠不存在返回 `404`。 |

一个版本有 `version_id`、`number`、`title`、`artifact`、`media_type`、`size`、`made_by`（`creature` 或 `user`）、`made_at` 和 `change`（`kind`：`made`、`edited`、`replaced`、`updated`、`data` 或 `restored`）。不认识的版本返回 `404`。连着的客户端每出一个新版本会收到一个 `pearl_version` 帧。

---

<a id="项目-projects"></a>

## 项目

项目就是某个节点上的一个工作目录。对话归哪个项目：在同一节点上，目录是它的 `pwd` 或 `pwd` 上层的那些项目里，取最深的一个；没有 `pwd` 的对话算*未归类*。**发现的**项目来自对话历史（每个不在已保存项目里、也不在别的记录目录里的不同 `pwd`）。**已保存的**项目是用户添加或改过的，存在配置目录的 `projects.json`（开启多用户认证时每个用户一份 `users/<id>/projects.json`）。项目的 `id` 是稳定的：发现的项目保存后 id 不变。

项目对象（`P`）：

```json
{
  "id": "p_1a2b3c4d5e6f", "path": "/home/me/repo-x", "node": null,
  "name": "repo-x", "pinned": false, "hidden": false, "saved": false,
  "exists": true, "session_count": 12, "running_count": 1,
  "last_active": "2026-11-20T10:00:00+00:00"
}
```

`mcp_servers` 是这个项目给每个对话提供的 MCP 服务器数量；一个都没有时不出现这个字段，项目在别的机器上时也不出现。用 `/api/projects/{id}/mcp` 列出、添加、开关和移除。

这台主机的 `node` 是 `null`，否则是 worker 节点 id。`name` 默认取目录的最后一段。`exists` 表示这个目录在本机上是否存在（远程节点为 `null`）。`running_count` 数运行中的对话；`session_count` / `last_active` 来自对话索引。

### `GET /api/projects`

- 查询参数：`include_hidden`（bool，默认 `false`）。
- 响应：`{"projects": [P, ...], "unassigned": {"session_count", "running_count", "last_active"}}`。顺序：置顶的在前；每一组里，先是没有自己指定位置的项目（按 `last_active` 从新到旧，再按名字），再按保存的顺序排其他项目。项目的 `above` 是能把它和同名项目区分开的上层目录（或它的机器），没有同名项目时为空。

### `PUT /api/projects/order`

- 请求体：`{"order": [{"id", "path", "node"}, ...], "node": str|null, "pinned": bool, "include_hidden": bool}`：一个节点、一个置顶组里当前显示的全部项目。发现的项目要给 `path` 和 `node`，这样请求会顺带把它保存下来。
- 响应：同 `GET /api/projects`。列表不完整返回 `400`，id 不认识返回 `404`。

### `GET`、`PUT /api/projects/{id}/session-order`

项目里已保存对话的顺序，用对话名表示：`{"order": [str, ...]}`。第一次 `GET` 根据对话生成，最近用过的在前。

### `PUT /api/sessions/{name}/project`

把对话移到某个项目；之后它的生物在那个目录里干活。

- 请求体：`{"project_id": str}`。
- 响应：`{"pwd", "project", "pwd_change_pending", "pwd_change_error"}`；要等一轮结束才能移时返回 `202`。

### `POST /api/projects`

- 请求体：`{"path": str, "node": str|null, "name": str|null}`。
- 响应：`P`（已保存）。添加已经保存过的目录会返回那个项目（给了 `name` 就改名，原来隐藏的会重新显示）。
- 本机上的目录不是一个存在的绝对路径目录时返回 `400`。

### `PATCH /api/projects/{id}`

- 请求体：`{"name": str|null, "pinned": bool, "hidden": bool}` 中任意几项。只改传了的字段；`"name": null` 恢复默认名。改一个发现的项目会把它保存下来。
- 响应：`P`。id 不认识返回 `404`。

### `DELETE /api/projects/{id}`

忘掉一个已保存项目。它的对话不动；目录下还有对话时，会作为发现的项目重新出现。

- 响应：`{"status": "forgotten", "id"}`。没有这个 id 的已保存项目时返回 `404`。

开启多用户认证时，所有项目路由都以发请求的用户为准（不需要管理员 Token）。

---

## 节点进程

和生物有关的请求，在运行生物的进程启动期间会等着，进程停下时返回 `503`。

### `GET /api/node`

生物在服务器进程里运行时是 `{"separate": false, "state": "ready"}`。否则 `state` 是 `starting`、`ready`、`busy`、`restarting` 或 `stopped`，还有 `since`（秒）、`crashes`、`exit_code`、`left_out`（没有重新打开的对话）和 `next_try`（KT 下次启动停掉进程的时间，1970 年起的秒数，否则 `null`）。`busy` 的进程超过 `KT_LOOP_END_SECONDS` 再多 10 秒没回应时，`hangs` 为 true；页面这时会提供重启，它没做完的轮次交给用户决定。两种情况都有 `disk_full`：KT 的磁盘是不是满了、因而只能读。生物还在用扩展包更新前的代码时，另有 `old_code`：`packages` 是这些扩展包，`losses` 是重启正在等的东西（每条格式见下面的 `GET /api/node/losses`），`at_next_start` 是要等 KT 本身下次启动的部分；`by_hand` 为 true 时（手机上的应用），只有 `POST /api/node/restart` 会重启生物。`WS /ws/changes` 用 `node` 这一类通知它的变化。

### `POST /api/node/start`、`POST /api/node/restart`

立刻启动停掉的进程，或者关掉它的对话、在新进程里重新打开。两者返回内容同 `GET /api/node`。生物在服务器进程里运行时，`start` 返回 `409`；`restart` 则会重新打开所有账号的对话，需要管理员身份。

### `GET /api/node/losses`

现在重启生物会结束哪些东西，每条是 `{kind, creature, name, why}`；对话会自动回来。`kind` 可能是 `turn`、`command`、`terminal`、`line`（`!` 命令，内容在 `name`）、`browser`、`computer`、`mcp`、`plugin`、`unsaved`、`time`、`job`、`others` 或 `unknown`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/go-on`

让生物接着做被中断的那一轮（它的轮次状态带 `"cut_off": true`）。响应：`{"going": bool}`，没有这样的轮次时为 `false`。

`{"more": true}` 可以突破让这一轮结束的上限继续做，比如插件 `budget` 的 `cost_budget`；本来没有这种上限时，返回结果和没有可继续的轮次一样。

### `POST /api/sessions/{session_id}/go-on`

让对话里被某一次 KT 重启中断的所有生物接着做。请求体 `{"id"}`：`GET /api/sessions/open` 里 `cut_off` 某一项的 id（`{id, creatures, at, crashed, unexpected}`，只有运行生物的进程退出时 `crashed` 为真，整个 KT 没有被通知就结束时 `unexpected` 为真）。响应：`{"going": [names]}`，已经没有等着的时为空。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/outage`

结束生物对无响应模型服务的等待。请求体 `{"stop": bool}`：`false`（默认）立刻再问一次服务，`true` 放弃。响应：`{"waited": bool}`，本来就没在等时为 `false`。等待期间，生物的 `turn` 带 `"outage": {"service", "at", "try", "of", "who"}`：下次尝试的时间、第几次、一共几次（0：没有上限），以及在等的子代理名，没有则为空串。`waits_since`（或 null）和 `waited_s` 说明这一轮里有多少时间没在干活。聊天 socket 会把同样的内容作为 `service_outage` 帧发送，等待结束时为 `null`。

服务收到请求 20 秒还没开始回答，不算上面这种等待。聊天 socket 在这个列表变化时发 `service_silence` 帧：`"silence": [{"service", "waits_since", "how", "job"}]`，全部有回应后为空；`session_info` 里也带着它。`how` 是 `silent`、`works`（服务发来了活着的迹象）、`thinks`，或者立刻发出的 `again`：服务没回应，正在重新问，带 `try` 和 `of`，含义同上。`job` 是发问的子代理的任务 id，生物自己发问时为空串。

## 设备事件

账号下的设备向 KT 上报发生的事。在等这件事的都会被叫醒：任意机器上运行中对话里的生物，以及 Gems（`type: happening`、`wakes_on`）。

| 请求 | |
|---|---|
| `POST /api/happenings` | `{source, what, which, at}`：`source` 是设备的名字，`what` 是一个词（`charging`、`unplugged`、`tag`、`arrived`、`left`），`which` 指明是哪一个（比如标签名称），`at` 是 1970 年起的秒数，不写就是现在。返回 `{status, woken}`：`status` 是 `taken`、`known`（前后一分钟内已有同一件；不会再叫醒谁，回答相同）或 `late`（超过十二小时）。`woken` 有 `name` 和 `place`（`session/<id>`、`gems/<id>`），页面用 `/?open=<place>` 打开。出错后可以放心重发。 |
| `GET /api/happenings` | `{happenings}`：最近 50 件，最新的在前，各带叫醒了谁（`woken`）。 |

---

## Gems

调用方账号的 [Gems](../guides/gems.md)。开了账号时，未登录的调用方得到 401。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/gems` | 账号的全部 Gems：状态、下次醒来时间、没做完的条目、新结果，以及 `ringing`（`id`、`at`、`text`），即到了提醒时间的未读结果。 |
| `POST /api/gems` | 新建一个：`name`、`purpose`、`looks_after`、`creature`、`model`、`look`、`settings`。建好立刻醒来。 |
| `GET /api/gems/options` | 节奏、接受的时间写法和默认设置。 |
| `GET /api/gems/options/month?model=&gem=` | 每种节奏配 `model` 一个月的用量：`rhythms` 有 `tokens` 和 `usd`（走 `subscription` 或价格未知时为 null）。`measured`：为真时按 Gems `gem` 最近几天实际用量算，否则是估计。 |
| `GET \| PATCH \| DELETE /api/gems/{gem_id}` | 读取全部设置、改传了的项，或移除。对话记录保留。 |
| `POST /api/gems/{gem_id}/open` | 加载它的对话，返回可以对话的 `session_id` 和 `creature_id`。 |
| `GET /api/gems/{gem_id}/used` | 最近七天的 `days`、`tokens` 和费用：它自己的对话和它开启的对话。 |
| `POST /api/gems/{gem_id}/wake` | 现在叫醒它。 |
| `POST /api/gems/{gem_id}/rest` | 休息到第二天早上，或到 `until`；带 `end: true` 结束休息。 |
| `GET /api/gems/{gem_id}/diary` | 它每次醒来的记录，新的在前。查询参数：`limit`、`before`。 |
| `GET \| POST /api/gems/{gem_id}/work` | 它的清单，或新增一条：`what`、`state`、`note`、`wake`。 |
| `PATCH \| DELETE /api/gems/{gem_id}/work/{item_id}` | 改或删一条；`wake` 传空表示取消它的时间。 |
| `GET /api/gems/{gem_id}/results` | 它告诉过用户的事，新的在前。 |
| `POST /api/gems/{gem_id}/results/{result_id}/opened` | 把一条结果标为已读。 |
| `GET /api/gems/{gem_id}/chat` | 已安装的聊天应用及其设置步骤，以及这个 Gems 的机器人：状态、问题、所在地方和听谁的话。在所有者把验证码发给机器人之前会有 `pair`（`{code, url}`）。 |
| `GET /api/gems/{gem_id}/chat/symbols` · `GET /api/gems/{gem_id}/chat/symbols/picture` | 它的聊天应用里的表情和贴纸（`[{token, key}]`），以及其中一个（`key`）的原图。 |
| `POST /api/gems/{gem_id}/chat/links` | 连接一个机器人：`app`、`token`、`language`。失败返回 400，附一句话说明该点哪里。 |
| `POST /api/gems/{gem_id}/chat/links/{link_id}/check` · `DELETE /api/gems/{gem_id}/chat/links/{link_id}` | 再问一次应用并重连；或移除机器人和它的 Token。 |
| `PATCH \| DELETE /api/gems/{gem_id}/chat/links/{link_id}/places/{place_id}` | 改 `kind`（`mine`、`group`）、`everybody`、`people`（`{id: name}`）、`collect_seconds`（`null`：`mine` 里 2 秒，`group` 里 10 秒）、`shows_typing`；或忘掉这个地方。 |
| `GET /api/looks` | 账号给生物和 Gems 做的形象，`{looks, limits}`：`id`（用于 `look`）、`name`、`color`、`pictures`、`loops`、`version`，以及文件大小限制。 |
| `POST /api/looks/drafts` | 开一个草稿。请求体是装着图片的 zip 文件，或空。关于草稿的每个响应都给全部内容：`id`、`parts`（按图片列出 `file`、`fault`、`notes`）、`missing`、`unused`、`look`。`fault`（`code`、`text`）说明 zip 文件为什么不能用。 |
| `PUT \| DELETE /api/looks/drafts/{draft}/{part}` | 把请求体当作其中一张图（`still`、`work`、`wait`、`idle`、`sleep`、`face`；`?name=` 是它的文件名），或把这张拿掉。 |
| `POST /api/looks` | 保存草稿：`{draft, name}`。 |
| `GET /api/looks/{look}/{picture}.webp` | 某个形象或草稿的一张图，由 KT 重新绘制。 |
| `DELETE /api/looks/{look}` | 删除一个形象；`gems` 是用过它的每个 Gems 换上的新形象。 |

---

## 共生者

在 KT 外面、管理调用方账号整个 KT 的 Agent，见[共生者](../guides/symbionts.md#整个-kt)。账号和实验室主机的规则同 Gems。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/symbionts` | `symbionts`：`id`、`name`、`here`、`waiting`、`last_seen`、`left`、`unread`、`open_work`，已经离开的也在内；`invitations`：`guest_id`、`expires_at`。 |
| `POST /api/symbionts/invitations` | 一次性 `code`，只在这个响应里给出，另有 `guest_id` 和 `expires_at`。 |
| `DELETE /api/symbionts/{id}` | 结束它的做客，或收回邀请；记录保留。 |
| `DELETE /api/symbionts/{id}/record` | 删掉一个已离开的共生者的记录。 |
| `GET /api/symbionts/{id}/timeline` | `entries`（新的在前）和 `more`。查询参数：`limit`、`before`（一个 `seq`）。 |
| `GET /api/symbionts/{id}/work` | 它的清单。 |
| `POST /api/symbionts/{id}/messages` | 用户对它说的话：`text`。 |
| `POST /api/symbionts/{id}/read` | 用户已经看到条目 `seq` 为止。 |

---

## Drive 记录

[Drive 运行时](../concepts/multi-agent/drive.md)的记录。一个*对话*就是一个生态瓶里的团队，所以 `{session_id}` 是操作所针对的团队 id。操作者身份从已认证的请求里得出（单租户的调用方算 operator 控制台；L4 用户以自己的身份操作，`admin` 角色会提升团队权限），从不取自请求体。列表行会抹掉 `spec`/`evidence`；只有有权限的调用方才拿得到详情。只有目标生态瓶带着 Drive 运行时构建时，这些端点才存在。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/sessions/{session_id}/drives` | 列出抹过的行。查询参数：`status`、`kind`、`owner`、`assignee`、`mine`（bool）、`include_terminal`（bool）。 |
| `POST /api/sessions/{session_id}/drives` | 创建一个 Drive，默认归调用方所有。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}` | 完整详情（没有权限的调用方拿到抹过的行）。 |
| `PATCH /api/sessions/{session_id}/drives/{drive_id}` | 按版本号检查（CAS）后修改身份之外的内容（title、spec、priority 等）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/assign` | 指派或改派给团队里的某个成员（需要团队权限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/unassign` | 取消指派（需要团队权限）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/owner` | 转移所有权边界（会记入审计）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/transition` | 暂停、继续、等待、受阻、取消，或用 `active` 让取消掉的重新开始。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/propose` | 带证据提议进入终态（complete/fail）。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/approve` | 批准一个待定的终态提议。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/progress` | 追加一条进度观察（只能追加）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/deliveries` | 投递历史（重试 / 恢复 / 死信）。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/progress` | 只能追加的进度观察记录。 |
| `POST /api/sessions/{session_id}/drives/{drive_id}/wake` | 让生物现在就接着做它。 |
| `GET /api/sessions/{session_id}/drives/{drive_id}/audit` | 每一次变更，以及是谁做的。 |
| `POST /api/sessions/{session_id}/drives/deliveries/{delivery_id}/replay` | 重放一个死信投递（生成一个新投递）。 |

请求体和语义：

- 每个会改东西的请求体都带 `expected_revision`（只能追加的 `progress` 除外）和可选的 `idempotency_key`。版本号过期返回 `409`；同一个幂等键配不同内容也返回 `409`。
- 详情和响应的结构是服务层 `DriveView` 的序列化（记录 + 指派 + 推导出的 `availability`/`durability` + 按操作者范围给出的 `allowed_actions`）。`pending_proposal_id` 是正在等审批者的终态提议，没有则为 null。`goes_on_at` 是最近几轮毫无进展的 Drive 何时继续，没有则为 null。`waits_for` 列出它的生物派出去、正在等结果的工作，每项是 `{"kind", "name"}`，kind 为 `creature`、`subagent`、`tool`、`command`（没有名称）或 `machine`（现在问不到的机器）；什么都不等时为空。`status_change` 是 `{"what", "by", "at"}`：是什么让 Drive 变成现在的状态（`resumed`、`restarted`、`paused`、`interrupted`、`cancelled` 等）、谁做的、什么时候；早于这个字段写下的记录是 null。
- `propose` 如果策略直接接受，返回更新后的详情；如果需要验证器或另一个审批者来定案，返回 `{"proposal_id": ..., "target_status": ..., "pending": true}`，之后用这个 `proposal_id` 调 `approve`。
- Drive 至少投递一次，并做逻辑去重；不保证恰好一次，恢复后重试时可能出现恢复警告（见 [Drive](../concepts/multi-agent/drive.md#投递至少一次逻辑去重)）。

### `GET /api/persistence/viewer/{session_name}/drives`

**已保存**（不在运行）对话里持久化的 Drive 行，只读，直接从对话的 Drive 附属文件（`<name>.kohakutr.drives`）读取，不会继续这个对话。行内容是抹过的，不带 `allowed_actions`（查看器只读）。记录文件不存在返回 `404`。

### Drive 端点的状态码

除了通用的那张表，Drive 错误经 `api/app.py` 里的 `DriveError` 适配器映射：

| 状态码 | 什么时候 |
|---|---|
| `409` | 版本号冲突 / 幂等冲突 |
| `403` | 权限不够（操作者没有这项能力） |
| `422` | 注册项被停用、不兼容或找不到，或状态转换无效 |
| `404` | 找不到 Drive 或对话 |
| `400` | 请求体格式错误 |
| `429` | 背压（超过了每个团队或每只生物的上限） |

和其他路由一样，错误响应体是 `{"detail": "<message>"}`。

---

## 文件

这里除 `browse` 外的每条路由都接受查询参数 `node`：指哪台已连接机器上的文件。不带就是服务器本机的文件。别的机器的上传和下载经服务器中转、流式传输。

生物工作地点的文件改用 `place`：地点的文本，例如 `dev@vps.example`；这时 `node` 是连接出发的那台机器。

错误带 `{"code", "detail"}`：`outside`、`denied` → `403`；`missing`、`not_running` → `404`；`exists` → `409`；`remote`（另一台机器上的 KohakuTerrarium 版本太旧，做不了）→ `409`；`too_large` → `413`；`binary` → `415`；`no_space` → `507`；`invalid`、`directory`、`not_a_folder` → `400`；`failed` → `500`。有些不对账号开放的路径，返回的是[登录与 Token](../guides/authentication.md) 里说的 `403`。

### `GET /api/files/tree`

嵌套的文件树。

查询参数：`root`（必填）、`depth`（默认 `3`，限制在 `1..10`）。

响应：递归对象 `{"name", "path", "type": "directory"|"file", "children": [...], "size"}`。

### `GET /api/files/find`

用名字或路径的一部分找某个目录下的文件，最多 30 个，最匹配的在前。隐藏文件和被 git 忽略的文件不算。目录里的文件名会缓存半分钟。

查询参数：`root`（必填）、`query`。

响应：`{"children": [{"path", "name"}]}`；`name` 是相对于 `root` 的路径。

### `GET /api/files/browse`

给文件系统界面用的目录浏览。开了账号时，调用方自己的工作目录排在 `roots` 第一个。`node` 指定一台已连接的机器，列它的目录而不是服务器的。

查询参数：`path`（可选）、`node`（可选）。

响应：`{"current": {...}, "parent": str|null, "roots": [...], "directories": [...]}`。

Windows 上 `roots` 是已分配的盘符。不带 `path` 时逐个检查每个盘，每个最多等一秒：没就绪或没介质的盘不列，还没回应的照样列出。带 `path` 时只读那个目录，`roots` 用之前检查的结果。

### `GET /api/files/read`

读一个文本文件。

- 查询参数：`path`（必填）、`session` 和 `creature`（可选，要一起给）。
- 响应：`{"path", "content", "size", "modified", "language"}`。

带 `session` 和 `creature` 时，读的是这只生物提到的文件：`path` 可以相对它的工作目录，也可以是它对话里的 artifact URL。文件可以在工作目录之外，只要调用方有权读那里。工作目录外的网络共享以 `outside` 拒绝，URL 以 `invalid` 拒绝，超过 2 MB 的文本以 `too_large` 拒绝。生物只在发请求的用户自己的 engine 里找，文件在运行它的机器上读。

### `GET /api/files/raw`

文件的原始字节和媒体类型。查询参数和错误同 `GET /api/files/read`，生物的文件上限 32 MB，除非带 `download=true`。响应带 `X-Content-Type-Options: nosniff`；HTML、SVG 和 XML 还带一个沙箱化的 `Content-Security-Policy`，生物的 HTML 按 `text/plain` 返回。

- `conversation` 和 `speaker` 指出显示这个文件的对话和生物，这时文件从那个对话所在的机器读；机器离线时返回 `503`，code 为 `away`。
- `Range` 和 `If-Range` 对本机和其他机器的文件都有效：返回 `206` 和对应部分，文件里没有这部分时返回 `416`。对别的机器的文件一次要多个范围时，给整个文件。传输途中文件变了，响应会中断。

### `GET /api/files/space`

放一个文件还有多少空间；`path` 可以还不存在。

- 查询参数：`path`（必填）。
- 响应：`{"free"}`，单位是字节。

### `POST /api/files/write`

- 请求体：`FileWrite`（`path`、`content`）。
- 响应：`{"success": true, "size"}`。
- 副作用：缺的父目录会建出来。

### `POST /api/files/upload`

把请求体（一个文件的字节）存下来。传完文件才会出现。

- 查询参数：`path`（必填）、`replace`（默认 `false`）。
- 响应：`{"success": true, "size"}`。
- 带 `session` 和 `creature` 时，文件（多大都行）存进这只生物的工作目录，在运行它的机器上：`path` 是文件名，`folder` 是工作目录里的子目录（默认 `attachments`，`.` 表示工作目录本身）。文件会取一个还没被占用的名字，响应里给出它在那里的完整 `path`。`folder` 指到工作目录外面会被拒绝。
- 错误：`path` 已存在且没带 `replace` → `409`。没有大小限制；磁盘写满返回 `507`，这个文件什么都不留下。

### `POST /api/files/rename`

- 请求体：`FileRename`（`old_path`、`new_path`）。
- 响应：`{"success": true}`。

### `POST /api/files/delete`

删一个文件，或一个目录连同里面的所有内容。

- 请求体：`FileDelete`（`path`）。
- 响应：`{"success": true}`。

### `POST /api/files/mkdir`

递归创建目录。

- 请求体：`FileMkdir`（`path`）。
- 响应：`{"success": true}`。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/changes`

生物工作目录里和最近一次提交不一样的文件，暂存没暂存都算，包括新文件。在运行生物的机器上读取；仓库里什么都不改，它配置里指定的程序一个也不运行。

查询参数：`root`（可选）：`repos` 里的另一个仓库。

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

- `status`：`added`、`deleted`、`modified`、`renamed`（带 `old_path`）或 `conflicted`。`kind`：`file`、`symlink` 或 `submodule`。
- 二进制文件和超过 5 MB 的文件，`added` / `removed` 是 `null`。
- `mode_changed: true`：文件模式变了。`readable: false`：文件名不是合法文本，所以没法对它请求 `diff`。
- `repos` 还列出链接的 worktree、子模块和嵌套仓库（`kind`：`main`、`worktree`、`submodule`、`nested`）。
- 没有可对比的对象时 `base` 是 `null`，`reason` 是 `not_a_repository`、`no_git`、`no_working_dir`、`timeout`、`unsupported` 或 `failed`。
- 错误：`root` 在工作区外 → `400`；生物不存在 → `404`。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/diff`

单个文件的逐行改动。

查询参数：`path`（必填，相对于 `root`）、`old_path`（重命名文件原来的名字）、`root`、`context`（默认 `3`：改动前后保留多少行未改动内容）。

响应：`{"path", "root", "reason", "status", "kind", "added", "removed", "binary", "truncated", "hunks"}`。每个 hunk 是 `{"old_start", "old_lines", "new_start", "new_lines", "header", "lines"}`，每行是 `{"kind": "context"|"added"|"removed", "old", "new", "text"}`，`old` 和 `new` 是行号。行上还可能有 `cr`（以 CRLF 结尾）、`no_newline`（文件末尾没有换行）或 `cut`（超过 2000 个字符）。最多发 5000 行，`truncated` 表示还有没发的。没有改动的文件 `status` 是 `null`。`reason` 还可能是 `too_large`。

### `POST /api/sessions/{session_id}/creatures/{creature_id}/undo`

撤销生物用文件工具改过的行，或者把撤销的改动重新做上。生物运行时可用，在它所在的机器上执行；生物在下一次输入时得知。

请求体：`{"changes": [...], "again": false, "texts": {}}`。`changes` 是工具结果里的 `change` 字段，旧的在前；每个可以带 `only`，即要处理的位置编号（新文件是位置 `0`；重新做时 `made` 需要它的 `text`）。`texts` 是打开着、还没保存的文件内容，按路径给。

响应：`{"done": ["<change id>:<number>"], "refused": [{"key", "path", "reason"}], "texts": {path: text}}`。`texts` 是撤销之后的未保存内容。`reason` 是 `changed`（那些行现在已经不一样了）、`unclear`（那些行出现了不止一次）、`unsaved`、`missing`、`exists`、`denied`、`elsewhere`（改动发生在另一台电脑，见 `at`）或 `lost`（这次改动没有保留下来）。

### `GET /api/sessions/{session_id}/creatures/{creature_id}/undone`

响应：`{"undone": ["<change id>:<number>"]}`，当前处于撤销状态的位置。

---

## 设置与配置

### API 密钥

#### `GET /api/settings/keys`

返回 `{"providers": [{"provider", "backend_type", "env_var", "has_key", "masked_key", "available", "built_in"}]}`。

每一行还有 `keys`：按使用顺序排列的 `[{"id", "name", "masked", "source", "used", "state"}]`。`source` 是 `stored` 或 `env`；`state` 是 null 或 `{"kind": "limited" | "spent" | "wrong", "left_s", "told"}`。`rotate` 表示密钥被拒绝时 KT 会不会改用下一个。

#### `POST /api/settings/keys`

- 请求体：`ApiKeyRequest`（`provider`、`key`，可加 `name`）。没有 `name` 时是第一个密钥，替换原来那个；有的话，加在其他密钥后面。
- 响应：`{"status": "saved", "provider"}`，新加的密钥还有 `id`。

#### `PATCH /api/settings/keys/{provider}`

- 请求体：`id` 加上新的 `key` 或 `name`、`order`（id 的列表，没列到的排在后面）、`rotate`。
- 响应：`{"status": "saved", "provider"}`。

#### `DELETE /api/settings/keys/{provider}`

`?id=` 删除那一个；没有的话删除第一个，由下一个递补。

响应：`{"status": "removed", "provider"}`。

### Codex

#### `POST /api/settings/codex-login`

在运行服务器的电脑上登录 Codex，登录完成后才响应；登录页或验证码只在那台电脑上给用户看。响应：`{"status": "ok", "expires_at"}`。

#### `POST /api/settings/codex-login-stream`

登录 Codex，同时告诉用户该做什么；按行返回 JSON 对象。

- 查询参数：`way` = `code`（默认）或 `browser`；`node` = 某个 worker，worker 一律用验证码。`browser` 只适合和服务器在同一台电脑上的页面，因为登录页会跳回那台电脑的 1455 或 1457 端口；两个都被占用时，改为给验证码。
- 事件：`{"event": "browser_url", "url"}` 或 `{"event": "device_code", "verification_url", "user_code", "expires_in"}`，等待期间有 `{"event": "ping"}`，最后是 `{"event": "completed", "expires_at"}` 或 `{"event": "error", "message"}`。
- 同一时间只有一个登录在进行：新登录会结束之前那个，之前那个收到 `error` 事件。
- 关掉连接就结束登录；worker 除外，验证码一直有效到过期或开始新登录为止。

#### `GET /api/settings/codex-status`

返回 `{"authenticated", "expired"?}`。

#### `GET /api/settings/codex-usage`

Codex 的用量和各项上限还剩多少。没登录时 `status` 是 `not_logged_in`；要重新登录才能用时是 `auth_expired`。`401`：这次没能续期登录。

#### `GET /api/usage/plan?provider=NAME`

一个供应商的订阅还剩多少：`codex`、`grok-subscription`、`glm-coding`，或有 [`plan_windows`](../guides/packages.md#自定义-llm-后端llm_backends) 的扩展包供应商。`{"status", "captured_at", "windows": [{"name", "minutes", "used_percent", "resets_at", "measured_at"}], "reset_cards"?}`。`status` 是 `ok`；什么都不知道时是 `no_data`；供应商没回答时是 `unavailable`。`measured_at` 是带来这个数据的回答的时间，刚问到的是 null。GLM Coding Plan（包括地址为 `https://api.z.ai/api/anthropic` 的自建供应商）另有 `reset_cards`：`[{"id", "kind", "expires_at"}]`，最先到期的排在前面。`kind` 为 `five_hour` 的卡补满 5 小时额度，`week` 的卡两种额度都补满。

#### `POST /api/usage/plan/reset-card`

用掉 `reset_cards` 中的一张，无法撤销。KT 不会自己用卡。

- 请求体：`{"provider", "card"}`，`card` 是卡的 `id`。`?node` 同上。
- 响应：`{"outcome", "message"?}`。`outcome` 是 `used`；卡已经不在时是 `gone`；服务拒绝时是 `refused`，并带有它的 `message`；连不上服务、卡还在时是 `unavailable`；服务没说结果时是 `unknown`，这时请先重新读取卡片，再用下一张。

### 后端

#### `GET /api/settings/backends`

`{"backends": [{"name", "backend_type", "base_url", "api_key_env", "provider_name", "provider_native_tools", "built_in", "has_token", "available", "model_fields", "site"}]}`。公司分国际站和中国站时，`site` 是 `international` 或 `china`，其他是空字符串。`model_fields` 列出发给它的请求会带上 `max_output`、`temperature`、`reasoning_effort`、`service_tier` 中的哪几个。

#### `GET /api/settings/native-tools`

返回所有供应商原生内置工具的信息：`{"tools": [{"name", "provider_support", "description"}]}`。

#### `POST /api/settings/backends`

- 请求体：`BackendRequest`（`name`、`backend_type` 默认 `"openai"`、`base_url`、`api_key_env`、`provider_name`、`provider_native_tools`、`api_dialect`、`parallel`）。
- 响应：`{"status": "saved", "name"}`。

#### `PUT /api/settings/backends/{name}/outage`

改变供应商[服务没有响应时](configuration.md#服务没有响应时)怎么处理。需要管理员。

- 请求体：`enabled`、`tries`（0 表示没有上限）和 `first_wait`（秒）里任意几项；`{}` 恢复默认值。
- 响应：`{"name", "outage": {"enabled", "tries", "first_wait"}}`。`GET /api/settings/backends` 的每一行都带同样的 `outage`。

#### `DELETE /api/settings/backends/{name}`

删除用户自己的供应商和它的密钥。内置后端不能删（`400`）。

- 查询参数：`presets`（默认 `false`）。传 `true` 时这个供应商的预设一起删掉，默认模型以及指向其中某个预设的子代理模型和帮手模型也一起清掉。不传时预设留在列表里，带 `provider_missing: true`，重新添加同名供应商后就能接着用。
- 响应：`{"status": "deleted", "name", "presets": [], "kept_presets": [], "without_model": []}`。`presets` 是删掉的预设，`kept_presets` 是现在没了供应商的预设，都写成 `provider/name`。`without_model` 列出指向过这些预设、现在找不到模型的每一处设置，格式 `{"kind", "name", "model"}`；`kind` 是 `default`、`subagent`、`child`、`summary`、`plugin`、`tool` 或 `gem`。
- 运行中的对话继续用它现有的模型。

### Profile

#### `GET /api/settings/profiles`

`{"profiles": [...]}`，字段有 `name, model, provider, backend_type, base_url, api_key_env, max_context, max_output, temperature, reasoning_effort, service_tier, extra_body, takes`。

#### `POST /api/settings/profiles`

- 请求体：`ProfileRequest`。`takes` 是 `image`、`audio`、`video` 组成的列表，表示模型除了文本还接收什么；`null` 表示让 KT 自己探测。`price` 是用户付的价格 `{input, output, cached?, cache_write?}`，单位是每百万 Token 多少美元；`null` 表示用 KT 知道的价格。省略的项保持原样。
- 响应：`{"status": "saved", "name"}`。

#### `DELETE /api/settings/profiles/{provider}/{name}`

响应：`{"status": "deleted", "name"}`。

#### `GET /api/settings/default-model`

`{"default_model"}`。

#### `POST /api/settings/default-model`

- 请求体：`DefaultModelRequest`（`name`）。
- 响应：`{"status": "set", "default_model"}`。

#### `GET /api/settings/compact-model`

`{"compact_model"}`。为空表示每只生物用自己的模型。

#### `POST /api/settings/compact-model`

- 请求体：`DefaultModelRequest`（`name`；空表示用生物自己的模型）。
- 响应：`{"status": "set", "compact_model"}`。

#### `GET /api/settings/compact-idle`

`{"tokens", "default"}`：空闲对话从多少 Token 起做压缩，`0` 表示从不；以及页面上那个开关打开时会设的数值。

#### `PUT /api/settings/compact-idle`

- 请求体：`{"tokens": 150000}`；`0` 关闭。
- 响应：同 `GET`。
- 不是 0 以上的整数时返回 400。

#### `GET /api/settings/pictures`

`{"model", "last_pictures", "usual", "models", "providers"}`。`model` 是默认的画图模型，写成 `provider/model`，用 `usual` 画时为空；由生物自己决定时 `last_pictures` 为 `-1`。`models` 列出每个画图模型，带 `available`、`format` 和它能做什么。

#### `PUT /api/settings/pictures`

- 请求体：`{"model", "last_pictures"}`；没写的保持不变，`null` 取消设置。
- 响应：同 `GET`。供应商不存在或数字超过 16 时返回 400。

#### `POST /api/settings/pictures/models`

- 请求体：`{"provider", "model", "format"}`；`format` 是 `openai`、`gemini`，或为空表示用该供应商常用的那种。
- 响应：这个模型在 `models` 里对应的那一行。

#### `DELETE /api/settings/pictures/models`

删掉一个手动添加的模型：`?provider=&model=`。

#### `GET /api/settings/voice`

`{"model", "usual", "words", "models", "local", "offered", "providers"}`。`model` 是语音输入用的模型，写成 `provider/model`；空字符串表示用 `usual`。`words` 是这个账号的自定义词汇。`local` 是这台电脑用的模型，有 `status`（`absent`、`fetching`、`ready`）、已下载的 `done`（总共 `size` 字节）、`licence` 和 `fault`；这种电脑不能运行时为空。`offered` 是只差一个密钥的服务。

#### `PUT /api/settings/voice`

- 请求体：`{"model"}`；`null` 表示用默认的。供应商不存在时返回 400。
- `PUT /api/settings/voice/words` 保存这个账号的自定义词汇 `{"words"}`。
- `POST | DELETE /api/settings/voice/models` 添加或移除自己的模型：`{"provider", "model"}`。
- `POST /api/settings/voice/services` 保存上述服务的密钥：`{"service", "key"}`。
- `POST /api/settings/voice/local/{name}` 开始下载，`DELETE` 删除模型，加上 `?stop=true` 则只停止下载。`GET /api/settings/voice/local` 返回进度。

#### `POST /api/voice/hear`

把录音转成文字。请求体是一行 JSON：`{"names", "folder", "language"}`，都可以不写，后面接 WAV 文件：16 kHz、单声道、16 bit。录音不会保存。

- 响应：`{"text", "model", "name"}`。
- 失败时有 `detail: {"code", "message"}`：409 `no_model`、`no_key`、`bad_key`、`failed`；413 `too_long`；422 `silent`；429 `too_many`；502 `unreachable`。

`GET /api/voice/voices` 列出扩展包的声音；`POST /api/voice/say` 接受 `{"text", "voice", "language"}`，返回声音文件。

#### `GET /api/settings/models`

同 `GET /api/catalog/models`。

#### `GET /api/settings/prices`

- 查询参数：`model`，选择器（`provider/preset@variation`）或模型 id。
- 响应：`{model, provider, subscription, price, own, long, long_above, source, read_on}`。`price` 是每百万 Token 的美元价格 `{input, cached, cache_write, output}`，价格未知时为 `null`。`own` 表示价格是用户填的。`long` 是输入超过 `long_above` 个 Token 的请求适用的单价。`subscription` 表示走扩展包月套餐。`source` 是价目页，`read_on` 是读取日期。

### 工具和插件的默认值

#### `GET /api/settings/spawn`、`PUT /api/settings/spawn`

整个 KT 的[帮手数量上限](configuration.md#帮手数量上限)：`{"first": 16, "ratio": 0.5}`。请求体写要改的值，`null` 恢复默认。改动对运行中的生物立即生效。设了管理员 Token 时，`PUT` 需要它。

#### `GET /api/settings/attention`、`PUT /api/settings/attention`

整个 KT 的[频道消息什么时候读](configuration.md#频道消息什么时候读)：`{"mode", "quiet_seconds", "messages", "pause_seconds", "active_turns"}`。请求体写要改的值，`null` 恢复默认。设了管理员 Token 时，`PUT` 需要它。

#### `GET /api/settings/node`、`PUT /api/settings/node`

[生物在哪里运行](configuration.md#节点进程-nodejson)：`{"process": "same" | "separate", "idle_minutes", "can_separate", "from_environment"}`。`from_environment` 是 `KT_NODE_PROCESS` 的值，它优先于设置项；没设就是 `null`。`PUT` 的请求体写要改的值：`process` 或 `idle_minutes`；`null` 恢复默认。下次启动服务器时生效。设了管理员 Token 时，`PUT` 需要它。

#### `GET /api/settings/logs`、`PUT /api/settings/logs`

KT 过多少天删掉[自己的日志文件](configuration.md#日志文件-logsjson)：`{"keep_days": 30}`，`0` 表示从不删。`PUT` 请求体里 `null` 恢复默认；不是 0 以上的整数返回 `400`。设了管理员 Token 时，`PUT` 需要它。

#### `GET /api/settings/module-defaults`

返回 `{"modules": [...]}`。每项有 `type`、`name`、`description`、`schema`、`options` 和 `enabled`；选项是内置值和已保存默认值合并的结果。这个请求不改任何对话。

#### `PUT /api/settings/module-defaults/{module_type}/{name}`

改某个组件的默认值。`module_type` 是 `tool`、`native_tool` 或 `plugin`。`plugin/budget` 的请求体示例：

```json
{"values": {"walltime_budget": {"hard": 300}}, "enabled": false}
```

- `values` 默认是 `{}`，只更新你给的选项字段。其他字段和组件保持原样；嵌套对象按一个字段整个替换。
- `enabled` 可选，只有插件支持。
- 默认值只在新建 Studio 对话时用上。生物配置里显式写的值优先；已有对话不变。
- 开了管理员校验时，要带 `X-Admin-Token` 请求头。

返回 `{"options": {...}, "enabled": true | false | null}`。无效的选项在保存前就拒绝。错误：`400` 选项无效或不支持开关，`401` 缺少或给错了管理员 Token，`404` 组件不存在，`409` 并发保存冲突（重试即可），`422` 请求体格式错误。

### UI 偏好

#### `GET /api/settings/ui-prefs`

`{"values": {...}, "is_new", "of_the_device"}`，值按发请求的这台设备给出：配对过的设备、靠 cookie `kt_browser` 认出的浏览器，或这台电脑。归设备的设置（主题、大小、布局、面板…）每台设备各存一份；`of_the_device` 列出它们的名称，以点结尾的名称表示前缀。`is_new` 表示这台设备还没有存任何内容。`screen` 取 `desktop`（默认）、`tablet` 或 `phone`：手机或平板即使是通过数据线或隧道、用这台电脑的地址访问 KT，一开始也不会沿用电脑的样子。带上 `known=true` 时，在每台设备有自己的样子之前就打开过 KT 的浏览器，会从公共的那份开始。`kt.everywhere` 存着 Gems 或外部 Agent 给用户所有设备设过的值：键名，以及设置时间（毫秒）。

#### `POST /api/settings/ui-prefs`

- 请求体：`UIPrefsUpdateRequest`（`values`、`told`、`screen`）。`told: true` 表示这些值是浏览器里本来就有的，不是现在有人选的：只用来补上这个浏览器还缺的项目。
- 响应：`{"values": <merged>}`。归设备的设置，存给发请求的那台设备。`null` 删除一项选择。

### MCP

#### `GET /api/settings/mcp`

`{"servers": [...]}`：每项按存储的原样给出，`${VAR}` 标记不展开。这条和下面几条路由都接受 `node`（一台已连接机器的名字），操作那台机器的服务器。

#### `POST /api/settings/mcp/read`

读出一个服务器 README 里给其他程序看的配置。请求体 `{"text"}`，响应 `{"servers": [...], "blanks": [{"server", "field", "key", "value"}]}`，`blanks` 是留给用户填的地方。什么都不保存。文本里没有服务器时返回 400。

#### `POST /api/settings/mcp`

- 请求体：`MCPServerRequest`。
- 响应：`{"status": "saved", "name"}`。

#### `PATCH /api/settings/mcp/{name}`

请求体 `MCPServerPatch`（`MCPServerRequest` 中除 `name` 外的任意子集）。`based_on` 是这次修改所依据的列表行：如果此时服务器配置已经变了，返回 409，什么也不保存。响应：`{"status": "saved", "name", "server"}`。

#### `POST /api/settings/mcp/{name}/test`

连接、列工具、断开。请求体可选，字段同 `PATCH`，只试一下、不保存。没有设 `connect_timeout` 时，程序给三分钟，网络地址给 20 秒。响应 `MCPTestResult`：`{"ok", "error", "tool_count", "tools", "elapsed_ms"}`；失败时 `ok: false`。KT 看得懂错误时，`error` 第一行说明意思（`sandbox (MCP) does not let KT in without a valid sign-in.`），后面是原因（例如 `MCP server sandbox: HTTP 401 Unauthorized from http://host/mcp; check the headers/token`）。

#### `DELETE /api/settings/mcp/{name}`

响应：`{"status": "removed", "name"}`。

### Drive 运行时

按节点设置 [Drive](../concepts/multi-agent/drive.md)，走 Studio 的设置门面（从不直接改文件）。每个端点接受可选的 `?node=<id>` 查询参数（不带或 `_host` = 主机自己的配置目录；已连接的 worker id 会转给那台 worker 的设置适配器）。读取是开放的；**保存和应用都要管理员**，而且故意做成两步。见 [`drive-settings.yaml` 的结构](configuration.md#drive-设置-drive-settingsyaml)。

| 方法 + 路径 | 用途 |
|---|---|
| `GET /api/settings/drives` | 设置文件的视图：可用和已启用的注册项 + 加载状态。 |
| `GET /api/settings/drives/config` | 校验过的原始设置 + 内容哈希 `revision`。 |
| `GET /api/settings/drives/runtime-status` | 节点上*正在运行*的 Drive 运行时快照。 |
| `POST /api/settings/drives/validate` | 校验一份候选设置（`{settings}`）。 |
| `PUT /api/settings/drives` | 保存校验过的设置。需要管理员。请求体 `{settings, expected_revision}`；`expected_revision` 过期返回 `409`。 |
| `POST /api/settings/drives/apply` | 把保存的设置应用到运行中的运行时。需要管理员。 |

- **保存 ≠ 应用。** `PUT` 只写文件（做乐观并发检查）。`POST .../apply` 返回 `{"result": "applied_live" | "restart_required" | "rejected", "desired_revision", "running_revision", "warnings"}`，这样界面永远不会把只是存下来的文件说成已经在运行。
- 状态响应里的注册项目录 DTO 带 `option_schema` / `option_defaults` / `prompt_preview`，给设置页的编辑器用。
- 能用哪些是按节点算的，因为扩展包是按节点安装的；改这些设置是 operator / 管理员的控制面操作，不是普通的 Drive 权限。

---

## 其他路由

[HTTP 路由](http-routes.md)列出每一条路由和它的字段：目录、扩展包和 Studio，查看保存的对话，账号，从其他设备使用，机器，更新，健康检查。它们各自做什么，看这些指南：[Studio](../guides/studio.md)、[扩展包](../guides/packages.md)、[登录与 Token](../guides/authentication.md)、[使用多台机器](../guides/laboratory.md)、[UI 扩展](../guides/ui-extensions.md)。

- 针对另一台机器的请求，用 `on_node` 或 `node` 指定那台机器。
- 有几类路由在另一个地址上也同样能用。新客户端用第一个：

| 第二个地址 | 等同于 |
|---|---|
| `/api/configs/creatures`、`/api/configs/terrariums` | `/api/catalog/creatures-scan`、`/api/catalog/terrariums-scan` |
| `/api/configs/…` | `/api/catalog/…`（`models`、`commands`、`server-info`） |
| `/api/registry/…` | `/api/catalog/packages/…` |
| `/api/studio/catalog/…` | `/api/catalog/builtins/…` |
| `/api/studio/…` | `/api/catalog/…`（`creatures`、`deleted`、`modules`、`skills`、`teams`、`templates`、`validate`、`workspace`） |
| `/api/studio/module_schema`、`/api/studio/workspace/manifest/sync` | `/api/catalog/schema`、`/api/catalog/manifest/sync` |
| `/api/persistence/saved/…` | `/api/sessions/…`（列表、`stats`、`disk-usage` 和删除） |
| `/api/persistence/{family}/{session_name}/…` | `/api/sessions/{session_name}/…`，family 为 `artifacts`、`fork`、`history`、`resume` 或 `viewer` |
| `WS /ws/sessions/{session_name}/memory/build` | `WS /ws/sessions/{session_name}/search/build` |

---

## WebSocket 端点

帧是带 `type` 的 JSON 对象。没有心跳，服务器也不会重连：连接断了就自己再连。关闭码 `1012` 表示生物所在的机器离线了；原因为 `team changed` 时，表示它的对话在另一台机器上多了或少了生物。发不了请求头的客户端先要一张票据：`POST /api/auth/socket-ticket` 带 `{"path": "/ws/..."}`，再用 `?kt_ticket=<ticket>` 打开 socket。见[登录与 Token](../guides/authentication.md)。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/chat`

和一只生物对话，同时看到它整个团队在做什么。服务器发的每一帧都带 `source`（这帧说的是哪只生物）和 `ts`。一个对话里的所有生物用一条连接就够了：在客户端帧里用 `target` 指定另一只。

客户端发送：

- `{"type": "input", "content": str | [part], "target"?, "event_id"?, "branch_view"?, "language"?}`：一条消息或 slash 命令。`event_id` 是你自己给它的 id，每条消息用新的。如果还没收到对应的 `user_input` 连接就断了，用同一个 id 再发一次：每个 id 生物只接收一次。slash 命令用 `language` 指定的语言回答，和 [`SlashCommand`](#slashcommand) 一样。
- `{"type": "input_edit", "event_id", "content"}` 和 `{"type": "input_cancel", "event_id"}`：修改或撤回还在等待的消息。回应（`input_edit_ack`、`input_cancel_ack`）的 `status` 是 `edited`、`cancelled` 或 `already_sent`。
- `{"type": "input_send", "event_id"}`：把等待中带 `unsent: true` 的消息发出去。它没被任何一轮接走，KT 就停了。`input_cancel` 可以收回它。
- `{"type": "ui_reply", "event_id", "action_id", "values"?}`：回答一个问题或确认卡片。回应是 `ui_reply_ack`，`status` 为 `accepted`、`superseded`（别处已经答过）或 `unknown`（没有人在等了）。
- `client_hello`（`{renderers: {...}}`）、`widget_msg`、`widget_state` 和 `inline_ui_state`：客户端能画哪些[小组件](../guides/chat-widgets.md)，以及组件里发生了什么。带你自己的 `confirm` 时，`widget_msg` 来几次都只处理一次，每一次都会收到带同样 `confirm` 和 `status` 的 `widget_ack`。
- `{"type": "ping"}`：回 `{"type": "pong"}`。手机断过网之后，连接可能还挂着却什么都传不过来，用它能发现。

连接一打开，你就已经接上了：这时去读历史记录，两者之间不会漏掉任何东西。如果某台机器三秒没回应，连接不等它就先打开，`{"type": "attached"}` 帧稍后才到：收到后再读一次历史记录。

加 `?groups=1` 时，同时准备好的帧合成一条消息 `{"type": "frames", "frames": [...]}`，顺序不变；只有一帧时还是单独发。不加时每帧各是一条消息。多只生物同时在写时建议加上：客户端每处理一条消息都要花时间。

服务器发送：

- 先是频道里已有的消息（`history: true`），然后每只生物一个 `activity_type: "session_info"` 的 `activity`：模型、上下文大小、Token、`capabilities`、正在等什么，以及 `given`：模型能从文件里拿到什么：`pictures`（能不能看图）、`sound`、`video`（能不能收到录音或视频本身）、`frames`（能不能收到从视频里截的图）、`converts`（是否各种录音都能打开；否则给出 `formats`、`played_bytes`（除 WAV 和 MP3 外原样给它的声音格式及大小上限）和 `converter_mb`（其余格式要下载多少，没得下载时为 0））、`whole_text`、`lines`、`line_chars`（文本在这么多字节、行数、单行字符数以内时整篇给它）和 `read_bytes`（超过它只告诉模型文件在哪）。
- `user_input`：一条消息，也包括别的客户端发的。`input_queued`：它在等当前这一轮结束。`input_waits`：它在等一台离线机器。
- `processing_start`、`text`（回答的一段：开头几个字立刻发，之后按模型约 50 毫秒写出的量发）、`processing_end`、`idle`。`user_input` 和 `processing_start` 带有 `parent_branch_path`：这一轮接在哪些较早的轮次后面，每轮一组 `[turn, branch]`。
- `work`：生物开始或停止工作了。`processing` 说明是哪一种：有一轮在进行、正要开始或马上接着来时为 true；只是在等后台任务，或者暂停了，为 false。`work_at` 是每次变化都会变大的数字，重启后也一样：两个回答不一致时，数字大的为准。`session_info`、`processing_start`、`processing_end`、`idle` 和 `input_queued` 也带这两个字段；生物的历史记录里是 `is_processing` 和 `work_at`。
- `activity`：工具调用、结果、Token 等，见[事件类型](#事件类型)。
- `tool_args_progress`：模型还在写的一次工具调用：`index`、`name`、`chars`。`canvas` 的调用还有 `draft`：`kind`、`title`、`pearl`（要改的那颗）和 `text`，即编号为 `part` 的那段，接在前面各段后面；第 0 段表示文字从头开始。`whole: true` 时 `text` 是全文，给后来才连上的客户端。这些帧不保存。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`reply_to`、`quote`、`model`、`timestamp`。
- `widget`、`widget_state`、`widget_close`、`widget_ack`、`ui_supersede`、`pearl_version`：界面和[珍珠](#珍珠生物做出来的东西带版本)。
- `error`：`content` 说明哪里出错。

客户端离开后，这一轮照常进行。

### `WS /ws/sessions/{session_id}/creatures/{creature_id}/pty`

生物工作目录里的终端，在生物所在的机器上。受限账号不能用。

- 客户端发：`{"type": "input", "data": "ls\n"}` 和 `{"type": "resize", "rows", "cols"}`。
- 服务器发：`{"type": "output", "data"}` 和 `{"type": "error", "data"}`。

### `WS /ws/programs/{program}/sign-in`

手机上的 KT 应用里，针对 `claude-code` 和 `agy`：程序自己要登录时用的终端。帧和生物终端的一样，最后是 `{"type": "ended", "code"}`，带程序的退出码：登录成功是 0。客户端离开后程序还会继续等 30 分钟，下一个客户端会看到同一个提问。KT 不保存任何输入内容。

### `WS /ws/sessions/{session_id}/observer`

只给对话的频道消息：`{"type": "channel_message", "channel", "sender", "sender_id", "content", "message_id", "timestamp"}`。名字不一定唯一，`sender_id` 才唯一。

### `WS /ws/sessions/{session_name}/events`

运行中对话的事件，和保存下来的一样。查询参数：`agent`。第一帧是 `{"type": "subscribed"}`，之后是 `{"type": "event", "key", "event"}`。不在这台服务器上运行的对话会收到带 `reason: "not_live"` 的 `error`。

### `WS /ws/runtime/graph`

所有运行中的团队：先是 `subscribed`，再是和 `GET /api/runtime/graph` 一样的 `snapshot`，之后是每次变化（`graph_id`、`creature_id`、`channel`、`payload`、`version`）和每条带 `content_preview` 的 `channel_message`。

### `WS /ws/files/{agent_id}`

监听某个 Agent 工作目录的文件变化。

服务器发送：

- `{"type": "ready", "root"}`：监听已启动。
- `{"type": "change", "changes": [{"path", "abs_path", "action": "added"|"modified"|"deleted"}]}`：每 1 秒合批发一次。隐藏或被忽略的目录（`.git`、`node_modules`、`__pycache__`、`.venv`、`.mypy_cache` 等）已过滤掉。
- `{"type": "error", "text"}`。

### `WS /ws/changes`

告诉页面它显示的某个列表变了，页面再去请求对应的普通路由，不用一直轮询。不发内容，只发每个列表的戳记。断线重连后，戳记和之前相同的列表不必重读。

- 发给服务器：`{watch: [kind, ...]}`，替换掉当前监听的集合。kind 有：`runtime_graph`、`active_sessions`、`open_sessions`、`projects`、`metrics`、`session:<id>`、`drives:<id>`、`drive:<session>/<drive>`、`guests:<id>`、`pearl:<session>/<creature>/<pearl>`（用保存时的名字，每段做 URL 编码）、`modules:<session>/<creature>`（它的工具和插件、它们的设置和现在能做什么）、`triggers:<session>/<creature>`、`memory:<session>/<creature>`、`prefs`（给用户所有浏览器设的值）、`settings`（整个 KT 的设置，含各服务的密钥和登录）、`accounts`（调用方能看到的账号、邀请和登录）、`audit`、`returns`（别的机器上没回来的对话）、`packages`（已装的扩展包）、`saved_sessions`（各列表里展示的已保存对话信息，最后使用时间除外）、`pearls`（所有已保存对话的珍珠）、`node`、`nodes`、`remote_access`、`joining`（含被拒之门外的机器）、`gems`、`symbionts`、`gem:<id>` 和 `symbiont:<id>`（对应页面显示的内容）、`held`（在这里等离线机器的消息和回答）。不认识的 kind 不会出现在响应里。
- 服务器发：开始监听后发 `{type: "watching", kinds, stamps, run}`（`run`：服务器每次启动都不同），读得慢的列表加入时再发一次；有变化发 `{type: "changed", kinds, stamps}`（`stamps`：`{kind: text}`）；20 秒没有其他帧就发 `{type: "alive"}`。服务器每 4 到 16 秒读一次来源有变化的列表，大约每分钟全部读一遍；`projects` 和 `saved_sessions` 在对话开始、结束或成员变化时也会读。用户能设置的那些（`modules`、`triggers`、`memory`、`accounts`、`audit`、`settings`、`packages`、`prefs`、`joining`、`projects`、`session:<id>`）在改动类请求完成时就读；前五个除此之外大约每分钟读一次。任意机器上的一轮开始、问用户、继续或结束时，也会读 `open_sessions` 和 `session:<id>`，最多每半秒一次。
- 列表以连接用户的身份读取，访问范围和对应路由一样。

### `WS /ws/page`

打开着的页面告诉账号的管理者（Gems、外部 Agent）用户在哪里，并显示它们用 `kt_point` 指的东西。用户输入的内容不会传过去。

- 发给服务器：这几项任一变化时发 `{type: "here", place, layout, language, visible}`；`{type: "answer", ask, controls}` 或 `{type: "answer", ask, shown}`；用户走到下一步时发 `{type: "guide", guide, at, ended}`（`ended` 为空、`done` 或 `closed`）；`{type: "take", guide}` 取链接 `/?open=PLACE&point=ID` 指向的引导。
- 服务器发：`{type: "look", ask}` 询问当前可见的有名字的控件；`{type: "point", ask?, guide, steps, lesson}`，步骤是 `{control, text, done, unless?}`。回应 `take` 时没有 `ask`；引导已经不存在时没有步骤。没有页面接下的引导，会发给 30 秒内第一个报 `here` 且 `visible` 为真的页面。`lesson` 是 KT 自带小课程的名字，它的文案页面自己有；否则为空。

### `WS /ws/logs`

服务器的日志行；生物[跑在自己的进程里](configuration.md#节点进程-nodejson)时，还包括调用方节点进程的日志，按时间排序。

服务器发送：

- `{"type": "meta", "source", "path"}`：每个文件发一次；`source` 是 `server` 或 `creatures`。
- `{"type": "line", "source", "ts", "level", "module", "text"}`：流式发送。
- `{"type": "error", "text"}`。

服务器先回放每个文件最后约 200 行，再推新的行。最近三个节点进程的文件都会跟踪，所以崩掉的进程最后写了什么也能看到。文件写第一行时才创建，在此之前只发 `meta`。开了账号时，服务器日志只发给管理员。

### `WS /ws/daemon/logs`

后台服务器的日志，和 `kt serve logs --follow` 显示的一样：`{"line"}`。查询参数：`lines`（500，最多 5000）、`follow`（true）、`level`（`INFO`）。开了账号时只限管理员。

### `WS /ws/app/update`

用 `POST /api/app/update` 启动的更新的进度。

### `WS /ws/extensions/owner`

扩展包界面背后那个模块的状态变化。

---

## Schema

请求和响应体用到的 Pydantic 模型。

### `SessionStart`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `config_path` | str | 是 | 路径或 `@package/...`。 |
| `llm` | str \| None | 否 | 配置里的模型。 |
| `pwd` | str \| None | 否 | 工作目录；不给用服务器的 `workdir`。 |
| `name` | str \| None | 否 | |
| `on_node` | str \| None | 否 | 机器；不给就是服务器本机。 |
| `name_suggested` | bool | 否 | `false`。`name` 是客户端起的，不是用户输入的。 |
| `watched` | bool | 否 | `false`。有人在看这个对话，可以向这个人提问。 |

### `CreatureAdd`

用 `config_path` 或 `config_yaml` 说明这是一只什么生物。

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `name` | str | 是 | |
| `config_path` | str \| None | 否 | |
| `config_yaml` | str \| None | 否 | 配置内容本身。 |
| `llm` | str | 否 | `""`。换掉配置里的模型，写 `provider/name`。 |
| `listen_channels` | list[str] | 否 | `[]` |
| `send_channels` | list[str] | 否 | `[]` |
| `watched` | bool | 否 | `false`。有人在看这个对话，可以向这个人提问。 |

### `ChannelAdd`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `name` | str | 是 | |
| `channel_type` | str | 否 | 为兼容旧版仍接受，但会忽略（频道都是广播） |
| `description` | str | 否 | `""` |

### `ChannelSend`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `sender` | str | 否 | `"human"` |
| `reply_to` | `str \| None` | 否 | `null` |
| `message_id` | str | 否 | `""` |

### `WireChannel`

| 字段 | 类型 | 必填 |
|---|---|---|
| `channel` | str | 是 |
| `direction` | `"listen" \| "send"` | 是 |

### `AgentChat`

| 字段 | 类型 | 必填 |
|---|---|---|
| `message` | str \| None | 否 |
| `content` | list[ContentPartPayload] \| None | 否 |

`message` 和 `content` 至少要给一个。

### `MessageEdit`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `content` | `str \| list[ContentPartPayload]` | 是 | |
| `turn_index` | int \| None | 否 | |
| `user_position` | int \| None | 否 | |
| `target` | object \| None | 否 | 已保存的那条消息，光靠序号不够时用。 |
| `branch_view` | dict \| None | 否 | 每一轮选中的分支。 |
| `request_id` | str \| None | 否 | 同一个 id 只执行一次。 |
| `on_busy` | `"reject" \| "clear"` | 否 | `"reject"` |

### `SlashCommand`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `command` | str | 是 | |
| `args` | str | 否 | `""` |
| `language` | str | 否 | `"en"` |

内置命令用 `language` 指定的语言回答：`en`、`zh-TW`、`zh-CN`、`ja`、`de` 或 `ko`。其他值按英文处理。

### `ModelSwitch`

| 字段 | 类型 | 必填 |
|---|---|---|
| `model` | str | 是 |

### `FileWrite`

| 字段 | 类型 | 必填 |
|---|---|---|
| `path` | str | 是 |
| `content` | str | 是 |

### `FileRename`

| 字段 | 类型 | 必填 |
|---|---|---|
| `old_path` | str | 是 |
| `new_path` | str | 是 |

### `FileDelete`

| 字段 | 类型 | 必填 |
|---|---|---|
| `path` | str | 是 |

### `FileMkdir`

| 字段 | 类型 | 必填 |
|---|---|---|
| `path` | str | 是 |

### Content parts

`ContentPartPayload` 是 `TextPartPayload`、`ImagePartPayload`、`FilePartPayload` 三者的可区分联合类型。

**`TextPartPayload`**

| 字段 | 类型 | 必填 |
|---|---|---|
| `type` | `"text"` | 是 |
| `text` | str | 是 |

**`ImageUrlPayload`**

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `url` | str | 是 | |
| `detail` | `"auto" \| "low" \| "high"` | 否 | `"low"` |

**`ContentMetaPayload`**

| 字段 | 类型 | 必填 |
|---|---|---|
| `source_type` | str \| None | 否 |
| `source_name` | str \| None | 否 |

**`ImagePartPayload`**

| 字段 | 类型 | 必填 |
|---|---|---|
| `type` | `"image_url"` | 是 |
| `image_url` | ImageUrlPayload | 是 |
| `meta` | ContentMetaPayload \| None | 否 |

**`FilePayload`**

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `path` | str \| None | 否 | |
| `name` | str \| None | 否 | |
| `content` | str \| None | 否 | |
| `mime` | str \| None | 否 | |
| `data_base64` | str \| None | 否 | |
| `encoding` | `"utf-8" \| "base64" \| None` | 否 | |
| `is_inline` | bool | 否 | `False` |

**`FilePartPayload`**

| 字段 | 类型 | 必填 |
|---|---|---|
| `type` | `"file"` | 是 |
| `file` | FilePayload | 是 |

`mime` 为 `application/vnd.kt.pointing+json` 的文件，表示用户在画布上指着的一处。它的 `content` 是 JSON 对象 `{"pearl_id", "title", "kind", "version", "place": {"element", "text", "lines": [from, to], "box": [left, top, right, bottom], "of"}}`；`place` 的字段都可以省略，`box` 是占 `of` 所指对象（`page`、`canvas`、`img` 或 `video`）宽和高的比例（0 到 1）。

同一类 part 放在消息最前面时，表示这条消息在回复聊天里更早的哪一条：`{"target": "message", "by": "creature"|"user", "turn", "text", "chosen", "name", "files", "tools", "after"}`。`text` 是那条消息的开头（160 个字符就够），带 `chosen: true` 时则是其中指的那一段。除了 `target` 和 `by` 都可省略：`name` 是写它的另一个人，`files` 和 `tools` 写出一条没有文字的消息里有什么，`after` 是它前面那条用户消息的开头。模型读到的是由这些拼成的一行。

### `ScratchpadPatch`

| 字段 | 类型 | 必填 |
|---|---|---|
| `updates` | dict[str, str \| None] | 是 |

值为 `null` 表示删除这个键。

### `ApiKeyRequest`

| 字段 | 类型 | 必填 |
|---|---|---|
| `provider` | str | 是 |
| `key` | str | 是 |

### `ProfileRequest`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `name` | str | 是 | |
| `model` | str | 是 | |
| `provider` | str | 否 | `""` |
| `create_only` | bool | 否 | `false`：同名的预设会被覆盖 |
| `catalog_model_id` | str \| None | 否 | 用 `create_only` 保存探测到的模型时，它原本的模型 ID |
| `max_context` | int | 否 | `128000` |
| `max_output` | int | 否 | `16384` |
| `context_window` | int \| None | 否 | |
| `temperature` | float \| None | 否 | |
| `reasoning_effort` | str | 否 | `""` |
| `service_tier` | str | 否 | `""` |
| `extra_body` | dict \| None | 否 | |
| `provider_native_tools` | list[str] \| None | 否 | |
| `api_dialect` | str \| None | 否 | 没写：保留已保存的值；`null` 或 `""`：不单独指定 |
| `variation_groups` | dict | 否 | `{}` |
| `context_aliases` | dict[str, int] | 否 | `{}` |
| `background` | bool \| None | 否 | `null`：保留已保存的值 |
| `takes` | list[str] \| None | 否 | 除了文字，模型还能收什么；`null`：由 KT 自己判断；没写：保留已保存的值 |
| `price` | dict \| None | 否 | 每百万 Token 多少美元（`input`、`output`、`cached`、`cache_write`）；`null`：用 KT 知道的价格；没写：保留已保存的值 |

### `BackendRequest`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `name` | str | 是 | |
| `backend_type` | str | 否 | `"openai"` |
| `base_url` | str | 否 | `""` |
| `api_key_env` | str 或 null | 否 | `null`：保留已保存的值，`backend_type` 变了除外 |
| `provider_name` | str | 否 | `""` |
| `provider_native_tools` | list[str] | 否 | `[]` |
| `api_dialect` | str \| None | 否 | 没写：保留已保存的值；`null` 或 `""`：不单独指定 |
| `parallel` | bool \| None | 否 | `null`：保留已保存的值 |

### `DefaultModelRequest`

| 字段 | 类型 | 必填 |
|---|---|---|
| `name` | str | 是 |

### `UIPrefsUpdateRequest`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `values` | dict[str, Any] | 否 | `{}` |

### `InstallRequest`

| 字段 | 类型 | 必填 |
|---|---|---|
| `url` | str | 是 |
| `name` | str \| None | 否 |

### `UninstallRequest`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `name` | str | 是 | |
| `on_node` | str | 否 | `"_host"`，即主机 |

### `MCPServerRequest`

| 字段 | 类型 | 必填 | 默认值 |
|---|---|---|---|
| `name` | str | 是 | |
| `transport` | `"stdio"` \| `"streamable_http"` \| `"sse"` \| `"http"`（`sse` 的旧名）；其他值返回 `422` | 否 | `"stdio"` |
| `command` | str | 否 | `""` |
| `args` | list[str] | 否 | `[]` |
| `env` | dict[str, str] | 否 | `{}` |
| `url` | str | 否 | `""` |
| `headers` | dict[str, str] | 否 | `{}` |
| `connect_timeout` | float \| None | 否 | `None` |

---

## 事件类型

事件会持久化到 `SessionStore`，并通过 WebSocket 流式发送。每个事件带 `type`、`source`（来源的 Agent 或生物名）和 `ts`（Unix 秒）。

- `text`：流式文本片段。
  - `content: str`。
- `activity: assistant_message_edited`：`post_llm_call` 插件改写了最终的助手消息时发出。
- `activity`：一大类事件，用 `activity_type` 区分，例如 `session_info`、`tool_start`、`tool_done`、`tool_error`、`token_usage`、`subagent_start`、`subagent_done`、`trigger_fired`、`background_result`、`compact_start`、`compact_complete`、`processing_error`。
  - 其他字段随 `activity_type` 而定：`args`、`job_id`、`tools_used`、`result`、`output`、`turns`、`duration`、`task`、`trigger_id`、`event_type`、`channel`、`sender`、`content`、`prompt_tokens`、`completion_tokens`、`total_tokens`、`cached_tokens`、`reasoning_tokens`（只在供应商报告时有）、`round`、`summary`、`messages_compacted`、`notes_chars`（`summary` 末尾有多少字符是记忆里的笔记）、`because`（`idle` 表示生物空闲时做的压缩）、`session_id`、`model`、`agent_name`、`max_context`、`compact_threshold`、`error_type`、`error`、`messages_cleared`、`background`、`subagent`、`tool`、`interrupted`、`final_state`（`error`、`interrupted`、`cancelled` 或 `not_started`）、`waiting_for`、`waiting_for_tool`、`waiting_for_about`、`returns_at`、`refusal`。
  - 模型服务拒绝请求时有 `refusal`：`kind`（`key`、`sign_in`、`credit`、`limit`、`model`、`region`、`context`、`content`、`picture`、`size`、`address`、`busy`、`away` 或 `refused`）、`service`、`provider`、`model`、`said`（服务的原话）、`page`（账号付费的页面）和 `own`（地址是用户自己填的）。空字段不出现。
- `processing_start`、`processing_end`。
- `user_input`：`content: str | list[dict]`。
- `channel_message`：`channel`、`sender`、`content`、`message_id`、`reply_to`、`quote`、`model`、`timestamp`。

## 对话记录的存储

记录文件在 `~/.kohakuterrarium/sessions/` 下，扩展名 `.kohakutr`（旧的 `.kt` 仍然接受）。二进制产物可能放在旁边的 `<session>.artifacts/` 目录里。表结构和继续时怎么读回，见[对话记录持久化](../concepts/impl-notes/session-persistence.md)。

## 给对接方的提醒

- HTTP 的聊天要等完整回答。要流式输出，用聊天 WebSocket。
- 那个 socket 会先发频道里已有的消息，它们带 `"history": true`。
- `/ws/files/{agent_id}` 要求生物有工作目录。
- 终端大小一变就发一帧 `resize`。

## 另见

- 概念：[对话记录持久化](../concepts/impl-notes/session-persistence.md)、[适用范围](../concepts/boundaries.md)。
- 指南：[从 Python 使用](../guides/programmatic-usage.md)、[认识界面](../guides/interface.md)、[对话与继续](../guides/sessions.md)。
- 参考：[命令行参考](cli.md)、[Python API](python.md)、[配置文件参考](configuration.md)。

