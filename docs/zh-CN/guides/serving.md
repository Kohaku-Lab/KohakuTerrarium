---
title: 服务化部署 (Serving)
summary: " `kt serve` 提供 HTTP API + WebSocket + Web dashboard，另外还有 `kt app` 提供原生桌面版。"
tags:
 - guides
 - serving
 - http
---

# 服务化部署 (Serving)

给想执行 KohakuTerrarium Web UI、桌面 app，或长时间常驻 daemon 的读者。

共有三个指令：`kt web`（前景 Web 服务器）、`kt app`（通过 pywebview 开桌面视窗）、`kt serve`（分离式 daemon）。它们共用同一个 FastAPI 后端与 Vue 前端；差别在生命周期与传输方式。

概念先读：[agent 作为 Python 物件](../concepts/python-native/agent-as-python-object.md)。serving 这层本质上只是核心 runtime 的另一个 consumer。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行 |
|---|---|---|
| 启动、停止、查看服务器 | | `kt serve start`、`stop`、`restart`、`status` |
| 选择地址与端口 | | `kt serve start` 与 `kt web` 的 `--host`、`--port` |
| 看日志 | 会话的 **调试** 页 | `kt serve logs` |
| 登录时自动启动 | 设置 → **启动** → **登录时启动**，用手机也可以 | `kt serve at-login on` |
| 开机时自动启动 (Linux) | | `kt service install` |
| 从其他设备使用 | 设置 → **在外面使用** | `kt serve tunnel` |
| [让生物在服务器里运行，而不是自己的进程](#让生物在自己的进程里运行) | 设置 → **生物运行** → **生物在哪里运行** | `kt config node set process same` |
| 有自己的进程时：重新启动生物，页面不受影响 | 设置 → **生物运行** → **重新启动生物** | |

## 我该用哪一个？

| Surface | Lifecycle | 使用时机 |
|---|---|---|
| `kt web` | 前景执行；Ctrl+C 即结束 | 你想在本地浏览器打开 `http://127.0.0.1:8001`。 |
| `kt app` | 自己的窗口；关闭就结束，除非里面住着 [Gems](gems.md) | 想把 KT 当成应用，而不是浏览器标签页。 |
| `kt serve` | 分离式 daemon；关掉终端机后仍存活 | 长时间工作的 agent、SSH 工作、远端主机、持久化流程。 |

三者都使用相同的 API 与前端。请依生命周期需求选择。

## `kt web`

```bash
kt web
kt web --host 0.0.0.0 --port 9000
kt web --dev
kt web --log-level DEBUG
```

- 默认 host 是 `127.0.0.1`，port 是 `8001`（被占用时用下一个空着的）。
- `--dev` 不需要先 build 前端；HMR 请另外执行 `npm run dev --prefix src/kohakuterrarium-frontend`。[从其他设备使用](use-from-outside.md)时，看到的是最后一次 build 的页面，所以开放之前先 build 一次。
- 会一直跑到你按 Ctrl+C。

从源码运行时，要先 build 好网页，`kt web` 才能启动：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

若是从 PyPI 安装，通常已经内含 build 好的资产。

## `kt app`

```bash
kt app
kt app --port 8002
```

它会打开桌面窗口，带着自己的服务器，终端可以继续使用。窗口由 `pywebview` 画出；用 pip 或源码安装时，它在 `desktop` 这个 extra 里：`pip install "kohakuterrarium[desktop]"`。

关闭窗口后，服务器也会一起停止。里面住着 Gems 时，KT 会在没有窗口的情况下继续运行，见[桌面应用](desktop-app.md#kt-app-与-gems)。

## `kt serve`

```bash
kt serve start                  # 分离式 daemon
kt serve start --host 0.0.0.0 --port 8001 --dev --log-level INFO
kt serve status                 # 是否在运行、地址、进程编号
kt serve logs --follow          # 持续 tail daemon log
kt serve logs --lines 200
kt serve stop                   # 有序结束，30 秒后强制结束
kt serve stop --timeout 60       # 给它更多时间
kt serve restart                # 先 stop，再用同样的选项 start
kt serve at-login on            # 登录时自动启动；默认关闭
```

`stop` 和 `restart` 会让服务器保存会话，并结束它们正在运行的东西。有生物在工作时，命令会写出它们的名字。超过 `--timeout` 秒，服务器不管在做什么都会被结束。原来在运行的会话会在下次启动时回来，回合进行到一半的生物会继续做完。

状态档（设置了 `KT_CONFIG_DIR` 时位于该目录下；`--home-dir` 只移动服务器的数据，不移动这些文件）：

```
~/.kohakuterrarium/run/web.pid    # process id
~/.kohakuterrarium/run/web.json   # 进程标识、url、host、port、started_at、git commit、version
~/.kohakuterrarium/run/web.log    # stdout + stderr
```

如果这些文件是已经结束的 server 留下的 (例如崩溃或重新开机之后)，`kt serve status` 会说上一个服务器没有收尾就结束了。`kt serve start`、`stop` 和 `restart` 会清理它们。

这时系统可能已经把旧的 process id 分配给别的程序。`kt serve` 会比对进程的创建时间，不会结束不是自己 server 的程序。无法判断时，`status` 会回报 `unknown`，`stop`、`start` 和 `restart` 则不动那个进程，只印出它的 id 和手动结束它的命令。

### Dev daemon

```bash
kt serve start --dev
npm run dev --prefix src/kohakuterrarium-frontend
```

前端 HMR 会打到 daemon API，而 daemon 又能在终端机关闭后继续存活；两者就能同时兼得。

## 什么时候适合用 daemon

- SSH session 常常断线：用 `kt serve start` 跑著，再通过 `ssh -L 8001:localhost:8001` 重连。
- 远端机器上，你不想一直保留一个开著的终端机。
- 长期监控型 agent，不该因为终端机消失就被杀掉。
- 多个用户要连同一个实例（请先开启登录，见[身份验证](authentication.md)，再绑 `--host 0.0.0.0`）。

## API 本身

三种 surface 暴露的都是同一个 FastAPI app：

- REST endpoints：`/api/sessions`、`/api/catalog`、`/api/projects`、`/api/files`、`/api/settings`
- WebSocket endpoints：用于串流聊天、观察频道、tail log

完整端点列表请看：[参考 / HTTP API](../reference/http.md)。

## 服务器停止响应时

服务器里的所有会话共用一个事件循环，所以一段不让出控制权的代码会卡住所有会话。服务器进程（`kt web`、`kt serve`、`kt app`、lab worker）会监视自己的事件循环。循环超过 500 毫秒没有响应时，会向该进程在 `~/.kohakuterrarium/logs/` 里自己的日志文件和服务器的 stderr（`kt serve logs`）写一条警告：

```
Event loop is not responding [loop_stack=... > my_tools/scan.py:31:_execute, stalled_ms=530, gc_pause_ms=0, busy_threads=kt-io_2: kohakuterrarium/session/history/replay.py:312:dedupe_adjacent_duplicate_events, stalls_not_logged=0]
```

- `loop_stack`：循环卡在哪里，最后一项是正在运行的代码。
- `busy_threads`：其他正在运行的线程。它们大量占用 CPU 时会拖慢循环。
- `gc_pause_ms`：卡顿期间最长的一次垃圾回收。
- `stalls_not_logged`：上一条日志之后没有记录的卡顿次数。

持续的卡顿每 10 秒再记录一次，`Event loop responds again` 给出总时长。`Event loop did not respond for a while` 表示监视线程也被停住了：垃圾回收、一直占用解释器锁的 C 代码调用，或者机器曾经休眠。此时造成卡顿的代码可能已经执行完了。

日志只包含文件名、行号、函数名、线程名和时长，不包含消息、参数或密钥。报告服务器卡死的问题时，请附上这些日志。

`KT_LOOP_STALL_MS` 设置阈值（`0` 表示关闭），`KT_LOOP_STALL_LOG_SECONDS` 设置两条日志之间的最短间隔。监视约占用一个 CPU 核心的 0.2%。

## 让生物在自己的进程里运行

服务器只负责页面，每个账号的生物在旁边的一个进程里运行；设置 [`node.process: same`](../reference/configuration.md#节点进程-nodejson) 则全部放在服务器里：

- **它很忙。**生物卡住进程超过 3 秒时显示为忙碌。列表显示最后知道的内容，消息在那一步做完后才读。
- **它结束了。** KT 会重新启动它并打开它的会话。被中断的回合会标出来，只有按下**继续**（或发送消息）才会接着做。排在它后面的消息会发送。还在启动的会话会带着启动时的设置回来；如果启动还没进行到生物那一步，就什么都不留下。
- **同一个会话在工作、启动或打开时它连续结束三次。** 那个会话保持关闭，直到你打开它，还在排队的消息那时标示为**未发送**；其他会话会回来。
- **十分钟内结束三次，而找不到这样的会话。** 它会停下来，KT 在 10 分钟后再启动它，之后隔一小时，接着每小时一次，直到它能运行满十分钟。页面会写出下次再试的时间；按**重新启动**就立刻再试。已保存的会话仍在列表里，服务器的日志会写出进程每次结束时在做什么，例如正在带回哪个会话或哪个 Gems。
- **你重新启动它**：设置 → 生物运行 → 重新启动生物。页面不受影响，正在工作的生物会自己接着做，和服务器重新启动之后一样。

有[账号](authentication.md)时，账号的进程 15 分钟没有人需要就会结束（[`idle_minutes`](../reference/configuration.md#节点进程-nodejson)），把内存让出来。账号的下一个页面或请求会再启动它，会话和之前一样。只要里面有事在进行，或有什么可能自己醒来，它就不会结束：

- 这个账号打开的页面、终端或已连接的机器
- 正在工作的生物、还在运行的任务、等待中的消息或上下文压缩
- Gems（休息中的也算），或受邀的 KT 外部 agent
- 进行中、等待中或受阻的 Drive
- 触发器，例如定时器（只有频道不算），或包提供的输入，例如聊天软件
- 打开的浏览器、已连接的 MCP 服务器，或包启动的任务
- 没有保存的会话
- 用 `keeps_awake()` 表示需要的插件

服务器和这个进程各写一个日志文件，位于 `~/.kohakuterrarium/logs/`；进程结束时的退出码在服务器的那个里。日志视图（会话的调试页）按时间一起显示两者，也可以只看其中一个。旧的日志文件[在 30 天后删除](../reference/configuration.md#日志文件-logsjson)。

## 疑难排解

- **`kt web` 说找不到 `web_dist`。** 请先做上面的 build，或用 `kt web --dev` 并另外执行 `npm run dev --prefix src/kohakuterrarium-frontend`。
- **`kt serve status` 说上一个服务器没有收尾就结束了**。 它来不及清理 (崩溃、`kill -9`、重新开机)。再跑一次 `kt serve start`，它会删除旧文件。
- **`kt serve status` 说无法确定服务器是否在运行**。 记录的 process id 正在使用中，但 `kt serve` 无法判断那是不是它的 server。照印出的信息处理：是 server 就手动结束它，不是就删除 `~/.kohakuterrarium/run/web.json`。
- **port 8001 被占用。** `kt web` 与 `kt serve` 会用下一个空着的 port，并打印网址。要自己选就用 `--port`。
- **`kt web` 没有自动打开浏览器**。 它只会打印 URL，请自己打开。
- **从另一台主机连不到 daemon**。 你绑的是 `127.0.0.1`。请先设置登录（见[身份验证](authentication.md)），再用 `--host 0.0.0.0` 重启。启动信息会列出其他设备可用的地址；未设置登录时会警告：能连到服务器的任何人都能在这台电脑上执行命令。
- **`kt app` 没有打开窗口。** `~/.kohakuterrarium/app.log` 写着原因。缺少 `pywebview` 时执行 `pip install "kohakuterrarium[desktop]"`，或改用 `kt web`。

## 延伸阅读

- [前端布局指南](frontend-layout.md)：会话的各个页面，以及可以在聊天旁边打开的内容。
- [参考 / HTTP API](../reference/http.md)：REST + WebSocket 端点。
- [参考 / CLI](../reference/cli.md)：`kt web`、`kt app`、`kt serve` 的旗标。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：规划中的 daemon 驱动工作流程。
