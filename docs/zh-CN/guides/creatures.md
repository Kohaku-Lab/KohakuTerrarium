---
title: 做一只生物
summary: 一只生物就是一个装着配置和提示词的文件夹。里面能写什么（模型、工具、什么叫醒它、在哪里干活），以及怎么在现成的生物上改。
tags:
  - guides
  - creature
  - authoring
---

# 做一只生物

**生物**（creature）就是你自己的一个 Agent：一个文件夹，里面的 `config.yaml` 写着它用哪个模型、能做什么、什么叫醒它、回答送到哪里，另有一份提示词写着它是谁。同一个文件夹能在网页上、终端里、脚本里运行，也能当团队的一员；另一只生物还能在它上面改，哪怕只改一行。

你可以照这一页自己手写，也可以[说一句想让它做什么](raising-creatures.md)，让它帮你做出来。

概念入门：[什么是 Agent](../concepts/foundations/what-is-an-agent.md)、[组合 Agent](../concepts/foundations/composing-an-agent.md)、[模块索引](../concepts/modules/README.md)。

## 在哪里设置

| 要做什么 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 做一只新生物 | **Studio** → 回答“它要做什么？” → **养一只** | | `kt setup --start own`，或者一个带 `config.yaml` 的文件夹 |
| 改它的提示词、工具和插件 | **Studio** → 这只生物 | | 文本编辑器；扩展包里的生物用 `kt edit @<package>/creatures/<name>` |
| 启动它 | **新对话** → **一只生物** | 在对话里输入 `/spawn <folder>` | `kt ui <folder>` |
| 只改正在运行的这一只 | 这个对话的**设置** | 全屏模式（`ctrl+t`）下：设置（`alt+5`）里的**这个对话**部分 | |

<a id="结构"></a>

## 有哪些文件

一只生物就是一个文件夹：

```
creatures/my-agent/
  config.yaml            # required
  prompts/
    system.md            # referenced by system_prompt_file
    context.md           # referenced by prompt_context_files
  tools/                 # optional custom tool modules (by convention)
  subagents/             # optional custom sub-agent configs (by convention)
  memory/                # optional text/markdown memory files (by convention)
```

配置文件按 `config.yaml` → `config.yml` → `config.json` → `config.toml` 的顺序查找。YAML 里任何位置都能引用环境变量（`${VAR}` 或 `${VAR:default}`）。子文件夹的名字只是约定：加载器按生物文件夹解析 `module:` 路径，但不会自动扫描 `tools/` 或 `subagents/`。

<a id="最小设置"></a>

### 最简单的设置

```yaml
name: my-agent
controller:
  llm: anthropic/claude-opus-5.6
system_prompt_file: prompts/system.md
tools:
  - read
  - write
  - bash
```

### 配置里能写什么

| 决定什么 | 字段 |
|---|---|
| 在谁的基础上改 | [`base_config`、`no_inherit`、`prompt_mode`](#从另一只生物改起) |
| 用什么思考 | `controller`（模型、推理强度）、`subagent_models`、`child_models`；服务没响应时看 [`outage`](../reference/configuration.md#服务没有响应时) |
| 能做什么 | [`tools`、`subagents`](#工具与子代理)、[`mcp_servers`](#mcp-服务器)、[`plugins`](#插件)、`skills` |
| 什么叫醒它 | [`triggers`](#触发器)、[`startup_trigger`](#启动触发器)、[`input`](#输入与输出) |
| 它的文字送到哪里 | [`output`、`named_outputs`](#输入与输出)；在团队里是 `output_wiring` |
| 在哪里干活 | 启动它时所在的文件夹；[服务器或容器](work-elsewhere.md)用 `works_at`；文件夹以外的文件由 `pwd_guard` 管 |
| 记住什么 | `memory`、`history`、[`compact`](#压缩) |
| 走多远 | [`termination`](#什么时候停止)、`max_iterations`、插件 [`budget`](../reference/builtin-plugins.md#budget) |
| 在团队里怎么表现 | `attention`（哪些频道消息它马上看）、`spawn`（能有几个帮手） |
| 长什么样 | `look` |

每个字段的类型和默认值见[配置文件参考](../reference/configuration.md)；想按要做的事来找，看[按任务查配置](configuration.md)。写错的地方，生物启动时会指出文件和行号；启动前用 `kt doctor <folder>` 也能查出来。

<a id="继承"></a>

## 从另一只生物改起

把现成的生物当基础：

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: high
tools:
  - name: my_tool          # new tool, appended
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

所有字段用同一套合并规则：

- **单个值**：你这一层的覆盖原来的。
- **字典**（`controller`、`input`、`output`、`history`、`compact` 等）：浅合并。
- **按名字识别的列表**（`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`）：按 `name` 取并集。重名时**你这一层的**赢，在原位置替换掉原来那项；没有 `name` 的项直接接在后面。
- **提示词文件**：`system_prompt_file` 沿继承链依次拼接；直接写的 `system_prompt` 放最后。
- `base_config` 可以写 `@pkg/...`、`creatures/<name>`（沿项目根目录向上查找），或相对路径。

不想按默认方式继承时，有两个指令：

```yaml
# 1. Drop an inherited field entirely, then redefine from scratch
no_inherit: [tools, plugins]
tools:
  - { name: read, type: builtin }

# 2. Replace the inherited prompt chain (sugar for
#    no_inherit: [system_prompt, system_prompt_file])
prompt_mode: replace
system_prompt_file: prompts/brand_new.md
```

<a id="何时使用-prompt_mode-replace"></a>

### 什么时候用 `prompt_mode: replace`

最常用在**生态瓶里的生物**上：继承某个基础人设，但需要完全不同的说话方式：

```yaml
# terrarium creature that re-purposes an OOTB creature as a team specialist
creatures:
  - name: reviewer
    base_config: "@kt-biome/creatures/swe"
    prompt_mode: replace
    system_prompt: |
      You are the team's lead reviewer. Speak only to approve or reject, with one-line reasoning.
```

默认是 `prompt_mode: concat`。如果基础提示词是一套通用约定，你只想往上加内容，不想换掉它，就用默认值。

<a id="覆盖与扩展列表项目"></a>

### 换掉或加上一项

`name` 相同时，你这一层的项生效：

```yaml
base_config: "@kt-biome/creatures/general"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

这里你的 `bash` 在原位置换掉了基础的 `bash`，继承来的其他工具都还在。

## 提示词文件

系统提示词写成 Markdown 文件，里面只写**性格和行事准则**。工具列表、调用语法和完整的工具文档，KT 会自动拼进去。

```markdown
<!-- prompts/system.md -->
You are a focused SWE agent. Use tools immediately rather than narrating.
Prefer minimal diffs. Validate before declaring done.
```

模板变量来自 `prompt_context_files`：

```yaml
prompt_context_files:
  style_guide: prompts/style.md
  today:       memory/today.md
```

在 `system.md` 里这样引用：

```
## Style guide
{{ style_guide }}

## Today
{{ today }}
```

生物需要知道的工具、运行方式和工作目录，KT 会自己补上，你不用重复写。KT 不读 `AGENTS.md` 和 `CLAUDE.md`：要用它们，打开 kt-biome 的 `context_files` 插件。

## 提示词里放多少工具说明

- `tool_doc_mode: standard`（默认）：模型只拿到每个工具的名字、一行描述和参数 schema，需要时用 `info` 工具读完整文档。
- `tool_doc_mode: full`：一开始就把每个工具的用法部分全部写进提示词（提示词更长，来回次数更少）。只想对某一个工具这样做，在 `tools:` 的那一项上写 `doc_mode: full`。

除非你想让提示词里带上所有工具的文档，否则用 `standard`。

流程类技能（skill）和工具文档是两回事。从扩展包里发现的技能默认是关闭的，要生物在 `skills:` 里启用；提示词里只放一份有字节上限的技能索引，不会塞进每个 `SKILL.md` 的全文。

一个技能就是一个带 `SKILL.md` 的文件夹：两行 `---` 之间写 `name` 和 `description`，后面是正文。模型靠 `description` 挑技能，所以什么时候该用它，要写在那里。技能可以放在生物的 `prompts/skills/`，放在项目或用户的某个[技能文件夹](configuration.md#怎么选择从哪些文件夹找技能)里，或者放在扩展包里（[示例](../tutorials/first-package.md#第-5-步技能)）。

用 `skill`、`info` 或 `/<skill-name>` 加载流程类技能时，如果它是从文件读的，内容里会带上它所在目录的绝对路径。技能附带的参考资料、脚本和素材都按这个目录查找，调用工具时用绝对路径。明确写成相对项目的路径仍然指项目里的文件；加载技能不会改变工作目录。`/skill show <name>` 显示同样的说明。辅助文件只在需要时才读。

`skill` 工具也能只查找技能、不加载正文。调用 `skill()` 浏览已启用、模型可发现的技能；`skill(query="...")` 按空格分开的每个词去匹配完整的名称和描述（不区分大小写；名称完全一致的排在前面），每个词都要匹配上。隐藏和停用的技能不列出。每个条目占一行，保留完整名称，旁边是截短的描述；结果带总数和取下一页的调用方式，用 `offset`（默认 0）和 `limit`（默认 10，最多 50）翻页。传 `name`（可加 `arguments`）就是调用这个技能。提示词里的技能索引放不下所有条目时，末尾的提示会告诉模型用浏览和搜索去找。

技能里的 `$ARGUMENTS` 代表全部参数，`$0` 是第一个，`$name` 是 front matter 里 `arguments: [name, ...]` 起了名字的那个。正文里没有这样的占位符时，参数接在说明后面。`disable-model-invocation: true` 让技能只能由用户使用，`user-invocable: false` 让它不出现在 `/` 菜单里。

带 `paths` 过滤条件、且条件匹配的技能，还会在用户消息旁边加一小段关于工作目录的提示。模型只收一次：只要上下文里还有同样的提示，就不会再加。

### 技能的按语言描述

`SKILL.md` 的 front matter 可以用 `description_i18n` 给各语言写可选的描述，键是界面语言（例如 `zh-CN`、`zh-TW`）：

```yaml
---
name: review
description: Review the change
description_i18n:
  zh-CN: 审查改动
  zh-TW: 審查改動
---
```

`/` 菜单按当前界面语言取描述；缺少这个语言，或整个字段都没写时，用 `description`。任何字符串语言键都会保留；格式不对的值（`description_i18n` 不是映射、值不是字符串、键或值为空）会被忽略。这个字段只由命令清单返回：技能索引和模型看到的内容仍然以 `description` 为准。

## 工具格式

`tool_format` 决定模型用什么语法发起工具调用（和框架命令）。它同时影响解析器和系统提示词里的框架提示段落。

以调用 `bash`、参数 `command=ls` 为例：

- `bracket`：用 `[/name]` 开头、`[name/]` 结尾，参数逐行写成 `@@key=value`：
  ```
  [/bash]
  @@command=ls
  [bash/]
  ```
- `xml`：常见的带属性标签写法：
  ```
  <bash command="ls"></bash>
  ```
- `native`（默认）：用供应商自带的函数调用（OpenAI / Anthropic 的 tool use）。模型不输出文本块，调用由 API 以结构化数据传递。
- 字典：自定义分隔符（见[配置文件参考里的 `tool_format`](../reference/configuration.md)）。

三种格式可以互换，选你的模型用得最好的那种。在主流供应商上 `native` 通常最可靠；`bracket` 哪里都能用，本地模型也行。

## 工具与子代理

```yaml
tools:
  - read                              # shorthand = builtin
  - bash
  - name: my_tool                     # custom / package tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
  - name: web_search
    options:
      backend: duckduckgo
  # Expose a universal trigger as a setup tool: the LLM can install it
  # at runtime by calling this tool name. The framework wraps the trigger
  # class with `CallableTriggerTool`. Each time it fires the creature gets a
  # message `[Trigger <id> fired]`, until it calls `delete_trigger` with that id.
  - { name: add_timer, type: trigger }
  - { name: watch_channel, type: trigger }
  - { name: add_schedule, type: trigger }

subagents:
  - explore
  - critic
  - name: my_specialist
    type: custom
    module: ./subagents/specialist.py
    config: SPECIALIST_CONFIG
    can_modify: true
    options:
      budget_inherit: true
```

可安装的触发器要在每只生物上单独打开：没有任何 `type: trigger` 项的生物，运行中装不了触发器。每个通用的 `BaseTrigger` 子类自己声明 `setup_tool_name`（例如 `add_timer`）、`setup_description` 和 `setup_param_schema`。要自己写一个，看[自定义模块](custom-modules.md)的触发器部分。

内置工具和子代理的完整清单见[内置功能](../reference/builtins.md)；自己写见[自定义模块](custom-modules.md)。

有些供应商宣称自带工具，这类工具可能没写在这里也会出现。例如用 ChatGPT 或 Grok 订阅的生物会被自动加上 `image_gen`，除非生物用 `disable_provider_tools` 关掉。

## 触发器

```yaml
triggers:
  - type: timer
    options: { interval: 600 }
    prompt: "Health check: anything pending?"
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context shifted; reconsider plan."
  - type: custom
    module: ./triggers/webhook.py
    class: WebhookTrigger
```

内置类型有 `timer`、`schedule`（按钟点触发，例如 `daily_at: "09:00"`；只想在某些日子触发，用 `days: [mon, thu]` 或 `days: [5, last]`）、`happening`（[手机上发生的事](#手机上发生的事)）、`context`、`channel`、`custom`、`package`。想让生物自己定时间，给它 `add_schedule` 工具（见[工具与子代理](#工具与子代理)）。已经在运行的生物，时间可以由你定（见[下面](#定时提醒)），也可以由 [Gems](gems.md) 或[管理 KT 的 Agent](symbionts.md#整个-kt) 定：“每天早上九点告诉我有什么新东西”（`kt_change`，操作 `times`）。模块文档见[概念：触发器](../concepts/modules/trigger.md)。

间隔一分钟以上的 `timer`，KT 重启后会接着原来的进度计时：每四小时一次的，如果还剩一小时，就在一小时后触发。KT 没开的时候到了点，启动几秒后补触发一次，只补这一次。

### 定时提醒

你可以让运行中的生物在固定时间，或者[手机上发生某件事时](#手机上发生的事)，收到一句你自己写的话，比如每 30 分钟说一次“重读你的规则，对照检查你正在做的事”：

- **网页和手机：** 对话的设置 → **触发器** → “到时候告诉它一件事”。每一行显示下次什么时候触发，也在这里修改或移除。
- **ktui：** 设置 `alt+5` → **触发器**。
- **任何聊天里：** `/triggers every 30m <text>`、`/triggers hourly 15 <text>` 或 `/triggers daily 09:00 <text>`；时间后面加 `on mon,thu` 就只在这几天触发。`/triggers` 列出全部，`/triggers remove 1` 删掉一个。

时间按时钟算：“每 30 分钟”指整点和半点。生物正忙时赶上的那次直接跳过，提醒不会堆积；每天一次的（`daily`）则会在两步之间送到。提醒保存在对话记录里，生物在另一台机器上也照样有效，按那台机器的时钟走。对话没在运行时，不计时间。由别的程序（Claude Code、Codex）运行的生物没有这个功能。

### 手机上发生的事

手机开始充电（`charging`）、拔掉充电线（`unplugged`）、碰一下 NFC 标签（`tag`），或到了你起过名字的地点（`arrived`）、离开那里（`left`）时，[Android 手机上的 KT App](use-from-outside.md#android-应用) 会通知你的 KT。在等这件事的生物就会收到你写的话；它正忙的话，会在两步之间收到：

- **网页和手机：** 和设时间是同一个地方，在原来选时间的下拉框里改选手机事件就行。标签和地点都可以指定名称，比如“书桌”“家里”；不填的话，任意一个都算。
- **ktui 和任何聊天里：** `/triggers when charging: <text>`、`/triggers when tag 书桌: <text>`、`/triggers when arrived 家里: <text>`，内容前面有冒号。手机一天不止充一次电，想限定时段可以在冒号前加 `between 18:00-06:00`，限定星期几就加 `on mon,thu`。时段跨过午夜时，午夜后的部分算在前一天。
- **写在配置文件里：** `- {type: happening, what: tag, which: 书桌, prompt: 整理书桌清单}`，见[配置参考](../reference/configuration.md)。

同一件事一分钟内只算一次。事情过了十二个多小时 KT 才收到的话，不会叫醒任何生物；对话没在运行时发生的也不会。

## 启动触发器

生物启动时触发一次：

```yaml
startup_trigger:
  prompt: "Review the project status and plan today's work."
```

<a id="终止条件"></a>

## 什么时候停止

```yaml
termination:
  max_turns: 20
  max_duration: 300          # seconds
  idle_timeout: 60           # seconds in which it only waits
  keywords: ["DONE", "SHUTDOWN"]
```

任意一个条件满足，Agent 就停下。`keywords` 是对控制器的输出做子串匹配。

如果你要的不是停止条件，而是父 Agent 和子代理合起来算的轮数上限，用生物上的 `max_iterations` 和子代理的 `budget_*` 选项。

## Session key

同一个程序里用 `Agent.build` 创建的几只生物，只要写了相同的 `session_key`，就共享同一个 `Session`（记忆加频道）：

```yaml
session_key: shared_workspace
```

没写的话，每只生物有自己的 `Session`；`kt run`、网页和应用里的生物不管写的什么键，也都各有各的。在生态瓶里，每只生物有私有的 `Session`，外加一个大家共享的 `Environment`；见[概念：Session 与 Environment](../concepts/modules/session-and-environment.md)。

<a id="框架命令"></a>

## 模型可以用的命令

控制器可以在回答里直接发出指令给框架（不走工具往返）。这些指令写在提示词的框架提示段落里。

只有用文本型 `tool_format`（bracket、XML）时才有它们，语法也跟着格式走；`native` 的生物改用 `info` 和 `skill` 工具。下面是 bracket 写法，占位符用裸标识符表示：

- `[/info]tool_or_subagent[info/]`：按需加载完整文档。
- `[/read_job]job_id[read_job/]`：读后台任务的输出（正文里可以带 `--lines N` 和 `--offset M`）。
- `[/jobs][jobs/]`：列出正在运行的任务和它们的 ID。
- `[/wait]job_id[wait/]`：卡住当前这一轮，直到后台任务完成。
- `[/skill]skill_name [args][skill/]`：显式调用一个技能的正文。

命令名和工具名在同一个命名空间里；读任务输出的命令特意叫 `read_job`，就是为了不和读文件的 `read` 工具撞名。

Agent 用这些命令读取流式的工具输出、查它没记住的文档，以及和自己的后台任务对齐进度。

<a id="用户命令"></a>

## 你可以用的命令

这是*用户*在 CLI/TUI 输入框里打的斜杠命令。最常用的几个（[全部命令](../reference/builtins.md#用户命令)）：

| 命令 | 别名 | 作用 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出命令 |
| `/status` | `/info` | 模型、消息、工具、任务、压缩状态 |
| `/clear` | | 清空上下文 |
| `/model [name]` | `/llm` | 列出或切换 LLM profile |
| `/model pictures [name]` | | 列出或切换[画图用的模型](models-and-keys.md#画图用的模型) |
| `/model key [name]` | | 列出供应商的[密钥](models-and-keys.md#一家供应商用多个密钥)，或选优先使用的那个 |
| `/compact` | | 手动压缩 |
| `/regen` | `/regenerate`, `/retry` | 重新跑上一轮助手回答 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 管理生命周期插件 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 管理流程类技能 |
| `/<skill-name> [args]` | （无） | 用户直接调用一个已启用的技能 |
| `/exit` | `/quit`, `/q` | 正常退出 |

自定义命令可以来自[扩展包](packages.md)（它 `kohaku.yaml` 里的 `user_commands:`），也可以来自[插件](plugins.md)（`contribute_user_commands`）。

`/model` 接受带供应商前缀的名字，比如 `codex/gpt-6.2-sol` 或 `openai/gpt-6.2-sol`；配了好几个供应商时，这样写才不会有歧义。

## 输入与输出

```yaml
input:
  type: cli                  # or: cli_nonblocking, tui, none, custom, package
  prompt: "> "               # plain terminal; default: the name of the creature
  exit_commands: ["exit", "quit"]

output:
  type: stdout               # or: stdout_prefixed, console_tts, dummy_tts, tui, custom, package
  named_outputs:
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

`named_outputs` 让工具或子代理把内容送到指定的去处（比如 Discord webhook、TTS、文件）。见[概念：输出](../concepts/modules/output.md)。

<a id="每只生物的-mcp-server"></a>

## MCP 服务器

```yaml
mcp_servers:
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
```

生物还会拿到你设置里的服务器（`kt config mcp`）；这里和它同名（`name`）的项优先。控制器通过元工具（`mcp_list`、`mcp_call`）使用 MCP 工具。完整说明见 [MCP](mcp.md)。

## 压缩

```yaml
compact:
  enabled: true
  threshold: 0.8             # fraction of max_tokens to trigger
  target: 0.5                # compression target
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna  # who summarizes; `inherit`: its own model
```

压缩在后台运行，不会卡住控制器。见[对话与继续](sessions.md)和[概念：历史与压缩](../concepts/modules/history-and-compaction.md)。

## 插件

只给这一只生物挂插件：

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_timer
    type: custom
    module: ./plugins/tool_timer.py
    class: ToolTimer
  - name: project_rules
    type: package             # pulled from an installed package's manifest
```

见[插件](plugins.md)。

<a id="封装生物给别人用"></a>

## 给别人用

把生物文件夹包进一个扩展包：

```
my-creatures/
  kohaku.yaml
  creatures/
    my-agent/
      config.yaml
      prompts/...
```

`kohaku.yaml`：

```yaml
name: my-creatures
version: "0.1.0"
description: "My shared creatures"
creatures:
  - name: my-agent
```

本地安装（可编辑模式），或者用 git 发布：

```bash
kt install ./my-creatures -e
# then:
kt run @my-creatures/creatures/my-agent
```

把仓库推到 git，别人就能 `kt install <url>`。完整流程见[扩展包](packages.md)。

## 常见问题

- **Agent 不理会工具调用语法。** 检查 `tool_format`。如果设的是 `native`，底层供应商必须支持它。
- **系统提示词里有两份工具列表。** 你在 `system.md` 里手写了一份。删掉它，聚合器会自动加。
- **继承来的生物把什么都覆盖了。** 单个值本来就是这样。想保留基础列表，就别在子层重新声明它。
- **`base_config: "@pkg/..."` 解析不了。** 用 `kt list` 确认扩展包已经装了；扩展包引用在 `~/.kohakuterrarium/packages/` 下。

## 延伸阅读

- [按任务查配置](configuration.md)：按你要做的事整理的写法。
- [自定义模块](custom-modules.md)：写自己的工具、输入、输出、触发器和子代理。
- [插件](plugins.md)：不 fork 模块就能改行为。
- [扩展包](packages.md)：打包生物给别人复用。
- [配置文件参考](../reference/configuration.md)：每一个字段。
