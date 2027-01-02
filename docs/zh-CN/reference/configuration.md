---
title: 配置文件参考
summary: 生物、生态瓶、LLM profile、MCP 服务器、压缩、插件、输出转发的每一个配置字段。
tags:
  - reference
  - config
---

# 配置文件参考

生物、生态瓶、LLM profile、MCP 服务器和扩展包 manifest 的所有配置字段。文件格式是 YAML（推荐）、JSON 或 TOML；生态瓶的配方只能用 YAML。

加载生物配置或配方时，`${VAR}` 和 `${VAR:default}` 会换成环境变量的值。在 Studio 里填过值的（见[只有你有的东西](../guides/raising-creatures.md#只有你有的东西)）优先用 Studio 的，它以 `variable:<name>` 的名字存在 `api_keys.yaml` 里。没设置、也没有默认值的变量会变成空字符串。在 MCP 服务器里，这条规则适用于 `command`、`args`、`env`、`url` 和 `headers`；而在 `mcp_servers.yaml` 里，没设置又没有默认值的变量算错误，那个 server 不会连接。`llm_profiles.yaml` 里只有 `base_url` 会替换，`api_keys.yaml` 里是密钥。其他设置文件的内容按原样读取。

生物和生态瓶是什么关系，见[适用范围](../concepts/boundaries.md)。动手的例子见[配置文件](../guides/configuration.md)和[做一只生物](../guides/creatures.md)。

## 路径解析

`base_config` 按这个顺序解析：

1. `@<pkg>/<path-inside-pkg>` → `~/.kohakuterrarium/packages/<pkg>/<path-inside-pkg>`（可编辑安装的扩展包会跟着 `<pkg>.link` 走）。
2. `creatures/<name>` → 从 Agent 文件夹往上找，取第一个包含它的文件夹，最多往上十层。
3. 其他情况相对于 Agent 文件夹。

其他路径（比如 `system_prompt_file` 和 `module`）相对于 Agent 文件夹；那里没有这个文件时，相对于 base config 的文件夹。`prompt_context_files` 里的文件只在 Agent 文件夹里找。

---

<a id="生物设置-configyaml"></a>

## 生物配置 (`config.yaml`)

由 `kohakuterrarium.core.config.load.load_agent_config` 加载。按 `config.yaml` → `config.yml` → `config.json` → `config.toml` 的顺序找文件。

### 顶层字段

| 字段 | 类型 | 默认 | 必填 | 说明 |
|---|---|---|---|---|
| `name` | str | 文件夹名 | 否 | 生物的名字。生态瓶的成员必须有名字。 |
| `description` | str | `""` | 否 | 显示在生物列表里。 |
| `version` | str | `"1.0"` | 否 | 只作说明。 |
| `look` | str | 随机 | 否 | 生物一开始用的[形象](../guides/settings.md#生物的图片)：`aquamarine`、`black-jade`、`celestite`、`coral`、`fluorite`、`iolite`、`jade`、`kohaku`、`kt`、`lapis`、`moss-agate`、`obsidian`、`onyx`、`opal`、`rubellite`、`sapphire`、`shell`、`sunstone`、`taaffeite`，或者你自己做的图的 id（`own-…`）。在对话里选过的形象优先。 |
| `base_config` | str | `null` | 否 | 要继承的父配置（`@package/path`、`creatures/<name>` 或相对路径）。 |
| `controller` | dict | `{}` | 否 | LLM／控制器块。见 [Controller 块](#controller-块)。 |
| `system_prompt` | str | `"You are a helpful assistant."` | 否 | 直接写在配置里的系统提示词。 |
| `system_prompt_file` | str | `null` | 否 | Markdown 提示词文件的路径，相对于 Agent 文件夹。沿继承链依次拼接。 |
| `prompt_context_files` | dict[str,str] | `{}` | 否 | Jinja 变量 → 文件路径；渲染提示词时读入并插进去。 |
| `tool_doc_mode` | str | `"standard"` | 否 | `brief`（只有名字和描述，用之前要先 `info`）、`standard`（再加完整的参数 schema）或 `full`（把用法说明直接写进提示词）。单个工具可以在 `tools:` 条目里用 `doc_mode` 覆盖。子代理同样适用；没有 `info` 的子代理用 `standard` 代替 `brief`。 |
| `background_jobs` | bool | `true` | 否 | `false` 时所有工具和子代理调用都在前台运行：工具 schema 里不再有 `run_in_background`，传了也忽略，提示词也不提后台任务。用户手动移到后台的调用（在界面上操作，或在它运行时发消息）不受影响。 |
| `mcp_tool_listing` | str | `"compact"` | 否 | 启动时提示词里怎么列 MCP：`compact`（服务器名字有数量上限 + 说明里第一个非空行 + 怎么查找的提示，细节用 `mcp_list` 看）或 `full`（旧格式，server、工具、参数全部列出）。和 `tool_doc_mode` 无关。 |
| `include_tools_in_prompt` | bool | `true` | 否 | 是否放入自动生成的工具列表。 |
| `include_hints_in_prompt` | bool | `true` | 否 | 是否放入框架提示（工具调用语法，以及 `info`／`read_job`／`jobs`／`wait` 命令的示例）。 |
| `max_messages` | int | `0` | 否 | 聊天记录最多多少条消息。`0` = 不限。 |
| `ephemeral` | bool | `false` | 否 | 每一轮结束后清空聊天记录（群聊模式）。 |
| `session_key` | str | `null` | 否 | 用 `Agent.build` 创建、写了同一个 key 的生物共用一份对话状态（memory 笔记、频道）。`null`：各用各的；`kt run`、网页和应用里的生物一律各用各的。 |
| `input` | dict | `{}` | 否 | 输入模块配置。见[输入](#输入)。 |
| `output` | dict | `{}` | 否 | 输出模块配置。见[输出](#输出)。 |
| `tools` | list | `[]` | 否 | 工具条目。见[工具](#工具)。 |
| `subagents` | list | `[]` | 否 | 显式写出的子代理条目；名叫 `fork` 的条目会覆盖隐含的预设。见[子代理](#子代理)。 |
| `fork_enabled` | bool | `true` | 否 | 默认注册内置的上下文 `fork`。`false` 会停用它并拒绝 `/btw`；复制对话的 `/fork` 命令不受影响。 |
| `project_subagents` | bool | `true` | 否 | 是否带上生物工作所在项目里的[子代理](../guides/sub-agents.md#项目的子代理)（`.kt/subagents/*.md`）。 |
| `triggers` | list | `[]` | 否 | 触发器条目。见[触发器](#触发器)。 |
| `compact` | dict | `null` | 否 | 压缩配置。见[压缩](#压缩)。 |
| `startup_trigger` | dict \| str | `null` | 否 | 启动时触发一次的触发器。写 `{prompt: "..."}`，或只写那段文字。 |
| `termination` | dict | `null` | 否 | 终止条件。见[终止](#终止)。 |
| `tool_format` | str \| dict | `"native"` | 否 | `bracket`、`xml`、`native`，或自定义格式的 dict。用 `native` 时，配置的 LLM 供应商要支持结构化工具调用。 |
| `mcp_servers` | list | `[]` | 否 | 这只生物自己的 MCP 服务器。见[生物配置里的 MCP 服务器](#生物配置里的-mcp-服务器)。 |
| `plugins` | list | `[]` | 否 | 插件。见[插件](#插件)。 |
| `default_plugins` | list[str] | `[]` | 否 | 内置插件的名字，或 `auto-compact`；生物和它所有的子代理都用。 |
| `no_inherit` | list[str] | `[]` | 否 | 这些 key 直接取代父配置的值，不做合并。例如 `[tools, subagents]`。 |
| `prompt_mode` | str | `"concat"` | 否 | 继承来的提示词怎么处理：`concat` 或 `replace`。见[继承规则](#继承规则)。 |
| `memory` | bool \| dict | `true` | 否 | `false` 不给生物 [`memory`](builtins.md#互动与记忆) 工具；`{enabled: false}` 效果一样。`folder` 决定保留的笔记和谁共享：`project`（默认：同一个项目文件夹里的所有对话）、`creature`（这只生物的所有对话），或者一个文件夹路径（相对于生物的文件夹）。`path` 是 [`memory_read` 和 `memory_write`](builtins.md) 所用文件的文件夹，相对于生物的文件夹（默认 `memory`）。 |
| `history` | dict | `{}` | 否 | 对话记录的搜索：`history.embedding` 下的那些 key。见[历史搜索](#历史搜索)。 |
| `spawn` | dict | `{}` | 否 | 一只生物下面最多能活着多少只生物：`first`、`ratio`、`limit`。见[帮手数量上限](#帮手数量上限)。 |
| `attention` | dict | `{}` | 否 | 频道名 → 这只生物什么时候读那里的消息，和别的生物不一样时才写。见[频道消息什么时候读](#频道消息什么时候读)。 |
| `output_wiring` | list | `[]` | 否 | 这只生物每轮的输出自动交给谁。见[输出转发](#输出转发)。 |
| `skills` | list[str] | `[]` | 否 | 要启用的扩展包里技能。扩展包里的技能默认停用，列在这里才启用；`"*"` 启用找到的所有扩展包技能。 |
| `skill_index_budget_bytes` | int | `4096` | 否 | 系统提示词里自动调用的流程技能索引最多占多少字节。 |
| `framework_hint_overrides` | dict[str,str] | `{}` | 否 | 用自己的文字替换系统提示词里的内置段落；空字符串表示去掉那一段。key 有 `framework.execution_model`、`framework.call_syntax`、`framework.output_model`、`framework.untrusted_content`、`framework.group_model`、`framework.group_growth`。`framework_hints` 是它的别名，这个字段为空时才读。 |
| `disable_provider_tools` | list[str] | `[]` | 否 | 去掉生物自动得到的工具：当前后端的供应商原生工具，以及 MCP meta-tool。 |
| `max_iterations` | int \| null | `null` | 否 | 父控制器和继承它的子代理共用的迭代预算。 |
| `subagent_models`、`child_models` | dict[str,str] | `{}` | 否 | 子代理和它创建的帮手用什么模型。见[为单一生物覆盖模型设置](#为单一生物覆盖模型设置)。 |
| `pwd_guard` | str | `"warn"` | 否 | 访问工作目录之外的文件时怎么办：`warn`（放行；某个路径第一次用到时，结果里会说一声）、`block`（一律拒绝）或 `off`（不检查）。工作目录只是默认位置，不是沙箱；要真正限制能力，用 `sandbox` 插件。 |
| `works_at` | str | `""` | 否 | 工具[在另一个地方工作](../guides/work-elsewhere.md)：`user@host:/folder`、SSH 配置文件里的名称、`container:NAME:/folder`，或保存过的地点。生物本身留在这里。在团队里每个成员各有自己的。 |
| `package_tools_here` | bool | `false` | 否 | 搭配 `works_at`：也使用扩展包里没有说明在哪里工作的工具；它们在 KT 所在的电脑上运行。 |

### Controller 块

为了向后兼容，下面这些字段也可以直接写在顶层。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `llm` | str | `""` | 引用 `~/.kohakuterrarium/llm_profiles.yaml` 里的 profile（例如 `codex/gpt-6.2-sol`、`anthropic/claude-opus-5.6`）。可以带内联的变体选择器，如 `anthropic/claude-opus-5.6@reasoning=xhigh`。`llm_profile` 是它的别名。 |
| `model` | str | `""` | 没写 `llm` 时用的内联模型 id。也接受 `name@group=option` 选择器。 |
| `provider` | str | `""` | 设了 `model`、而同一个模型 id 挂在多个后端下（例如 `openai` 和 `openrouter`）时，用它指明是哪个。 |
| `variation_selections` | dict[str,str] | `{}` | 按组指定变体：`{group_name: option_name}`。见[变体选择器](#变体选择器)。 |
| `variation` | str | `""` | 只选一个选项时的简写；KT 按预设里的组去匹配。 |
| `auth_mode` | str | `""` | 用于没有任何预设描述的内联 `model`：`codex-oauth` 用 ChatGPT 订阅登录，`anthropic` 用原生 Anthropic 客户端，留空用 OpenAI 兼容客户端。 |
| `api_key_env` | str | `""` | 存密钥的环境变量，用于没有预设描述的内联 `model`。profile 有自己的。 |
| `key_name` | str | `""` | 供应商有[多个密钥](../guides/models-and-keys.md#一家供应商用多个密钥)时，优先使用的那个的名称。 |
| `base_url` | str | `""` | 接口地址，用于没有预设描述的内联 `model`。profile 有自己的。 |
| `temperature` | float | 模型的值 | 采样温度。这里写的值一定生效，`0` 也算。 |
| `outage` | bool \| dict | 供应商的设置 | [服务没有响应时](#服务没有响应时)怎么办：`enabled`、`tries`、`first_wait`，或只写 `false`。 |
| `retry_policy` | dict | 模型的值 | 请求失败后怎么[重试](#openai-兼容的重试)：`max_retries`、`base_delay`、`max_delay`、`jitter`、`retry_classes`。 |
| `max_tokens` | int \| null | `null` | 对应解析出的 profile 的 `max_output`（单次回复的输出上限），不是 `max_context`（整个窗口）。`codex` 后端[只有在你自己设了的时候才会收到](#codex-后端的输出上限)。 |
| `reasoning_effort` | str | 模型的值 | `none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`。等于选模型里同名的那个选项（`@reasoning=`），所以对每个提供这个选项的模型都生效。模型没有某一档时，改用它下面最接近的一档；下面也没有，就用它最低的一档。 |
| `service_tier` | str | 模型的值 | `priority`、`flex`。会发给 Codex、Anthropic 和 OpenAI 的接口。 |
| `extra_body` | dict | `{}` | 深度合并到解析出的预设的 `extra_body` 上（那里面可能已经带着变体的补丁）。 |
| `tool_doc_mode`、`background_jobs`、`mcp_tool_listing`、`include_tools_in_prompt`、`include_hints_in_prompt`、`max_messages`、`ephemeral`、`tool_format`、`pwd_guard` | | | 和顶层同名字段一样。 |

模型的标准标识是 `provider/name[@group=option,...]`。运行时保存和显示的都是这个完整标识（`/model`、对话信息事件和界面上都是），所以 `/model openai/gpt-6.2-sol@reasoning=high` 这样设置后再读出来是一样的。

每一轮按下面的顺序解析模型（见 `llm/profiles/resolve.py:resolve_controller_llm`）：

1. 命令行的 `--llm` 优先于 YAML 里的 `controller.llm`。
2. 否则用 `controller.llm`（预设名 + 可选的 `@group=option` 选择器）。
3. 否则用 `controller.model`：按模型 id 在内置和用户的预设注册表里匹配。多个后端撞名时用 `controller.provider` 区分；`name@group=option` 选择器也会拆出来。
4. `llm` 和 `model` 都没设时，用 `llm_profiles.yaml` 的 `default_model`。
5. `temperature`、`reasoning_effort`、`service_tier`、`max_tokens`（换算成 `max_output`）和 `extra_body` 取说得更具体的那一方：先看用户给这只生物或这个对话选的选项（`--llm`、`/model`、模型选择器），然后是 controller 块里写的值，再是配置自带的选择器或保存的默认模型带来的值，最后是模型自己的默认。controller 块里的值如果只是某个没人设置的变量的默认值（例如 `reasoning_effort: "${REASONING:medium}"`），就只在你什么都没选时才算数：排在选择器和默认模型带来的选项、以及你在设置里给该模型调过的值之后；模型没有那个强度时，也不会因此想得比它原本的默认还少。你选模型时没指定某个值，就沿用配置里的；生物运行中切换模型时，只有 `temperature` 和 `reasoning_effort` 这样沿用，其他值仍跟着原来写给的那个模型。`extra_body` 深度合并，其他值直接替换。

<a id="variation-selector"></a>

### 变体选择器

预设可以提供**变体组**：两层字典 `{group_name: {option_name: patch}}`，让一个预设管多个开关（推理强度、速度、思考级别），不用复制条目。在预设引用字符串里选，或者在 controller 里用显式的 dict 字段选。

简写形式（`--llm`、`controller.llm`、`controller.model` 里都能用）：

```text
anthropic/claude-opus-5.6@reasoning=xhigh                 # one group = option
codex/gpt-6.2-sol@reasoning=xhigh,speed=fast      # multiple groups, comma-separated
anthropic/claude-opus-5.6@xhigh                           # bare option; auto-resolves
                                                # to the single matching group
                                                # (fails if ambiguous)
```

显式写法（在配置里拼选择器时推荐）：

```yaml
controller:
  llm: anthropic/claude-opus-5.6
  variation_selections:
    reasoning: xhigh
  # or, single-option shorthand:
  variation: xhigh
```

规则：

- 有不止一个组带这个选项时，裸简写（`@xhigh`）会被拒绝，改用 `@group=option`。
- 组或选项不存在时，解析阶段报错。
- 变体补丁只能改这几个根：`temperature`、`reasoning_effort`、`service_tier`、`max_context`、`max_output`、`extra_body`、`retry_policy`。改别的会被拒绝。
- 两个组改到同一个点号路径会报错：比如两个选项不能都设 `extra_body.reasoning.effort`。

`context=<size>` 对任何预设都能用，不需要有组。它设置 `max_context`，也就是 KT 压缩时依据的历史预算，不会发给供应商。大小是整数 Token 数，或 `<n>k`／`<n>m`（不分大小写，`k` = 1,000，`m` = 1,000,000，结果是整数时可以带小数：`1.5m`）。可以和别的组一起用：

```text
codex/gpt-6.2-sol@reasoning=high,context=500k
codex/gpt-6.2-sol@context=500000                # same budget
```

标准标识用最短的写法记大小（`context=500k`、`context=1m`），所以存下来的选择器再解析还是同一个数。如果一个 `context` 组里每个选项都只设 `max_context`（旧的 `200k`／`1m` 写法，有些扩展包里还在用），就按上面的数字选择来读：它不作为组列出，`context_window` 默认取最大的选项，名字不是大小的选项（比如 `long`）仍然解析成它对应的数字。选项里还改别的东西的 `context` 组保留原来的命名选项；其他值一律按大小解析。预设里有一个仅供参考的 `context_window`（KT 知道的模型窗口大小）。它什么也不限制：界面用它在 `max_context` 更大时提醒你。

每个预设有哪些组和选项，见[内置功能里的 Variation groups](builtins.md#变体组)。

<a id="provider-专属-extra_body-说明"></a>

### 各供应商的 `extra_body`

`extra_body` 深度合并进 JSON 请求体，下面说到的框架设置除外。controller 块里的 `reasoning_effort` 对下面任何预设都管用；如果写在 `extra_body` 里，各供应商读的路径不一样：

| 供应商 | 标准路径 | 说明 |
|---|---|---|
| Codex（ChatGPT-OAuth） | 顶层的 `reasoning_effort`、`service_tier` | 强度：`low\|medium\|high\|xhigh\|max`。快速模式：在 `codex/gpt-6.2-sol` 上用 `speed=fast` 变体，它对应 `service_tier: priority`。直接写 `service_tier: fast` 会被 OpenAI API 拒绝。 |
| OpenAI 直连 | `extra_body.reasoning.effort` | 完整档位 `none\|low\|medium\|high\|xhigh\|max`。 |
| OpenRouter | `extra_body.reasoning.effort` | 每个模型从 `none\|minimal\|low\|medium\|high\|xhigh\|max` 里有自己的一套；在模型选择器里建的预设提供 OpenRouter 报告的那些档位。 |
| Anthropic 直连 | `extra_body.output_config.effort` | 兼容接口会悄悄丢掉顶层的 `reasoning_effort`／`service_tier`。从 Opus 4.7、Sonnet 5、Haiku 5.5 起的每个 Claude 预设：`low\|medium\|high\|xhigh\|max`。Haiku 4.5 用旧的 `thinking.budget_tokens`。 |
| Gemini 直连 | `extra_body.extra_body.google.thinking_config.thinking_level` | `MINIMAL` 到 `XHIGH`；每个模型有自己的一套。 |
| DeepSeek、Qwen、MiniMax | `extra_body.reasoning_effort` | 每个模型有自己的一套。 |

经 OpenRouter 用 Anthropic 的预设自带 `extra_body.cache_control: {type: ephemeral}`；你内联写的 `controller.extra_body` 会深度合并上去，可以关掉或换掉它。

Anthropic 兼容接口还会自动给 system 消息和最后三条非工具的对话消息打上提示缓存标记，除非设了 `extra_body.disable_prompt_caching: true`。

原生 Anthropic 供应商默认请求五分钟缓存。设 `extra_body.prompt_cache_ttl: 1h`，或在直连 Anthropic 的预设上选 `cache=1h`（如 `claude-opus-5.6@cache=1h`），就改用一小时缓存。一小时缓存的写入比五分钟的贵，所以适合经常闲置超过五分钟才接着干活的生物，不适合一直在调用的生物。

各个 Claude 模型接受的设置不同，原生供应商会按模型调整请求：

- Opus 4.7、Sonnet 5、Haiku 5.5 及更新的版本，还有 Fable 和 Mythos，不发送 `temperature`、`top_p`、`top_k`。
- 模型不接受的 `thinking.type` 会改成 `adaptive` 发出。Opus 5.5、Opus 5.6、Sonnet 5.6、Fable 和 Mythos 关不掉思考（`disabled`、`between_tools`）；没设 `output_config.effort` 时 effort 变成 `low`。预设本身会设它，所以要同时选 `@reasoning=low`。

不管用哪个供应商，模型或内容过滤器拒绝请求时，这一轮以 `UnusableResponseError` 结束。用 Claude 时，输出始终不符合通过 `extra_body` 设的 schema 也一样。这类回复里的原生工具调用一个都不执行，请求也不重发。被拒过的请求再发通常还是被拒：改一下消息，或换个模型。除了原生 Anthropic 供应商，拒绝之前已经收到的文字会留在对话里。`tool_format` 是文本格式时，到那时已经写完整的调用已经开始运行了。

回答本身出了问题时，这一轮照常继续：KT 把发生的事告诉模型并再问一次，子代理的模型也一样。

- 整个输出上限都花在了思考上，任何供应商都可能这样。连续第二次出现这种坏掉的回答，这一轮就以 `CutThoughtError` 结束。
- Responses API 模型的输出上限把一个工具调用截断了。连续第二次发生，这一轮就以 `CutCallError` 结束。会话和日志里会写明是哪个工具、参数有多长，以及参数的开头和结尾。
- 回答里没有任何调用，结尾却是调用的标记（比如 `</tool_call>`），原因是服务没把它认成调用。连续第二次发生，这一轮就像普通回答那样结束。写在代码块或句子里的标记不算。

只有文档里写明的值才算拒绝：`finish_reason: content_filter`（Gemini 会附上过滤器的名称：`content_filter: SAFETY`）、一条 `refusal` 消息或内容段、Responses 状态 `incomplete` 且原因是 `content_filter`，或者 OpenAI、Azure OpenAI、OpenRouter 的政策类错误码。`finish_reason` 不认识的回答照常使用。

发送聊天记录时，读不到的本地图片和对话产物图片会换成一句说明，Responses 的 HTTP 和 WebSocket 请求也一样。这只适用于模型已经回答过的图片；还没回答的图片读不到时会报错。存下来的聊天记录保留原来的引用。

Responses 传输（`codex` 走 HTTP 或 WebSocket，以及设了 `websocket_mode: true` 的 `openai`）接受框架设置 `extra_body.responses_reasoning_replay`。只有目标接受明文 `reasoning_text` 输入时才设 `true`，挂别名提供的兼容模型也算。它在转换完整历史时把存下的助手 `reasoning_content` 发回去，重连或继续对话之后也一样。`false` 关掉明文回放。不写或写 `null` 时保持旧默认：只对以 `deepseek-` 或 `deepseek/` 开头（不分大小写）的模型名回放。其他类型的值在 Responses 转换时会被拒绝。

一次回答里可能有几条消息，先是进度，再是结果。它们显示为同一段文字里的几个段落。发回给 ChatGPT 订阅、OpenAI 和 Azure OpenAI 时，每条仍是单独的消息，带自己的 `phase`（`commentary` 或 `final_answer`）；其他接口收到的文字不带它。

这三家还会把回答的推理加密后返回（`reasoning.encrypted_content`）。KT 把它和回答一起存下来，再放回原位置发回去，所以重启后、换了新连接或在 fork 里把整段历史重发一遍时，服务端看到的对话和它原来持有的一样。读不了它的服务（因为它是用另一个账号生成的）收到的是不带推理的对话。供应商自带工具（比如网页搜索）产生的内容不会重发。

这个设置不会打开模型思考，不会补回缺失的推理，也不会把推理摘要或加密状态变成明文。发请求前它会被删掉，不改变 Chat Completions 的推理处理，回退到 HTTP 时也不改。把它设在目标预设上；换到拒收明文推理的目标时用 `false`。代码里的 `with_model()` 会保留 `extra_body`，所以新模型能力不同时记得改这个设置。

从 GPT-6.2 起，OpenAI 不缓存 Responses 请求顶层的 `instructions`。对这些模型，KT 把系统提示词作为输入里的第一条 `developer` 消息发送，这样它和其他内容一样被缓存。用 ChatGPT 订阅（`codex` 且没有 API 密钥）时，它仍放在 `instructions` 里。

重启后、换进程、从导入的文件或 fork 继续的对话，从头发出的字节和之前一样，`prompt_cache_key` 也不变；生物加入或离开团队时 key 同样保留。供应商那边缓存还在不在由它决定：过一段时间会忘掉，它的另一台机器上也可能没有。

### `codex` 后端的输出上限

有自己地址和密钥的 `codex` 后端，只有在有人设了上限时才会收到它（`max_output_tokens`）：生物配置里的 `max_tokens`、模型选项里的 `max_output`，或你自己写的模型里的 `max_output`。写在模型里的 16384、65536 和内置模型的数值不算，因为那是 KT 自己填的；要发送这些数值，请写在生物配置里。`extra_body` 里的 `max_output_tokens` 优先于以上所有写法。服务拒绝这个上限时，KT 会去掉它再发，并写进日志。ChatGPT 登录不接受上限：生物启动时，KT 会说明你设的上限没有作用。

给自己写的模型加一个选项，就能只对一次运行设上限：`kt run --llm my-gateway/gpt@output=short`：

```yaml
# llm_profiles.yaml
presets:
  my-gateway:                  # codex 类型的供应商
    gpt:
      model: gpt-6.3-astra
      variation_groups:
        output:
          short: {max_output: 8000}
```

### Responses WebSocket 传输

`openai` 和 `codex` 供应商用 `extra_body.websocket_mode: true` 打开 Responses WebSocket 传输。连接资源和保活用 `extra_body.websocket_connection_options` 配置，值是字典或 `null`：

```yaml
controller:
  extra_body:
    websocket_mode: true
    websocket_connection_options:
      max_size: null
      max_queue: 16
      open_timeout: 120
      ping_timeout: 120
```

这些设置在创建供应商时校验，每条连接复制一份。对这个供应商实例一直固定不变，包括重新加载凭据和代码里用 `with_model()` 复制出来的实例；单次调用的 `extra_body` 覆盖不了它们。两个框架 key 都会从发出的 HTTP 和 WebSocket 请求体里删掉，回退到 HTTP 时也一样。自定义地址的 `codex` 类型服务器如果没有 WebSocket，或者接了连接却从不回应，那个对话之后就改用 HTTP。从这种服务器加入的模型，如果内置的同名模型带 `websocket_mode: true`，也会带上它。无效的值或不认识的选项会让构造直接失败。

| 选项 | 默认 | 可取的值和行为 |
|---|---|---|
| `max_size` | `null` | 正整数字节或 `null`。限制每条收到的消息；`null` 去掉 SDK 的接收大小上限。它不限制发出的请求或对话大小。 |
| `max_queue` | SDK 默认：`16` | 正整数帧数或 `null`。接收队列的高水位；`null` 关闭队列流控。 |
| `write_limit` | SDK 默认：`32768` | 正整数字节。写缓冲的高水位；它产生背压，不限制请求大小。 |
| `open_timeout` | 供应商超时 | 正的有限秒数或 `null`。建立连接的期限；`null` 不设期限。 |
| `ping_interval` | SDK 默认：`20` | 正的有限秒数或 `null`。保活 ping 的间隔；`null` 关闭保活。 |
| `ping_timeout` | 供应商超时 | 正的有限秒数或 `null`。等 pong 的时间；`null` 取消这个期限，ping 照发。 |
| `close_timeout` | SDK 默认：`10` | 正的有限秒数或 `null`。关闭握手的期限；`null` 不设期限。 |
| `compression` | `"deflate"` | `"deflate"` 或 `null`；`null` 关闭逐消息压缩。 |

还有三个框架 key 决定请求大小和传输方式。它们在构造时校验，并从发出的请求体里删掉：

| Key | 默认 | 行为 |
|---|---|---|
| `request_max_bytes` | `15728640`（15 MiB）；Anthropic `28000000` | 压缩内联图片，直到请求不超过这么多字节（超过 512,000 字节或 2000 px 的图片一定重新编码）。`0` 或 `null` 关闭事先压缩。适用于走 HTTP 和 WebSocket 的 Codex、OpenAI，以及 Anthropic。 |
| `websocket_max_message_bytes` | `null` | 走连接发送的最大 `response.create` 事件；更大的轮次改走 HTTP。服务器以代码 1009（消息过大）关闭连接时，这个值自动降到被拒的大小。 |
| `websocket_fallback_after` | `3` | WebSocket 连续这么多轮放弃、改走 HTTP 之后，这个对话就一直留在 HTTP。成功完成一轮 WebSocket 会把计数清零；`0` 表示一直重试连接。 |

请求因为字节大小被拒时（任何 HTTP 413，包括代理返回的 HTML 页面；“payload too large”、“request_too_large”、“message too big”），先把学到的字节上限降到被拒大小的 3/4，把图片压到上限以内再重试；只要请求还在变小，最多三次。学到的上限之后对这个供应商、它的子代理和它的其他模型的每个请求都有效，即使设了 `request_max_bytes: 0`。

之后还被拒，或者因为内容被拒（图片无效、格式不支持、数量超限，字段超长）时，会在任何输出之前去掉被拒内容再重试：先去掉最新一条带图消息里的图片，再去掉所有图片，最后去掉最新一轮工具。被去掉的地方换成一条带供应商错误信息的说明，存下的聊天记录也做同样修改，之后的轮次不会再发它。这样之后仍因大小被拒，就退到上下文压缩。

OpenAI 和 Codex 的供应商超时默认是 **300 秒**，或你传给供应商 Python 构造函数的 `timeout`。在这里设 `open_timeout` 或 `ping_timeout` 只覆盖对应的连接期限。它们是连接和心跳设置，不是生成完成的期限：有响应的 WebSocket 可以一直生成下去，超过这些时间；上游自己的生成期限仍然适用。

布尔值、非有限的数、零或负数的限制，以及 `proxy`、`additional_headers` 之类无关的连接参数都会被拒绝。服务器 60 分钟后断开连接，所以一个请求遇到超过 50 分钟的连接时，会新开一条并发送完整历史。

打开 WebSocket 模式就同时打开了恢复机制。供应商把非空文字交给调用方（通常是控制器）之前，传输失败或 `websocket_connection_limit_reached` 最多允许在新连接上带完整历史重放一次，即使不确定上一次的结果。`response.created` 这类内部元数据、推理内容、缓冲着的客户端函数调用都不会让这个窗口关闭；失败尝试的状态会丢弃。工具默认允许请求重放，包括图片生成和不认识的服务端工具类型。原来的生成可能已经开始了，所以这一次有限重试可能让远端重复生成；它不保证恰好执行一次。

只要文字交出去了，重试窗口就关闭，即使界面上还没显示：控制器可能已经据此执行了命令、发出了工具调用。取消和服务器的终止性错误会停止恢复。提交时带 `background: true` 的请求，或服务端执行的工具明确声明了 `request_replay: forbid` 的请求，在结果不明的失败之后不会自动重放，不必等到工具开始事件到达。明确的协议错误、政策错误、消息大小错误和应用专用的 WebSocket 关闭码同样是终止性的；重试绕不过这些限制。如果在响应事件之前明确返回 `previous_response_not_found` 拒绝了增量请求，可以立刻带完整历史恢复。连接过期也立刻恢复；临时传输错误按重试策略做退避和抖动。即使不允许重放，过期的连接也会关掉。

如果服务端重复执行工具可能造成你承受不起的副作用，工具集成必须声明 `request_replay: forbid`。这个字段只决定能不能把模型请求重新提交，不代表工具在数学上幂等，不是本地工具重试，也不是整个用户轮次的重试。客户端函数调用在响应成功之前一直缓冲着，所以它们的声明不会阻止交付前的模型重放。直接用 `ResponsesWSSession.stream_turn()` 的代码拿到的是原始事件：一旦产出任何事件，重放窗口就关闭。

实现者可以把类属性 `BaseTool.request_replay` 设为 `"allow"` 或 `"forbid"`。配置里两个方向都能覆盖默认值：

```yaml
tools:
  - name: my_provider_tool
    type: custom
    module: ./tools/my_provider_tool.py
    class: MyProviderTool
    options:
      request_replay: forbid
```

在代码里构造时用 `MyTool(config=ToolConfig(request_replay="forbid"))`，`ToolConfig` 来自 `kohakuterrarium.modules.tool.base`。自定义工具和扩展包里的工具配置也认这个保留选项，不会把它传给工具的构造函数。Studio 里没有这个字段的控件。

直接写的 `extra_body.tools` 条目也可以带 `request_replay: allow | forbid`。只有最后选定的工具列表决定 WebSocket 恢复。框架会从发出的 HTTP 和 WebSocket 工具定义里删掉这个字段；无效的声明会被拒绝。选定的策略在这个请求的各次 WebSocket 尝试中固定不变，修改只影响之后的请求。

失败的 WebSocket 尝试生成的图片会丢弃，图片结果只在成功的那次之后发布。仅仅支持 Responses 的后台 API 并不会打开后台模式；只有请求里实际带了顶层 `background: true`，才启用前面那条单独的保护。

恢复停止时的日志包含 `stop_reason`、`blocked_tools`、`max_retries`、`submissions`、`uncertain_replays` 和交付／事件状态，能看出是被工具策略拦下，还是恢复预算用完了。

`retry_policy.max_retries` 限制整个逻辑请求的额外提交次数，缓存恢复和 HTTP 回退也算在内。设 0 关闭自动重试。回退到 HTTP 时会关掉 SDK 自带的隐藏重试，所有提交共用同一份预算。不另外加总的生成期限。一旦尝试过发送，重连次数用尽后不会再落到 HTTP 或供应商的额外重试上，即使重连本身在发送前就失败了。完全发生在提交之前的失败仍可以重试连接、回退到 HTTP，对话繁忙时走 HTTP 那条路也一样。回退之后，重试都走 HTTP。

Studio 在现有的生成指示器里显示模型连接恢复或等待重试的临时提示，后台任务数照常显示。下一次尝试收到第一个正常响应事件时回到生成状态，完成、失败或取消时清掉。它只属于当前生物当前分支的主控制器，重新连接时恢复显示，从不写进聊天记录。

<a id="input"></a>

### 输入

dict 字段：`{type, module?, class?, options?, ...类型专属的 key}`。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | `"cli"` | `cli`、`cli_nonblocking`、`tui`、`none`、`custom`、`package`。语音／ASR 输入是 custom／package 模块。 |
| `module` | str | （无） | `custom`（如 `./custom/input.py`）或 `package`（如 `pkg.mod`）用。 |
| `class` | str | （无） | 要实例化的类。YAML 里的 key 是 `class`，加载器把它存到 dataclass 属性 `class_name`。 |
| `name` | str | （无） | 用于没写 `module` 的 `type: package`：取已安装包里这个名字的输入。这个名字也可以直接当 `type` 用。 |
| `options` | dict | `{}` | 模块专属选项。也可以直接写在 `type` 旁边，写在那里的优先。 |
| `prompt` | str | 生物名字加 `> ` | CLI 提示符（`cli` 和 `cli_nonblocking`；Rich CLI 和 TUI 忽略）。 |
| `exit_commands` | list[str] | `[]` | 除 `/exit` 外，输入哪些整行内容会结束输入；不分大小写（`cli` 和 `cli_nonblocking`；Rich CLI 和 TUI 忽略）。 |
| `timeout` | float | `0.1` | 两次检查有没有新行之间隔几秒（`cli_nonblocking`）。 |

<a id="output"></a>

### 输出

支持一个默认输出，外加可选的 `named_outputs` 做旁路通道（比如 Discord webhook）。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | `"stdout"` | `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`、`none`、`custom`、`package`。`none` 什么都不打印：生物的提问在服务器里（`kt serve`、应用）会等你回答，`kt run` 则不等回答继续往下走。 |
| `module` | str | （无） | `custom`／`package` 输出模块用。 |
| `class` | str | （无） | 要实例化的类。YAML 里的 key 是 `class`，加载器把它存到 dataclass 属性 `class_name`。 |
| `name` | str | （无） | 用于没写 `module` 的 `type: package`：取已安装包里这个名字的输出。这个名字也可以直接当 `type` 用。 |
| `options` | dict | `{}` | 模块专属选项。也可以直接写在 `type` 旁边，写在那里的优先。 |
| `controller_direct` | bool | — | 不起作用。旧配置里写 `false` 仍能加载，但会给一条警告；文字走默认输出。 |
| `named_outputs` | dict[str, OutputConfigItem] | `{}` | 命名的旁路输出，每项结构和默认输出一样。 |

内置输出的选项：

- `stdout`：`prefix`（`""`）、`suffix`（`"\n"`）、`stream_suffix`（`""`）、`flush_on_stream`（`true`）。
- `stdout_prefixed`：同 `stdout`，但 `prefix` 是 `"Assistant: "`。
- `console_tts`：`char_delay`（每个字符几秒，`0.02`）。

### 工具

工具条目列表。每项是一个 dict，或一个简写字符串（指同名的内置工具）。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 工具名（必填）。`type: trigger` 时必须和触发器的 `setup_tool_name` 一致。 |
| `type` | str | `"builtin"` | `builtin`、`trigger`、`custom`、`package`。 |
| `module` | str | （无） | `custom`（如 `./custom/tools/my_tool.py`）或 `package` 用。 |
| `class` | str | （无） | `custom`／`package` 要实例化的类。YAML 里的 key 是 `class`，存到 dataclass 属性 `class_name`。 |
| `doc_mode` | str | 生物的 `tool_doc_mode` | `brief`、`standard` 或 `full`，只对这个工具生效。 |
| `guidance` | str | 工具自己的说明 | 提示词在 `## Tool guidance` 里怎么说这个工具；空字符串就不写。 |
| `doc` | str | — | 不起作用。旧配置里写了它仍能加载，但会给警告。想给工具写自己的文档，放到生物文件夹的 `prompts/tools/<name>.md`。 |
| `options` | dict | `{}` | 工具专属选项。内置工具的顶层 key（如 `timeout`、`background_after`、`max_output`、`working_dir`、`env`、`notify_controller_on_background_complete`）会映射到 `ToolConfig`；`working_dir` 是 `bash` 和 `python` 执行命令的文件夹：相对路径以生物的工作目录为基准，`~` 和变量会展开，指到的不是文件夹时生物加载失败并给出提示；`background_after`（默认 60 秒，0 = 关闭）是没给 `timeout` 的 `bash` 或 `python` 过多久转到后台；`timeout` 默认 60 秒；`max_output` 是生物最多拿到多少字节的回答，0 表示全部：默认 98304（约 25,000 Token；每字节 Token 更多的文字，比如中文或数字，会更早截断），`bash` 和 `python` 是 32768，给开头和结尾两部分；被截断时回答里写明存着全文的文件；其余 key 留在 `config.extra`。 |

工具类型：

- `builtin`：按 `name` 在内置工具目录里找。
- `trigger`：把一个通用触发器类做成 LLM 能调用的设置工具。`name` 必须和触发器的 `setup_tool_name` 一致。自带的设置工具：`add_timer`（TimerTrigger）、`watch_channel`（ChannelTrigger）、`add_schedule`（SchedulerTrigger）、`add_happening`（HappeningTrigger）。
- `custom`／`package`：从 `module` + `class` 加载类。

供应商原生工具按当前后端声明的 `provider_native_tools` 自动加入。生物不用在 `tools:` 里列它们，除非想改某个工具的参数。自带的例子是 `image_gen`，用 ChatGPT 或 Grok 订阅的生物会有（这些后端提供的一个普通工具）。

简写：

```yaml
tools:
  - bash
  - read
  - write
```

### 子代理

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 子代理标识。 |
| `type` | str | `"builtin"` | `builtin`、`custom`、`package`。 |
| `module` | str | （无） | `custom`／`package` 用。用 `package` 又不写它时，由已安装包的 manifest 说明 `name` 在哪。 |
| `config` | str | （无） | 模块里那个具名配置对象（如 `MY_AGENT_CONFIG`）。YAML 里的 key 是 `config`，存到 dataclass 属性 `config_name`。 |
| `description` | str | （无） | 父生物提示词里用的描述。 |
| `tools` | list[str] | 预设的值，否则 `[]` | 这个子代理能用的工具。给内置子代理写 `[]` 就是不给任何工具。 |
| `can_modify` | bool | 预设的值，否则 `false` | 在父生物的列表里把这个子代理标为会改文件。它什么也不限制：限制靠 `tools`。 |
| `interactive` | bool | `false` | 不起作用。旧配置里写 `true` 仍能加载，但会给警告，子代理按普通方式运行。 |
| `output_to`、`output_module` | str | — | 不起作用。旧配置里设了仍能加载，但会给警告；结果交给父生物。 |
| `return_as_context` | bool | `false` | 不起作用。旧配置里写 `true` 仍能加载，但会给警告；结果一律交给父生物。 |
| 其他内联字段 | 不一 | 不一 | 下一张表里的字段。加载器把它们收进 `SubAgentConfigItem.options`。 |
| `options` | dict | `{}` | 内联字段的另一个放置处。条目上直接写的字段优先。 |

内联字段。下面的默认值针对非内置条目；内置子代理有自己的默认值：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `system_prompt`、`prompt_file` | str | `""` | 角色说明，或写着角色说明的文件。 |
| `extra_prompt`、`extra_prompt_file` | str | `""` | 接在角色说明后面的文字。 |
| `model` | str | 父生物的 | 模型选择器。 |
| `max_turns` | int | `0` | 最多几轮。`0`：不限。 |
| `timeout` | float | `0` | 最多几秒。`0`：不限。 |
| `plugins` | list | `[]` | 它的[插件](#插件)。 |
| `default_plugins` | list[str] | `[]` | 内置插件的名字，或 `auto-compact`。 |
| `compact` | dict | 无 | 它自己的压缩设置，见下文。 |
| `fork_context` | bool | `false` | 带着父生物的聊天记录开始。 |
| `memory_path` | str | 无 | 它的记忆文件夹。 |
| `tool_format` | str | 父生物的 | `bracket`、`xml` 或 `native`。 |
| `notify_controller_on_background_complete` | bool | `true` | 见下面关于后台任务完成的说明。 |
| `budget_inherit` | bool | `true` | 和父生物共用 `max_iterations`。 |
| `budget_allocation` | int | 无 | 改用自己单独的预算。 |

简写：裸字符串当作内置子代理的名字：

```yaml
subagents:
  - explore
  - critic
```

对内置名字，以及带 `module` 和 `config` 的条目，你写出的每个字段替换预设或模块里的同名字段，其余保持原样。`system_prompt` 或 `prompt_file` 替换整段角色说明，`extra_prompt` 或 `extra_prompt_file` 接在后面，`tools`、`plugins` 这类列表整个替换。空字段什么也不改；`model:` 留空表示用父生物的模型。模块对象自己写的相对提示词路径，先在生物文件夹里找，再到模块旁边和它的上层文件夹找，直到含配置的那一层。

没有意义的字段会在生物加载时给出警告：聊天上方有一行提示，`kt doctor <creature>` 和 `ValidationReport.warnings` 里也有。不认识的名字，以及没有任何地方读取的 `temperature`、`stateless: false`、`modifying_tools`、`context_mode` 都算。

只用 YAML 写的内联配置：用 `type: custom`，不写 `module`／`config`；条目里不认识的字段保留在 `SubAgentConfig.extra`。条目带了自己的提示词、模块或工具，却没写 `type: custom`，在严格模式下是 `ConfigError`：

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

检查类预设 `explore`、`critic`、`fork` 只用 `read`、`glob`、`grep`、`tree`，预算是 `turn_budget: [12, 0]` 和 `tool_call_budget: [40, 0]`（只提醒，没有硬上限），没有 `max_turns` 或 `timeout`，也不自动压缩。`fork` 不写条目也会注册，除非设了 `fork_enabled: false`；它拿到父生物当前实际的上下文，默认 `model: inherit`，并用独立的供应商实例。`explore` 和 `critic` 从全新的任务上下文开始。服务类预设（`summarize`、`memory_read`、`memory_write`）用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]`、`tool_call_budget: [75, 100]`。见[子代理指南](../guides/sub-agents.md)。

后台任务完成时的通知：

```yaml
tools:
  - name: web_fetch
    type: builtin
    notify_controller_on_background_complete: false

subagents:
  - name: explore
    type: builtin
    notify_controller_on_background_complete: false
```

设为 `false` 时，后台任务照常更新活动、日志和输出，但完成时不会往控制器循环里推新事件。

子代理的选项里还有运行时和共享预算的控制：

- `default_plugins: ["auto-compact"]`：展开成 `compact.auto`；子代理写了 `compact:` 块、又要它自动触发时用它。
- `plugins: [{name: budget, options: {...}}]`：统一的运行预算插件。选项有 `turn_budget: [soft, hard]`、`tool_call_budget: [soft, hard]`，可选的 `walltime_budget: [soft, hard]`（秒）和可选的 `cost_budget: {soft, hard}`（美元）。
- `budget_inherit: true`（默认）：父生物有共享的旧式迭代预算时，子代理复用它。
- `budget_allocation: N`：子代理拿到一份全新独立的旧式预算，`N` 轮。
- `budget_inherit: false` 且没有分配：子代理运行时不受父生物共享的旧式预算限制。

子代理的 `compact:` 块用[压缩](#压缩)的字段，但默认值不同：`threshold` `0.75`、`target` `0.5`、`keep_recent_turns` `4`、`cooldown_seconds` `20`，`max_tokens` 是它模型的上下文大小。没有这个块就不压缩。

### 触发器

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | （无） | `timer`、`schedule`、`context`、`channel`、`custom`、`package`。 |
| `name` | str | （无） | 触发器叫什么，也是它的 id。子配置用它替换继承来的触发器。没写 `module` 的 `type: package`，取已安装包里这个名字的触发器。同一列表里两个触发器名字要不一样。 |
| `module` | str | （无） | `custom`／`package` 用。 |
| `class` | str | （无） | 要实例化的类。YAML 里的 key 是 `class`，存到 dataclass 属性 `class_name`。 |
| `prompt` | str | （无） | 触发时默认注入的提示词。 |
| `options` | dict | `{}` | 触发器专属选项。 |

条目可以只写一个名字：`triggers: [timer]`，已安装包里的触发器也能这么写。`schedule`、`channel`、`custom`、`package` 只写名字不够。

没写 `name` 时，KT 用类型和类拼出 id：`timer_builtin`，第二个是 `timer_builtin_2`。列表里两个条目的 `name` 相同时，只有最后一个运行；`kt doctor`、聊天上方的一行提示和日志都会说明。

各类型常用选项：

- `timer`：`interval`（秒，默认 `60`）、`immediate`（bool，默认 `false`）。
- `schedule`：`daily_at`（`"HH:MM"`，24 小时制）、`hourly_at`（第几分钟，`0` 到 `59`）、`every_minutes`（`1` 到 `1440`，从午夜起算）三选一。三种都可以加可选的 `days`：星期几（`mon` 到 `sun`）、几号（`1` 到 `31`）和 `last` 组成的列表；列表里的每一天都触发，不写 `days` 就天天触发。当月没有的日期按当月最后一天算。
- `happening`：用户的设备上报给 KT 的事件。`what`：`charging`、`unplugged`、`tag`、`arrived`、`left`，或别的程序发到 [`POST /api/happenings`](http.md#设备事件) 的其他词。可选：`which`（标签或地点的名字；不写就是任意一个）、`between`（两个时间，`["18:00", "06:00"]`，要加引号），以及和 `schedule` 一样的 `days`；过了午夜的时间算前一天的。
- `context`：`debounce_ms`（int，默认 `100`）；带防抖的上下文更新触发器。
- `channel`：`channel`（频道名）、`filter_sender`（可选）。

想让生物自己定时间，给它设置工具：在 `tools` 里加一条 `type: trigger, name: add_schedule`（见[工具](#工具)）。

### 压缩

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `enabled` | bool | `true` | 是否自动压缩。关掉后仍能手动 `/compact`。 |
| `max_tokens` | int | 模型的 `max_context` | 窗口大小，下面的比例按它算。写在这里的数换模型后仍然有效，除非新模型窗口更小。 |
| `threshold` | float | `0.8` | 用到 `max_tokens` 的这个比例时开始压缩。 |
| `at_most` | int | 无 | 窗口的这个比例比它大时，到这么多 Token 就开始压缩；此时 `target` 按这个数的比例算。用户跟模型一起选的上下文长度，优先于这个数和 `max_tokens`。 |
| `target` | float | `0.5` | 压缩后降到的比例；放得下的话，最近几轮原样保留。 |
| `keep_recent_turns` | int | `8` | 原样保留几轮。 |
| `cooldown_seconds` | float | `30` | 两次自动压缩最短间隔。一次没有效果的压缩之后，每再失败一次间隔翻倍，最多十分钟。 |
| `compact_model` | str | 设置里的值 | 写摘要用的模型。不写时用设置里的**压缩用的模型**（`llm_profiles.yaml` 的 `compact_model:`），再没有就用生物自己的；`inherit` 表示一直用生物自己的。 |
| `when_idle` | int | 设置里的值 | 上下文从多少 Token 起，在生物闲置时压缩一次：在供应商缓存快过期前做，而且只在更省钱时做（[闲置时压缩](../guides/sessions.md#闲置时压缩)）。`0` 是从不。不写时用面向所有生物的设置（`llm_profiles.yaml` 的 `compact_when_idle:`），默认关闭。 |

<a id="输出接线"></a>

### 输出转发

输出转发（output wiring）是框架层的一组路由条目。每一轮结束时，框架构造一个 `creature_output` `TriggerEvent`，直接放进每个目标生物的事件队列，完全不经过频道。讨论见[生态瓶指南里的输出转发](../guides/terrariums.md#输出转发)和[用法模式](../concepts/patterns.md)里的 1b；这一节是配置参考。

条目字段：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `to` | str | （无） | 目标生物的名字，或特殊字符串 `"root"`。 |
| `with_content` | bool | `true` | 设 `false` 时事件里的 `content` 为空（只通知一声）。 |
| `prompt` | str \| null | `null` | 覆盖接收方提示的模板。不设时按 `with_content` 用默认模板。 |
| `prompt_format` | `simple` \| `jinja` | `"simple"` | `simple` 用 `str.format_map`；`jinja` 用 `prompt.template` 渲染器，支持条件判断和过滤器。 |
| `allow_self_trigger` | bool | `false` | 目标是生物自己时也投递。 |

两种格式都能用的模板变量：`source`、`target`、`content`、`turn_index`、`source_event_type`、`with_content`。

来源这一轮失败了、被插件停掉或被打断时，不管用哪个模板，渲染出的文字后面都会跟一条说明，例如 `[Note: the sender did not finish this turn. It was interrupted.]`。正常完成的轮次没有说明，除非它一个字没说就结束了：这时说明里会写这一点。连成环的生物不会一直互相叫醒：因为自己报告过的失败而再次失败的生物，不再通知别人。

一轮结束时子代理或后台工具还在干活的话，什么也不发；拿到它们结果的那一轮才发。一直运行着的命令（比如服务器）不会拦住任何东西。

简写：裸字符串等于 `{to: <str>, with_content: true}`：

```yaml
output_wiring:
  - runner                                   # shorthand
  - { to: root, with_content: false }        # lifecycle ping
  - to: analyzer
    prompt: "[From coder] {content}"         # simple (default)
  - to: critic
    prompt: "{{ source | upper }}: {{ content }}"
    prompt_format: jinja
```

注意：

- 只有生物在生态瓶里运行时才有意义。单独运行的生物即使配了 `output_wiring` 也什么都不发（解析器由生态瓶运行时挂上；单独的 Agent 拿到的是一个空解析器，只记一次日志）。
- 不存在或已停止的目标会记日志后跳过，不会在来源生物收尾这一轮时抛异常。
- 来源的 `_finalize_processing` 立刻跑完；事件马上排进每个目标的队列，接收方慢不会拖住来源。

### 终止

任何非零的门槛都会生效，从生物启动时开始计。达到其中一个，生物结束并说明是哪一个；重启后从零计起。输出里出现关键词时，关键词匹配会停下 Agent。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `max_turns` | int | `0` | 最多几轮。 |
| `max_tokens` | int | `0` | 启动以来所有模型调用的输入加输出 Token，包括子代理和压缩。每次模型调用前检查，所以最后一次可能超过。 |
| `max_duration` | float | `0` | 秒数，不算等人回答的时间。 |
| `idle_timeout` | float | `0` | 只在干等的秒数：没有轮次、没有后台任务或子代理在跑、没有待回答的问题、没有在等某个服务、也没暂停。 |
| `keywords` | list[str] | `[]` | 子串匹配，区分大小写。 |

内置的终止检查先执行。插件还可以用代码加自己的终止投票者；任何一票赞成就停止运行。

<a id="生物-config-里的-mcp-server"></a>

<a id="生物配置里的-mcp-server"></a>

### 生物配置里的 MCP 服务器

这只生物自己的 MCP 服务器，启动时连接。全局目录 `~/.kohakuterrarium/mcp_servers.yaml`（由 `kt config mcp` 管理）结构相同，每只生物也都会带上里面的 server。这里有同名条目时，以这里为准。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 服务器标识。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | 传输方式。新的 HTTP MCP 推荐 `streamable_http`；`http`／`sse` 是旧的 SSE 别名。 |
| `command` | str | （无） | stdio 可执行文件。 |
| `args` | list[str] | `[]` | stdio 参数。 |
| `env` | dict[str,str] | `{}` | stdio 环境变量，加在 KT 自己的环境变量之上（不含 KT 的密钥）。 |
| `cwd` | str | 工作目录 | stdio 服务器运行的文件夹；相对路径从工作目录算起。 |
| `url` | str | （无） | `streamable_http`、`http`、`sse` 用的 URL。 |
| `headers` | dict[str,str] | `{}` | 发给 `url` 的 HTTP 请求头，如 `Authorization`。 |
| `connect_timeout` | float | 不限 | 连接最多花几秒。 |
| `enabled` | bool | `true` | `false`：不用这个服务器。只写 `name` 和 `enabled` 的那一条，指的是“设置”里或 base config 里同名的服务器。 |

### 插件

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 插件标识。 |
| `type` | str | `"package"` | 文件用 `custom`，Python 模块用 `package`。没写 `module` 的条目不看它。 |
| `module` | str | （无） | `custom`（如 `./custom/plugins/my.py`）或 `package` 用。 |
| `class` 或 `class_name` | str | （无） | 要实例化的类。插件两个 key 都认（见 `bootstrap/plugins.py`）；其他模块类型都用 `class`。 |
| `description` | str | （无） | 自由填写的说明。 |
| `options` | dict | `{}` | 插件专属选项。 |
| `enabled` | bool | `true` | `false` 表示加载但先关着。 |

没写 `module` 的条目或裸字符串，指内置插件；没有同名内置插件时，指已安装包里的插件。

插件运行时还可以添加控制器命令和终止投票者；那是 Python 层的扩展点，不是生物 YAML 里的字段。

### 历史搜索

```yaml
history:
  embedding:
    provider: model2vec       # auto, model2vec, sentence-transformer, api or none
    model: "@best"            # preset alias or HuggingFace path
```

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `provider` | str | `"auto"` | `model2vec`（不用 torch）、`sentence-transformer`（用 torch，质量更高）、`api`（OpenAI 兼容的 embedding 接口）或 `none`（只按词匹配）。`auto` 取 `model2vec`、`sentence-transformer` 中第一个已安装的，都没装就是 `none`。 |
| `model` | str | 随供应商 | `model2vec` 是 `@multilingual-best`，`sentence-transformer` 是 `@base`，`api` 是 `text-embedding-3-small`。 |
| `dimensions` | int | 模型的值 | 用更短的向量（`sentence-transformer`、`api`）。 |
| `device` | str | `"cpu"` | 模型在哪里跑（`sentence-transformer`）。 |
| `base_url` | str | `https://api.openai.com/v1` | 接口地址（`api`）。 |
| `api_key_env` | str | `"OPENAI_API_KEY"` | 存密钥的环境变量（`api`）。 |
| `api_key` | str | （无） | 密钥本身（`api`）。 |

已经有向量的对话记录，继续用生成向量时的设置。

`memory:` 下的 `embedding` 是这个块以前的位置，读法一样；同一份配置两处都写时 `history:` 优先，而且不管写在哪处，生物自己的配置都优先于它继承的配置。

预设别名：

- `model2vec`：`@tiny`、`@base`、`@retrieval`、`@best`、`@multilingual`、`@multilingual-best`、`@science`。
- `sentence-transformer`：`@tiny`、`@small`、`@base`、`@nomic`、`@gemma`、`@multilingual`。

### 继承规则

`base_config` 按上面的路径规则解析。留空（`null`）的 key 保留继承来的值。所有字段用同一套合并规则：

- **标量**：子配置覆盖。
- **字典**（`controller`、`input`、`output`、`history`、`compact` 等）：浅合并，顶层 key 以子配置为准。
- **按名字识别的列表**（`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`）：按 `name` 取并集。重名时**子配置胜出**，在原位置替换父条目（保留父配置的顺序）。没有 `name` 的项直接接在后面。
- **其他列表**：子配置替换父配置。
- **提示词文件**：`system_prompt_file` 沿继承链拼接；内联的 `system_prompt` 放最后。
- **`reasoning_effort`**：子配置在模型上写了档位（`llm: <model>@reasoning=max`）时，父配置的值丢掉。

两个指令可以不走默认行为：

| 指令 | 效果 |
|-----------|--------|
| `no_inherit: [field, …]` | 丢掉列出字段的继承值。标量、字典、按名字识别的列表、提示词链都适用。 |
| `prompt_mode: concat \| replace` | `concat`（默认）保留继承的提示词文件链再加内联提示词。`replace` 清掉继承的提示词，相当于 `no_inherit: [system_prompt, system_prompt_file]`。 |

**例子。**

只换掉一个继承来的工具，不替换整个列表：

```yaml
base_config: "@kt-biome/creatures/swe"
tools:
  - { name: bash, type: custom, module: ./tools/safe_bash.py, class: SafeBash }
```

从头开始：继承来的工具全部不要。

```yaml
base_config: "@kt-biome/creatures/general"
no_inherit: [tools]
tools:
  - { name: read, type: builtin }
```

要个专门的人设，提示词整个换掉：

```yaml
base_config: "@kt-biome/creatures/general"
prompt_mode: replace
system_prompt_file: prompts/niche.md
```

<a id="文件惯例"></a>

### 目录约定

```
creatures/<name>/
  config.yaml           # required
  prompts/system.md     # if referenced
  tools/                # custom tool modules (by convention)
  memory/               # context files (by convention)
  subagents/            # custom sub-agent configs (by convention)
```

这些子文件夹名只是约定。加载器通过 `ModuleLoader` 按 Agent 文件夹解析每个 `module:` 路径，只有 base config 的文件夹里有那个文件时才按那里解析；它不会自动扫描 `tools/` 或 `subagents/`，所以每个自定义模块都要在 `config.yaml` 里声明。

<a id="生成上限"></a>

### 帮手数量上限

```yaml
spawn:
  first: 16            # a number from 0, or unlimited
  ratio: 0.5           # from 0 to 1
  limit: 4             # a number from 0, or unlimited
```

第 n 代生物下面最多能有 `floor(first * ratio^(n-1))` 只活着的生物，帮手的帮手也算。特权生物创建的帮手是第 1 代。名额是 0 的生物没有 `group_add_node`。

- `first`、`ratio`：这只生物往下整条线的规则。它们只对一条线最顶上的那只生物起作用，也就是不是别的生物创建的那只。没设的项用整个 KT 的值。
- `limit`：只针对这一只生物的数，代替上面的规则。特权生物没有上限，忽略它。

整个 KT 的值在设置里改（网页：行为；`kt ui`：帮手生物），也可以用 [`kt config spawn`](cli.md#kt-config-spawn)，存在 `~/.kohakuterrarium/spawn.json`：

```json
{ "first": 16, "ratio": 0.5 }
```

[worker](../guides/laboratory.md#对每台机器都有效的设置) 上的生物用主机的值。

被创建出来的生物，自己配置里只有 `limit` 起作用，而且只能比规则给的更小。见[特权生物](../concepts/multi-agent/privileged-node.md#团队可以长多大)。

### 频道消息什么时候读

收听某个频道的每只生物都会收到每条消息。这里决定哪几只马上读、单独为它开一轮，其余的稍后攒着一起读。

| 消息 | 谁马上读 |
|---|---|
| 用 `@name` 点了名，或者是回复某条消息 | 被点名的，和被回复那条消息的发送者 |
| 带 `@all` | 所有生物 |
| 用户发的，没点名 | 参与这场交谈的生物：最近 3 轮内在这个频道发过言的。一只都没有时，所有生物 |
| 生物发的，没点名 | 只有一个别的收听者时，就是它。收听者有好几个时，没有人。配方里收听所有频道的 `root` 旁边还有别的收听者时不算。某只生物还欠创建它的那只一个答复时，那只创建者也马上读 |

频道安静 60 秒，或攒了 10 条消息时，生物读等着的消息，但离上次这样读至少 3 分钟。它因别的原因开一轮，或者已经在一轮里时，会把这些消息带上。等着的消息和对话一起保存，重启不丢。这些数字和规则本身都能改：

```yaml
# at a channel of a recipe
channels:
  review:
    description: Changes to look at
    attention:
      mode: addressed      # as above; everyone: each message at once;
                           # named: at once only when named
      quiet_seconds: 60
      messages: 10
      pause_seconds: 180
      active_turns: 3
      members:
        archivist: named   # a mode alone, or the same fields
```

```yaml
# in the config of a creature, for channels by name
attention:
  review: named
  alarm: { quiet_seconds: 10, pause_seconds: 0 }
```

没写的部分按这个顺序往下找：频道的 `members`、生物的配置、频道、整个 KT。用 `named` 时，没点到名的消息一直等到别的事开了一轮。

整个 KT 的值在设置里（网页：行为；`kt ui`：频道消息），也可以用 [`kt config attention`](cli.md#kt-config-attention)，存在 `~/.kohakuterrarium/attention.json`。worker 上的生物用主机的值。频道和成员各自的值在频道的成员列表和关系图里设置；它们随对话保存，从对话做成的配方也会带上。

`group_send`、输出转发和暂停中的生物不受这些设置影响。别人聊天不会叫醒 Gems（[什么时候醒来](../guides/gems.md#什么时候醒来)）。

---

## 节点进程 (`node.json`)

服务器（`kt web`、`kt serve`、`kt app`）可以让生物在单独的进程里跑，也可以就跑在服务器进程里。在设置里选（行为 → 高级 → 生物在哪里运行），或用 [`kt config node`](cli.md#kt-config-node)，或直接写 `~/.kohakuterrarium/node.json`：

```json
{ "process": "same", "idle_minutes": 15 }
```

- `separate`（默认）：某只生物卡住它的进程时，页面仍有响应；那个进程退出时，KT 重启它并打开它的对话。每个账号一个进程，各约 60 MB；两种模式下一只生物都约占 3 MB。
- `same`：一个进程做所有事，省下这部分内存。生物卡住或弄垮进程时，页面跟着一起挂。
- `idle_minutes`（默认 15；`0` 表示从不）：开了[账号](../guides/authentication.md)时，一个账号的进程闲了这么多分钟就退出，账号需要时再启动。没开账号时一直运行。

服务器启动时读这个设置；环境变量 `KT_NODE_PROCESS` 优先于文件。Android 上一切都在一个进程里。`kt run` 不用它。进程退出后会发生什么，见[用服务器提供 KT](../guides/serving.md#让生物在自己的进程里运行)。

---

## 位置与搬走的文件夹 (`places.json`)

`~/.kohakuterrarium/places.json` 列出这个 KT 待过的文件夹：它自己的、用户主目录和对话记录文件夹。KT 在新位置启动时写入它，之后靠它找到之前存下的路径。`moved` 里是你用 [`kt config moved`](cli.md#kt-config-moved) 告诉它的文件夹：

```json
{
  "places": [
    {"home": "C:\\Users\\ann\\.kohakuterrarium", "user": "C:\\Users\\ann", "sessions": "C:\\Users\\ann\\.kohakuterrarium\\sessions"},
    {"home": "/home/bob/.kohakuterrarium", "user": "/home/bob", "sessions": "/home/bob/.kohakuterrarium/sessions"}
  ],
  "moved": {"D:\\work\\shop": "/home/bob/code/shop"}
}
```

## 日志文件 (`logs.json`)

KT 的每个进程有东西要记时，在 `~/.kohakuterrarium/logs/` 里建一个文件。会运行一段时间的程序（服务器、worker、终端里的对话）启动半分钟后、之后每天一次，在后台删旧日志。天数可以在设置里改（网页：文件；`kt ui`：日志文件），或用 [`kt config logs`](cli.md#kt-config-logs)，或写 `~/.kohakuterrarium/logs.json`：

```json
{ "keep_days": 30 }
```

- `keep_days`（默认 30）：从文件最后一行起算保留几天。`0` 表示全部保留。
- 空文件一天后删掉。
- 还在运行的进程的文件保留；KT 没有自己命名的文件（KT 的命名形如 `2026-12-23_101500_pid4242_1a2b3c4d.log`）、子文件夹里的内容和链接也都保留。`logs` 文件夹本身是链接时，什么都不删。

---

## 生态瓶配置 (`terrarium.yaml`)

由 `kohakuterrarium.terrarium.config.load_terrarium_config` 加载。

<!-- kt-docs: not run: the fields and their types -->
```yaml
terrarium:
  name: str
  max_creatures: int     # default 0: no size planned
  root:                  # optional: designate the privileged user-facing node
    base_config: str     # or any AgentConfig field inline
  creatures:
    - name: str
      base_config: str   # legacy alias: `config:`
      privileged: bool   # default false
      parent: str        # the member that created it
      channels:
        listen: [str]
        can_send: [str]
      output_log: bool         # default false
      output_log_size: int     # default 100
                               # and any AgentConfig override
  channels:
    <name>:
      description: str
      creator: str       # the member it belongs to
      closed: bool       # default false
      attention: str | dict   # when its messages are read; default as KT has it
    # or shorthand: string = description:
    # <name>: "description"
```

> 团队里的频道都是广播的：每个收听者收到每一次发言。以前支持的 `type:` 字段在引擎层被忽略；新配置不要写。

> **配方里没有任何 Drive 字段。** `terrarium.yaml` 配方只负责搭团队——生物、频道、转发。它从不配置 Drive 运行时、不选注册项，也不预置 Drive 记录。Drive 运行时配置是显式传给 `Terrarium(...)` 构造函数的参数（托管产品从 [`drive-settings.yaml`](#drive-设置-drive-settingsyaml) 解析出来）。所以同一份配方套到两个引擎上，可能得到不同的 Drive 能力。所有现有配方一个字节不改仍然有效，不需要知道 Drive。

生态瓶字段一览：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | `"terrarium"` | 生态瓶名字。 |
| `max_creatures` | int | `0` | 你计划团队里有几只生物。可以超出；超出时，创建帮手的那只会知道现在几只、计划几只。`0`：没有计划数量。 |
| `root` | object | `null` | 可选的内联 Agent 配置，会升为面向用户的特权生物，并接好标准的 `report_to_root`。和生物一样接受 `output_log` 和 `output_log_size`。 |
| `creatures` | list | `[]` | 在生态瓶里运行的生物。 |
| `channels` | dict | `{}` | 共享频道声明。 |

生物条目字段（任何 AgentConfig 字段也可以直接内联写，如 `system_prompt_file`、`controller`、`output_wiring` 等）：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 生物名字。 |
| `base_config`（或 `config`） | str | （无） | 配置路径（Agent 配置）。 |
| `privileged` | bool | `false` | 让这个成员成为[特权生物](../concepts/multi-agent/privileged-node.md)。不设时它只能管自己创建的帮手。 |
| `parent` | str | （无） | 这个成员归哪个成员所有，就像是对方创建的帮手：对方能管它和它下面的生物。`root` 指 root。`spawn` 没写的部分沿用对方的[上限](#帮手数量上限)。 |
| `generation` | int | 按 `parent` 推算 | 在创建链上的第几代，它下面的生物上限按这个算：没有 parent、或 parent 是特权生物时为 1。 |
| `channels.listen` | list[str] | `[]` | 生物收听的频道。 |
| `channels.can_send` | list[str] | `[]` | 生物能发言的频道。特权生物能在任何频道发言。 |
| `output_log` | bool | `false` | 把生物最近说的话和做的事保留在内存里，给把 KT 当库用的程序读：[`creature.get_log_entries()` 和 `creature.get_log_text()`](python.md)。记录放在生物运行的地方，继续对话后从空的开始。 |
| `output_log_size` | int | `100` | 记录保留多少条，超了丢最旧的。一条是一段文字或一次活动，比如一次工具调用。 |
| `output_wiring` | list | `[]` | 框架层把这只生物每轮结束的输出自动交给其他生物。条目格式见[输出转发](#输出转发)。 |

配方里写了团队里没有的东西也照样能跑：`listen` 或 `can_send` 里某个频道既没声明、也不是某个成员的名字，`output_wiring` 的目标没有哪只生物叫那个名字，或者 `parent`、`creator` 不是任何成员。聊天上方的一行提示、`kt run`、`kt ui` 和 `kt doctor <recipe>` 会说出来；看起来拼错的 key，以及写在 `root:` 下的 `name`（它永远叫 `root`），也会提示。

频道条目字段：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `description` | str | `""` | 写进频道结构的提示词里。 |
| `creator` | str | （无） | 频道归哪个成员。这个成员和它上面的生物可以修改、关闭、删除频道。没写时归特权生物。 |
| `closed` | bool | `false` | 只有创建者、它上面的生物和特权生物能往里加成员。 |
| `attention` | str \| dict | 跟 KT 一致 | [它的消息什么时候读](#频道消息什么时候读)；`members` 按名字单独设置个别生物。 |

团队里的频道都是广播的：每个收听者收到每一次发言。旧的 `type:` key 仍会解析，但引擎层忽略；新配置不要写。

自动创建的频道：

- 每只生物一个以它名字命名的频道（用 `send_channel` 发私信）。
- 设了 `root:` 时多一个 `report_to_root` 频道，其他生物都能往里发言，只有 root 收听。

Root（面向用户的特权生物）：

- 有特权：对整个团队使用 [group 工具](../concepts/glossary.md#group-tools--团队工具)。
- 自动收听每只生物的频道；接收 `report_to_root`。
- 在所有频道发言，不需要 `can_send`。
- 继承和合并规则和生物一样。

---

## Drive 设置 (`drive-settings.yaml`)

[Drive 运行时](../concepts/multi-agent/drive.md)由显式传给 `Terrarium(...)` 构造函数的参数配置（`drive_config`／`drive_registrations`／`drive_store`）。底层引擎从不读任何文件。对托管界面（网页、TUI、`kt`、桌面应用），**Studio** 管一份设置文件，并把它解析成这些参数：

- 标准路径是 `config_dir() / "drive-settings.yaml"`，通常即 `~/.kohakuterrarium/drive-settings.yaml`（认 `KT_CONFIG_DIR`）。它**不是**启动器的 `app-settings.json`。
- 由 `kohakuterrarium.studio.identity.drive_settings.settings` 加载和校验。
- 只存可序列化的选择和选项——绝不存活的 Python 对象，也绝不存 Drive 记录（记录在 Drive 仓库／对话记录的旁置文件里）。
- 没有这个文件时运行时是**开**的，带内置的 `generic` 和 `goal` 两种。文件**格式错误**时抛出带类型的校验错误，上一份有效文件保持原样——写错一个设置绝不会悄悄启用代码。

完整结构（字段都可选，省略时用这里写的默认值）：

```yaml
schema_version: 1
runtime:
  enabled: true                   # false: no Drives at all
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
    max_backoff_s: 300.0          # must be >= initial_backoff_s
    jitter: 0.1                   # within [0, 1]
registrations:                    # left out: these two; written: only what it names
  generic:                        # a registration is keyed by its stable name
    enabled: true
    unconditional_wake: false     # keep waiting until conditions or explicit resume
    options: {}
  goal:
    enabled: true
    unconditional_wake: false
    options: {}
```

### `runtime` 字段

`runtime` 用的是和 `DriveRuntimeConfig` 构造参数相同的校验——离谱的值在加载时就报错，而不是等 Drive 已经在跑了才发现。

| 字段 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `enabled` | bool | `true` | 总开关。`false` = 引擎没有 Drive 管理器、工具、提示词和调度器。 |
| `max_active_per_creature` | int ≥ 1 | `8` | 每个指派对象同时活跃的 Drive 上限。 |
| `max_pending_per_graph` | int ≥ 1 | `100` | 每个团队待投递数的背压上限。 |
| `max_consecutive_drive_turns` | int ≥ 1 | `3` | 连续跑这么多个 Drive 轮次后，调度让出一个位置给排队中的用户／频道／触发器工作。 |
| `dispatcher_concurrency` | int ≥ 1 | `4` | 同时认领投递的最大数。 |
| `spec_max_bytes`／`presentation_max_bytes`／`metadata_max_bytes`／`evidence_max_bytes` | int ≥ 1 | `16384`／`8192`／`4096`／`16384` | 各项载荷单独的字节上限。 |
| `retry.max_attempts` | int ≥ 1 | `5` | 进死信前尝试投递几次。 |
| `retry.initial_backoff_s`／`retry.max_backoff_s` | number ≥ 0 | `2.0`／`300.0` | 指数退避的范围（`max` ≥ `initial`）。 |
| `retry.jitter` | number 0–1 | `0.1` | 退避抖动比例。 |

### `registrations`：已安装不等于已启用

`registrations` 下每个 key 是一个注册项固定的 **name**，值是 `{ enabled: bool, unconditional_wake: bool, options: {...} }`。注册项要先**安装**（由某个扩展包在 [`drive_registrations:`](#扩展包-manifest-kohakuyaml) 这个 manifest 位置声明，或直接传给 `Terrarium`），*并且*在这里启用，它的 `kind` 才能被创建、校验、投影和调度。光安装什么都不会启用。打开运行时却没有任何启用的注册项会被拒绝。只有启用的注册项会被导入，也只有它们往提示词里加内容。

`unconditional_wake` 是框架层的策略，和扩展自己的 `options` 分开。默认 `false`：没有 `not_before` 或 `dependency_ids` 时，Drive 一直停在 `waiting`，直到被明确恢复。设 `true` 后，这个注册项对应的 kind 会自动从 `waiting` 变为 `active`。明确写的时间和依赖条件仍然要满足才能变；`paused` 和投递就绪状态不受影响。就绪回调仍然会收到 active 的记录，即使它们自己的投递条件还没满足。

设置 → 行为 → 高级 → Drive 里，每个启用的种类都有**自己开始**开关。选了立刻保存；只改这一项时，不用重启就发布一份新的运行中注册表快照。停用注册项或改运行参数仍按一般规则要重启。

如果是自己构造引擎，先配置好注册项，再传给 `Terrarium(drive_registrations=[registration])`：

```python
from kohakuterrarium.terrarium.drive.config import default_registrations
from kohakuterrarium.terrarium.drive.registration.options import (
    apply_registration_wake_policy,
)

registration = default_registrations()[0]
apply_registration_wake_policy(registration, unconditional_wake=True)
```

这个辅助函数不调用扩展的 `configure()` hook。运行中的引擎沿用现有策略，直到 `engine.reconfigure_drives([...])` 构建出新快照；只改实例不会改变运行中的快照。

<a id="保存不是套用"></a>

### 保存不等于应用

把设置存下来和让运行中的引擎用上它是**两个独立操作**，所以界面不会把“已保存，下次启动生效”说成“正在生效”。网页在每次修改后两个都做，并在修改要等下次启动时告诉你：

- **保存**（`save_settings`）校验后原子写入文件。它用内容哈希 `revision` 做乐观并发保护；基于过期版本的写入会报冲突错误，调用方要重新读取。
- **应用**（`apply_runtime`）是单独的一步，返回下面之一：

  | 结果 | 什么时候 |
  |---|---|
  | `applied_live` | 运行时已开着、运行参数没变，只改了注册项集合——加载、校验后原子替换。 |
  | `restart_required` | 打开或关闭运行时，或改运行参数——v1 的保守边界。文件成为下次启动的目标配置，运行中的引擎不变。 |
  | `rejected` | 设置解析失败（比如启用的某个注册项导入不了）。 |

应用结果同时给出设置文件的**目标** revision 和运行时**正在用**的 revision，让界面如实显示两者差别。停用一个已保存的注册项绝不会删它的 Drive 记录；这些记录变为不可投递但能查看，直到装回兼容的注册项（见[注册项被停用时](../concepts/multi-agent/drive.md#当注册项被禁用或不可用)）。

<a id="节点定向的设置laboratory"></a>

### 按节点设置（Laboratory）

设置的作用范围是**每个执行节点／配置目录**，不是每个配方，也不是每只生物。在 Laboratory 部署里，每个 worker 在自己的 `KT_CONFIG_DIR` 下有自己的 `drive-settings.yaml`；设置操作带一个目标节点，路由到将要运行这些 Drive 的机器，主机也是其中之一。能用哪些注册项按节点而定，因为扩展包是按节点安装的。L4 多用户模式下，运维策略默认共享；每个用户的引擎拿到一份全新、不可变的解析结果，Drive 记录仍按用户分开。

---

## LLM profile (`~/.kohakuterrarium/llm_profiles.yaml`)

这个文件可以手改。在界面里保存一项设置只改那一项：注释、顺序、KT 不认识的 key、为内置供应商写的条目（比如给 `openrouter` 换个 `base_url`）都保留。

```yaml
version: 3
default_model: <preset name>

compact_model: <preset name>   # optional: model for compaction
picture_model: gemini/gemini-nano-banana-3   # optional: the model that draws; absent: the service with a sign-in or a key
last_pictures: 2               # optional: how many of the last pictures go along; absent: the creature decides
picture_models:                # optional: models of your own, by provider; the value is the format
  my-relay:
    some-painter: gemini       # or openai
voice_model: groq/whisper-large-v3-turbo     # 可选：语音输入用的模型；不写：用现有的第一个
voice_models:                  # 可选：你自己添加的语音输入模型，按供应商
  my-server: [whisper-1]
compact_when_idle: 100000      # optional: compact idle conversations from this many tokens on; 0 or absent: never

# Optional exact sub-agent name → default model selector mapping.
subagent_models:
  explore: openrouter/mimo-v2.6-pro
  worker: codex/gpt-6.2-sol

# Optional defaults for creatures spawned by group_add_node.
# Keys are normalized @pkg/... refs; default is global.
child_models:
  default: openrouter/mimo-v2.6-pro
  "@kt-biome/creatures/swe": codex/gpt-6.2-sol

backends:
  <provider-name>:
    backend_type: openai | anthropic | codex | grok-subscription  # default openai
    base_url: str
    api_key_env: str
    api_dialect: str                    # generic | gemini | anthropic | opencode-go
    provider_name: str                  # compatibility identity for native tools
    provider_native_tools: [str, ...]   # auto-injected native tools this backend serves
    subscription: true | false          # set when a flat plan pays for the tokens
    parallel: true | false              # may it get a request beside the creature's own

outage:                                 # see While a service does not answer
  <provider-name>: {enabled: bool, tries: int, first_wait: float}

presets:
  <preset-name>:
    provider: <backend-name>   # reference to backends or built-in
    model: str                 # model id
    max_context: int           # default 256000
    max_output: int            # default 65536
    temperature: float         # optional
    reasoning_effort: str      # none | minimal | low | medium | high | xhigh | max
    service_tier: str          # priority | flex
    extra_body: dict
    retry_policy: dict         # optional; see OpenAI-compatible retries
    api_dialect: str           # optional; the backend's without it
    provider_native_tools: [str, ...]  # optional; the backend's without it
    background: true | false   # optional; the small model for work beside a creature
    takes: [image, audio, video]  # optional; what the model gets beside text; without it KT finds out
    price:                     # optional; dollars for a million tokens, when KT's own is not known or not yours
      input: float
      output: float
      cached: float            # optional; without it cached input costs what input costs
      cache_write: float       # optional; the same
    context_window: int        # optional; size of the model's window, only shown
    context_aliases:           # optional; names for @context=<name>
      <name>: int
    variation_groups:          # optional; see Variation selector
      <group>:
        <option>:
          <dotted.path>: value
```

用户改过的内置模型，文件里只存差异：`changes` 是改过的值，嵌套结构和预设一样；`removed` 是用户拿掉的项的路径。其余都是当前安装的 KT 版本里的内置模型。自带 `model` 的条目则整个替换内置的那个。

```yaml
presets:
  openai:
    gpt-6.2-sol:
      changes:
        max_context: 200000
        extra_body: {reasoning: {effort: low}}
      removed:
        - [temperature]
```

后端没有密钥，但 `base_url` 在本机或本地网络、且没写 `api_key_env` 时，算作可用。

标准的 `backend_type` 值：

- `openai`：OpenAI 兼容的 `/chat/completions` 接口。
- `anthropic`：通过官方 `anthropic` Python 包访问 Anthropic 兼容的 Messages API 接口（Claude、MiniMax 的 `/anthropic/v1/messages`，以及兼容的中转服务）。这个包必须是 1.x 版。1.x 不再接受 `temperature`、`top_p`、`top_k` 参数，所以供应商把它们放进 `extra_body` 发送；对拒收它们的 Claude 模型（Opus 4.7 及以后、Sonnet 5 及以后、Fable、Mythos）则完全不发。
- `codex`：OpenAI Responses API 传输。不设 `base_url` 时走 ChatGPT 订阅的 Codex OAuth 登录；设了 `base_url`（自定义的 OpenAI Responses 兼容接口）就改用 API 密钥认证，不走 OAuth。只看 `base_url` 一项来区分。
- `grok-subscription`：Grok 订阅，用它自己的登录。

扩展包可以添加更多类型（[自定义 LLM 后端](../guides/packages.md#自定义-llm-后端llm_backends)）。

旧的 `codex-oauth` 为向后兼容仍然接受，会归一化为 `codex`。

`backend_type: openai` 时，如果网关的 URL 看不出它要什么请求格式，就设 `api_dialect`。预设里的值覆盖后端的；两处都没设时，按现有的接口检测。要在即使能识别的 URL 上也关掉厂商专属处理，明确写 `generic`。

```yaml
backends:
  gateway:
    backend_type: openai
    base_url: https://gateway.example/v1
    api_key_env: GATEWAY_API_KEY
    api_dialect: generic
presets:
  gateway:
    Gemini:
      model: google-ai-studio/gemini-4-carbon
      api_dialect: gemini
    Other:
      model: other-model
```

`gemini` 会省掉对话缓存 key、还原工具调用的思考签名，并把工具结果里的图片挪到用户消息里；`anthropic` 给 Chat Completions 打上 Anthropic 缓存标记；`opencode-go` 打开 Go 的对话路由。这些设置不换凭据，也不选原生客户端。在设置里，给后端选**自动检测**，或给预设选**继承供应商设置**，就能去掉显式选择。

两个可选标记说明插件能怎么在生物旁边使用模型（[插件 hook](plugin-hooks.md)）：预设上写 `background: true` 表示它是该供应商做这类活的小模型，`background: false` 表示不用它。后端上写 `parallel: false` 表示它的服务器不该在生物自己的请求之外再收到请求；没写时，本机或私有网络上的服务器默认如此。

内置供应商（`codex`、`grok-subscription`、`openai`、`openrouter`、`anthropic`、`gemini`、`mimo`、`kimi-code`、`glm-coding`、`deepseek`、`qwen`、`opencode-go`、`minimax`、`groq`）删不掉。`backends:` 下写同名条目会整个替换内置的那个，所以它的字段要写全，包括 `backend_type`。生物的 `controller.base_url` 和 `controller.api_key_env` 不会改变供应商：它们只用于没有预设描述的内联 `model`。

`subagent_models` 让你不改打包好的生物配置就能给子代理设默认模型。key 要和最终的 `SubAgentConfig.name` 完全一致。匹配到的条目会覆盖“没写模型”以及配置里的占位值 `parent`、`inherit`、`default`、`subagent-default`、`subagent_default`。直接写在那个子代理配置上的具体选择器仍然优先；表里没有的条目继承父 LLM。这个映射在创建子代理时读取，所以修改只影响之后的任务。聊天记录和轨迹（Trace）里的条目会记下每个新任务实际绑定的模型，优先记标准 profile 选择器，没有就记原始模型 id。

`child_models` 给用 `group_add_node` 创建的帮手提供同样的用户默认值。它不影响 `kt run`、Studio、配方和直接调用 Python API。显式给的 `llm` 参数优先。有名字的 `@pkg/...` 条目覆盖配置里写的具体模型，表里的 `default` 不会；后者只在没写模型，或写的是 `parent`、`inherit`、`default` 时生效。结果里报告 `requested_llm`、`llm`、`llm_source`、`matched_key`、`llm_fallback_from`、`fallback_reason`，空的不带；`llm` 是新生物实际使用的模型，连同选项。沿用创建者的模型时，推理强度也一起沿用，除非它自己的配置里设了。查表时用归一化的 `@pkg/...` 引用，从生物本身沿 `base_config` 祖先由近到远匹配。它不匹配 `config.name`、创建时给的 `name` 或本地文件路径。表里的 key `default` 是所有帮手的兜底。表里的选择器用不了时，退回调用方的模型，再退回 `default_model`，工具结果里写明 `llm`、`llm_source`、`llm_fallback_from`。文件在创建帮手时读取，修改只影响之后创建的。

### 为单一生物覆盖模型设置

在**调用方**的 `config.yaml` 顶层写这两个映射之一或两个：

```yaml
subagent_models:
  explore: fast
child_models:
  default: fast
  "@kt-biome/creatures/swe": strong
```

key 和选择器都要是非空字符串。`base_config` 按 key 合并这两个映射。生物里写的条目只替换 `llm_profiles.yaml` 里同名的 key；被创建的帮手自己发起调用时，不继承调用方的映射。

- `subagents[].model` 写了具体模型时它优先。否则（即使写的是 `inherit`）按子代理名字查表，再退回父模型。没有 `subagent_models.default` 这种兜底。
- 创建帮手时显式给的 `llm` 优先。扩展包引用在**合并之后**由近到远匹配：全局里的精确引用胜过生物本地的祖先引用。帮手自己写的具体模型优先于 `child_models.default`。

### OpenAI 兼容的重试

`OpenAIProvider` 按框架的 `retry_policy` 重试限流、服务器错误和临时故障，包括 HTTP 408/409 和带 `x-should-retry: true` 的响应。OpenAI SDK 自带的重试已关掉，所以预算为 `N` 时，一个可重试的失败最多发 `N + 1` 次 HTTP 请求。用默认的重试类别时，`Cannot load local files without --allowed-local-media-path` 这类本地媒体配置错误一次请求就失败。流式和非流式对话都适用，重新加载凭据、切换模型后依然有效。

当服务端要求的等待时间是正数且不超过 60 秒时（和 SDK 的上限一样），按 `retry-after-ms` 和 `Retry-After`（秒数或 HTTP 日期）等；否则用策略自己的指数退避加抖动。

直接构造 `OpenAIProvider` 时，省略 `retry_policy` 就用 `max_retries` 当预算；显式给的策略优先。默认允许三次重试。`max_retries=0` 或 `retry_policy={"max_retries": 0}` 关闭重试。溢出恢复另算：它可能先压缩或丢掉一轮工具，再发一个更小的请求。

原生 Anthropic 客户端用同一套策略和同样的 `Retry-After` 规则。Codex 客户端按策略来，但只用自己的退避。LiteLLM 按它自己的方式重试。

`retry_policy` 写在 controller 块或预设上。省略的字段保持默认：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `max_retries` | int | `3` | 第一次之后再试几次。`0`：不试。 |
| `base_delay` | float | `1.0` | 第一次重试前等几秒；之后每次翻倍。 |
| `max_delay` | float | `30.0` | 最长等几秒。 |
| `jitter` | float | `0.25` | 每次等待随机增减的比例。 |
| `retry_classes` | list[str] | `[rate_limit, server, transient]` | 哪几类失败会重试。其余几类是 `user_error`、`overflow`、`oversize`、`content`、`unknown`。 |

### 服务没有响应时

上面那些重试只管几秒钟。用完之后，如果故障是会过去的那种，这一轮保持打开：生物等一等再问。它已经说的话和跑过的工具都留着。回答到一半断掉时，让它从断处接着说；否则原样重发请求。KT 自己直接对接的供应商都这样，子代理也一样，子代理自己的时限在等待期间停着不走。其他程序的 Agent（比如作为生物的 Claude Code）按自己的方式等。

| 故障 | 会发生什么 |
|---|---|
| 连不上、超时、`408`、`429`、`5xx`、过载、流中断 | 等。 |
| `Retry-After`，或说明了额度何时恢复的 `429` | 等到那时，最长 6 小时；要更久的话，这一轮带着错误和那个时间结束。从第二次尝试起，比常规等待还短的时间不算数。 |
| 额度或配额用完，且没给时间 | 这一轮带错误结束。 |
| 密钥被拒、模型不存在、请求被拒、上下文太长 | 这一轮带错误结束，或由各自的修复机制接手。 |

等待时间是 30 秒、1、2、5 分钟，之后每 10 分钟一次，试 20 次后这一轮带错误结束。等同一个服务的多只生物一个接一个地问。你发消息或点停止会立刻结束等待；换模型后立刻去问新模型。等待时间不计入 `termination` 的 `max_duration` 和 `idle_timeout`。在 [`compose`](../guides/composition.md) 流程里，只有配置里写了 `outage` 的生物才等，因为流程自己有重试和备用路线。没有人在场时，也就是 `kt run --task` 或从管道读输入时，只有生物配置里有 `outage`，或给它的供应商设过相关设置，生物才等；否则这一轮带错误结束。传给 `agent.run()` 的 `timeout` 在等待期间照常计时。

供应商的这项设置存在 `~/.kohakuterrarium/llm_profiles.yaml`，由设置 → **供应商**和 [`kt config provider outage`](cli.md#kt-config-provider-outage) 写入。worker 机器上的生物在启动或换模型时取到它。省略的字段保持默认：

```yaml
outage:
  openrouter:
    enabled: true     # false: the turn ends with the error at once
    tries: 20         # 0 has no end
    first_wait: 30    # seconds; later waits are 2, 4, 10 and 20 times as long
```

生物配置里只写和供应商不同的字段，或者单独写 `false`：

```yaml
controller:
  llm: openrouter/some-model
  outage: { tries: 0 }
```

<a id="新增自定义-llm-backend-provider"></a>

### 新增自己的模型供应商

多数供应商只要加一个后端条目和一个预设：

```yaml
backends:
  minimax-anthropic:
    backend_type: anthropic
    base_url: https://api.minimax.io/anthropic
    api_key_env: MINIMAX_API_KEY

presets:
  minimax-anthropic:
    minimax-m4:
      model: MiniMax-M4
      max_context: 200000
      max_output: 2048
```

供应商提供 OpenAI 兼容的 `/chat/completions` 时用 `backend_type: openai`，提供 Anthropic 兼容的 `/v1/messages` 时用 `backend_type: anthropic`。API 密钥先从 `~/.kohakuterrarium/api_keys.yaml` 找（`kt login <provider-name>`／`kt config key set <provider-name>`），再看 `api_key_env`。Anthropic 后端的预设可以通过 `extra_body` 传 SDK 请求字段；要加供应商的 beta 请求头，在预设上设 `extra_body.extra_headers`。

直连 Anthropic 供应商在流式和非流式请求前都会处理内联图片，包括嵌在工具结果里的图片。支持的静态图片缩到 2000×2000 像素以内，并朝每张 512,000 字节压缩。如果整个 JSON 请求会超过 28 MB，供应商降低单张目标，但每个图片块都保留。处理好的副本会缓存；源文件和存下的聊天记录不变。

压缩可能损失细节。透明度会保留；转成 PNG 反而变大时，透明图片保持原编码。图片预算要求时，不透明的灰度图可能用 JPEG。在单张目标以内的动图原样发送；超过的只发第一帧，按静态图处理。损坏的、不支持的（包括高位深模式）或超过 4000 万像素的图片，交给供应商自己的限制处理。字节目标只能尽力：文字、文档太大，或图片压不下去时，仍可能收到供应商的大小错误。

要用代码写新的传输实现，在 `src/kohakuterrarium/llm/` 下做一个 `BaseLLMProvider` 子类，用 KohakuTerrarium 内部的 OpenAI 格式消息字典实现 `_stream_chat()` 和 `_complete_chat()`，把后端类型加进 `validate_backend_type()`，并扩展 `llm/create.py`，让解析出的 `LLMProfile.backend_type` 能实例化它。供应商专属的请求、响应转换留在这一层；不要为某一个供应商改控制器或对话存储。

自定义后端还可以声明：

- `provider_name`：判断某个供应商原生工具是否支持这个后端时用的兼容身份。
- `provider_native_tools`：给用这个后端的生物自动加入哪些内置的供应商原生工具。

自带的预设见[内置功能里的 LLM presets](builtins.md#模型预设)，各预设的组见[内置功能里的 Variation groups](builtins.md#变体组)，在 controller 配置里怎么选某个变体见[变体选择器](#变体选择器)。

---

<a id="mcp-server-目录-kohakuterrariummcp_serversyaml"></a>

## MCP 服务器目录 (`~/.kohakuterrarium/mcp_servers.yaml`)

全局的 MCP 注册表。每只生物除了自己 [`mcp_servers:`](#生物配置里的-mcp-服务器) 里的，还会带上这里的 server。

```yaml
- name: git
  transport: stdio
  command: uvx
  args: ["mcp-server-git"]
  env: {}
- name: web_api
  transport: streamable_http
  url: https://mcp.example.com/mcp
  headers: { Authorization: "Bearer ${MCP_API_KEY}" }
```

字段：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | （无） | 唯一标识。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | 传输方式。新的 HTTP MCP 推荐 `streamable_http`；`http`／`sse` 是旧的 SSE 别名。 |
| `command` | str | （无） | stdio 可执行文件。 |
| `args` | list[str] | `[]` | stdio 参数。 |
| `env` | dict[str,str] | `{}` | stdio 环境变量，加在 KT 自己的环境变量之上（不含 KT 的密钥）。 |
| `cwd` | str | 工作目录 | stdio 服务器运行的文件夹；相对路径从工作目录算起。 |
| `url` | str | （无） | `streamable_http`、`http`、`sse` 用的 URL。 |
| `headers` | dict[str,str] | `{}` | 发给 `url` 的 HTTP 请求头，如 `Authorization`。 |
| `connect_timeout` | float | 不限 | 连接最多花几秒。 |
| `enabled` | bool | `true` | `false`：不用这个服务器。只写 `name` 和 `enabled` 的那一条，指的是“设置”里或 base config 里同名的服务器。 |

---

## 扩展包 manifest (`kohaku.yaml`)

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
io:
  - name: discord_input
    module: my_package.io.discord
    class: DiscordInput
triggers:
  - name: webhook
    module: my_package.triggers.webhook
    class: WebhookTrigger
skills:
  - name: repo-surgery
    path: skills/repo-surgery
commands:
  - name: handoff
    module: my_package.commands.handoff
    class: HandoffCommand
user_commands:
  - name: deploy
    module: my_package.user_commands.deploy
    class: DeployCommand
drive_registrations:
  - name: goal
    kind: goal
    module: my_package.drive.goal
    class: GoalDriveRegistration
    description: Durable objective pursuit policy
prompts:
  - name: git-safety
    path: prompts/git-safety.md
framework_hints:
  framework.execution_model: "..."
llm_presets:
  - name: my_preset
    provider: openrouter
    model: vendor/some-model
    max_context: 200000
python_dependencies:
  - requests>=2.28.0
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `name` | str | 扩展包名；装到 `~/.kohakuterrarium/packages/<name>/`。 |
| `version` | str | 语义化版本号。 |
| `description` | str | 这个扩展包是干什么的。 |
| `description_i18n` | dict[str,str] | 其他语言的 `description`，按界面语言区分：`zh-TW`、`zh-CN`、`ja`、`ko`、`de`。下面各列表里的每一项也可以在自己的 `description` 旁边带一份。网页和 ktui 显示它；缺哪种语言就显示 `description`。 |
| `framework` | str | 作者用来试过这个扩展包的 KT 版本，比如 `>=3.0,<4.0`。 |
| `author`、`authors`、`license`、`homepage`、`repository`、`tags` | | 关于这个扩展包的介绍信息。 |
| `packages` | list | [需要的其他扩展包](../guides/packages.md#需要的其他扩展包)：`kt install` 能接受的写法，或 `{name, from}`。 |
| `creatures` | list | `[{name, path?, description?}]`：生物配置，没写 `path` 时在 `creatures/<name>/` 下。 |
| `terrariums` | list | `[{name, path?, description?}]`：生态瓶配置，没写 `path` 时在 `terrariums/<name>/` 下。 |
| `tools` | list | `[{name, module, class}]`：提供的工具类。 |
| `plugins` | list | `[{name, module, class}]`：提供的插件。 |
| `subagents` | list | `[{name, module, config?}]`：提供的子代理。`config` 指模块里的 `SubAgentConfig`；不写时取名字等于 `name` 的那个，或模块里唯一的那个。 |
| `io` | list | `[{name, module, class}]`：提供的输入／输出模块，按扩展包里的名字解析。 |
| `triggers` | list | `[{name, module, class}]`：提供的触发器类。 |
| `chat_apps` | list | `[{name, title?, module, class}]`：联系 Gems 用的[聊天软件](../guides/custom-modules.md#聊天应用)。 |
| `voice_services` | list | `[{name, title?, module, class}]`：听写语音或朗读的[服务](../guides/custom-modules.md#语音服务) |
| `stickers` | list | `[{name, path}]`：[贴纸包](../guides/stickers.md#自己的贴纸包)，每个是带 `stickers.json` 的文件夹。 |
| `llm_backends` | list | 增加 `backend_type` 的 [LLM 后端](../guides/packages.md#自定义-llm-后端llm_backends)。 |
| `ui` | dict | 网页界面的部分。见 [UI 扩展](../guides/ui-extensions.md)。 |
| `skills` | list | `[{name, path, description?}]`：提供的流程技能扩展包。 |
| `commands` | list | `[{name, module, class, override?}]`：控制器的 `##name##` 命令。 |
| `user_commands` | list | `[{name, module, class}]`：给人用的斜杠命令。 |
| `drive_registrations` | list | `[{name, kind, module, class, description?}]`：确定性的 [Drive](../concepts/multi-agent/drive.md) 种类／策略注册项。在这里能被发现，但在 [`drive-settings.yaml`](#drive-设置-drive-settingsyaml) 里**启用之前不起作用**；扫描目录时列出它们，但不导入模块。 |
| `prompts`／`templates` | list | `[{name, path}]`：给 Jinja `{% include %}` 复用的提示词片段。 |
| `framework_hints` | dict[str,str] | 扩展包级别对框架提示段落的覆盖表。`framework_hint_overrides` 是它的别名。 |
| `llm_presets` | list | `[{name, provider, model, ...}]`：提供的 LLM 预设，字段和 [LLM profile](#llm-profile-kohakuterrariumllm_profilesyaml) 里的预设一样。 |
| `python_dependencies` | list[str] | pip 的依赖写法。 |

`class` 可以指一个类、一个带 `@kohakuterrarium.tool` 装饰器的函数，或模块里现成的对象。条目里 `class` 也可以写成 `class_name`，`chat_apps` 除外。

安装方式：

- `kt install <git_url>`：克隆。
- `kt install <path>`：复制。
- `kt install <path> -e`：写一个指向源目录的 `<name>.link`。

---

<a id="api-key-保存-kohakuterrariumapi_keysyaml"></a>

## API 密钥存储 (`~/.kohakuterrarium/api_keys.yaml`)

由 `kt login` 和 `kt config key set` 管理。格式：

```yaml
openai: sk-...
openrouter: sk-or-...
anthropic: sk-ant-...
```

查找顺序：存下的文件 → 环境变量（`api_key_env`）→ 空。

有[多个密钥](../guides/models-and-keys.md#一家供应商用多个密钥)时，第一个放在供应商的名称下，旧版 KT 也找得到；其他每个放在 `<provider>/keys/<id>`。名称和顺序写在旁边的 `key-lists.json`；哪些在休息、额度用完或不被接受，写在 `key-states.json`。这两个文件里都没有密钥。

Linux 和 macOS 上，存敏感信息的文件（`api_keys.yaml`、`codex-auth.json`、`mcp_servers.yaml`、`config.toml`、`auth.db`）写成只有所有者可读写（权限 `0600`）；已有文件权限更宽的话，KT 下次读它时会收紧。Windows 上沿用用户目录的访问规则。

Codex CLI 的登录（`~/.codex/auth.json`，或 `CODEX_HOME` 下的）只有你选了它才会用，KT 也不复制。它的刷新 Token 只能用一次，所以 KT 把续期后的登录写回那个文件：其他内容不变，权限不变；CLI 已经先续过的话，就用它那份。文件写不进去时，KT 不续期，并告诉你。Grok CLI 和 OpenCode 的登录只读不写。

---

## 延伸阅读

- 概念：[适用范围](../concepts/boundaries.md)、[组合一个 Agent](../concepts/foundations/composing-an-agent.md)、[多只生物](../concepts/multi-agent/README.md)。
- 指南：[配置文件](../guides/configuration.md)、[做一只生物](../guides/creatures.md)、[生态瓶](../guides/terrariums.md)。
- 参考：[命令行参考](cli.md)、[内置功能](builtins.md)、[Python API](python.md)。
