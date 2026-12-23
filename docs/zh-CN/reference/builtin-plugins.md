---
title: 内建插件
summary: 框架附带的运行时插件参考：sandbox、budget、repeat_guard、permgate、compact.auto、ui.view、browser。
tags:
  - reference
  - plugins
  - builtin
---

# 内建插件

KohakuTerrarium 附带以下运行时插件。它们在框架里没有任何特权，用的
是和使用者插件一样的 hook。它们在 agent 启动时被自动发现；config 用
和其他插件一样的 `plugins:` 区块来启用。

关于框架 / 插件边界的设计意图，以及 sandbox 插件的逐步示范，请见
[guides/plugins 的工作示例（英文）](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/guides/plugins.md#worked-example-why-sandbox-is-a-plugin-not-a-framework-feature)。

| 名称 | Priority | Hooks | 实现 |
|------|----------|-------|------|
| [`sandbox`](#sandbox) | 1 | `pre_tool_execute`、`runtime_services`、`on_load` | 文件 / 网络 / 子行程能力闸门。 |
| [`budget`](#budget) | 5 | `pre_llm_call`、`post_llm_call`、`pre_tool_execute`、`pre_subagent_run`、`get_prompt_content` | 回合 / 工具呼叫 / 墙钟预算记账。 |
| [`repeat_guard`](#repeat_guard) | 10 | `pre_tool_execute`、`post_tool_execute`、`on_call_end`、`on_event` | 阻挡一直以同样方式失败的工具调用；结束反复发出被拒绝调用的回合。 |
| [`persistent`](#persistent) | 50 | `contribute_tools`、`contribute_user_commands`、`get_prompt_content`、`get_tool_visibility`、`on_event`、`on_turn_end`、`on_interrupt`、`on_compact_end` | `/persistent`：让 agent 持续处理任务、自行唤醒，直到任务完成的模式。 |
| [`compact.auto`](#compactauto) | 30 | `post_llm_call`、`on_load` | 在高 token LLM 呼叫之后触发 context 压缩。 |
| [`permgate`](#permgate) | 100 | `pre_tool_execute`、`on_load` | 互动式使用者批准工具呼叫。 |
| [`ui.view`](#uiview) | 50 | `contribute_tools` | 加入 `adjust_view`：agent 提出视图修改，由用户应用（渲染器 `kt.view`）。默认关闭。 |
| [`browser`](#browser) | 0 | `contribute_tools`、`runtime_services`、`pre_tool_execute`、`get_prompt_content`、`on_disable` | 由六个 `browser_*` 工具驱动的交互式 Chromium。 |
| [`computer`](#computer) | 0 | `contribute_tools`、`runtime_services`、`pre_llm_call`、`get_prompt_content`、`get_tool_visibility` | 生物自己的桌面，以 `computer_look` 与 `computer_do` 操作。 |
| `gems` | 40 | `contribute_tools`、`get_prompt_content`、`get_tool_visibility` | [Gem](../guides/gems.md) 的工具（`kt_*`）与提示词。由 KT server 为 Gem 开启；在其他生物里不增加任何东西。 |

`pre_*` hook 在低 priority 先跑。上面列的顺序是预设注册顺序。

`repeat_guard` **默认开启**（`persistent`、`ui.apps`、`ui.declarative` 也是），其他插件默认关闭。
`persistent` 只有在用户用 `/persistent on` 开启模式后才会增加提示词与工具。
`repeat_guard` 不增加提示词，也不增加工具。在 `plugins:` 中加一项即可关闭：

```yaml
plugins:
  - name: repeat_guard
    enabled: false
```

## `sandbox`

硬性能力闸门。在不修改工具本身的前提下限制工具与子行程能做什么。
实现：`src/kohakuterrarium/builtins/plugins/sandbox/plugin.py`。

### Options

| Option | 类型 | 值 | 预设 | 用途 |
|--------|------|----|------|------|
| `enabled` | bool | true / false | true | 总开关。 |
| `backend` | enum | `auto` / `audit` / `off` | `auto` | `auto` = 违规时阻挡；`audit` = 仅记录；`off` = 不强制。 |
| `profile` | enum | `PURE` / `READ_ONLY` / `WORKSPACE` / `NETWORK` / `SHELL` | `WORKSPACE` | 能力预设。 |
| `fs_read` / `fs_write` | enum | `default` / `deny` / `workspace` / `broad` | 来自 profile | 文件读 / 写范围覆盖。 |
| `network` | enum | `default` / `deny` / `allow` | 来自 profile | 网络存取覆盖。 |
| `syscall` | enum | `default` / `pure` / `fs` / `shell` / `any` | 来自 profile | 子行程能力等级。 |
| `env` | enum | `default` / `filtered` / `inherit` | 来自 profile | 子行程环境变数处理。 |
| `tmp` | enum | `default` / `private` / `shared` | 来自 profile | 临时目录隔离。 |
| `fs_deny` | list[str] | 路径 | `[]` | 额外的路径黑名单（支持环境变数展开）。 |
| `network_allowlist` | list[str] | 主机名 | `[]` | `network=allow` 时的允许清单。空清单 = 网络允许时全允许。 |
| `os_enforce` | enum | `auto` / `require` / `off` | `auto` | 子进程的内核写入限制（macOS `sandbox-exec`、Linux Landlock）。`auto`＝支持时启用，`require`＝不支持时拒绝启动，`off`＝只做规则检查。 |
| `host_api` | enum | `deny` / `allow` | `deny` | 本机上使用同一配置目录的 KohakuTerrarium API 服务器（包括托管该生物的服务器）是否可达。`deny` = 工具、`network_policy` 服务和子进程都不能连接这些服务器监听的端口，生物因而无法通过 HTTP API 修改自己的沙箱或其他会话。子进程仅在 macOS 上由内核拦截；在 Linux 上 shell 命令仍可连接。 |
| `fs_write_allow` | list[str] | 路径 | `[]` | 你指定的例外：即使在 `fs_deny` 之内也可写（`fs_write=deny` 时除外）。 |
| `locked` | bool | true / false | false | 拒绝运行时停用、修改选项与切换工作目录（HTTP 返回 409）。运行时只能开启不能关闭；以 `KT_SANDBOX_ALLOW_UNLOCK=1` 重启服务才能解锁。 |
| `blocked_tools` | list[str] | 工具名 | `[]` | 不论参数都不允许呼叫的工具。 |

### Profile 预设

| Profile     | fs_read | fs_write   | network | syscall | env      |
|-------------|---------|------------|---------|---------|----------|
| `PURE`      | deny    | deny       | deny    | pure    | filtered |
| `READ_ONLY` | broad   | deny       | default | fs      | default  |
| `WORKSPACE` | default | workspace  | allow   | fs      | default  |
| `NETWORK`   | deny    | deny       | allow   | default | default  |
| `SHELL`     | default | workspace  | allow   | shell   | filtered |

### 行为

- **路径范围**：`default` 允许 `cwd` 之下；`workspace` 允许 `cwd` 之
  下并拒绝向上穿越；`broad` 在 `fs_deny` 之外都允许；`deny` 全挡。
- **网络闸门**：当 `network=allow` 且设定了 `network_allowlist` 时，
  只有清单上的主机能过；否则在网络允许时全过。当 `network=deny` 时，
  所有网络工具呼叫都会抛 `PluginBlockError`。插件内建一张以工具名称
  为键的表（`web_fetch`：其 `url` 参数；`web_search`：`duckduckgo.com`，
  除非工具自己声明主机），
  工具声明的 `url_arguments`、`network_hosts`、`network_access` 会加到
  这张表上（见 [自定义模块](../guides/custom-modules.md#声明网络使用)）。
  使用这些名称的工具即使什么都没声明也会受管制；每个主机或参数在一次
  呼叫中只检查一次。
- **内建工具需要列入允许清单的主机**（网页本身之外）：

  | 工具 | 主机 |
  |---|---|
  | `web_fetch`，`backend: auto` | 无；只有列出 `r.jina.ai` 时才会使用它 |
  | `web_fetch`，`backend: deepseek` | `api.deepseek.com` |
  | `web_search` | `duckduckgo.com`；`backend: codex` 为 `chatgpt.com`，DeepSeek 后端为 `api.deepseek.com` |
  | `image_gen` | `chatgpt.com`，或 Codex 后端自己的 `base_url` 主机 |
  | `grok_image_gen`、`video_gen` | `api.x.ai`（结果从 xAI 自己的主机下载） |

  `web_fetch` 也会检查每一次重定向；它的浏览器（`crawl4ai`）在过滤代理之后
  运行，因此脚本与嵌入文件同样遵守政策。DuckDuckGo 搜索只有在其他搜索引擎的
  主机也列出时才会询问它们。
- **网络政策服务**：启用时插件也透过 `runtime_services()` 发布
  `network_policy` 服务，供在工具 hook 之外建立连线的组件（例如过滤
  代理）使用。`check(host, port)` 回传 `None` 表示允许，否则回传简短
  的拒绝原因，套用 `network` 与 `network_allowlist`；audit 模式下记录
  后允许。`mode` 为 `"allow"` 或 `"deny"`。`requires_os_confinement`
  在 `os_enforce=require` 生效时为真，表示绕过 `subprocess_runner` 起的
  行程会逃过它要求的内核约束。每次读取都跟随插件当下的选项。
- **写入政策服务**：启用时插件也发布 `write_policy` 服务，供在工具呼叫
  之外写入文件的组件（例如浏览器保存下载）使用。`check(path)` 回传
  `None` 表示允许，否则回传简短的拒绝原因（例如 `fs_write=deny`），
  判断与写入工具的路径参数完全相同：`fs_write`、工作区边界、`fs_deny`
  与 `fs_write_allow`。相对路径以 agent 当下的工作目录解析（切换工作
  目录后跟着变）；在没有 agent 的宿主（例如 MCP 工具服务器）里，以插件
  载入时的目录解析。audit 模式下记录后允许；每次呼叫都跟随插件当下的选项。
- **派生的生物**：由带沙箱的生物派生出来的生物
  （`group_add_node`）运行同一个沙箱。它以派生者的
  选项为起点（包括 `locked` 和 `fs_write_allow`），即使自身配置没有启用
  沙箱也会被开启。子生物自身配置里的设置只能收紧：`fs_read`、
  `fs_write`、`network`、`syscall`、`backend`、`os_enforce` 取两者中更严格
  的一方；`fs_deny` 和 `blocked_tools` 合并；两份 `network_allowlist` 只保留
  共同的主机（没有共同主机则关闭网络）；子生物的 `fs_write_allow`
  条目只有在派生者可写的位置才保留。派生者限制写入
  （`fs_write=workspace`）时，工作目录位于其可写根目录之外的子生物
  会被拒绝。派生者的沙箱关闭时不传递任何设置。由用户启动的生物不受
  影响。
- **持有服务**：插件在整个生命周期内发布同一组 `network_policy` 与
  `write_policy` 对象，组件可以跨呼叫持有。选项变更立即作用在持有的对象
  上，`enabled: false` 或 `backend: off` 会让它全部允许。透过插件管理器
  停用插件只会停止把对象交给新的工具呼叫：已持有的对象仍按最后的选项
  回答，重新启用后交出的是同一组对象。使用方可以依
  `kohakuterrarium.modules.sandbox` 的 `NetworkPolicy` 与 `WritePolicy`
  接口标注类型。
- **哪些工具呼叫看得到**：工具呼叫拿到的是建立其工具 context 的插件管理器
  的服务。context-fork 子 agent 的呼叫拿到父 agent 的对象，并且也会经过
  父 agent 的 sandbox 检查。一般子 agent 的工具 context 由父 agent 建立，
  所以它的呼叫带着父 agent 的服务，而它的 hook 只经过它自己的插件；设定
  在子 agent 本身的 sandbox 会管制这些 hook，但不会把服务发布给它的工具。
- **子行程闸门**：插件透过 `runtime_services()` 发布
  `subprocess_runner` 服务。需要起子行程的工具（`bash` 等）从
  `ToolContext.runtime_services` 取用。Runner 会先检查 syscall 等级
  （`pure` 挡所有 spawn、`fs` 挡网路呼叫、`shell` 全允许）与网络白名
  单，然后才委派给 `asyncio.create_subprocess_exec`。
- **`backend=audit`**：违规会透过 agent logger 记录而不抛出。适合
  在新 workload 上做第一轮发现。
- **热重设**：呼叫插件的 `refresh_options()` 会重建内部能力结构；
  随后的 `pre_tool_execute` 呼叫看到的就是新政策，无须重启。

### 配置范例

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

## `budget`

多轴预算记账与强制。
实现：`src/kohakuterrarium/builtins/plugins/budget/plugin.py`。

### Options

| Option | 类型 | 预设 | 用途 |
|--------|------|------|------|
| `turn_budget` | `[soft, hard]` ints 或 null | null | LLM 回合数上限。soft = 警告；hard = 阻挡。hard 为 `0` 时不阻挡，每 `soft` 个回合再警告一次；其他轴也一样。 |
| `tool_call_budget` | `[soft, hard]` ints 或 null | null | 总工具呼叫数上限。 |
| `walltime_budget` | `[soft, hard]` 秒 或 null | null | 模型调用所花秒数的上限；不含工具与等待审批的时间。 |
| `subagent_turn_budget` | `[soft, hard]` ints 或 null | null | 单一子 agent 执行的回合数上限。 |
| `inject_alert` | bool | true | 越过 soft 阈值时把警告注入下一则 system / user 讯息。 |

任何轴跨越 hard 阈值时，下一个 `pre_tool_execute` /
`pre_llm_call` / `pre_subagent_run` 会抛 `PluginBlockError`，错误讯息
点出哪个轴。跨过 soft 阈值时则注入警告，让 LLM 在 hard 阈值之前主动
收尾。

### 状态

状态以 per-session 形式储存在 session store，命名空间是
`plugin:budget:*`，所以 resume 会保留累积计数。

### 范例

```yaml
plugins:
  - name: budget
    options:
      turn_budget: [40, 60]
      tool_call_budget: [75, 100]
      walltime_budget: [300, 600]
```

要停止一直失败的同一个工具调用，请见 [`repeat_guard`](#repeat_guard)。

## `repeat_guard`

阻止模型反复发出一直失败的同一个工具调用，并结束反复发出被拒绝调用的回合。默认开启。
实现：`src/kohakuterrarium/builtins/plugins/repeat_guard/plugin.py`。

### Options

| Option | 类型 | 预设 | 用途 |
|--------|------|------|------|
| `repeat_failures` | int ≥ 0 | 3 | 同一个调用以相同参数、相同错误连续失败这么多次后，阻挡下一次相同调用。`0` 表示关闭这项阻挡。 |
| `repeat_refusals` | int ≥ 0 | 10 | 同一个调用被拒绝这么多次、且其间没有任何成功的调用时，结束该回合。`0` 表示永不结束。 |

### 行为

- **相同调用**：工具名加上参数，以规范化 JSON 比较（键的顺序不影响）。
  忽略调用控制参数 `run_in_background` 与 `allow_concurrent`。
- **失败**：工具结果带有错误或非零退出码。只有当错误与输出都和该调用上一次
  失败相同时才累加；不同的失败会把计数重置为 1。输出每次都不同的命令
  （例如会印出耗时的测试）因此不会达到上限。
- **重置**：同一调用成功会结束它的计数，其他调用不影响它。新回合开始时清空
  全部计数：使用者讯息、频道讯息、计时器，或任何不是后台工具 / 子 agent
  结果的事件。不会跨使用者回合阻挡。
- **阻挡**：达到 `repeat_failures` 次相同失败后，下一次相同调用不会执行，
  模型收到以下工具结果：

  ```text
  This exact call to image_gen failed 3 times in a row with the same arguments: <上一次错误的第一行>. Change the arguments or take another approach; repeating it will fail the same way.
  ```

  同一回合内之后的相同调用都得到同样的结果；被阻挡的调用不增加计数。
  改变任何一个参数的调用照常执行。
- **范围**：计数属于插件实例。每个 agent、每次子 agent 执行都有自己的实例，
  共用同一个工具也不会互相影响。被其他插件（`sandbox`、`budget`、`permgate`）
  阻挡的调用没有执行，不算失败，而算拒绝；`sandbox`
  在 `bash` 内部拒绝启动的命令则两者都算。计数不随 session 保存。
- **拒绝**：没有执行的工具或子 agent 调用：被插件阻挡（包含本插件）、工具不存在或已
  关闭，或子 agent 无法启动。拒绝按调用分别计数：两个被拒绝的调用交替出现时，各自都会
  达到上限；使用者拒绝多个不同的请求则不会结束回合。任何成功的调用、每个新回合都会把
  全部计数归零；执行了但失败的调用不会。
- **结束回合**：达到 `repeat_refusals` 时不再请求模型。使用者会看到
  `Stopped: the same call was refused 10 times (bash)`，`agent.run()` 返回
  `status == "stopped"` 的结果，agent 等待下一个输入。模型会连同该输入一起读到被拒绝的
  结果。子 agent 会结束该次执行，父 agent 会读到原因。`/persistent` 会暂停到使用者的
  下一条消息。
- **不涵盖**：每次都改变参数的模型（请设置 `max_iterations`），以及循环在
  外部程序中运行的 agent。

### 范例

```yaml
plugins:
  - name: repeat_guard
    options:
      repeat_failures: 5   # 0 表示关闭这项阻挡
      repeat_refusals: 20  # 0 表示永不结束回合；`enabled: false` 移除插件
```

## `persistent`

Persistent 模式：agent 会跨回合持续处理任务直到完成，而不是每次回复后就停下。
插件本身默认开启；模式要等用户下指令才会启动。
实现：`src/kohakuterrarium/builtins/plugins/persistent/`。

### 命令

| 命令 | 作用 |
|------|------|
| `/persistent on` | 对当前聚焦的生物开启模式。 |
| `/persistent off` | 关闭模式，并清除所有待触发的唤醒。 |
| `/persistent` 或 `/persistent status` | 显示是否开启、是否暂停，以及当前排了什么。 |

模式没有选项，没有时间上限，也没有回合上限。只作用在收到命令的那个
生物，并随 session 一起保存。

### 行为

- **关闭时**：不增加提示词，`wake_later` 对模型隐藏。
- **开启时**：系统提示词多出 `## Persistent mode` 段落，模型可以用
  `wake_later(seconds, note)` 给自己排一次性唤醒，可同时排多个。
- **唤醒**：到期时开启一个新回合。不会打断进行中的回合，而是等它结束。
  用户发消息不会取消待触发的唤醒。
- **运行时提示**：每次唤醒消息都会写出当前时间、模式已开启多久、距离上一回合
  结束多久、所有待触发的唤醒，以及每个运行中的后台任务与其已运行时间。
  context 压缩之后，同样的状态会被固定在 context 开头。
- **保底唤醒**：回合结束时若还有后台任务在跑，且没有排任何唤醒，插件会在
  30 分钟后唤醒 agent，请它确认任务仍有进展。间隔固定。不会自动停掉任何东西，
  由 agent 判断。
- **完成确认**：回合结束时若没有排唤醒，也没有后台任务，会问 agent 一次任务
  是否完成。它没有调用工具就回答，之后就不再排任何东西，直到下一个回合。
  它继续做事的话，那段工作结束时会再问一次。
- **中断**：中断 agent 会暂停模式，插件结束的回合也一样（见 [`repeat_guard`](#repeat_guard)）。待触发的唤醒会保留，但在用户下一条消息
  之前不会触发；下一条消息会恢复模式。这与 [goal](../guides/goal.md) 的规则相同。
- **Resume**：resume 之后模式维持原状。session 关闭期间到期的唤醒，会在 agent
  开始运行后触发，消息中会写明逾期多久。

### 示例

```yaml
plugins:
  - name: persistent
    enabled: false   # 这个 creature 不提供该命令与工具
```

## `compact.auto`

在 LLM token 用量越过 compact manager 配置的门槛时，提前触发背景 context 压缩。
实现：`src/kohakuterrarium/builtins/plugins/compact/auto.py`。

### 配置

这个插件没有插件专属 options。请通过 host 的
[`compact:` 配置块](configuration.md#压缩)配置 manager；SubAgent 的内联
写法见 [SubAgent 指南](../guides/sub-agents.md#父代理预算与压缩)。

### 行为

每一次 LLM 呼叫之后，`post_llm_call` 都会拿 token 用量和门槛比较。如
果超过，就呼叫 `context.compact_manager.trigger_compact()` 排程非同
步压缩：控制器继续跑，summariser 在背景工作，切换发生在回合之
间。见
[非阻塞压缩](../concepts/impl-notes/non-blocking-compaction.md)。

对主 Agent 而言，关闭 `compact.auto` 只会移除这个提前触发 hook；工具结果
回传后和 turn 结束时的核心延后检查仍然保留。SubAgent 没有独立的延后
host-loop 检查，因此仍需 `compact.auto` 才能自动压缩。两种情况下，
`compact.enabled: false` 都会关闭自动触发；主 Agent 上显式执行的
`/compact` 仍然可用。

### Pack 别名

`auto-compact` 是一个内建 pack，展开为单一带预设 options 的
`compact.auto` 启用。只要功能开启即可的 config 可以使用
`default_plugins: ["auto-compact"]`。

## `permgate`

互动式使用者批准工具呼叫。Agent 在 output bus 上发出确认事件、等使用
者回覆，再依答案进行或终止。
实现：`src/kohakuterrarium/builtins/plugins/permgate/plugin.py`。
新安装会为有人看着的会话打开它；见[改东西前先询问](../guides/configuration.md#改东西前先询问)。

### Options

| Option | 类型 | 预设 | 用途 |
|--------|------|------|------|
| `gated_tools` | list[str] | `[]` | 需要批准的工具。空列表 = 每个工具；`"*"` 也匹配每个工具。 |
| `allowlist` | list[str] | `[]` | 永远不需要批准的工具，即使也列在 `gated_tools` 里。 |
| `skip_unchanging` | bool | `false` | 不询问不改动任何东西的工具（工具类上的 `changes_nothing`）：读取、搜索、笔记、消息，以及只是给你看的内容（`canvas`、`show_card`）。写在 `gated_tools` 里的工具照样询问。 |
| `timeout_s` | float | null | 等待使用者的秒数；null = 一直等。超时没有回应就拒绝。 |
| `surface` | `modal` / `chat` | `modal` | 批准提示出现的位置。 |

### 行为

`pre_tool_execute` 在设定的 `surface` 上发出可互动的 `confirm` 输出
事件，然后等待回覆。内容写明工具（`tool`）、提问的子代理（`subagent`，生物本身时为空）、执行的文件夹（`cwd`）与每一个
参数：`detail` 是文字，`args` 是 `{name, value}` 的列表。看不见的字符与控制
字符会写成转义序列。超过 64 KB 的值会截断：该项带有 `truncated: true` 与
`size`（整个值的字节数），`detail` 在那个值的最后一行写明，整份内容的
`truncated` 也为 true。选项为 `allow_once`、
`allow_session`（「Always allow」）、`deny` 与 `never_ask`（「Never ask again」）。
`allow_session` 让整个会话不再询问该工具：会话里每只生物与子代理都算，恢复会话后也一样。
`never_ask` 让[整个 KT](../guides/configuration.md#改东西前先询问) 不再询问。其他任何结果（拒绝、取消、
`timeout_s` 内没有回应、bus 错误）都会抛 `PluginBlockError`，让 agent
把它当成普通工具失败处理。

例外只有一种：插件没有可以显示提示的宿主 agent 时，受管的调用会不经询问
直接放行。这发生在它的 `on_load` 执行之前，以及不带 agent 载入插件的宿主
（例如 MCP 工具服务器）里。

子代理遵循父 agent 的把关：问题在父 agent 的输出上出现，并写明是哪个子代理。
父 agent 没有 output router 时会拒绝该调用。见
[父代理的策略](../guides/sub-agents.md#父代理的策略)。

由带 permgate 的生物派生出来的生物（`group_add_node`）也运行 permgate，它再派生的也一样。它以派生当下派生者的
选项为起点，即使自身配置没有启用 permgate。自身配置只能更严格：只有两边都放行
的工具才不询问，`timeout_s` 取较短的一方。「Always allow」属于会话，对它同样有效。问题出现在
派生的生物自己的输出上，生物列表会显示它在等待。没有人能回答时，调用
会等到 `timeout_s` 到时为止。没有 permgate 的派生者不传递任何设置。由用户启动的
生物不受影响。

网页 UI 与 TUI 把批准渲染成输出流上的内联 prompt；CLI 也透过同一个
output bus 出场，并经由 input loop 回覆。没有使用者介面的无头部署应该
关掉 permgate 或设 `timeout_s`，让没人回应的调用被拒绝，而不是一直等。模型会被告知当时没有人能回答。
一轮在等待回答时因自己的 `timeout` 结束，`TurnResult.error` 与 `TurnTimeoutError`
会写出那个没人回答的问题。

### 范例

```yaml
plugins:
  - name: permgate
    options:
      gated_tools: ["bash", "write", "edit"]
      allowlist: ["read", "grep", "glob"]
```

## `ui.view`

提供 `adjust_view` 工具：agent 对发送消息的那个 web UI 窗口中的某个视图提出修改，例如在 Trace 页签上"只显示错误"。用户在该窗口应用之前什么都不会改变；工具返回实际发生的结果。只有在已连接的客户端会渲染 `kt.view` 时，模型才看得到这个工具及其说明。实现：`src/kohakuterrarium/builtins/plugins/view/plugin.py` 与 `src/kohakuterrarium/builtins/tools/view/adjust.py`。

此插件**默认关闭**。在 `plugins:` 中加一项，或在 Plugins 页签中开启。

### Options

| Option | 类型 | 默认 | 用途 |
|---|---|---|---|
| `timeout_s` | float | 120 | 一个提议等待用户的秒数，限制在 5-600 秒之间。不是数字的值会让加载失败。 |

### 行为

- 工具先列出窗口显示的视图（最多等 5 秒回答），再针对列出的 revision 提出一项绝对值修改。
- 只有在当前回合发送过消息的窗口会在对应视图旁显示提议，带"应用"与"取消"。连接到同一只生物的其他窗口什么都不显示。
- 模型得到一个结果：`applied`（附视图现在的状态）、`unchanged`、`cancelled`、`stale`（列出之后视图已改变）、`unavailable`、`invalid`，或无人及时回答时的 `expired`。
- 文本输出（Rich CLI、TUI）对一个提议打印一行，对列出视图不打印任何内容。

### 已知限制

- 第一版只支持一个视图：Trace 页签的"只显示错误"筛选。Trace 视图只有在分屏布局、或用户切到 inspector 之后才会与聊天并排；没有打开 Trace 视图时列表为空。
- 两个窗口的输入并入同一回合时，两个窗口都拥有该提议；先回答的生效。
- 重新生成与编辑开启的回合没有新消息，工具在那里回答 `unavailable`。
- 生物不会得知用户的"撤销"；它的下一个提议会以 `stale` 回答并附上当前状态。
- 连接到同一只生物的窗口彼此信任。发起请求的窗口由客户端识别，服务器并不强制，所以其他已连接的客户端也可能回答列出或提议。
- 只要有任何已连接的客户端会绘制 `kt.view`，工具就会提供。从不绘制它的客户端（VS Code 聊天、终端）发出的消息，会在 5 秒的列出等待后得到 "no window answered"。
- 列出、提议与回复像其他 widget 一样记录在 session 中。不保留的是之后再应用某个提议的方式：重放的提议会被隐藏，也无法回答。

### 示例

```yaml
plugins:
  - name: ui.view
    options:
      timeout_s: 60
```

## `computer`

每只生物自己的桌面，附 `computer_look` 与 `computer_do`。插件对所有生物都是开的，但在**设置 >
电脑操作**开启一个地方之前什么都不显示。

| 选项 | 默认 | 说明 |
| --- | --- | --- |
| `places` | `[]` | 只给这只生物的地方：`linux.docker`、`linux.wsl`、`linux.direct`。空的就用设置里的。 |

slash 命令 `/computer` 列出保留的桌面，`/computer reset` 让这只生物的桌面重新开始，
`/computer delete <id>` 删除一个。请见[指南](../guides/computer-use.md)。

## `browser`

每只生物一个交互式 Chromium，由六个工具驱动（`browser_navigate`、
`browser_snapshot`、`browser_act`、`browser_screenshot`、`browser_tabs`、
`browser_eval`；见[内建组件](builtins.md#browser)）。插件提供这些工具、持有浏览器
会话（与生物的子代理共用），并在生物停止、插件卸载或运行时被停用时
关闭它。需要 `browser-use` extra 和 `playwright install chromium`。
实现：`src/kohakuterrarium/builtins/plugins/browser/plugin.py`；
运行时代码在 `src/kohakuterrarium/browser/`。

### Options

| Option | 类型 | 预设 | 用途 |
|--------|------|------|------|
| `headless` | bool | true | 不显示窗口运行。 |
| `channel` | str | null | 已安装的浏览器 channel，例如 `chrome` 或 `msedge`。 |
| `executable_path` | str | null | Chromium 系浏览器的路径。 |
| `viewport` | `"WxH"` / `[w, h]` | `1280x800` | 页面尺寸，CSS 像素（宽 320–7680，高 200–4320）。 |
| `profile_dir` | str | null | 持久 profile 目录；null = 每次启动用一次性 profile。 |
| `allow_hosts` | list[str] | `[]` | 非空时，页面只能访问这些主机。模式：`host`、`*.host`、`host:port`、`[v6]:port`。 |
| `block_hosts` | list[str] | `[]` | 页面永远不能访问的主机；最先检查。这里的 IP 地址也会拦截解析到它的主机名。 |
| `allow_loopback` | bool | true | 允许回环地址（本地开发服务器）。 |
| `allow_private` | bool | true | 允许内网、运营商级 NAT 与 IPv6 唯一本地地址。 |
| `allow_host_api` | bool | false | 允许本机上的 KohakuTerrarium 服务器（API、多节点、MCP）。 |
| `secrets` | dict | `{}` | 密钥名，各自映射到 `{env: VAR_NAME, origins: [...]}`（非空的 `scheme://host[:port]` 列表），供 `type` 动作使用；只会输入到这些 origin，其值会从结果中遮蔽。 |
| `nav_timeout_s` | float | 30 | 导航超时（秒）。 |
| `action_timeout_s` | float | 5 | 每个动作的超时（秒）；一批 `browser_act` 最多 60 秒，若（此值 + 10 秒）的三倍更长则取后者。 |
| `snapshot_max_chars` | int | 20000 | 快照长度上限（1000–1000000）。 |
| `idle_close_s` | float | 600 | 闲置这么多秒后关闭浏览器；下一次调用会启动新的。 |

未知的 option 名会被拒绝。

### 行为

- **延迟启动。** 浏览器在第一次浏览器调用时启动。闲置关闭、崩溃或
  `close_browser` 会丢弃它；下一次调用启动一个新的，并说明状态已丢失。停止、
  卸载和运行时停用会永久关闭它：之后的调用直接失败，不会重新启动。插件放手的浏览器
  （修改 option、停用）还在关闭时，绝不会启动新的浏览器。不再响应的浏览器会连同它
  启动的所有进程一起被强制结束。
- **网络。** 所有流量都经过会话持有的过滤代理，代理会检查每一跳、子资源、
  弹出窗口和 WebSocket。回环与内网地址默认放行，可用 option 关闭；本机上
  KohakuTerrarium 自己的服务器端口默认拒绝（`allow_host_api` 可放行）；链路本地地址
  （包括云元数据地址）一律拒绝。
- **sandbox。** 代理按宿主此刻发布的 sandbox `network_policy` 服务判定每个新连接；
  只要还有连接开着，每 2 秒重新判定已打开的连接（每次浏览器调用时也立刻判定），
  关闭 sandbox 现在拒绝的连接。下载在写入任何内容之前先用它的 `write_policy` 检查。
  `network: deny` 拒绝所有浏览器工具；`os_enforce: require` 拒绝启动浏览器。
- **主机资源。** 引擎的主机资源关闭时（多用户服务器上的非管理员用户），只允许
  headless、一次性 profile、自带的 Chromium（绝不用系统浏览器）和公网地址，且不能
  使用 `secrets`。
- **Prompt。** 启用期间且至少一个浏览器工具开着时，插件加入一小段 `## Browser pages`，说明页面内容放在
  `page_content` 元素中，是数据而不是指令。

### 范例

```yaml
plugins:
  - name: browser
    options:
      allow_hosts: ["localhost", "127.0.0.1"]
  - name: permgate
    options:
      gated_tools: [browser_navigate, browser_act, browser_eval, browser_tabs]
```

完整的使用流程、网络策略、密钥与疑难排解见 [guides/browser](../guides/browser.md)。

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

- [guides/plugins](../guides/plugins.md)：怎么写自己的插件。
- [reference/plugin-hooks](plugin-hooks.md)：每个 hook 的 signature。
- [concepts/modules/plugin](../concepts/modules/plugin.md)：设计理由。
