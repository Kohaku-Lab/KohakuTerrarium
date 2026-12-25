---
title: 内置功能参考
summary: 随附的工具、子代理、触发器、输入与输出：参数形式、行为与默认值。
tags:
  - reference
  - builtins
---

# 内置功能参考

KohakuTerrarium 随附的所有内置工具、子代理、输入、输出、用户命令、框架命令、LLM provider 与 LLM preset，都整理在这里。

工具和子代理是什么，见[工具](../concepts/modules/tool.md)和[子代理](../concepts/modules/sub-agent.md)。怎么用，见[做一只生物](../guides/creatures.md)和[自定义模块](../guides/custom-modules.md)。

## 工具

内置工具类别位于
`src/kohakuterrarium/builtins/tools/`。在生物配置中的 `tools:`
下面，使用裸名称即可注册。

### Shell 与脚本

 **`bash`**：执行 shell 命令。所有平台默认使用 `bash`（Windows 上使用 Git Bash）。可通过 `type="..."` 选择其他 shell：`bash`、`zsh`、`sh`、`fish`、`pwsh` 或 `powershell`。会捕获 stdout 与 stderr；超过 32 KB 时给出开头、结尾，以及存有完整输出的文件（用 `max_output` 可改大小）。直接执行。

- 参数：`command`（必填）、`type`（shell，默认 `bash`）、`timeout`（秒）。
- 没给 `timeout` 时，执行超过 60 秒的命令会转到后台继续跑，结果在之后的轮次送达；给了
  `timeout` 则到时结束。子代理、`background_jobs: false`、外部 Agent 与 `kt mcp-serve`
  没有后台可转，这种命令在 60 秒后结束。
- `run_in_background=true` 用来启动服务器或耗时的命令：约三秒后轮次继续，并得到它目前的输出、
  输出文件与任务 id。`python` 也一样。
- 同一次回答里的 `bash`、`write`、`edit`、`multi_edit`、`notebook_edit` 按写下的顺序执行；等待不计入
  `timeout`，期间网页与终端界面会显示在等哪个任务。在后台执行的不会挡住其他调用。

 **`python`**：执行 Python 子进程。在生物的工作文件夹执行。直接执行。

- 参数：`code`（必填）、`timeout`（秒）。没给 `timeout` 时，和 shell 命令一样会转到后台，但不需要排队。

### 文件操作

 **`read`**：读取文本、图片、PDF、声音或视频。会记录每个文件的读取状态。图片会以 `base64` data URL 返回。PDF 支持需要
`pymupdf`。声音和视频会直接给听得懂、看得懂的模型；其他模型收到长度、响度和频谱图，视频则有从中截取的图片（[说明](../guides/giving-files.md)）。直接执行。

- 参数：`path`（str）、`offset`（int，可选）、`limit`（int，可选）：行数、PDF 的页数，或录音与视频的秒数。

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
- 输出：从工作文件夹开始的路径，在它之外则是绝对路径；`grep` 也一样。来自同一个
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
模型使用。见 [浏览器](../guides/browser.md)。

**`browser_navigate`**：打开 URL，或后退、前进、重新加载。返回一行头部信息
（标签页 id 与 URL）以及带 ref 的页面文字；页面超过 8000 个字符时显示打开的对话框、主要内容的开头和控件。PDF 会逐页显示文字。被网络策略拒绝的 URL 会返回
写明原因的错误。

- 参数：`url`（http 或 https）、`action`（默认 `goto`，以及 `back`、`forward`、
  `reload`；后三者忽略 `url`）。

**`browser_snapshot`**：以带元素 ref（`e12`；标签页加载新页面后或 frame 内为 `f1e12` / `f2e12`）的无障碍树
返回当前页面，ref 标在可交互元素、frame、对话框、表格、行、article 和有名称的容器上，frame 的 origin 与页面不同时写在它那一行，隐藏文字被丢弃，密码与密钥值被遮蔽，长度上限为插件的
`snapshot_max_chars`。没有浏览器在运行时会启动它。

- 参数：`ref`（单个子树）、`depth`（0 表示不限）、`query`（匹配的行及其祖先，标题带出它下面的内容）、
  `interactive`（只看控件）、`start`（从第几行开始）、`boxes`（以视口像素表示的元素位置）。

**`browser_act`**：在一个标签页上按顺序执行一批动作，遇到第一个失败即停止。
每个动作返回一行状态，并附上页面变化（新增或改变的行、消失的部分、标为 `(moved)` 的元素、
导航、新开的标签页及其文字、对话框、下载、被拦截的请求）；加载了新页面、或变化会隐藏的比显示的多时，改为显示整个页面。导向被拦截页面的动作会报告为失败并结束这批动作；卡住的动作（默认超过 60 秒）也会结束这批动作。动作数量不限，一批最多执行 10 分钟。
`click`、`hover`、`drag`、`scroll`、`upload` 也接受视口坐标（`x` / `y`、`to_x` / `to_y`）；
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
元素，返回其 JSON 结果（在 10000 字符处截断；`path` 把完整结果写入文件）。脚本以页面的权限运行：它能看到页面持有的一切，包括
已输入的密钥，还能修改页面，并经由浏览器的代理发出请求。想在没有它的情况下使用插件，就关掉这个工具（`/module disable browser_eval`）。

- 参数：`expression`、`ref`、`path`。


### Provider-native 媒体

**`image_gen`**：用[你选的模型](../guides/models-and-keys.md#画图的模型)生成或修改图片：ChatGPT、Grok、OpenAI、Gemini、OpenRouter，或你加在任何供应商下面的模型。用 ChatGPT 或 Grok 订阅的生物本来就有它，不要的话写 `disable_provider_tools: [image_gen]`；其他生物把它列在 `tools:` 下面。它是一般的工具：结果带有图片，生成的文件存进这份聊天记录的 artifacts 目录。`grok_image_gen` 是它以前给 Grok 用的名字，意思是用 Grok 模型的 `image_gen`。

- 参数：`prompt`；`title`，也是文件的名称；`pearl`，要修改的图片，结果是它的下一个版本；`transparent_background`；`aspect_ratio`、`resolution`、`quality`、`n`；参考用的图片：`referenced_image_paths`（本机文件或图片的 id）与 `num_last_images_to_include`（对话中最近的图片）；工具选项设了 `gif: true` 时另有 `gif`（`frame_count`、`frame_duration_ms`）。
- 选项：`model`（`provider/model`）、`last_pictures`（0 到 16；-1 是由生物决定）、`gif`。
- 模型做不到的长宽比、分辨率或参考图张数，会在开始画之前就拒绝。ChatGPT 自己决定尺寸和质量。
- 有自己的 `base_url` / `api_key` 的 Codex 后端（私有或企业部署）会在 `{base_url}/images/generations` 与 `/images/edits` 收到带有该密钥的请求；它必须提供这些 Codex Images 端点。

### Canvas

**`canvas`**：制作、修改和读取珍珠：聊天旁边 canvas 上的网页（可运行的 HTML）、Markdown 文档、代码和图片，版本保存在会话里。`show_app` 和 `canvas_image` 是它的旧名，在配置和调用中仍然有效。连接 Web UI 时由 `ui.apps` 插件提供；写进 `tools:` 则在所有客户端都有。改动时若已有更新的版本（例如用户改过），互不相碰的修改会合在一起；有冲突时不改动任何内容，而是返回那个版本。

- 参数：`action`（make、edit、read）；`kind`、`title`、`content` 或 `path`；`pearl`、`version`、`edits`；网页另有 `data`、`surface`、`wait_for`、`timeout_s`。

### 互动与记忆

**`ask`**：问用户：一个问题、一个选择，或把做好的东西交给用户点头。用户按按钮或用自己的话回答。有 `wait` 时答案就是结果；没有时调用返回一个 id，答案以消息送来。`ask_user` 是它的旧名，在配置和调用中仍然有效；配置里的 `show_card` 会被略过。见[提案](../guides/proposals.md)。

- 参数：`title`、`text`、`show`、`options`、`wait`、`yes`、`then`、`ran`、`undo`、`until`、`id`、`close`、`folder`。

 **`memory`**：生物的记忆：有名字的笔记，旧消息被摘要之后一字不差地回来。除非配置写 `memory: false`，每只生物都有。`scratchpad` 是它的旧名；列出 `scratchpad` 的配置会得到旧的工具（`action` 为 `get` | `set` | `delete` | `list`，加上 `key`、`value`），用的是同一份笔记。

- 参数：`action`（`write` | `edit` | `read` | `delete`）、`name`、`content`、`old`（`edit` 用：要被替换的文本）、`where`（`session` | `team` | `kept`）。
- 保留（`kept`）的笔记在以后的会话也有；是哪些由配置的 `memory.folder` 决定。团队（`team`）的笔记由这个图的所有生物共用，有一个以上的生物时才提供。不写 `where` 时依次找会话、团队、保留的笔记，新的笔记属于会话。
- 已知格式的密钥在保存笔记时会被遮住。

 **`search_history`**：搜索本会话之前说过、做过的事。每个命中都附带前后的事件；工具事件各占一行。`search_memory` 是它的旧名，在配置和调用中仍然有效。

- 参数：`query` 或 `anchor`；过滤条件 `types`、`tool`、`rounds`、`agent`；
  `before` / `after`（默认 1，使用 anchor 时为 3）、`full`、`offset`、
  `scope`（`selected` 或 `raw`）、
  `mode`（`auto`、`fts`、`semantic` 或 `hybrid`）、`k`（默认 5）。

### 通信

 **`send_message`**：向某个频道发送消息。会先解析生物本地频道，再解析环境中的共享频道。直接执行。

- 参数：`channel`（必填）、`message`（必填）、`reply_to`。

### 内省

 **`info`**：按需加载任一工具或子代理的文件。会委派到
`src/kohakuterrarium/builtin_skills/` 下面的 skill manifest，以及各 Agent 的覆盖配置。直接执行。

- 参数：`name`（必填，工具或子代理名称）。

 **`skill`**：浏览、搜索或加载过程序 skill。省略 `name` 时浏览，传入 `query` 时按名称与描述搜索模型可发现的 skill（不加载正文）；传入 `name` 与可选 `arguments` 时调用。直接执行。

- 参数：`name`、`arguments`、`query`、`offset`（默认 0）、`limit`（默认 10，最大 50）。

 **`stop_task`**：依 id 取消正在执行的后台任务。任务结束后才回答，之后不会再有它的消息。移除触发器用 `delete_trigger`。直接执行。

- 参数：`job_id`（必填，由启动它的调用返回）。

### 可安装的 trigger（以 `type: trigger` 形式暴露为工具）

每个通用触发器类别都会通过
`modules/trigger/callable.py:CallableTriggerTool` 包装成各自的工具。生物可以在 `tools:`
下面列出触发器的 `setup_tool_name`，并指定
`type: trigger` 来选择启用。这三个工具都会立即返回已安装的 trigger ID；触发器本身则在后台执行。
计时器和排程每次触发时，生物会收到 `[Trigger <id> fired]` 这一行和下面的 prompt；用这个 id 调用 `delete_trigger` 就会结束。

 **`add_timer`**（包装 `TimerTrigger`）：安装周期性计时器。

- 参数：`interval`（秒，必填）、`prompt`（必填）、`immediate`（bool，默认 false）。

 **`watch_channel`**（包装 `ChannelTrigger`）：监听具名频道。

- 参数：`channel_name`（必填）、`prompt`（可选，支持 `{content}`）、`filter_sender`（可选）。
- Agent 自己的名称会自动设置为 `ignore_sender`，以避免自我触发。

 **`add_schedule`**（包装 `SchedulerTrigger`）：与时钟对齐的调度。

- 参数：`prompt`（必填）；`every_minutes`、`daily_at`（HH:MM）、`hourly_at`（0-59）三者必须且只能择一；`days` 可选（`mon` 到 `sun`、`1` 到 `31`、`last`；当月没有的日期算作最后一天）。电脑睡过去的时间，醒来后会补一次。

### 组工具（图编辑器）

这些工具检查或变更调用者所在的[图](../concepts/glossary.md#graph--图)。生态瓶
的每只生物都有，会造成变更的那些用在自己的团队上：自己、它派生的生物，
以及它们再派生的生物。
[特权节点](../concepts/glossary.md#privileged-node--特权节点)则用在整张图上，其他特权
节点除外。完整规则见
[特权节点](../concepts/multi-agent/privileged-node.md#谁可以做什么)。其他机器上的成员
也适用。机器离线时，仍可移除它的成员和频道，也可停止、暂停或强制停止成员，等它回来就会执行；在那之前，启动或继续可以取消。其他变更不会做。

- **`send_channel`**：把消息广播到调用者已接线为 send 的频道。特权生物能在组的每一条
  频道上发送，包括只有其他机器上的生物在用的频道。
  参数：`channel`（必填）、`message`（必填）、`reply_to`、`decision`、`metadata`。
- **`group_send`**：绕过频道，直接送消息给一只生物：调用者的创建者、自己的团队
  或特权节点，在其他机器上也可以。那台机器离线时消息会等待（`held_for`）。
  参数：`to`（必填）、`message`（必填）。
- **`group_status`**：成员（状态、由谁生成、下面可以有多少）、频道（监听者、发送者、由谁
  建立、是否关闭）、输出接线、还能生成多少，以及可派生的生物。列出所有机器上
  的成员，以及机器从何时起离线。
  参数：`include_history`、`history_limit`、`include_spawnable`。
- **`group_add_node`**：生成一只生物作为调用者的孩子，可附上第一件任务。调用者
  下面不能有生物时没有这个工具。配置文件中的 `group_spawn_child` 是同一个工具。
  参数：`config_path`（必填；路径或 `@pkg/creatures/<name>`）、`name`、`task`、
  `channels`、`spawn_limit`、`llm`、`pwd`；主机连接多台机器时还有 `machine`：孩子在
  那台机器上运行，它的文件夹会一起送去。用 `bud_of` 代替 `config_path` 时，孩子是从那只生物
  [分化](../guides/become-two.md)出来的，知道它知道的一切；`pwd` 填那只生物的文件夹，两只就在同一个文件夹工作。
- **`group_remove_node`**：移除一只生物。它的孩子与频道交给它的创建者，除非
  `subtree` 为 true。会把图切成两半的变更留给特权节点，此时图会
  [自动分裂](../concepts/glossary.md#auto-split--auto-merge--自动分裂--自动合并)。
  参数：`creature_id`（必填）、`subtree`。
- **`group_control_node`**：在不移除的前提下，改变一只生物是否工作。
  `pause` 让它做完这一轮、不再开始新的，`resume` 让它继续；`stop` 取消它的工作，
  `start` 让它回来；`kill` 停止卡住的生物，并标示为已终止。
  参数：`creature_id`（必填）、`action`（必填：`pause`、`resume`、`stop`、
  `start` 或 `kill`）。
- **`group_channel`**：建立、变更或删除频道，加入或离开频道，读取较早的消息。
  参数：`action`（必填：`create`、`update`、`delete`、`wire` 或 `unwire`）、
  `channel`（必填）、`description`、`closed`、`creature_id`、`creature_ids`、
  `direction`（`send`、`listen` 或 `both`）。
- **`group_wire`**：加入或移除一条输出接线。
  参数：`action`（必填：`add` 或 `remove`）、`from`（默认为调用者）、`to`、
  `edge_id`（`remove` 用）、`with_content`、`prompt`、`prompt_format`、
  `allow_self_trigger`。

---

## 子代理

随附的子代理设置位于
`src/kohakuterrarium/builtins/subagents/`。在生物设置中的 `subagents:`
底下，以名称引用即可。

内置的 `worker`、`plan`、`research`、`coordinator`、`response` 已删除：旧设置引用它们时，会记一条警告并跳过，严格启动也一样。请更新 kt-biome 或该设置；自定义子代理仍可使用。

`explore`、`critic` 与 `fork` 用 `budget` 插件提醒收尾：每 12 次模型调用、每 40 次工具调用一次，不会被强制停下，且不自动压缩。`explore` 与 `critic` 的上下文与 diff 由父代理提供；较大的工作交给图里的生物。

`fork` 从父代理上下文的独立快照开始，并通过隔离的供应商沿用同一个模型；`fork()` 无法返回不同实例的供应商会被拒绝，不会共享。`fork_enabled: false` 会停用上下文 fork 与 `/btw`；启用时，`subagents:` 里名为 `fork` 的项目会取代默认。

其余内置子代理加载 `auto-compact`，turn 限制 `40/60`、工具调用 `75/100`。

| 名称 | 工具 | 用途 |
|---|---|---|
| `explore` | `glob`, `grep`, `read`, `tree` | 范围有限的工作区查询，附上证据。 |
| `critic` | `read`, `glob`, `grep`, `tree` | 范围有限的独立审查；不修改，也不跑测试包。 |
| `fork` | `read`, `glob`, `grep`, `tree` | 带着父代理上下文快照的小型支线任务，默认启用。不能写入、不能用 shell、不能协调图，也不能再往下委派。 |
| `memory_read` | 在 memory 文件夹上使用 `tree`、`read`、`grep` | 从记忆文件夹（`memory.path`）的文件里找出事实。 |
| `memory_write` | `tree`, `read`, `write` | 把事实写进那些文件。 |
| `summarize` | （无工具） | 为交接或重置浓缩对话。 |

---

## 输入

随附的输入模块位于 `src/kohakuterrarium/builtins/inputs/`。

 **`cli`**：Stdin 提示。选项：`prompt`、`exit_commands`。

 **`cli_nonblocking`**：与 `cli` 相同的接口，但会在按键之间把控制权交回事件循环（当输入期间有触发器触发时很有用）。不读斜杠命令。选项：`prompt`、`exit_commands`、`timeout`（两次查看键盘之间的秒数，默认 `0.1`）。

 **`none`**：不接收输入。供仅使用触发器的 Agent 使用。

音频/ASR 实现不是内置输入。conversational 示例在 `examples/agent-apps/conversational/custom/` 下提供 opt-in 的 `ASRModule`/Whisper 自定义输入文件；请通过 `type: custom` 加载。

另外两种输入类型会动态解析：

- `tui`：在 TUI 模式下由 Textual app 挂载。
- `custom` / `package`：通过 `module` + `class` 字段加载。

---

## 输出

随附的输出模块位于 `src/kohakuterrarium/builtins/outputs/`。

 **`stdout`**：输出到 stdout。选项：
`prefix`、`suffix`、`stream_suffix`、`flush_on_stream`。

 **`stdout_prefixed`**：加上每行前缀的 `stdout`，适合帮侧输出打标签。

 **`console_tts`**：只在 console 上的 TTS shim，会依可配置的 `char_delay` 一个字一个字地打印出合成文本。给 demo 与测试用，没有音频后端。

 **`dummy_tts`**：沉默的 TTS，会触发一般的 TTS 生命周期事件但不产生任何输出。用于测试。

其他路由类型：

- `tui`：渲染到 Textual TUI 的 widget 树。
- `custom` / `package`：通过 `module` + `class` 加载。

没有叫做 `tts` 的内置输出。真正发出声音的（Fish、Edge、OpenAI 等）要自己写或用包里的，继承 `TTSModule`。

---

## 用户命令

Slash 命令位于 `src/kohakuterrarium/builtins/user_commands/`，作用于你正在对话的生物。插件与包会加入更多，
例如 [`/goal`](../guides/goal.md)；[ktui](../guides/ktui.md#命令) 也有自己的命令。

命令以网页界面的语言回答；在终端里则用电脑的语言：英文、繁体中文、简体中文、日文、德文或韩文。
先看 `LC_ALL`、`LC_MESSAGES`、`LANG`，再看 Windows 或 macOS 的显示语言；显示语言不在这六种之内时，
看地区设置的语言，都没有就用英文。设置 `LC_ALL=en_US.UTF-8` 就会以英文回答。

| 命令 | 别名 | 用途 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出命令。 |
| `/status` | `/info` | 模型、消息数、工具、任务、压缩状态。 |
| `/model [name]` | `/llm` | 显示当前的模型或切换。可以写 `provider/name[@variations]`。 |
| `/model pictures [name \| default]` | | 显示或更换画图的模型；`last 0-16`、`last creature`、`last default` 决定最近的图片一起发几张。 |
| `/settings` | `/config` | 打开设置：密钥、供应商、模型、MCP 服务器。 |
| `/clear` | | 清除对话。会话的记录仍保留历史。 |
| `/compact` | | 立刻压缩上下文。 |
| `/regen` | `/regenerate`, `/retry` | 重新回答上一轮，成为新的分支。 |
| `/unsent [send\|drop] [编号]` | | 列出未发送的消息，发送或丢弃它们。没有编号就是全部。 |
| `/edit <message_index> <new content>` | | 修改过去的用户消息，并从那里重新运行，成为新的分支。 |
| `/branch [<turn> <branch_id>\|latest]` | `/br` | 列出一轮的分支或选择其中一个。新消息与恢复的会话都从所选的分支继续。 |
| `/fork [event_id] [--name name]` | | 把会话复制成新的 `.kohakutr` 文件，当前这个不变。 |
| `/btw <question>` | | 带着对话的上下文问一个旁支问题。问题与回答都不会进入对话。 |
| `/btw --continue <question>`、`/btw --more\|--open\|--stop` | | 接着问最新的旁支问题、被费用上限停下后放宽上限并接着回答（`--more`）、再次显示，或停止它。后面接编号（`--open <id>`）就是指较早的一段；只打 `/btw` 会列出它们。 |
| `/memory [name]` | `/scratchpad`, `/pad` | 显示或修改记忆：`set <name> <text>`、`share <name>`、`keep <name>`、`here <name>`（保留或团队的笔记改为只留在这个会话）、`delete <name>`、`before <name>`（以前写的内容）、`back <name> [number]`（重新存入以前的内容或已删除的笔记）、`clear`、`from <project>`（文件夹改名前的笔记）。 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 列出或切换插件。 |
| `/module [list\|enable\|disable\|set\|edit\|reset] [name]` | `/modules`, `/mod` | 插件与工具和它们的选项：列出、切换、修改。 |
| `/tool_options [tool] [option=value]` | `/tool-options`, `/tooloptions` | 显示或修改由供应商运行的工具的选项，只对这个会话有效。`--reset` 清除。 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 列出或切换程序式 skill。 |
| `/<skill-name> [args]` | | 运行已启用的程序式 skill（没有同名命令时）。 |
| `/system_prompt` | `/sysprompt`, `/system-prompt` | 显示模型实际收到的系统提示词。 |
| `/triggers` | `/trigger` | 列出会唤醒生物的东西，其中的时间有编号。 |
| `/triggers every 30m\|hourly 15\|daily 09:00 [on mon,thu] <内容>` | | 到这些时间就告诉生物这句话（[定时提醒](../guides/creatures.md#定时提醒)）。 |
| `/triggers remove <编号\|名称>` | | 移除其中一个时间。 |
| `/workspace [path]` | `/pwd`, `/cwd` | 显示或切换工作文件夹。 |
| `/env [filter]` | `/environment` | 列出环境变量。看起来像凭据的值会隐藏。 |
| `/repair-images` | | 列出历史里丢失的图片，经你确认后替换。 |
| `/jobs` | | 列出这只生物正在运行的任务。 |
| `/channels` | | 列出这只生物所在的频道。 |
| `/drives [list\|show\|create\|pause\|resume\|wake\|cancel\|progress]` | | 列出并修改 [从 Python 使用驱力](../guides/programmatic-drive.md)。 |
| `/spawn <recipe>` | | 从配置启动另一只生物。限特权生物。 |
| `/bud [--same] [--name 名字] [text]` | | 让这只生物[分化成两只](../guides/become-two.md)。`text` 是对新的那只说的话；加上 `--same` 就在同一个文件夹工作。 |
| `/give-back [name]` | `/give_back` | 分化出来的生物写下原来那只该知道的事，然后离开。 |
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

内置供应商类型 (backend)：

| 供应商 | 类型 | 连到哪里 | 说明 |
|---|---|---|---|
| `codex` | `codex` | OpenAI Responses API | 通过 `CodexOAuthProvider` 路由。没有 `base_url` 时用 ChatGPT 订阅的 OAuth（`kt login codex`）；有 `base_url` 时用 API key 连到自定义的 OpenAI Responses 端点（不用 OAuth）。附带 `image_gen` 等 provider-native 工具。 |
| `openai` | `openai` | OpenAI `/chat/completions` | API-key 验证 (`OPENAI_API_KEY`)。 |
| `openrouter` | `openai` | 对 OpenRouter 的 OpenAI-compat | API-key 验证 (`OPENROUTER_API_KEY`)；统一的 `reasoning` 参数。 |
| `anthropic` | `anthropic` | Anthropic-compatible Messages API | API-key 验证 (`ANTHROPIC_API_KEY`)。使用官方 `anthropic` SDK。Claude 专属旋钮走 `extra_body` (`thinking.*`、`output_config.*`)。除非停用，会自动加上提示词缓存标记。 |
| `gemini` | `openai` | Google 兼容 OpenAI 的地址 | 用 API 密钥（`GEMINI_API_KEY`）。 |
| `mimo` | `openai` | 小米 MiMo | `kt login mimo`。 |
| `kimi-code` | `anthropic` | Kimi Code 兼容 Anthropic 的地址 | 用 API 密钥（`KIMI_CODE_API_KEY`）。 |
| `glm-coding` | `anthropic` | GLM Coding Plan 兼容 Anthropic 的地址 | 用 API 密钥（`GLM_CODING_API_KEY`），以 Bearer 发出。 |

类型有 `openai`、`anthropic` 和 `codex`。以前写的 `codex-oauth` 也读得懂（见[配置文件参考](configuration.md#llm-profile-kohakuterrariumllm_profilesyaml)）。

其他供应商兼容 OpenAI 的 `/chat/completions` 时，写 `backend_type: openai`；兼容 Anthropic 的 `/v1/messages` 时，写 `backend_type: anthropic`。

## LLM presets

位于 `src/kohakuterrarium/llm/presets/`，那里的 README 写明每个数值出自哪个官方页面。在 `llm:` 或
`--llm` 里写成 `provider/name`。没有选择模型时，KT 用该供应商的第一个；`kt model list --all` 列出全部。

有预设的，是 KT 推荐的模型，或 KT 替它多设了什么（思考强度、缓存、速度）。供应商的其他模型来自它自己的列表：
在设置 → **模型**、ktui，或用 `kt config llm add` 添加。

### ChatGPT 登录（`codex`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `gpt-6.2-sol` (`sol`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.3-astra` (`astra`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.1-terra` (`terra`) | 1M | `low`, `medium`, `high`, **`xhigh`**, `max` | `speed` |
| `gpt-6-luna` (`luna`) | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | `speed` |

免费的 ChatGPT 账号在设置时会用 `gpt-6-luna`，也就是这种账号有的模型。

### OpenRouter（`openrouter`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `deepseek-v4.1-flash-1214` (`deepseek`) | 1.05M | `off`, `low`, **`high`**, `max` | - |
| `gemini-helium` | 1.05M | `minimal`, `low`, **`medium`**, `high`, `xhigh` | - |
| `claude-sonnet-5.6` | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6.2-sol` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `claude-opus-5.6` | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `claude-fable-5.2` | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | - |
| `claude-haiku-5.5` | 1M | `off`, `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6.3-astra` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6.1-terra` | 1.05M | `off`, `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gpt-6-luna` | 1.05M | `off`, `low`, **`medium`**, `high`, `xhigh`, `max` | - |
| `gemini-4-neon` | 1.05M | `low`, **`medium`**, `high`, `xhigh` | - |
| `gemini-4-carbon` | 1.05M | `low`, **`medium`**, `high` | - |
| `gemini-4-hydrogen` | 1.05M | `low`, **`medium`**, `high`, `xhigh` | - |
| `gemini-3.8-flash` | 1.05M | `low`, `medium`, **`high`** | - |
| `gemini-3.5-flash-lite` | 1.05M | `minimal`, `low`, `medium`, **`high`** | - |
| `glm-5.4` (`glm`) | 1.05M | `low`, `high`, **`max`** | - |
| `glm-5.3-flash` | 1.05M | `low`, `high`, **`max`** | - |
| `kimi-k3.1-pro` (`kimi`, `kimi-coder`) | 1.05M | `off`, `low`, `high`, **`max`** | - |
| `minimax-m4` (`minimax`) | 1.05M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `minimax-m3.1-flash` | 1.05M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `qwen4-max` (`qwen`, `qwen-max`, `qwen-coder`) | 1M | `off`, `low`, **`high`**, `xhigh` | - |
| `qwen3.8-flash` (`qwen-flash`) | 1M | `off`, `low`, `medium`, **`high`** | - |
| `grok-4.7` (`grok`, `grok-fast`, `grok-code`) | 500k | `low`, `medium`, **`high`**, `xhigh` | - |
| `mimo-v2.6-pro` | 1.05M | `off`, **`on`** | - |
| `mimo-v2.6-flash` | 1.05M | `off`, **`on`** | - |
| `mistral-5-flash` (`mistral`, `devstral`, `magistral`) | 1.05M | `low`, **`high`**, `max` | - |
| `mistral-5-nano` (`mistral-small`, `ministral`) | 1.05M | `low`, **`high`**, `max` | - |
| `muse-ember-1.1` (`muse`) | 1.05M | `minimal`, `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `nano-banana-3` | 131k | - | - |

### Anthropic（`anthropic`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `claude-sonnet-5.6` (`claude`, `claude-sonnet`, `sonnet`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |
| `claude-opus-5.6` (`claude-opus`, `opus`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |
| `claude-fable-5.2` (`claude-fable`, `fable`) | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | `cache` |
| `claude-haiku-5.5` (`claude-haiku`, `haiku`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |

`claude-opus-5.6` 要求 Anthropic 组织或工作区的数据保留期为 30 天，标准保留的组织已经符合。零数据保留的组织会收到
“your organization or workspace must have data retention enabled”，除非 Anthropic 特别开放。这时请用
`anthropic/claude-opus-5.5`；它和 `claude-sonnet-5.6` 没有这个要求。

### OpenAI API（`openai`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `gpt-6.2-sol` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |
| `gpt-6.3-astra` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.1-terra` | 1.05M | `none`, `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |
| `gpt-6-luna` | 1.05M | `none`, `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |

### Google Gemini（`gemini`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `gemini-helium` (`gemini`, `helium`) | 1.05M | `minimal`, `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-4-neon` (`neon`) | 1.05M | `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-4-carbon` (`gemini-pro`, `gemini-carbon`, `carbon`, `argon`) | 1.05M | `low`, **`medium`**, `high` | - |
| `gemini-4-hydrogen` | 1.05M | `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-3.5-flash-lite` (`gemini-lite`) | 1.05M | `minimal`, `low`, **`medium`**, `high` | - |
| `gemini-3.8-flash` (`gemini-flash`) | 1.05M | `low`, `medium`, **`high`** | - |

### 小米 MiMo（`mimo`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `mimo-v2.6-pro` (`mimo`) | 1.05M | `off`, **`on`** | - |
| `mimo-v2.6-flash` | 1.05M | `off`, **`on`** | - |

### Kimi Code（`kimi-code`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `kimi-for-coding` (`kimi-code`) | 262k | `low`, `high`, `max` | - |
| `k3.2-flash` | 262k | `low`, **`high`**, `max` | - |
| `k3.1-pro` | 262k | `low`, **`high`**, `max` | - |

`kimi-for-coding` 每种套餐都有，其他的需要更高的套餐。窗口是 1M；套餐允许时，`context=1m` 用满它。

### GLM Coding Plan（`glm-coding`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `glm-5.4` (`glm-code`, `glm-coding`) | 262k | - | - |
| `glm-5.3-flash` | 262k | - | - |

窗口是 1M；预设使用 262k，`context=1m` 用满它。

### Grok 订阅（`grok-subscription`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `grok-4.7-subscription` | 500k | - | - |
| `grok-4.7-build-fast-subscription` | 500k | - | - |

### DeepSeek（`deepseek`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `deepseek-flash` | 1M | `low`, **`high`**, `max` | - |
| `deepseek-v4-pro` | 1M | `low`, **`high`**, `max` | - |

### Qwen（`qwen`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `qwen4-max` | 1M | `low`, **`high`**, `xhigh` | - |
| `qwen3.8-flash` | 1M | - | - |

### MiniMax（`minimax`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他 group |
|---|---|---|---|
| `minimax-m4` | 1M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `minimax-m3.1-flash` | 1M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |

### 较早的模型和名称

- **较早的模型**：供应商还在提供的，预设会保留，写了它的配置就运行那个模型。列表把它们放在“更多”后面，旁边写着较新的。
- **已经停用的模型**：它的名称会运行同一供应商的后继模型，并在日志里写一行。后继模型没有的选项会略去。
- **带路线的名称**（`claude-opus-5.6-or`、`gpt-5.5-api`、`gemini-3.8-flash-direct`、`or-gpt-5.4`）指
  `openrouter`、`openai` 或厂商自己 API 的预设。
- **短名**（`opus`、`sol`、`gemini`）跟着一个系列最新的模型走：生物配置、`--llm` 或 `default_model` 写
  `opus`，就运行已安装的 KT 所对应的模型。运行中选定模型的会话会保留那个模型。要固定用一个模型，写全名：
  `anthropic/claude-opus-5.5`。

同名的用户预设始终优先。

每个预设各有自己的 Token 窗口（`max_context` / `max_output`），`kt model show <name>` 会显示。
`controller.max_tokens` 会覆盖 `max_output`；要调整压缩窗口，请设置 `compact.max_tokens`。

已安装的包所提供的 `llm_presets` 也会并入内置预设；见
[configuration.md 的 Package manifest](configuration.md#包-manifest-kohakuyaml)。

## Variation groups

variation group 让一个预设提供多个可调的选项，不必复制整个条目。在 `llm:` / `--llm` 里用 `preset@group=option`，
或用 `controller.variation_selections` 选择；见
[configuration reference 的 Variation selector](configuration.md#variation-selector)。
上面的表列出每个预设的思考强度；`kt model show <name>` 显示全部 group。

| Group | 选项 | 改变什么 |
|---|---|---|
| `reasoning`，Gemini 和 MiMo 是 `thinking` | 该模型有的强度；可以关闭思考的有 `none` / `off` | 模型思考多少。模型没有的已知强度，取比它低的最近一个，再没有就取最低的。 |
| `speed` | `normal`、`fast`，部分模型有 `ultrafast` | OpenAI 的服务层级（`fast` 即 `service_tier: priority`） |
| `mode` | `standard`、`pro` | 部分 GPT 模型的 `reasoning.mode` |
| `cache` | `5m`、`1h` | Claude 把请求开头保留多久 |

强度写在哪里：`reasoning_effort`（ChatGPT 登录）、`extra_body.reasoning.effort`（OpenAI、OpenRouter）、
`extra_body.output_config.effort`（Anthropic、Kimi Code）、`extra_body.reasoning_effort`（DeepSeek、Qwen、MiniMax）、
`extra_body.extra_body.google.thinking_config.thinking_level`（Gemini；它的 OpenAI 兼容端点只读请求体里
`extra_body` 对象中的 `google`）。

---

## Prompt 区段

`prompt/aggregator.py` 由带门控的框架区段组合出系统提示词：生物的基础提示词、`## Available Functions` 与 `## Function Documentation`（文本工具格式或 `full` 文档模式）、`## Tool guidance`、插件贡献、`## Skills`、group 区块（仅限处于图中的生物）以及执行模型。主题不存在的区段不会输出。

插件通过在 `BasePlugin` 子类上覆盖 `get_prompt_content(context)` 来增加文本，并通过生物 config 里的 `plugins` 字段注册。hook 请见 [插件 hook](plugin-hooks.md)。工具通过 `prompt_contribution()` 向汇总的 `## Tool guidance` 区段贡献一行或短段落的指引。

---

## Compose 代数

运算子优先级：`* > | > & > >>`。

| 运算子 | 含义 |
|---|---|
| `a >> b` | Sequence (自动 flatten)。`>> {key: fn}` 会形成 Router。 |
| `a & b` | Product (`asyncio.gather`；广播输入)。 |
| `a \| b` | Fallback (抓到例外就换下一个)。 |
| `a * N` | Retry (多 N 次尝试)。 |

可以直接创建的有 `Pure`、`Sequence`、`Product`、`Fallback`、`Retry`、`Router`、`Iterator`。`agent(config_path)` 给你一只一直在的 Agent，`factory(config)` 则每次调用都用一只新的。

Runnable 方法：`.map(f)` (后处理输出)、`.contramap(f)` (前处理输入)、`.fails_when(pred)` (在 predicate 为真时 raise)。

---

## MCP 接口

内置的 MCP 元工具。有 MCP 服务器的生物会自动得到 `mcp_list` 与 `mcp_call`，服务器有资源时也会得到两个资源工具；最后两个需列在 `tools:` 中：

- `mcp_list`：有界的 server 概览、单服务器工具摘要、关键词搜索，或查看单个工具的参数与 server instructions。
- `mcp_call`：调用某个 server 上的某个工具。
- `mcp_list_resources`：列出某个 server 的资源与资源模板。
- `mcp_read_resource`：在该 server 已打开的会话上按 URI 读取一个资源。
- `mcp_connect`：连到设置里写好的服务器。
- `mcp_disconnect`：切断连接。

Server 摘要在系统提示词里以 `## Available MCP Tools` 章节呈现（默认由 `mcp_tool_listing: compact` 保持有界；设为 `full` 可恢复旧版完整清单）。Transport：`stdio`（子进程）、`streamable_http`（现代 HTTP MCP），以及旧式 `http`/`sse` SSE 端点。

Python 接口：`kohakuterrarium.mcp` 里的 `MCPServerConfig`、`MCPClientManager`。

---

## Extension

包的 `kohaku.yaml` 可以贡献 `creatures`、`terrariums`、`tools`、`plugins`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts`、`framework_hints`、`llm_presets`、`python_dependencies`。`kt extension list` 会做 inventory。Python 模块依 `module:class` 引用解析；config 通过 `@pkg/path` 解析。见 [配置文件参考：Package manifest](configuration.md#包-manifest-kohakuyaml)。

---

## 延伸阅读

- 概念：[工具概念](../concepts/modules/tool.md)、[子代理概念](../concepts/modules/sub-agent.md)、[频道概念](../concepts/modules/channel.md)、[模式概念](../concepts/patterns.md)。
- 指南：[做一只生物](../guides/creatures.md)、[自定义模块](../guides/custom-modules.md)、[插件](../guides/plugins.md)。
- 参考：[配置文件](configuration.md)、[插件 hook](plugin-hooks.md)、[Python API](python.md)、[命令行](cli.md)。
