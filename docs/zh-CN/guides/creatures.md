---
title: 做一只生物
summary: 一只生物由哪些文件组成：提示词、工具、子代理、模型，怎么从现成的生物改起，以及怎么给别人用。
tags:
  - guides
  - creature
  - authoring
---

# 做一只生物

这一页说明怎么做一只自己的生物，或修改现成的，再分享给别人。

**生物**是一只独立的 Agent，有自己的模型、工具、子代理、触发器、提示词和输入输出。它可以单独运行（`kt run path/to/creature`），可以从另一只生物改起，也可以放进包给别人。同一只生物放进生态瓶也不用改。

相关的概念：[什么是 Agent](../concepts/foundations/what-is-an-agent.md)、[组合 Agent](../concepts/foundations/composing-an-agent.md)、[模块索引](../concepts/modules/README.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 做一只新生物 | **Studio** → 说出它要做什么 → **养一只** | | `kt setup --start own`，或一个有 `config.yaml` 的文件夹 |
| 改它的提示词、工具与插件 | **Studio** → 那只生物 | | 文字编辑器；包里的用 `kt edit @<package>/creatures/<name>` |
| 启动它 | **新会话** → **一只生物** | 在会话里 `/spawn <文件夹>` | `kt ui <文件夹>` |
| 只改运行中的这一只 | 会话的**设置** | 全屏（`ctrl+t`）的设置（`alt+5`）的 **这个会话** 部分 | |

<a id="结构"></a>

## 有哪些文件

一只生物就是一个文件夹：

```
creatures/my-agent/
  config.yaml            # 一定要有
  prompts/
    system.md            # 写在 system_prompt_file
    context.md           # 写在 prompt_context_files
  tools/                 # 自己写的工具（可以没有）
  subagents/             # 自己写的子代理设置（可以没有）
  memory/                # 文字或 Markdown 的记忆文件（可以没有）
```

配置文件依次找 `config.yaml`、`config.yml`、`config.json`、`config.toml`。任何地方都可以用环境变量（`${VAR}` 或 `${VAR:default}`）。子文件夹的名称只是习惯：KT 不会自动加载 `tools/` 或 `subagents/` 里的东西，要在设置里用 `module:` 写出路径，路径从生物的文件夹算起。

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

照要做的事找，看[配置文件](configuration.md)；每个字段的说明在[配置文件参考](../reference/configuration.md)。

<a id="继承"></a>

## 从另一只生物改起

用 `base_config` 写出要从哪一只改起：

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: high
tools:
  - name: my_tool          # 新的工具，会加进去
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

你写的和原来的这样合在一起：

- **单一的值**：用你写的。
- **一组设置**（`controller`、`input`、`output`、`history`、`compact`……）：只换掉你写到的字段。
- **列表**（`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`）：加在一起。`name` 相同的用**你写的**，位置不变；没有 `name` 的接在后面。
- **提示词**：每一层的 `system_prompt_file` 依次接起来，直接写的 `system_prompt` 放在最后。
- `base_config` 可以是 `@pkg/...`、`creatures/<name>`（往上找项目的根目录），或相对路径。

不想要原来的内容时，有两种写法：

```yaml
# 1. 不要原来的某个字段，自己从头写
no_inherit: [tools, plugins]
tools:
  - { name: read, type: builtin }

# 2. 不要原来的提示词（等于
#    no_inherit: [system_prompt, system_prompt_file]）
prompt_mode: replace
system_prompt_file: prompts/brand_new.md
```

<a id="何时使用-prompt_mode-replace"></a>

### 什么时候用 `prompt_mode: replace`

好几只生物从同一只改起，但说话方式和职责完全不同时，例如团队里的专家：

```yaml
# 把现成的生物改成团队里的专家
creatures:
  - name: reviewer
    base_config: "@kt-biome/creatures/swe"
    prompt_mode: replace
    system_prompt: |
      You are the team's lead reviewer. Speak only to approve or reject, with one-line reasoning.
```

默认是 `prompt_mode: concat`，接在原来的提示词后面，适合只想多加几句的时候。

<a id="覆盖与扩展列表项目"></a>

### 换掉或加上一项

`name` 相同时，用你写的：

```yaml
base_config: "@kt-biome/creatures/general"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

这里换掉的只有 `bash`，其他工具都还在。

## 提示词文件

系统提示词写在 Markdown 文件里，只写**它是谁、怎么做事**。工具列表、调用的写法和说明，KT 会自己加上。

```markdown
<!-- prompts/system.md -->
You are a focused SWE agent. Use tools immediately rather than narrating.
Prefer minimal diffs. Validate before declaring done.
```

可以用变量，内容来自 `prompt_context_files`：

```yaml
prompt_context_files:
  style_guide: prompts/style.md
  today:       memory/today.md
```

在 `system.md` 里这样用：

```
## Style guide
{{ style_guide }}

## Today
{{ today }}
```

生物该知道的运行方式、工具和工作文件夹，KT 都会加上，不要自己再写一次。KT 不会读 `AGENTS.md` 或 `CLAUDE.md`；需要的话，打开 kt-biome 的插件 `context_files`。

## 提示词里放多少工具说明

- `tool_doc_mode: standard`（默认）：模型看到每个工具的名称、一行说明和参数，需要时再用 `info` 工具读完整的说明。
- `tool_doc_mode: full`：把每个工具的用法都写进提示词，提示词比较长，但不用再查。只想对一个工具这样做，在它的 `tools:` 项目写 `doc_mode: full`。

一般用 `standard` 就好。

技能（skill）和工具说明是两回事。包里的技能默认不打开，要在生物的 `skills:` 写出来。提示词里只有一份简短的列表，不会放进整份 `SKILL.md`。

技能是一个放着 `SKILL.md` 的文件夹：两行 `---` 之间写 `name` 和 `description`，接着是正文。模型靠 `description` 决定要不要用，所以什么时候该用要写在那里。技能可以放在生物的 `prompts/skills/`、项目或用户的 [技能文件夹](configuration.md#怎么选择从哪些文件夹找技能)，或包里（[例子](../tutorials/first-package.md#第-5-步技能)）。

加载技能时，KT 会附上它所在的文件夹。它带的参考数据、脚本和素材都从那个文件夹算起，用工具打开时请写完整路径；工作文件夹不会改变。`/skill show <name>` 显示同样的内容。

生物也可以先找再用：`skill()` 列出打开的技能，`skill(query="...")` 找名称或说明里有这些字的，每个字都要出现，不分大小写。每个一行，用 `offset`（默认 0）和 `limit`（默认 10，最多 50）翻页。隐藏和没打开的不会列出。写上 `name` 就是使用它，还可以加 `arguments`。列表太长、提示词放不下时，会提示生物用这个方法找。

技能里的 `$ARGUMENTS` 是全部的参数，`$0` 是第一个，`$name` 是开头用 `arguments: [name, ...]` 取了名称的那一个；都没写时，参数会接在说明后面。`disable-model-invocation: true` 表示只有用户能用，`user-invocable: false` 表示不列在 `/` 菜单里。

技能写了 `paths`，而工作文件夹符合时，会在你的消息旁边加一小段提示。同样的提示还在对话里时，不会再加一次。

### 技能的按语言描述

`SKILL.md` 开头可以用 `description_i18n` 写各种语言的说明，例如 `zh-CN`、`zh-TW`：

```yaml
---
name: review
description: Review the change
description_i18n:
  zh-CN: 审查改动
  zh-TW: 審查改動
---
```

`/` 菜单会用你的界面语言；没有那个语言时用 `description`。格式不对的会略过。这只影响菜单，模型看到的一直是 `description`。

## 工具格式

模型怎么写出工具调用，由 `tool_format` 决定。KT 会依它解读，也会把对应的写法告诉模型。

以 `bash` 运行 `ls` 为例：

- `bracket`：用 `[/name]` 开始、`[name/]` 结束，参数写成 `@@key=value`：
  ```
  [/bash]
  @@command=ls
  [bash/]
  ```
- `xml`：和 XML 标签一样：
  ```
  <bash command="ls"></bash>
  ```
- `native`（默认）：用供应商自己的工具调用（OpenAI、Anthropic 等），模型不用写出特别的文字。
- 自己定义开头和结尾，见[配置文件参考：`tool_format`](../reference/configuration.md)。

大多数模型用 `native` 最稳定。模型或供应商不支持时（例如某些本机模型），用 `bracket`。

## 工具与子代理

```yaml
tools:
  - read                              # 只写名称 = 内置的
  - bash
  - name: my_tool                     # 自己写的，或包里的
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
  - name: web_search
    options:
      backend: duckduckgo
  # 让生物可以在运行中自己装上这个触发器：
  # 它会多一个这个名称的工具；装上之后会一直在，
  # 每次触发都收到 `[Trigger <id> fired]`，
  # 直到用 `delete_trigger` 拿掉。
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

要像这样写了 `type: trigger`，生物才能在运行中装上触发器。每种触发器都说明自己的工具名称（`setup_tool_name`，例如 `add_timer`）、说明和参数。要自己写，见[自定义模块](custom-modules.md)。

所有内置的工具和子代理，见[内置功能参考](../reference/builtins.md)；自己写，见[自定义模块](custom-modules.md)。

有些供应商自己带着工具，没有写在这里也会有。例如用 ChatGPT 或 Grok 订阅的生物会有 `image_gen`；不想要，就写在 `disable_provider_tools`。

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

可以用的种类：`timer`、`schedule`（按钟点，例如 `daily_at: "09:00"`；只要某几天就加上 `days: [mon, thu]` 或 `days: [5, last]`）、`context`、`channel`、`custom`、`package`。要让生物自己定时间，给它 `add_schedule` 工具（见[工具与子代理](#工具与子代理)）。已经在运行的生物，可以由你（见[下面](#定时提醒)）、[Gems](gems.md) 或[管理 KT 的 Agent](symbionts.md#整个-kt) 定时间：“每天早上九点告诉我有什么新的”（`kt_change` 的 `times`）。触发器怎么运作，见[概念：触发器](../concepts/modules/trigger.md)。

### 定时提醒

你可以用自己的话，在固定时间告诉运行中的生物一件事，例如每 30 分钟“重读一次你的规则，对照你正在做的事”：

- **网页和手机：** 会话的设置 → **触发器** →“在固定时间告诉它一件事”。每一行会显示下次的时间，也在那里修改或移除。
- **ktui：** 设置 `alt+5` → **触发器**。
- **任何聊天：** `/triggers every 30m <内容>`、`/triggers hourly 15 <内容>` 或 `/triggers daily 09:00 <内容>`；时间后面加上 `on mon,thu` 就只在这几天。`/triggers` 列出全部，`/triggers remove 1` 移除一个。

时间按时钟算：每 30 分钟就是整点和半点。生物在工作时遇到的时间会略过，所以提醒不会越积越多；每天一次的（`daily`）则会在两个步骤之间送到。提醒存在会话里，生物在别的机器上也能用，按那台机器的时钟。会话没有运行时，时间不算数。由其他程序（Claude Code、Codex）运行的生物没有这个功能。

## 启动触发器

生物启动时运行一次：

```yaml
startup_trigger:
  prompt: "Review the project status and plan today's work."
```

<a id="终止条件"></a>

## 什么时候停止

```yaml
termination:
  max_turns: 20
  max_duration: 300          # 最多运行几秒
  idle_timeout: 60           # 没事做时等几秒
  keywords: ["DONE", "SHUTDOWN"]
```

只要符合一项，生物就会停止。`keywords` 是在模型的回答里找这些字。

想限制的是轮数，而且要和子代理合起来算，用生物的 `max_iterations`，和子代理的 `budget_*`。

## Session key

在同一个程序里用 `Agent.build` 创建的生物，写了相同的 `session_key`，就共用同一个 `Session`（记忆和频道）：

```yaml
session_key: shared_workspace
```

没有写时各用各的。用 `kt run`、网页或应用运行的生物，不管怎么写都是各用各的。在生态瓶里，每只生物有自己的 `Session`，大家共用一个 `Environment`；见[概念：会话与 Environment](../concepts/modules/session-and-environment.md)。

<a id="框架命令"></a>

## 模型可以用的命令

用 bracket 或 XML 格式时，模型可以在回答里直接写命令给 KT。有哪些，KT 会写在提示词里。

用 `native` 时没有这些，改用 `info` 和 `skill` 工具。以 bracket 格式为例：

- `[/info]tool_or_subagent[info/]`：读完整的说明。
- `[/read_job]job_id[read_job/]`：读后台任务的输出（可以加 `--lines N` 和 `--offset M`）。
- `[/jobs][jobs/]`：列出正在运行的工作。
- `[/wait]job_id[wait/]`：等后台任务做完再继续这一轮。
- `[/skill]skill_name [args][skill/]`：使用一个技能。

读后台任务的命令叫 `read_job`，因为 `read` 已经是读文件的工具。

Agent 用这些命令读取流式传输的工具输出、查询没记住的文档，以及和自己的后台工作同步。

<a id="用户命令"></a>

## 你可以用的命令

在终端的输入框里输入。最常用的（[完整列表](../reference/builtins.md)）：

| 命令 | 别名 | 做什么 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出所有命令 |
| `/status` | `/info` | 模型、消息、工具、工作和压缩的状态 |
| `/clear` | | 清除对话 |
| `/model [name]` | `/llm` | 列出或更换模型 |
| `/model pictures [name]` | | 列出或更换[画图的模型](models-and-keys.md#画图的模型) |
| `/compact` | | 现在就压缩 |
| `/regen` | `/regenerate`, `/retry` | 重新生成上一次的回答 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 看插件，打开或关掉 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 看技能，打开或关掉 |
| `/<skill-name> [args]` | （无） | 使用一个打开的技能 |
| `/exit` | `/quit`, `/q` | 结束 |

也可以加上自己的命令：写在[包](packages.md)（`kohaku.yaml` 的 `user_commands:`）或[插件](plugins.md)（`contribute_user_commands`）里。

有好几个供应商时，`/model` 最好连供应商一起写，例如 `codex/gpt-6.2-sol` 或 `openai/gpt-6.2-sol`。

## 输入与输出

```yaml
input:
  type: cli                  # 或：cli_nonblocking、tui、none、custom、package
  prompt: "> "               # 终端的提示符号；默认是生物的名称
  exit_commands: ["exit", "quit"]

output:
  type: stdout               # 或：stdout_prefixed、console_tts、dummy_tts、tui、custom、package
  named_outputs:
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

`named_outputs` 让工具或子代理把内容送到特定的地方，例如 Discord、语音或文件。见[概念：输出](../concepts/modules/output.md)。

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

生物也会得到你在设置里加入的服务器（`kt config mcp`）；`name` 相同时用这里的。见 [MCP](mcp.md)。

## 压缩

```yaml
compact:
  enabled: true
  threshold: 0.8             # 用到 max_tokens 的这个比例时开始
  target: 0.5                # 压缩到这个比例
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna  # 写摘要的模型；`inherit` 是用生物自己的
```

压缩在后台进行，生物照常工作。见[会话](sessions.md)和[概念：历史与压缩](../concepts/modules/history-and-compaction.md)。

## 插件

只给这只生物加上插件：

<!-- kt-docs: not run: a package of your own -->
```yaml
plugins:
  - name: tool_timer
    type: custom
    module: ./plugins/tool_timer.py
    class: ToolTimer
  - name: project_rules
    type: package             # 来自已安装的包
```

见[插件](plugins.md)。

<a id="封装生物给别人用"></a>

## 给别人用

把生物的文件夹放进一个包：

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

装在自己的电脑上（可以继续修改），或用 git 发布：

```bash
kt install ./my-creatures -e
# 然后：
kt run @my-creatures/creatures/my-agent
```

推上 git 之后，别人就能用 `kt install <url>` 安装。完整的做法见[包](packages.md)。

## 疑难排解

- **模型写了工具调用，但没有运行。** 检查 `tool_format`。用 `native` 时，供应商要支持工具调用。
- **提示词里有两份工具列表。** 你在 `system.md` 里也写了一份。删掉它，KT 会自己加上。
- **原来的设置不见了。** 单一的值会换成你写的。列表会加在一起，除非你写了 `no_inherit`。
- **找不到 `base_config: "@pkg/..."`。** 用 `kt list` 看包装了没有。它们在 `~/.kohakuterrarium/packages/`。

## 延伸阅读

- [配置文件](configuration.md)：依要做的事整理的写法。
- [自定义模块](custom-modules.md)：自己写工具、输入、输出、触发器和子代理。
- [插件](plugins.md)：不改原来的代码，加上新的行为。
- [包](packages.md)：分享生物。
- [配置文件参考](../reference/configuration.md)：每个字段。
