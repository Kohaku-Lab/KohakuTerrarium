---
title: 配置
summary: 生物、生态瓶、LLM profile、MCP server、压缩、插件、输出接线的每一个字段。
tags:
  - reference
  - config
---

# 配置

生物、生态瓶、LLM profile、MCP server、套件 manifest 的所有字段。文件格式：YAML (建议)、JSON、TOML。所有文件都支持加载时的 `${VAR}` / `${VAR:default}` 环境变数插值。

关于生物和生态瓶如何组合的心智模型，请参见 [边界概念](../concepts/boundaries.md)。实际操作示例请参见 [配置指南](../guides/configuration.md) 和 [生物指南](../guides/creatures.md)。

## 路径解析

Config 中引用其他文件或套件的字段时，解析顺序如下：

1. `@<pkg>/<path-inside-pkg>` → `~/.kohakuterrarium/packages/<pkg>/<path-inside-pkg>` (遇到 `<pkg>.link` 会跟着走，给 editable 安装用)。
2. `creatures/<name>` 或类似的 project-relative 形式 → 从当前代理目录往上走到专案根。
3. 其他情况相对于代理目录 (继承情境下则 fallback 到 base config 的目录)。

---

## 生物配置 (`config.yaml`)

由 `kohakuterrarium.core.config.load.load_agent_config` 加载。文件查找顺序：`config.yaml` → `config.yml` → `config.json` → `config.toml`。

### 顶层字段

| 字段 | 型别 | 默认 | 必要 | 说明 |
|---|---|---|---|---|
| `name` | str | （无） | 是 | 生物名称。没设 `session_key` 时就拿来当默认 session key。 |
| `version` | str | `"1.0"` | 否 | 资讯用。 |
| `base_config` | str | `null` | 否 | 要继承的 parent config (`@package/path`、`creatures/<name>`、或相对路径)。 |
| `controller` | dict | `{}` | 否 | LLM/控制器区块。见 [Controller](#controller-区块)。 |
| `system_prompt` | str | `"You are a helpful assistant."` | 否 | 行内 system prompt。 |
| `system_prompt_file` | str | `null` | 否 | Markdown prompt 档路径，相对于代理目录。会沿继承链串接。 |
| `prompt_context_files` | dict[str,str] | `{}` | 否 | Jinja 变数 → 文件路径；prompt 渲染时读进来插入。 |
| `tool_doc_mode` | str | `"dynamic"` | 否 | `brief` (只有名称与描述，首次使用前需 `info`)、`standard` (再加完整参数 schema) 或 `full` (内联使用层文件)。单一工具可用 `tools:` 项目的 `doc_mode` 覆写。 |
| `background_jobs` | bool | `true` | 否 | `false` 时所有工具和子代理调用都在前台执行：工具 schema 不再提供 `run_in_background`，传入也会被忽略，提示词也不再提及后台作业。由用户移到后台的调用（从界面操作，或在调用执行期间发送消息）不受影响。 |
| `mcp_tool_listing` | str | `"compact"` | 否 | MCP 启动 prompt 清单：`compact`（有界服务器名称 + instructions 首个非空行摘要 + 发现指引；细节用 `mcp_list`）或 `full`（旧版完整列出 server / 工具 / 参数）。与 `tool_doc_mode` 独立。 |
| `include_tools_in_prompt` | bool | `true` | 否 | 是否纳入自动生成的工具清单。 |
| `include_hints_in_prompt` | bool | `true` | 否 | 是否纳入框架提示 (工具调用语法、`info` / `read_job` / `jobs` / `wait` 指令范例)。 |
| `max_messages` | int | `0` | 否 | 对话上限。`0` = 无上限。 |
| `ephemeral` | bool | `false` | 否 | 每回合后清空对话 (group-chat 模式)。 |
| `session_key` | str | `null` | 否 | 覆盖默认 session key (原本是 `name`)。 |
| `input` | dict | `{}` | 否 | Input 模组配置。见 [Input](#input)。 |
| `output` | dict | `{}` | 否 | Output 模组配置。见 [Output](#output)。 |
| `tools` | list | `[]` | 否 | 工具条目。见 [工具](#工具)。 |
| `subagents` | list | `[]` | 否 | 子代理条目。见 [子代理](#子代理)。 |
| `triggers` | list | `[]` | 否 | trigger条目。见 [trigger](#trigger)。 |
| `compact` | dict | `null` | 否 | 压缩配置。见 [压缩](#压缩)。 |
| `startup_trigger` | dict | `null` | 否 | 启动时触发一次的trigger。`{prompt: "..."}`。 |
| `termination` | dict | `null` | 否 | 终止条件。见 [终止](#终止)。 |
| `sanitize_orphan_tool_calls` | bool | `true` | 否 | 发送历史给 provider 前，移除孤立的 tool-call / tool-result 片段。 |
| `pwd_guard` | str | `"warn"` | 否 | 工作目录之外的文件访问：`warn` (放行；第一次用到某个路径时，结果会注明)、`block` (一律拒绝) 或 `off` (不检查)。工作目录只是默认位置，不是沙箱；需要真正的能力限制请用 `sandbox` 插件。 |
| `tool_format` | str \| dict | `"bracket"` | 否 | `bracket`、`xml`、`native`，或自定义 dict 格式。`native` 需要所配置的 LLM provider 支持结构化 tool calling。 |
| `mcp_servers` | list | `[]` | 否 | 每只代理的 MCP server。见 [MCP server](#生物-config-里的-mcp-server)。 |
| `plugins` | list | `[]` | 否 | Lifecycle 插件。见 [插件](#插件)。 |
| `no_inherit` | list[str] | `[]` | 否 | 改成 **替换** 而非合并的 key。例如 `[tools, subagents]`。 |
| `memory` | bool \| dict | `true` | 否 | `false` 不带 [`memory`](builtins.md) 工具；`{enabled: false}` 意思相同。`folder` 决定谁共用保留的笔记：`project`（默认，同一个项目文件夹的所有会话）、`creature`（这只生物的所有会话），或一个文件夹的路径（相对于生物的文件夹）。 |
| `history` | dict | `{}` | 否 | 会话历史的搜索：`history.embedding.{provider,model}`。见 [历史搜索](#历史搜索)。 |
| `spawn` | dict | `{}` | 否 | 生物下面可以活着多少生物：`first`、`ratio`、`limit`。见 [生成上限](#生成上限)。 |
| `output_wiring` | list | `[]` | 否 | 每只生物的回合输出自动路由。见 [输出接线](#输出接线)。 |

### Controller 区块

为了向后兼容，下列字段也可以放在顶层。

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `llm` | str | `""` | `~/.kohakuterrarium/llm_profiles.yaml` 里的 profile 参照 (例如 `codex/gpt-6-sol`、`anthropic/claude-opus-4.7`)。可以挂行内 variation 选择器，例如 `anthropic/claude-opus-4.7@reasoning=xhigh`。 |
| `model` | str | `""` | 没设 `llm` 时用的行内 model id。也接受 `name@group=option` 选择器。 |
| `provider` | str | `""` | 当 `model` 被设且同一个 model id 绑到多个 backend 时 (例如 `openai` 与 `openrouter`) 用来区分。 |
| `variation_selections` | dict[str,str] | `{}` | 每个 group 的 variation 覆盖，形如 `{group_name: option_name}`。见 [Variation 选择器](#variation-选择器)。 |
| `variation` | str | `""` | 单一 option 选择的简写；会在 preset 的 groups 里解析。 |
| `auth_mode` | str | `""` | 空 (自动)、`codex-oauth` 等。 |
| `api_key_env` | str | `""` | 装 key 的环境变数。 |
| `base_url` | str | `""` | 覆盖 endpoint URL。 |
| `temperature` | float | `0.7` | Sampling temperature。 |
| `max_tokens` | int \| null | `null` | 会映射到解析后 profile 的 `max_output` (每回应的输出上限)，而不是 `max_context` (总窗口)。 |
| `reasoning_effort` | str | `"medium"` | `none`、`minimal`、`low`、`medium`、`high`、`xhigh`。Codex 直接读取；其他 provider 请用 `extra_body` (见 [Provider 专属 `extra_body` 说明](#provider-专属-extra_body-说明))。 |
| `service_tier` | str | `null` | `priority`、`flex`。 |
| `extra_body` | dict | `{}` | 与解析后 preset 的 `extra_body` 做深度合并 (preset 里可能已带有 variation patch)。 |
| `tool_doc_mode`、`include_tools_in_prompt`、`include_hints_in_prompt`、`max_messages`、`ephemeral`、`tool_format` | | | 对映顶层同名字段。 |

每回合解析顺序 (见 `llm/profiles/resolve.py:resolve_controller_llm`)：

1. CLI 旗标 `--llm` 优先于 YAML 的 `controller.llm`。
2. 否则使用 `controller.llm` (preset 名称 + 可选的 `@group=option` 选择器)。
3. 否则使用 `controller.model`，依 model id 比对内置与使用者 preset registry。`controller.provider` 用来消解跨 backend 的碰撞；也会解析出 `name@group=option` 选择器。
4. 若 `llm` 与 `model` 都没设，fall back 到 `llm_profiles.yaml` 的 `default_model`。
5. Profile 解析完毕后，控制器的 `temperature`、`reasoning_effort`、`service_tier`、`max_tokens` (重映射到 `max_output`) 与 `extra_body` 会再叠加上去。`extra_body` 做深度合并，其他每个覆盖都是标量替换。

### Variation 选择器

一个 preset 可以暴露 **variation groups**，即两层的 `{group_name: {option_name: patch}}` dict，让单一 preset 同时服务多个旋钮 (reasoning effort、speed、thinking level) 而不必重复条目。选择的方式可以写在 preset 参照字符串里，或通过 controller 上的显式 dict 字段指定。

简写形式 (可用于 `--llm`、`controller.llm`、`controller.model`)：

```text
anthropic/claude-opus-4.7@reasoning=xhigh                 # 一个 group = option
codex/gpt-6-sol@reasoning=xhigh,speed=fast      # 多个 group，逗号分隔
anthropic/claude-opus-4.7@xhigh                           # 裸 option；自动解析到
                                                # 唯一匹配的 group
                                                # (有歧义时会失败)
```

显式形式 (在 config 里组装选择器时较建议)：

```yaml
controller:
  llm: anthropic/claude-opus-4.7
  variation_selections:
    reasoning: xhigh
  # 或者单一 option 简写：
  variation: xhigh
```

规则：

- 裸简写形式 (`@xhigh`) 若同时有超过一个 group 匹配该 option，会被拒绝，请用 `@group=option` 消解歧义。
- 未知的 group 或 option 会在解析时报错。
- Variation patch 只能写到这几个根：`temperature`、`reasoning_effort`、`service_tier`、`max_context`、`max_output`、`extra_body`。其他一律拒绝。
- 不同 group 在同一个点分路径上的碰撞会报错：两个选择不能同时宣告 `extra_body.reasoning.effort`。

`context=<大小>` 对所有 preset 都可用，不需要 group。它设置 `max_context`，即 KT 压缩历史所依据的预算；它不会发送给 provider。大小可以是整数 token 数，或 `<n>k` / `<n>m` (不区分大小写，`k` = 1,000，`m` = 1,000,000，结果为整数时可以带小数：`1.5m`)。它可以和其他 group 组合：

```text
codex/gpt-6.1-sol@reasoning=high,context=500k
codex/gpt-6.1-sol@context=500000                # 同一个预算
```

标准标识符用最短形式写大小 (`context=500k`、`context=1m`)，所以保存的选择器会解析回同一个数字。每个 option 都只设置 `max_context` 的 `context` group (旧的 `200k` / `1m` 写法，有些包仍在使用) 按这个数字选择处理：它不再作为 group 列出，`context_window` 默认取最大的 option，名字不是大小的 option (`long`) 仍解析到它的数字。option 还修改其他字段的 `context` group 保留它的命名 option；其他值按大小解析。Preset 带有一个仅供参考的 `context_window` (KT 已知的模型窗口大小)。它不限制任何值：UI 用它在 `max_context` 更大时给出提示。

每个 preset 的 groups 与 options 目录请见 [builtins.md 的 Variation groups 一节](builtins.md#variation-groups)。

### Provider 专属 `extra_body` 说明

`extra_body` 会深度合并进 JSON 请求体。每个 provider 读取 reasoning/effort 旋钮的路径都不同，请设定该 provider 实际会理睬的那一个：

| Provider | 标准路径 | 说明 |
|---|---|---|
| Codex (ChatGPT-OAuth) | 顶层 `reasoning_effort`、`service_tier` | GPT-6 Sol 档位：`low\|medium\|high\|xhigh\|max`。Fast 模式：使用 `codex/gpt-6-sol` 的 `speed=fast` variation，它会映射到 `service_tier: priority`。直接设 `service_tier: fast` 会被 OpenAI API 拒绝。 |
| OpenAI direct (`-api` preset) | `extra_body.reasoning.effort` | 全量级 `none\|low\|medium\|high\|xhigh`。 |
| OpenRouter (`-or` preset) | `extra_body.reasoning.effort` | 统一量级 `minimal\|low\|medium\|high`；`xhigh` 只有少数模型 (Opus 4.7、GPT-5.x) 会认。 |
| Anthropic direct | `extra_body.output_config.effort` | Compat endpoint 会默默丢掉顶层的 `reasoning_effort` / `service_tier`。Opus 4.7、Sonnet 5、Haiku 5.5 起的所有 Claude preset：`low\|medium\|high\|xhigh\|max`。Haiku 4.5 使用较旧的 `thinking.budget_tokens`。 |
| Gemini direct | `extra_body.google.thinking_config.thinking_level` | `LOW\|MEDIUM\|HIGH` (Pro) 或 `MINIMAL\|LOW\|MEDIUM\|HIGH` (Flash / Flash-Lite)。 |

Anthropic-via-OpenRouter (`claude-*-or`) preset 出厂就带有 `extra_body.cache_control: {type: ephemeral}`；你写在 `controller.extra_body` 的行内设定会深度合并在它上面，可以关掉或替换。

原生 Anthropic provider 默认请求五分钟的提示缓存。设置 `extra_body.prompt_cache_ttl: 1h`，或在直连 Anthropic 的 preset 上选择 `cache=1h`（例如 `claude-opus-5.6@cache=1h`），即可改为请求一小时的缓存。一小时缓存的写入计费比五分钟的高，所以适合经常闲置超过五分钟后才继续的生物，不适合连续调用的生物。

各个 Claude 模型接受的设置不同，原生 provider 会按模型调整请求：

- Opus 4.7、Sonnet 5、Haiku 5.5 及之后的版本，以及 Fable 和 Mythos，不会收到 `temperature`、`top_p`、`top_k`。
- 模型不接受的 `thinking.type` 会改以 `adaptive` 发送。Opus 5.5、Opus 5.6、Sonnet 5.6、Fable 和 Mythos 无法关闭 thinking（`disabled`、`between_tools`）；没有设置 `output_config.effort` 时，effort 会改为 `low`。Preset 本身会设置它，所以请同时选择 `@reasoning=low`。

无论使用哪个 provider，只要模型或内容过滤器拒绝请求，或整个输出上限都用在 thinking 上，该轮就会以 `UnusableResponseError` 结束。使用 Claude 时，输出始终不符合通过 `extra_body` 设置的 schema 也是如此。这类响应里的原生工具调用一律不会执行，请求也不会重发。被拒绝的请求再发一次通常还是会被拒绝，请编辑消息或改用其他模型。除了原生 Anthropic provider，在拒绝之前已收到的文字会保留在对话中。使用文本 `tool_format` 时，在那之前已完整输出的调用已经开始执行。

只有文档中列明的值才算拒绝：`finish_reason: content_filter`、`refusal` 消息或内容部分、Responses 的 `incomplete` 状态且原因为 `content_filter`，以及 OpenAI、Azure OpenAI 或 OpenRouter 的政策类错误码。`finish_reason` 未知的回答会照常使用。

### Input

Dict 字段：`{type, module?, class?, options?, ...型别专属 key}`。

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | `"cli"` | `cli`、`cli_nonblocking`、`tui`、`none`、`custom`、`package`。音频/ASR 输入是 custom/package 模块。 |
| `module` | str | （无） | 给 `custom` (例如 `./custom/input.py`) 或 `package` (例如 `pkg.mod`) 用。 |
| `class` | str | （无） | 要 instantiate 的类别。YAML key 是 `class`；loader 会把它存在 dataclass 的 `class_name` 属性上。 |
| `options` | dict | `{}` | 模组专属选项。 |
| `prompt` | str | `"> "` | CLI prompt (只适用于纯 `cli` input，Rich CLI 与 TUI 会忽略)。 |
| `exit_commands` | list[str] | `[]` | 触发离开的字符串。 |

### Output

支持一个默认输出，并可通过 `named_outputs` 配置旁路输出（例如 Discord webhook）。

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | `"stdout"` | `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`、`custom`、`package`。 |
| `module` | str | （无） | `custom`/`package` 输出模块用。 |
| `class` | str | （无） | 要 instantiate 的类别。YAML key 是 `class`；loader 会把它存在 dataclass 的 `class_name` 属性上。 |
| `options` | dict | `{}` | 模组专属选项。 |
| `controller_direct` | bool | — | 没有作用。旧配置中写 `false` 仍可加载，会记录一条警告；文本送到默认输出。 |
| `named_outputs` | dict[str, OutputConfigItem] | `{}` | Named 侧输出。每个 item 结构跟默认相同。 |

### 工具

工具条目列表。每一项可以是 dict，或同名内置工具的简写字符串。

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 工具名 (必填)。对 `type: trigger`，必须与该 trigger 的 `setup_tool_name` 匹配。 |
| `type` | str | `"builtin"` | `builtin`、`trigger`、`custom`、`package`。 |
| `module` | str | （无） | 给 `custom` (例如 `./custom/tools/my_tool.py`) 或 `package` 用。 |
| `class` | str | （无） | `custom`/`package` 时要 instantiate 的类别。YAML key 是 `class`；存在 dataclass 的 `class_name` 属性上。 |
| `doc` | str | （无） | 覆盖 skill 文件档。 |
| `options` | dict | `{}` | 工具专属选项。`bash`、`python` 的 `background_after`（默认 60 秒，0 = 关闭）是没给 `timeout` 的命令转到后台的时间。 |

工具 type：

- `builtin`：依 `name` 在内置工具目录里查。
- `trigger`：把一个通用 trigger 类别暴露成 LLM 可调用的 setup 工具。`name` 必须与该 trigger 的 `setup_tool_name` 匹配。出厂提供的 setup 工具：`add_timer` (TimerTrigger)、`watch_channel` (ChannelTrigger)、`add_schedule` (SchedulerTrigger)。
- `custom` / `package`：加载 `module` + `class` 指定的类别。

简写：

```yaml
tools:
  - bash
  - read
  - write
```

### 子代理

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 子代理识别字。 |
| `type` | str | `"builtin"` | `builtin`、`custom`、`package`。 |
| `module` | str | （无） | 给 `custom`/`package` 用。 |
| `config` | str | （无） | 模组里具名的 config 对象 (例如 `MY_AGENT_CONFIG`)。YAML key 是 `config`；存在 dataclass 的 `config_name` 属性上。 |
| `description` | str | （无） | 父代理 prompt 里用到的描述。 |
| `tools` | list[str] | preset 的值，否则 `[]` | 子代理被允许使用的工具。对内置子代理写 `[]` 表示没有工具。 |
| `can_modify` | bool | preset 的值，否则 `false` | 在父代理的列表中标明这个子代理会改文件。它不限制任何东西，限制靠 `tools`。 |
| `interactive` | bool | `false` | 没有作用。旧配置中写 `true` 仍可加载，会记录一条警告，子代理按普通子代理运行。 |
| `output_to`、`output_module` | str | — | 没有作用。设置了它们的旧配置仍可加载，会记录一条警告；结果交给父生物。 |
| `return_as_context` | bool | `false` | 没有作用。旧配置中写 `true` 仍可加载，会记录一条警告；结果总是交给父生物。 |
| 其他内联字段 | 各异 | 各异 | `system_prompt`、`model`、`timeout`、`max_turns`、`plugins`、`notify_controller_on_background_complete` 等 `SubAgentConfig` 字段，直接写在条目上。 |
| `options` | dict | `{}` | 内联字段的另一个位置。条目上直接写的字段优先。 |

简写：裸字符串会被视为内置子代理名称：

```yaml
subagents:
  - explore
  - critic
```

对内置名称，以及带 `module` 与 `config` 的条目，写出的每个字段会取代 preset 或模块里的同一字段，其余保持不变。`system_prompt` 或 `prompt_file` 取代整段角色文字，`extra_prompt` 或 `extra_prompt_file` 加在它后面；`tools`、`plugins` 这类列表会取代整个列表。留空的字段不改变任何东西；`model:` 留空表示使用父代理的模型。

没有意义的字段会在生物加载时的警告、`kt doctor <creature>` 和 `ValidationReport.warnings` 里写明，包括未知的名称，以及没有任何地方读取的 `temperature`、`stateless: false`、`modifying_tools` 与 `context_mode`。

纯 YAML 内联配置：使用不带 `module`/`config` 的 `type: custom`；条目中未知字段会保留在 `SubAgentConfig.extra`。条目有自己的 prompt、module 或 tools 却没有 `type: custom` 时，严格模式会抛出 `ConfigError`：

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    system_prompt: "Map dependencies and return a compact summary."
    tools: [glob, grep, read, tree]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

检查型 preset `explore`、`critic` 与 `fork` 只使用 `read`、`glob`、`grep` 与 `tree`，预算为 `turn_budget: [12, 0]`、`tool_call_budget: [40, 0]`（只提醒，没有硬限制），没有 `max_turns` 或 `timeout`，也不自动压缩。服务型 preset（`summarize`、`memory_read`、`memory_write`）使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 与 `tool_call_budget: [75, 100]`。见[子代理指南](../guides/sub-agents.md)。

子代理选项字段还包括运行时与共享预算控制：

- `default_plugins: ["auto-compact"]`：展开为 `compact.auto`；当子代理的 `compact:` 需要自动触发时使用。
- `plugins: [{name: budget, options: {...}}]`：统一运行时预算插件。选项包括 `turn_budget: [soft, hard]`、`tool_call_budget: [soft, hard]`，以及可选的 `walltime_budget: [soft, hard]`（秒）。
- `budget_inherit: true`（默认）：如果父级存在共享旧式 iteration budget，子代理会复用它。
- `budget_allocation: N`：子代理得到一份新的独立旧式 `N` turn 预算。
- `budget_inherit: false` 且无 allocation：子代理不使用父级共享旧式预算。

### trigger

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | （无） | `timer`、`context`、`channel`、`custom`、`package`。 |
| `module` | str | （无） | 给 `custom`/`package` 用。 |
| `class` | str | （无） | 要 instantiate 的类别。YAML key 是 `class`；存在 dataclass 的 `class_name` 属性上。 |
| `prompt` | str | （无） | trigger触发时注入的默认 prompt。 |
| `options` | dict | `{}` | trigger专属选项。 |

各型别常见选项：

- `timer`：`interval` (秒)、`immediate` (bool，默认 `false`)。
- `context`：`debounce_ms` (int，默认 `100`)，带 debounce 的 context-update trigger。
- `channel`：`channel` (名称)、`filter_sender` (选用)。

若需要对齐时钟的排程器，请通过 `tools` 条目以 `type: trigger, name: add_schedule` 把 `SchedulerTrigger` 暴露成 LLM 可调用的 setup 工具 (见 [工具](#工具))，而不是写进 `triggers:` 列表。

### 压缩

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `enabled` | bool | `true` | 开启自动压缩；关闭后仍可手动执行 `/compact`。 |
| `max_tokens` | int | profile 默认 | 目标 token 上限。 |
| `threshold` | float | `0.8` | 达到 `max_tokens` 多少比例时启动压缩。 |
| `target` | float | `0.5` | 压缩后的目标比例；预算允许时近期回合仍原样保留。 |
| `keep_recent_turns` | int | `8` | 原样保留的回合数。 |
| `compact_model` | str | 控制器的 model | 摘要用的 LLM 覆盖。 |

### 输出接线

这是框架级路由条目列表。每回合结束时，框架都会构造一个 `creature_output` `TriggerEvent`，直接推送到每个目标生物的事件队列中，完全绕过频道。讨论请参见 [生态瓶指南的输出接线一节](../guides/terrariums.md#输出接线) 和 [模式概念](../concepts/patterns.md)；本节是配置参考。

条目字段：

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `to` | str | （无） | 目标生物名称，或特殊字符串 `"root"`。 |
| `with_content` | bool | `true` | 设 `false` 时，事件 `content` 为空 (只是 metadata ping)。 |
| `prompt` | str \| null | `null` | 接收端 prompt override 的模板。没设时依 `with_content` 用默认模板。 |
| `prompt_format` | `simple` \| `jinja` | `"simple"` | `simple` 用 `str.format_map`；`jinja` 用 `prompt.template` 渲染 (支持条件式 / filter)。 |

模板变数 (两种格式都有)：`source`、`target`、`content`、`turn_index`、`source_event_type`、`with_content`。

来源的回合被插件停止或被中断时，不论用哪个模板，结果后面都会接一行说明，例如 `[Note: the sender did not finish this turn. It was interrupted.]`。正常结束的回合没有这行。

简写形式中，裸字符串等同于 `{to: <str>, with_content: true}`：

```yaml
output_wiring:
  - runner                                   # 简写
  - { to: root, with_content: false }        # lifecycle ping
  - to: analyzer
    prompt: "[From coder] {content}"         # simple (默认)
  - to: critic
    prompt: "{{ source | upper }}: {{ content }}"
    prompt_format: jinja
```

注意：

- 只有生物跑在生态瓶里时才有意义。独立生物设了 `output_wiring` 也不会发出任何东西 (resolver 是Terrarium runtime 挂上去的；独立代理拿到的是 空操作 resolver，只会 log 一次)。
- 未知 / 停掉的目标会被记录日志后跳过；不会向源生物的 turn finalisation 抛出异常。
- 源头的 `_finalize_processing` 会立刻跑完：事件会立刻排进每个目标的队列，不会因为某个接收者慢就把源头卡住。

### 终止

任何非零门槛都会生效。输出含有关键字时，关键字比对会停下代理。

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `max_turns` | int | `0` | |
| `max_tokens` | int | `0` | |
| `max_duration` | float | `0` | 秒，不含等待人回答的时间。 |
| `idle_timeout` | float | `0` | 无事件秒数。 |
| `keywords` | list[str] | `[]` | 区分大小写的 substring 比对。 |

### 生物 config 里的 MCP server

每只代理自己的 MCP server。代理启动时连线。位于 `~/.kohakuterrarium/mcp_servers.yaml` 的全域目录 (由 `kt config mcp` 管理) 使用相同的 schema；代理在各自 config 里宣告自己要用的。

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | Server 识别字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是现代 HTTP MCP 首选；`http`/`sse` 是旧式 SSE alias。 |
| `command` | str | （无） | stdio 执行档。 |
| `args` | list[str] | `[]` | stdio 参数。 |
| `env` | dict[str,str] | `{}` | stdio 环境变数。 |
| `url` | str | （无） | `streamable_http`、`http` 或 `sse` transport 的 URL。 |

### 插件

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 插件识别字。 |
| `type` | str | `"builtin"` | `builtin`、`custom`、`package`。 |
| `module` | str | （无） | 给 `custom` (例如 `./custom/plugins/my.py`) 或 `package` 用。 |
| `class` 或 `class_name` | str | （无） | 要 instantiate 的类别。 |
| `description` | str | （无） | 自由格式 metadata。 |
| `options` | dict | `{}` | 插件专属选项。 |

简写：裸字符串会被解析为套件中的插件名。

### 历史搜索

```yaml
history:
  embedding:
    provider: model2vec       # 或 sentence-transformer、api
    model: "@best"            # preset 别名或 HuggingFace 路径
```

Provider 选项：

- `model2vec` (默认，不用 torch)。
- `sentence-transformer` (torch，质量较高)。

写在 `memory:` 下的 `embedding` 是这个区块的旧位置，读法相同；同一个配置两处都写时以 `history:` 为准；无论写在哪一处，生物自己的配置都优先于它继承的配置。

Preset 别名：`@tiny`、`@base`、`@retrieval`、`@best`、`@multilingual`、`@multilingual-best`、`@science`、`@nomic`、`@gemma`。

### 继承规则

`base_config` 走前面路径解析规则。合并用一套规则套在所有字段上：

- **标量**：子层覆盖。
- **Dict** (`controller`、`input`、`output`、`history`、`compact`…)：浅层合并；子层 key 在顶层覆盖父层。
- **以 identity 为 key 的 list** (`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`)：依 `name` 联集。撞名时 **子层胜出** 并原地替换 base 条目 (保留 base 顺序)。没 `name` 的项目会串接。
- **其他 list**：子层替换父层。
- **Prompt 档**：`system_prompt_file` 沿继承链串接；行内 `system_prompt` 最后附上。

两个可以退出默认行为的指令：

| 指令 | 效果 |
|-----------|--------|
| `no_inherit: [field, …]` | 列出的字段抛弃继承值。对标量、dict、identity list、prompt 链都适用。 |
| `prompt_mode: concat \| replace` | `concat` (默认) 保留继承 prompt 档链 + 行内；`replace` 清空继承 prompt，等同 `no_inherit: [system_prompt, system_prompt_file]`。 |

 **范例。**

覆盖某个继承来的工具但不替换整份清单：

```yaml
base_config: "@kt-biome/creatures/swe"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

清空重来：完全抛弃继承的工具。

```yaml
base_config: "@kt-biome/creatures/general"
no_inherit: [tools]
tools:
  - { name: read, type: builtin }
```

为特殊人格完全替换 prompt：

```yaml
base_config: "@kt-biome/creatures/general"
prompt_mode: replace
system_prompt_file: prompts/niche.md
```

### 文件惯例

```
creatures/<name>/
  config.yaml           # 必要
  prompts/system.md     # 有参照就要存在
  tools/                # 自定义工具模组 (惯例)
  memory/               # context 档 (惯例)
  subagents/            # 自定义子代理 config (惯例)
```

这些子目录名只是惯例。loader 通过 `ModuleLoader` 相对于代理目录解析每个 `module:` 路径；`tools/` 与 `subagents/` 不会被自动扫描，所以每个自定义模组都要在 `config.yaml` 里明确宣告。

### 生成上限

```yaml
spawn:
  first: 16            # 从 0 起的整数，或 unlimited
  ratio: 0.5           # 0 到 1
  limit: 4             # 从 0 起的整数，或 unlimited
```

第 n 代的生物下面可以有 `floor(first * ratio^(n-1))` 只活着的生物，孩子的孩子
也算。特权生物生成的是第 1 代。到 0 时该生物没有 `group_add_node`。

- `first`、`ratio`：这只生物下面整条线的规则。只看一条线最上面那只，也就是不由
  其他生物生成的那只。没写的就用整个 KT 的值。
- `limit`：只给这只生物的数字，取代规则。特权生物没有上限，会忽略它。

整个 KT 的值在设置里 (网页的「生物运行」、`kt ui` 的 Spawned creatures)，也可以用
[`kt config spawn`](cli.md#kt-config-spawn) 改，存在 `~/.kohakuterrarium/spawn.json`：

```json
{ "first": 16, "ratio": 0.5 }
```

被生成的生物，自己的配置只看 `limit`，而且只能降低规则给它的数字。见
[特权节点](../concepts/multi-agent/privileged-node.md#团队可以长多大)。

---

## 节点进程 (`node.json`)

服务器（`kt web`、`kt serve`、`kt app`）可以在自己的进程里运行生物，也可以另开一个进程。
在设置（生物运行 → 生物在哪里运行）、用 [`kt config node`](cli.md#kt-config-node)
或在 `~/.kohakuterrarium/node.json` 里选择：

```json
{ "process": "separate" }
```

- `same`（默认）：一个进程做所有事。
- `separate`：生物卡住自己的进程时页面仍然有反应；那个进程结束时，KT 会重新启动它并打开
  它的会话。每个账号一个进程，各约 115 MB。

服务器在启动时读取；环境变量 `KT_NODE_PROCESS` 优先于文件。Android 上一切都在同一个进程里。
`kt run` 不使用它。进程结束时会发生什么，见
[Serving](../guides/serving.md#让生物在自己的进程里运行)。

---

## 生态瓶配置 (`terrarium.yaml`)

由 `kohakuterrarium.terrarium.config.load_terrarium_config` 加载。

```yaml
terrarium:
  name: str
  max_creatures: int     # 默认 0：不限
  root:                  # 选用：指定图中面向用户的特权节点
    base_config: str     # 或任何 AgentConfig 字段直接行内写
    ...
  creatures:
    - name: str
      base_config: str   # 旧别名：`config:`
      privileged: bool   # 默认 false
      channels:
        listen: [str]
        can_send: [str]
      output_log: bool         # 默认 false
      output_log_size: int     # 默认 100
      ...                      # 任何 AgentConfig 覆盖
  channels:
    <name>:
      description: str
    # 或简写：字符串即为 description
    # <name>: "description"
```

> 所有图频道都是广播：每个监听者都收到每一次 send。旧的 `type:`
> 字段在引擎层被忽略，新 config 应该省略。

> **recipe 不携带任何 Drive 字段。** 一个 `terrarium.yaml` recipe 只是
> 图构建的粘合——生物、频道、接线。它从不配置 Drive 运行时、选择
> 注册项或播种 Drive 记录。Drive 运行时配置是一个显式的 `Terrarium(...)`
> 构造函数参数（被托管的产品从
> [`drive-settings.yaml`](#drive-设置-drive-settingsyaml) 解析它）。因此
> 把同一个 recipe 应用到两个引擎上可能产生不同的 Drive 能力。所有既有
> recipe 在零 Drive 感知下仍逐字节有效。

生态瓶字段摘要：

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 生态瓶名称。 |
| `max_creatures` | int | `0` | 图里最多有多少只生物，超过就拒绝生成。`0`：不限。 |
| `root` | object | `null` | 选用的内联 agent 配置，被提升为图中面向用户的特权节点，带标准的 `report_to_root` 接线。 |
| `creatures` | list | `[]` | 跑在生态瓶里的生物。 |
| `channels` | dict | `{}` | 共享频道宣告。 |

生物条目字段 (也接受任何 AgentConfig 字段直接行内写，例如 `system_prompt_file`、`controller`、`output_wiring` 等等)：

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 生物名称。 |
| `base_config` (或 `config`) | str | （无） | Config 路径 (代理 config)。 |
| `privileged` | bool | `false` | 让这个成员成为[特权节点](../concepts/multi-agent/privileged-node.md)。没有它，成员只能管理自己生成的生物。 |
| `channels.listen` | list[str] | `[]` | 生物消费的频道。 |
| `channels.can_send` | list[str] | `[]` | 生物能发布的频道。特权生物能发布到每一条频道。 |
| `output_log` | bool | `false` | 为每只生物捕获 stdout。 |
| `output_log_size` | int | `100` | 每只生物的 log buffer 最大行数。 |
| `output_wiring` | list | `[]` | 框架层级把这只生物回合结束的输出自动送给其他生物。条目形状见 [输出接线](#输出接线)。 |

频道条目字段：

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `description` | str | `""` | 会写在频道拓朴 prompt 里。 |

所有图频道都是广播：每个监听者都收到每一次 send。旧的 `type:` 键仍会被解析，但在引擎层被忽略；新配置请省略它。

自动创建的频道：

- 每只生物一条以它名字命名的频道（DM 用，透过 `send_channel`）。
- 设了 `root:` 时多一条 `report_to_root` 频道，并把图中其他每只生物
  接线为可送往该频道、只让 root 监听。

Root（面向用户的特权节点）：

- 特权：在整张图上使用[组工具](../concepts/glossary.md#group-tools--组工具)。
- 自动 listen 每一条生物频道、收 `report_to_root`。
- 能在每一条频道上发送，不需要 `can_send`。
- 继承 / 合并规则跟生物相同。

---

## Drive 设置 (`drive-settings.yaml`)

[Drive 运行时](../concepts/multi-agent/drive.md)由显式的 `Terrarium(...)`
构造函数参数（`drive_config` / `drive_registrations` / `drive_store`）
配置。低层引擎从不读任何文件。对于被托管的界面（web、TUI、`kt`、桌面），
**Studio** 拥有一个设置文件并把它解析成那些显式参数：

- 规范路径：`config_dir() / "drive-settings.yaml"`，通常是
  `~/.kohakuterrarium/drive-settings.yaml`（尊重 `KT_CONFIG_DIR`）。它
  **不是** launcher 的 `app-settings.json`。
- 由 `kohakuterrarium.studio.identity.drive_settings.settings` 加载 / 校验。
- 只存可序列化的选择和选项——绝不存活的 Python 对象，也绝不存 Drive
  记录（那些活在 Drive 仓库 / session sidecar 里）。
- **缺失** 的文件解析为运行时 **禁用** 的默认。**格式错误** 的文件抛一个
  类型化校验错误，最后一个有效文件保持不动——一个坏设置绝不会悄悄启用
  代码。

完整 schema（所有字段都可选；省略的字段用下面显示的文档默认值）：

```yaml
schema_version: 1
runtime:
  enabled: false                  # 默认关闭；在变 true 之前什么都不跑
  max_active_per_creature: 8
  max_pending_per_graph: 100
  max_consecutive_drive_turns: 3
  dispatcher_concurrency: 4
  spec_max_bytes: 16384
  presentation_max_bytes: 8192
  metadata_max_bytes: 4096
  evidence_max_bytes: 16384
  retry:
    max_attempts: 5
    initial_backoff_s: 2.0
    max_backoff_s: 300.0          # 必须 >= initial_backoff_s
    jitter: 0.1                   # 在 [0, 1] 内
  retention:
    terminal_days: 90
    acknowledged_delivery_days: 30
    superseded_delivery_days: 7
    dead_letter_days: 90
    progress_max_count: 500
    progress_max_age_days: 90
registrations:
  generic:                        # 一个注册项以它的稳定 name 为键
    enabled: true
    options: {}
  goal:
    enabled: false                # 已安装 != 已启用（见下）
    options: {}
```

### `runtime` 字段

`runtime` 复用和 `DriveRuntimeConfig` 构造函数参数相同的校验——荒谬的值在
加载时失败，而不是在一个 Drive 已经活跃之后。

| 字段 | 型别 | 默认 | 含义 |
|---|---|---|---|
| `enabled` | bool | `false` | 主开关。`false` = 引擎不拥有 Drive manager、tools、prompt 或分发器。 |
| `max_active_per_creature` | int ≥ 1 | `8` | 每个受指派者并发活跃 Drive 的上限。 |
| `max_pending_per_graph` | int ≥ 1 | `100` | 每个图待投递的背压上限。 |
| `max_consecutive_drive_turns` | int ≥ 1 | `3` | 连续这么多个 Drive 回合后，分发让出一个位置给排队的 user / 频道 / trigger 工作。 |
| `dispatcher_concurrency` | int ≥ 1 | `4` | 并发投递认领的最大数。 |
| `spec_max_bytes` / `presentation_max_bytes` / `metadata_max_bytes` / `evidence_max_bytes` | int ≥ 1 | `16384` / `8192` / `4096` / `16384` | 各载荷字段独立的字节限制。 |
| `retry.max_attempts` | int ≥ 1 | `5` | 死信之前的投递尝试次数。 |
| `retry.initial_backoff_s` / `retry.max_backoff_s` | number ≥ 0 | `2.0` / `300.0` | 指数退避边界（`max` ≥ `initial`）。 |
| `retry.jitter` | number 0–1 | `0.1` | 退避抖动比例。 |
| `retention.terminal_days` | int ≥ 0 | `90` | 一个终态 Drive 在可被退休之前保留的天数。 |
| `retention.acknowledged_delivery_days` | int ≥ 0 | `30` | 已确认投递的保留。 |
| `retention.superseded_delivery_days` | int ≥ 0 | `7` | 被作废投递的保留。 |
| `retention.dead_letter_days` | int ≥ 0 | `90` | 死信的保留。 |
| `retention.progress_max_count` | int ≥ 1 | `500` | 每个 Drive 保留的最大进度记录数。 |
| `retention.progress_max_age_days` | int ≥ 0 | `90` | 保留进度记录的最大年龄。 |

### `registrations`：已安装不等于已启用

`registrations` 下每个键是一个注册项的稳定 **name**，值为
`{ enabled: bool, options: {...} }`。一个注册项必须被 **安装**（由某个包的
[`drive_registrations:`](#套件-manifest-kohakuyaml) manifest 槽位声明，或
直接传给 `Terrarium`）*并且* 在这里启用，它的 `kind` 才能被创建、校验、
投影或调度。仅安装绝不启用任何东西。启用运行时却没有已启用的注册项会被
拒绝。只有已启用的注册项才被 import，也只有它们贡献 prompt 散文。

### 保存不是应用

持久化设置和把它们应用到一个运行中的引擎是 **两个分离的操作**，所以 UI
绝不能把「已为下次启动保存」冒充成「现在正在运行」：

- **保存** 校验并原子写入文件（`save_settings`）。它由一个内容哈希
  `revision` 做乐观并发保护；一次陈旧的写会抛冲突错误，调用者必须重新
  拉取。
- **应用**（`apply_runtime`）是分离的，返回其一：

  | 结果 | 何时 |
  |---|---|
  | `applied_live` | 在一个已启用、tuning 未变的运行时上的一次注册项集变更——被加载、校验并原子替换。 |
  | `restart_required` | 打开或关闭运行时，或改变运行时 tuning——v1 保守边界。文件成为期望的下次启动配置；运行中的引擎不变。 |
  | `rejected` | 设置解析失败（例如一个将无法 import 的已启用注册项）。 |

应用结果同时报告 **期望的** 设置 revision 和 **运行中的** 运行时 revision，
好让各界面诚实地展示期望与运行的对比。禁用一个已持久化的注册项绝不删除
它的 Drive 记录；那些变为不可投递且可检视，直到一个兼容的注册项被恢复
（见 [概念 / Drive：当注册项被禁用](../concepts/multi-agent/drive.md)）。

### 节点定向的设置（Laboratory）

设置作用范围是 **按执行节点 / config home** 的，不是按 recipe，也不是按
生物。在一个 Laboratory 部署里每个 worker 在它自己的 `KT_CONFIG_DIR`
下有自己的 `drive-settings.yaml`，一次设置操作携带一个目标节点，好让它
路由到将运行这些 Drive 的机器；host 也是其中之一。可用性是节点特定的，因为包安装是节点特定的。在 L4 多用户模式里
operator 策略默认共享；每个按用户的引擎收到它的一份全新不可变解析，而它的
Drive 记录保持按用户隔离。

---

## LLM profile (`~/.kohakuterrarium/llm_profiles.yaml`)

```yaml
version: 3
default_model: <preset name>

# 可选：按 subagent 最终名称精确匹配的默认模型 selector。
subagent_models:
  explore: openrouter/mimo-v2.6-pro
  worker: codex/gpt-6-sol

# 可选：group_add_node 的子 creature 默认模型。
# 键是规范化后的 @pkg/...；default 是全局 child 默认。
child_models:
  default: openrouter/mimo-v2.6-pro
  "@kt-biome/creatures/swe": codex/gpt-6-sol

backends:
  <provider-name>:
    backend_type: openai | anthropic | codex  # transport 实现
    base_url: str
    api_key_env: str

presets:
  <preset-name>:
    provider: <backend-name>   # backends 参照或内置
    model: str                 # model id
    max_context: int           # 默认 256000
    max_output: int            # 默认 65536
    temperature: float         # 选用
    reasoning_effort: str      # none | minimal | low | medium | high | xhigh
    service_tier: str          # priority | flex
    extra_body: dict
    variation_groups:          # 选用，见 Variation 选择器
      <group>:
        <option>:
          <dotted.path>: value
```

`backend_type` 规范值为：

- `openai`：OpenAI-compatible `/chat/completions` endpoint。
- `anthropic`：通过官方 `anthropic` Python package 访问 Anthropic-compatible Messages API endpoint (Claude、MiniMax 的 `/anthropic/v1/messages`，以及相容代理)。此 package 须为 1.x 版本。1.x 不再接受 `temperature`、`top_p`、`top_k` 参数，因此 provider 会把它们放进 `extra_body` 送出；对会拒绝这些参数的 Claude 模型 (Opus 4.7 及之后、Sonnet 5 及之后、Fable、Mythos) 则完全不送。
- `codex`：ChatGPT 订阅 Codex OAuth。

旧值 `codex-oauth` 仍然接受并在读取时正规化为 `codex`。

`backend_type: openai` 的后端可用 `api_dialect` 指定网关实际接受的请求格式。预设中的同名字段优先于后端；两者都省略时，沿用原有的 URL 检测。`generic` 明确禁用厂商专用处理；`gemini` 省略会话缓存键、恢复工具调用的思考签名，并将工具返回的图片移到用户消息；`anthropic` 添加提示缓存标记；`opencode-go` 使用 Go 会话路由。它们不会更换客户端或凭据。同一网关服务多种模型时，可以只在 Gemini 预设中设置 `api_dialect: gemini`，其他预设继续继承后端设置。

两个可选的标记说明插件可以怎么在生物旁边使用模型（[插件 hook](plugin-hooks.md)）：preset 上的 `background: true` 让它成为该供应商做这类工作的小模型，`background: false` 则排除它。backend 上的 `parallel: false` 表示它的服务器不该同时收到另一个请求；没写时，本机或私有网络上的服务器视为如此。

内置 provider 名称 (`codex`、`openai`、`openrouter`、`anthropic`、`gemini`、`mimo`、`kimi-code`、`glm-coding`) 无法删除；它们的 base URL 与 `api_key_env` 是内置默认固定的。每只代理仍可通过 `controller.base_url` / `controller.api_key_env` 覆盖。

`subagent_models` 允许用户不修改上游生物包，直接设置各 subagent 的默认模型。键会与最终的 `SubAgentConfig.name` 精确匹配。命中的用户配置会覆盖未设置的模型，以及 `parent`、`inherit`、`default`、`subagent-default`、`subagent_default`。直接写在该 subagent 配置上的具体 selector 仍然优先；没有命中时继承父 LLM。该映射在创建 subagent 时读取，因此修改只影响之后创建的 job。Conversation 与 Inspector Trace 会记录每个新 job 实际绑定的模型，优先显示规范化 profile selector，缺失时回退到 raw model id。

`child_models` 为 `group_add_node` 提供同类的用户默认模型。它不影响 `kt run`、Studio、recipe 和直接 Python API。本次调用的 `llm` 参数优先。具名 `@pkg/...` 配置会覆盖具体模型，但表内 `default` 不会；它只用于未写模型或 `parent`、`inherit`、`default`。结果返回 `requested_llm`、`llm`、`llm_source`、`matched_key`、`llm_fallback_from` 和 `fallback_reason`。查表时按规范化的 `@pkg/...`，从当前生物到 `base_config` 祖先，由近到远使用第一个命中的键。键不匹配 `config.name`、spawn 的 `name` 或本地路径。表内 `default` 是全局 child 默认，和配置哨兵 `default` 不是同一个意思。表中的选择器不可用时，回退到调用者模型，再回退到 `default_model`。工具返回 `llm`、`llm_source` 和 `llm_fallback_from`。文件在 spawn 时读取，修改只影响之后的 spawn。

### 为单只生物覆盖模型配置

在**调用方**的 `config.yaml` 顶层配置任一映射表：

```yaml
subagent_models:
  explore: fast
child_models:
  default: fast
  "@kt-biome/creatures/swe": strong
```

键和模型选择器都必须是非空字符串。`base_config` 按键合并；局部条目只覆盖 `llm_profiles.yaml` 中的同名键。运行时创建的子生物不会继承调用方的映射表来决定自己后续调用的模型。

- `subagents[].model` 指定的具体模型优先。否则即使写了 `inherit`，也会先按 Subagent 名称查表，未命中才继承父模型。`subagent_models.default` 不是通用默认值。
- 创建时显式传入的 `llm` 优先。合并后按从近到远的顺序匹配包引用，因此全局精确引用优先于局部祖先引用。子生物自身的具体模型优先于 `child_models.default`。

### 添加自定义 LLM backend provider

多数 provider 只需要一个 backend entry 加一个 preset：

```yaml
backends:
  minimax-anthropic:
    backend_type: anthropic
    base_url: https://api.minimax.io/anthropic
    api_key_env: MINIMAX_API_KEY

presets:
  minimax-anthropic:
    minimax-m2.7:
      model: MiniMax-M2.7
      max_context: 200000
      max_output: 2048
```

provider 暴露 OpenAI-compatible `/chat/completions` API 时使用 `backend_type: openai`；暴露 Anthropic-compatible `/v1/messages` API 时使用 `backend_type: anthropic`。API key 会先从 `~/.kohakuterrarium/api_keys.yaml` (`kt login <provider-name>` / `kt config key set <provider-name>`) 读取，再 fallback 到 `api_key_env`。
Anthropic backend preset 可通过 `extra_body` 传递 SDK request field；provider beta header 可设置在 preset 的 `extra_body.extra_headers`。

若要在代码里加入新的 transport 实现，请在 `src/kohakuterrarium/llm/` 下创建 `BaseLLMProvider` 子类，用 KohakuTerrarium 内部 OpenAI-shaped message dict 实现 `_stream_chat()` 与 `_complete_chat()`，把 backend type 加进 `validate_backend_type()`，并扩展 `bootstrap/llm.py` 让解析后的 `LLMProfile.backend_type` 能实例化它。provider 专属的 request/response 转换应停留在这个边界，不要为了单一 provider 改 controller 或 conversation storage。

所有附带的 preset 请看 [builtins.md 的 LLM presets 一节](builtins.md#llm-presets)；每个 preset 的目录请见 [builtins.md 的 Variation groups 一节](builtins.md#variation-groups)；如何在 controller config 里挑特定 variation 请见 [Variation 选择器](#variation-选择器)。

---

## MCP server 目录 (`~/.kohakuterrarium/mcp_servers.yaml`)

全域 MCP registry，用来替代每只代理的 `mcp_servers:`。

```yaml
- name: sqlite
  transport: stdio
  command: mcp-server-sqlite
  args: ["/path/to/db"]
  env: {}
- name: web_api
  transport: streamable_http
  url: https://mcp.example.com/mcp
  env: { API_KEY: ${MCP_API_KEY} }
```

字段：

| 字段 | 型别 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 唯一识别字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是现代 HTTP MCP 首选；`http`/`sse` 是旧式 SSE alias。 |
| `command` | str | （无） | stdio 执行档。 |
| `args` | list[str] | `[]` | stdio 参数。 |
| `env` | dict[str,str] | `{}` | stdio 环境变数。 |
| `url` | str | （无） | `streamable_http`、`http` 或 `sse` transport 的 URL。 |

---

## 套件 manifest (`kohaku.yaml`)

```yaml
name: my-package
version: "1.0.0"
description: "..."
creatures:
  - name: researcher
terrariums:
  - name: research_team
tools:
  - name: my_tool
    module: my_package.tools
    class: MyTool
plugins:
  - name: my_plugin
    module: my_package.plugins
    class: MyPlugin
drive_registrations:
  - name: goal
    kind: goal
    module: my_package.drive.goal
    class: GoalDriveRegistration
    description: Durable objective pursuit policy
llm_presets:
  - name: my_preset
python_dependencies:
  - requests>=2.28.0
```

| 字段 | 型别 | 说明 |
|---|---|---|
| `name` | str | 套件名称；会装在 `~/.kohakuterrarium/packages/<name>/`。 |
| `version` | str | Semver。 |
| `description` | str | 自由格式。 |
| `creatures` | list | `[{name}]`，`creatures/<name>/` 下的生物 config。 |
| `terrariums` | list | `[{name}]`，`terrariums/<name>/` 下的生态瓶 config。 |
| `tools` | list | `[{name, module, class}]`，提供的工具类别。 |
| `plugins` | list | `[{name, module, class}]`，提供的插件。 |
| `drive_registrations` | list | `[{name, kind, module, class, description?}]`，确定性的 [Drive](../concepts/multi-agent/drive.md) kind/策略注册项。在这里被发现但 **在 [`drive-settings.yaml`](#drive-设置-drive-settingsyaml) 里启用之前是惰性的**；目录扫描列出它们而不 import 模块。 |
| `llm_presets` | list | `[{name}]`，提供的 LLM preset (实际值在套件里)。 |
| `python_dependencies` | list[str] | Pip requirement 字符串。 |

安装模式：

- `kt install <git_url>`：clone。
- `kt install <path>`：复制。
- `kt install <path> -e`：写一个指到来源的 `<name>.link`。

---

## API key 存储 (`~/.kohakuterrarium/api_keys.yaml`)

由 `kt login` 与 `kt config key set` 管理。格式：

```yaml
openai: sk-...
openrouter: sk-or-...
anthropic: sk-ant-...
```

解析顺序：存储的文件 → 环境变数 (`api_key_env`) → 空。

在 Linux 与 macOS 上，存放密钥的文件（`api_keys.yaml`、`codex-auth.json`、`mcp_servers.yaml`、`config.toml` 与 `auth.db`）只有所有者能读写（权限 `0600`）；已有文件若权限更宽，KT 下次读取时会收紧。在 Windows 上，它们沿用用户资料夹的访问规则。

Codex CLI 的登录（`~/.codex/auth.json`，或 `CODEX_HOME` 下）只有在你选用后才会使用，KT 不会另存一份。它的 refresh token 只能用一次，所以 KT 会把更新后的登录写回该文件：其他内容与权限都不变；如果 CLI 先更新了，就直接用 CLI 的。文件无法写入时，KT 不会更新登录，并会说明原因。Grok CLI 与 OpenCode 的登录只会读取。

---

## 延伸阅读

- 概念：[边界概念](../concepts/boundaries.md)、[组合 Agent 概念](../concepts/foundations/composing-an-agent.md)、[多代理概念](../concepts/multi-agent/README.md)。
- 指南：[配置指南](../guides/configuration.md)、[生物指南](../guides/creatures.md)、[生态瓶指南](../guides/terrariums.md)。
- 参考：[CLI 参考](cli.md)、[内置模块参考](builtins.md)、[Python API 参考](python.md)。
