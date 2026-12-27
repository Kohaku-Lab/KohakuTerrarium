---
title: 内置插件
summary: KT 自带的运行时插件参考：sandbox、budget、repeat_guard、permgate、compact.auto、ui.apps、ui.view、browser。
tags:
  - reference
  - plugins
  - builtin
---

# 内置插件

下面这些运行时插件是 KohakuTerrarium 自带的。框架不给它们任何特权，它们用的 hook 和你写的插件一样。Agent 启动时会自动发现它们；要启用哪个，像其他插件一样写在配置的 `plugins:` 下面。

什么该放进框架、什么该做成插件，以及 sandbox 插件的逐步讲解，见[插件指南里的实例](../guides/plugins.md#实例为什么-sandbox-是插件不是框架功能)。

| 名称 | 优先级 | Hook | 做什么 |
|---|---|---|---|
| [`sandbox`](#sandbox) | 90 | `pre_tool_execute`, `runtime_services`, `on_load` | 限制文件、网络和子进程能做什么。 |
| [`budget`](#budget) | 5 | `on_request`, `pre_llm_call`, `post_llm_call`, `pre_tool_execute`, `post_tool_execute`, `pre_subagent_run`, `get_prompt_content` | 记轮数、工具调用、耗时和花费的额度。 |
| [`repeat_guard`](#repeat_guard) | 10 | `pre_tool_execute`, `post_tool_execute`, `on_call_end`, `on_event` | 工具调用老是以同样的方式失败时拦下它；一轮里反复发起已经被拒绝的调用时，结束这一轮。 |
| [`persistent`](#persistent) | 50 | `contribute_tools`, `contribute_user_commands`, `get_prompt_content`, `get_tool_visibility`, `on_event`, `on_turn_end`, `on_interrupt`, `on_compact_end` | `/persistent`：让 Agent 盯住任务、自己唤醒自己，直到任务做完。 |
| [`compact.auto`](#compactauto) | 30 | `post_llm_call`, `on_load` | 某次 LLM 调用用的 Token 很多时，提前压缩上下文。 |
| [`permgate`](#permgate) | 100 | `pre_tool_execute`, `on_load` | 工具调用前先问用户。 |
| [`ui.apps`](#uiapps) | 50 | `contribute_tools`, `presentation_contribution` | 加上 `canvas`：聊天旁边的网页、文档、代码和图片。 |
| [`ui.declarative`](#uideclarative) | 50 | `presentation_contribution`, `pre_llm_call` | 行内 UI：回答里的 `<ui>` 组件（渲染器 `kt.ui`）。 |
| [`ui.view`](#uiview) | 50 | `contribute_tools` | 加上 `adjust_view`：Agent 提议改视图，由用户点应用（渲染器 `kt.view`）。默认关闭。 |
| [`browser`](#browser) | 0 | `contribute_tools`, `runtime_services`, `pre_tool_execute`, `get_prompt_content`, `on_disable` | 一个可以交互的 Chromium，用六个 `browser_*` 工具操作。 |
| [`computer`](#computer) | 50 | `contribute_tools`, `runtime_services`, `pre_llm_call`, `get_prompt_content`, `get_tool_visibility` | 给生物一个自己的桌面，用 `computer_look` 和 `computer_do` 操作。 |
| `goal` | 50 | `contribute_user_commands` | `/goal`：让生物连着做很多轮的一件事。见 [Drive 与 /goal](../guides/goal.md)。 |
| `gems` | 40 | `contribute_tools`, `get_prompt_content`, `get_tool_visibility` | [Gems](../guides/gems.md) 的工具（`kt_*`）和提示词。KT 服务器为 Gems 打开它；装在别的生物上什么都不加。 |

优先级数字小的先运行，`pre_*` 和 `post_*` hook 都是这样。一次工具调用依次经过 `browser`、`budget`、`repeat_guard`、你自己的插件（没写优先级就是 50）、`sandbox`，最后是 `permgate`。所以 `sandbox` 判断的是工具真正拿到的参数，前面的插件改过也一样；也只有别人都没拒绝的调用才会来问你。会改写参数的插件，优先级要低于 90；只旁观的插件给个大数，比如 1000。

子代理带着 `repeat_guard`、它自己那一项里写的插件，以及父代理 `default_plugins` 里的插件。父代理的 `sandbox` 和 `permgate` 也会判它的调用；父代理其他插件的提示词和 hook 传不到它那里。

给插件写了它没有的选项，什么都不会改变，启动时会提醒你，并指出你大概想写的那个名字。

`browser`、`computer`、`persistent`、`repeat_guard`、`ui.apps` 和 `ui.declarative` **默认打开**，`Terrarium` 里每只生物的 `goal` 也是；其他插件默认不开。`browser` 和 `computer` 在你到设置里开启浏览器或某个地方之前，什么都不加。`persistent` 只在用户用 `/persistent on` 开着这个模式时，才加提示词和工具。`repeat_guard` 不加提示词，也不加工具。两个 `ui.*` 插件要等连着的客户端能画出它们的渲染器才生效，所以没有界面的生物不会从它们拿到任何提示词或工具。要关掉哪个，在 `plugins:` 里写一项：

```yaml
plugins:
  - name: ui.apps
    enabled: false
```

只是默认打开的插件会主动让位：它的某个工具名已经被你配置的工具或别的插件占了，它就自己关掉并给一条警告，不会让启动失败。用户在对话设置里拨的开关跟着对话保存，继续对话时以它为准。KohakuTerrarium 自带的 MCP 工具服务器没有聊天客户端，启动时这些插件全部关闭。

## `sandbox`

硬性的能力限制：不改工具本身，就能限制工具和子进程可以做什么。实现在 `src/kohakuterrarium/builtins/plugins/sandbox/plugin.py`，profile 预设在 `src/kohakuterrarium/modules/sandbox/presets.py`。

### Options

| 选项 | 类型 | 取值 | 默认 | 作用 |
|---|---|---|---|---|
| `enabled` | bool | true / false | true | 总开关。 |
| `backend` | enum | `auto` / `audit` / `off` | `auto` | `auto` = 违规就拦下；`audit` = 只记日志；`off` = 不管。 |
| `profile` | enum | `PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL` | `WORKSPACE` | 能力预设。 |
| `fs_read` | enum | `default` / `deny` / `workspace` / `broad` | 随 profile | 单独改读文件的范围。 |
| `fs_write` | enum | `default` / `deny` / `workspace` / `broad` | 随 profile | 单独改写文件的范围。 |
| `network` | enum | `default` / `deny` / `allow` | 随 profile | 单独改能不能联网。 |
| `syscall` | enum | `default` / `pure` / `fs` / `shell` | 随 profile | 能运行哪些命令：`pure` = 一个都不行，`fs` = `fs_write=deny` 时一个都不行，`shell` = 全都行。 |
| `fs_deny` | list[str] | 路径 | `[]` | 在内置清单之外再禁止访问的路径（支持环境变量展开）。 |
| `network_allowlist` | list[str] | 主机名 | `[]` | `network=allow` 时允许访问的主机。列表为空表示网络放开时哪里都能连。 |
| `os_enforce` | enum | `auto` / `require` / `off` | `auto` | 用系统内核限制子进程写文件（macOS `sandbox-exec`、Linux Landlock）。`auto` = 系统支持就限制；`require` = 系统不支持就不启动进程；`off` = 只做规则检查。 |
| `host_api` | enum | `deny` / `allow` | `deny` | 能不能访问本机上用同一个配置目录的 KohakuTerrarium API 服务器（托管这只生物的那个也算）。`deny` = 工具、`network_policy` 服务和子进程都连不上这些服务器监听的端口，生物就没法通过 HTTP API 改自己的沙箱或别的对话。子进程只有在 macOS 上由内核拦住；Linux 上 shell 命令仍然连得上。 |
| `fs_write_allow` | list[str] | 路径 | `[]` | 你点名的例外：在 `fs_deny` 里面也能写（`fs_write=deny` 时除外）。 |
| `locked` | bool | true / false | false | 拒绝运行时停用插件、改选项和换工作目录（HTTP API 返回 409）。运行时只能打开，不能关；要解锁，得带着 `KT_SANDBOX_ALLOW_UNLOCK=1` 重启服务器。 |
| `blocked_tools` | list[str] | 工具名 | `[]` | 不管参数是什么，Agent 都不能调用的工具。 |

### 各个 profile 预设

| Profile     | fs_read | fs_write   | network | syscall |
|-------------|---------|------------|---------|---------|
| `PURE`      | deny    | deny       | deny    | pure    |
| `READ_ONLY` | broad   | deny       | deny    | fs      |
| `WORKSPACE` | broad   | workspace  | allow   | fs      |
| `NETWORK`   | deny    | deny       | allow   | pure    |
| `SHELL`     | broad   | workspace  | allow   | shell   |

### 行为

- **沙箱自己出错时**：某个调用的检查过程崩溃了，这个调用会被拒绝，沙箱选项写错时也一样。生物看到的是沙箱出了问题，不是它的调用有问题。对话上方会一直挂着一条写明原因的警告，直到沙箱恢复正常；警告上有个按钮能关掉沙箱（终端里用 `/plugin disable sandbox`）。设了 `backend: audit` 或 `off` 时，调用照常执行。
- **路径范围**：`workspace` 只放行工作目录（写文件时还有系统临时目录和用户缓存）；`broad` 哪里都行；`deny` 所有路径都挡。不管选哪个范围，拒绝列表都优先：内置清单里有存放凭据的文件、shell 启动文件、`/etc` 和 KohakuTerrarium 的配置目录，再加上你写的 `fs_deny`。选项写 `default` 就是用 profile 里的值。
- **网络限制**：`network=allow` 并且设了 `network_allowlist` 时，只有列出的主机能通过检查；没设就都能通过。`network=deny` 时，所有要联网的工具调用都抛 `PluginBlockError`。插件内置了一张按工具名查的表（`web_fetch` 看它的 `url` 参数；`web_search` 是 `duckduckgo.com`，除非工具自己声明了主机），工具用 `url_arguments`、`network_hosts`、`network_access` 声明的内容会加进这张表（见[自定义模块](../guides/custom-modules.md#声明网络使用)）。叫这些名字的工具就算什么都没声明也受限；每次调用里，同一个主机或参数只检查一次。
- **用了允许列表时，内置工具除了网页本身还需要这些主机**：

  | 工具 | 主机 |
  |---|---|
  | `web_fetch`，`backend: auto` | 不需要；只有列了 `r.jina.ai` 才会用它 |
  | `web_fetch`，`backend: deepseek` | `api.deepseek.com` |
  | `web_search` | `duckduckgo.com`；`backend: codex` 时是 `chatgpt.com`，用 DeepSeek 后端时是 `api.deepseek.com` |
  | `image_gen` | 负责画图的那个服务的主机：`chatgpt.com`、`api.x.ai`、`api.openai.com`、`generativelanguage.googleapis.com`、`openrouter.ai`，或供应商自己 `base_url` 的主机 |
  | `video_gen` | `api.x.ai`（结果从 xAI 自己的主机下载） |

  `web_fetch` 的每一次重定向也要过检查；它的浏览器走过滤代理，所以页面里的脚本和嵌入文件同样受限。DuckDuckGo 搜索只有在别的搜索引擎的主机也列出来时，才会去问它们。
- **网络策略服务**：插件启用时，还会通过 `runtime_services()` 发布 `network_policy` 服务，给那些在工具 hook 之外开连接的组件用（比如过滤代理）。`check(host, port)` 返回 `None` 表示放行，否则返回一句简短的拒绝原因，判断依据是 `network` 和 `network_allowlist`；audit 模式下只记日志，然后放行。`mode` 是 `"allow"` 或 `"deny"`。`os_enforce=require` 生效时 `requires_os_confinement` 为真，意思是：不经过 `subprocess_runner` 启动的进程，会躲开它要求的内核限制。每次读取都按插件当前的选项。
- **写入策略服务**：插件启用时还发布 `write_policy` 服务，给在工具调用之外写文件的组件用（比如浏览器保存下载）。`check(path)` 返回 `None` 表示放行，否则返回一句简短的拒绝原因（比如 `fs_write=deny`）。判断方法和写文件工具检查路径参数时完全一样：看 `fs_write`、工作区边界、`fs_deny` 和 `fs_write_allow`。相对路径按 Agent 当前的工作目录解析（换了工作目录就跟着变）；宿主里没有 Agent 时（比如 MCP 工具服务器），按插件加载时的目录解析。audit 模式下记日志后放行；每次调用都按插件当前的选项。
- **帮手生物**：带沙箱的生物创建的帮手（`group_add_node`）运行同一套沙箱。它从创建者的选项起步，包括 `locked` 和 `fs_write_allow`；就算它自己的配置没开沙箱，也会给它打开。帮手配置里写的东西只能让限制更紧：`fs_read`、`fs_write`、`network`、`syscall`、`backend`、`os_enforce` 取两边更严的那个；`fs_deny` 和 `blocked_tools` 合并；两份 `network_allowlist` 只留双方都有的主机（一个共同的都没有就断网）；帮手的 `fs_write_allow` 条目，只有在创建者也能写的地方才保留。创建者限制了写入（`fs_write=workspace`）时，工作目录落在创建者可写范围之外的帮手会被拒绝。创建者的沙箱关着，就什么都不往下传。用户自己启动的生物不受影响。
- **长期持有服务**：插件从头到尾发布的都是同一对 `network_policy` 和 `write_policy` 对象，组件可以拿着跨调用用。改选项对手上的对象立刻生效，`enabled: false` 或 `backend: off` 会让它全部放行。用插件管理器停用插件，只是不再把对象交给新的工具调用：已经拿着的还按最后的选项回答，重新启用后发出去的仍是原来那两个对象。使用方可以按 `kohakuterrarium.modules.sandbox` 里的 `NetworkPolicy` 和 `WritePolicy` 接口标类型。
- **哪些工具调用会拿到它们**：这只生物和它子代理的每一次工具调用。子代理的每次调用也要过生物的沙箱。给子代理单独配的沙箱再加一层它自己的规则：子代理工具拿到的服务，每一项都按两者中更严的来。
- **子进程限制**：插件通过 `runtime_services()` 发布 `subprocess_runner` 服务。要启动子进程的工具（`bash` 等）从 `ToolContext.runtime_services` 取用。真正交给 `asyncio.create_subprocess_exec` 之前，runner 会拒绝这些：`syscall=pure` 时的任何进程；`syscall=fs` 且 `fs_write=deny` 时的任何进程；`network=deny` 时带网址、或启动已知联网程序（`curl`、`git`、`pip`、`python` …）的命令。工具的命令要在生物目录以外运行时，会传 `workspace=<the creature's folder>`（也就是生物的目录）：不管命令在哪里跑，可写区域都算那个目录的。
- **内核层的写入限制**（macOS 和 Linux）：runner 启动每条命令时，让内核把它和它启动的所有进程一起限住，不管它们干什么。调用 `shutil.rmtree(os.environ["HOME"])` 的脚本会失败，报 `Operation not permitted`（macOS）或 `Permission denied`（Linux）。`workspace` 允许写生物的工作目录、系统临时目录、用户缓存（`~/.cache`、`~/Library/Caches`、`~/.npm`）、包运行器下载用的目录（见[下文](#每条规则管到哪里)）和 `/dev`；`deny` 只能写 `/dev`；`broad` 哪里都能写。这时 `fs_deny` 里的路径写不了，它们上层的目录项也写不了，所以没法靠给父目录改名把被禁的路径挪走。`fs_write_allow` 里的条目重新变成可写，所以像 `~/.ssh/sockets`（ssh 连接复用）、`~/.config/gcloud` 这样的小例外，父目录被禁了也还能用。`fs_write=workspace` 时，`write` / `edit` 的检查放行的也是这几处。
  - **macOS** 用 Seatbelt 配置文件，在 `sandbox-exec` 下运行命令。那些能让工作跑到沙箱外面的启动器（`open`、`osascript`、`launchctl`，以及 LaunchServices / Apple Events 服务）会被拒绝；连 Docker（Desktop、Colima、OrbStack）、Podman、GNU screen、tmux（包括 `TMUX_TMPDIR`）和 iTerm2 的控制 socket 也一样，因为通过它们能运行不受限的命令。这是一份拒绝列表：本机其他 unix socket 照样能连，因为默认全拒会把 DNS（`mDNSResponder`）和 `ssh-agent` 一起切断。
  - **Linux** 用 Landlock（内核 5.13 或更新且启用了 Landlock，现在的 Ubuntu、Debian、Fedora、Arch 内核都满足；不需要 root，也不用装额外的包），由一个在命令之前启动的小启动器套上。Landlock 只能授权，不能撤权，所以可写目录里面的 `fs_deny` 路径，是靠只给它旁边的条目授权来抠掉的。结果是：被禁路径的上层目录里不能直接新建东西（`fs_write=broad` 加默认拒绝列表时，家目录本身也在其中）；可写目录和 `fs_write_allow` 里的路径，在命令启动时必须已经存在。命令带 `no_new_privs` 运行，所以 `sudo` 等 setuid 程序拿不到权限。`truncate(2)` 从内核 6.2（Landlock ABI 3）起才受限；5.19（ABI 2）之前，跨目录的改名和链接一律被拒绝。Landlock 不管元数据，所以你名下的任何文件仍然可以 `chmod`、`chown`、改扩展属性（文件内容和目录项照样受保护）。Linux 上不拒绝启动器和控制 socket：命令仍然能通过它们的 socket 用到 `systemd-run --user`、Docker 或 tmux。

  内核不限制读文件和联网，所以密钥照样读得到。命令能拿到服务器的全部环境变量（API 密钥也在里面）和系统临时目录。这套限制防的是误伤（`rmtree` 指错了地方、顺手一个 `open`），挡不住存心逃出去的程序，比如提交一个 launchd 或 systemd 任务，或者 `ssh localhost` 再登录一次。那样启动的东西不受限制；信不过的代码请换一个用户或放到虚拟机里跑。共享的 `/tmp` 仍然可写，生物还是可能弄坏别的进程放在那里的临时文件；在工作区里建的硬链接也能用来改原文件。Agent 能访问本机 API，所以请设 `locked: true`，让它关不掉沙箱。命令在自己的进程组里运行，超时或取消会杀掉整棵进程树。其他平台（Windows）在 `auto` 下命令不受限制；想改成直接拒绝，用 `require`。
- **`backend=audit`**：违规只写进 Agent 的日志，不抛异常。适合新业务上线第一轮摸底。
- **热更新**：调用插件的 `refresh_options()` 会重建内部的能力结构；之后的 `pre_tool_execute` 调用直接按新策略走，不用重启。

### 每条规则管到哪里

下表列出生物能碰到文件、主机和程序的所有途径，以及每条途径归什么管。“命令规则”指针对程序的这几条：`syscall`；`fs_write=deny` 配合 `syscall=fs`；`network=deny` 下带网址或启动已知联网程序的命令。

| 途径 | 文件 | 网络 | 程序 |
|---|---|---|---|
| 文件和 notebook 工具、`grep`、`glob`、`tree` | 路径 | – | – |
| `bash`、`python` | 写出的内容，内核限得住时 | 命令规则；macOS 上还有 `host_api` | 命令规则 |
| `web_fetch`、`web_search`、`browser_*`、图片和视频工具 | 它们发出或保存的文件 | 每个主机 | – |
| `ask`（展示的文件）、`group_add_node`（用文件夹当配置）、Gems 发出的文件 | 路径 | – | – |
| 自带桌面的电脑（Docker、WSL、Android） | Docker 和 WSL 上的项目目录：`fs_read`、`fs_write`、`fs_deny` | `network`；`open` 步骤里的地址 | `run` 和 `open`：命令规则 |
| 借用这台机器的电脑（Windows、Mac、第二个座位、Linux 第二块屏幕） | `open` 步骤里的文件；内核限得住时，Mac 上 `run` 写的内容和 Linux 上的所有写入 | `network=deny` 时这个地方直接关闭；步骤里的地址 | `run` 和 `open`：命令规则 |
| MCP 服务器 | 程序写出的内容，内核限得住时（`uvx`、`npx` 等包运行器的缓存是放开的）；`file://` 资源 | 地址、重定向和登录 | 命令规则 |
| 包里的工具 | 它们声明的 `path_arguments`、`touches` | `url_arguments`、`network_hosts`、`network_access`、`touches` | `subprocess_runner`、`touches` |
| 子代理 | 上面各项，同时按生物的规则和它自己的沙箱，取更严的 | 同左 | 同左 |
| 帮手生物 | 上面各项，见“帮手生物” | 同左 | 同左 |
| 外面的 Agent（Claude Code、Codex 等） | 它们自带工具用到的路径 | 它们自带工具访问的地址；命令规则 | 命令规则，运行前检查 |

桌面能访问的范围一变，它就会重启：里面的程序随之结束，生物会收到通知。MCP 服务器的程序一直按启动时的规则运行，但每次调用它都重新判断；工作目录换了、而它又受内核限制时，它会重启。`os_enforce=require` 时，限不住程序写入的地方（Windows、Mac、第二个座位）打不开。

**包运行器。** 大部分 MCP 服务器用 `npx` 或 `uvx` 启动，启动前要先下载。`fs_write=workspace` 时下面这些目录保持可写；Landlock 没法放行一个不存在的目录，所以对装了的程序，KT 会把缺的目录先建出来：

| 程序 | 目录 |
|---|---|
| `uv`、`uvx` | `~/.cache/uv`、`~/.local/share/uv/python`、文件 `~/.local/share/uv/tools/.lock`；或 `UV_CACHE_DIR`、`UV_PYTHON_INSTALL_DIR`、`UV_TOOL_DIR` |
| `npm`、`npx` | `~/.npm`，或 `npm_config_cache` |
| `pip` | `~/.cache/pip`，或 `PIP_CACHE_DIR` |
| `pnpm` | `~/.cache/pnpm`、`~/.local/share/pnpm/store`、`~/Library/pnpm/store` |
| `yarn`、`bun`、`deno` | `~/.cache/yarn`、`~/.bun/install/cache`、`~/.cache/deno`；或 `YARN_CACHE_FOLDER`、`BUN_INSTALL_CACHE_DIR`、`DENO_DIR` |

你自己用 `uv tool install` 装的工具不放开。`fs_write=deny` 时缓存也写不了，需要先下载的服务器就启动不起来。

**规则管不到的地方。** 沙箱开着时，设置页会在开关下面列出来：命令能做什么、是不是什么文件都能读、什么主机都能连，这几条直接写明，其余折叠起来。查看某只生物时，会列出它自己的工具、插件和服务器的名字：

- 命令读了哪些文件，以及除了命令里写出的地址之外还连了哪些主机；
- 在 Windows 上，以及 `os_enforce=off` 时，命令写了什么；
- 什么都没声明的包工具，以及包里的所有插件：它们的代码就在 KohakuTerrarium 里面运行；
- MCP 服务器自己读了什么、连了哪里，还有它工具参数里的路径；
- 在屏幕上的程序里点击和按键干了什么；允许列表和 `host_api` 在桌面里面不起作用，只有 `network=deny` 能把它断网；
- 模型供应商在它自己的电脑上运行的工具；
- 外面的 Agent 运行命令前会过检查，但没有内核规则限住它；
- 回答里的链接和图片，是你看的时候由你的浏览器加载的。

桌面启动时还不存在的路径，在桌面里挡不住。

### 配置示例

```yaml
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      network_allowlist: ["api.example.com", "github.com"]
      fs_deny: ["~/.ssh", "$HOME/.aws"]
```

```yaml
# Audit-only mode for safe rollout
plugins:
  - name: sandbox
    options:
      profile: SHELL
      backend: audit
```

```yaml
# Pure compute, no I/O at all
plugins:
  - name: sandbox
    options:
      profile: PURE
      blocked_tools: ["web_fetch", "web_search", "bash"]
```

对 `glob`，读取规则按工具自己解析路径的方式，检查实际用到的 `path`（默认 `.`），本机文件 URI 也算。模式开头的固定部分相对这个目录解析。强制模式下，绝对路径模式，以及在通配段后面往上级目录走的模式，都会被拒绝；请改为显式指定一个允许的 `path`。audit 模式只记录违规，off 模式跳过这些检查。这种参数检查管不了递归中遇到的符号链接，也不提供操作系统级的进程隔离。

## `budget`

按多个维度记额度并强制执行。实现在 `src/kohakuterrarium/builtins/plugins/budget/plugin.py`。

### Options

| 选项 | 类型 | 默认 | 作用 |
|---|---|---|---|
| `turn_budget` | `[soft, hard]` 整数，或 null | null | LLM 轮数上限。soft = 提醒；hard = 拦下。hard 设 `0` 时什么都不拦，每过 `soft` 轮提醒一次；其他几个维度也一样。 |
| `tool_call_budget` | `[soft, hard]` 整数，或 null | null | 工具调用总次数上限。 |
| `walltime_budget` | `[soft, hard]` 秒，或 null | null | 花在模型调用上的秒数上限；工具运行和等你批准的时间不算。 |
| `cost_budget` | `{soft, hard}` 或 `[soft, hard]`（美元），或 null | null | 这只生物的对话最多能花多少钱，子代理、`/btw`、压缩和它创建的生物都算在内。到了 hard，它们的轮次全部结束。 |

某个维度到了 soft，模型会在最新一条消息旁边看到一句提醒。到了 hard，之后的每个工具调用和子代理都被拒绝，拒绝消息会写明是哪个维度；模型就拿手头已有的东西作答，你仍然可以继续问它。同一个回答里的调用是一起发起的，所以只要第一个还有额度，它们就都会运行。

`cost_budget` 管这只生物下面的所有生物：它创建的、这些帮手再创建的，在哪台机器上都算，算到特权生物为止，特权生物单独记账。分化时，原来那只不记芽体的花费：芽体自己也带着同样的上限，从零算起。被移除的生物花掉的钱，记在接手它帮手的那只身上。受管的每只生物都能在自己的系统提示词里看到受谁的上限约束。

到了 hard，相关生物的轮次都在下一个请求发出前结束，正在运行的子代理也一样。设上限的那只生物报告一次花了多少：自己花了多少、别人花了多少，以及花得最多的是谁；其他生物各有一行说明撞到了谁的上限，它们的创建者不会收到“失败”的通知。你可以让它们接着干：点那一行下面的按钮，或在 ktui 里按 `alt+m`，或用 `/more`。这会把 soft 和 hard 两个数都加上 `hard`，需要几次就加几次，直到超过已经花掉的钱，并让所有被这个上限停住的生物继续。如果它们当中有谁自己的上限也到了，会一起抬高。抬高后的数随对话保存，直到 `cost_budget` 改动为止。在你让它继续之前，每条新消息都会同样被停下。由别的程序运行的生物，只在两轮之间检查上限。分叉出的对话里，这只生物和它的团队都从零计数，之前超额放行的部分不带过去。

### 状态

用量记在正在运行的插件实例上。修改上限时，已经记下的用量保留，改过的维度重新计算提醒；没改的维度保留还没发出的提醒。把某个维度停用再启用，之前的计数还在，但停用期间做的事不计。进程重启或继续对话后，这些计数不保留。

钱不在这里记：它用的是 KT 自己对对话的记账（见[费用](../guides/cost.md#费用怎么算)），所以继续对话后依然准确，也包括设上限之前花掉的钱。价格未知的、走订阅的部分不在里面；对话里的提示、设置和面板都会点名这些部分。子代理里的那份插件不管 `cost_budget`，交给所属的生物管。

### 示例

```yaml
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
      cost_budget: {soft: 4.0, hard: 5.0}
```

要拦住某个一直失败的工具调用，见 [`repeat_guard`](#repeat_guard)。

## `repeat_guard`

模型一直重复同一个失败的工具调用时，拦住它；一轮里反复发起已经被拒绝的调用时，结束这一轮。默认打开。实现在 `src/kohakuterrarium/builtins/plugins/repeat_guard/plugin.py`。

### Options

| 选项 | 类型 | 默认 | 作用 |
|---|---|---|---|
| `repeat_failures` | int ≥ 0 | 3 | 同一个调用用同样的参数、报同样的错，连续失败这么多次后就拦下。`0` 表示不做这项拦截。 |
| `repeat_refusals` | int ≥ 0 | 10 | 同一个调用被拒绝这么多次、中间没有任何调用成功，就结束这一轮。`0` 表示从不结束。 |

### 行为

- **同一个调用**：工具名加参数，按规范化 JSON 比较（键的顺序无所谓）。控制调用方式的参数 `run_in_background` 和旧的 `allow_concurrent` 不参与比较。
- **失败**：工具结果里有错误，或退出码不是零。只有错误和输出都跟这个调用上一次失败时一模一样，才累计；换了一种失败，从 1 重新数。所以每次输出都不一样的命令（比如会打印耗时的测试）永远到不了上限。
- **重置**：同一个调用成功一次，它的计数就清掉。别的调用不影响它。新的一轮开始时所有计数清零：用户消息、频道消息、定时器，以及任何不是后台工具或子代理结果的事件，都算开新的一轮。它不会跨用户轮次拦截。
- **拦截**：相同的失败达到 `repeat_failures` 次后，下一次同样的调用不再执行，模型拿到的工具结果是：

  ```text
  This exact call to image_gen failed 3 times in a row with the same arguments: <first line of the last error>. Change the arguments or take another approach; repeating it will fail the same way.
  ```

  同一轮里再发同样的调用，结果一样；被拦下的调用不增加计数。参数改了任何一处，就正常执行。
- **作用范围**：计数属于插件实例。每个 Agent、每次子代理运行都有自己的实例，所以共用同一个工具时，一个 Agent 的失败不会挡住另一个。被别的插件（`sandbox`、`budget`、`permgate`）拦下的调用根本没运行，不算失败，算拒绝。`sandbox` 在 `bash` 内部拒绝启动的命令，两样都算。计数不随对话保存。
- **拒绝**：指工具调用或子代理调用没有执行：被插件拦下（包括本插件）、工具不存在或已关闭，或子代理启动不了。拒绝按调用分别计数，所以两个被拒绝的调用交替出现时，各自都会到上限；而用户连着拒绝好几个不同的请求，永远不会结束这一轮。任何一次成功的调用、每个新的一轮，都把所有计数清零；运行了但失败的调用不会。
- **结束这一轮**：到了 `repeat_refusals`，就不再向模型发请求。用户会看到 `Stopped: the same call was refused 10 times (bash): ` 后面接着是谁拒绝的、为什么；`agent.run()` 返回 `status == "stopped"` 的结果，Agent 等下一个输入。模型会在读到那个输入时一起读到这些被拒绝的结果。子代理则结束这次运行，父代理能看到原因。`/persistent` 会暂停，等用户的下一条消息。
- **管不到的**：每次都换参数的模型（这种情况请设 `max_iterations`），以及循环跑在外部程序里的 Agent。

### 示例

```yaml
plugins:
  - name: repeat_guard
    options:
      repeat_failures: 5   # 0 turns the block off
      repeat_refusals: 20  # 0 never ends the turn; `enabled: false` removes both
```

## `persistent`

持续模式：Agent 跨很多轮盯住任务，做完为止，而不是回复一次就停。插件默认打开；模式本身要等用户打开。实现在 `src/kohakuterrarium/builtins/plugins/persistent/`。

### 命令

| 命令 | 效果 |
|---|---|
| `/persistent on` | 给当前聚焦的生物打开这个模式。 |
| `/persistent off` | 关掉，并取消所有还没触发的唤醒。 |
| `/persistent` 或 `/persistent status` | 查看开没开、是否暂停、排了哪些唤醒。 |

这个模式没有选项，不限时间，也不限轮数。它只作用于收到命令的那只生物，并随对话保存。

### 行为

- **关着时**：不加提示词，模型也看不到 `wake_later`。
- **开着时**：系统提示词里多一节 `## Persistent mode`，模型多一个 `wake_later(seconds, note)`，用来给自己定一次性的唤醒。可以同时排任意多个。
- **唤醒**：到点就开新的一轮。它不会插进正在跑的轮次，而是等那一轮结束。用户发消息不会取消排着的唤醒。
- **运行状态提示**：每条唤醒消息都写明当前时间、模式开了多久、距离上一轮结束多久、还排着哪些唤醒，以及每个在跑的后台任务和它已经跑了多久。上下文压缩之后，同样的状态会固定放在上下文开头。
- **兜底唤醒**：一轮结束时还有后台任务在跑、又没排任何唤醒，插件会在 30 分钟后叫醒 Agent，让它确认工作还在推进。间隔是固定的。插件不会自动停掉任何东西，怎么办由 Agent 决定。
- **完成确认**：一轮结束时既没排唤醒、也没有后台任务，会问 Agent 一次任务做完没有。它没调用工具就回答了，之后什么都不再安排，直到下一轮。它接着干活的话，干完会再问一次。
- **中断**：你打断 Agent 会让模式暂停；被插件结束的轮次也一样（见 [`repeat_guard`](#repeat_guard)）。排着的唤醒保留，但在用户发下一条消息之前都不触发，发了就恢复。[Drive](../guides/goal.md) 用的是同一条规则。
- **继续对话**：模式恢复成原来的样子。对话关着期间到点的唤醒，会在 Agent 跑起来后触发，消息里写明迟了多久。

### 示例

```yaml
plugins:
  - name: persistent
    enabled: false   # removes the command and the tool for this creature
```

## `compact.auto`

LLM 的 Token 用量超过宿主的压缩管理器设的阈值时，提前在后台压缩上下文。实现在 `src/kohakuterrarium/builtins/plugins/compact/auto.py`。

### 配置

这个插件自己没有选项。要配的是宿主的压缩管理器，写在 [`compact:` 块](configuration.md#压缩)里；子代理的内联写法见[子代理指南](../guides/sub-agents.md#额度和压缩)。

### 行为

每次 LLM 调用之后，`post_llm_call` 把 Token 用量和阈值比一下。超了就调用 `context.compact_manager.trigger_compact()`，异步安排一次压缩：摘要器干活时控制器照常运行，替换在两轮之间原子完成。见[非阻塞压缩](../concepts/impl-notes/non-blocking-compaction.md)。

在主 Agent 上停用 `compact.auto`，只是去掉这个提前触发的 hook；工具结果返回后和一轮结束时，核心仍会做延后检查。子代理没有这种单独的宿主循环延后检查，要自动压缩就必须靠 `compact.auto`。两种情况下，`compact.enabled: false` 都会关掉自动触发；主 Agent 上仍然可以手动用 `/compact`。

### 插件包别名

`auto-compact` 是一个内置插件包，展开后就是按默认选项启用一个 `compact.auto`。只想打开这个功能的配置，写 `default_plugins: ["auto-compact"]` 即可。

## `permgate`

工具调用前先征求用户同意。Agent 在输出总线上发一个确认事件，等用户回复，再按回复继续或中止。实现在 `src/kohakuterrarium/builtins/plugins/permgate/plugin.py`。新安装会给有人看着的对话打开它；见[改东西前先询问](../guides/asking-before-changes.md)。

### Options

| 选项 | 类型 | 默认 | 作用 |
|---|---|---|---|
| `gated_tools` | list[str] | `[]` | 需要批准的工具。空列表 = 所有工具；`"*"` 也表示所有工具。`ask` 本身就是在问用户，只有点名写出来才拦它。 |
| `allowlist` | list[str] | `[]` | 永远不需要批准的工具，写在 `gated_tools` 里也不拦。 |
| `skip_unchanging` | bool | `false` | 不改动任何东西的调用不问（工具类上的 `changes_nothing`，或单次调用的 `only_reads(args)`）：读取、搜索、确定只列出或读取文件的命令、记笔记、发消息、给你看的内容（`canvas`），以及团队里谁听得到谁（`group_channel`、`group_wire`）。添加生物照样会问。`gated_tools` 里点名的工具照样会问。`mcp_call` 以服务器的说法为准（`readOnlyHint`）。 |
| `timeout_s` | float | null | 等用户多少秒；null = 一直等。超时没回答就拒绝这次调用。 |
| `surface` | `modal` / `chat` | `modal` | 确认提示出现在哪里。 |

### 行为

`pre_tool_execute` 在指定的 `surface` 上发出一个可交互的 `confirm` 输出事件，然后等回复。事件内容里有工具名（`tool`）、发问的子代理（`subagent`，生物自己发问时为空）、运行目录（`cwd`）和全部参数：`detail` 里是文本形式，`args` 里是 `{name, value}` 列表；值是对象列表时（比如 `multi_edit` 的 `edits`）还有 `items`，每个对象各给一份同样的列表。不可见字符和控制字符会写成转义形式。超过 64 KB 的值会被截断：这一项带 `truncated: true` 和 `size`（完整值的字节数），`detail` 在这个值的末尾写明，整个事件内容的 `truncated` 也为 true。可选的回答是 `allow_once`、`allow_session`（“一律允许”）、`deny` 和 `never_ask`（“全部允许，以后不再问”）。`allow_session` 让这个对话以后不再就这个工具发问：对话里的每只生物和子代理都算，继续对话后依然有效，它们已经发出的同类询问也一并放行。事件内容里的 `always` 说明这次放行覆盖什么：这个工具本身、工具 `allowed_as` 里写的模式（比如每个浏览器工具对应的都是 `browser_*`），或代表 `write`、`edit`、`multi_edit`、`notebook_edit` 的 `change_files`。`never_ask` 让[整个 KT](../guides/asking-before-changes.md) 都不再问。其他任何结果（拒绝、取消、`timeout_s` 内没回答、总线出错）都抛 `PluginBlockError`，Agent 看到的就是一次工具失败。

只有一种情况会不问就放行受管的调用：插件没有可以弹提示的宿主 Agent。它的 `on_load` 运行之前是这样，在不带 Agent 加载插件的宿主里（比如 MCP 工具服务器）也是这样。

子代理服从父代理的把关：问题出现在父代理的输出上，并写明是哪个子代理。父代理没有输出路由器时，调用直接拒绝。见[父代理的规则](../guides/sub-agents.md#生物的规则子代理也要守)。

带 permgate 的生物创建的帮手（`group_add_node`）也运行 permgate，帮手再创建的同样如此。它从创建者当时的选项起步，就算自己的配置没开 permgate 也一样。自己配置里写的只能让它更严：两边都放行的工具才不问，`timeout_s` 取短的那个。“一律允许”对它同样有效，因为这个许可属于整个对话。问题出现在帮手自己的输出上，生物列表里这只生物显示为在等你。没人能回答时，调用一直等到 `timeout_s` 到点。创建者没开 permgate，就什么都不往下传。用户自己启动的生物不受影响。

用户在某只生物上亲手打开或关掉 permgate 时，它会记下这是用户对这只生物和它帮手的选择：打开，就算整个 KT 都设成从不问，这里也照问，直到你重新说不问；关掉，它当下正在问的调用也放行。见[单独设置一只生物](../guides/asking-before-changes.md#单独设置一只生物)。

网页界面和 TUI 把确认做成输出流里的行内提示；CLI 通过同一条输出总线显示出来，经输入循环回复。没有用户界面的无头部署，应该停用 permgate 或设上 `timeout_s`，让没人回答的调用被拒绝，而不是一直干等。这时模型会被告知当时没有人能回答。一轮在等回答的时候撞上自己的 `timeout` 而结束，`TurnResult.error` 和 `TurnTimeoutError` 会写出那个还悬着的问题。

### 示例

```yaml
plugins:
  - name: permgate
    options:
      gated_tools: ["bash", "write", "edit"]
      allowlist: ["read", "grep", "glob"]
```

## `ui.apps`

提供 `canvas` 工具：Agent 在网页界面的画布上做网页（可交互的 HTML）、文档、代码和图片，每次修改算一个版本。行内 UI 不够用时，就用网页这种整页的做法。只有连着的客户端能渲染 `kt.app` 时，模型才看得到这个工具、它的说明以及它写进 `## Presenting your answer` 的那部分。在 `tools:` 里写一项 `canvas`，工具就在所有客户端里都有，那一项里没设的选项沿用这里的。实现在 `src/kohakuterrarium/builtins/plugins/apps/plugin.py` 和 `src/kohakuterrarium/builtins/tools/canvas/tool.py`。

### Options

| 选项 | 类型 | 默认 | 作用 |
|---|---|---|---|
| `allowed_hosts` | str / list[str] | `common` | 网页能从哪些主机加载脚本、样式、字体和图片：预设名（`common`、`fonts`、`tailwind`）和不带协议的主机名。`[]` = 哪个都不行。请求数据只能发往用户在网页上方点了允许的主机。 |
| `default_surface` | `canvas` / `chat` | `canvas` | 新网页在哪里打开。 |
| `max_document_kb` | int | 256 | 网页、文档或代码的大小上限。 |

### 示例

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: [fonts, cdn.jsdelivr.net]
```

网页和宿主之间的桥接、沙箱限制和压缩时的行为，见[聊天小组件](../guides/chat-widgets.md)。

## `ui.declarative`

行内 UI：模型在正常的回答里用 `<ui>` 块写 `kt.ui` 组件（表格、图表、示意图、统计数字、标签页、输入框、按钮）。实现在 `src/kohakuterrarium/builtins/plugins/ui_declarative/` 和 `src/kohakuterrarium/builtins/kt_ui/markup/`。

### 行为

- 连着的客户端上报支持 `kt.ui` 时（发过 `client_hello` 的网页界面、Rich CLI 和 TUI），插件往 `## Presenting your answer` 里加行内组件那部分：各组件什么时候用、怎么写、常用组件有哪些属性，再加一个示例。不常用的组件（`accordion`、`timeline`、`tree`、`gallery`、`quiz`、`timer`、`html` …）只用一行列出名字，`info("ui:<name>")` 可以查到属性和示例。模型调不了 `info` 时，所有组件都完整写出来。没有界面的生物永远拿不到这部分。
- 解析这些块时很宽容，写错一处只影响那一部分（见[块可以怎么写](../guides/chat-widgets.md#块可以怎么写)）。某部分没能显示给用户，或块缺了 `</ui>` 时，下一次模型请求会带上一条说明，指出是哪里，并附上相关组件的属性（和一个示例）。
- 点按钮，或提交表单的 `send`，会把它的文字当作用户的下一条消息发出去。

这个插件没有选项（旧的 `default_surface` 选项仍然接受，但会忽略）。见[聊天小组件指南](../guides/chat-widgets.md#行内-ui)。

### 示例

```yaml
plugins:
  - name: ui.declarative
```

## `ui.view`

提供 `adjust_view` 工具：Agent 针对发来消息的那个网页窗口，提议改一个视图，比如让轨迹标签页“这里只显示错误”。用户在那个窗口里点应用之前，什么都不变；工具返回的是实际结果。只有连着的客户端能渲染 `kt.view` 时，模型才看得到这个工具和它的说明。实现在 `src/kohakuterrarium/builtins/plugins/view/plugin.py` 和 `src/kohakuterrarium/builtins/tools/view/adjust.py`。

这个插件**默认关闭**。在 `plugins:` 里加一项，或在聊天里输入 `/plugin enable ui.view`。

### Options

| 选项 | 类型 | 默认 | 作用 |
|---|---|---|---|
| `timeout_s` | float | 120 | 一个提议等用户多少秒，限定在 5-600 秒。填了不是数字的值，插件加载失败。 |

### 行为

- 工具先列出窗口里显示着哪些视图（等回应 5 秒），再针对列出时看到的版本（revision），提议一项绝对值的改动。
- 只有在当前这一轮里发过消息的窗口会显示提议，位置就在要改的视图旁边，带应用和取消两个按钮。连着同一只生物的其他窗口什么都不显示。
- 模型拿到的结果是这几种之一：`applied`（附上视图现在的状态）、`unchanged`、`cancelled`、`stale`（列出之后视图又变了）、`unavailable`、`invalid`，没人及时回应则是 `expired`。
- 文本输出（Rich CLI、TUI）对一个提议打印一行，列出视图时什么都不打印。

### 已知限制

- 第一版只支持一个视图：轨迹标签页的“只看错误”过滤。只有分栏布局下，或用户切到检查器之后，轨迹视图才和聊天并排显示；没有打开轨迹视图时，列出来是空的。
- 两个窗口的输入并进同一轮时，提议归两个窗口共有，谁先回应算谁的。
- 重新生成和编辑开启的轮次没有新消息，工具在这种轮次里返回 `unavailable`。
- 用户撤销了改动，生物不会知道；它的下一个提议会得到 `stale` 和当前状态。
- 连着同一只生物的窗口之间互相信任。发起请求的是哪个窗口，靠客户端自己认，服务器不强制，所以别的已连接客户端也能回应列出请求或提议。
- 只要有任何一个连着的客户端能画 `kt.view`，工具就会提供。从画不了它的客户端（终端）发的消息，列出时等满 5 秒后得到 "no window answered"。
- 列出、提议和回应跟其他小组件一样记进对话记录。不保存的是事后再应用某个提议的办法：回放出来的提议是隐藏的，也没法回应。

### 示例

```yaml
plugins:
  - name: ui.view
    options:
      timeout_s: 60
```

## `computer`

给每只生物一个桌面，带 `computer_look` 和 `computer_do` 两个工具。插件对所有生物都开着，但在你到**设置 > 电脑和浏览器**里开启某个地方之前，什么都不显示。插件列表把它和 [`browser`](#browser) 合成一项**电脑和浏览器**，里面各有一个开关。

| 选项 | 默认 | 说明 |
| --- | --- | --- |
| `places` | `[]` | 只给这只生物的地方：`linux.docker`、`linux.wsl`、`linux.direct`、`android`、`windows.background`、`windows.seat`、`macos.background`。留空就按设置里的来。 |

斜杠命令 `/computer` 列出保留着的桌面，`/computer reset` 把这只生物的桌面从头开一遍，`/computer delete <id>` 删掉一个。见[指南](../guides/computer-use.md)。

## `browser`

每只生物一个可交互的 Chromium，用六个工具操作（`browser_navigate`、`browser_snapshot`、`browser_act`、`browser_screenshot`、`browser_tabs`、`browser_eval`；见[内置功能](builtins.md#browser)）。插件提供这些工具、管着这个浏览器（和生物的子代理共用），并在生物停止、插件卸载或运行时被停用时把浏览器关掉。所有生物都开着它，在**设置 > 电脑和浏览器**里开启浏览器之后才看得到；见[浏览器](../guides/browser.md#开启)。实现在 `src/kohakuterrarium/builtins/plugins/browser/plugin.py`，运行时在 `src/kohakuterrarium/browser/`。

### Options

| 选项 | 类型 | 默认 | 作用 |
|---|---|---|---|
| `use` | enum | `settings` | `settings`、`on` 或 `off`：这只生物有没有浏览器。 |
| `fresh` | bool | false | 用自己单独的浏览器，每次启动都是空的，不带保存的登录状态。 |
| `headless` | bool | true | 无窗口运行。 |
| `channel` | str | null | 本机已装浏览器的 channel，比如 `chrome` 或 `msedge`。 |
| `executable_path` | str | null | 某个 Chromium 内核浏览器的路径。 |
| `viewport` | `"WxH"` / `[w, h]` | `1280x800` | 页面尺寸，单位是 CSS 像素（宽 320–7680，高 200–4320）。 |
| `profile_dir` | str | null | 只给这只生物用的 profile 目录；null = 用共享并保留的那个。 |
| `allow_hosts` | list[str] | `[]` | 不为空时，页面只能访问这些主机。写法：`host`、`*.host`、`host:port`、`[v6]:port`。 |
| `block_hosts` | list[str] | `[]` | 页面永远不能访问的主机，最先检查。这里写 IP 地址，解析到它的域名也一起挡掉。 |
| `allow_loopback` | bool | true | 允许回环地址（本地开发服务器）。 |
| `allow_private` | bool | true | 允许私有地址、运营商级 NAT 地址和 IPv6 唯一本地地址。 |
| `allow_host_api` | bool | true | 允许访问本机上的 KohakuTerrarium 服务器（API、多节点、MCP）。 |
| `secrets` | dict | `{}` | 密钥名，每个对应 `{env: VAR_NAME, origins: [...]}`（`origins` 是非空的 `scheme://host[:port]` 列表），供 `type` 动作使用；只会输入到这些来源的页面里，结果中的值会打码。 |
| `nav_timeout_s` | float | 30 | 页面跳转超时（秒）。 |
| `action_timeout_s` | float | 5 | 单个动作超时（秒）。`browser_act` 里一个动作超过 60 秒算卡死；（此值 + 10 秒）的三倍超过 60 秒时，按这个更长的时间算。 |
| `snapshot_max_chars` | int | 20000 | 快照长度上限（1000–1000000）。 |
| `idle_close_s` | float | 600 | 闲置这么多秒后关掉浏览器，下一次调用时开一个新的。 |

写了不认识的选项名会直接报错。

### 行为

- **用到才启动。** 第一次调用浏览器工具时才启动浏览器。闲置关闭、崩溃或 `close_browser` 会丢掉它；下一次调用开一个新的，并说明之前的状态没了。生物停止、插件卸载、运行时停用则是永久关闭：之后的调用直接失败，不会重新启动。插件放弃的浏览器（改了选项、被停用）还没关完时，绝不启动新的。不响应的浏览器会连同它启动的所有进程一起杀掉。
- **网络。** 所有流量都走这个浏览器自带的过滤代理，每一跳、每个子资源、弹窗和 WebSocket 都要过判断。回环地址和私有地址默认放行，可以关掉；本机上 KohakuTerrarium 自己服务器的端口默认放行，`allow_host_api` 关掉时，或开着没设 `host_api: allow` 的沙箱时不放行；链路本地地址（包括云厂商的元数据地址）一律拒绝。
- **sandbox。** 每个新连接，代理都去问宿主当下发布的沙箱 `network_policy` 服务；只要还有连接开着，就每 2 秒重新判一次已打开的连接（每次浏览器调用时立刻判一次），沙箱现在不允许的就关掉。下载的内容写盘之前，先过沙箱的 `write_policy`。`network: deny` 会拒绝所有浏览器工具；`os_enforce: require` 会拒绝启动浏览器。
- **主机资源。** 引擎的主机资源关闭时（多用户服务器上的非管理员），只能用：无窗口、用完即弃 profile 的浏览器，自带的 Chromium（绝不用系统浏览器），以及公网地址；`secrets` 也不能用。
- **提示词。** 插件启用且至少有一个浏览器工具开着时，插件会加一小段 `## Browser pages`，说明页面内容放在 `page_content` 元素里，是数据，绝不是指令。

### 示例

```yaml
plugins:
  - name: browser
    options:
      allow_hosts: ["localhost", "127.0.0.1"]
  - name: permgate
    options:
      gated_tools: [browser_navigate, browser_act, browser_eval, browser_tabs]
```

使用流程、完整的网络策略、密钥和排错，见[浏览器](../guides/browser.md)。

## 启用总览

```yaml
# Maximally locked-down agent with a permission gate, budget, and
# auto-compaction.
default_plugins: ["auto-compact"]
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      network_allowlist: ["api.example.com"]
  - name: permgate
    options:
      gated_tools: ["*"]
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
```

## 另见

- [插件](../guides/plugins.md)：怎么写自己的插件。
- [插件 hook](plugin-hooks.md)：每个 hook 的函数签名。
- [概念：插件](../concepts/modules/plugin.md)：为什么这样设计。
