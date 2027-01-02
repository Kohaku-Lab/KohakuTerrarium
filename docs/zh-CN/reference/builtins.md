---
title: 内置功能
summary: 自带的工具、子代理、触发器、输入和输出：参数、行为和默认值。
tags:
  - reference
  - builtins
---

# 内置功能

不装任何东西就能给生物的一切：工具、子代理、输入、输出、斜杠命令、模型服务和预设，连同它们的参数。各种扩展包带来的东西用 `kt extension list` 列出。

| 做什么的工具 | 名称 |
|---|---|
| 文件和命令 | `bash`、`python`、`read`、`write`、`edit`、`multi_edit`、`glob`、`grep`、`tree`、`notebook_read`、`notebook_edit` |
| 网络 | `web_search`、`web_fetch`、六个 `browser_*` |
| 自己的屏幕 | `computer_look`、`computer_do` |
| 图片、视频、网页 | `image_gen`、`video_gen`、`canvas`、`adjust_view` |
| 找你 | `ask` |
| 记东西 | `memory`、`search_history`、`info`、`skill` |
| 定时和长期任务 | `add_timer`、`add_schedule`、`add_happening`、`watch_channel`、`delete_trigger`、`wake_later`、`stop_task`、`drive_*` |
| 别的生物 | `send_channel`、`send_message`、`group_*` |
| 别的程序的工具 | `mcp_*` |
| 整个 KT（给 Gems） | `kt_*` |

工具和子代理分别是什么样的东西，见[工具](../concepts/modules/tool.md)和[子代理](../concepts/modules/sub-agent.md)。想照着任务来做，见[做一只生物](../guides/creatures.md)和[自定义模块](../guides/custom-modules.md)。

## 工具

内置工具类在 `src/kohakuterrarium/builtins/tools/`。在生物配置的 `tools:` 下直接写名字就能注册。

### Shell 与脚本

**`bash`**：运行一条 shell 命令。所有平台默认都用 `bash`（Windows 上是 Git Bash）。传 `type="..."` 可以换成别的 shell：`bash`、`zsh`、`sh`、`fish`、`pwsh` 或 `powershell`。捕获 stdout 和 stderr；超过 32 KB（约 8,000 个 Token）时，只给开头、结尾和存着全部内容的文件（用 `max_output` 可以改这个大小）。直接执行。

- 参数：`command`（必填）、`type`（用哪个 shell，默认 `bash`）、`timeout`（秒）。
- 没给 `timeout` 时，运行超过 60 秒的命令会转到后台继续跑，结果在之后某一轮送到；给了 `timeout`，到点就直接结束它。子代理里、设了 `background_jobs: false` 时、生物由外部 Agent 运行时，以及在 `kt mcp-serve` 里，没有转后台这回事：这种命令 60 秒后结束。
- 启动服务器或耗时很长的命令，用 `run_in_background=true`：大约三秒后这一轮继续往下走，同时拿到它目前打印的内容、输出文件和任务 id。`python` 也一样。
- 同一个回答里的 `bash`、`write`、`edit`、`multi_edit`、`notebook_edit`、`browser_*` 调用按书写顺序运行；排队等待的时间不算在 `timeout` 里，等待期间网页和终端界面会显示它在等哪个任务。在后台运行的任务不会挡住其他调用。

**`python`**：在生物的工作目录里运行一个 Python 子进程。直接执行。

- 参数：`code`（必填）、`timeout`（秒）。没给 `timeout` 时，跑得久的代码和 shell 命令一样转到后台，但它不参与上面的排队。

### 文件操作

**`read`**：读文本、图片、PDF、声音或视频。会记下每个文件有没有读过。图片以 `base64` data URL 返回。读 PDF 需要 `pymupdf`。声音和视频会直接交给听得了、看得了的模型；其他模型拿到时长、响度和频谱图，视频还有从里面截出的画面（[详见](../guides/giving-files.md#声音与视频)）。直接执行。

- 参数：`path`（str）、`offset`（int，可选）、`limit`（int，可选）：单位是行、PDF 的页，或录音的秒。

**`write`**：新建或覆盖文件，父目录不存在会自动创建。文件没读过就不让覆盖。直接执行。

- 参数：`path`（必填）、`content`（必填）。

**`edit`**：自动识别是 unified diff（`@@`）还是查找替换。拒绝二进制文件。直接执行。

- 参数：`path`（必填）、`old`、`new`、`replace_all`（默认 false），或者改用 `diff`（一段 unified diff）。

**`multi_edit`**：按顺序对一个文件做一组修改，以文件为单位保证原子性。`strict`（默认）要求全部成功才写入，否则什么都不写；`strict=false` 写入第一个失败之前的修改；`best_effort` 跳过失败的那几条。直接执行。

- 参数：`path`（必填）、`edits`（必填，`{old, new, replace_all}` 的列表）、`strict`（默认 true）、`best_effort`（需要 `strict=false`）。

**`glob`**：按修改时间排序的 glob。遵守 `.gitignore`，够数就提前停。直接执行。

- 参数：`pattern`（必填）、`path`、`limit`（默认 100）、`gitignore`（默认 true）、`timeout`（默认 60 秒）。
- 每个目录只搜一次：链接指向的目录如果本来就在搜索范围内，就在它原本的位置搜，否则就顺着链接搜。起点在 `/proc`、`/sys` 上层的搜索会跳过这两个目录。超过 `timeout` 时，输出里会列出还没搜完的目录。`grep` 也一样。
- 输出：工作目录里的文件给相对路径，目录之外的给绝对路径；`grep` 的打印方式相同。很长的列表如果都在同一个很深的目录下，目录只写一次（`.../ = src/deep/`），每条路径以 `.../` 开头。

**`grep`**：在多个文件里做正则搜索。支持 `ignore_case`，跳过二进制文件。直接执行。

- 参数：`pattern`（必填）、`path`、`glob`（搜哪些文件）、`limit`（默认 50）、`ignore_case`、`gitignore`（默认 true）、`timeout`（默认 60 秒）。

**`tree`**：列目录，Markdown 文件附上 YAML frontmatter 里的摘要。直接执行。

- 参数：`path`、`depth`（默认 3）、`limit`（默认 100）、`hidden`、`gitignore`（默认 true）。

**`notebook_read`**：读 Jupyter notebook（`.ipynb`），可以给紧凑的 Markdown 摘要、指定的 cell，或原始 JSON。直接执行。

- 参数：`path`（必填）、`cell_id`、`offset`、`limit`、`include_outputs`（`none`、`summary` 或 `all`）、`include_metadata`、`max_source_chars`、`max_output_chars`。

**`notebook_edit`**：改 Jupyter notebook：替换、插入、删除或追加 cell，notebook 的 metadata 原样保留。直接执行。

- 参数：`path`（必填）、`cell_id`、`new_source`、`cell_type`、`edit_mode`（`replace`、`insert` 或 `delete`）、`insert_location`、`clear_outputs`、`edits`（一次做多处修改）、`strict`、`best_effort`。

### Web

**`web_fetch`**：抓取一个 URL，转成 Markdown。默认的 `backend: auto` 依次尝试：直接请求页面 → 空白浏览器（页面不用浏览器时文字太少，而且机器上有浏览器）→ Jina → 页面里的全部内容（连菜单一起）。想直连 DeepSeek Fetch API，选 `backend: deepseek`。`fallback: auto` 表示只在临时故障后改走提取链。内容最多 100000 个字符。链接保留完整网址，`links: true` 再列出正文以外的链接，比如菜单里的。PDF 和 `read` 读到的一样，一次 20 页。

- 参数：`url`、`max_length`（1–100000）、`offset`（从第几个字符开始，PDF 则是第几页）、`links`。

**`web_search`**：默认用 DuckDuckGo；也可以选 `codex`、`deepseek_api`（直连 Search）和 `deepseek`（旧的 Responses 接口，只支持 Pro）。DeepSeek 密钥用 `kt config key set deepseek` 配置。`fallback: duckduckgo` 只在临时故障后允许回退。搜索结果保留来源 URL，但它们不是模型核实过的引用。搜索用什么后端，和生物当前用什么模型无关。

- 参数：`query`（必填）、`max_results`（旧的别名 `limit`）、`need_content` 和 `ori_question`（这两个只给 `deepseek_api`）。
- 直连 Search 的查询长度为 1–128 个字符，结果数为 1–50。可选的运行时设置 `localization` 填一个 IP 地址。

### Browser

这组工具由 [`browser` 插件](builtin-plugins.md#browser)提供，不写在 `tools:` 下面：启用插件就加上全部六个，停用就一起移除。每只生物（连同它的子代理）共用一个 Chromium，来自页面的文字放在标了“不可信”的 `page_content` 元素里返回。除 `browser_tabs` 外，每个工具都有可选参数 `tab`（默认是当前标签页）。有些模型每个参数都非填不可，所以所有可选参数也接受空值（`""`、`0`、`false`、`[]`），等于没给。见[浏览器指南](../guides/browser.md)。

**`browser_navigate`**：打开一个 URL，或后退、前进、刷新。返回一行头部信息（标签页 id 和 URL）和带 ref 的页面文字；页面超过 8000 个字符时，只给打开着的对话框、主体部分的开头和页面上的控件。PDF 按页显示文字。网络策略拒绝的 URL 会返回一个写明原因的错误。

- 参数：`url`（http 或 https）、`action`（默认 `goto`，还有 `back`、`forward`、`reload`；后三个忽略 `url`）。

**`browser_snapshot`**：把当前页面做成无障碍树，可交互元素、frame、对话框、表格、行、article 和有名称的容器带元素 ref（`e12`；标签页加载了新页面后，或在 frame 里面，是 `f1e12` / `f2e12`）。frame 的 origin 和页面不同时写在它那一行；隐藏文字去掉，密码和密钥值打码，长度上限是插件的 `snapshot_max_chars`。浏览器没在运行时会启动它。

- 参数：`ref`（只看某个子树）、`depth`（0 = 不限）、`query`（匹配的行连同上级节点；匹配到标题时带上它下面的部分）、`interactive`（只看控件）、`start`（从第几行开始）、`boxes`（给出元素在视口里的像素位置）。

**`browser_act`**：在一个标签页上按顺序做一批动作，遇到第一个失败就停。每个动作返回一行状态，外加页面的变化：新增或改动的行、消失的内容、标了 `(moved)` 的元素、页面跳转、新开的标签页和里面的文字、对话框、下载、被拦截的请求。如果加载了新页面，或只给变化反而看不清，就给整个页面。动作把页面带到了被拦截的地址，算失败并结束这一批；卡住的动作（默认超过 60 秒）同样如此。一批里动作数量不限，最长运行 10 分钟。`click`、`hover`、`drag`、`scroll` 和 `upload` 也接受视口坐标（`x` / `y`、`to_x` / `to_y`）；`ref` 非空时以 `ref` 为准。

- 参数：`actions`（动作对象的列表：`open`、`click`、`type`、`select`、`check`、`press`、`hover`、`scroll`、`drag`、`upload`、`wait`、`repeat`、`dialog`）、`files`（文件路径，`upload` 动作按下标引用）。

**`browser_screenshot`**：把视口、某个元素或整个页面按 CSS 像素截图（PNG；超过约 500 KB 时用 JPEG，还太大就缩小；整页和单个元素最高到 8000 px）。原生工具调用时模型能看到图片；文本工具格式只传回那行文字。浏览器没在运行时会启动它。

- 参数：`ref`（优先于 `full_page`）、`full_page`、`path`（同时把图片写到这个文件；沙箱按写文件来检查）。

**`browser_tabs`**：列出、打开、切换、关闭标签页，或者关掉浏览器（下次调用时开一个新的）。`list` 从不启动浏览器；带 `url` 的 `new` 会打开那个页面，和 `browser_navigate` 一样。最多 20 个标签页，超过后 `new` 会被拒绝。

- 参数：`action`（默认 `list`，还有 `new`、`select`、`close`、`close_browser`）、`tab`（`select` / `close` 用）、`url`（`new` 用）。

**`browser_eval`**：在页面里执行一段 JavaScript 表达式或函数，可以传入一个元素，返回 JSON 结果（超过 10000 个字符会截断；给了 `path` 就把完整结果写进文件）。脚本拥有页面的权限：页面里有什么它都看得到，包括已经输入的密钥；它能改页面，也能通过浏览器的代理发请求。想用插件但不要这个工具，把它单独关掉（`/module disable browser_eval`）。

- 参数：`expression`、`ref`、`path`。

### 屏幕、鼠标和键盘

由 [`computer` 插件](builtin-plugins.md#computer)提供：在 **设置 → 电脑和浏览器** 里打开了某个位置之后，每只生物都有。见[电脑操作](../guides/computer-use.md)。

**`computer_look`**：屏幕或其中一部分的画面、打开着的窗口，需要时还有上面的文字。直接执行。

- 参数：`region`（`[x, y, width, height]`）、`window`、`text`（同时读出文字）、`place`（用它的哪一台电脑）。

**`computer_do`**：依次做一串步骤，返回发生了什么，屏幕静下来后附一张新画面。直接执行。

- 参数：`steps`（必填，列表，比如 `{"do": "click", "x": 400, "y": 300}`）、`on_new_window`（默认 `stop`，或 `go`）、`place`。
- 步骤：`click`（点一个位置或某段文字）、`move`、`down`、`up`、`drag`、`scroll`、`key`、`type`、`menu`、`open`、`wait`、`check`、`picture`、`repeat`、`run`（跑一段脚本）、`listen`（把正在播放的声音录下来）。每种步骤的字段见 `info("computer_do")`。

### Provider-native 媒体

**`image_gen`**：用[用户选的画图模型](../guides/models-and-keys.md#画图用的模型)生成或修改图片，可以是 ChatGPT、Grok、OpenAI、Gemini、OpenRouter，或任何供应商下添加的模型。用 ChatGPT 或 Grok 订阅的生物自带这个工具，想去掉就写 `disable_provider_tools: [image_gen]`；其他生物要在 `tools:` 下列出它。它是个普通工具：结果里带着图片，生成的文件由对话记录存进对话的 artifacts 目录。`grok_image_gen` 是它在 Grok 上的旧名，等于用 Grok 模型的 `image_gen`。

- 参数：`prompt`；`title`，同时用作文件名；`pearl`，要修改的那张图，结果是它的下一个版本；`transparent_background`；`aspect_ratio`、`resolution`、`quality`、`n`；作为素材的图片用 `referenced_image_paths`（本地文件或图片 id）和 `num_last_images_to_include`（对话里最近的几张）；工具选项设了 `gif: true` 时还有 `gif`（`frame_count`、`frame_duration_ms`）。
- 工具选项：`model`（`provider/model`）、`last_pictures`（0 到 16；-1：由生物决定）、`gif`。
- 模型没有的长宽比、分辨率或张数，会在开画之前就拒绝。ChatGPT 的尺寸和质量由它自己决定。
- Codex 后端配了自己的 `base_url` / `api_key`（私有或企业部署）时，请求带着这个密钥发到 `{base_url}/images/generations` 和 `/images/edits`；它必须提供这两个 Codex Images 端点。

**`video_gen`**：从文字或一张图片生成视频。用 Grok 订阅的生物自带，想去掉就写 `disable_provider_tools: [video_gen]`。

- 参数：`prompt`（必填）、`title`、`input_image`（网址、文件、之前生成的图片，或 `latest`）、`duration`（1 到 15 秒）、`aspect_ratio`、`resolution`（`480p`、`720p` 或 `1080p`）、`model`。
- 生成要几分钟。生成到一半时 KT 停了，这一个就没有了。

### Canvas

**`canvas`**：制作、修改和读取珍珠：聊天旁边画布上的网页（能运行的 HTML）、Markdown 文档、代码和图片，版本保存在对话里。`show_app` 和 `canvas_image` 是它的旧名，在配置和调用里仍然能用。网页界面连着时由 `ui.apps` 插件提供；写在 `tools:` 下则所有客户端都有。如果已经有了更新的版本，改在别处文字上的修改会应用到新版本上；有冲突时什么都不改，把那个版本返回给你。见[聊天小组件](../guides/chat-widgets.md#画布canvas)。

- 参数：`action`（make、edit、read）；`kind`、`title`、`content` 或 `path`；`pearl`、`version`、`edits`；网页还有 `data`、`surface`、`wait_for`、`timeout_s`。

**`adjust_view`**：在用户正在用的窗口里打开他想看的东西：标签页、聊天旁边的关系图、只看错误。参数：`change`、`to`、`window`。属于插件 [`ui.view`](builtin-plugins.md#uiview)。

- 参数：`view`、`action`、`args`、`revision`；不给 `view` 就列出全部。

### 互动与记忆

**`ask`**：问用户：一个问题、一个选择，或把做完的东西交给用户点头。用户按按钮，或用自己的话回答。带 `wait` 时，回答就是工具结果；否则调用先返回一个 id，回答以后作为消息送来。`ask_user` 是它的旧名，在配置和调用里仍然能用；配置里写的 `show_card` 会被忽略。见[提案](../guides/proposals.md)。

- 参数：`title`、`text`、`show`、`options`、`wait`、`yes`、`then`、`ran`、`undo`、`until`、`id`、`close`、`folder`。

**`memory`**：生物的记忆：带名字的笔记；旧消息被摘要时，笔记不会跟着改写。摘要之后，原文会自己回来，合计大约 2,000 个 token 为止；放不下的只附开头，或只列名字和第一行。除非配置写了 `memory: false`，每只生物都有。`scratchpad` 是它的旧名；配置里列了 `scratchpad` 的，拿到的是旧版工具（`action` 为 `get` | `set` | `delete` | `list`，加 `key`、`value`），读写的是同一批笔记。

- 参数：`action`（`write` | `edit` | `read` | `delete`）、`name`、`content`、`old`（`edit` 用：要替换掉的原文）、`where`（`session` | `team` | `kept`）。
- 长期（`kept`）笔记在以后的对话里还在；哪些对话能看到，由配置里的 `memory.folder` 决定。团队（`team`）笔记由这个团队的所有生物共用；生物不止一只时才有这个选项。不写 `where` 时，依次在当前对话、团队、长期笔记里找；新笔记归当前对话。
- 保存笔记时，已知格式的密钥会打码。

**`search_history`**：搜这个对话以前说过、做过的内容。每条命中附带前后的事件，工具事件每个占一行。`search_memory` 是它的旧名，在配置和调用里仍然能用。

- 参数：`query` 或 `anchor`；过滤条件 `types`、`tool`、`rounds`、`agent`；`before` / `after`（默认 1，用 anchor 时默认 3）、`full`、`offset`、`scope`（`selected` 或 `raw`）、`mode`（`auto`、`fts`、`semantic` 或 `hybrid`）、`k`（默认 5）。

### 通信

**`send_message`**：往频道发一条消息。先在生物本地的频道里找，再找环境的共享频道。直接执行。

- 参数：`channel`（必填）、`message`（必填）、`reply_to`。

### 内省

**`info`**：需要时加载任意工具或子代理的文档。内容来自 `src/kohakuterrarium/builtin_skills/` 下的 skill manifest，以及各 Agent 自己的覆盖。直接执行。

- 参数：`name`（必填，工具名或子代理名）。

**`skill`**：浏览、搜索或加载过程式技能（procedural skill）。不给 `name` 就是浏览；给 `query` 则按名称和描述搜索模型能发现的技能，不加载正文；给 `name` 和可选的 `arguments` 就是调用它。直接执行。

- 参数：`name`、`arguments`、`query`、`offset`（默认 0）、`limit`（默认 10，最大 50）。

**`stop_task`**：按 id 取消一个正在运行的后台任务。等任务真正结束后才返回，之后这个任务不会再有任何消息。删除触发器用 `delete_trigger`。直接执行。

- 参数：`job_id`（必填，启动它的那次调用返回的）。

<a id="可安装的-trigger以-type-trigger-形式暴露为工具"></a>

**`delete_trigger`**：删掉这只生物的某个定时器、日程或别的触发器。直接执行。

- 参数：`trigger_id`（必填，来自装它的那次调用，或它发来的消息）。

**`wake_later`**：过一段时间叫醒自己一次，带一句留给自己的话。[`/persistent`](../guides/goal.md#persistent) 开着时才有。直接执行。

参数是 `seconds` 和 `note`，两个都必填。

### 可以装上的触发器（用 `type: trigger` 变成工具）

每个通用触发器类都由 `modules/trigger/callable.py:CallableTriggerTool` 包装成一个单独的工具。生物要用哪个，就在 `tools:` 下写上触发器的 `setup_tool_name`，并加 `type: trigger`。这三个工具都立即返回装好的触发器 id，触发器本身在后台运行。定时器或日程每触发一次，生物收到 `[Trigger <id> fired]` 这一行，下面是它的提示词；用这个 id 调 `delete_trigger` 就能结束它。

**`add_timer`**（包装 `TimerTrigger`）：装一个周期定时器。

- 参数：`interval`（秒，必填）、`prompt`（必填）、`immediate`（bool，默认 false）。

**`watch_channel`**（包装 `ChannelTrigger`）：收听指定频道。

- 参数：`channel_name`（必填）、`prompt`（可选，支持 `{content}`）、`filter_sender`（可选）。
- Agent 自己的名字会自动设成 `ignore_sender`，免得自己触发自己。

**`add_schedule`**（包装 `SchedulerTrigger`）：按时钟时间触发的日程。

- 参数：`prompt`（必填）；`every_minutes`、`daily_at`（HH:MM）、`hourly_at`（0-59）三选一且只能选一个；可选 `days`（`mon` 到 `sun`、`1` 到 `31`、`last`；当月没有的日期算当月最后一天）。电脑睡眠时错过的时间，唤醒后补触发一次。

**`add_happening`**（包装 `HappeningTrigger`）：用户的设备上发生的事，比如手机开始充电。

- 参数：`what`（`charging`、`unplugged`、`tag`、`arrived`、`left`）和 `prompt`（必填）；可选 `which`（标签或地点的名字）、`between`（两个时间）和 `days`。

<a id="组工具图编辑器"></a>

### 团队工具

这些工具查看或修改调用者所在的[团队（graph）](../concepts/glossary.md#graph--团队)。生态瓶里的每只生物都有；其中会做改动的，普通生物只能用在自己的小团队上：它自己、它创建的帮手，以及这些帮手再创建的。[特权生物](../concepts/glossary.md#privileged-node--特权生物)可以用在整个团队上，但动不了其他特权生物。完整规则见[特权生物](../concepts/multi-agent/privileged-node.md#谁可以做什么)。它们也够得到其他机器上的成员。某台机器离线时，仍然可以对它上面的成员做移除、停止、暂停、强制结束，也可以删它的频道，等它回来时照做；在那之前，启动或继续某个成员就能撤回。那台机器上的其他东西一概不改。

- **`send_channel`**：往调用者接了发言的频道广播一条消息。特权生物能在团队里的每个频道发言，包括只有其他机器上的生物在用的频道。参数：`channel`（必填）、`message`（必填）、`reply_to`、`decision`、`metadata`。
- **`group_send`**：绕过频道，直接给某只生物发消息：调用者的创建者、自己小团队里的成员，或某个特权生物，在别的机器上也行。那台机器离线时（`held_for`），或团队正在恢复时（`team_comes_back`），消息先等着。参数：`to`（必填）、`message`（必填）。
- **`group_status`**：列出成员（状态、由谁创建、下面还能有多少只）、频道（收听者、发言者、谁建的、是否关闭）、输出转发连接、还剩多少帮手名额，以及可以创建哪些生物。各台机器上的成员都列出来，离线的机器还写明从什么时候开始离线。带上 `models`（`all`，或名称里的几个字）时，还会列出 `group_add_node` 的 `llm` 可以填的模型和各自的选项，每台连着的机器分开列，只列供应商在那里已有密钥或已登录的。参数：`include_history`、`history_limit`、`include_spawnable`、`models`。
- **`group_add_node`**：创建一个帮手，可以顺带给它第一个任务。调用者下面不许再有生物时，没有这个工具。配置里写 `group_spawn_child` 指的是同一个工具。参数：`config_path`（必填；路径或 `@pkg/creatures/<name>`）、`name`、`task`、`channels`、`spawn_limit`、`llm`、`pwd`；主机连着多台机器时还有 `machine`：帮手在那台机器上运行，它的目录一起传过去。`llm` 填的模型在那里用不了时，什么都不会启动，回答里会给出最接近的几个。用 `bud_of` 代替 `config_path`，帮手就是那只生物的[芽体](../guides/become-two.md)，知道它知道的一切；把那只生物的目录传给 `pwd`，两只就在同一个目录里干活。
- **`group_remove_node`**：移除一只生物。它的帮手和频道交给创建它的生物，除非 `subtree` 为 true。会把团队切成两半的改动只有特权生物能做，切开后团队[自动拆分](../concepts/glossary.md#auto-split--auto-merge--自动拆分--自动合并)。参数：`creature_id`（必填）、`subtree`。
- **`group_control_node`**：不移除生物，只改它干不干活。`pause` 让它做完当前这一轮，后面的先压着；`resume` 放行；`stop` 取消它的工作，`start` 让它回来；`kill` 结束一只卡住的生物，并标为已强制结束。参数：`creature_id`（必填）、`action`（必填：`pause`、`resume`、`stop`、`start` 或 `kill`）。
- **`group_channel`**：新建、修改、删除频道，加入或退出频道，读频道里更早的消息。参数：`action`（必填：`create`、`update`、`delete`、`wire` 或 `unwire`）、`channel`（必填）、`description`、`closed`、`creature_id`、`creature_ids`、`direction`（`send`、`listen` 或 `both`）。
- **`group_wire`**：添加或移除一条输出转发。参数：`action`（必填：`add` 或 `remove`）、`from`（默认是调用者）、`to`、`edge_id`（`remove` 用）、`with_content`、`prompt`、`prompt_format`、`allow_self_trigger`。

### Drive

[Drive](../guides/goal.md) 是生物跨很多轮一直做下去的一个目标。生态瓶里的每只生物都有这些工具，用于它自己和团队的 Drive，除非 Drive 被关掉。

- **`drive_create`**：新建一个。参数：`title`（必填）、`kind`、`spec`、`priority`、`idempotency_key`。
- **`drive_status`**：列出全部，或看某一个。参数：`drive_id`。
- **`drive_update`**：改标题、spec 或优先级。参数：`drive_id`、`expected_revision`（两个都必填）、`title`、`spec`、`priority`、`idempotency_key`。
- **`drive_report`**：带着证据记下进展。参数：`drive_id`、`summary`（两个都必填）、`evidence`、`idempotency_key`。
- **`drive_transition`**：改状态：达成、等待，或重新运行。参数：`drive_id`、`status`（两个都必填）、`reason`、`evidence`、`expected_revision`。
- **`group_drive`**：管理整个团队的所有 Drive，特权生物用。参数：`action`（必填：`create`、`list`、`assign`、`unassign`、`transfer_owner`、`wake`、`retire` 或 `replay`）、`drive_id`、`assignee`、`new_owner`、`title`、`kind`、`spec`、`priority`、`expected_revision`、`delivery_id`、`idempotency_key`。

### 整个 KT

[Gems](../guides/gems.md) 有这些工具，外面来[管理 KT](../guides/symbionts.md#整个-kt) 的 Agent 也有：

- **`kt_look`**：KT 里正在发生什么、它怎么运作、是怎么设置的。
- **`kt_start`**：带着任务启动一只生物或一个团队的对话，或接着做一个保存过的。
- **`kt_send`**：给任意对话里的生物或频道发消息，或发给用户。
- **`kt_change`**：停止、重做、移动或修改某个对话和它的团队。
- **`kt_set`**：改设置、装包或卸扩展包、添加 MCP 服务器。
- **`kt_point`**：在用户的页面上框出某个控件，或在那里开始一节教程。
- **`kt_work`**：维护用户看得到的清单，决定自己下次什么时候醒。

---

## 子代理

自带的子代理配置在 `src/kohakuterrarium/builtins/subagents/`。在生物配置的 `subagents:` 下写名字就能引用。

两个任务型帮手 `explore` 和 `critic` 只用查看类工具，并用 `budget` 插件提醒收尾：每 12 次模型调用、每 40 次工具调用提醒一次，但不会强行停掉它们。两个都没开自动压缩。默认开启的 `fork` 用同样的提醒和工具，但它从父代理上下文的一份独立快照出发，通过隔离的供应商实例沿用同一个模型。供应商的 `fork()` 给不出另一个独立实例时，直接拒绝，不会拿原实例共用。`fork_enabled: false` 会关掉上下文分叉和 `/btw`；开启状态下，`subagents:` 里显式写一个名为 `fork` 的条目会替换默认的那个。给 `explore` 和 `critic` 的上下文和 diff 仍由父代理提供；分量大的工作交给团队里的生物。服务类预设照旧启用 `auto-compact`，额度还是 `40/60` 轮、`75/100` 次工具调用。

原来内置的 `worker`、`plan`、`research`、`coordinator`、`response` 已经移除：旧配置里引用它们时会记一条警告并跳过，严格启动模式下也一样。请更新 kt-biome 或你的配置；自定义子代理照常支持。

| 名称 | 工具 | 用途 |
|---|---|---|
| `explore` | `glob`, `grep`, `read`, `tree` | 回答范围明确的工作区问题，并给出证据。 |
| `critic` | `read`, `glob`, `grep`, `tree` | 范围明确的独立审查，不动手修，也不跑测试套件。 |
| `fork` | `read`, `glob`, `grep`, `tree` | 带着父代理上下文快照做一件范围明确的支线任务；默认开启。不能写文件、不能用 shell、不能协调团队，也不能再往下委派。 |
| `memory_read` | 在记忆目录上用 `tree`、`read`、`grep` | 从记忆目录（`memory.path`）的文件里查事实。 |
| `memory_write` | `tree`, `read`, `write` | 把事实写进这些文件。 |
| `summarize` | （无工具） | 为交接或重置压缩聊天记录。 |

---

## 输入

自带的输入模块在 `src/kohakuterrarium/builtins/inputs/`。

**`cli`**：从 stdin 读输入的提示符。选项：`prompt`、`exit_commands`。

**`cli_nonblocking`**：用法和 `cli` 一样，但两次按键之间把控制权交还给事件循环（打字期间有触发器触发时很有用）。不解析斜杠命令。选项：`prompt`、`exit_commands`、`timeout`（两次查看键盘之间隔多少秒，默认 `0.1`）。

**`none`**：没有输入。给只靠触发器的 Agent 用。

语音 / ASR 实现不在内置之列。conversational 示例在 `examples/agent-apps/conversational/custom/` 下附带可选的 `ASRModule` / Whisper 自定义输入文件，用 `type: custom` 加载。

还有两种输入类型是动态解析的：

- `tui`：TUI 模式下由 Textual 应用挂载。
- `custom` / `package`：通过 `module` + `class` 字段加载。

---

## 输出

自带的输出模块在 `src/kohakuterrarium/builtins/outputs/`。

**`stdout`**：打印到 stdout。选项：`prefix`、`suffix`、`stream_suffix`、`flush_on_stream`。

**`stdout_prefixed`**：每行带前缀的 `stdout`，适合给旁路输出打标记。

**`console_tts`**：只在控制台里模拟 TTS：按可配置的 `char_delay` 一个字符一个字符地打印要合成的文字。给演示和测试用，没有音频后端。

**`dummy_tts`**：静音 TTS，照常触发 TTS 的生命周期事件，但没有任何输出。测试里用得上。

其他按类型路由的输出：

- `tui`：渲染到 Textual TUI 的 widget 树里。
- `custom` / `package`：通过 `module` + `class` 加载。

注册表里没有单叫 `tts` 的键。真正出声的 TTS 后端（Fish、Edge、OpenAI 等）以自定义或扩展包里的输出形式提供，继承 `TTSModule`。

---

## 用户命令

斜杠命令，实现在 `src/kohakuterrarium/builtins/user_commands/`，作用于你正在对话的那只生物。插件和扩展包还会添加别的命令，比如 [`/goal`](../guides/goal.md)；[ktui](../guides/ktui.md#命令) 也有几个自己的命令。

命令用网页界面的语言回答；在终端里用电脑的语言：英语、繁体中文、简体中文、日语、德语或韩语。先看 `LC_ALL`、`LC_MESSAGES` 或 `LANG`，再看 Windows 或 macOS 的显示语言；如果它不在这六种里，就看地区设置的语言；都不行就用英语。设 `LC_ALL=en_US.UTF-8` 得到英语回答。

| 命令 | 别名 | 用途 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出命令。 |
| `/status` | `/info` | 模型、消息数、工具、任务、压缩状态。 |
| `/model [name]` | `/llm` | 查看当前模型，或切换模型。可以写 `provider/name[@variations]`。 |
| `/model pictures [name \| default]` | | 查看或切换画图用的模型；`last 0-16`、`last creature` 或 `last default` 设置把最近几张图一起带上。 |
| `/model key [name \| default]` | | 列出这个模型的供应商有哪些密钥，或选这段对话优先使用的那个；`default` 按设置中的顺序。 |
| `/settings` | `/config` | 打开设置：密钥、供应商、模型、MCP 服务器。 |
| `/clear` | | 清空上下文。历史仍留在对话记录里。 |
| `/compact` | | 马上压缩上下文。 |
| `/regen` | `/regenerate`, `/retry` | 把上一轮重新回答一遍，开一个新分支。 |
| `/unsent [send\|drop] [number]` | | 列出没发出去的消息，发送或丢掉它们。不给编号就是全部。 |
| `/edit <message_index> <new content>` | | 改一条以前的用户消息，从那里重新运行，开一个新分支。 |
| `/branch [<turn> <branch_id>\|latest]` | `/br` | 列出某一轮的分支，或选一个。新消息和继续对话时都接着选中的分支走。 |
| `/fork [event_id] [--name name]` | | 把对话复制到一个新的 `.kohakutr` 文件，当前这个不变。 |
| `/btw <question>` | | 带着当前聊天记录顺便问一句。问题和回答都不进聊天记录。 |
| `/btw --continue <question>`、`/btw --more\|--open\|--stop` | | 接着问最新的那条顺便问；被花费上限停下后多给些额度并接着答（`--more`）；再显示一次；或停止它。命令词后面跟 ID（`--open <id>`）指更早的某一条；只输 `/btw` 会把它们列出来。 |
| `/memory [name]` | `/scratchpad`, `/pad` | 查看或修改记忆：`set <name> <text>`、`share <name>`、`keep <name>`、`here <name>`（长期或团队笔记改为只在本对话使用）、`delete <name>`、`before <name>`（它之前写的内容）、`back <name> [number]`（把那段旧内容或删掉的笔记重新存回来）、`clear`、`from <project>`（目录改过名的项目的笔记）。 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 列出插件，或开关插件。 |
| `/module [list\|enable\|disable\|set\|edit\|reset] [name]` | `/modules`, `/mod` | 带选项的插件和工具：列出、开关、修改。 |
| `/tool_options [tool] [option=value]` | `/tool-options`, `/tooloptions` | 查看或修改由供应商运行的工具的选项，只对本对话有效。`--reset` 清除。 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 列出过程式技能，或开关它们。 |
| `/<skill-name> [args]` | | 运行一个已启用的过程式技能（前提是没有同名命令）。 |
| `/system_prompt` | `/sysprompt`, `/system-prompt` | 查看模型实际收到的系统提示词。 |
| `/triggers` | `/trigger` | 列出会唤醒这只生物的东西，其中的时间带编号。 |
| `/triggers every 30m\|hourly 15\|daily 09:00 [on mon,thu] <text>` | | 到这些时间就把这段话告诉生物（[定时检查](../guides/creatures.md#定时提醒)）。 |
| `/triggers when charging\|unplugged\|tag 书桌\|arrived 家里\|left 家里: <text>` | | [手机上](../guides/creatures.md#手机上发生的事)发生这件事时就把这段话告诉生物。 |
| `/triggers remove <number\|name>` | | 删掉它的某个时间。 |
| `/workspace [path]` | `/pwd`, `/cwd` | 查看或切换工作目录。 |
| `/env [filter]` | `/environment` | 列出环境变量。像凭据的值会隐藏。 |
| `/repair-images` | | 列出历史里缺失的图片，确认后替换。 |
| `/jobs` | | 列出这只生物正在运行的任务。 |
| `/channels` | | 列出这只生物所在的频道。 |
| `/drives [list\|show\|create\|pause\|resume\|wake\|cancel\|progress]` | | 列出和修改 [Drive](../guides/programmatic-drive.md)。 |
| `/spawn <recipe>` | | 用一份配置再启动一只生物。特权生物可用。 |
| `/bud [--same] [--name NAME] [text]` | | 让这只生物[分化成两只](../guides/become-two.md)。`text` 是对新的那只说的话；加 `--same` 就在同一个目录里干活。 |
| `/give-back [name]` | `/give_back` | 从别的生物分出来的生物写下原来那只该知道的事，然后离开。 |
| `/start [name]` | | 启动一只已停止的生物。 |
| `/stop [name]` | | 停止这只生物，或指定名字的生物。 |
| `/goal <objective>` | | 朝一个目标一直做到达成；`/goal show`、`list`、`pause`、`resume`、`cancel`、`complete`、`assign <id> <creature>`（[目标](../guides/goal.md)）。生态瓶里的每只生物都有。 |
| `/persistent [on\|off\|status]` | | 一直盯着一件没有明确终点的任务，什么时候醒由生物自己定（[详见](../guides/goal.md#persistent)）。 |
| `/more` | | 花费上限结束了这一轮之后，接着做。需要插件 [`budget`](builtin-plugins.md#budget)。 |
| `/computer [list\|reset\|delete <id>]` | | 保留着的桌面、把这只生物的桌面重新开始、删掉某个（[详见](../guides/computer-use.md#桌面会保留)）。 |
| `/exit` | `/quit`, `/q` | 退出。 |

---

## 框架命令

LLM 可以不走工具调用，直接在文本里写的指令。它们直接和框架对话，没有工具那样的一来一回。定义在 `src/kohakuterrarium/commands/`。

框架命令和工具调用用**同一套语法**：只在文本形式的 `tool_format`（bracket / XML）下存在；`native` 格式的生物改用 `info` 和 `skill` 工具。bracket 形式如下，占位处直接写标识符：

- `[/info]tool_or_subagent[info/]`：按需加载某个工具、子代理或过程式技能的文档。
- `[/read_job]job_id[read_job/]`：读后台任务的输出。正文里可以带 `--lines N` 和 `--offset M`。
- `[/jobs][jobs/]`：列出正在运行的任务和它们的 ID。
- `[/wait]job_id[wait/]`：让当前这一轮停下来，等某个后台任务结束。
- `[/skill]skill_name [args][skill/]`：显式调用时，把过程式技能的正文返回给模型。

命令名和工具名共用一个命名空间，所以读任务输出的那个叫 `read_job`。

---

<a id="llm-providers"></a>

## LLM 供应商

KT 认得名字的模型服务。每个怎么连接，以及各种订阅，见[模型与密钥](../guides/models-and-keys.md)：

| 供应商 | 后端类型 | 走什么接口 | 说明 |
|---|---|---|---|
| `codex` | `codex` | OpenAI Responses API | 经 `CodexOAuthProvider` 接入。不设 `base_url` 时用 ChatGPT 订阅 OAuth（`kt login codex`）；设了 `base_url` 时用 API 密钥访问自定义的 OpenAI-Responses 端点（不走 OAuth）。带 `image_gen` 这类 provider-native 工具。 |
| `openai` | `openai` | OpenAI `/chat/completions` | API 密钥认证（`OPENAI_API_KEY`）。 |
| `openrouter` | `openai` | 用 OpenAI 兼容方式连 OpenRouter | API 密钥认证（`OPENROUTER_API_KEY`）；统一的 `reasoning` 参数。 |
| `anthropic` | `anthropic` | Anthropic 兼容的 Messages API | API 密钥认证（`ANTHROPIC_API_KEY`）。用官方 `anthropic` SDK。Claude 专有的参数写在 `extra_body` 里（`thinking.*`、`output_config.*`）。除非关掉，提示词缓存标记会自动加上。 |
| `gemini` | `openai` | Google 的 OpenAI 兼容端点 | API 密钥认证（`GEMINI_API_KEY`）。 |
| `mimo` | `openai` | 小米 MiMo | `kt login mimo`. |
| `kimi-code` | `anthropic` | Kimi Code 的 Anthropic 兼容端点 | API 密钥认证（`KIMI_CODE_API_KEY`）。 |
| `glm-coding` | `anthropic` | GLM Coding Plan 的 Anthropic 兼容端点 | API 密钥认证（`GLM_CODING_API_KEY`），以 Bearer token 方式发送。 |
| `grok-subscription` | `grok-subscription` | 用订阅的 Grok | `kt login grok-subscription`。带 `image_gen` 和 `video_gen`。 |
| `deepseek`、`qwen`、`minimax`、`opencode-go`、`groq` | `openai` | 各家的 OpenAI 兼容端点 | API 密钥：`kt login <name>`。Groq 是给[语音](../guides/voice.md)用的。 |

自己电脑上的服务器（Ollama、LM Studio、vLLM、llama.cpp 等）会被自动找到，见[模型与密钥](../guides/models-and-keys.md)。

自己添加的供应商，后端类型是 `openai`、`anthropic` 和 `codex`；扩展包可以[带来别的类型](../guides/packages.md#自定义-llm-后端llm_backends)。旧的 `codex-oauth` 类型值在读取时自动迁移，不用你管（见[配置文件参考](configuration.md#llm-profile-kohakuterrariumllm_profilesyaml)）。

<a id="llm-presets"></a>

## 模型预设

预设随代码放在 `src/kohakuterrarium/llm/presets/`，那里的 README 写明了每个数值出自哪个官方页面。在 `llm:` 或 `--llm` 里按 `provider/name` 写。什么都没选时，KT 用供应商的第一个预设起步；`kt model list --all` 打印全部。

一个模型有预设，是因为 KT 推荐它，或给它额外配了东西（思考强度、缓存、速度）。供应商的其他模型来自它自己的列表：在设置 → **模型**里、在 ktui 里，或用 `kt config llm add` 添加。

### ChatGPT 登录（`codex`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `gpt-6.2-sol` (`sol`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.3-astra` (`astra`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.1-terra` (`terra`) | 1M | `low`, `medium`, `high`, **`xhigh`**, `max` | `speed` |
| `gpt-6-luna` (`luna`) | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | `speed` |

免费的 ChatGPT 账号在初次设置时从 `gpt-6-luna` 开始，这是这类账号能用的模型。

### OpenRouter（`openrouter`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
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

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `claude-sonnet-5.6` (`claude`, `claude-sonnet`, `sonnet`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |
| `claude-opus-5.6` (`claude-opus`, `opus`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |
| `claude-fable-5.2` (`claude-fable`, `fable`) | 1M | `low`, `medium`, **`high`**, `xhigh`, `max` | `cache` |
| `claude-haiku-5.5` (`claude-haiku`, `haiku`) | 1M | `low`, **`medium`**, `high`, `xhigh`, `max` | `cache` |

`claude-opus-5.6` 要求 Anthropic 的组织或工作区开着 30 天数据保留。用标准保留策略的组织本来就满足。设了零数据保留时，API 会回 "your organization or workspace must have data retention enabled"，除非 Anthropic 给这个组织开了资格。这种情况改用 `anthropic/claude-opus-5.5`；它和 `claude-sonnet-5.6` 没有这项要求。

### OpenAI API（`openai`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `gpt-6.2-sol` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |
| `gpt-6.3-astra` | 1.05M | `low`, **`medium`**, `high`, `xhigh`, `max` | `speed` |
| `gpt-6.1-terra` | 1.05M | `none`, `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |
| `gpt-6-luna` | 1.05M | `none`, `low`, **`medium`**, `high`, `xhigh`, `max` | `mode`, `speed` |

### Google Gemini（`gemini`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `gemini-helium` (`gemini`, `helium`) | 1.05M | `minimal`, `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-4-neon` (`neon`) | 1.05M | `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-4-carbon` (`gemini-pro`, `gemini-carbon`, `carbon`, `argon`) | 1.05M | `low`, **`medium`**, `high` | - |
| `gemini-4-hydrogen` | 1.05M | `low`, `medium`, **`high`**, `xhigh` | - |
| `gemini-3.5-flash-lite` (`gemini-lite`) | 1.05M | `minimal`, `low`, **`medium`**, `high` | - |
| `gemini-3.8-flash` (`gemini-flash`) | 1.05M | `low`, `medium`, **`high`** | - |

### 小米 MiMo（`mimo`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `mimo-v2.6-pro` (`mimo`) | 1.05M | `off`, **`on`** | - |
| `mimo-v2.6-flash` | 1.05M | `off`, **`on`** | - |

### Kimi Code（`kimi-code`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `kimi-for-coding` (`kimi-code`) | 262k | `low`, `high`, `max` | - |
| `k3.2-flash` | 262k | `low`, **`high`**, `max` | - |
| `k3.1-pro` | 262k | `low`, **`high`**, `max` | - |

每种套餐都有 `kimi-for-coding`，另外两个要更高档的套餐。窗口是 1M；套餐支持的话，`context=1m` 可以用满。

### GLM Coding Plan（`glm-coding`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `glm-5.4` (`glm-code`, `glm-coding`) | 262k | `low`, `high`, **`max`** | - |
| `glm-5.3-flash` | 262k | `low`, `high`, **`max`** | - |

窗口是 1M；预设按 262k 用，`context=1m` 用满。

### Grok 订阅（`grok-subscription`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `grok-4.7-subscription` | 500k | `low`, `medium`, `high`, `xhigh` | - |
| `grok-4.7-build-fast-subscription` | 500k | - | - |

### DeepSeek（`deepseek`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `deepseek-flash` | 1M | `low`, **`high`**, `max` | - |
| `deepseek-v4-pro` | 1M | `low`, **`high`**, `max` | - |

### Qwen（`qwen`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `qwen4-max` | 1M | `low`, **`high`**, `xhigh` | - |
| `qwen3.8-flash` | 1M | - | - |

### MiniMax（`minimax`）

| 预设（短名） | 上下文 | 思考（**起始**） | 其他分组 |
|---|---|---|---|
| `minimax-m4` | 1M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |
| `minimax-m3.1-flash` | 1M | `low`, `medium`, `high`, `xhigh`, **`max`** | - |

### 较早的模型和名称

- **较早的模型**：供应商还在提供的，预设就保留着，所以写明它的配置跑的就是这个模型。列表里它们收在“更多”后面，旁边标着更新的那个。
- **已经下线的模型**：用它的名字会跑同一供应商的后继模型，日志里有一行说明。后继模型没有的选项会略去。
- **带路线的名称**（`claude-opus-5.6-or`、`gpt-5.5-api`、`gemini-3.8-flash-direct`、`or-gpt-5.4`）指的是 `openrouter`、`openai` 或厂商自家 API 上的那个预设。
- **短名**（`opus`、`sol`、`gemini`）总是指向一个系列里最新的模型：生物配置、`--llm` 的值或 `default_model` 写 `opus`，跑的是当前安装的 KT 版本对应的那个模型。运行中选过模型的对话会一直用那个确切的模型。想固定在某个模型上，就写全名：`anthropic/claude-opus-5.5`。

同名时，用户自己的预设永远优先。

每个预设各有自己的 Token 窗口（`max_context` / `max_output`），`kt model show <name>` 可以查看。`controller.max_tokens` 覆盖 `max_output`；要调整压缩窗口，设 `compact.max_tokens`。

内置预设合并时，还会收进已安装的扩展包提供的 `llm_presets`；见[配置文件里的扩展包 manifest](configuration.md#扩展包-manifest-kohakuyaml)。

<a id="variation-groups"></a>

## 变体组

变体组（variation group）让一个预设带上多个可调项，不用把条目复制好几份。在 `llm:` / `--llm` 里用 `preset@group=option` 这种简写选，或通过 `controller.variation_selections` 选；见[配置文件参考里的 Variation selector](configuration.md#变体选择器)。上面各表列了每个预设的思考强度；`kt model show <name>` 打印全部分组。

| 分组 | 选项 | 改变什么 |
|---|---|---|
| `reasoning`，Gemini 和 MiMo 上叫 `thinking` | 模型自己支持的强度；能关掉思考的有 `none` / `off` | 模型思考多少。填了模型没有的已知强度，取比它低的最近一档，没有就取最低档。 |
| `speed` | `normal`、`fast`，部分模型有 `ultrafast` | OpenAI 的服务层级（`fast` 即 `service_tier: priority`） |
| `mode` | `standard`、`pro` | 带这一项的 GPT 模型的 `reasoning.mode` |
| `cache` | `5m`、`1h` | Claude 把请求开头部分缓存多久 |

强度实际写到哪里：`reasoning_effort`（ChatGPT 登录）、`extra_body.reasoning.effort`（OpenAI、OpenRouter）、`extra_body.output_config.effort`（Anthropic、Kimi Code）、`extra_body.reasoning_effort`（DeepSeek、Qwen、MiniMax）、`extra_body.extra_body.google.thinking_config.thinking_level`（Gemini；它的 OpenAI 兼容端点只认请求体里 `extra_body` 对象内的 `google`）。

---

<a id="prompt-区段"></a>

## 提示词的组成部分

`prompt/aggregator.py` 用带开关条件的框架区段拼出系统提示词：生物的基础提示词、`## Available Functions` 和 `## Function Documentation`（文本工具格式或 `full` 文档模式才有）、`## Tool guidance`、插件贡献的内容、`## Skills`、团队相关的几块（只给团队里的生物），以及执行模型说明。区段说的那样东西不存在，这一段就不输出。

插件要加文字，就在 `BasePlugin` 子类里覆盖 `get_prompt_content(context)`，再通过生物配置的 `plugins` 字段注册。可用的 hook 见[插件 hook](plugin-hooks.md)。工具通过 `prompt_contribution()` 往汇总的 `## Tool guidance` 区段里贡献一行或一小段指引。

---

<a id="compose-代数"></a>

## 组合代数

运算符优先级和 Python 一样：先 `*`，然后 `>>`，再 `&`，最后 `|`。

| 运算符 | 含义 |
|---|---|
| `a >> b` | Sequence（自动展平）。`>> {key: fn}` 构成一个 Router。 |
| `a & b` | Product（`asyncio.gather`；输入广播给两边）。 |
| `a \| b` | Fallback（捕获异常，换下一个试）。 |
| `a * N` | Retry（总共最多试 N 次）。 |

工厂：`Pure`、`Sequence`、`Product`、`Fallback`、`Retry`、`Router`、`Iterator`。包装辅助函数：`agent(config_path)` 得到常驻的 Agent，`factory(config)` 得到每次调用新建、用完即弃的 Agent。

`step(creature)` 接受一只已经住在生态瓶里的生物；`first(a, b, …)` 同时问所有的，取第一个回答。

Runnable 的方法：`.map(f)`（对输出做后处理）、`.contramap(f)`（对输入做预处理）、`.fails_when(pred)`（谓词成立时抛异常）、`.each(limit)`（对列表的每一项做）、`.until(done, limit)`（重复到做完）、`.within(seconds)`（时间上限）、`.returns(type)`（带类型的回答）、`.trace(x)` 和 `.stream(x)`（每一步做了什么）。见[用 Python 编排流程](../guides/composition.md)。

---

## MCP 接口

内置的 MCP 元工具。配了 MCP 服务器的生物自动拥有 `mcp_list` 和 `mcp_call`，服务器提供资源时还有两个资源工具；最后两个要在 `tools:` 下列出：

- `mcp_list`：长度受限的服务器总览、单个服务器的工具摘要、关键词搜索，或某一个工具的参数和服务器使用说明。
- `mcp_call`：调用指定服务器上的某个工具。
- `mcp_list_resources`：列出某个服务器的资源和资源模板。
- `mcp_read_resource`：在已经和服务器建立的 session 上，按 URI 读一个资源。
- `mcp_connect`：连接配置里声明的服务器。
- `mcp_disconnect`：断开连接。

服务器摘要出现在系统提示词的 `## Available MCP Tools` 下（默认按 `mcp_tool_listing: compact` 控制长度；`full` 恢复旧版的完整列表）。传输方式：`stdio`（子进程）、`streamable_http`（现在的 HTTP MCP），以及旧式的 `http` / `sse` SSE 端点。

Python 接口：`kohakuterrarium.mcp` 里的 `MCPServerConfig`、`MCPClientManager`。

---

<a id="extension"></a>

## 扩展

扩展包的 `kohaku.yaml` 可以提供 `creatures`、`terrariums`、`tools`、`plugins`、`subagents`、`io`、`triggers`、`skills`、`commands`、`user_commands`、`prompts`、`framework_hints`、`llm_presets`、`llm_backends`、`chat_apps`、`voice_services`、`stickers`、`drive_registrations`、`ui` 和 `python_dependencies`。`kt extension list` 把它们清点出来。Python 模块用 `module:class` 引用解析，配置用 `@pkg/path` 解析。见[配置文件里的扩展包 manifest](configuration.md#扩展包-manifest-kohakuyaml)。

---

## 延伸阅读

- 概念：[工具](../concepts/modules/tool.md)、[子代理](../concepts/modules/sub-agent.md)、[频道](../concepts/modules/channel.md)、[用法模式](../concepts/patterns.md)。
- 指南：[做一只生物](../guides/creatures.md)、[自定义模块](../guides/custom-modules.md)、[插件](../guides/plugins.md)。
- 参考：[配置文件](configuration.md)、[插件 hook](plugin-hooks.md)、[Python API](python.md)、[命令行](cli.md)。
