---
title: 用服务器提供 KT
summary: 用 `kt web`、`kt app` 或 `kt serve` 提供网页界面和 API，以及服务器卡住、进程退出时会怎样。
tags:
 - guides
 - serving
 - http
---

# 用服务器提供 KT

这一页写给要跑 KT 网页界面、桌面应用，或者让它长期在后台运行的人。

三个命令：`kt web`（在前台跑的网页服务器）、`kt app`（用 pywebview 打开的桌面窗口）、`kt serve`（脱离终端的后台进程）。它们用的是同一个 FastAPI 后端和 Vue 前端，区别只在什么时候结束、怎么跑起来。

相关概念：[Agent 作为 Python 对象](../concepts/python-native/agent-as-python-object.md)。服务器这一层也只是核心运行时的又一个调用方。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行 |
|---|---|---|
| 启动、停止、查看服务器 | | `kt serve start`、`stop`、`restart`、`status` |
| 指定地址和端口 | | `kt serve start` 和 `kt web` 的 `--host`、`--port` |
| 看日志 | 某个对话的 **调试** 页 | `kt serve logs` |
| 登录系统时自动启动 | 设置 → **启动** → **登录时启动**，手机上也能开 | `kt serve at-login on` |
| 开机时自动启动（Linux） | | `kt service install` |
| 在别的设备上用 | 设置 → **手机与远程** | `kt serve tunnel` |
| [让生物在服务器里运行，不单开进程](#让生物在自己的进程里运行) | 设置 → **行为** → **高级** → **生物在哪里运行** | `kt config node set process same` |
| 只重启生物，页面不动 | 设置 → **行为** → **重新启动生物**（那里会写明会中断什么） | |

## 我该用哪一个？

| 命令 | 什么时候结束 | 什么时候用 |
|---|---|---|
| `kt web` | 在前台运行，按 Ctrl+C 就退出 | 想在这台电脑的浏览器里打开 `http://127.0.0.1:8001`。 |
| `kt app` | 自带一个窗口，关掉窗口就结束，里面住着 [Gems](gems.md) 时除外 | 想把 KT 当应用用，而不是开一个浏览器标签页。 |
| `kt serve` | 在后台运行，关掉终端也不停 | 长时间运行的 Agent、通过 SSH 操作、远程机器、要一直跑的工作流。 |

三者的 API 和前端完全一样，按你想让它活多久来选。

## `kt web`

```bash
kt web
kt web --host 0.0.0.0 --port 9000
kt web --dev
kt web --log-level DEBUG
```

- 默认地址 `127.0.0.1`，端口 `8001`（被占用就换下一个空闲端口）。
- 这台电脑上已经有你的 KT 在运行时，`kt web` 只告诉你它在哪，并打开它的页面，不会再启动一个。想在旁边另开一个，用 `kt web --port 8002`，加 `--host` 或 `--dev` 也一样。没有终端时（比如作为系统服务运行），它总是启动服务器。
- `--dev` 不需要先构建页面就能启动，要热更新就另外运行 `npm run dev --prefix src/kohakuterrarium-frontend`。[其他设备](use-from-outside.md)看到的是最后一次构建的页面，所以让它们连进来之前先构建一次。
- 在终端里运行时，它会说明页面在哪、谁能访问、日志在哪。加上 `--log-level`，日志就直接打在终端里。
- 一直运行到你按 Ctrl+C，退出前先保存对话。

从源码运行时，要先构建页面，`kt web` 才能启动：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

从 PyPI 安装的包自带构建好的页面。

## `kt app`

```bash
kt app
kt app --port 8002
```

打开一个自带服务器的桌面窗口，然后把终端还给你。窗口是用 `pywebview` 画的；用 pip 或源码安装时，它来自 `desktop` 这个 extra：`pip install "kohakuterrarium[desktop]"`。

关掉窗口，服务器就停。如果里面住着 Gems，KT 会不带窗口继续运行，见[桌面应用](desktop-app.md#kt-app-与-gems)。

## `kt serve`

```bash
kt serve start                  # detached daemon
kt serve start --host 0.0.0.0 --port 8001 --dev --log-level INFO
kt serve status                 # whether it runs, address, process id
kt serve logs --follow          # tail the daemon log
kt serve logs --lines 200
kt serve stop                   # ends in order, and is ended after 30 s
kt serve stop --timeout 60       # give it longer
kt serve restart                # stop, then start with the same options
kt serve at-login on            # start it whenever you log in; off by default
```

`stop` 和 `restart` 会让服务器先保存对话，再结束它正在跑的东西。有生物在干活时，命令会列出是哪些。超过 `--timeout` 指定的秒数，不管服务器在做什么都强制结束。下次启动时，原来在运行的对话会回来，做到一半的生物接着把那一轮做完。如果不是这样按命令结束的，比如崩溃或断电，那一轮就变成[等你决定](sessions.md)。

状态文件如下。设置了 `KT_CONFIG_DIR` 时，它们在那个目录下（`--home-dir` 挪的是服务器的数据，不包括这几个文件）：

```
~/.kohakuterrarium/run/web.pid    # process id
~/.kohakuterrarium/run/web.json   # process identity, url, host, port, started_at, git commit, version
~/.kohakuterrarium/run/web.log    # stdout + stderr
```

服务器崩溃或电脑重启之后，这些文件会留下来，这时 `kt serve status` 会提示上一个服务器没打招呼就结束了。`kt serve start`、`stop` 和 `restart` 会删掉它们。

到这时，系统可能已经把旧的进程号分给了别的程序。`kt serve` 会比对进程的创建时间，绝不会结束不是自己服务器的程序。判断不出来时，`status` 显示 `unknown`，`stop`、`start`、`restart` 不动那个进程，只打印它的进程号和结束它的命令。

### 开发时的后台服务器

```bash
kt serve start --dev
npm run dev --prefix src/kohakuterrarium-frontend
```

前端热更新直接打到后台服务器的 API 上，服务器又不随终端关闭，两头都占了。

<a id="什么时候适合用-daemon"></a>

## 什么时候用 `kt serve`

- SSH 老是断线：在远程机器上 `kt serve start`，重连时用 `ssh -L 8001:localhost:8001`。
- 远程机器上，你不想一直开着一个终端。
- 长期运行的监控 Agent，不能因为终端断了就被杀掉。
- 多个人连同一个实例：先开启登录（见[登录与 Token](authentication.md)），再绑定 `--host 0.0.0.0`。

<a id="api-本身"></a>

## API

这三种方式提供的是同一个 FastAPI 应用：

- REST 接口：`/api/sessions`、`/api/catalog`、`/api/projects`、`/api/files`、`/api/settings`
- WebSocket 接口：流式聊天、旁观频道、跟踪日志

完整的接口列表见 [HTTP API 参考](../reference/http.md)。

## 服务器停止响应时

一个服务器里的所有对话共用一个事件循环，一段始终不交出控制权的代码会把它们全卡住。服务器进程（`kt web`、`kt serve`、`kt app`、lab 的 worker）会盯着自己的循环。超过 500 毫秒没有响应，就写一条警告，写到 `~/.kohakuterrarium/logs/` 里这个进程自己的日志文件，以及服务器的 stderr（`kt serve logs`）：

```
Event loop is not responding [loop_stack=... > my_tools/scan.py:31:_execute, stalled_ms=530, gc_pause_ms=0, busy_threads=kt-io_2: kohakuterrarium/session/history/replay.py:312:dedupe_adjacent_duplicate_events, stalls_not_logged=0]
```

- `loop_stack`：循环卡在哪里，最后一项是正在运行的代码。
- `held_by`：正在运行的是哪个包的工具、插件、触发器、输入或输出；都不是时为 `unknown`。
- `busy_threads`：其他正在运行的线程。它们很吃 CPU 时会拖慢事件循环。
- `gc_pause_ms`：卡顿期间最长的一次垃圾回收。
- `stalls_not_logged`：上一条记录之后，有几次卡顿没有写进日志。

卡顿一直不结束时，每 10 秒再记一次；恢复时记一条 `Event loop responds again`，带上总时长。`Event loop did not respond for a while` 表示连负责盯着的那个线程也停了：可能是垃圾回收、某个攥着解释器锁不放的 C 调用，或者机器睡眠了。等记下来时，肇事的代码可能已经走过去了。

记录里只有文件名、行号、函数名、线程名和时长，绝不包含消息内容、参数或密钥。反馈服务器卡死时，请把它们附上。

包里的代码要是一直不把事件循环让出来，KT 会结束它，好让其他对话继续：一直在运行的代码，60 秒后结束；停在同一个调用里的（比如 `time.sleep`），10 分钟后结束。那次调用会失败，错误里写明是哪一行；生物照常继续干活。永远不返回的系统调用没法结束，只能在这里指出来。`KT_LOOP_END_SECONDS` 设置这个 60 秒（停在调用里的，时间是它的十倍），设为 `0` 就什么都不结束。`kt run` 和 `kt resume` 也是这样。

`KT_LOOP_STALL_MS` 设置多久算卡顿（`0` 关闭监视），`KT_LOOP_STALL_LOG_SECONDS` 设置两条记录最短隔多久。这个监视大约占一个 CPU 核心的 0.1%。

## 让生物在自己的进程里运行

服务器只负责响应页面，每个账号的生物在旁边的另一个进程里运行。设置 [`node.process: same`](../reference/configuration.md#节点进程-nodejson) 后，一切都放进服务器进程。分开运行时会遇到这些情况：

- **进程忙不过来。** 某只生物让进程阻塞超过 3 秒，页面就显示它忙碌。列表里是最后一次知道的状态，你的消息要等这一步做完才会读。超过 70 秒（比 `KT_LOOP_END_SECONDS` 多 10 秒），每个页面顶部会出现一条提示，写明从什么时候开始的，并给出 **重新启动生物**：它会结束这一步，那一轮等你决定。终端界面在输入框上方给出同样的提示，按 `alt+n` 重启；`kt web` 的终端也会提示，`kt serve logs` 里会有一行记录。KT 从不自己动手重启，因为那一步可能还在干活。
- **进程退出了。** KT 会重新启动它，打开原来的对话。被打断的那一轮会标出来，只有你按 **继续**（或发一条消息）才接着做。在此之前它列在 **等你决定** 里，一个团队占一行，在那一行按 **继续**，团队里的生物全都接着做；不管涉及几个对话，通知都只有一条。排在它后面的消息会发出去。生物正在运行的命令跟着进程一起结束；已经执行完的命令留下的程序继续运行。整个服务器被强制结束、重新启动之后也是一样。当时还在启动中的对话，会按启动时用的设置恢复；如果还没走到创建生物那一步，就什么都不会留下。
- **同一个对话在干活、启动或打开时，进程连续三次退出。** 这个对话会一直关着，直到你自己打开它；打开后，当时还在排队的消息标为 **未发送**。其他对话照常回来。
- **十分钟内退出三次，又指不到某个对话头上。** KT 会停掉它，10 分钟后再启动，再过一小时启动一次，之后每小时一次，直到它能稳定运行十分钟。页面会写明下次什么时候尝试，按 **重新启动** 立刻尝试。保存过的对话照样列在那里，服务器日志记着每次进程当时在做什么，比如正在恢复哪个对话或哪只 Gems。
- **你自己重启它**：设置 → **行为** → **重新启动生物**。页面不动，正在干活的生物自己接着干，和重启服务器之后一样。
- **有包更新了**，而进程已经加载过它的旧代码：等到[重启不会丢任何东西](packages.md#正在运行的-kt-什么时候用上新版本)时，它会自己重启。

开了[账号](authentication.md)后，某个账号的进程连续 15 分钟没人需要就退出（[`idle_minutes`](../reference/configuration.md#节点进程-nodejson)），把内存让出来。这个账号下一次打开页面或发请求时，进程重新启动，对话原样还在。只要里面还有事情在进行，或者可能自己醒过来，它就不退出：

- 这个账号打开着页面、终端，或连着机器
- 有生物在干活、有后台任务、有消息在等处理，或正在压缩上下文
- 有 Gems（休息中的也算），或受邀进来的 KT 外部 Agent
- 有进行中、等待中或受阻的 Drive
- 有触发器，比如定时器（光有频道不算），或者包提供的输入，比如聊天软件
- 开着浏览器、连着 MCP 服务器，或有包启动的任务
- 有还没保存的对话
- 有插件用 `keeps_awake()` 声明要保持运行

服务器和这个进程各写一个日志文件，都在 `~/.kohakuterrarium/logs/`；进程退出时的退出码写在服务器那份里。对话 **调试** 页里的日志视图按时间顺序把两份合在一起显示，也可以只看其中一份。旧的日志文件 [30 天后删除](../reference/configuration.md#日志文件-logsjson)。

## 故障排查

- **`kt web` 说找不到 `web_dist`。** 照上面的步骤构建页面；或者用 `kt web --dev`，另外运行 `npm run dev --prefix src/kohakuterrarium-frontend`。
- **`kt serve status` 说上一个服务器没打招呼就结束了。** 它没来得及清理（崩溃、`kill -9`、电脑重启）。再运行一次 `kt serve start`，旧文件会被删掉。
- **`kt serve status` 说不确定服务器是不是在运行。** 记录的那个进程号确实有进程在用，但 `kt serve` 认不出是不是自己的服务器。照打印出来的提示做：是服务器就手动结束它，不是就删掉 `~/.kohakuterrarium/run/web.json`。
- **端口 8001 被占用。** `kt web` 和 `kt serve` 会换下一个空闲端口并打印地址。想指定就用 `--port`。
- **`kt web` 没有打开浏览器。** 它只打印网址，你自己打开。
- **网页说浏览器版本太旧。** 需要 Chrome 或 Edge 97、Firefox 104、Safari 16.4（iPhone 和 iPad 是 iOS 16.4）以上。网页还打得开时会有“还是试试看”，但有些地方不能用。
- **别的电脑连不上后台服务器。** 你绑定的是 `127.0.0.1`。先设置登录（[登录与 Token](authentication.md)），再用 `--host 0.0.0.0` 重新启动。启动信息会给出其他设备用的地址；没设登录时还会警告：连得到服务器的人都能在这台电脑上执行命令。
- **`kt app` 没弹出窗口。** 缺 `pywebview` 时，终端会给出安装它的命令。其他原因看 `~/.kohakuterrarium/app.log`。`kt web` 不需要窗口，也能用。

## 延伸阅读

- [前端布局](frontend-layout.md)：一个对话有哪些页面，聊天旁边能打开什么。
- [HTTP API 参考](../reference/http.md)：REST 和 WebSocket 接口。
- [命令行参考](../reference/cli.md)：`kt web`、`kt app`、`kt serve` 的参数。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：计划中的、基于后台服务的工作流。
