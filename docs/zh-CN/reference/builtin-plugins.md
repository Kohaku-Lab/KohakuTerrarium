---
title: 内置插件
summary: 框架附带的运行时插件参考：sandbox、budget、repeat_guard、permgate、compact.auto、ui.apps、ui.declarative、ui.view、browser。
tags:
  - reference
  - plugins
  - builtin
---

# 内置插件

KohakuTerrarium 附带以下运行时插件。它们在框架里没有任何特权，用的
是和用户插件一样的 hook。它们在 Agent 启动时被自动发现；config 用
和其他插件一样的 `plugins:` 块来启用。

框架与插件的界线，以及 sandbox 插件的逐步说明，见
[插件指南里的实例](../guides/plugins.md#实例为什么-sandbox-是插件不是框架功能)。

| 名称 | Priority | Hooks | 实现 |
|------|----------|-------|------|
| [`sandbox`](#sandbox) | 90 | `pre_tool_execute`、`runtime_services`、`on_load` | 文件 / 网络 / 子进程能力闸门。 |
| [`budget`](#budget) | 5 | `on_request`、`pre_llm_call`、`post_llm_call`、`pre_tool_execute`、`post_tool_execute`、`pre_subagent_run`、`get_prompt_content` | 轮次 / 工具调用 / 墙钟 / 金额预算记账。 |
| [`repeat_guard`](#repeat_guard) | 10 | `pre_tool_execute`、`post_tool_execute`、`on_call_end`、`on_event` | 阻挡一直以同样方式失败的工具调用；结束反复发出被拒绝调用的轮次。 |
| [`persistent`](#persistent) | 50 | `contribute_tools`、`contribute_user_commands`、`get_prompt_content`、`get_tool_visibility`、`on_event`、`on_turn_end`、`on_interrupt`、`on_compact_end` | `/persistent`：让 Agent 持续处理任务、自行唤醒，直到任务完成的模式。 |
| [`compact.auto`](#compactauto) | 30 | `post_llm_call`、`on_load` | 在高 Token LLM 调用之后触发 context 压缩。 |
| [`permgate`](#permgate) | 100 | `pre_tool_execute`、`on_load` | 交互式用户批准工具调用。 |
| [`ui.apps`](#uiapps) | 50 | `contribute_tools`、`presentation_contribution` | 加入 `canvas`：聊天旁边的网页、文档、代码与图片。 |
| [`ui.declarative`](#uideclarative) | 50 | `presentation_contribution`、`pre_llm_call` | 行内 UI：回答里的 `<ui>` 组件（渲染器 `kt.ui`）。 |
| [`ui.view`](#uiview) | 50 | `contribute_tools` | 加入 `adjust_view`：Agent 提出视图修改，由用户套用（渲染器 `kt.view`）。默认关闭。 |
| [`browser`](#browser) | 0 | `contribute_tools`、`runtime_services`、`pre_tool_execute`、`get_prompt_content`、`on_disable` | 由六个 `browser_*` 工具驱动的交互式 Chromium。 |
| [`computer`](#computer) | 50 | `contribute_tools`、`runtime_services`、`pre_llm_call`、`get_prompt_content`、`get_tool_visibility` | 生物自己的桌面，以 `computer_look` 与 `computer_do` 操作。 |
| `goal` | 50 | `contribute_user_commands` | `/goal`：生物会跨越许多轮持续进行的事。见 [驱力与 /goal](../guides/goal.md)。 |
| `gems` | 40 | `contribute_tools`、`get_prompt_content`、`get_tool_visibility` | [Gems](../guides/gems.md) 的工具（`kt_*`）与提示词。由 KT server 为 Gems 打开；在其他生物里不增加任何东西。 |

priority 低的先运行，`pre_*` 和 `post_*` hook 都一样。一个工具调用依次经过 `browser`、`budget`、`repeat_guard`、你自己的插件（没写就是 50）、`sandbox`，最后是 `permgate`。因此 `sandbox` 判断的是工具真正收到的参数，前面的插件改写过也一样；而只有其他插件都没拒绝的调用才会来问你。会改写参数的插件请用低于 90 的 priority，只观察的插件用高的，例如 1000。

子代理有 `repeat_guard`、它自己那一项里的插件，以及父代理 `default_plugins` 里的插件。父代理的 `sandbox` 与 `permgate` 也会判断它的调用；父代理其他插件的提示词和 hook 不会到它那里。

插件没有的选项不会有任何作用，启动时会说出来，并指出你可能想写的名称。

`browser`、`computer`、`persistent`、`repeat_guard`、`ui.apps` 与 `ui.declarative` **默认打开**，生态瓶里每只生物的 `goal` 也是；其他插件默认关闭。`browser` 和 `computer` 在设置里打开浏览器或一个地方之前不加入任何东西。`persistent` 只有在用户用 `/persistent on` 打开模式期间才加入提示词与工具。`repeat_guard` 不加入提示词，也不加入工具；两个 `ui.*` 在连着的客户端画得出它们的渲染器之前不加入任何东西，所以无头的生物不会从它们得到提示词或工具。在 `plugins:` 里加一项就能关闭：

```yaml
plugins:
  - name: ui.apps
    enabled: false
```

只因默认而打开的插件会让步：它的某个工具名称已被设置的工具或另一个插件使用时，它会关闭并发出警告，不会让创建失败。用户在 会话的设置里的开关随会话保存，恢复时以它为准。KohakuTerrarium 自己的 MCP 工具服务器没有聊天客户端，启动时全部关闭。

## `sandbox`

硬性能力闸门。在不修改工具本身的前提下限制工具与子进程能做什么。
实现：`src/kohakuterrarium/builtins/plugins/sandbox/plugin.py`；能力配置文件：`src/kohakuterrarium/modules/sandbox/presets.py`。

### Options

| Option | 类型 | 值 | 默认 | 用途 |
|--------|------|----|------|------|
| `enabled` | bool | true / false | true | 总开关。 |
| `backend` | enum | `auto` / `audit` / `off` | `auto` | `auto` = 违规时阻挡；`audit` = 仅记录；`off` = 不强制。 |
| `profile` | enum | `PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL` | `WORKSPACE` | 能力配置文件。 |
| `fs_read` / `fs_write` | enum | `default` / `deny` / `workspace` / `broad` | 来自 profile | 文件读 / 写范围覆盖。 |
| `network` | enum | `default` / `deny` / `allow` | 来自 profile | 网络访问覆盖。 |
| `syscall` | enum | `default` / `pure` / `fs` / `shell` | 来自 profile | 可以运行哪些命令：`pure` = 一律不行，`fs` = `fs_write=deny` 时不行，`shell` = 一律可以。 |
| `fs_deny` | list[str] | 路径 | `[]` | 在内置列表之外再拒绝的路径（支持环境变量展开）。 |
| `network_allowlist` | list[str] | 主机名 | `[]` | `network=allow` 时的允许列表。空列表 = 网络允许时全允许。 |
| `os_enforce` | enum | `auto` / `require` / `off` | `auto` | 子进程的核心写入限制（macOS `sandbox-exec`、Linux Landlock）。`auto`＝支持时启用，`require`＝不支持时拒绝启动，`off`＝只做规则检查。 |
| `host_api` | enum | `deny` / `allow` | `deny` | 本机上使用同一设置目录的 KohakuTerrarium API 服务器（包括托管该生物的服务器）是否可达。`deny` = 工具、`network_policy` 服务与子进程都不能连接到这些服务器监听的端口，生物因而无法通过 HTTP API 修改自己的沙盒或其他会话。子进程仅在 macOS 上由核心拦截；在 Linux 上 shell 命令仍可连接。 |
| `fs_write_allow` | list[str] | 路径 | `[]` | 你指定的例外：即使在 `fs_deny` 之内也可写（`fs_write=deny` 时除外）。 |
| `locked` | bool | true / false | false | 拒绝运行时停用、修改选项与切换工作文件夹（HTTP 返回 409）。运行时只能打开不能关闭；以 `KT_SANDBOX_ALLOW_UNLOCK=1` 重启服务才能解锁。 |
| `blocked_tools` | list[str] | 工具名 | `[]` | 不论参数都不允许调用的工具。 |

### 各配置文件的内容

| Profile     | fs_read | fs_write   | network | syscall |
|-------------|---------|------------|---------|---------|
| `PURE`      | deny    | deny       | deny    | pure    |
| `READ_ONLY` | broad   | deny       | deny    | fs      |
| `WORKSPACE` | broad   | workspace  | allow   | fs      |
| `NETWORK`   | deny    | deny       | allow   | pure    |
| `SHELL`     | broad   | workspace  | allow   | shell   |

### 行为

- **沙盒自己出错时**：检查崩溃的调用会被拒绝，沙盒的选项写错时也一样。生物会读到是沙盒出错，不是它的调用有问题。对话上方有一条写着原因的警告，直到沙盒恢复正常；上面的按钮可以关掉沙盒（终端里用 `/plugin disable sandbox`）。`backend` 是 `audit` 或 `off` 时，调用照常继续。
- **路径范围**：`workspace` 允许工作文件夹（写入时还包括系统临时目录与用户缓存）；`broad` 到处都允许；`deny` 挡下所有路径。不论哪个范围，拒绝列表都优先：内置列表包含凭据与 shell 启动文件、`/etc` 与 KohakuTerrarium 的设置目录，再加上你的 `fs_deny`。选项写 `default` 表示使用配置文件的值。
- **网络闸门**：当 `network=allow` 且设置了 `network_allowlist` 时，
  只有列表上的主机能过；否则在网络允许时全过。当 `network=deny` 时，
  所有网络工具调用都会抛 `PluginBlockError`。插件内置一张以工具名称
  为键的表（`web_fetch`：其 `url` 参数；`web_search`：`duckduckgo.com`，
  除非工具自己声明主机），
  工具声明的 `url_arguments`、`network_hosts`、`network_access` 会加到
  这张表上（见 [自定义模块](../guides/custom-modules.md#声明网络使用)）。
  使用这些名称的工具即使什么都没声明也会受管制；每个主机或参数在一次
  调用中只检查一次。
- **内置工具需要列入允许列表的主机**（网页本身之外）：

  | 工具 | 主机 |
  |---|---|
  | `web_fetch`，`backend: auto` | 无；只有列出 `r.jina.ai` 时才会使用它 |
  | `web_fetch`，`backend: deepseek` | `api.deepseek.com` |
  | `web_search` | `duckduckgo.com`；`backend: codex` 为 `chatgpt.com`，DeepSeek 后端为 `api.deepseek.com` |
  | `image_gen` | 画图那个服务的主机：`chatgpt.com`、`api.x.ai`、`api.openai.com`、`generativelanguage.googleapis.com`、`openrouter.ai`，或供应商自己的 `base_url` 主机 |
  | `video_gen` | `api.x.ai`（结果从 xAI 自己的主机下载） |

  `web_fetch` 也会检查每一次重新导向；它的浏览器在过滤代理之后
  运行，因此脚本与嵌入文件同样遵守政策。DuckDuckGo 搜索只有在其他搜索引擎的
  主机也列出时才会询问它们。
- **网络政策服务**：启用时插件也通过 `runtime_services()` 发布
  `network_policy` 服务，供在工具 hook 之外创建连接的组件（例如过滤
  Agent）使用。`check(host, port)` 返回 `None` 表示允许，否则返回简短
  的拒绝原因，套用 `network` 与 `network_allowlist`；audit 模式下记录
  后允许。`mode` 为 `"allow"` 或 `"deny"`。`requires_os_confinement`
  在 `os_enforce=require` 生效时为真，表示绕过 `subprocess_runner` 起的
  进程会逃过它要求的核心约束。每次读取都跟随插件当下的选项。
- **写入政策服务**：启用时插件也发布 `write_policy` 服务，供在工具调用
  之外写入文件的组件（例如浏览器保存下载）使用。`check(path)` 返回
  `None` 表示允许，否则返回简短的拒绝原因（例如 `fs_write=deny`），
  判断与写入工具的路径参数完全相同：`fs_write`、工作区边界、`fs_deny`
  与 `fs_write_allow`。相对路径以 Agent 当下的工作文件夹解析（切换工作
  目录后跟着变）；在没有 Agent 的宿主（例如 MCP 工具服务器）里，以插件
  加载时的目录解析。audit 模式下记录后允许；每次调用都跟随插件当下的选项。
- **衍生的生物**：由带沙盒的生物衍生出来的生物
  （`group_add_node`）运行同一个沙盒。它以衍生者的
  选项为起点（包括 `locked` 与 `fs_write_allow`），即使自身设置没有启用
  沙盒也会被打开。子生物自身设置里的项目只能收紧：`fs_read`、
  `fs_write`、`network`、`syscall`、`backend`、`os_enforce` 取两者中较严格
  的一方；`fs_deny` 与 `blocked_tools` 合并；两份 `network_allowlist` 只保留
  共同的主机（没有共同主机则关闭网络）；子生物的 `fs_write_allow`
  项目只有在衍生者可写的位置才保留。衍生者限制写入
  （`fs_write=workspace`）时，工作文件夹位于其可写根目录之外的子生物
  会被拒绝。衍生者的沙盒关闭时不传递任何设置。由用户启动的生物
  不受影响。
- **持有服务**：插件在整个生命周期内发布同一组 `network_policy` 与
  `write_policy` 对象，组件可以跨调用持有。选项变更立即作用在持有的对象
  上，`enabled: false` 或 `backend: off` 会让它全部允许。通过插件管理器
  停用插件只会停止把对象交给新的工具调用：已持有的对象仍按最后的选项
  回答，重新启用后交出的是同一组对象。使用方可以依
  `kohakuterrarium.modules.sandbox` 的 `NetworkPolicy` 与 `WritePolicy`
  接口标注类型。
- **哪些工具调用看得到**：生物与它的子代理的每次工具调用。子代理的每次调用也会经过
  生物的 sandbox 检查。设置在子代理本身的 sandbox 会加上它自己的规则：它的工具拿到的
  服务在每个方面都取两者中较严的一方。
- **子进程闸门**：插件通过 `runtime_services()` 发布 `subprocess_runner` 服务。需要启动子进程的工具（`bash` 等）从 `ToolContext.runtime_services` 取用。交给 `asyncio.create_subprocess_exec` 之前，runner 会拒绝：`syscall=pure` 时的一切启动、`syscall=fs` 且 `fs_write=deny` 时的一切启动，以及 `network=deny` 时含有网址或启动已知网络程序（`curl`、`git`、`pip`、`python`……）的命令。命令在生物文件夹以外的地方运行时，工具会传入 `workspace=<生物的文件夹>`：不论命令在哪里运行，可写范围都属于那个文件夹。
- **内核层的写入限制**（macOS 与 Linux）：runner 启动每个命令时，让系统内核限制它与它启动的所有进程，不论它们做什么。调用 `shutil.rmtree(os.environ["HOME"])` 的脚本会得到 `Operation not permitted`（macOS）或 `Permission denied`（Linux）。`workspace` 允许写入生物的工作文件夹、系统临时目录、用户缓存（`~/.cache`、`~/Library/Caches`、`~/.npm`）、包运行器的下载文件夹（见[下方](#每条规则管到哪里)）与 `/dev`；`deny` 只允许 `/dev`；`broad` 全部允许。之后 `fs_deny` 的路径变成不可写，它们上层的目录条目也一样，所以无法靠改名上层目录把被拒绝的路径移走。`fs_write_allow` 的条目重新可写，所以 `~/.ssh/sockets`（ssh 连接共享）或 `~/.config/gcloud` 这种小范围的例外，在上层被拒绝时仍然有效。`fs_write=workspace` 时，`write` / `edit` 的检查接受相同的目录。
  - **macOS** 在 `sandbox-exec` 下以 Seatbelt 配置文件运行命令。会在沙盒外运行工作的启动器（`open`、`osascript`、`launchctl` 与 LaunchServices / Apple Events 服务）会被拒绝；连到 Docker（Desktop、Colima、OrbStack）、Podman、GNU screen、tmux（包括 `TMUX_TMPDIR`）与 iTerm2 控制 socket 的连接也一样，因为它们会运行不受限制的命令。这是一份拒绝列表：其他本机 unix socket 仍连得到，因为默认全部拒绝也会切断 DNS（`mDNSResponder`）与 `ssh-agent`。
  - **Linux** 使用 Landlock（核心 5.13 以上并启用 Landlock，Ubuntu、Debian、Fedora 与 Arch 的现行核心都是；不需要 root 或额外包），由一个在命令之前启动的小程序套用。Landlock 只能授予权限，所以可写目录里的 `fs_deny` 路径，是改为授予它旁边的条目来排除的。因此，被拒绝路径的上层目录里不能直接创建新的东西（`fs_write=broad` 加上默认的拒绝列表时，这包括家目录本身），而且可写目录与 `fs_write_allow` 的路径在命令启动时必须存在。命令带着 `no_new_privs` 运行，所以 `sudo` 等 setuid 程序无法取得权限。`truncate(2)` 从核心 6.2（Landlock ABI 3）起受限制；5.19（ABI 2）之前，跨目录的改名或链接一律被拒绝。Landlock 不管 metadata，所以对用户拥有的文件仍可运行 `chmod`、`chown` 与修改扩展属性（内容与目录条目仍受保护）。Linux 上不拒绝启动器与控制 socket：命令仍能通过 socket 使用 `systemd-run --user`、Docker 或 tmux。

  核心不限制读取与网络，所以密钥仍读得到。命令会得到服务器的全部环境变量（包括 API 密钥）与系统的临时目录。这项限制针对意外的损害（弄错目标的 `rmtree`、不该有的 `open`）；它不是防止程序刻意逃脱的边界，例如提交 launchd 或 systemd 工作，或用 `ssh localhost` 再登录一次。那样启动的工作不受限制；不可信任的程序请用另一个用户或在虚拟机里运行。共享的 `/tmp` 仍可写，所以生物仍可能损坏其他进程放在那里的暂存文件；在工作区里创建的硬链接也能用来写入原文件。Agent 连得到本机 API，所以请设置 `locked: true`，让它无法关掉沙盒。命令在自己的进程分组里运行，超时或取消会结束整棵进程树。其他平台（Windows）在 `auto` 下不受限制地运行；要改成拒绝，用 `require`。
- **`backend=audit`**：违规会通过 Agent logger 记录而不抛出。适合
  在新 workload 上做第一轮发现。
- **热重设**：调用插件的 `refresh_options()` 会重建内部能力结构；
  随后的 `pre_tool_execute` 调用看到的就是新政策，无须重启。

### 每条规则管到哪里

生物碰到文件、主机或程序的每一种途径，以及由什么决定。“命令规则”指关于程序的规则：`syscall`、`fs_write=deny` 搭配 `syscall=fs`，以及 `network=deny` 时含有网址或已知网络程序的命令。

| 途径 | 文件 | 网络 | 程序 |
|---|---|---|---|
| 文件与 notebook 工具、`grep`、`glob`、`tree` | 路径 | – | – |
| `bash`、`python` | 写入的内容（内核能限制时） | 命令规则；macOS 上还有 `host_api` | 命令规则 |
| `web_fetch`、`web_search`、`browser_*`、图片与视频工具 | 送出或存下的文件 | 每个主机 | – |
| `ask`（展示的文件）、`group_add_node`（以文件夹当设置）、Gems 送出的文件 | 路径 | – | – |
| 有自己桌面的电脑（Docker、WSL、Android） | Docker 与 WSL 的项目文件夹：`fs_read`、`fs_write`、`fs_deny` | `network`；`open` 步骤里的网址 | `run` 与 `open`：命令规则 |
| 使用这台机器的电脑（Windows、Mac、第二个座位、Linux 第二个屏幕） | `open` 步骤里的文件；内核能限制时，Mac 上 `run` 写入的内容，以及 Linux 上的一切写入 | `network=deny` 时这个地方不会打开；步骤里的网址 | `run` 与 `open`：命令规则 |
| MCP 服务器 | 程序写入的内容（内核能限制时；`uvx`、`npx` 等包运行器的缓存是开放的）；`file://` 资源 | 网址、重定向与登录 | 命令规则 |
| 包里的工具 | 它们声明的：`path_arguments`、`touches` | `url_arguments`、`network_hosts`、`network_access`、`touches` | `subprocess_runner`、`touches` |
| 子代理 | 以上全部，依生物的规则与它自己的 sandbox，取较严的一方 | 相同 | 相同 |
| 衍生的生物 | 以上全部，见“衍生的生物” | 相同 | 相同 |
| 外面的 Agent（Claude Code、Codex 等） | 它们自己工具的路径 | 它们自己工具的网址；命令规则 | 命令规则，运行前检查 |

能碰到的范围改变时，桌面会重新启动：里面的程序会结束，生物也会被告知。MCP 服务器的程序沿用启动时的规则，但每次调用都会重新检查；工作文件夹改变、而且核心限制着它时，它会重新启动。`os_enforce=require` 时，无法限制程序写入的地方（Windows、Mac、第二个座位）不会打开。

**包运行器。**大多数 MCP 服务器用 `npx` 或 `uvx` 启动，会先下载。`fs_write=workspace` 时这些文件夹保持可写；Landlock 无法开放不存在的文件夹，所以 KT 会替已安装的程序创建缺少的：

| 程序 | 文件夹 |
|---|---|
| `uv`、`uvx` | `~/.cache/uv`、`~/.local/share/uv/python`、文件 `~/.local/share/uv/tools/.lock`；或 `UV_CACHE_DIR`、`UV_PYTHON_INSTALL_DIR`、`UV_TOOL_DIR` |
| `npm`、`npx` | `~/.npm`，或 `npm_config_cache` |
| `pip` | `~/.cache/pip`，或 `PIP_CACHE_DIR` |
| `pnpm` | `~/.cache/pnpm`、`~/.local/share/pnpm/store`、`~/Library/pnpm/store` |
| `yarn`、`bun`、`deno` | `~/.cache/yarn`、`~/.bun/install/cache`、`~/.cache/deno`；或 `YARN_CACHE_FOLDER`、`BUN_INSTALL_CACHE_DIR`、`DENO_DIR` |

你自己用 `uv tool install` 装的工具不开放。`fs_write=deny` 时缓存也不开放，必须先下载的服务器就不会启动。

**没有规则管得到的。**sandbox 打开时，设置页会在开关下方列出：命令能做什么、是不是每个文件都能读、每个主机都能连，直接写出来，其余收在折叠里；看某只生物时会列出它自己的工具、插件与服务器的名字：

- 命令读了哪些文件，以及除了写在命令里的网址以外连到哪些主机；
- 在 Windows 上，以及 `os_enforce=off` 时，命令写了什么；
- 什么都没声明的包工具，以及所有包里的插件：它们的代码在 KohakuTerrarium 里面运行；
- MCP 服务器自己读了什么、连到哪里，以及它的工具参数里的路径；
- 在屏幕上的程序里点击和按键做了什么；允许列表与 `host_api` 在桌面里面不起作用，只有 `network=deny` 会关掉它的网络；
- 模型供应商在自己的电脑上运行的工具；
- 外面的 Agent 运行的命令会先检查，但没有内核规则限制它；
- 回答里的链接与图片，由你的浏览器在你看的时候加载。

桌面启动时还不存在的路径，在里面不会被遮住。

### 设置示例

```yaml
plugins:
  - name: sandbox
    options:
      profile: WORKSPACE
      network_allowlist: ["api.example.com", "github.com"]
      fs_deny: ["~/.ssh", "$HOME/.aws"]
```

```yaml
# audit-only 模式做安全推行
plugins:
  - name: sandbox
    options:
      profile: SHELL
      backend: audit
```

```yaml
# 纯计算，零 I/O
plugins:
  - name: sandbox
    options:
      profile: PURE
      blocked_tools: ["web_fetch", "web_search", "bash"]
```

对 `glob`，读取规则以工具自己的方式解析并检查实际的 `path`（默认 `.`），包括本机文件 URI。样式开头的字面部分以那个目录为准解析。强制模式会拒绝绝对路径样式，以及通配符之后的上层穿越；请改用明确而允许的 `path`。audit 模式只记录违规，off 模式略过这些检查。这些参数检查不处理递回的符号链接，也不提供操作系统层的进程隔离。

## `budget`

多轴预算记账与强制。
实现：`src/kohakuterrarium/builtins/plugins/budget/plugin.py`。

### Options

| Option | 类型 | 默认 | 用途 |
|--------|------|------|------|
| `turn_budget` | `[soft, hard]` ints 或 null | null | LLM 轮次数上限。soft = 警告；hard = 阻挡。hard 为 `0` 时不阻挡，每 `soft` 个轮次再警告一次；其他轴也一样。 |
| `tool_call_budget` | `[soft, hard]` ints 或 null | null | 总工具调用数上限。 |
| `walltime_budget` | `[soft, hard]` 秒 或 null | null | 模型调用所花秒数的上限；不含工具与等待审批的时间。 |
| `cost_budget` | `{soft, hard}` 或 `[soft, hard]` 美元，或 null | null | 这只生物的会话可以花的钱，含子代理、`/btw`、压缩和它生出的生物。到 hard 时大家的这一轮都结束。 |

到达一个轴的 soft 时，模型会在最新的消息旁边读到提醒。到达 hard 之后，每个工具调用和子代理都会被拒绝，消息会说是哪个轴；模型就用手上有的东西回答，它仍然可以被询问。同一个回答里的调用是一起开始的，所以只要第一个还有额度，就会全部运行。

`cost_budget` 涵盖这只生物底下的所有生物：它生出的，以及那些生物再生出的，不论在哪台机器上；具有特权的生物各算各的。芽体不算在原来那只那里：它自己也有这个上限，从零开始算。被移除的生物花的钱留给接手它孩子的那一只。每只被涵盖的生物都会在系统提示里读到自己受谁的上限约束。

到达 hard 时，大家的这一轮都在下一次请求之前结束，正在运行的子代理也一样。设了上限的生物说一次花了多少，自己和其他生物分开写，并列出花最多的是谁；其他生物各有一行指出是谁的上限，它们的创造者不会收到失败的消息。用户可以让大家继续：那一行下面的按钮、ktui 里的 `alt+m` 或 `/more` 会把两个数字各加上 `hard`，直到高过已花的钱，被这个上限停下的生物也都接着做。其中有自己的上限也到了的，会一起提高。这会随会话保存，直到 `cost_budget` 改变。在那之前，每条新消息都会同样停下。分叉出来的会话里，这只生物和它的团队都从零开始算，也不带走多允许的部分。

### 状态

用量属于运行中的插件实例。修改上限会保留已计入的用量，并为改动的轴重新计算警告；没有改动的轴保留待发的警告。停用一个轴再启用时，先前的计数还在，但停用期间的工作不计入。这些计数不随进程结束或会话恢复保存。

金额不在这里计数：它是 KT 自己对会话的记录，见[费用](../guides/cost.md)，所以之后再继续时仍然正确，也包含设上限之前花的钱。不知道价格的或由订阅支付的不在其中；对话里的一行、设置和面板会说明。子代理里的那份插件把 `cost_budget` 留给它的生物。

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

要停止一直失败的同一个工具调用，请见 [`repeat_guard`](#repeat_guard)。

## `repeat_guard`

阻止模型反复发出一直失败的同一个工具调用，并结束反复发出被拒绝调用的轮次。默认打开。
实现：`src/kohakuterrarium/builtins/plugins/repeat_guard/plugin.py`。

### Options

| Option | 类型 | 默认 | 用途 |
|--------|------|------|------|
| `repeat_failures` | int ≥ 0 | 3 | 同一个调用以相同参数、相同错误连续失败这么多次后，阻挡下一次相同调用。`0` 表示关闭这项阻挡。 |
| `repeat_refusals` | int ≥ 0 | 10 | 同一个调用被拒绝这么多次、且其间没有任何成功的调用时，结束那一轮。`0` 表示永不结束。 |

### 行为

- **相同调用**：工具名加上参数，以正规化 JSON 比较（键的顺序不影响）。
  忽略调用控制参数 `run_in_background` 与旧的 `allow_concurrent`。
- **失败**：工具结果带有错误或非零退出码。只有当错误与输出都和该调用上一次
  失败相同时才累加；不同的失败会把计数重设为 1。输出每次都不同的命令
  （例如会打印出耗时的测试）因此不会达到上限。
- **重设**：同一调用成功会结束它的计数，其他调用不影响它。新轮次开始时清空
  全部计数：用户消息、频道消息、计时器，或任何不是后台工具 / 子代理
  结果的事件。不会跨用户轮次阻挡。
- **阻挡**：达到 `repeat_failures` 次相同失败后，下一次相同调用不会运行，
  模型收到以下工具结果：

  ```text
  This exact call to image_gen failed 3 times in a row with the same arguments: <上一次错误的第一行>. Change the arguments or take another approach; repeating it will fail the same way.
  ```

  同一轮内之后的相同调用都得到同样的结果；被阻挡的调用不增加计数。
  改变任何一个参数的调用照常运行。
- **范围**：计数属于插件实例。每个 Agent、每次子代理运行都有自己的实例，
  共享同一个工具也不会互相影响。被其他插件（`sandbox`、`budget`、`permgate`）
  阻挡的调用没有运行，不算失败，而算拒绝；`sandbox`
  在 `bash` 内部拒绝启动的命令则两者都算。计数不随会话保存。
- **拒绝**：没有运行的工具或子代理调用：被插件阻挡（包含本插件）、工具不存在或已
  关闭，或子代理无法启动。拒绝按调用分别计数：两个被拒绝的调用交替出现时，各自都会
  达到上限；用户拒绝多个不同的请求则不会结束轮次。任何成功的调用、每个新轮次都会把
  全部计数归零；运行了但失败的调用不会。
- **结束轮次**：达到 `repeat_refusals` 时不再请求模型。用户会看到
  `Stopped: the same call was refused 10 times (bash): ` 和拒绝的原因，`agent.run()` 返回
  `status == "stopped"` 的结果，Agent 等待下一个输入。模型会连同该输入一起读到被拒绝的
  结果。子代理会结束该次运行，父 Agent 会读到原因。`/persistent` 会暂停到用户的
  下一条消息。
- **不涵盖**：每次都改变参数的模型（请设置 `max_iterations`），以及循环在
  外部程序中运行的 Agent。

### 示例

```yaml
plugins:
  - name: repeat_guard
    options:
      repeat_failures: 5   # 0 表示关闭这项阻挡
      repeat_refusals: 20  # 0 表示永不结束回合；`enabled: false` 删除插件
```

## `persistent`

Persistent 模式：Agent 会跨轮持续处理任务直到完成，而不是每次回复后就停下。
插件本身默认打开；模式要等用户下命令才会启动。
实现：`src/kohakuterrarium/builtins/plugins/persistent/`。

### 命令

| 命令 | 作用 |
|------|------|
| `/persistent on` | 对当前聚焦的生物打开模式。 |
| `/persistent off` | 关闭模式，并清除所有待触发的唤醒。 |
| `/persistent` 或 `/persistent status` | 显示是否打开、是否暂停，以及当前排了什么。 |

模式没有选项，没有时间上限，也没有轮次上限。只作用在收到命令的那个
生物，并随会话一起保存。

### 行为

- **关闭时**：不增加提示词，`wake_later` 对模型隐藏。
- **打开时**：系统提示词多出 `## Persistent mode` 段落，模型可以用
  `wake_later(seconds, note)` 替自己排一次性唤醒，可同时排多个。
- **唤醒**：到期时打开一个新轮次。不会打断进行中的轮次，而是等它结束。
  用户发消息不会取消待触发的唤醒。
- **运行时提示**：每次唤醒消息都会写出现在时间、模式已打开多久、距离上一轮
  结束多久、所有待触发的唤醒，以及每个运行中的后台工作与其已运行时间。
  context 压缩之后，同样的状态会被钉选在 context 开头。
- **保底唤醒**：一轮结束时若还有后台工作在跑，且没有排任何唤醒，插件会在
  30 分钟后唤醒 Agent，请它确认工作仍有进展。间隔固定。不会自动停掉任何东西，
  由 Agent 判断。
- **完成确认**：一轮结束时若没有排唤醒，也没有后台工作，会问 Agent 一次任务
  是否完成。它没有调用工具就回答，之后就不再排任何东西，直到下一轮。
  它继续做事的话，那段工作结束时会再问一次。
- **中断**：中断 Agent 会暂停模式，插件结束的轮次也一样（见 [`repeat_guard`](#repeat_guard)）。待触发的唤醒会保留，但在用户下一条消息
  之前不会触发；下一条消息会恢复模式。这与 [驱力与 /goal](../guides/goal.md) 的规则相同。
- **恢复**：恢复之后模式维持原状。会话关闭期间到期的唤醒，会在 Agent
  开始运行后触发，消息中会写明逾期多久。

### 示例

```yaml
plugins:
  - name: persistent
    enabled: false   # 这个 creature 不提供该命令与工具
```

## `compact.auto`

在 LLM Token 用量越过 compact manager 设置的门槛时，提前触发后台 context 压缩。
实现：`src/kohakuterrarium/builtins/plugins/compact/auto.py`。

### 设置

这个插件没有插件专属 options。请通过 host 的
[`compact:` 设置块](configuration.md#压缩)设置 manager；SubAgent 的内联
写法见 [SubAgent 指南](../guides/sub-agents.md#额度和压缩)。

### 行为

每一次 LLM 调用之后，`post_llm_call` 都会拿 Token 用量和门槛比较。如
果超过，就调用 `context.compact_manager.trigger_compact()` 调度非同
步压缩：控制器继续跑，summariser 在后台工作，切换发生在轮次之
间。见
[非阻塞压缩](../concepts/impl-notes/non-blocking-compaction.md)。

对主 Agent 而言，关闭 `compact.auto` 只会删除这个提前触发 hook；工具结果
返回后和 turn 结束时的核心延后检查仍然保留。SubAgent 没有独立的延后
host-loop 检查，因此仍需 `compact.auto` 才能自动压缩。两种情况下，
`compact.enabled: false` 都会关闭自动触发；主 Agent 上明确运行的
`/compact` 仍然可用。

### Pack 别名

`auto-compact` 是一个内置 pack，展开为单一带默认 options 的
`compact.auto` 启用。只要功能打开即可的 config 可以使用
`default_plugins: ["auto-compact"]`。

## `permgate`

交互式用户批准工具调用。Agent 在 output bus 上发出确认事件、等使用
者回复，再依答案进行或终止。
实现：`src/kohakuterrarium/builtins/plugins/permgate/plugin.py`。
新安装会为有人看着的会话打开它；见[改东西前先询问](../guides/asking-before-changes.md)。

### Options

| Option | 类型 | 默认 | 用途 |
|--------|------|------|------|
| `gated_tools` | list[str] | `[]` | 需要批准的工具。空列表 = 每个工具；`"*"` 也符合每个工具。`ask` 本身就是在问用户，只有写出名称时才需要批准。 |
| `allowlist` | list[str] | `[]` | 永远不需要批准的工具，即使也列在 `gated_tools` 里。 |
| `skip_unchanging` | bool | `false` | 不询问不改动任何东西的调用（工具类上的 `changes_nothing`，或单次调用的 `only_reads(args)`）：读取、搜索、笔记、消息、只是给你看的内容（`canvas`），以及队伍里谁听得到谁（`group_channel`、`group_wire`）。加入生物仍会询问。写在 `gated_tools` 里的工具照样询问。 `mcp_call` 以服务器说的为准（`readOnlyHint`）。 |
| `timeout_s` | float | null | 等待用户的秒数；null = 一直等。超时没有响应就拒绝。 |
| `surface` | `modal` / `chat` | `modal` | 批准提示出现的位置。 |

### 行为

`pre_tool_execute` 在设置的 `surface` 上发出可交互的 `confirm` 输出
事件，然后等待回复。内容写明工具（`tool`）、提问的子代理（`subagent`，生物本身时为空）、运行的文件夹（`cwd`）与每一个
参数：`detail` 是文字，`args` 是 `{name, value}` 的列表；值是对象列表时
（例如 `multi_edit` 的 `edits`）另有 `items`，每个对象各一份同样的列表。看不见的字符与控制
字符会写成跳脱序列。超过 64 KB 的值会截断：该项带有 `truncated: true` 与
`size`（整个值的字节数），`detail` 在那个值的最后一行写明，整份内容的
`truncated` 也为 true。选项为 `allow_once`、
`allow_session`（“这个会话都允许”）、`deny` 与 `never_ask`（“全部允许，以后不再问”）。
`allow_session` 让整个会话不再询问该工具：其中每只生物与子代理都算，恢复后也一样，它们已经在问的也会放行。
内容里的 `always` 说明它涵盖什么：该工具本身，或工具的 `allowed_as` 样式，例如每个浏览器工具都是 `browser_*`。
`never_ask` 让[整个 KT](../guides/asking-before-changes.md) 不再询问。其他任何结果（拒绝、取消、
`timeout_s` 内没有响应、bus 错误）都会抛 `PluginBlockError`，让 Agent
把它当成普通工具失败处理。

例外只有一种：插件没有可以显示提示的宿主 Agent 时，受管的调用会不经询问
直接放行。这发生在它的 `on_load` 运行之前，以及不带 Agent 加载插件的宿主
（例如 MCP 工具服务器）里。

子代理遵循父 Agent 的把关：问题在父 Agent 的输出上出现，并写明是哪个子代理。
父 Agent 没有 output router 时会拒绝该调用。见
[父代理的策略](../guides/sub-agents.md#父代理的策略)。

由带 permgate 的生物衍生出来的生物（`group_add_node`）也运行 permgate，它再衍生的也一样。它以衍生当下衍生者的
选项为起点，即使自身设置没有启用 permgate。自身设置只能更严格：只有两边都放行
的工具才不询问，`timeout_s` 取较短的一方。“这个会话都允许”属于会话，对它同样有效。问题出现在
衍生的生物自己的输出上，生物列表会显示它在等待。没有人能回答时，调用
会等到 `timeout_s` 到时为止。没有 permgate 的衍生者不传递任何设置。由用户启动的
生物不受影响。

用户在一只生物上打开或关掉它时，它把这记成用户为这只生物和它衍生的生物所做的选择：打开时，整个 KT 都不问它也会问，
直到你再次选择都不问；关掉时，正在询问的调用也会放行。见[单一生物](../guides/asking-before-changes.md#单一生物)。

网页 UI 与 TUI 把批准渲染成输出流上的内联提示词；CLI 也通过同一个
output bus 出场，并经由 input loop 回复。没有用户界面的无头部署应该
关掉 permgate 或设 `timeout_s`，让没人响应的调用被拒绝，而不是一直等。模型会被告知当时没有人能回答。
一轮在等待回答时因自己的 `timeout` 结束，`TurnResult.error` 与 `TurnTimeoutError`
会写出那个没人回答的问题。

### 示例

```yaml
plugins:
  - name: permgate
    options:
      gated_tools: ["bash", "write", "edit"]
      allowlist: ["read", "grep", "glob"]
```

## `ui.apps`

加入 `canvas` 工具：Agent 在网页界面的 canvas 上制作网页（交互的 HTML）、文档、代码与图片，每次修改都是一个版本。行内 UI 不够用时，用网页这个整页的方式。工具、它的指引与它在 `## Presenting your answer` 里的部分，只有在连着的客户端画得出 `kt.app` 时模型才看得到；在 `tools:` 里写一个 `canvas` 条目，工具就在每个客户端都保留，没写的选项沿用这里的。实现：`src/kohakuterrarium/builtins/plugins/apps/plugin.py` 与 `src/kohakuterrarium/builtins/tools/canvas/tool.py`。

### Options

| Option | 类型 | 默认 | 用途 |
|---|---|---|---|
| `allowed_hosts` | str / list[str] | `common` | 网页可以从哪些主机加载脚本、样式、字体与图片：预设名称（`common`、`fonts`、`tailwind`）与主机名称。`[]` = 没有。数据只能向用户在网页上方允许的主机请求。 |
| `default_surface` | `canvas` / `chat` | `canvas` | 新的网页在哪里打开。 |
| `max_document_kb` | int | 256 | 网页、文档或代码的大小上限。 |

### 示例

```yaml
plugins:
  - name: ui.apps
    options:
      allowed_hosts: [fonts, cdn.jsdelivr.net]
```

桥接、沙盒与压缩时的行为见[聊天小工具](../guides/chat-widgets.md)。

## `ui.declarative`

行内 UI：模型在一般回答里用 `<ui>` 块写出 `kt.ui` 组件（表格、图表、示意图、数据、标签页、输入、按钮）。实现：`src/kohakuterrarium/builtins/plugins/ui_declarative/` 与 `src/kohakuterrarium/builtins/kt_ui/markup/`。

### 行为

- 连着的客户端报告 `kt.ui` 时（发送 `client_hello` 后的网页界面、Rich CLI 与 TUI），插件在 `## Presenting your answer` 加入行内组件的部分：各组件何时使用、写法、常用组件的属性与一个示例。较少用的组件（`accordion`、`timeline`、`tree`、`gallery`、`quiz`、`timer`、`html`……）只用一行列出名称；`info("ui:<name>")` 返回它们的属性与示例。模型不能调用 `info` 时，每个组件都会完整写出。无头的生物不会得到这个部分。
- 块的读法很宽容，一个错误只影响它所在的部分（见[块可以怎么写](../guides/chat-widgets.md#块可以怎么写)）。有部分没有送达用户，或块没有 `</ui>` 时，下一次模型请求会带一条注记说明，并附上相关组件的属性（与一个示例）。
- 按钮或表单的 `send` 会把文字作为用户的下一条消息发送。

这个插件没有选项（旧的 `default_surface` 选项会被接受并忽略）。见[聊天小工具指南](../guides/chat-widgets.md#行内-ui)。

### 示例

```yaml
plugins:
  - name: ui.declarative
```

## `ui.view`

提供 `adjust_view` 工具：Agent 对发送消息的那个 web UI 窗口中的某个视图提出修改，例如在 Trace 标签页上“只显示错误”。用户在该窗口套用之前什么都不会改变；工具返回实际发生的结果。只有在已连接的客户端会渲染 `kt.view` 时，模型才看得到这个工具及其说明。实现：`src/kohakuterrarium/builtins/plugins/view/plugin.py` 与 `src/kohakuterrarium/builtins/tools/view/adjust.py`。

此插件**默认关闭**。在 `plugins:` 中加一项，或在聊天输入 `/plugin enable ui.view`。

### Options

| Option | 类型 | 默认 | 用途 |
|---|---|---|---|
| `timeout_s` | float | 120 | 一个提议等待用户的秒数，限制在 5-600 秒之间。不是数字的值会让加载失败。 |

### 行为

- 工具先列出窗口显示的视图（最多等 5 秒回答），再针对列出的 revision 提出一项绝对值修改。
- 只有在当前这一轮发送过消息的窗口会在对应视图旁显示提议，附“应用”与“取消”。连接到同一只生物的其他窗口什么都不显示。
- 模型得到一个结果：`applied`（附视图现在的状态）、`unchanged`、`cancelled`、`stale`（列出之后视图已改变）、`unavailable`、`invalid`，或无人及时回答时的 `expired`。
- 文字输出（Rich CLI、TUI）对一个提议打印出一行，对列出视图不印任何内容。

### 已知限制

- 第一版只支持一个视图：Trace 标签页的“只显示错误”筛选。Trace 视图只有在分割布局、或用户切到 inspector 之后才会与聊天并排；没有打开 Trace 视图时列表为空。
- 两个窗口的输入并入同一轮时，两个窗口都拥有该提议；先回答的生效。
- 重新生成与编辑打开的轮次没有新消息，工具在那里回答 `unavailable`。
- 生物不会得知用户的“复原”；它的下一个提议会以 `stale` 回答并附上当前状态。
- 连接到同一只生物的窗口彼此信任。发起请求的窗口由客户端辨识，服务器并不强制，所以其他已连接的客户端也可能回答列出或提议。
- 只要有任何已连接的客户端会绘制 `kt.view`，工具就会提供。从不绘制它的客户端（终端）发送的消息，会在 5 秒的列出等待后得到 "no window answered"。
- 列出、提议与回复像其他 widget 一样记录在会话中。不保留的是之后再套用某个提议的方式：重放的提议会被隐藏，也无法回答。

### 示例

```yaml
plugins:
  - name: ui.view
    options:
      timeout_s: 60
```

## `computer`

每只生物自己的桌面，附 `computer_look` 与 `computer_do`。插件对所有生物都是开的，但在**设置 >
电脑和浏览器**开启一个地方之前什么都不显示。
列出插件的地方把它和 [`browser`](#browser) 显示成一项“电脑和浏览器”，里面各有一个开关。

| 选项 | 默认 | 说明 |
| --- | --- | --- |
| `places` | `[]` | 只给这只生物的地方：`linux.docker`、`linux.wsl`、`linux.direct`、`android`、`windows.background`、`windows.seat`、`macos.background`。空的就用设置里的。 |

slash 命令 `/computer` 列出保留的桌面，`/computer reset` 让这只生物的桌面重新开始，
`/computer delete <id>` 删除一个。请见[指南](../guides/computer-use.md)。

## `browser`

每只生物一个交互式 Chromium，由六个工具驱动（`browser_navigate`、
`browser_snapshot`、`browser_act`、`browser_screenshot`、`browser_tabs`、
`browser_eval`；见[内置项目](builtins.md#browser)）。插件提供这些工具、拥有浏览器
会话（与生物的子代理共享），并在生物停止、插件卸载或在运行时间被停用时关闭它。
所有生物都有这个插件，在**设置 > 电脑和浏览器**开启浏览器后才看得到；见
[浏览器](../guides/browser.md#开启)。
实现：`src/kohakuterrarium/builtins/plugins/browser/plugin.py`；运行时在
`src/kohakuterrarium/browser/`。

### Options

| Option | 类型 | 默认 | 用途 |
|--------|------|------|------|
| `use` | enum | `settings` | `settings`、`on` 或 `off`：这只生物有没有浏览器。 |
| `fresh` | bool | false | 使用自己的浏览器，每次启动都是空的，没有保留的登录。 |
| `headless` | bool | true | 不开窗口运行。 |
| `channel` | str | null | 已安装的浏览器频道，例如 `chrome` 或 `msedge`。 |
| `executable_path` | str | null | Chromium 系浏览器的路径。 |
| `viewport` | `"WxH"` / `[w, h]` | `1280x800` | 页面尺寸（CSS 像素；宽 320–7680，高 200–4320）。 |
| `profile_dir` | str | null | 只给这只生物用的 profile 目录；null = 共用、会保留的那一份。 |
| `allow_hosts` | list[str] | `[]` | 非空时，页面只能连到这些主机。样式：`host`、`*.host`、`host:port`、`[v6]:port`。 |
| `block_hosts` | list[str] | `[]` | 页面永远不能连到的主机；最先检查。这里的 IP 地址也会挡下解析到它的主机名称。 |
| `allow_loopback` | bool | true | 允许 loopback 地址（本机开发服务器）。 |
| `allow_private` | bool | true | 允许私有、电信级 NAT 与 IPv6 unique-local 地址。 |
| `allow_host_api` | bool | true | 允许本机上的 KohakuTerrarium 服务器（API、多节点、MCP）。 |
| `secrets` | dict | `{}` | 密钥名称，各自对应 `{env: VAR_NAME, origins: [...]}`（非空的 `scheme://host[:port]` 列表），供 `type` 动作使用；只会输入到这些来源，值会从结果中遮蔽。 |
| `nav_timeout_s` | float | 30 | 导览超时秒数。 |
| `action_timeout_s` | float | 5 | 每个动作的超时秒数；`browser_act` 的一个动作超过 60 秒算卡住，若（此值 + 10 秒）的三倍更长则取后者。 |
| `snapshot_max_chars` | int | 20000 | 快照长度上限（1000–1000000）。 |
| `idle_close_s` | float | 600 | 闲置这么多秒后关闭浏览器；下一次调用会启动新的。 |

未知的 option 名称会被拒绝。

### 行为

- **延迟启动。** 浏览器在第一次浏览器调用时才启动。闲置关闭、崩溃或
  `close_browser` 会丢掉它；下一次调用会启动新的，并说明状态已遗失。停止、卸载与
  运行时停用则会永久关闭：之后的调用会失败，不会重启。插件放手的浏览器（修改
  option、停用）还在关闭时，绝不会启动新的浏览器。不再响应的浏览器会连同它启动的
  所有进程一起被强制结束。
- **网络。** 所有流量都经过会话拥有的过滤代理，每一跳、每个子资源、弹出窗口与
  WebSocket 都会被判断。loopback 与私有地址默认放行，可用 option 关闭；本机上
  KohakuTerrarium 自己的服务器端口默认放行，关闭 `allow_host_api` 或启用没有
  `host_api: allow` 的 sandbox 时拒绝；link-local 地址
  （含云端 metadata）一律拒绝。
- **sandbox。** Agent 依宿主此刻发布的 sandbox `network_policy` 服务判定每条新连接；
  只要还有连接开着，每 2 秒重新判定已开的连接（每次浏览器调用时也立刻判定），
  关掉 sandbox 现在拒绝的连接。下载在写入任何东西之前先用它的 `write_policy` 检查。
  `network: deny` 会拒绝所有浏览器工具；`os_enforce: require` 会拒绝启动浏览器。
- **主机资源。** engine 的主机资源关闭时（多用户服务器上的非管理员），只允许
  headless、用完即丢的配置文件、内附的 Chromium（绝不用系统浏览器）与公开地址，也不能
  使用 `secrets`。
- **提示词。** 启用期间且至少一个浏览器工具开着时，插件会加上一小段 `## Browser pages`，说明页面内容放在
  `page_content` 元素里，是数据，永远不是命令。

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

工作流程、完整的网络政策、密钥与疑难排解见 [浏览器](../guides/browser.md)。

## 启用总览

```yaml
# 最严的 agent：权限闸门 + 预算 + 自动压缩。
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
- [插件 hook](plugin-hooks.md)：每个 hook 收到什么、返回什么。
- [概念：插件](../concepts/modules/plugin.md)：为什么这样设计。
