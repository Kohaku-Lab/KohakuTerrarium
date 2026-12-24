---
title: 撰写生物
summary: 提示词设计、工具与子代理选择、LLM 配置文件选用，以及把生物发布为可重用包。
tags:
  - guides
  - creature
  - authoring
---

# 生物

给想要撰写、自定义或封装独立 agent 的读者。

**生物**是一个自包含的 agent：拥有自己的控制器、工具、子代理、触发器、提示词与 I/O。一只生物可以独立运行（`kt run path/to/creature`）、继承自另一只生物，或封装在包中发布。它永远不会知道自己是否身处某个生态瓶中。

概念预习：[什么是 agent](../concepts/foundations/what-is-an-agent.md)、[组合 agent](../concepts/foundations/composing-an-agent.md)、[模块索引](../concepts/modules/README.md)。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 命令行 |
|---|---|---|---|
| 做一只新生物 | **Studio** → **新建** → **一个生物** | | `kt setup --start own`，或一个有 `config.yaml` 的文件夹 |
| 改它的提示词、工具与插件 | **Studio** → 那只生物 | | 文字编辑器；包里的用 `kt edit @<package>/creatures/<name>` |
| 启动它 | **新会话** → **由配置** | 在会话里 `/spawn <文件夹>` | `kt-ui <文件夹>` |
| 只改运行中的这一只 | 会话的**设置** | 全屏（`ctrl+t`）的设置（`alt+5`）的 **这个会话** 部分 | |

## 结构

一只生物存在于一个文件夹中：

```
creatures/my-agent/
  config.yaml            # 必填
  prompts/
    system.md            # 由 system_prompt_file 引用
    context.md           # 由 prompt_context_files 引用
  tools/                 # 可选的自定义工具模块 (惯例)
  subagents/             # 可选的自定义子代理设置 (惯例)
  memory/                # 可选的文字 / Markdown 记忆文件 (惯例)
```

查找顺序为：`config.yaml` → `config.yml` → `config.json` → `config.toml`。环境变量插值（`${VAR}` 或 `${VAR:default}`）可在 YAML 任意位置使用。子文件夹名称只是惯例：loader 会依每个 `module:` 路径相对于代理文件夹解析，但并不会自动扫 `tools/` 或 `subagents/`。

### 最小设置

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

每个字段都对应到 `AgentConfig` dataclass。任务导向索引请见[设置](configuration.md)；完整字段请见 [reference/configuration](../reference/configuration.md)。

## 继承

可将既有生物作为基底重用：

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: high
tools:
  - name: my_tool          # 新工具，会附加进去
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

规则：所有字段都遵循同一套统一模型：

- **纯量**：子层覆盖父层。
- **字典**（`controller`、`input`、`output`、`history`、`compact`……）：浅层合并。
- **以识别键为准的列表**（`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`）：依 `name` 做 union。若名称冲突，**子层胜出**，并原地取代基底项目。没有 `name` 的项目则直接串接。
- **提示词文件**：`system_prompt_file` 会沿着继承链串接；行内 `system_prompt` 最后附加。
- `base_config` 可解析 `@pkg/...`、`creatures/<name>`（往上寻找项目根目录），或相对路径。

有两个命令可用来退出默认继承：

```yaml
# 1. 完全丢弃某个继承字段，然后从头定义
no_inherit: [tools, plugins]
tools:
  - { name: read, type: builtin }

# 2. 取代整条继承来的提示词链（是
#    no_inherit: [system_prompt, system_prompt_file] 的语法糖）
prompt_mode: replace
system_prompt_file: prompts/brand_new.md
```

### 何时使用 `prompt_mode: replace`

这对**生态瓶中的生物**特别有用：它们可能继承同一个基底 persona，但需要完全不同的语气。

```yaml
# 生态瓶中的生物，把 OOTB 生物重新用途化为团队专家
creatures:
  - name: reviewer
    base_config: "@kt-biome/creatures/swe"
    prompt_mode: replace
    system_prompt: |
      You are the team's lead reviewer. Speak only to approve or reject, with one-line reasoning.
```

默认值（`prompt_mode: concat`）适合用在：你想扩展基底提示词，而不是取代它，尤其当它代表的是某种通用契约时。

### 覆盖与扩展列表项目

以 `name` 发生冲突时，子层项目会胜出：

```yaml
base_config: "@kt-biome/creatures/general"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

子层的 `bash` 会原地取代基底的 `bash`；其他继承来的工具则会保留。

## 提示词文件

请将 system prompt 放在 Markdown 中。里面只放**人格与指引**；工具栏表、调用语法与完整工具文档都会自动聚合。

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

在 `system.md` 中：

```
## Style guide
{{ style_guide }}

## Today
{{ today }}
```

KT 会自动加上生物需要知道的事：它的工具、运行方式与工作文件夹。请不要自行重复这些内容。KT 不会读取 `AGENTS.md` 或 `CLAUDE.md`；需要时请开启 kt-biome 的 `context_files` 插件。

## 提示词里放多少工具说明

- `tool_doc_mode: standard`（默认）：模型看到每个工具的名称、一行说明与参数 schema；需要时由控制器用 `info` 工具加载完整文档。
- `tool_doc_mode: full`：每个工具的用法都先放进提示词（提示词较大，来回较少）。只想对一个工具这样做时，在那个 `tools:` 条目写 `doc_mode: full`。

除非你要把每个工具的说明都写在提示词里，否则用 `standard`。

程序性的 skill 和工具文档是分开的。找到的包 skill 默认停用，由生物用 `skills:` 打开；提示词只得到一份有字节上限的 skill 索引，不会放入每份 `SKILL.md` 的全文。

skill 是一个放着 `SKILL.md` 的文件夹：两行 `---` 之间写 `name` 和 `description`，接着是正文。模型靠 `description` 决定要不要用，所以什么时候该用要写在那里。skill 可以放在生物的 `prompts/skills/`、项目或用户的 [skill 文件夹](configuration.md#怎么选择生物会扫描哪些-skill-目录)，或包里（[例子](../tutorials/first-package.md#第-5-步技能)）。

用 `skill`、`info` 或 `/<skill-name>` 加载从文件读取的 skill 时，会附上它的绝对目录。它附带的参考资料、脚本与素材以那个目录为准，工具调用请用绝对路径。明确写出的项目相对路径仍指项目；加载 skill 不会改变工作目录。`/skill show <name>` 显示同样的说明。附带文件只在需要时读取。

`skill` 工具也能不加载内文就找 skill。`skill()` 浏览已启用且模型看得到的 skill；`skill(query="...")` 要求每个以空白分开的字都出现在完整名称或说明里（不分大小写，名称完全相同的排最前）。隐藏与停用的 skill 不列出；每个条目一行，完整名称加上截短的说明，并附总数与下一页的调用；`offset`（默认 0）与 `limit`（默认 10，最多 50）分页。加上 `name` 与选用的 `arguments` 就是使用一个 skill。提示词里的索引放不下时，会提示改用浏览与搜索。

`paths` 条件符合的 skill 还会在用户的消息旁边加入一段关于工作文件夹的简短提示。模型只收到一次：上下文里还有同样的提示时，不会再加入。

### 技能的按语言描述

`SKILL.md` 的 front matter 可用 `description_i18n` 提供按界面语言的描述（键为界面 locale，例如 `zh-CN`、`zh-TW`）：

```yaml
---
name: review
description: Review the change
description_i18n:
  zh-CN: 审查改动
  zh-TW: 審查改動
---
```

`/` 菜单按当前界面语言挑选项目；该语言缺少（或整个字段缺少）时退回 `description`。任意字符串 locale 键都会保留；格式不正确的值（`description_i18n` 不是映射、值不是字符串、空键或空值）会被忽略。此字段只由命令列表（command inventory）返回：技能索引与模型看到的内容仍使用 `description`。

## 工具格式

它控制 LLM 输出工具调用（以及框架命令调用）时所用的语法。这会同时影响 parser 与 system prompt 中的 framework-hints 块。

以下是 `bash` 调用、`command=ls` 的具体例子：

- `bracket`：以 `[/name]` 开始、`[name/]` 结束，参数用 `@@key=value` 行表示：
  ```
  [/bash]
  @@command=ls
  [bash/]
  ```
- `xml`：标准的带属性标签形式：
  ```
  <bash command="ls"></bash>
  ```
- `native`（默认）：供应商原生 function calling（OpenAI / Anthropic tool use）。LLM 不输出文字块，而由 API 以结构化方式携带调用。
- dict：自定义分隔符（见 [configuration reference：`tool_format`](../reference/configuration.md)）。

三种格式可以互换，选择最适合你模型的即可。`native` 在主流供应商上通常最稳定；`bracket` 则几乎到处都能用，包括本机模型。

## 工具与子代理

```yaml
tools:
  - read                              # 简写 = 内置
  - bash
  - name: my_tool                     # 自定义 / 包工具
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
  - name: web_search
    options:
      backend: duckduckgo
  # 把通用触发器暴露成 setup 工具：LLM 可以在运行中调用这个
  # 工具名称来安装它。框架用 `CallableTriggerTool` 包装触发器
  # 类；说明前面会加上「**Trigger**: 」，让 LLM 知道这是安装
  # 长期存在的东西，而不是立即做一件事。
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

可安装的触发器由每只生物自己打开：没有任何 `type: trigger` 项目的生物，无法在运行中安装触发器。每个通用 `BaseTrigger` 子类都声明自己的 `setup_tool_name`（例如 `add_timer`）、`setup_description` 与 `setup_param_schema`。要自己写，见[自定义模块](custom-modules.md)的触发器一节。

完整的工具与子代理目录见 [reference/builtins](../reference/builtins.md)；自己写见[自定义模块](custom-modules.md)。

供应商有原生工具时，有些工具不列在这里也会出现。例如使用 Codex 的生物会自动得到 `image_gen`，除非用 `disable_provider_tools` 关掉。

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

内置类型：`timer`、`context`、`channel`、`custom`、`package`。需要时钟对齐的 scheduler 时，请改用 `add_schedule` setup 工具 (见 [工具与子代理](#工具与子代理))。模块文档：[concepts/modules/trigger](../concepts/modules/trigger.md)。

## 启动触发器

会在生物启动时触发一次：

```yaml
startup_trigger:
  prompt: "Review the project status and plan today's work."
```

## 终止条件

```yaml
termination:
  max_turns: 20
  max_duration: 300          # 秒
  idle_timeout: 60           # 只在等待的秒数
  keywords: ["DONE", "SHUTDOWN"]
```

只要任一条件达成，代理就会停止。`keywords` 会对控制器输出做子字符串比对。

如果要的不是停止条件，而是父代理与子代理共享的轮次上限，在生物上用 `max_iterations`，在子代理上用 `budget_*` 选项。

## Session key

在同一个程序里用 `Agent.build` 创建的生物，写了同一个 `session_key` 就共用同一个 `Session`（memory 笔记 + 频道）：

```yaml
session_key: shared_workspace
```

没有设置时，生物用自己的 `Session`；`kt run`、网页与应用里的生物不论设置什么，一律用自己的。在生态瓶中，每只生物都有自己的私有 `Session` 与共享 `Environment`；见 [concepts/modules/session-and-environment](../concepts/modules/session-and-environment.md)。

## 框架命令

控制器可以输出内嵌命令直接与框架沟通（不需工具来回）。这些命令写在提示词的 framework-hints 块。

它们存在于文本形式的 `tool_format`（bracket、XML），与它共享语法；`native` 的生物改用 `info` 与 `skill` 工具。以下是 bracket 例子，占位处以裸识别字表示：

- `[/info]tool_or_subagent[info/]`：需要时加载完整文档。
- `[/read_job]job_id[read_job/]`：读取后台作业的输出（内文接受 `--lines N` 与 `--offset M`）。
- `[/jobs][jobs/]`：列出运行中的作业与其 ID。
- `[/wait]job_id[wait/]`：这一轮等到后台作业完成。
- `[/skill]skill_name [args][skill/]`：明确使用一个 skill。

命令名称与工具名称共享同一个命名空间；读取作业输出的命令叫 `read_job`，就是为了不和读文件工具 `read` 冲突。

代理用这些命令读取流式传输的工具输出、查询没记住的文档，以及和自己的后台工作同步。

## 用户命令

由**用户**在 CLI/TUI 提示字符输入的斜线命令。最常用的（[全部](../reference/builtins.md)）：

| 命令 | 别名 | 效果 |
|---|---|---|
| `/help` | `/h`, `/?` | 列出命令 |
| `/status` | `/info` | 模型、消息、工具、作业、压缩状态 |
| `/clear` | | 清除对话 |
| `/model [name]` | `/llm` | 列出或切换 LLM 配置文件 |
| `/compact` | | 手动压缩 |
| `/regen` | `/regenerate`, `/retry` | 重新运行上一轮 assistant 响应 |
| `/plugin [list\|enable\|disable\|toggle] [name]` | `/plugins` | 管理生命周期插件 |
| `/skill [list\|enable\|disable\|toggle\|show] [name]` | `/skills` | 管理 skill |
| `/<skill-name> [args]` | （无） | 用户直接使用一个已启用的 skill |
| `/exit` | `/quit`, `/q` | 正常结束 |

自己的命令来自[包](packages.md)（`kohaku.yaml` 的 `user_commands:`）或[插件](plugins.md)（`contribute_user_commands`）。

`/model` 接受带供应商的名称，例如 `codex/gpt-6.2-sol` 或 `openai/gpt-6.2-sol`；设置了多个供应商时，这样写最明确。

## 输入与输出

```yaml
input:
  type: cli                  # 或：cli_nonblocking、tui、none、custom、package
  prompt: "> "               # 纯文本终端；默认是 creature 的名字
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

`named_outputs` 让工具或子代理能路由到特定输出端（例如 Discord webhook、TTS、文件）。详见 [concepts/modules/output](../concepts/modules/output.md)。

## 每只生物的 MCP server

```yaml
mcp_servers:
  - name: sqlite
    transport: stdio
    command: mcp-server-sqlite
    args: ["/var/db/my.db"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
```

生物也会得到你设置里的服务器（`kt config mcp`）；这里同样 `name` 的条目优先。控制器通过 meta-tool（`mcp_list`、`mcp_call`）使用 MCP 工具。完整说明见 [MCP](mcp.md)。

## 压缩

```yaml
compact:
  enabled: true
  threshold: 0.8             # 达到 max_tokens 的这个比例时触发
  target: 0.5                # 压缩后的目标
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna  # 摘要用的模型；`inherit` 是它自己的模型
```

压缩在后台运行，不会挡住控制器。见[会话](sessions.md)与 [concepts/modules/history-and-compaction](../concepts/modules/history-and-compaction.md)。

## 插件

只为这只生物加上插件：

```yaml
plugins:
  - name: tool_timer
    type: custom
    module: ./plugins/tool_timer.py
    class: ToolTimer
  - name: project_rules
    type: package             # 来自已安装包的 manifest
```

见[插件](plugins.md)。

## 封装生物给别人用

把生物文件夹放进一个包：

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

安装在本机（可编辑），或用 git 发布：

```bash
kt install ./my-creatures -e
# 然后：
kt run @my-creatures/creatures/my-agent
```

把仓库推上 git 之后，任何人都能 `kt install <url>`。完整流程见[包](packages.md)。

## 疑难排解

- **代理不理会工具调用语法。** 检查 `tool_format`。设成 `native` 时，底层供应商必须支持。
- **system prompt 里有两份工具栏表。** 你在 `system.md` 里写了一份。删掉它；聚合器会自动加入。
- **继承后子层盖掉了全部。** 纯量就是这样。要保留父层的列表，就不要在子层重新声明。
- **`base_config: "@pkg/..."` 找不到。** 用 `kt list` 确认包已安装；包参照位于 `~/.kohakuterrarium/packages/`。

## 延伸阅读

- [设置](configuration.md)：依任务整理的做法。
- [自定义模块](custom-modules.md)：自己写工具、输入、输出、触发器与子代理。
- [插件](plugins.md)：不 fork 模块就能加上行为。
- [包](packages.md)：发布生物给别人用。
- [Reference / configuration](../reference/configuration.md)：每个字段。
