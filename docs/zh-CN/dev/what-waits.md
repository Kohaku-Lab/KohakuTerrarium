---
title: 等用户处理的事
summary: 所有“有问题还没回答”的标记读的是同一份状态：每个标记什么时候出现、什么时候消失。
tags:
  - dev
  - attention
---

<a id="什么在等用户"></a>

# 等用户处理的事

这些情况都在等用户：生物在某次调用前先问；生物用 `ask` 工具提问；生物有一个停下来、要人决定的 Drive；KT 重启打断了它的一轮，而它不会自己接着做。很多地方会显示这些。它们读的都是同一份状态，所以在一处回答，其他地方也跟着清掉。

## 状态

1. **状态在生物身上。** `WidgetService.open_asks()` 是它正停下来等的那些事的 id，`QuestionDesk.listed` 是所有还没回答的问题，也包括生物不停下、继续干活的那些。问题也在这里结束：在任何地方被回答、被撤回或被替换、超时、被“所有对话都不再问”放行，或者生物没了。
2. **引擎把变化报出来。** `Creature._turn_changed` 比对所有未了结事项的 id，每次变化发一个 `CREATURE_TURN` 事件。`SessionNews`（`studio/node/sessions/news.py`）从服务器自己的进程、节点进程和每台 worker 收这个事件，机器离线或回来时它也知道。
3. **服务器汇总成一份列表。** `GET /api/sessions/open` 对每个对话给出 `waiting`、`asks`、`questions`、`stopped_drives` 和 `cut_off`，以及它们的总数 `to_decide`。KT 外部的 Agent 不在任何对话里提的问题，在 `GET /api/symbionts` 里。一个问题在任何地方都是同一个 id。
4. **`/ws/changes` 通知它变了**（`open_sessions`、`symbionts`），每秒最多两次。没有引擎事件会报告的变化（共生者的问题、在休眠的对话里被回绝的问题），用 `tell_asked(service)` 通知。为离线机器暂存的回答，以及撤回这个回答，也会以 `held` 这一类通知出去：打开着的聊天会重新读取暂存的内容。

`to_decide` 只在一处计算：`studio/persistence/listed/waiting.py`。`kt` 的列表和 `/resume` 显示的是这台电脑上各服务器给的数字；没有任何服务器列出的对话，则按记录文件里的内容算（`to_decide_in_files`）。

客户端收到通知才去读列表；只有连接断了时，才按自己的节拍去读。

<a id="各处"></a>

## 出现在哪些地方

网页上全部读 `useWaiting()`（`features/waiting/useWaiting.js`）：服务器的列表，其中本页面正在跟着的那些聊天，用聊天里的问题替换掉列表里对应的行。在这个页面回答，立刻生效。

侧栏、pill、标题和图标数的是**别处**的事：挡住当前画面上那个对话的问题，就在那里问，所以用户正看着这个窗口时，它们不把它算进去。对话“在画面上”，指它开在自己的标签页里，或者某个页面正显示它的聊天记录，并用 `useShowsSession`（`features/waiting/shownBeside.js`）声明了这一点；Studio 对饲育员、试用和比较的两边就是这么做的。这类对话的行点开后进到 Studio 里那只生物的页面。

Studio 替你保管的对话，按它在做的那只生物称呼，而不是按饲育员：服务器把名字写进那一行的 `called`（`{"keeper": "tea-friend"}`）和 `title`（`api/routes/persistence/lists/kept.py` 里的 `call_by_creature`）；生物还没起名时，用愿望的第一行。`who` 和 `creature` 仍是对话自己用的名字；各处显示 `shownWho(item)`，通知用 `Item.called`。

比较的两边名字相同，所以它们的行还带 `generation`（`{"id", "at", "by", "why", "now"}`），每个地方都像比较页面那样标明是哪一边在问：“现在 · 缘由”或“13:25 · 缘由”（`generationText`、`Item.side`，ktui 里是 `generation_line`）。ktui 直接在用户所在的地方问 Studio 的问题，再把回答发到对应的对话；在休眠的饲育员或试用，由 `raising.load_saved` 把它连同 Studio 给它的一切加载起来。停下的 Drive 要进它所在的对话里决定。

| 位置 | 读什么 | 什么时候出现 | 什么时候消失 |
|---|---|---|---|
| 聊天里的卡片 | 聊天的 socket：`widget`、`widget_close` | 提问时；重新加载后从记录的事件里恢复 | 一直留着，写明是怎么结束的 |
| 输入框上方的 dock、生物条、手机输入框的文件夹 | `useWaiting` | 有问题而卡片不在画面上时 | 问题结束时 |
| 侧栏、pill、首页、历史、标签页、手机上的列表 | `useWaiting` | 任何对话里有问题时，休眠的也算 | 问题结束时 |
| 关系图（卡片、分组、顶部按钮）和实验室 | `useWaiting`，叠在 `features/graph/store/live.js` 之上 | 有生物为它停下来等时 | 问题结束时 |
| 页面标题和图标、托盘、VS Code 状态栏 | `useWaiting().count` | 问题不在用户眼前的画面上时 | 问题结束时 |
| 页面通知 | `useWaiting`，经过 `features/waiting/notices.js` | 用户不在页面上时，每个问题一次；断线后随历史一起到达的问题也算 | 问题结束或被打开时 |
| Web push（KT 页面关着） | 同一份列表，`api/push/watch.py` | 那台设备上没有 KT 页面在前台时 | 问题结束 2 秒后，一条消息把它收走 |
| Android 应用的通知 | 同一份列表，`api/push/`：消息带 `ask`，里面是选项和回答要送到哪里 | 和 Web push 一样；手机上的 KT 直接调用，`api/push/in_app.py` | 一样；在通知上的回答送到 `POST /api/sessions/saved/{name}/questions/{id}/answer`，睡着的会话会被叫醒。先到的回答算数，后到的得到 `over` |
| Android 应用的小组件 | `GET /api/push/now` | 每次有通知时，以及每半小时 | 下次读取时 |
| ktui：卡片和队列 | 聊天 socket；`kt run` 时直接读引擎 | 提问时 | 问题结束时；那一行写明是怎么结束的 |
| ktui：其他对话、标题 | 同一份列表，`terminal/ktui/asked/` | 连接到服务器的 ktui 里；Gems 留给自己的问题只出现在它自己的列表里 | 问题结束时 |
| `kt gems` | 执行命令时读 `gems/view.py::questions` | 某个 Gems 的问题还没回答时 | 问题结束时 |
| 带问题的 Gems 结果：它的响铃、Discord、Telegram | `Results`，每条带着对应问题的 id | 允许响铃时 | 问题一结束就算看过了；还没响过的不再发。聊天软件里的消息和其他消息一样留着 |
| KT 外部的 Agent（`kt-link`、`kt mcp-serve`） | 调用时读引擎里的 `open_questions_of` | 它来查看，或在等新消息时 | 回答晚了，会被告知问题已经结束 |
| Studio，一次试用的两边 | 试用的引擎，看得见时每 2 秒读一次 | 生物停下来等时 | 问题结束时 |

<a id="状态的界限"></a>

## 按下去算的是看到的那一题

回答之后那张卡片会离开，下一张可能正好落在同一个位置。所以问题的按键要在原地待满 `SETTLE_MS`（450 毫秒，
`state/waiting/useSettledTap.js`）才接受按下：比连按两下久，比有意按的两下之间短。按键刚出现、被别的东西推开一个按键的高度，或有别的问题离开时，
重新计时；用户自己滚动不算，只是回答了一题也不算。这段时间按键看起来比较淡，一直按住的键也只回答一次。有这种按键的卡片、
面板和行都用 `useSettledTap(el)`：`el` 是按键的 ref，`guard(fn)` 送出回答，`ready` 决定外观。

## 这份状态的边界

- **隐藏的页面**只有在页面之外还要显示东西时（标题、图标、托盘、通知）才保留连接，而且只听上面两份列表（`platform/ws/serverChanges/feed.js` 里的 `hearHidden`）。服务器在有变化时为它读一次，没变化时每 32 秒读一次。手机会让隐藏的页面休眠，这时由 web push 顶上。
- **离线的机器**没有引擎可问，它的问题从对话记录的副本里读（`studio/attach/asked_away.py`），并用 `away_at` 标出是哪台机器。它们和别的问题一样被列出、计数、通知，每个地方都会说明这台机器回来后才能收到回答。回答由主机暂存（`studio/attach/held_inputs.py`）；从这时起这个问题不再等任何人，回答被撤回时又重新出现。要被停止的、或已经在另一台机器上继续的，什么都不问。
- **停止的对话**保留它没回答的问题，回答它会把对话带回来。生物被移除时，它的问题一起带走。
- **节点进程在休眠或正在启动的账号**（`OwnDirectory.is_current` 为 false），列表按它各个对话的记录文件来列（`api/routes/persistence/lists/without_process.py`），所以这期间回绝掉的问题不会再列出来。
- **KT 重启后**，`ask` 没回答的问题会从记录里恢复。权限确认属于被打断的那次调用，跟着一起没了。
- “**所有对话都不再问**”在一个进程里点了，节点进程一秒内跟上（`studio/node/process.py`），每台 worker 也一样（`studio/sessions/cluster/host_settings.py`）。

- **被重启打断的一轮**（崩溃、更新、节点进程结束），只有 KT 不会自己接着做时才算在等。KT 是被通知结束的，它就会自己接着做，崩溃之后一律不会（`studio/sessions/live/run_classes.py` 里的 `left_in_order`）。Drive 开始的一轮，要等确定 Drive 不会再交一次这件工作，才算在等。`cut_off` 每次重启一条，`{id, creatures, at, crashed, unexpected}`：一个团队占一行，`id` 指的是那次重启，所以在每个对话里都相同。`crashed` 表示只有节点进程结束了、服务器还在；服务器当时就把这一点记进 live 列表（`studio/sessions/live/after_start.py` 里的 `crashed`），之后各处写的就是“运行生物的进程退出时中断”，而不是“KT 重启时中断”。`unexpected` 表示整个 KT 没有被通知就结束了，写的是“KT 意外退出时中断”。通知按 id 发：一次重启一条，带上对话数量。`POST /api/sessions/{session_id}/go-on` 让它们全部接着做，帮手排在等它的生物前面。接着做了、来了下一条消息，或生物被停止，这件事就结束。记录文件里的运行记录保存着它（`session/run_state.py` 里的 `cut_by`），所以休眠的对话也还有；哪些算数由 `studio/persistence/listed/waiting.py` 决定。手动关闭的对话在重新打开之前没有这一项；由用户打开，或由 KT 重新载入（别处来的对话按“全部使用”）之后，照旧在等，`id` 不变。KT 结束时没开着的对话，以及 Studio 和 Gems 保管的对话，都没有这一项。

<a id="新的位置"></a>

## 新增一个显示位置

网页上读 `useWaiting()`，别处读打开中对话的列表。不要根据一轮的状态自己数，也不要开定时器。在引擎之外向用户提问的东西，提问开始和结束时都要调用 `tell_asked`。
