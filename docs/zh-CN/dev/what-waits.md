---
title: 什么在等用户
summary: 每一个“有问题没回答”的标记都读同一份状态：各处何时出现、何时消失。
tags:
  - dev
  - attention
---

# 什么在等用户

生物在调用之前会先问，会用 `ask` 工具提问，或者有一个停下来、需要决定的 Drive。很多地方会显示这件事。它们都读
同一份状态，所以在一处回答，其他各处也会清掉。

## 状态

1. **状态在生物那里。** `WidgetService.open_asks()` 有它停下来等的所有 id，`QuestionDesk.listed` 有每一个还没回答的
   问题，包括生物自己继续往下做的那些。问题也在这里结束：在任何地方回答、被收回或换成新版本、时间到了、
   “永不再问”放行，或者生物没了。
2. **引擎会说出来。** `Creature._turn_changed` 比较所有未回答的 id，每次变化都是一个 `CREATURE_TURN` 事件。
   `SessionNews`（`studio/node/sessions/news.py`）从服务器自己的进程、节点进程和每一台工作机器听到它，
   机器离开或回来时也会听到。
3. **服务器有一份列表。** `GET /api/sessions/open` 为每个会话给出 `waiting`、`asks`、`questions`、`stopped_drives`、`cut_off`，
   以及总数 `to_decide`。KT 外面的 Agent 不在任何会话里问的，在 `GET /api/symbionts`。一个问题在各处的 id 都一样。
4. **`/ws/changes` 说它变了**（`open_sessions`、`symbionts`），一秒最多两次。没有引擎事件的（共生者的问题、在睡着的
   会话里回绝的问题）用 `tell_asked(service)` 说。为不在的机器保存的回答，或把它收回，另外以 `held` 这一类说出：打开着的聊天
   会重新读取保存着的内容。

`to_decide` 只在一处计算：`studio/persistence/listed/waiting.py`。`kt` 的列表和 `/resume` 显示这台电脑上的服务器给的数字；
没有服务器列出的会话，则按文件来算（`to_decide_in_files`）。

客户端听到了才读列表；只有连不上时，才按自己的节拍读。

## 各处

网页上全部读 `useWaiting()`（`features/waiting/useWaiting.js`）：服务器的列表，加上这个页面正在跟随的聊天里的
问题，后者取代列表里的那几行。在这里回答，马上就算数。

侧栏、浮标、标题和图标数的是**别处**的：让画面上的会话停下来的问题，就在那里问，用户在这个窗口时不算进去。会话在画面上，
指的是它的标签页开着，或者一个显示它的对话的页面用 `useShowsSession`（`features/waiting/shownBeside.js`）说了出来；Studio 的饲育员、
试用和比较的左右两边都是这样。这种会话的那一行会带到 Studio 里那个生物的页面。

Studio 的会话以它所做的生物称呼，不叫饲育员：服务器把名字写进那一行的 `called`（`{"keeper": "tea-friend"}`）和
`title`（`api/routes/persistence/lists/kept.py` 的 `call_by_creature`），生物还没有名字时用愿望的第一行。`who` 和 `creature` 仍是会话里的名称；
画面各处显示 `shownWho(item)`，通知用 `Item.called`。

比较的两边名字相同，所以它们的行另有 `generation`（`{"id", "at", "by", "why", "now"}`），各处都写明是哪一代在问，写法和比较的页面一样：
“现在 · 缘由”或“13:25 · 缘由”（`generationText`、`Item.side`，ktui 是 `generation_line`）。ktui 就在用户所在的地方问 Studio 的问题，
再把回答送到那个会话；没有在运行的饲育员或试用由 `raising.load_saved` 载入，Studio 给它的东西都在。停下来的 Drive 到它的会话里决定。

| 位置 | 读什么 | 何时出现 | 何时消失 |
|---|---|---|---|
| 聊天里的卡片 | 聊天的 socket：`widget`、`widget_close` | 提问时；重新加载后从记录的事件来 | 留着，并写明是怎么结束的 |
| 输入框上方的停靠栏、生物条 | `useWaiting` | 有问题而卡片不在画面上时 | 问题结束时 |
| 侧栏、浮标、首页、历史、标签页、手机上的列表 | `useWaiting` | 任何会话，包括睡着的 | 问题结束时 |
| 图（卡片、分组、顶上的按钮）和实验室 | `useWaiting`，经过 `features/graph/store/live.js` | 生物停下来等的时候 | 问题结束时 |
| 页面的标题和图标、托盘、VS Code 状态栏 | `useWaiting().count` | 问题不在用户眼前的画面上时 | 问题结束时 |
| 页面的通知 | `useWaiting`，经过 `features/waiting/notices.js` | 用户不在页面上时，每个问题一次；断线后随历史记录到来的也算 | 问题结束或被打开时 |
| 网页推送（KT 关着） | 同一份列表，`api/push/watch.py` | 那台设备上没有页面在最前面时 | 问题结束 2 秒后，一条消息把它收走 |
| ktui：卡片和队列 | 聊天的 socket；`kt run` 时是引擎本身 | 提问时 | 问题结束时；那一行写明是怎么结束的 |
| ktui：其他会话、标题 | 同一份列表，`terminal/ktui/asked/` | 连到服务器的 ktui；Gems 自己留着的在它自己的列表里 | 问题结束时 |
| `kt gems` | 调用时读 `gems/view.py::questions` | Gems 的问题还没回答时 | 问题结束时 |
| 带着问题的 Gems 结果：响铃、Discord、Telegram | `Results`，每条都有它的问题的 id | 可以响的时候 | 问题结束就算看过；还没响的不再发出。聊天软件里的消息会留着，和其他消息一样 |
| KT 外面的 Agent（`kt-link`、`kt mcp-serve`） | 调用时读引擎里的 `open_questions_of` | 它查看或等消息时 | 回答晚了会被告知问题已经结束 |
| Studio 试用的左右两边 | 试用的引擎，看得见时每 2 秒 | 生物停下来等的时候 | 问题结束时 |

## 状态的界限

- **藏起来的页面**只有在自己外面还显示着什么（标题、图标、托盘、通知）时才留着连接，而且只听上面两份列表
  （`platform/ws/serverChanges/feed.js` 的 `hearHidden`）。服务器有消息时为它读，没有时每 32 秒读一次。手机会让藏起来的页面睡着，
  由网页推送代替。
- **不在的机器**没有引擎可问，所以它的问题从会话的副本里读（`studio/attach/asked_away.py`），并以 `away_at` 写明机器。
  它们和别的一样列出、计数、通知，每一处都会说明机器回来时才听到回答。回答由主机保存
  （`studio/attach/held_inputs.py`）；从那时起这个问题不再等谁，收回回答后又会出现。将被停止的、已在别的机器上继续的，
  什么都不问。
- **停止的会话**保留它还没回答的问题，回答会把会话带回来。被移除的生物会把它的问题一起带走。
- **节点进程睡着或正在启动的账号**（`OwnDirectory.is_current` 为 false），列表按会话的文件来写
  （`api/routes/persistence/lists/without_process.py`），所以这期间回绝的问题不会再列出来。
- **KT 重启之后**，`ask` 的未回答问题会从会话里回来。许可属于被中断的那次调用，跟着它一起没了。
- **“永不再问”**在一个进程里选了，节点进程一秒内会跟上（`studio/node/process.py`），每台工作机器也是（`studio/sessions/cluster/host_settings.py`）。

- **被重启中断的轮次**（崩溃、更新、节点进程结束），只有 KT 不会自己接着做时才算在等。正常结束之后会自己接着做，崩溃之后一律不会（`studio/sessions/live/run_classes.py` 的 `left_in_order`）。`cut_off` 每次重启一条，
  `{id, creatures, at, crashed}`：一个团队是一行，`id` 指的是那次重启，所以在每个会话里都一样。`crashed` 表示只有节点进程结束了，
  服务器还在；服务器当下就记在 live 列表里（`studio/sessions/live/after_start.py` 的 `crashed`），每一处于是写“运行生物的进程结束了”，
  而不是“KT 重启了”。通知按 id 来：一次重启一条，
  写明有几个会话。`POST /api/sessions/{session_id}/go-on` 让它们全部接着做，被生出来的先于等它的。接着做了、有了下一条消息
  或生物被停止时就结束。文件里的运行记录保存着它（`session/run_state.py` 的 `cut_by`），所以睡着的会话也还有；哪些算数由
  `studio/persistence/listed/waiting.py` 决定。手动停止的、KT 结束时没有开着的，以及 Studio 和 Gems 保管的会话都没有。

## 新的位置

网页上读 `useWaiting()`，其他地方读打开的会话的列表。不要从回合的状态自己数，也不要开定时器。在引擎之外问用户的，
在开始和结束时都要调用 `tell_asked`。
