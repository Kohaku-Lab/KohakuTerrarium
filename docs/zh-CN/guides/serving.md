---
title: 用服务器提供 KT
summary: 用 `kt web`、`kt app` 或 `kt serve` 打开网页界面和 API，以及服务器停住、结束时怎么办。
tags:
 - guides
 - serving
 - http
---

# 用服务器提供 KT

这一页说明怎么打开网页界面、桌面窗口，或让 KT 一直在后台运行。

有三个命令：`kt web` 在终端里运行服务器，`kt app` 开一个桌面窗口，`kt serve` 让服务器在后台运行。页面和功能都一样，差别只在什么时候结束。

想在自己的程序里使用生物，不需要服务器，见[Agent 作为 Python 对象](../concepts/python-native/agent-as-python-object.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | 命令行 |
|---|---|---|
| 启动、停止、查看服务器 | | `kt serve start`、`stop`、`restart`、`status` |
| 选择地址与端口 | | `kt serve start` 与 `kt web` 的 `--host`、`--port` |
| 看日志 | 会话的 **调试** 页 | `kt serve logs` |
| 登录时自动启动 | 设置 → **启动** → **登录时启动**，用手机也可以 | `kt serve at-login on` |
| 开机时自动启动 (Linux) | | `kt service install` |
| 从其他设备使用 | 设置 → **手机与远程** | `kt serve tunnel` |
| [让生物在服务器里运行，而不是自己的进程](#让生物在自己的进程里运行) | 设置 → **行为** → **高级** → **生物在哪里运行** | `kt config node set process same` |
| 有自己的进程时：重新启动生物，页面不受影响 | 设置 → **行为** → **重新启动生物** | |

## 我该用哪一个？

| 命令 | 什么时候结束 | 适合 |
|---|---|---|
| `kt web` | 按 Ctrl+C，或关掉终端 | 在这台电脑的浏览器里用，网址是 `http://127.0.0.1:8001`。 |
| `kt app` | 关掉窗口时，除非里面住着 [Gems](gems.md) | 想把 KT 当成应用，而不是浏览器标签页。 |
| `kt serve` | 运行 `kt serve stop` 时；关掉终端不影响 | 要一直运行的生物、用 SSH 连的机器、服务器。 |

三者的功能完全相同。

## `kt web`

```bash
kt web
kt web --host 0.0.0.0 --port 9000
kt web --dev
kt web --log-level DEBUG
```

- 默认只有这台电脑能用（`127.0.0.1`），端口是 `8001`，被占用时用下一个空着的。
- 这台电脑上已经有你的 KT 在运行时，`kt web` 会说出它在哪里并打开它的页面，不会再开第二个。
  想在旁边再开一个，用 `kt web --port 8002`；加上 `--host` 或 `--dev` 也会另开一个。没有终端时（例如当成服务），一定会启动服务器。
- `--dev` 是开发前端时用的，不需要先构建页面；另外运行 `npm run dev --prefix src/kohakuterrarium-frontend`，改了就会更新。[从其他装置使用](use-from-outside.md)时看到的是上一次构建的页面，所以开放之前先构建一次。
- 在终端里会说出网页在哪里、谁连得到、日志在哪里；加上 `--log-level` 则改为直接显示日志。
- 按 Ctrl+C 结束，结束前会先保存会话。

从原始码运行时，要先构建网页，`kt web` 才能启动：

```bash
npm install --prefix src/kohakuterrarium-frontend
npm run build --prefix src/kohakuterrarium-frontend
```

用 PyPI 安装的已经包含页面，不用这一步。

## `kt app`

```bash
kt app
kt app --port 8002
```

它会打开桌面窗口，终端可以继续使用。窗口用 `pywebview` 画出，用 pip 或原始码安装时要加上 `desktop`：`pip install "kohakuterrarium[desktop]"`。

关闭窗口后，服务器也会一起停止。里面住着 Gems 时，KT 会在没有窗口的情况下继续运行，见[桌面应用](desktop-app.md#kt-app-与-gems)。

## `kt serve`

```bash
kt serve start                  # 在后台运行
kt serve start --host 0.0.0.0 --port 8001 --dev --log-level INFO
kt serve status                 # 是否在运行、地址、进程编号
kt serve logs --follow          # 一直看新的日志
kt serve logs --lines 200
kt serve stop                   # 先收尾再结束，30 秒后强制结束
kt serve stop --timeout 60       # 给它更多时间
kt serve restart                # 停止，再用同样的选项启动
kt serve at-login on            # 登录时自动启动；默认关闭
```

`stop` 和 `restart` 会先让服务器保存会话，并结束正在做的事。有生物在工作时，命令会写出是哪些。超过 `--timeout` 的秒数就强制结束。下次启动时，原本在运行的会话会回来，做到一半的生物会继续做完。如果不是这样正常结束的，例如崩溃或停电，那一轮会[等你决定](sessions.md)。

它的状态写在这些文件里（设置了 `KT_CONFIG_DIR` 时在那个文件夹；`--home-dir` 只移动服务器的数据，不移动它们）：

```
~/.kohakuterrarium/run/web.pid    # process id
~/.kohakuterrarium/run/web.json   # 进程标识、url、host、port、started_at、git commit、version
~/.kohakuterrarium/run/web.log    # stdout + stderr
```

服务器崩溃或电脑重新开机之后，这些文件可能还在。`kt serve status` 会说上一个服务器没有收尾就结束了，`kt serve start`、`stop` 和 `restart` 会清掉它们。

这时同一个进程编号可能已经是别的程序了。`kt serve` 会比对进程的启动时间，不会结束别的程序。分不出来时，`status` 显示 `unknown`，其他命令不动那个进程，只打印出它的编号和手动结束它的命令。

### Dev daemon

```bash
kt serve start --dev
npm run dev --prefix src/kohakuterrarium-frontend
```

这样改前端时页面会马上更新，关掉终端后服务器也还在。

<a id="什么时候适合用-daemon"></a>

## 什么时候用 `kt serve`

- SSH 常常断开：用 `kt serve start` 运行，再用 `ssh -L 8001:localhost:8001` 连回来。
- 在远程机器上，不想一直开着一个终端。
- 要长时间运行的生物，不该因为终端关掉就停下。
- 好几个人要用同一个 KT。先设置[登录](authentication.md)，再加上 `--host 0.0.0.0`。

<a id="api-本身"></a>

## API

三个命令提供的 API 都一样：

- REST：`/api/sessions`、`/api/catalog`、`/api/projects`、`/api/files`、`/api/settings`
- WebSocket：聊天、频道和日志的实时内容

完整的列表见 [HTTP API 参考](../reference/http.md)。

## 服务器停止响应时

服务器里的所有会话共用同一个事件循环，所以一段卡住的代码会让所有会话一起停住。服务器（`kt web`、`kt serve`、`kt app`、其他机器上的 worker）会看着自己的循环，超过 500 毫秒没有回应，就在 `~/.kohakuterrarium/logs/` 的日志和 stderr（`kt serve logs`）写一笔警告：

```
Event loop is not responding [loop_stack=... > my_tools/scan.py:31:_execute, stalled_ms=530, gc_pause_ms=0, busy_threads=kt-io_2: kohakuterrarium/session/history/replay.py:312:dedupe_adjacent_duplicate_events, stalls_not_logged=0]
```

- `loop_stack`：卡在哪里，最后一项是正在运行的代码。
- `held_by`：正在运行的是包的哪个工具、插件、触发器、输入或输出；都不是时写 `unknown`。
- `busy_threads`：其他正在运行的线程，它们很忙时会拖慢循环。
- `gc_pause_ms`：这段时间里最长的一次垃圾回收。
- `stalls_not_logged`：上一笔之后还有几次停顿没有写下来。

一直没有恢复时，每 10 秒再写一笔；恢复时写 `Event loop responds again` 和总共停了多久。`Event loop did not respond for a while` 表示连负责看的线程也停住了：可能是垃圾回收、一直不放手的 C 代码，或电脑睡眠过。这时造成停顿的代码可能已经运行完了。

里面只有文件名、行号、函数名称、线程名称和时间，没有消息、参数或密钥。回报服务器卡住的问题时，请附上这些记录。

包的代码一直不把循环交回来时，KT 会结束它，让其他会话继续：一直在运行的，60 秒后；停在同一个调用里的（例如 `time.sleep`），10 分钟后。那次调用会失败，错误里写着是哪一行；生物会继续工作。永远不返回的系统调用无法结束，只能在这里指出来。`KT_LOOP_END_SECONDS` 设置那 60 秒（等待中的调用是它的十倍），`0` 则什么都不结束。`kt run` 与 `kt resume` 也一样。

`KT_LOOP_STALL_MS` 设置超过多久才算（`0` 是关闭），`KT_LOOP_STALL_LOG_SECONDS` 设置两条之间至少隔多久。这项检查大约用掉一个 CPU 核心的 0.1%。

## 让生物在自己的进程里运行

服务器只管页面，每个账号的生物在旁边的另一个进程里运行。想全部放在服务器里，设置 [`node.process: same`](../reference/configuration.md#节点进程-nodejson)。分开运行时：

- **它很忙。** 生物让进程卡住超过 3 秒时，页面显示忙碌，列表上是最后知道的内容；你的消息会等那一步做完才读。70 秒后（比 `KT_LOOP_END_SECONDS` 多 10 秒），每个页面上方会有一条提示，说明从几点起没有回应，并提供**重新启动生物**：这会结束那一步，那一轮等你决定。终端界面在输入框上方说明，按 `alt+n` 重新启动；`kt web` 的终端也会说，`kt serve logs` 里有一条记录。KT 不会自己这么做，因为那一步可能还在做。
- **它结束了。** KT 会重新启动它，打开原来的会话。做到一半的那一轮会标出来，按**继续**或传一条消息才会接着做。在那之前它列在**等你决定**里，一个团队一行，按那里的**继续**会让团队的生物都接着做；不管有几个会话，通知只有一条。排在后面的消息会发出。生物正在运行的命令会跟着结束；已经做完的命令留下来的程序会继续运行。整个服务器被强制结束时也一样，再次启动后就是这样。当时还在启动的会话，会用原来的设置再启动；如果连生物都还没开始创建，就什么都不留下。
- **同一个会话连续三次让它结束。** 那个会话会先关着，等你自己打开，还在排队的消息标示为**未发送**；其他的照常回来。
- **十分钟内结束三次，又找不出是哪个会话。** KT 会先停下，10 分钟后再试，之后一小时试一次，直到它能好好运行十分钟。页面会写出下次什么时候试，按**重新启动**就马上试。存下的会话都还在列表里。服务器的日志会写出每次结束时它在做什么，例如正在打开哪个会话或哪只 Gems。
- **你重新启动它**：设置 → **行为** → **重新启动生物**。页面不受影响，正在工作的生物会自己接着做。

有[账号](authentication.md)时，某个账号的进程 15 分钟没有人用就会结束（[`idle_minutes`](../reference/configuration.md#节点进程-nodejson)），把内存空出来。那个人再打开页面时会重新启动，会话和之前一样。有下面任何一项时不会结束：

- 这个账号打开的页面、终端或连着的机器
- 正在工作的生物、还在运行的工作、等待中的消息或压缩
- Gems（休息中的也算），或受邀管理 KT 的外部 Agent
- 进行中、等待中或受阻的驱力
- 触发器，例如计时器（只有频道的不算），或包提供的输入，例如聊天软件
- 打开的浏览器、连着的 MCP 服务器，或包启动的工作
- 没有存成文件的会话
- 用 `keeps_awake()` 说自己还需要运行的插件

服务器和这个进程各写一个日志，都在 `~/.kohakuterrarium/logs/`；进程的结束码写在服务器的那一个里。会话的**调试**页把两个依时间合在一起，也可以只看其中一个。旧的日志[在 30 天后删除](../reference/configuration.md#日志文件-logsjson)。

## 疑难排解

- **`kt web` 说找不到 `web_dist`。** 先照上面构建网页，或用 `kt web --dev`，并另外运行 `npm run dev --prefix src/kohakuterrarium-frontend`。
- **`kt serve status` 说上一个服务器没有收尾就结束了。** 它崩溃了、被强制结束，或电脑重新开机。再运行一次 `kt serve start` 就好，旧的文件会清掉。
- **`kt serve status` 说无法确定服务器是否在运行。** 记下的进程编号有程序在用，但分不出是不是 KT。照打印出的说明做：是 KT 就手动结束它，不是就删除 `~/.kohakuterrarium/run/web.json`。
- **端口 8001 被占用。** `kt web` 和 `kt serve` 会用下一个空着的，并打印出网址。要自己选就用 `--port`。
- **`kt web` 没有打开浏览器。** 它只打印出网址，请自己打开。
- **从另一台电脑连不上。** 默认只有这台电脑能用。先设置[登录](authentication.md)，再用 `--host 0.0.0.0` 重新启动。启动时会列出其他装置可用的地址；没有设置登录时会警告：连得到的人都能在这台电脑上运行命令。
- **`kt app` 没有打开窗口。** 缺少 `pywebview` 时，终端会写出安装它的命令；其他原因写在 `~/.kohakuterrarium/app.log`。也可以先用 `kt web`，它不需要窗口。

## 延伸阅读

- [网页的版面](frontend-layout.md)：每个页面有什么，以及可以在聊天旁边打开的内容。
- [HTTP API 参考](../reference/http.md)：REST 和 WebSocket 的所有地址。
- [命令行参考](../reference/cli.md)：`kt web`、`kt app`、`kt serve` 的选项。
- [ROADMAP](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/ROADMAP.md)：接下来的计划。
