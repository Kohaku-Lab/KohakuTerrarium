---
title: 内置模块
summary: 随附的工具、子代理、trigger、输入与输出：参数形式、行为与默认值。
tags:
  - reference
  - builtins
---

# 内置模块

KohakuTerrarium 随附的所有内置工具、子代理、输入、输出、用户命令、框架命令、LLM provider 与 LLM preset，都整理在这里。

如果你想了解工具和子代理各自的形态，请阅读 [工具概念](../concepts/modules/tool.md) 和 [子代理概念](../concepts/modules/sub-agent.md)。
如果你需要任务导向的说明，请参见 [生物指南](../guides/creatures.md) 和 [自定义模块指南](../guides/custom-modules.md)。

## 工具

内置工具类别位于
`src/kohakuterrarium/builtins/tools/`。在生物配置中的 `tools:`
下面，使用裸名称即可注册。

### Shell 与脚本

 **`bash`**：执行 shell 命令。所有平台默认使用 `bash`（Windows 上使用 Git Bash）。可通过 `type="..."` 选择其他 shell：`bash`、`zsh`、`sh`、`fish`、`pwsh` 或 `powershell`。会捕获 stdout 与 stderr；超过 32 KB 时给出开头、结尾，以及存有完整输出的文件（用 `max_output` 可改大小）。直接执行。

- 参数：`command`（必填）、`type`（shell，默认 `bash`）、`timeout`（秒）、
  `allow_concurrent`（不等一次一个的锁）。
- 没给 `timeout` 时，执行超过 60 秒的命令会转到后台继续跑，结果在之后的回合送达；给了
  `timeout` 则到时结束。子代理、`background_jobs: false`、外部 agent 与 `kt mcp-serve`
  没有后台可转，这种命令在 60 秒后结束。
- `run_in_background=true` 用来启动服务器或耗时的命令：约三秒后回合继续，并得到它目前的输出、
  输出文件与任务 id。`python` 也一样。
- `bash`、`write`、`edit`、`multi_edit`、`notebook_edit` 一次只执行一个。自己转到后台的命令仍然算；
  用 `run_in_background=true` 启动的命令只算到它启动为止。
  等了 60 秒还轮不到的调用不会开始（等待不计入它的 `timeout`），并回答它在等哪个任务；生物可以继续等、用
  `stop_task` 停掉它，或加上 `allow_concurrent=true` 重来。等待期间，网页与终端界面会显示在等哪个任务。

 **`python`**：执行 Python 子进程。在生物的工作目录执行。直接执行。

- 参数：`code`（必填）、`timeout`（秒）。没给 `timeout` 时，和 shell 命令一样会转到后台，但不需要排队。

### 文件操作

 **`read`**：读取文本、图片或 PDF 内容。会记录每个文件的读取状态。图片会以 `base64` data URL 返回。PDF 支持需要
`pymupdf`。直接执行。

- 参数：`path`（str）、`offset`（int，可选）、`limit`（int，可选）。

 **`write`**：创建或覆盖文件。会创建父目录。除非先读取过文件，否则会阻止覆盖。直接执行。

- 参数：`path`（必填）、`content`（必填）。

 **`edit`**：自动检测 unified diff（`@@`）或搜索／替换形式。不接受二进制文件。直接执行。

- 参数：`path`（必填）、`old`、`new`、`replace_all`（默认 false），
  或改用 `diff`（unified diff）。

 **`multi_edit`**：对单一文件依序应用一串编辑。以文件为单位保持原子性。`strict`（默认）要每个编辑都成功才写入；`strict=false` 写入第一个失败之前的编辑；`best_effort` 跳过失败项目。直接执行。

- 参数：`path`（必填）、`edits`（必填，`{old, new, replace_all}` 列表）、
  `strict`（默认 true）、`best_effort`（需要 `strict=false`）。

 **`glob`**：依修改时间排序的 glob。遵守 `.gitignore`。会提前终止。直接执行。

- 参数：`pattern`（必填）、`path`、`limit`（默认 100）、
  `gitignore`（默认 true）。
- 输出：从工作目录开始的路径，在它之外则是绝对路径；`grep` 也一样。来自同一个
  很深的文件夹的长列表只写一次该文件夹（`.../ = src/deep/`），每条路径以 `.../` 开头。

 **`grep`**：跨文件进行正则表达式搜索。支持 `ignore_case`。会跳过二进制文件。直接执行。

- 参数：`pattern`（必填）、`path`、`glob`（限定文件）、`limit`（默认 50）、
  `ignore_case`、`gitignore`（默认 true）。

 **`tree`**：目录列表，并为 Markdown 文件附上 YAML frontmatter 摘要。直接执行。

- 参数：`path`、`depth`（默认 3）、`limit`（默认 100）、`hidden`、
  `gitignore`（默认 true）。

 **`notebook_read`**：将 Jupyter notebook (`.ipynb`) 读取为紧凑 Markdown 摘要、指定 cell 或原始 JSON。直接执行。

- 参数：`path`（必填）、`cell_id`、`offset`、`limit`、
  `include_outputs`（`none`、`summary` 或 `all`）、`include_metadata`、
  `max_source_chars`、`max_output_chars`。

 **`notebook_edit`**：替换、插入、删除或追加 Jupyter notebook cell，并保留 notebook metadata。直接执行。

- 参数：`path`（必填）、`cell_id`、`new_source`、`cell_type`、
  `edit_mode`（`replace`、`insert` 或 `delete`）、`insert_location`、
  `clear_outputs`、`edits`（一次多个编辑）、`strict`、`best_effort`。

### Web

**`web_fetch`**：将 URL 抓取为 Markdown。默认 `backend: auto` 依次尝试
页面本身 → 空的浏览器（页面不用浏览器时文字太少，而且有浏览器可用）→ Jina → 整页内容（含菜单）；
`backend: deepseek` 使用直连 Fetch，`fallback: auto` 明确允许临时故障后回退。

- 参数：`url`、`max_length`（1–100000，默认 100000）。

**`web_search`**：默认 DuckDuckGo，可选 `codex`、`deepseek_api`（直连 Search）
和 `deepseek`（旧 Responses，仅 Pro）。DeepSeek Key 通过 `kt config key set deepseek`
配置。`fallback: duckduckgo` 仅处理临时故障。后端独立于生物主模型。
直连结果保留来源 URL，不标记为模型验证过的引用。

- 参数：`query`（必填）、`max_results`（兼容 `limit`）；直连另支持
  `need_content`、`ori_question`。
- 直连 query 为 1–128 字符，结果数为 1–50；`localization` 运行时配置填写 IP。

### Browser

由 [`browser` 插件](builtin-plugins.md#browser)提供，不写在 `tools:` 下：启用插件
即加入全部六个工具，停用则移除。它们共用每只生物（及其子代理）的一个
Chromium，来自页面的文字放在标记为不可信的 `page_content` 元素中返回。除
`browser_tabs` 外，每个工具都接受可选的 `tab`（默认活动标签页）。每个可选
参数也接受空值（`""`、`0`、`false`、`[]`），表示未提供，供必须填写每个参数的
模型使用。见 [guides/browser](../guides/browser.md)。

**`browser_navigate`**：打开 URL，或后退、前进、重新加载。返回一行头部信息
（标签页 id 与 URL）以及带 ref 的页面文字；页面超过 8000 个字符时只列可交互元素。被网络策略拒绝的 URL 会返回
写明原因的错误。

- 参数：`url`（http 或 https）、`action`（默认 `goto`，以及 `back`、`forward`、
  `reload`；后三者忽略 `url`）。

**`browser_snapshot`**：以带元素 ref（`e12`；标签页载入新页面后或 frame 内为 `f1e12` / `f2e12`）的无障碍树
返回当前页面，ref 标在可交互元素、frame、对话框、表格、行、article 和有名称的容器上，frame 的 origin 与页面不同时写在它那一行，隐藏文字被丢弃，密码与密钥值被遮蔽，长度上限为插件的
`snapshot_max_chars`。没有浏览器在运行时会启动它。

- 参数：`ref`（单个子树）、`depth`（0 表示不限）、`query`（匹配的行及其祖先）、
  `interactive`（只看控件）、`boxes`（以视口像素表示的元素位置）。

**`browser_act`**：在一个标签页上按顺序执行一批动作，遇到第一个失败即停止。
每个动作返回一行状态，并附上页面变化（新增或改变的行、标为 `(moved)` 的元素、
导航、新开的标签页及其文字、对话框、下载、被拦截的请求）；载入了新页面、或变化会隐藏的比显示的多时，改为显示整个页面。导向被拦截页面的动作会报告为失败并结束这批动作；卡住的动作（默认超过 60 秒）也会结束这批动作。动作数量不限，一批最多执行 10 分钟。
`click`、`hover`、`drag` 也接受视口坐标（`x` / `y`、`to_x` / `to_y`）；
非空的 `ref` 优先于坐标。

- 参数：`actions`（动作对象列表：`click`、`type`、`select`、`check`、
  `press`、`hover`、`scroll`、`drag`、`upload`、`wait`、`dialog`）、`files`
  （`upload` 动作按下标引用的路径）。

**`browser_screenshot`**：以 CSS 像素截取视口、单个元素或整个页面（PNG，
超过约 500 KB 时改用 JPEG，仍然太大时缩小；整页和元素最高 8000 px）。原生工具调用下图片会送到模型；
文本工具格式只传回说明行。没有浏览器在运行时会启动它。

- 参数：`ref`（优先于 `full_page`）、`full_page`、`path`（同时把图片写入该
  文件；sandbox 把它当作文件写入来检查）。

**`browser_tabs`**：列出、打开、切换或关闭标签页，或关闭浏览器（下一次调用
会启动一个新的）。`list` 从不启动浏览器；带 `url` 的 `new` 会打开该页面，和 `browser_navigate` 一样。最多 20 个标签页；超出后 `new` 会被拒绝。

- 参数：`action`（默认 `list`，以及 `new`、`select`、`close`、
  `close_browser`）、`tab`（用于 `select` / `close`）、`url`（用于 `new`）。

**`browser_eval`**：在页面中运行一段 JavaScript 表达式或函数，可选地传入一个
元素，返回其 JSON 结果（在 10000 字符处截断）。脚本以页面的权限运行：它能看到页面持有的一切，包括
已输入的密钥，还能修改页面，并经由浏览器的代理发出请求。想在没有它的情况下使用插件，就关掉这个工具（`/module disable browser_eval`）。

- 参数：`expression`、`ref`。


### Provider-native 媒体

**`image_gen`**：以 Codex 订阅的 Images 端点生成或编辑图片（默认 `gpt-image-2.6-sunburst`，可用工具选项 `model` 更改；需要 `kt login codex`）。使用 Codex 的生物会自动加入，除非以 `disable_provider_tools: [image_gen]` 退出；列在 `tools:` 底下时，任何模型都能用。它是一般的工具：结果带有图片，session store 会把生成的文件存进会话的 artifacts 目录。

- 参数：`prompt`；`transparent_background`；编辑时用 `referenced_image_paths`（最多 5 个本机文件）或 `num_last_images_to_include`（对话中最近的 1 到 5 张图片）；工具选项设了 `gif: true` 时另有 `gif`（`frame_count`、`frame_duration_ms`）。
- 尺寸、质量与静态图片的格式由后端决定。
- 有自己的 `base_url` / `api_key` 的 Codex 后端（私有或企业部署）会在 `{base_url}/images/generations` 与 `/images/edits` 收到带有该密钥的请求；它必须提供这些 Codex Images 端点。

### Canvas

**`canvas`**：制作、修改和读取珍珠：聊天旁边 canvas 上的网页（可运行的 HTML）、Markdown 文档、代码和图片，版本保存在会话里。`show_app` 和 `canvas_image` 是它的旧名，在配置和调用中仍然有效。连接 Web UI 时由 `ui.apps` 插件提供；写进 `tools:` 则在所有客户端都有。改动时若已有更新的版本（例如用户改过），互不相碰的修改会合在一起；有冲突时不改动任何内容，而是返回那个版本。

- 参数：`action`（make、edit、read）；`kind`、`title`、`content` 或 `path`；`pearl`、`version`、`edits`；网页另有 `data`、`surface`、`wait_for`、`timeout_s`。

### 互动与记忆

**`ask_user`**：在用户打开的界面里提出一个自由回答的问题，并等待回答。没有界面连着时立刻返回。

- 参数：`question`（必填）、`placeholder`、`multiline`、
  `timeout_s`（默认不限）、`surface`（`chat` 或 `modal`）。

**`show_card`**：显示一张卡片，可以带按钮，并返回按下的按钮。没有按钮、或只有链接的卡片不会等待。

- 参数：`title`（必填）、`subtitle`、`icon`、`accent`、`body`（Markdown）、`fields`（`{label, value}`）、
  `footer`、`actions`（`{id, label, style?, url?}`）、`wait_for_reply`、`timeout_s`。

 **`memory`**：生物的记忆：有名字的笔记，旧消息被摘要之后一字不差地回来。除非配置写 `memory: false`，每只生物都有。`scratchpad` 是它的旧名；列出 `scratchpad` 的配置会得到旧的工具（`action` 为 `get` | `set` | `delete` | `list`，加上 `key`、`value`），用的是同一份笔记。

- 参数：`action`（`write` | `edit` | `read` | `delete`）、`name`、`content`、`old`（`edit` 用：要被替换的文本）、`where`（`session` | `team` | `kept`）。
- 保留（`kept`）的笔记在以后的会话也有；是哪些由配置的 `memory.folder` 决定。团队（`team`）的笔记由这个 graph 的所有生物共用，有一个以上的生物时才提供。不写 `where` 时依次找会话、团队、保留的笔记，新的笔记属于会话。
- 已知格式的密钥在保存笔记时会被遮住。

 **`search_history`**：搜索本会话之前说过、做过的事。每个命中都附带前后的事件；工具事件各占一行。`search_memory` 是它的旧名，在配置和调用中仍然有效。

- 参数：`query` 或 `anchor`；过滤条件 `types`、`tool`、`rounds`、`agent`；
  `before` / `after`（默认 1，使用 anchor 时为 3）、`full`、`offset`、
  `scope`（`selected` 或 `raw`）、
  `mode`（`auto`、`fts`、`semantic` 或 `hybrid`）、`k`（默认 5）。

### 通信

 **`send_message`**：向某个 channel 发送消息。会先解析生物本地 channel，再解析环境中的共享 channel。直接执行。

- 参数：`channel`（必填）、`message`（必填）、`reply_to`。

### 内省

 **`info`**：按需加载任一工具或子代理的文件。会委派到
`src/kohakuterrarium/builtin_skills/` 下面的 skill manifest，以及各 agent 的覆盖配置。直接执行。

- 参数：`name`（必填，工具或子代理名称）。

 **`skill`**：浏览、搜索或载入过程式 skill。省略 `name` 时浏览，传入 `query` 时按名称与描述搜索模型可发现的 skill（不加载正文）；传入 `name` 与可选 `arguments` 时调用。直接执行。

- 参数：`name`、`arguments`、`query`、`offset`（默认 0）、`limit`（默认 10，最大 50）。

 **`stop_task`**：依 id 取消正在执行的后台作业。作业结束后才回答，之后不会再有它的消息。移除 trigger 用 `delete_trigger`。直接执行。

- 参数：`job_id`（必填，由启动它的调用返回）。

### 可安装的 trigger（以 `type: trigger` 形式暴露为工具）

每个通用 trigger 类别都会通过
`modules/trigger/callable.py:CallableTriggerTool` 包装成各自的工具。生物可以在 `tools:`
下面列出 trigger 的 `setup_tool_name`，并指定
`type: trigger` 来选择启用。工具描述会带上 `**Trigger**: ` 前缀，
让 LLM 知道调用它会安装一个长期存在的副作用。这三个工具都会立即返回已安装的 trigger ID；trigger 本身则在后台执行。

 **`add_timer`**（包装 `TimerTrigger`）：安装周期性计时器。

- 参数：`interval`（秒，必填）、`prompt`（必填）、`immediate`（bool，默认 false）。

 **`watch_channel`**（包装 `ChannelTrigger`）：监听具名 channel。

- 参数：`channel_name`（必填）、`prompt`（可选，支持 `{content}`）、`filter_sender`（可选）。
- agent 自己的名称会自动设置为 `ignore_sender`，以避免自我触发。

 **`add_schedule`**（包装 `SchedulerTrigger`）：与时钟对齐的调度。

- 参数：`prompt`（必填）；`every_minutes`、`daily_at`（HH:MM）、`hourly_at`（0-59）三者必须且只能择一。

### 组工具（图编辑器）

这些工具检查或变更呼叫者所在的[图](../concepts/glossary.md#graph--图)。生态瓶
的每只生物都有，会造成变更的那些用在自己的团队上：自己、它生成的生物，
以及它们再生成的生物。
[特权节点](../concepts/glossary.md#privileged-node--特权节点)则用在整张图上，其他特权
节点除外。完整规则见
[特权节点](../concepts/multi-agent/privileged-node.md#谁可以做什么)。其他机器上的成员
也适用。机器离线时，仍可移除它的成员和频道，也可停止、暂停或强制停止成员，等它回来就会执行；在那之前，启动或继续可以取消。其他变更不会做。

- **`send_channel`**：把消息广播到呼叫者已接线为 send 的频道。特权生物能在组的每一条
  频道上发送，包括只有其他机器上的生物在用的频道。
  参数：`channel`（必填）、`message`（必填）、`reply_to`、`metadata`。
- **`group_send`**：绕过频道，直接送消息给一只生物：呼叫者的创建者、自己的团队
  或特权节点，在其他机器上也可以。那台机器离线时消息会等待（`held_for`）。
  参数：`to`（必填）、`message`（必填）。
- **`group_status`**：成员（状态、由谁生成、下面可以有多少）、频道（监听者、发送者、由谁
  建立、是否关闭）、输出接线、还能生成多少，以及可生成的生物。列出所有机器上
  的成员，以及机器从何时起离线。
  参数：`include_history`、`history_limit`、`include_spawnable`。
- **`group_add_node`**：生成一只生物作为呼叫者的孩子，可附上第一件任务。呼叫者
  下面不能有生物时没有这个工具。配置文件中的 `group_spawn_child` 是同一个工具。
  参数：`config_path`（必填；路径或 `@pkg/creatures/<name>`）、`name`、`task`、
  `channels`、`spawn_limit`、`llm`、`pwd`；主机连接多台机器时还有 `machine`：孩子在
  那台机器上运行，它的文件夹会一起送去。
- **`group_remove_node`**：移除一只生物。它的孩子与频道交给它的创建者，除非
  `subtree` 为 true。会把图切成两半的变更留给特权节点，此时图会
  [自动分裂](../concepts/glossary.md#auto-split--auto-merge--自动分裂--自动合并)。
  参数：`creature_id`（必填）、`subtree`。
- **`group_control_node`**：在不移除的前提下，改变一只生物是否工作。
  `pause` 让它做完这个回合、不再开始新的，`resume` 让它继续；`stop` 取消它的工作，
  `start` 让它回来；`kill` 停止卡住的生物，并标示为已终止。
  参数：`creature_id`（必填）、`action`（必填：`pause`、`resume`、`stop`、
  `start` 或 `kill`）。
- **`group_channel`**：建立、变更或删除频道，加入或离开频道，读取较早的消息。
  参数：`action`（必填：`create`、`update`、`delete`、`wire` 或 `unwire`）、
  `channel`（必填）、`description`、`closed`、`creature_id`、`creature_ids`、
  `direction`（`send`、`listen` 或 `both`）。
- **`group_wire`**：加入或移除一条输出接线。
  参数：`action`（必填：`add` 或 `remove`）、`from`（默认为呼叫者）、`to`、
  `edge_id`（`remove` 用）、`with_content`、`prompt`、`prompt_format`、
  `allow_self_trigger`。

---

## 子代理

随附的子代理设置位于
`src/kohakuterrarium/builtins/subagents/`。在生物设置中的 `subagents:`
底下，以名称引用即可。

内置的 `worker`、`plan`、`research`、`coordinator`、`response` 已删除：旧设置引用它们时，会记一条警告并跳过，严格启动也一样。请更新 kt-biome 或该设置；自定义子代理仍可使用。

`explore`、`critic` 与 `fork` 用 `budget` 插件提醒收尾：每 12 次模型调用、每 40 次工具调用一次，不会被强制停下，且不自动压缩。`explore` 与 `critic` 的上下文与 diff 由父代理提供；较大的工作交给图里的生物。

`fork` 从父代理上下文的独立快照开始，并通过隔离的 provider 沿用同一个模型；`fork()` 无法返回不同实例的 provider 会被拒绝，不会共享。`fork_enabled: false` 会停用上下文 fork 与 `/btw`；启用时，`subagents:` 里名为 `fork` 的项目会取代默认。

其余内置子代理加载 `auto-compact`，turn 限制 `40/60`、工具调用 `75/100`。

| 名称 | 工具 | 用途 |
|---|---|---|
| `explore` | `glob`, `grep`, `read`, `tree` | 范围有限的工作区查询，附上证据。 |
| `critic` | `read`, `glob`, `grep`, `tree` | 范围有限的独立审查；不修改，也不跑测试套件。 |
| `fork` | `read`, `glob`, `grep`, `tree` | 带着父代理上下文快照的小型支线任务，默认启用。不能写入、不能用 shell、不能协调图，也不能再往下委派。 |
| `memory_read` | 在 memory 文件夹上使用 `tree`、`read`、`grep` | 从记忆文件夹（`memory.path`）的文件里找出事实。 |
| `memory_write` | `tree`, `read`, `write` | 把事实写进那些文件。 |
| `summarize` | （无工具） | 为交接或重置浓缩对话。 |

---

## 输入

随附的输入模块位于 `src/kohakuterrarium/builtins/inputs/`。

 **`cli`**：Stdin 提示。选项：`prompt`、`exit_commands`。

 **`cli_nonblocking`**：与 `cli` 相同的接口，但会在按键之间把控制权交回事件回圈（当输入期间有 trigger 触发时很有用）。不读斜杠命令。选项：`prompt`、`exit_commands`、`timeout`（两次查看键盘之间的秒数，默认 `0.1`）。

 **`none`**：不接收输入。供仅使用 trigger 的 agent 使用。

音频/ASR 实现不是内置输入。conversational 示例在 `examples/agent-apps/conversational/custom/` 下提供 opt-in 的 `ASRModule`/Whisper 自定义输入文件；请通过 `type: custom` 加载。

另外两种输入型别会动态解析：

- `tui`：在 TUI 模式下由 Textual app 挂载。
- `custom` / `package`：通过 `module` + `class` 字段加载。

---

## 输出

随附的输出模块位于 `src/kohakuterrarium/builtins/outputs/`。

 **`stdout`**：输出到 stdout。选项：
`prefix`、`suffix`、`stream_suffix`、`flush_on_stream`。

 **`stdout_prefixed`**：加上每行前缀的 `stdout`，适合帮侧输出打标签。

 **`console_tts`**：只在 console 上的 TTS shim，会依可配置的 `char_delay` 一个字一个字地印出合成文本。给 demo 与测试用，没有音频后端。

 **`dummy_tts`**：沉默的 TTS，会触发一般的 TTS 生命周期事件但不产生任何输出。用于测试。

其他路由型别：

- `tui`：渲染到 Textual TUI 的 widget 树。
- `custom` / `package`：通过 `module` + `class` 加载。

没有 plain 的 `tts` 注册 key。真正的 TTS 后端 (Fish、Edge、OpenAI 等) 都以 `custom`/`package` 输出形式出货，继承 `TTSModule`。

---

## 用户命令

Slash 命令位于 `src/kohakuterrarium/builtins/user_commands/`，作用于你正在对话的生物。插件与包会加入更多，
例如 [`/goal`](../guides/goal.md)；[ktui](../guides/ktui.md#命令) 也有自己的命令。

命令以网页界面的语言回答；在终端里则用电脑的语言（`LC_ALL`、`LC_MESSAGES`、`LANG`）：英文、繁体中文、
简体中文、日文、德文或韩文。设置 `LC_ALL=en_US.UTF-8` 就会以英文回答。

| 命令 | 别名 | 用途 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出命令。 |
| `/status` | `/info` | 模型、消息数、工具、作业、压缩状态。 |
| `/model [name]` | `/llm` | 显示当前的模型或切换。可以写 `provider/name[@variations]`。 |
| `/settings` | `/config` | 打开设置：密钥、供应商、模型、MCP 服务器。 |
| `/clear` | | 清除对话。会话的记录仍保留历史。 |
| `/compact` | | 立刻压缩上下文。 |
| `/regen` | `/regenerate`, `/retry` | 重新回答上一轮，成为新的分支。 |
| `/unsent [send\|drop] [编号]` | | 列出未发送的消息，发送或丢弃它们。没有编号就是全部。 |
| `/edit <message_index> <new content>` | | 修改过去的用户消息，并从那里重新运行，成为新的分支。 |
| `/branch [<turn> <branch_id>\|latest]` | `/br` | 列出一轮的分支或选择其中一个。新消息与恢复的会话都从所选的分支继续。 |
| `/fork [event_id] [--name name]` | | 把会话复制成新的 `.kohakutr` 文件，当前这个不变。 |
| `/btw <question>` | | 带着对话的上下文问一个旁支问题。问题与回答都不会进入对话。 |
| `/btw --continue\|--open\|--stop <job_id>` | | 继续一个旁支问题（`--continue <job_id> <question>`）、再次显示，或停止它。 |
| `/memory [name]` | `/scratchpad`, `/pad` | 显示或修改记忆：`set <name> <text>`、`share <name>`、`keep <name>`、`delete <name>`、`clear`。 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 列出或切换插件。 |
| `/module [list\|enable\|disable\|set\|edit\|reset] [name]` | `/modules`, `/mod` | 插件与工具和它们的选项：列出、切换、修改。 |
| `/tool_options [tool] [option=value]` | `/tool-options`, `/tooloptions` | 显示或修改由供应商运行的工具的选项，只对这个会话有效。`--reset` 清除。 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 列出或切换程序式 skill。 |
| `/<skill-name> [args]` | | 运行已启用的程序式 skill（没有同名命令时）。 |
| `/system_prompt` | `/sysprompt`, `/system-prompt` | 显示模型实际收到的 system prompt。 |
| `/triggers` | `/trigger` | 列出活动中的触发器。 |
| `/workspace [path]` | `/pwd`, `/cwd` | 显示或切换工作目录。 |
| `/env [filter]` | `/environment` | 列出环境变量。看起来像凭证的值会隐藏。 |
| `/repair-images` | | 列出历史里丢失的图片，经你确认后替换。 |
| `/jobs` | | 列出这只生物正在运行的作业。 |
| `/channels` | | 列出这只生物所在的频道。 |
| `/drives [list\|show\|create\|pause\|resume\|wake\|cancel\|progress]` | | 列出并修改 [Drive](../guides/programmatic-drive.md)。 |
| `/spawn <recipe>` | | 从配置启动另一只生物。限特权生物。 |
| `/start [name]` | | 启动已停止的生物。 |
| `/stop [name]` | | 停止这只生物，或指定的生物。 |
| `/exit` | `/quit`, `/q` | 离开。 |

---

## 框架命令

LLM 可输出的内嵌命令，可取代工具调用。它们会直接与框架沟通（不经过工具往返）。定义于
`src/kohakuterrarium/commands/`。

框架命令使用与工具调用**同一语法家族**：它们存在于文本形式的 `tool_format`（bracket / XML）；`native` 的生物用的是 `info` 与 `skill` 工具。bracket 形式如下，占位处是裸识别字：

- `[/info]tool_or_subagent[info/]`：按需加载某个工具、子代理或程序性技能的文档。
- `[/read_job]job_id[read_job/]`：读取后台 job 的输出。内文支持 `--lines N` 与 `--offset M`。
- `[/jobs][jobs/]`：列出仍在运行中的 jobs 与其 ID。
- `[/wait]job_id[wait/]`：阻塞当前这一轮，直到后台 job 完成。
- `[/skill]skill_name [args][skill/]`：把程序性技能的内容交给模型，用于明确调用。

命令名称与工具名称共享命名空间；为了避免与读文件工具 `read` 冲突，读取 job 输出的命令命名为 `read_job`。定义于 `src/kohakuterrarium/commands/`。

---

## LLM providers

内置 provider 类型 (backend)：

| Provider | Backend type | Transport | 说明 |
|---|---|---|---|
| `codex` | `codex` | OpenAI Responses API | 通过 `CodexOAuthProvider` 路由。没有 `base_url` 时用 ChatGPT 订阅的 OAuth（`kt login codex`）；有 `base_url` 时用 API key 连到自定义的 OpenAI Responses 端点（不用 OAuth）。附带 `image_gen` 等 provider-native 工具。 |
| `openai` | `openai` | OpenAI `/chat/completions` | API-key 验证 (`OPENAI_API_KEY`)。 |
| `openrouter` | `openai` | 对 OpenRouter 的 OpenAI-compat | API-key 验证 (`OPENROUTER_API_KEY`)；统一的 `reasoning` 参数。 |
| `anthropic` | `anthropic` | Anthropic-compatible Messages API | API-key 验证 (`ANTHROPIC_API_KEY`)。使用官方 `anthropic` SDK。Claude 专属旋钮走 `extra_body` (`thinking.*`、`output_config.*`)。除非停用，会自动加上 prompt 缓存标记。 |
| `gemini` | `openai` | Google 的 OpenAI-compat endpoint | API-key 验证 (`GEMINI_API_KEY`)。 |
| `mimo` | `openai` | 小米 MiMo | `kt login mimo`。 |
| `kimi-code` | `anthropic` | Kimi Code Anthropic-compatible endpoint | API-key 验证 (`KIMI_CODE_API_KEY`)。 |
| `glm-coding` | `anthropic` | GLM Coding Plan Anthropic-compatible endpoint | API-key 验证 (`GLM_CODING_API_KEY`)，使用 Bearer token。 |

标准的 backend type 是 `openai`、`anthropic` 与 `codex`。旧的 `codex-oauth` backend type 值在读取时会默默迁移 (见 [configuration 参考](configuration.md#llm-profile-kohakuterrariumllm_profilesyaml))。

其他供应商若暴露 OpenAI-compatible `/chat/completions` API，请设 `backend_type: openai`；若暴露 Anthropic-compatible `/v1/messages` API，请设 `backend_type: anthropic`。

## LLM presets

随附于 `src/kohakuterrarium/llm/presets/catalog.py`。可作为 `llm:` 或
`--llm` 的值。

命名惯例 (2026-04 重构后)：

- Direct / native-API 变体为主要名称 (`claude-opus-4.7`、`gemini-4-argon`、`mimo-v2-pro`)。
- 走 OpenRouter 的变体用 `-or` 后缀 (`claude-opus-4.7-or`)。
- 不带路由后缀的 OpenAI 模型（如 `gpt-6-sol`）可以走 **Codex OAuth**。OpenAI API 直连用 `-api`，OpenRouter 用 `-or`，也可显式指定 provider。
- 旧名称 (`claude-opus-4.6-direct`、`or-gpt-5.4`、`mimo-v2-pro-direct`…) 作为别名保留，既有 config 继续可用。

### OpenAI via Codex OAuth

- `gpt-6-astra`（`gpt6`）、`gpt-6-sol` 及其他 `gpt-6` 变体
- `gpt-5.6-sol`（`gpt56`）及其他 `gpt-5.6` 变体

### OpenAI Direct API (`-api` 后缀)

- `gpt-5.4-api` (旧别名：`gpt-5.4-direct`)
- `gpt-5.4-mini-api` (`gpt-5.4-mini-direct`)
- `gpt-5.4-nano-api` (`gpt-5.4-nano-direct`)
- `gpt-5.5-api`

### OpenAI via OpenRouter (`-or` 后缀)

- `gpt-5.5-or`（别名包括 `gpt-5.4-or`、`or-gpt-5.4`）
- `gpt-6-luna-or`（别名包括 `gpt-5.4-mini-or`、`gpt-5.4-nano-or` 及其 `or-` 前缀形式）

### Anthropic Claude Direct (无后缀，主要)

走原生 Anthropic-compatible Messages API。Effort 通过 `extra_body.output_config.effort`。

- `claude-fable-5.2` (别名：`claude-fable`、`fable`)
- `claude-fable-5.1`
- `claude-fable-5`
- `claude-opus-5.6` (别名：`claude-opus`、`opus`)
- `claude-opus-5.5`
- `claude-opus-5`
- `claude-opus-4.8` (旧：`claude-opus-4.6`、`claude-opus-4.6-direct`)
- `claude-opus-4.7`
- `claude-sonnet-5.6` (别名：`claude`、`claude-sonnet`、`sonnet`；Anthropic 的隐式默认模型)
- `claude-sonnet-5.5`
- `claude-sonnet-5` (旧：`claude-sonnet-4.6`、`claude-sonnet-4.6-direct`)
- `claude-haiku-5.5` (别名：`claude-haiku`、`haiku`)
- `claude-haiku-4.5` (旧：`claude-haiku-4.5-direct`)

短名称指向该系列最新的版本。生物配置、`--llm` 或 `default_model` 里写 `opus`，会使用当前安装的 KT 版本所对应的模型。运行中选过模型的 session 会保留当时选的那个模型。要固定在某个模型，请写全名：`anthropic/claude-opus-5.5`。

`claude-opus-5.6` 要求 Anthropic 组织或 workspace 启用 30 天数据保留。使用标准保留设置的组织已经符合。使用零数据保留的组织会收到 “your organization or workspace must have data retention enabled” 错误，除非 Anthropic 已将该组织列为符合资格。这种情况请使用 `anthropic/claude-opus-5.5`；它和 `claude-sonnet-5.6` 都没有这项要求。

### Anthropic Claude via OpenRouter (`-or` 后缀)

- `claude-fable-5.2-or`
- `claude-fable-5.1-or`
- `claude-fable-5-or`
- `claude-opus-5.6-or`
- `claude-opus-5.5-or`
- `claude-opus-5-or`
- `claude-opus-4.8-or` (旧：`claude-opus-4.6-or`)
- `claude-opus-4.7-or`
- `claude-sonnet-5.6-or`
- `claude-sonnet-5.5-or`
- `claude-sonnet-5-or` (旧：`claude-sonnet-4.6-or`)
- `claude-haiku-5.5-or`
- `claude-haiku-4.5-or`

### Google Gemini Direct (OpenAI-compat)

- `gemini-4-carbon`（`gemini-pro`；Gemini 的隐式默认模型）
- `gemini-4-argon`（`gemini`）
- `gemini-3.8-flash` (`gemini-flash`)
- `gemini-3.5-flash-lite` (`gemini-lite`)

### Google Gemini via OpenRouter (`-or` 后缀)

- `gemini-4-argon-or`
- `gemini-3.8-flash-or`
- `gemini-3.5-flash-lite-or`
- `nano-banana` (Nano Banana 2.1 图像生成模型，OpenRouter)

### 已弃用的预设

已退役的预设仍可解析，会落到同一 provider 上的后继预设并记录警告：
`gemini-3.1-pro` → `gemini-4-argon`、`gemini-3.5-flash` → `gemini-3.8-flash`、
`gemini-3.1-flash-lite` → `gemini-3.5-flash-lite`（`gemini` 与 `openrouter`，
含 `-direct` / `-or` 名称）。
已删除的预设在原路由上不再解析。同名的用户预设优先。

### Google Gemma (OpenRouter)

- `gemma-4-31b` (别名：`gemma`、`gemma-4`)
- `gemma-4-26b`

### Qwen (OpenRouter)

- `qwen3.5-plus` (`qwen`)
- `qwen3.5-flash`
- `qwen3.5-397b`
- `qwen3.5-27b`
- `qwen3-coder` (`qwen-coder`)
- `qwen3-coder-plus`

### Moonshot Kimi (OpenRouter)

- `kimi-k2.5` (`kimi`)
- `kimi-k2-thinking`

### Moonshot Kimi Code Direct (Anthropic-compatible)

- `kimi-for-coding` (`kimi-code`)

### MiniMax (OpenRouter)

- `minimax-m2.7` (`minimax`)
- `minimax-m2.5`

### 小米 MiMo Direct (无后缀，主要)

- `mimo/mimo-v2.6-pro`（`mimo`）
- `mimo/mimo-v2.6-flash`
- `mimo-v2-pro`（旧别名：`mimo-v2-pro-direct`）
- `mimo-v2-flash` (旧别名：`mimo-v2-flash-direct`)

### 小米 MiMo via OpenRouter (`-or` 后缀)

- `mimo-v2.6-pro-or`（OpenRouter 的隐式默认模型）
- `mimo-v2-pro-or`
- `mimo-v2-flash-or`

### GLM (Z.ai，OpenRouter)

- `glm-5`
- `glm-5-turbo` (别名：`glm`)

### GLM Coding Plan Direct (Anthropic-compatible)

- `glm-5.3`（`glm-code`、`glm-coding`）
- `glm-5.1`
- `glm-5-turbo`
- `glm-4.7`
- `glm-4.5-air`

### xAI Grok（订阅）

以 `grok-subscription` 后端沿用本机 Grok CLI 的订阅登录：

- `grok-subscription/grok-4.7-subscription` → `grok-4.7`
- `grok-subscription/grok-4.7-build-fast-subscription` → `grok-4.7-build-fast`
- `grok-subscription/grok-4.6-subscription` → `grok-4.6`
- `grok-subscription/grok-4.5-subscription` → `grok-4.5`

这些 preset 的上下文上限是 500,000 token，输出上限是 65,536 token。能用哪些模型取决于订阅账户。Fast 使用订阅的 Fast 模型 ID，不会改走 OpenRouter 或 API key 的 provider。它们不会改变既有的默认模型。

### xAI Grok (OpenRouter)

- `grok-4` (`grok`)
- `grok-4.20`
- `grok-4.20-multi`
- `grok-4-fast` (`grok-fast`)
- `grok-4.1-fast`
- `grok-code-fast` (`grok-code`)
- `grok-3`
- `grok-3-mini`

### Mistral (OpenRouter)

- `mistral-large-3` (别名：`mistral`、`mistral-large`)
- `mistral-medium-3.1` (`mistral-medium`)
- `mistral-medium-3`
- `mistral-small-4` (`mistral-small`)
- `mistral-small-3.2`
- `magistral-medium` (`magistral`)
- `magistral-small`
- `codestral`
- `devstral-medium`
- `devstral-small`
- `pixtral-large`
- `ministral-3-14b` (`ministral`)
- `ministral-3-8b`

每个 preset 的 token 窗口 (`max_context` / `max_output`) 各自设定，确切值请见 `src/kohakuterrarium/llm/presets/catalog.py`，或跑 `kt config llm show <name>` 查看。`controller.max_tokens` 会覆盖 `max_output`；要调整 compaction 窗口，请设 `compact.max_tokens`。

内置 preset 合并时也会吃进已安装套件贡献的 `llm_presets`；见 [configuration.md 的套件 manifest 一节](configuration.md#包-manifest-kohakuyaml)。

## Variation groups

Variation group 让一个 preset 可以暴露多个旋钮而不必重复条目。在 `llm:` / `--llm` 里用 `preset@group=option` 简写选择，或通过 `controller.variation_selections`；见 [配置参考的 Variation 选择器一节](configuration.md#variation-selector)。

未列出的 preset 没有 variation group，它们的默认值固定。

### OpenAI：Codex OAuth

| Preset | Group | Options |
|---|---|---|
| `gpt-6-sol` | `reasoning` | `low`、`medium`、`high`、`xhigh`、`max` |
| `gpt-6-sol` | `speed` | `normal`、`fast` (映射到 `service_tier: priority`) |

### OpenAI：Direct API (`-api` 后缀)

Patch `extra_body.reasoning.effort`。

| Preset | Group | Options |
|---|---|---|
| `gpt-5.4-api`、`gpt-5.4-mini-api`、`gpt-5.4-nano-api`、`gpt-5.5-api` | `reasoning` | `none`、`low`、`medium`、`high`、`xhigh` |

### OpenAI：OpenRouter (`-or` 后缀)

通过 OpenRouter 的统一参数 patch `extra_body.reasoning.effort`。

| Preset | Group | Options |
|---|---|---|
| `gpt-5.5-or` | `reasoning` | `minimal`、`low`、`medium`、`high`、`xhigh` |

### Anthropic：Direct

通过 compat 层 patch `extra_body.output_config.effort`。

| Preset | Group | Options |
|---|---|---|
| 除 `claude-haiku-4.5` 外的所有直连 Claude preset | `reasoning` | `low`、`medium`、`high`、`xhigh`、`max` |
| 所有直连 Claude preset | `cache` | `5m`、`1h` |

没有选择档位时，`claude-opus-5.6` 与 `claude-sonnet-5.6` 使用 `medium`，`claude-sonnet-5.5` 使用 `high`。

Haiku 4.5 使用较旧的 extended-thinking (`budget_tokens`)，没有 `reasoning` group。

### Anthropic：OpenRouter (`-or` 后缀)

Patch `extra_body.reasoning.effort`。

| Preset | Group | Options |
|---|---|---|
| `claude-fable-5.2-or`、`claude-fable-5.1-or`、`claude-opus-5.6-or`、`claude-opus-5.5-or`、`claude-opus-5-or`、`claude-sonnet-5.6-or`、`claude-sonnet-5.5-or` | `reasoning` | `low`、`medium`、`high`、`xhigh`、`max` |
| `claude-fable-5-or`、`claude-opus-4.8-or`、`claude-opus-4.7-or`、`claude-sonnet-5-or` | `reasoning` | `minimal`、`low`、`medium`、`high`、`xhigh` |
| `claude-haiku-5.5-or` | `reasoning` | `off`、`low`、`medium`、`high`、`xhigh`、`max` |
| `claude-haiku-4.5-or` | `reasoning` | `off`、`low`、`medium`、`high` |

### Google Gemini：Direct

Patch `extra_body.extra_body.google.thinking_config.thinking_level`：Gemini
OpenAI-compat 端点只在请求体层级的 `extra_body` 对象中读取 `google`。

| Preset | Group | Options |
|---|---|---|
| `gemini-4-argon` (默认 `high`)、`gemini-3.8-flash` (默认 `high`) | `thinking` | `low`、`medium`、`high` |
| `gemini-3.5-flash-lite` (默认 `medium`) | `thinking` | `minimal`、`low`、`medium`、`high` |

### Google Gemini：OpenRouter

| Preset | Group | Options |
|---|---|---|
| `gemini-4-argon-or`、`gemini-3.8-flash-or` | `reasoning` | `low`、`medium`、`high` |
| `gemini-3.5-flash-lite-or` | `reasoning` | `minimal`、`low`、`medium`、`high` |

### Gemma / Qwen / Kimi / MiMo / GLM：OpenRouter

除另有说明外，共享同一套 OpenRouter 统一 reasoning group。

| Preset | Group | Options |
|---|---|---|
| `gemma-4-31b`、`gemma-4-26b` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `qwen3.5-plus`、`qwen3.5-flash`、`qwen3.5-397b`、`qwen3.5-27b`、`qwen3-coder`、`qwen3-coder-plus` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `kimi-k2.5` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `mimo-v2-pro`、`mimo-v2-flash`、`mimo-v2-pro-or`、`mimo-v2-flash-or` | `reasoning` | `minimal`、`low`、`medium`、`high` |
| `glm-5`、`glm-5-turbo` | `reasoning` | `minimal`、`low`、`medium`、`high` |

`kimi-k2-thinking` 总是开着 thinking，没有 variation group。

### Mistral：OpenRouter

| Preset | Group | Options |
|---|---|---|
| `mistral-small-4` | `reasoning` | `none`、`high` |

其他 Mistral preset (`mistral-large-3`、`mistral-medium-*`、`mistral-small-3.2`、`codestral`、`devstral-*`、`pixtral-large`、`ministral-*`) 不是 reasoning 模型。`magistral-medium` 与 `magistral-small` 是 reasoning 总是开着的，没有 variation group。

### Grok / MiniMax：OpenRouter

Grok 4.x (`grok-4`、`grok-4.20`、`grok-4.20-multi`、`grok-4-fast`、`grok-4.1-fast`、`grok-code-fast`) 的 reasoning 是强制、不可配置的。`grok-3` / `grok-3-mini` 是旧的非 reasoning 模型。`minimax-m2.7` / `minimax-m2.5` 也是强制 reasoning。这些都不暴露 variation group。

---

## Prompt 区段

`prompt/aggregator.py` 由带门控的框架区段组合出 system prompt：生物的基础 prompt、`## Available Functions` 与 `## Function Documentation`（文本工具格式或 `full` 文档模式）、`## Tool guidance`、插件贡献、`## Skills`、group 区块（仅限处于图中的生物）以及执行模型。主题不存在的区段不会输出。

插件通过在 `BasePlugin` 子类上覆写 `get_prompt_content(context)` 来增加文本，并通过生物 config 里的 `plugins` 字段注册。hook 请见 [plugin-hooks.md](plugin-hooks.md)。工具通过 `prompt_contribution()` 向汇总的 `## Tool guidance` 区段贡献一行或短段落的指引。

---

## Compose 代数

运算子优先级：`* > | > & > >>`。

| 运算子 | 含义 |
|---|---|
| `a >> b` | Sequence (自动 flatten)。`>> {key: fn}` 会形成 Router。 |
| `a & b` | Product (`asyncio.gather`；广播输入)。 |
| `a \| b` | Fallback (抓到例外就换下一个)。 |
| `a * N` | Retry (多 N 次尝试)。 |

工厂：`Pure`、`Sequence`、`Product`、`Fallback`、`Retry`、`Router`、`Iterator`。包装辅助：`agent(config_path)` 创建持久 Agent，`factory(config)` 创建每次调用临时新建的 Agent。

Runnable 方法：`.map(f)` (后处理输出)、`.contramap(f)` (前处理输入)、`.fails_when(pred)` (在 predicate 为真时 raise)。

---

## MCP 接口

内置的 MCP 元工具。有 MCP 服务器的生物会自动得到 `mcp_list` 与 `mcp_call`，服务器有资源时也会得到两个资源工具；最后两个需列在 `tools:` 中：

- `mcp_list`：有界的 server 概览、单服务器工具摘要、关键词搜索，或查看单个工具的参数与 server instructions。
- `mcp_call`：调用某个 server 上的某个工具。
- `mcp_list_resources`：列出某个 server 的资源与资源模板。
- `mcp_read_resource`：在该 server 已打开的会话上按 URI 读取一个资源。
- `mcp_connect`：连线到 config 里宣告的某个 server。
- `mcp_disconnect`：切断连线。

Server 摘要在 system prompt 里以 `## Available MCP Tools` 章节呈现（默认由 `mcp_tool_listing: compact` 保持有界；设为 `full` 可恢复旧版完整清单）。Transport：`stdio`（子进程）、`streamable_http`（现代 HTTP MCP），以及旧式 `http`/`sse` SSE 端点。

Python 接口：`kohakuterrarium.mcp` 里的 `MCPServerConfig`、`MCPClientManager`。

---

## Extension

包的 `kohaku.yaml` 可以贡献 `creatures`、`terrariums`、`tools`、`plugins`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts`、`framework_hints`、`llm_presets`、`python_dependencies`。`kt extension list` 会做 inventory。Python 模块依 `module:class` 引用解析；config 通过 `@pkg/path` 解析。见 [configuration.md：Package manifest](configuration.md#包-manifest-kohakuyaml)。

---

## 延伸阅读

- 概念：[工具概念](../concepts/modules/tool.md)、[子代理概念](../concepts/modules/sub-agent.md)、[channel 概念](../concepts/modules/channel.md)、[模式概念](../concepts/patterns.md)。
- 指南：[生物指南](../guides/creatures.md)、[自定义模块指南](../guides/custom-modules.md)、[插件指南](../guides/plugins.md)。
- 参考：[配置参考](configuration.md)、[plugin-hooks](plugin-hooks.md)、[Python API 参考](python.md)、[CLI 参考](cli.md)。
