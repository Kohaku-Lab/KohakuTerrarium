---
title: 配置文件参考
summary: 生物、生态瓶、LLM profile、MCP server、压缩、插件、输出接线的每一个字段。
tags:
  - reference
  - config
---

# 配置文件参考

生物、生态瓶、LLM profile、MCP server、包 manifest 的所有字段。文件格式：YAML (建议)、JSON、TOML；生态瓶的配方只用 YAML。

生物的 config 与配方加载时，`${VAR}` 与 `${VAR:default}` 会换成环境变量的值。在 Studio 填的值（见[只有你有的东西](../guides/raising-creatures.md#只有你有的东西)）优先，它以 `variable:<名称>` 存在 `api_keys.yaml`。没有设置也没有默认值的变量变成空字符串。MCP server 的 `command`、`args`、`env`、`url` 与 `headers` 也是如此；在 `mcp_servers.yaml` 里，没有设置也没有默认值的变量是错误，那个 server 不会连接。`llm_profiles.yaml` 只有 `base_url`、`api_keys.yaml` 只有密钥会这样处理。其他配置文件的文字照原样读取。

生物跟生态瓶怎么搭的心智模型请看 [适用范围](../concepts/boundaries.md)。实际操作的例子请看 [配置文件](../guides/configuration.md) 与 [做一只生物](../guides/creatures.md)。

## 路径解析

`base_config` 的解析顺序：

1. `@<pkg>/<path-inside-pkg>` → `~/.kohakuterrarium/packages/<pkg>/<path-inside-pkg>` (遇到 `<pkg>.link` 会跟着走，给 editable 安装用)。
2. `creatures/<name>` → 从 Agent 文件夹往上找，用第一个含有它的文件夹，最多往上十层。
3. 其他情况相对于 Agent 文件夹。

`system_prompt_file`、`module` 这类其他路径相对于 Agent 文件夹；那里没有这个文件时，相对于 base config 的文件夹。`prompt_context_files` 的文件只在 Agent 文件夹里找。

---

## 生物设置 (`config.yaml`)

由 `kohakuterrarium.core.config.load.load_agent_config` 加载。文件查找顺序：`config.yaml` → `config.yml` → `config.json` → `config.toml`。

### 顶层字段

| 字段 | 类型 | 默认 | 必要 | 说明 |
|---|---|---|---|---|
| `name` | str | 文件夹的名称 | 否 | 生物名称。生态瓶的成员必须有名称。 |
| `description` | str | `""` | 否 | 显示在生物的列表里。 |
| `version` | str | `"1.0"` | 否 | 信息用。 |
| `look` | str | 随机 | 否 | 生物一开始的[形象](../guides/settings.md#生物的图片)：`aquamarine`、`black-jade`、`celestite`、`coral`、`fluorite`、`iolite`、`jade`、`kohaku`、`kt`、`lapis`、`moss-agate`、`obsidian`、`onyx`、`opal`、`rubellite`、`sapphire`、`shell`、`sunstone`、`taaffeite`，或你自己做的图的 id（`own-…`）。在会话里换过的优先。 |
| `base_config` | str | `null` | 否 | 从哪一只生物改起（`@package/path`、`creatures/<name>`，或相对路径）。 |
| `controller` | dict | `{}` | 否 | LLM/控制器块。见 [控制器](#controller-块)。 |
| `system_prompt` | str | `"You are a helpful assistant."` | 否 | 行内系统提示词。 |
| `system_prompt_file` | str | `null` | 否 | Markdown prompt 文件路径，相对于 Agent 文件夹。会沿继承链串接。 |
| `prompt_context_files` | dict[str,str] | `{}` | 否 | Jinja 变量 → 文件路径；提示词渲染时读进来插入。 |
| `tool_doc_mode` | str | `"standard"` | 否 | `brief` (只有名称与描述，首次使用前需 `info`)、`standard` (再加完整参数 schema) 或 `full` (内联使用层文档)。单一工具可用 `tools:` 项目的 `doc_mode` 覆盖。对它的子代理同样有效；没有 `info` 的子代理以 `standard` 代替 `brief`。 |
| `background_jobs` | bool | `true` | 否 | `false` 时所有工具与子代理调用都在前景运行：工具 schema 不再提供 `run_in_background`，传入也会被忽略，提示词也不再提及后台工作。由用户移到后台的调用（从界面操作，或在调用运行时间发送消息）不受影响。 |
| `mcp_tool_listing` | str | `"compact"` | 否 | MCP 启动提示词列表：`compact`（有界服务器名称 + instructions 第一个非空行摘要 + 探索指引；细节用 `mcp_list`）或 `full`（旧版完整列出 server / 工具 / 参数）。与 `tool_doc_mode` 独立。 |
| `include_tools_in_prompt` | bool | `true` | 否 | 是否纳入自动生成的工具栏表。 |
| `include_hints_in_prompt` | bool | `true` | 否 | 是否纳入框架提示 (工具调用语法、`info` / `read_job` / `jobs` / `wait` 命令示例)。 |
| `max_messages` | int | `0` | 否 | 对话上限。`0` = 无上限。 |
| `ephemeral` | bool | `false` | 否 | 每一轮后清空对话 (group-chat 模式)。 |
| `session_key` | str | `null` | 否 | 用 `Agent.build` 创建、写了同一个 key 的生物共享会话状态（memory 笔记、频道）。`null`：生物用自己的；`kt run`、网页与应用里的生物一律用自己的。 |
| `input` | dict | `{}` | 否 | 输入模块设置。见 [输入](#input)。 |
| `output` | dict | `{}` | 否 | 输出模块设置。见 [输出](#output)。 |
| `tools` | list | `[]` | 否 | 工具条目。见 [工具](#工具)。 |
| `subagents` | list | `[]` | 否 | 明确的子代理条目；名为 `fork` 的条目会覆盖隐含的 preset。见 [子代理](#子代理)。 |
| `fork_enabled` | bool | `true` | 否 | 默认注册内置的上下文 `fork`。`false` 会停用它并拒绝 `/btw`；不影响复制会话的 `/fork` 命令。 |
| `project_subagents` | bool | `true` | 否 | 使用生物工作的[项目里的子代理](../guides/sub-agents.md#项目的子代理)（`.kt/subagents/*.md`）。 |
| `triggers` | list | `[]` | 否 | 触发器条目。见 [触发器](#触发器)。 |
| `compact` | dict | `null` | 否 | 压缩设置。见 [压缩](#压缩)。 |
| `startup_trigger` | dict \| str | `null` | 否 | 启动时触发一次的触发器。`{prompt: "..."}`，或只写文字。 |
| `termination` | dict | `null` | 否 | 终止条件。见 [终止](#终止)。 |
| `sanitize_orphan_tool_calls` | bool | `true` | 否 | 发送历史给供应商前，删除孤立的 tool-call / tool-result 片段。 |
| `pwd_guard` | str | `"warn"` | 否 | 工作文件夹之外的文件访问：`warn` (放行；第一次用到某个路径时，结果会注明)、`block` (一律拒绝) 或 `off` (不检查)。工作文件夹只是默认位置，不是沙盒；需要真正的能力限制请用 `sandbox` 插件。 |
| `tool_format` | str \| dict | `"native"` | 否 | `bracket`、`xml`、`native`，或自己定义的格式。用 `native` 时，供应商要支持工具调用。 |
| `mcp_servers` | list | `[]` | 否 | 这只生物的 MCP 服务器。见[下面](#生物-config-里的-mcp-server)。 |
| `plugins` | list | `[]` | 否 | 插件。见 [插件](#插件)。 |
| `default_plugins` | list[str] | `[]` | 否 | 内置插件的名称，或 `auto-compact`；用于这只生物与它所有的子代理。 |
| `no_inherit` | list[str] | `[]` | 否 | 改成**取代**而非合并的 key。例如 `[tools, subagents]`。 |
| `prompt_mode` | str | `"concat"` | 否 | 对继承来的提示词用 `concat` 或 `replace`。见 [继承规则](#继承规则)。 |
| `memory` | bool \| dict | `true` | 否 | `false` 不带 [`memory`](builtins.md) 工具；`{enabled: false}` 意思相同。`folder` 决定谁共享保留的笔记：`project`（默认，同一个项目文件夹的所有会话）、`creature`（这只生物的所有会话），或一个文件夹的路径（相对于生物的文件夹）。 |
| `history` | dict | `{}` | 否 | 会话历史的搜索：`history.embedding` 的各个 key。见 [历史搜索](#历史搜索)。 |
| `spawn` | dict | `{}` | 否 | 生物底下可以活着多少生物：`first`、`ratio`、`limit`。见 [生成上限](#生成上限)。 |
| `attention` | dict | `{}` | 否 | 频道名称对应到这只生物什么时候读那里的消息，和其他生物不同时才写。见 [频道消息什么时候读](#频道消息什么时候读)。 |
| `output_wiring` | list | `[]` | 否 | 每只生物的轮次输出自动路由。见 [输出接线](#输出接线)。 |
| `skills` | list[str] | `[]` | 否 | 要打开的包 skill。包的 skill 没列在这里就是停用；`"*"` 打开找到的所有包 skill。 |
| `skill_index_budget_bytes` | int | `4096` | 否 | 系统提示词里 skill 索引的字节上限。 |
| `framework_hint_overrides` | dict[str,str] | `{}` | 否 | 取代系统提示词中内置段落的文字；空字符串会拿掉那一段。Key 有 `framework.execution_model`、`framework.call_syntax`、`framework.output_model`、`framework.untrusted_content`、`framework.group_model`、`framework.group_growth`。`framework_hints` 是它的另一个名称，这个字段是空的时候才读。 |
| `disable_provider_tools` | list[str] | `[]` | 否 | 不要生物自动得到的工具：当前后端的供应商原生工具与 MCP meta-tool。 |
| `max_iterations` | int \| null | `null` | 否 | 父控制器与继承它的子代理共享的次数预算。 |
| `subagent_models`、`child_models` | dict[str,str] | `{}` | 否 | 子代理与它派生的生物用的模型。见 [为单一生物覆盖模型设置](#为单一生物覆盖模型设置)。 |

### Controller 块

为了向后兼容，下列字段也可以放在顶层。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `llm` | str | `""` | `~/.kohakuterrarium/llm_profiles.yaml` 里的 profile 参照 (例如 `codex/gpt-6.2-sol`、`anthropic/claude-opus-5.6`)。可带上行内的 variation selector，例如 `anthropic/claude-opus-5.6@reasoning=xhigh`。`llm_profile` 是它的另一个名称。 |
| `model` | str | `""` | 没有写 `llm` 时用的模型 ID。也可以写 `name@group=option`。 |
| `provider` | str | `""` | 当 `model` 同一个 id 绑到多个后端时 (例如 `openai` vs `openrouter`) 用来消除歧义。 |
| `variation_selections` | dict[str,str] | `{}` | 每一组各选哪个选项：`{group_name: option_name}`。见 [Variation selector](#variation-selector)。 |
| `variation` | str | `""` | 只选一个选项时的简短写法，KT 会自己找出它属于哪一组。 |
| `auth_mode` | str | `""` | 用于没有任何 preset 描述的 inline `model`：`codex-oauth` 用 ChatGPT 订阅登录，`anthropic` 用原生 Anthropic 客户端，留空则用 OpenAI 兼容的客户端。 |
| `api_key_env` | str | `""` | 装 key 的环境变量，用于没有任何 preset 描述的 inline `model`。Profile 用自己的。 |
| `base_url` | str | `""` | Endpoint URL，用于没有任何 preset 描述的 inline `model`。Profile 用自己的。 |
| `temperature` | float | 模型的值 | Sampling temperature。写在这里的值一定算数，`0` 也是。 |
| `outage` | bool \| dict | 供应商的 | [服务没有响应时](#服务没有响应时)怎么做：`enabled`、`tries`、`first_wait`，或只写 `false`。 |
| `retry_policy` | dict | 模型的值 | 失败的请求怎么[重试](#openai-兼容的重试)：`max_retries`、`base_delay`、`max_delay`、`jitter`、`retry_classes`。 |
| `max_tokens` | int \| null | `null` | 对映到解析后 profile 的 `max_output` (每次响应的输出上限)，不是 `max_context` (整体 window)。 |
| `reasoning_effort` | str | 模型的值 | `none`、`minimal`、`low`、`medium`、`high`、`xhigh`、`max`。等于选择模型的同名选项（`@reasoning=`），因此对每个有推理档位的模型都有效。模型没有的档位会改用最接近的较低档位；没有更低的，就用它最低的。 |
| `service_tier` | str | 模型的值 | `priority`、`flex`。会发给 Codex、Anthropic 与 OpenAI endpoint。 |
| `extra_body` | dict | `{}` | 深层合并到解析后 preset 的 `extra_body` 上 (后者可能已经带有 variation patch)。 |
| `tool_doc_mode`、`background_jobs`、`mcp_tool_listing`、`include_tools_in_prompt`、`include_hints_in_prompt`、`max_messages`、`ephemeral`、`tool_format`、`sanitize_orphan_tool_calls`、`pwd_guard` | | | 对映顶层同名字段。 |

标准的模型识别字是 `provider/name[@group=option,...]`。运行时保存并显示这个完整识别字（用于 `/model`、会话信息事件与界面），所以 `/model openai/gpt-6.2-sol@reasoning=high` 来回之后仍相同。

每一轮解析顺序 (见 `llm/profiles/resolve.py:resolve_controller_llm`)：

1. CLI 选项 `--llm` 胜过 YAML 里的 `controller.llm`。
2. 否则用 `controller.llm` (preset 名称 + 可选的 `@group=option` selector)。
3. 否则用 `controller.model`：依 model id 对内置与用户 preset registry 做比对。`controller.provider` 用来消除跨后端的碰撞；`name@group=option` 形式的 selector 也会被拆出来。
4. 如果 `llm` 跟 `model` 都没设，fallback 到 `llm_profiles.yaml` 的 `default_model`。
5. `temperature`、`reasoning_effort`、`service_tier`、`max_tokens` (remap 到 `max_output`) 与 `extra_body` 由较特定的一方决定：先是用户为这只生物或这个会话选的选项 (`--llm`、`/model`、模型菜单)，然后是控制器区块写的值，然后是 config 自己的 selector 或已保存的默认模型带来的值，最后是模型自己的默认。选模型时没选某个值，就按 config 的；生物运行中切换模型时，只有 `temperature` 与 `reasoning_effort` 如此，其他值留给原来的模型。`extra_body` 是深层合并，其他都是取代。

### Variation selector

一个模型可以有几组选项（**variation groups**）：两层 dict `{group_name: {option_name: patch}}`，让单一 preset 服务多组旋钮 (reasoning effort、speed、thinking level) 而不用重复创建条目。选择可以写在 preset 引用字符串里，或通过控制器上明确的 dict 字段。

简写形式 (`--llm`、`controller.llm`、或 `controller.model` 都能用)：

```text
anthropic/claude-opus-5.6@reasoning=xhigh                 # 单一 group = option
codex/gpt-6.2-sol@reasoning=xhigh,speed=fast      # 多 group，用逗号分隔
anthropic/claude-opus-5.6@xhigh                           # 裸 option；自动解析到
                                                # 唯一符合的 group
                                                # (有歧义会失败)
```

明确形式 (在 config 组装 selector 时建议用这个)：

```yaml
controller:
  llm: anthropic/claude-opus-5.6
  variation_selections:
    reasoning: xhigh
  # 或者，单一 option 简写：
  variation: xhigh
```

规则：

- 裸简写 (`@xhigh`) 如果有多个 group 都吻合该 option，会被拒绝，请用 `@group=option` 消除歧义。
- 没有这一组或这个选项时会出错。
- Variation patch 只能写入下列 root：`temperature`、`reasoning_effort`、`service_tier`、`max_context`、`max_output`、`extra_body`、`retry_policy`。其他都会被拒绝。
- 两组不能改同一个字段，否则会出错，例如两个选项都设置 `extra_body.reasoning.effort`。

`context=<size>` 对所有 preset 都能用，不需要 group。它设置 `max_context`，也就是 KT 压缩历史所依据的预算；它不会送给供应商。大小可以是整数 Token 数，或 `<n>k` / `<n>m` (不分大小写，`k` = 1,000，`m` = 1,000,000，结果为整数时可以带小数：`1.5m`)。它可以和其他 group 组合：

```text
codex/gpt-6.2-sol@reasoning=high,context=500k
codex/gpt-6.2-sol@context=500000                # 同一个预算
```

标准识别字用最短形式写大小 (`context=500k`、`context=1m`)，所以保存的 selector 会解析回同一个数字。每个 option 都只设置 `max_context` 的 `context` group (旧的 `200k` / `1m` 写法，有些包仍在使用) 按这个数字选择处理：它不再作为 group 列出，`context_window` 默认取最大的 option，名字不是大小的 option (`long`) 仍解析到它的数字。option 还修改其他字段的 `context` group 保留它的命名 option；其他值当成大小解析。Preset 带有一个仅供参考的 `context_window` (KT 已知的模型窗口大小)。它不限制任何值：UI 用它在 `max_context` 比较大时给出提示。

每个模型有哪些组和选项，见[内置功能参考](builtins.md#variation-groups)。

### Provider 专属 `extra_body` 说明

`extra_body` 会被深层合并进 JSON request body，下面说明的框架设置除外。控制器区块里的 `reasoning_effort` 对下面任何 preset 都有效；写在 `extra_body` 时，每个供应商读取的路径不同：

| 供应商 | 标准路径 | 说明 |
|---|---|---|
| Codex (ChatGPT-OAuth) | 顶层 `reasoning_effort`、`service_tier` | 强度：`low\|medium\|high\|xhigh\|max`。Fast 模式：在 `codex/gpt-6.2-sol` 上用 `speed=fast` variation，它会对映到 `service_tier: priority`。直接写 `service_tier: fast` 会被 OpenAI API 拒绝。 |
| OpenAI direct | `extra_body.reasoning.effort` | 完整级距 `none\|low\|medium\|high\|xhigh\|max`。 |
| OpenRouter | `extra_body.reasoning.effort` | 每个模型有自己的级距，取自 `none\|minimal\|low\|medium\|high\|xhigh\|max`；在模型选择器里建立的 preset 提供 OpenRouter 为该模型列出的级别。 |
| Anthropic direct | `extra_body.output_config.effort` | Compat endpoint 会默默丢掉顶层 `reasoning_effort` / `service_tier`。Opus 4.7、Sonnet 5、Haiku 5.5 起的所有 Claude preset：`low\|medium\|high\|xhigh\|max`。Haiku 4.5 用较旧的 `thinking.budget_tokens`。 |
| Gemini direct | `extra_body.extra_body.google.thinking_config.thinking_level` | `MINIMAL` 到 `XHIGH`；每个模型有自己的级距。 |
| DeepSeek、Qwen、MiniMax | `extra_body.reasoning_effort` | 每个模型有自己的级距。 |

Anthropic-via-OpenRouter preset 出厂已带有 `extra_body.cache_control: {type: ephemeral}`；你在 `controller.extra_body` 行内写的东西会深层合并叠在上面，可以关掉或替换它。

兼容 Anthropic 的端点还会自动在 system 消息与最后三则非工具的对话消息加上提示缓存标记，除非设置 `extra_body.disable_prompt_caching: true`。

原生 Anthropic provider 默认请求五分钟的提示缓存。设置 `extra_body.prompt_cache_ttl: 1h`，或在直连 Anthropic 的 preset 上选择 `cache=1h`（例如 `claude-opus-5.6@cache=1h`），即可改为请求一小时的缓存。一小时缓存的写入计费比五分钟的高，所以适合经常闲置超过五分钟后才继续的生物，不适合连续调用的生物。

各个 Claude 模型接受的设置不同，原生供应商会依模型调整请求：

- Opus 4.7、Sonnet 5、Haiku 5.5 及之后的版本，以及 Fable 和 Mythos，不会收到 `temperature`、`top_p`、`top_k`。
- 模型不接受的 `thinking.type` 会改以 `adaptive` 发送。Opus 5.5、Opus 5.6、Sonnet 5.6、Fable 和 Mythos 无法关闭 thinking（`disabled`、`between_tools`）；没有设置 `output_config.effort` 时，effort 会改为 `low`。Preset 本身会设置它，所以请同时选择 `@reasoning=low`。

无论使用哪个供应商，只要模型或内容过滤器拒绝请求，或整个输出上限都用在 thinking 上，该轮就会以 `UnusableResponseError` 结束。使用 Claude 时，输出始终不符合通过 `extra_body` 设置的 schema 也是如此。这类响应里的原生工具调用一律不会运行，请求也不会重送。被拒绝的请求再送一次通常还是会被拒绝，请编辑消息或改用其他模型。除了原生 Anthropic provider，在拒绝之前已收到的文字会保留在对话中。使用文字 `tool_format` 时，在那之前已完整输出的调用已经开始运行。

只有文档中列明的值才算拒绝：`finish_reason: content_filter`、`refusal` 消息或内容部分、Responses 状态 `incomplete` 且原因为 `content_filter`，以及 OpenAI、Azure OpenAI 或 OpenRouter 的政策类错误码。`finish_reason` 未知的回答会照常使用。

发送对话历史时，找不到的本机图片与无法使用的会话产物图片会略过，Responses 的 HTTP 与 WebSocket 请求也一样。存下的对话保留原本的参照。

Responses 传输（`codex` 用 HTTP 或 WebSocket，`openai` 设了 `websocket_mode: true`）接受框架设置 `extra_body.responses_reasoning_replay`。只有在目标接受纯文字的 `reasoning_text` 输入时才设为 `true`，包括以别名提供的兼容模型。它在转换完整历史时送回存下的 `reasoning_content`，重新连接或恢复会话之后也一样。`false` 停用纯文字送回。不写或 `null` 时，只对名称以 `deepseek-` 或 `deepseek/` 开头（不分大小写）的模型送回。其他类型的值会被拒绝。

一次回答可以有几则消息，先是进度，再是结果。它们显示为同一段文字里的不同段落。送回 ChatGPT 订阅、OpenAI 与 Azure OpenAI 时，每则各自成为一则消息，并带着自己的 `phase`（`commentary` 或 `final_answer`）；其他端点收到的文字不带它。

这三者也会交出加密的推理（`reasoning.encrypted_content`）。KT 把它和回答一起保存，并放回原来的位置送回，所以重新启动之后、换了连接或在 fork 里重新送出整段对话时，内容和服务端原本持有的对话相同。如果服务端读不了它（例如它是用另一个账号产生的），就会收到不带推理的对话。供应商自己执行的工具（例如网页搜索）的输出不会再送回。

这项设置不会打开模型的思考、不会补回缺少的推理，也不会把推理摘要或加密状态变成纯文字。它在发送请求前删除，不影响 Chat Completions 的推理处理，包括退回 HTTP 时。把它设在目标 preset 上；换到不接受纯文字推理的目标时用 `false`。程序中的 `with_model()` 会保留 `extra_body`，所以新模型的能力不同时要更新这项设置。

从 GPT-6.2 起，OpenAI 不缓存 Responses 请求顶层的 `instructions`。对这些模型，KT 把系统提示词作为输入的第一条 `developer` 消息发送，它在那里和其余内容一样会被缓存。使用 ChatGPT 订阅（没有 API key 的 `codex`）时，它仍在 `instructions` 里。

重新启动、换到另一个进程、导入文件或 fork 之后继续的会话，从开头起送出和之前相同的字节，并使用同一个 `prompt_cache_key`；生物加入或离开图时也保留自己的 key。缓存还在不在由供应商决定：过一段时间就会失效，它的另一台机器上也可能没有。

### Responses WebSocket 传输

`openai` 与 `codex` 供应商用 `extra_body.websocket_mode: true` 打开 Responses WebSocket 传输。连接资源与存活检查用 `extra_body.websocket_connection_options` 设置，值是字典或 `null`：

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

这些设置在创建供应商时验证，并复制给每条连接。它们对那个供应商实例固定不变，包括重新加载凭据与程序中 `with_model()` 的副本；单次调用的 `extra_body` 不会改变它们。两个框架 key 都会从发送的 HTTP 与 WebSocket 请求内容删除，退回 HTTP 时也一样。无效的值或未知的选项会使创建失败。

| 选项 | 默认 | 接受的值与行为 |
|---|---|---|
| `max_size` | `null` | 正整数字节或 `null`。限制每条收到的消息；`null` 取消 SDK 的接收大小上限。这不是发送请求或对话大小的上限。 |
| `max_queue` | SDK 默认：`16` | 正整数 frame 或 `null`。接收队列的高水位；`null` 停用队列流量控制。 |
| `write_limit` | SDK 默认：`32768` | 正整数字节。写入缓冲的高水位；它生成背压，不限制请求大小。 |
| `open_timeout` | 供应商超时 | 正的有限秒数或 `null`。打开连接的期限；`null` 停用。 |
| `ping_interval` | SDK 默认：`20` | 正的有限秒数或 `null`。keepalive ping 的间隔；`null` 停用 keepalive。 |
| `ping_timeout` | 供应商超时 | 正的有限秒数或 `null`。等待 pong 的时间；`null` 取消期限但仍送 ping。 |
| `close_timeout` | SDK 默认：`10` | 正的有限秒数或 `null`。关闭握手的期限；`null` 停用。 |
| `compression` | `"deflate"` | `"deflate"` 或 `null`；`null` 停用逐消息压缩。 |

另外三个框架 key 决定请求大小与传输的选择。它们在创建时验证，并从发送的内容删除：

| Key | 默认 | 行为 |
|---|---|---|
| `request_max_bytes` | `15728640`（15 MiB）；Anthropic `28000000` | 压缩内嵌图片，直到请求在这个字节数以内（超过 512,000 字节或 2000 px 的图片一律重新编码）。`0` 或 `null` 停用事先压缩。适用于 Codex 与 OpenAI 的 HTTP 与 WebSocket，以及 Anthropic。 |
| `websocket_max_message_bytes` | `null` | 通过连接发送的 `response.create` 事件的最大大小；更大的一轮改走 HTTP。服务器以代码 1009（消息太大）关闭时，会自动降到被拒绝的大小。 |
| `websocket_fallback_after` | `3` | 连续几轮 WebSocket 放弃而改用 HTTP 之后，这个对话就留在 HTTP。完成一轮 WebSocket 会归零；`0` 表示一直重试连接。 |

因字节大小被拒绝的请求（任何 HTTP 413，包括 Agent 的 HTML 页面；“payload too large”、“request_too_large”、“message too big”）会先把学到的上限降到被拒绝大小的 3/4，把图片压缩到它以下再重试；只要请求还在变小，最多三次。学到的上限之后适用于这个供应商、它的子代理与它的其他模型的每个请求，即使 `request_max_bytes: 0`。

之后仍被拒绝，或因内容被拒绝（无效、不支持或过多的图片，超过长度的字段）的请求，会在有任何输出之前删除被拒绝的内容再重试：先是最新一条带图片的消息里的图片，再来是所有图片，最后是最新一轮工具。删除处放入一条附有供应商错误的注记，存下的对话也做同样的修改，所以之后的轮次不会再发送它。经过这一切仍因大小被拒绝时，退到上下文压缩。

OpenAI 与 Codex 的供应商超时默认是 **300 秒**，或传给 provider Python 构造函数的 `timeout`。在这里设置 `open_timeout` 或 `ping_timeout` 只覆盖对应的连接期限。这些是连接与心跳的设置，不是完成生成的期限：有响应的 WebSocket 可以继续生成更久；上游的生成期限仍然适用。

布尔值、非有限的数字、零或负的限制，以及 `proxy` 或 `additional_headers` 这类无关的连接参数都会被拒绝。

服务器会在 60 分钟后结束连接，所以遇到超过 50 分钟的连接时，下一次请求会建立新连接并发送完整历史。

恢复机制随 WebSocket 模式打开。供应商把非空的文字交给调用端（通常是控制器）之前，传输失败或 `websocket_connection_limit_reached` 允许在新连接上以完整历史最多重送一次结果不明的请求。`response.created` 这类内部 metadata、推理与暂存的客户端函数调用不会结束这个时段；失败尝试的状态会丢弃。工具默认允许重送请求，包括图片生成与不认识的服务器工具类型。原本的生成可能已经开始，所以这一次有限的重试可能使远程重复生成；它不保证恰好运行一次。

文字一交出，重试时段就结束，即使它还没出现在界面上：控制器可能已依它运行命令或分派工具。取消与服务器的最终错误会停止恢复。带 `background: true` 的已发送请求，或明确声明 `request_replay: forbid` 的服务器运行工具，在结果不明的失败后不会自动重送；不必等工具开始事件到达，这项保护就有效。明确的协议、政策、消息大小与应用专用的 WebSocket 关闭代码也是最终的；重试不会绕过这些限制。在响应事件之前以 `previous_response_not_found` 明确拒绝增量时，允许立刻以完整历史恢复。连接到期也立刻恢复；暂时的传输错误使用重试规则的退避与抖动。即使不允许重送，到期的连接也会关闭。

重复运行服务器端的工具可能造成无法接受的副作用时，工具整合必须声明 `request_replay: forbid`。这是允许或不允许重新发送模型请求，不是宣称工具具有幂等性，也不是重试本机工具或整个用户轮次。客户端函数调用会暂存到响应成功，所以它们的声明不会阻止交出文字之前的重送。直接使用 `ResponsesWSSession.stream_turn()` 的程序收到原始事件：任何交出的事件都会结束它的重送时段。

实现可以把类属性 `BaseTool.request_replay` 设为 `"allow"` 或 `"forbid"`。配置文件可以往两个方向覆盖这个默认：

```yaml
tools:
  - name: my_provider_tool
    type: custom
    module: ./tools/my_provider_tool.py
    class: MyProviderTool
    options:
      request_replay: forbid
```

在程序中创建时用 `MyTool(config=ToolConfig(request_replay="forbid"))`，`ToolConfig` 来自 `kohakuterrarium.modules.tool.base`。自定义与包工具的设置接受同一个保留选项，不会转给工具的构造函数。Studio 里没有这个字段的控件。

原始的 `extra_body.tools` 条目也可以带 `request_replay: allow | forbid`。只有最后选定的工具栏表决定 WebSocket 的恢复。框架会从发送的 HTTP 与 WebSocket 工具规格删除这个字段；无效的声明会被拒绝。选定的规则在那个请求的各次 WebSocket 尝试中固定不变；修改适用于之后的请求。

失败的 WebSocket 尝试生成的图片会丢弃，图片结果只在成功的尝试之后发布。只是支持 Responses 的 background API 不会打开后台模式；只有请求真的带顶层 `background: true` 才触发那项保护。

恢复停止的日志包含 `stop_reason`、`blocked_tools`、`max_retries`、`submissions`、`uncertain_replays` 与交付／事件状态，可以分辨是工具规则阻挡还是恢复预算用完。

`retry_policy.max_retries` 限制整个逻辑请求的额外发送次数，包括缓存恢复与退回 HTTP；零表示停用自动重试。退回 HTTP 时停用 SDK 隐藏的重试，所以所有发送共享同一份预算。不会另外加上总生成期限。一旦尝试过发送，用完重新连接就不再转到 HTTP 或供应商的其他重试，即使重新连接本身在发送前就失败。完全发生在发送之前的失败，仍可以重试连接与退回 HTTP；连接忙碌时走 HTTP 的情形也一样。退回之后，重试都留在 HTTP。

Studio 在生成指示里显示暂时的模型连接恢复或等待重试标签，并保留后台工作数量。下一次尝试的第一个正常响应事件到达时，它回到生成状态；完成、失败或取消时清除。它只属于当前生物与分支的主控制器，连上时会还原，绝不加入聊天历史。

### Input

Dict 字段：`{type, module?, class?, options?, ...类型专属 key}`。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | `"cli"` | `cli`、`cli_nonblocking`、`tui`、`none`、`custom`、`package`。音讯/ASR 输入是 custom/package 模块。 |
| `module` | str |（无）| 给 `custom` (例如 `./custom/input.py`) 或 `package` (例如 `pkg.mod`) 用。 |
| `class` | str |（无）| 要使用的类。在 Python 里，这个字段叫 `class_name`。 |
| `name` | str |（无）| 用于没有 `module` 的 `type: package`：已安装包里这个名称的输入。这个名称也可以直接写成 `type`。 |
| `options` | dict | `{}` | 模块专属选项。也可以直接写在 `type` 旁边，写在那里的优先。 |
| `prompt` | str | 生物的名字加上 `> ` | CLI prompt (用于 `cli` 与 `cli_nonblocking`；Rich CLI 跟 TUI 会忽略)。 |
| `exit_commands` | list[str] | `[]` | 除了 `/exit` 之外，结束输入的整行文字，不分大小写（`cli` 与 `cli_nonblocking`；Rich CLI 与 TUI 会忽略）。 |
| `timeout` | float | `0.1` | 每隔几秒看一次有没有新的一行（`cli_nonblocking`）。 |

### Output

支持一个默认输出，加上选用的 `named_outputs` 做侧通道 (例如 Discord webhook)。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `type` | str | `"stdout"` | `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`、`none`、`custom`、`package`。`none` 不打印任何东西：生物的提问在服务器（`kt serve`、应用）里会等你回答，在 `kt run` 则不等回答就继续。 |
| `module` | str |（无）| `custom`/`package` 输出模块用。 |
| `class` | str |（无）| 要使用的类。在 Python 里，这个字段叫 `class_name`。 |
| `name` | str |（无）| 用于没有 `module` 的 `type: package`：已安装包里这个名称的输出。这个名称也可以直接写成 `type`。 |
| `options` | dict | `{}` | 模块专属选项。也可以直接写在 `type` 旁边，写在那里的优先。 |
| `controller_direct` | bool | — | 没有作用。旧设置中写 `false` 仍可加载，会记录一条警告；文字送到默认输出。 |
| `named_outputs` | dict[str, OutputConfigItem] | `{}` | Named 侧输出。每个 item 结构跟默认相同。 |

内置输出的选项：

- `stdout`：`prefix`（`""`）、`suffix`（`"\n"`）、`stream_suffix`（`""`）、`flush_on_stream`（`true`）。
- `stdout_prefixed`：与 `stdout` 相同，`prefix` 是 `"Assistant: "`。
- `console_tts`：`char_delay`（每个字符几秒，`0.02`）。

### 工具

工具条目的 list。每条可以是 dict 或简写字符串 (同名的内置工具)。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str |（无）| 工具名 (必填)。如果 `type: trigger`，必须与触发器的 `setup_tool_name` 相符。 |
| `type` | str | `"builtin"` | `builtin`、`trigger`、`custom`、`package`。 |
| `module` | str |（无）| 给 `custom` (例如 `./custom/tools/my_tool.py`) 或 `package` 用。 |
| `class` | str |（无）| `custom`/`package` 要使用的类。在 Python 里，这个字段叫 `class_name`。 |
| `doc_mode` | str | 生物的 `tool_doc_mode` | `brief`、`standard` 或 `full`，只用于这个工具。 |
| `doc` | str | — | 没有作用。旧 config 写了它会加载并给出警告。要给工具写自己的文档，放在生物文件夹的 `prompts/tools/<name>.md`。 |
| `options` | dict | `{}` | 工具专属选项。对内置工具，`timeout`、`background_after`、`max_output`、`working_dir`、`env` 与 `notify_controller_on_background_complete` 这类顶层 key 会对映到 `ToolConfig`；`working_dir` 是 `bash` 与 `python` 命令运行的文件夹：相对路径以生物的工作文件夹为准，`~` 与变量会展开，指到的不是文件夹时生物不会加载，并说明原因；`background_after`（默认 60 秒，0 = 关闭）是没给 `timeout` 的 `bash` 或 `python` 转到后台的时间；`timeout` 默认 60 秒，`max_output` 是生物拿到的回答最多多少字节，0 为全部：默认 98304（约 25,000 Token；每字节 Token 较多的文字，如中文或数字，会更早截断），`bash` 与 `python` 默认 32768，给出开头与结尾，截断时回答里会写明存有全部内容的文件；其余的 key 留在 `config.extra`。 |

工具类型：

- `builtin`：依 `name` 对内置工具目录做解析。
- `trigger`：让生物可以在运行中自己装上这种触发器。`name` 必须与触发器的 `setup_tool_name` 相符。出厂 setup 工具：`add_timer` (TimerTrigger)、`watch_channel` (ChannelTrigger)、`add_schedule` (SchedulerTrigger)。
- `custom` / `package`：从 `module` + `class` 加载类。

供应商原生工具依当前后端的 `provider_native_tools` 声明自动加入。生物不需要在 `tools:` 列出这种工具，除非要覆盖它的选项。内置的例子是用 ChatGPT 或 Grok 订阅的生物得到的 `image_gen`（这些 backend 提供的一般工具）。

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
| `name` | str |（无）| 子代理识别字。 |
| `type` | str | `"builtin"` | `builtin`、`custom`、`package`。 |
| `module` | str |（无）| 给 `custom`/`package` 用。 用 `package` 而不写它时，由已安装包的清单说明 `name` 在哪里。 |
| `config` | str |（无）| 模块里具名的 config 对象 (例如 `MY_AGENT_CONFIG`)。YAML key 是 `config`；存到 dataclass 属性 `config_name`。 |
| `description` | str |（无）| 父代理提示词里用到的描述。 |
| `tools` | list[str] | preset 的值，否则 `[]` | 子代理被允许使用的工具。对内置子代理写 `[]` 表示没有工具。 |
| `can_modify` | bool | preset 的值，否则 `false` | 在父代理的列表中标明这个子代理会改文件。它不限制任何东西，限制靠 `tools`。 |
| `interactive` | bool | `false` | 没有作用。旧设置中写 `true` 仍可加载，会记录一条警告，子代理以一般子代理运行。 |
| `output_to`、`output_module` | str | — | 没有作用。设置了它们的旧设置仍可加载，会记录一条警告；结果交给父生物。 |
| `return_as_context` | bool | `false` | 没有作用。旧设置中写 `true` 仍可加载，会记录一条警告；结果总是交给父生物。 |
| 其他内联字段 | 各异 | 各异 | 下一张表的字段，由加载器收进 `SubAgentConfigItem.options`。 |
| `options` | dict | `{}` | 内联字段的另一个位置。条目上直接写的字段优先。 |

内联字段。默认值是非内置条目的；内置的子代理有自己的默认值：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `system_prompt`、`prompt_file` | str | `""` | 角色文字，或写着它的文件。 |
| `extra_prompt`、`extra_prompt_file` | str | `""` | 加在角色文字后面的文字。 |
| `model` | str | 父代理的 | 模型 selector。 |
| `max_turns` | int | `0` | 最多几轮。`0`：不限。 |
| `timeout` | float | `0` | 最多几秒。`0`：不限。 |
| `plugins` | list | `[]` | 它的[插件](#插件)。 |
| `default_plugins` | list[str] | `[]` | 内置插件的名称，或 `auto-compact`。 |
| `compact` | dict | 无 | 它自己的压缩，见下文。 |
| `fork_context` | bool | `false` | 从父代理的对话开始。 |
| `memory_path` | str | 无 | 放它的记忆文件的文件夹。 |
| `tool_format` | str | 父代理的 | `bracket`、`xml` 或 `native`。 |
| `notify_controller_on_background_complete` | bool | `true` | 见下文关于后台工作完成的说明。 |
| `budget_inherit` | bool | `true` | 共享父代理的 `max_iterations`。 |
| `budget_allocation` | int | 无 | 改用自己的一份预算。 |

简写：裸字符串会被视为内置子代理名称：

```yaml
subagents:
  - explore
  - critic
```

对内置名称，以及带 `module` 与 `config` 的条目，写出的每个字段会取代 preset 或模块里的同一字段，其余保持不变。`system_prompt` 或 `prompt_file` 取代整段角色文字，`extra_prompt` 或 `extra_prompt_file` 加在它后面；`tools`、`plugins` 这类列表会取代整个列表。留空的字段不改变任何东西；`model:` 留空表示使用父代理的模型。模块里的对象自己写的相对提示词文件，先在生物的文件夹找，再到模块旁边与它上层的文件夹找，直到有 config 的那一层。

没有意义的字段会在生物加载时的警告、聊天上方的一行提示、`kt doctor <creature>` 和 `ValidationReport.warnings` 里写明，包括未知的名称，以及没有任何地方读取的 `temperature`、`stateless: false`、`modifying_tools` 与 `context_mode`。

纯 YAML 内联设置：使用不带 `module`/`config` 的 `type: custom`；条目中未知字段会保留在 `SubAgentConfig.extra`。条目有自己的提示词、模块或工具却没有 `type: custom` 时，严格模式会抛出 `ConfigError`：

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

检查型 preset `explore`、`critic` 与 `fork` 只使用 `read`、`glob`、`grep` 与 `tree`，预算为 `turn_budget: [12, 0]`、`tool_call_budget: [40, 0]`（只提醒，没有硬性限制），没有 `max_turns` 或 `timeout`，也不自动压缩。`fork` 不写条目也会注册，除非 `fork_enabled: false`；它获取父代理的有效上下文，默认 `model: inherit`，使用独立的供应商。`explore` 与 `critic` 从新的任务上下文开始。服务型 preset（`summarize`、`memory_read`、`memory_write`）使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 与 `tool_call_budget: [75, 100]`。见[子代理指南](../guides/sub-agents.md)。

后台完成的通知：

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

设为 `false` 时，后台工作照常发送活动、日志与输出更新，但完成时不会再把新的事件推进控制器循环。

子代理选项字段还包括运行时与共享预算控制：

- `default_plugins: ["auto-compact"]`：展开为 `compact.auto`；当子代理的 `compact:` 需要自动触发时使用。
- `plugins: [{name: budget, options: {...}}]`：统一运行时预算插件。选项包括 `turn_budget: [soft, hard]`、`tool_call_budget: [soft, hard]`，可选的 `walltime_budget: [soft, hard]`（秒），以及可选的 `cost_budget: {soft, hard}`（美元）。
- `budget_inherit: true`（默认）：如果父级存在共享旧式 iteration budget，子代理会复用它。
- `budget_allocation: N`：子代理得到一份新的独立旧式 `N` turn 预算。
- `budget_inherit: false` 且无 allocation：子代理不使用父级共享旧式预算。

子代理的 `compact:` 用[压缩](#压缩)的字段，但默认值不同：`threshold` `0.75`、`target` `0.5`、`keep_recent_turns` `4`、`cooldown_seconds` `20`，`max_tokens` 是它的模型的上下文大小。没有这个块就不压缩。

### 触发器

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `type` | str |（无）| `timer`、`schedule`、`context`、`channel`、`custom`、`package`。 |
| `name` | str |（无）| 触发器的名称，也是它的 id。子层 config 依它取代继承来的触发器。没有 `module` 的 `type: package` 用已安装包里这个名称的触发器。同一份列表里的名称不能重复。 |
| `module` | str |（无）| 给 `custom`/`package` 用。 |
| `class` | str |（无）| 要使用的类。在 Python 里，这个字段叫 `class_name`。 |
| `prompt` | str |（无）| 触发器触发时注入的默认提示词。 |
| `options` | dict | `{}` | 触发器专属选项。 |

条目可以只写名称：`triggers: [timer]`，已安装的包提供的触发器也可以。`schedule`、`channel`、`custom` 和 `package` 只写名称不够。

没有写 `name` 时，KT 用类型和类组成 id：`timer_builtin`，第二个是 `timer_builtin_2`。列表里有两个条目的 `name` 相同时，只有最后一个会运作；`kt doctor`、对话上方的一行字和日志都会说出来。

各类型常见选项：

- `timer`：`interval` (秒，默认 `60`)、`immediate` (bool，默认 `false`)。
- `schedule`：`daily_at`（`"HH:MM"`，24 小时制）、`hourly_at`（第几分，`0` 到 `59`）、`every_minutes`（`1` 到 `1440`，从午夜算起）三者择一。三种都可以加上 `days`（可选）：星期（`mon` 到 `sun`）、日期（`1` 到 `31`）和 `last` 的列表，列表里的每一天都触发；不写就是每天。当月没有的日期，算作当月最后一天。
- `context`：上下文改变时触发，会等 `debounce_ms`（int，默认 `100`）毫秒没有新的变化才触发。
- `channel`：`channel` (名称)、`filter_sender` (选用)。

要让生物自己定时间，在 `tools` 条目里用 `type: trigger, name: add_schedule` 给它这个工具 (见 [工具](#工具))。

### 压缩

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `enabled` | bool | `true` | 打开自动压缩；关闭后仍可手动运行 `/compact`。 |
| `max_tokens` | int | 模型的 `max_context` | 窗口大小，下面的比例都以它计算。写在这里的数字在换模型之后仍然有效，除非新模型的窗口更小。 |
| `threshold` | float | `0.8` | 达到 `max_tokens` 多少比例时启动压缩。 |
| `at_most` | int | 无 | 这个 Token 数小于窗口比例时，到这个数就开始压缩；`target` 也改以它计算比例。 |
| `target` | float | `0.5` | 压缩后的目标比例；预算允许时近期轮次仍原样保留。 |
| `keep_recent_turns` | int | `8` | 原样保留的轮次数。 |
| `cooldown_seconds` | float | `30` | 两次自动压缩之间最短隔几秒。没有结果的压缩之后，每多失败一次就加倍，最长十分钟。 |
| `compact_model` | str | 设置里的 | 撰写摘要的模型。没有写时用设置里**压缩用的模型**（`llm_profiles.yaml` 的 `compact_model:`），再没有就用生物自己的；`inherit` 一律是生物自己的。 |
| `when_idle` | int | 设置里的 | 从多少 token 起，在生物闲置时把对话压缩一次：在供应商的缓存快到期时，而且只在比较便宜时（[闲置时压缩](../guides/sessions.md#闲置时压缩)）。`0` 表示从不。没有写时用所有生物的设置（`llm_profiles.yaml` 的 `compact_when_idle:`），一开始是关闭的。 |

### 输出接线

框架层级路由条目的 list。每一轮结束时，框架会组一个 `creature_output` `TriggerEvent`，直接推进每个目标生物的事件队列，完全绕过频道。讨论见 [生态瓶指南：输出接线](../guides/terrariums.md#输出接线) 与 [用法模式：pattern 1b](../concepts/patterns.md)；这一节是 config 参考。

条目字段：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `to` | str |（无）| 目标生物名称，或魔术字符串 `"root"`。 |
| `with_content` | bool | `true` | 设为 `false` 时不附上内容（`content` 是空的），只通知有这件事。 |
| `prompt` | str \| null | `null` | 送给对方的文字，可以用变量。没有写时，依 `with_content` 用默认的。 |
| `prompt_format` | `simple` \| `jinja` | `"simple"` | `simple` 用 `str.format_map`；`jinja` 用 `prompt.template` 渲染 (支持条件式 / filter)。 |
| `allow_self_trigger` | bool | `false` | 目标是生物自己时也送达。 |

模板变量 (两种格式都有)：`source`、`target`、`content`、`turn_index`、`source_event_type`、`with_content`。

来源的轮次失败、被插件停止或被中断时，不论用哪个模板，结果后面都会接一行说明，例如 `[Note: the sender did not finish this turn. It was interrupted.]`。正常结束的轮次没有这行，除非它一句话也没说就结束了：那时这行会说明这一点。接成一圈的生物不会一直互相唤醒：因为自己通报过的失败而再次失败的生物，不会再通知别人。

一轮结束时，如果它的子代理或后台工具还在工作，就不发送任何东西；拿到它们结果的那一轮才会发送。继续运行的命令（例如服务器）不会挡住任何东西。

简写：裸字符串等同于 `{to: <str>, with_content: true}`：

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

- 只有生物跑在生态瓶里时才有意义。独立生物设了 `output_wiring` 也不会发出任何东西 (resolver 是生态瓶运行时挂上去的；独立 Agent 拿到的是 no-op resolver，只会记进日志一次)。
- 未知 / 停掉的目标会被记进日志然后跳过；不会往源头生物的 turn finalisation 丢例外。
- 源头的 `_finalize_processing` 会立刻跑完：事件会立刻排进每个目标的队列，不会因为某个接收者慢就把源头卡住。

### 终止

任何非零门槛都会生效，从生物启动时算起。达到其中一个时，生物结束并说明是哪一个；重新启动后从零算起。输出含有关键字时，关键字比对会停下 Agent。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `max_turns` | int | `0` | 总共几轮。 |
| `max_tokens` | int | `0` | 启动以来所有模型调用的输入与输出 Token，含子代理与压缩。每次模型调用之前检查，所以最后一次可能超过。 |
| `max_duration` | float | `0` | 秒，不含等待人回答的时间。 |
| `idle_timeout` | float | `0` | 只在等待的秒数：没有轮次、没有后台工作或子代理在运行、没有等你回答的问题、没有在等服务恢复，也没有暂停。 |
| `keywords` | list[str] | `[]` | 输出里有这些字就停止，区分大小写。 |

### 生物 config 里的 MCP server

这只生物自己的 MCP server，启动时连接。`~/.kohakuterrarium/mcp_servers.yaml` 的全局目录（由 `kt config mcp` 管理）用同一套 schema，每只生物也都会得到里面的 server；这里有同样 `name` 的条目时，以这里的为准。

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str |（无）| Server 识别字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是现代 HTTP MCP 首选；`http`/`sse` 是旧式 SSE alias。 |
| `command` | str |（无）| stdio 运行文件。 |
| `args` | list[str] | `[]` | stdio 参数。 |
| `env` | dict[str,str] | `{}` | stdio 环境变量。 |
| `cwd` | str | 工作文件夹 | stdio 服务器运行的文件夹；相对路径从工作文件夹算起。 |
| `url` | str |（无）| `streamable_http`、`http` 或 `sse` transport 的 URL。 |
| `headers` | dict[str,str] | `{}` | 发到 `url` 的 HTTP header，例如 `Authorization`。 |
| `connect_timeout` | float | 不限 | 连接最多花几秒。 |

### 插件

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str |（无）| 插件识别字。 |
| `type` | str | `"package"` | `custom` 是文件，`package` 是 Python 模块。没有 `module` 的条目不看它。 |
| `module` | str |（无）| 给 `custom` (例如 `./custom/plugins/my.py`) 或 `package` 用。 |
| `class` 或 `class_name` | str |（无）| 要 instantiate 的类。插件两个 key 都接受（见 `bootstrap/plugins.py`）；其他模块一律用 `class`。 |
| `description` | str |（无）| 自由格式 metadata。 |
| `options` | dict | `{}` | 插件专属选项。 |
| `enabled` | bool | `true` | `false` 加载插件但先不启用。 |

没有 `module` 的条目，或裸字符串，指的是内置插件，没有的话才是已安装包里的插件。

插件也可以在运行中加入控制器命令与终止投票；那些是 Python 层的扩展点，不是生物 YAML 的字段。

### 历史搜索

```yaml
history:
  embedding:
    provider: model2vec       # auto、model2vec、sentence-transformer、api 或 none
    model: "@best"            # preset 别名或 HuggingFace 路径
```

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `provider` | str | `"auto"` | `model2vec`（不用 torch）、`sentence-transformer`（torch，质量较高）、`api`（OpenAI 兼容的 embedding endpoint）或 `none`（只比对文字）。`auto` 依序用 `model2vec`、`sentence-transformer` 中已安装的第一个，都没有就是 `none`。 |
| `model` | str | 依供应商 | `model2vec` 是 `@multilingual-best`，`sentence-transformer` 是 `@base`，`api` 是 `text-embedding-3-small`。 |
| `dimensions` | int | 模型的值 | 较短的向量（`sentence-transformer`、`api`）。 |
| `device` | str | `"cpu"` | 模型在哪里运行（`sentence-transformer`）。 |
| `base_url` | str | `https://api.openai.com/v1` | Endpoint（`api`）。 |
| `api_key_env` | str | `"OPENAI_API_KEY"` | 密钥放在哪个环境变量（`api`）。 |
| `api_key` | str |（无）| Key 本身（`api`）。 |

已经有向量的会话沿用创建向量时的设置。

写在 `memory:` 底下的 `embedding` 是这个块的旧位置，读法相同；同一个配置文件两处都写时以 `history:` 为准；无论写在哪一处，生物自己的设置都优先于它继承的设置。

Preset 别名：

- `model2vec`：`@tiny`、`@base`、`@retrieval`、`@best`、`@multilingual`、`@multilingual-best`、`@science`。
- `sentence-transformer`：`@tiny`、`@small`、`@base`、`@nomic`、`@gemma`、`@multilingual`。

### 继承规则

`base_config` 走前面路径解析规则。留空（`null`）的 key 保留继承值。合并用一套规则套在所有字段上：

- **纯量**：子层覆盖。
- **Dict** (`controller`、`input`、`output`、`history`、`compact`…)：浅层合并；子层 key 在顶层覆盖父层。
- **以 identity 为 key 的 list** (`tools`、`subagents`、`plugins`、`mcp_servers`、`triggers`)：依 `name` 联集。撞名时**子层胜出**并原地取代 base 条目 (保留 base 顺序)。没 `name` 的项目会串接。
- **其他 list**：子层取代父层。
- **提示词文件**：`system_prompt_file` 沿继承链串接；行内 `system_prompt` 最后附上。
- **`reasoning_effort`**：子层在模型上写了档位 (`llm: <model>@reasoning=max`) 时，不继承父层的值。

两个可以退出默认行为的命令：

| 命令 | 效果 |
|-----------|--------|
| `no_inherit: [field, …]` | 列出的字段抛弃继承值。对纯量、dict、identity list、提示词链都适用。 |
| `prompt_mode: concat \| replace` | `concat` (默认) 保留继承提示词文件链 + 行内；`replace` 清空继承提示词，等同 `no_inherit: [system_prompt, system_prompt_file]`。 |

**示例。**

覆盖某个继承来的工具但不取代整份列表：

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

为特殊人格完全取代提示词：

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
  tools/                # 自定义工具模块 (惯例)
  memory/               # context 文件 (惯例)
  subagents/            # 自定义子代理 config (惯例)
```

这些子文件夹名称只是惯例。Loader 通过 `ModuleLoader` 依每个 `module:` 路径相对于 Agent 文件夹解析（只有 base config 的文件夹才有该文件时，则相对于那里），并不会自动扫 `tools/` 或 `subagents/`，所以每个自定义模块都必须在 `config.yaml` 里声明。

### 生成上限

```yaml
spawn:
  first: 16            # 从 0 起的整数，或 unlimited
  ratio: 0.5           # 0 到 1
  limit: 4             # 从 0 起的整数，或 unlimited
```

第 n 代的生物底下可以有 `floor(first * ratio^(n-1))` 只活着的生物，孩子的孩子也算。
特权生物生成的是第 1 代。到 0 时该生物没有 `group_add_node`。

- `first`、`ratio`：这只生物底下整条线的规则。只看一条线最上面那只，也就是不由其他
  生物生成的那只。没写的就用整个 KT 的值。
- `limit`：只给这只生物的数字，取代规则。特权生物没有上限，会忽略它。

整个 KT 的值在设置里 (网页的“行为”、`kt ui` 的 Spawned creatures)，也可以用
[`kt config spawn`](cli.md#kt-config-spawn) 改，存在 `~/.kohakuterrarium/spawn.json`：

```json
{ "first": 16, "ratio": 0.5 }
```

[工作节点](../guides/laboratory.md#对每台机器都有效的设置)上的生物用主机的值。

被派生的生物，自己的设置只看 `limit`，而且只能降低规则给它的数字。见
[特权节点](../concepts/multi-agent/privileged-node.md#团队可以长多大)。

### 频道消息什么时候读

在听一个频道的每只生物都会收到每条消息。这里决定谁立刻读，也就是为它开一个回合；
其他生物稍后把收到的一起读。

| 消息 | 立刻读的 |
|---|---|
| 用 `@名字` 点名，或回复一条消息 | 被点名的，以及被回复的那只 |
| 有 `@all` | 所有生物 |
| 用户写的，没有点名 | 正在对话的：最近 3 个回合内在这个频道写过。一只都没有时，所有生物 |
| 生物写的，没有点名 | 唯一的另一个监听者。有好几只在听时，没有。配方的 `root` 每个频道都听，旁边有其他监听者时不算。生物还欠生成它的那只一个回答时，那只也会立刻读 |

频道安静 60 秒，或累积 10 条时，生物就读等着它的消息，但离上次这样读至少隔 3 分钟。
它为了别的事开始的回合，或正在进行的回合，会顺便带上。等着的消息跟会话一起保存，
重启不会丢失。数字和规则都能改：

```yaml
# 写在配方的频道
channels:
  review:
    description: 要看的修改
    attention:
      mode: addressed      # 如上；everyone：每条都立刻读；
                           # named：只有被点名才立刻读
      quiet_seconds: 60
      messages: 10
      pause_seconds: 180
      active_turns: 3
      members:
        archivist: named   # 只写模式，或写同样的字段
```

```yaml
# 写在生物的配置，用频道名称
attention:
  review: named
  alarm: { quiet_seconds: 10, pause_seconds: 0 }
```

没写的字段，依次看：频道的 `members`、生物的配置、频道、整个 KT。用 `named` 时，没点到名的
消息会等到别的事开始一个回合。

整个 KT 的值在设置里（网页的“行为”、`kt ui` 的“频道消息”），也可以用
[`kt config attention`](cli.md#kt-config-attention) 改，存在 `~/.kohakuterrarium/attention.json`。
工作节点上的生物用主机的值。频道和成员各自的设置在频道的成员那里和关系图里，会跟着会话保存，
从它做成的配方也会带上。

`group_send`、输出接线和暂停中的生物不受影响。别人聊天不会叫醒 Gems（[什么时候醒来](../guides/gems.md#什么时候醒来)）。

---

## 节点进程 (`node.json`)

服务器（`kt web`、`kt serve`、`kt app`）让生物在单独的进程里运行，也可以在服务器自己的进程里运行。
在设置（行为 → 高级 → 生物在哪里运行）、用 [`kt config node`](cli.md#kt-config-node)
或在 `~/.kohakuterrarium/node.json` 里选择：

```json
{ "process": "same", "idle_minutes": 15 }
```

- `separate`（默认）：生物卡住自己的进程时页面仍然有反应；那个进程结束时，KT 会重新启动它并打开
  它的会话。每个账号一个进程，各约 60 MB；两种方式下一只生物都约占 3 MB。
- `same`：一个进程做所有事，省下这些内存。生物卡住或结束这个进程时，页面也一起停下。
- `idle_minutes`（默认 15；`0` 表示从不）：有[账号](../guides/authentication.md)时，账号的进程这么多
  分钟没有事做就会结束，账号需要时再启动。没有账号时它一直运行。

服务器在启动时读取；环境变量 `KT_NODE_PROCESS` 优先于文件。Android 上一切都在同一个进程里。
`kt run` 不使用它。进程结束时会发生什么，见
[Serving](../guides/serving.md#让生物在自己的进程里运行)。

---

## 位置与搬走的文件夹 (`places.json`)

`~/.kohakuterrarium/places.json` 列出这个 KT 待过的地方：它自己的文件夹、用户的主目录和会话文件夹。KT 在新的地方启动时写下它，并靠它找到存下来的路径。`moved` 是用 [`kt config moved`](cli.md#kt-config-moved) 告诉它的文件夹：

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

KT 的每个进程有东西要记录时，会在 `~/.kohakuterrarium/logs/` 里建立一个文件。会运行一段时间的
程序（服务器、worker、终端里的会话）在启动半分钟后、之后每天一次，在后台删掉旧的文件。
在设置（网页：文件；`kt ui`：Log files）、用 [`kt config logs`](cli.md#kt-config-logs)
或在 `~/.kohakuterrarium/logs.json` 里改天数：

```json
{ "keep_days": 30 }
```

- `keep_days`（默认 30）：从文件的最后一行算起的天数。`0` 表示全部保留。
- 空的文件一天后删除。
- 仍在运行的进程的文件会留下；不是 KT 自己命名的文件
  （`2026-12-23_101500_pid4242_1a2b3c4d.log`）、子文件夹里的东西和链接也会留下。`logs`
  文件夹本身是链接时，什么都不删。

---

## 生态瓶配置 (`terrarium.yaml`)

由 `kohakuterrarium.terrarium.config.load_terrarium_config` 加载。

<!-- kt-docs: not run: the fields and their types -->
```yaml
terrarium:
  name: str
  max_creatures: int     # 默认 0：不限
  root:                  # 选用：指定图中面向用户的特权节点
    base_config: str     # 或任何 AgentConfig 字段直接行内写
  creatures:
    - name: str
      base_config: str   # 旧别名：`config:`
      privileged: bool   # 默认 false
      parent: str        # 创建它的成员
      channels:
        listen: [str]
        can_send: [str]
      output_log: bool         # 默认 false
      output_log_size: int     # 默认 100
                               # 以及任何 AgentConfig 覆盖
  channels:
    <name>:
      description: str
      creator: str       # 它属于哪个成员
      closed: bool       # 默认 false
      attention: str | dict   # 它的消息什么时候读；默认跟 KT 一样
    # 或简写，字符串就是 description：
    # <name>: "description"
```

> 所有图频道都是广播：每个监听者都收到每一次 send。旧的 `type:`
> 字段在引擎层被忽略，新 config 应该省略。

> **recipe 不携带任何 Drive 字段。** 一个 `terrarium.yaml` recipe 只是
> 图建构的黏合——生物、频道、接线。它从不设置 Drive 运行时、选择
> 注册项或播种 Drive 记录。Drive 运行时设置是一个显式的 `Terrarium(...)`
> 建构函数参数（被托管的产品从
> [`drive-settings.yaml`](#drive-设置-drive-settingsyaml) 解析它）。因此
> 把同一个 recipe 套用到两个引擎上可能生成不同的 Drive 能力。所有既有
> recipe 在零 Drive 感知下仍逐字节有效。

生态瓶字段摘要：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str | `"terrarium"` | 生态瓶名称。 |
| `max_creatures` | int | `0` | 图里最多有多少只生物，超过就拒绝生成。`0`：不限。 |
| `root` | object | `null` | 选用的 inline Agent 设置，被提升为图中面向用户的特权节点，带标准的 `report_to_root` 接线。也接受 `output_log` 与 `output_log_size`，和一般生物一样。 |
| `creatures` | list | `[]` | 跑在生态瓶里的生物。 |
| `channels` | dict | `{}` | 共享频道声明。 |

生物条目字段 (也接受任何 AgentConfig 字段直接行内写，例如 `system_prompt_file`、`controller`、`output_wiring` 等等)：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `name` | str |（无）| 生物名称。 |
| `base_config` (或 `config`) | str |（无）| Config 路径 (Agent config)。 |
| `privileged` | bool | `false` | 让这个成员成为[特权节点](../concepts/multi-agent/privileged-node.md)。没有它，成员只能管理自己派生的生物。 |
| `parent` | str |（无）| 这个成员属于谁，就像是由对方派生的一样：对方能管理它和它下面的生物。`root` 指的是 root。`spawn` 没写的部分沿用对方的上限。 |
| `generation` | int | 从 `parent` 算出 | 在创建者这条线上的第几代，下面能有几只生物由它算出：没有 `parent`，或 `parent` 是特权生物时是 1。 |
| `channels.listen` | list[str] | `[]` | 生物消费的频道。 |
| `channels.can_send` | list[str] | `[]` | 生物能发布的频道。特权生物能发布到每一条频道。 |
| `output_log` | bool | `false` | 把生物最近说的和做的留在内存里，给把 KT 当成库使用的程序读：[`creature.get_log_entries()` 与 `creature.get_log_text()`](python.md)。记录留在生物运行的地方，恢复之后从空的开始。 |
| `output_log_size` | int | `100` | 记录保留几条，超过时最旧的先丢掉。一条是一段文字或一个活动，例如一次工具调用。 |
| `output_wiring` | list | `[]` | 框架层级把这只生物轮次结束的输出自动送给其他生物。条目形状见 [输出接线](#输出接线)。 |

配方写了团队里没有的东西时仍然会运行：`listen` 或 `can_send` 里的频道既没有声明、也不是成员的名称，`output_wiring` 的目标不是任何生物的名称，或 `parent`、`creator` 写的不是成员。对话上方的一行字、`kt run`、`kt ui` 和 `kt doctor <recipe>` 都会说出来；看起来写错的键，以及 `root:` 底下的 `name`（root 永远叫做 `root`）也一样。

频道条目字段：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `description` | str | `""` | 会写在频道拓扑提示词里。 |
| `creator` | str |（无）| 频道属于哪个成员。这个成员和它上面的生物可以修改、关闭、删除它。没写时属于特权生物。 |
| `closed` | bool | `false` | 只有创建者、它上面的生物和特权生物能加入成员。 |
| `attention` | str \| dict | 跟 KT 一样 | [它的消息什么时候读](#频道消息什么时候读)；`members` 用名字写个别的生物。 |

所有图频道都是广播：每个监听者都收到每一次 send。
旧的 `type:` 字段仍会被解析，但引擎层直接忽略；新设置请省略它。

自动创建的频道：

- 每只生物一条以它名字命名的频道（DM 用，通过 `send_channel`）。
- 设了 `root:` 时多一条 `report_to_root` 频道，并把图中其他每只生物
  接线为可送往该频道、只让 root 监听。

Root（面向用户的特权节点）：

- 特权：在整张图上使用[组工具](../concepts/glossary.md#group-tools--组工具)。
- 自动 listen 每一条生物频道、收 `report_to_root`。
- 能在每一条频道上发送，不需要 `can_send`。
- 继承 / 合并规则跟生物相同。

---

## Drive 设置 (`drive-settings.yaml`)

[驱力](../concepts/multi-agent/drive.md)由显式的 `Terrarium(...)`
建构函数参数（`drive_config` / `drive_registrations` / `drive_store`）
设置。低层引擎从不读任何文件。对于被托管的界面（web、TUI、`kt`、桌面），
**Studio** 拥有一个配置文件并把它解析成那些显式参数：

- 规范路径：`config_dir() / "drive-settings.yaml"`，通常是
  `~/.kohakuterrarium/drive-settings.yaml`（尊重 `KT_CONFIG_DIR`）。它
  **不是** launcher 的 `app-settings.json`。
- 由 `kohakuterrarium.studio.identity.drive_settings.settings` 加载 / 校验。
- 只存可序列化的选择和选项——绝不存活的 Python 对象，也绝不存 Drive
  记录（那些活在 Drive 仓库 / session sidecar 里）。
- 没有这个文件时运行时是 **开启** 的，带内置的 `generic` 与 `goal` 两种。**格式错误** 的文件丢一个
  类型化校验错误，最后一个有效文件保持不动——一个坏设置绝不会悄悄启用
  代码。

完整 schema（所有字段都可选；省略的字段用下面显示的文档默认值）：

```yaml
schema_version: 1
runtime:
  enabled: true                   # false：完全没有 Drive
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
registrations:                    # 省略：这两项；写出：只有写到的
  generic:                        # 一个注册项以它的稳定 name 为键
    enabled: true
    unconditional_wake: false     # 等到条件满足或明确恢复
    options: {}
  goal:
    enabled: true
    unconditional_wake: false
    options: {}
```

### `runtime` 字段

`runtime` 复用和 `DriveRuntimeConfig` 建构函数参数相同的校验——荒谬的值在
加载时失败，而不是在一个 Drive 已经活跃之后。

| 字段 | 类型 | 默认 | 含义 |
|---|---|---|---|
| `enabled` | bool | `true` | 主开关。`false` = 引擎不拥有 Drive manager、工具、提示词或分发器。 |
| `max_active_per_creature` | int ≥ 1 | `8` | 每个受指派者并发活跃 Drive 的上限。 |
| `max_pending_per_graph` | int ≥ 1 | `100` | 每个图待投递的背压上限。 |
| `max_consecutive_drive_turns` | int ≥ 1 | `3` | 连续这么多个 Drive 轮次后，分发让出一个位置给排队的 user / 频道 / 触发器工作。 |
| `dispatcher_concurrency` | int ≥ 1 | `4` | 并发投递认领的最大数。 |
| `spec_max_bytes` / `presentation_max_bytes` / `metadata_max_bytes` / `evidence_max_bytes` | int ≥ 1 | `16384` / `8192` / `4096` / `16384` | 各载荷字段独立的字节限制。 |
| `retry.max_attempts` | int ≥ 1 | `5` | 死信之前的投递尝试次数。 |
| `retry.initial_backoff_s` / `retry.max_backoff_s` | number ≥ 0 | `2.0` / `300.0` | 指数退避边界（`max` ≥ `initial`）。 |
| `retry.jitter` | number 0–1 | `0.1` | 退避抖动比例。 |

### `registrations`：已安装不等于已启用

`registrations` 下每个键是一个注册项的稳定 **name**，值为
`{ enabled: bool, unconditional_wake: bool, options: {...} }`。一个注册项必须被 **安装**（由某个包的
[`drive_registrations:`](#包-manifest-kohakuyaml) manifest 槽位声明，或
直接传给 `Terrarium`）*并且* 在这里启用，它的 `kind` 才能被创建、校验、
投影或调度。仅安装绝不启用任何东西。启用运行时却没有已启用的注册项会被
拒绝。只有已启用的注册项才被 import，也只有它们贡献提示词散文。

`unconditional_wake` 是框架的规则，和扩展自己的 `options` 分开。默认 `false`：没有 `not_before` 或 `dependency_ids` 时，Drive 停在 `waiting`，直到明确恢复。设为 `true` 时，那个注册项的 kind 会自动从 `waiting` 进入 `active`。明确的时间与依赖条件仍然决定何时进入；`paused` 与送达的就绪状态不受影响。就绪 callback 仍会收到 active 的记录，即使它们自己的送达条件还没满足。

设置 → 行为 → 高级 → 驱力，每个已启用的种类都有 **自己开始**。选择会立刻保存；只改这一项时，不需重启就发布新的运行中 registry 快照。停用注册项或修改运行时调校仍依一般规则需要重启。

自己创建引擎时，先设置注册项，再传给 `Terrarium(drive_registrations=[registration])`：

```python
from kohakuterrarium.terrarium.drive.config import default_registrations
from kohakuterrarium.terrarium.drive.registration.options import (
    apply_registration_wake_policy,
)

registration = default_registrations()[0]
apply_registration_wake_policy(registration, unconditional_wake=True)
```

这个函数不会调用扩展的 `configure()` hook。运行中的引擎沿用当前的规则，直到 `engine.reconfigure_drives([...])` 创建新的快照；只修改实例不会改变运行中的快照。

### 保存不是套用

持久化设置和把它们套用到一个运行中的引擎是 **两个分离的操作**，所以 UI
绝不能把“已为下次启动保存”冒充成“现在正在运行”。网页在每次更改后
两件都做，并在更改要等下次启动时说明：

- **保存** 校验并原子写入文件（`save_settings`）。它由一个内容哈希
  `revision` 做乐观并发保护；一次陈旧的写会丢冲突错误，调用者必须重新
  抓取。
- **套用**（`apply_runtime`）是分离的，返回其一：

  | 结果 | 何时 |
  |---|---|
  | `applied_live` | 在一个已启用、tuning 未变的运行时上的一次注册项集变更——被加载、校验并原子替换。 |
  | `restart_required` | 打开或关闭运行时，或改变运行时 tuning——v1 保守边界。文件成为期望的下次启动设置；运行中的引擎不变。 |
  | `rejected` | 设置解析失败（例如一个将无法 import 的已启用注册项）。 |

套用结果同时报告 **期望的** 设置 revision 和 **运行中的** 运行时 revision，
好让各界面诚实地展示期望与运行的对比。停用一个已持久化的注册项绝不删除
它的 Drive 记录；那些变为不可投递且可查看，直到一个兼容的注册项被复原
（见 [概念 / Drive：当注册项被停用](../concepts/multi-agent/drive.md)）。

### 节点定向的设置（Laboratory）

设置作用范围是 **按运行节点 / config home** 的，不是按 recipe，也不是按
生物。在一个 Laboratory 部署里每个 worker 在它自己的 `KT_CONFIG_DIR`
下有自己的 `drive-settings.yaml`，一次设置操作携带一个目标节点，好让它
路由到将运行这些 Drive 的机器；host 也是其中之一。可用性是节点特定的，因为包安装是节点特定的。在 L4 多用户模式里
operator 策略默认共享；每个按用户的引擎收到它的一份全新不可变解析，而它的
Drive 记录保持按用户隔离。

---

## LLM profile (`~/.kohakuterrarium/llm_profiles.yaml`)

这个文件可以手动编辑。保存一项设置只会改动那一项：注释、顺序、KT 不认识的键，以及为内建供应商写的项目（例如给 `openrouter` 换一个 `base_url`）都会保留。

```yaml
version: 3
default_model: <preset name>
compact_model: <preset name>   # 选用：压缩用的模型
picture_model: gemini/gemini-nano-banana-3   # 选用：画图的模型；不写：用已经登录或有密钥的服务
last_pictures: 2               # 选用：最近几张图片一起发；不写：由生物决定
picture_models:                # 选用：你自己加的模型，按供应商；值是格式
  my-relay:
    some-painter: gemini       # 或 openai
compact_when_idle: 100000      # 选用：从这么多 token 起压缩闲置的对话；0 或不写：从不

# 选用：依 subagent 最终名称精确匹配的默认模型 selector。
subagent_models:
  explore: openrouter/mimo-v2.6-pro
  worker: codex/gpt-6.2-sol

# 选用：group_add_node 的子 creature 默认模型。
# 键是正规化后的 @pkg/...；default 是全局 child 默认。
child_models:
  default: openrouter/mimo-v2.6-pro
  "@kt-biome/creatures/swe": codex/gpt-6.2-sol

backends:
  <provider-name>:
    backend_type: openai | anthropic | codex | grok-subscription  # 默认 openai
    base_url: str
    api_key_env: str
    api_dialect: str                    # generic | gemini | anthropic | opencode-go
    provider_name: str                  # 检查供应商原生工具时使用的身份
    provider_native_tools: [str, ...]   # 自动加入的供应商原生工具
    subscription: true | false          # 由固定方案支付 token 时设置
    parallel: true | false              # 能不能同时收到生物自己以外的请求

outage:                                 # 见“服务没有响应时”
  <provider-name>: {enabled: bool, tries: int, first_wait: float}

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
    retry_policy: dict         # 选用，见“OpenAI 兼容的重试”
    api_dialect: str           # 选用，没写时用 backend 的
    provider_native_tools: [str, ...]  # 选用，没写时用 backend 的
    background: true | false   # 选用，在生物旁边做事的小模型
    takes: [image, audio, video]  # 选用，模型除了文字还收什么；没写就由 KT 判断
    price:                     # 选用，每百万 Token 的美元价格；KT 不知道或和你付的不同时填
      input: float
      output: float
      cached: float            # 选用，没写就和 input 同价
      cache_write: float       # 选用，同上
    context_window: int        # 选用，模型的窗口大小，只供显示
    context_aliases:           # 选用，给 @context=<name> 用的名称
      <name>: int
    variation_groups:          # 选用，见 Variation selector
      <group>:
        <option>:
          <dotted.path>: value
```

用户改过的内置模型只存差异：`changes` 是不同的值，嵌套方式和 preset 相同；`removed` 是用户拿掉的项目的路径。其余都是所安装的 KT 版本内置的样子。自己有 `model` 的项目则整个取代内置模型。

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

`base_url` 在这台电脑或它的网络里、又没有写 `api_key_env` 的后端，没有密钥也算可用。

标准的 `backend_type` 值是：

- `openai`：兼容 OpenAI 的 `/chat/completions`。
- `anthropic`：通过官方 `anthropic` Python package 访问 Anthropic-compatible Messages API endpoint (Claude、MiniMax 的 `/anthropic/v1/messages`，以及兼容 proxy)。此 package 须为 1.x 版本。1.x 不再接受 `temperature`、`top_p`、`top_k` 参数，因此供应商会把它们放进 `extra_body` 发送；对会拒绝这些参数的 Claude 模型 (Opus 4.7 及之后、Sonnet 5 及之后、Fable、Mythos) 则完全不送。
- `codex`：OpenAI Responses API。没有 `base_url` 时用 ChatGPT 订阅的 Codex OAuth 登录；写了 `base_url`（自定义的 OpenAI Responses 兼容 endpoint）则改用 API key，不用 OAuth。只看 `base_url` 决定。
- `grok-subscription`：Grok 订阅，用它自己的登录。

包可以加入更多类型（[自定义 LLM 后端](../guides/packages.md#自定义-llm-后端llm_backends)）。

旧值 `codex-oauth` 为了向后兼容仍会被接受，读取时会正规化为 `codex`。

`backend_type: openai` 的后端可用 `api_dialect` 指定网关实际接受的请求格式。模型预设中的同名字段优先于后端；两者皆省略时，沿用原有的 URL 检测。`generic` 明确停用厂商专属处理；`gemini` 省略会话缓存键、还原工具调用的思考签章，并将工具返回的图片移到用户消息；`anthropic` 加上提示缓存标记；`opencode-go` 使用 Go 会话路由。这些选项不会更换客户端或凭据。同一网关服务多种模型时，可只在 Gemini 预设中设置 `api_dialect: gemini`，其他预设继续继承后端设置。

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

两个选填的标记说明插件可以怎么在生物旁边使用模型（[插件 hook](plugin-hooks.md)）：preset 上的 `background: true` 让它成为该供应商做这类工作的小模型，`background: false` 则排除它。后端上的 `parallel: false` 表示它的服务器不该同时收到另一个请求；没写时，本机或私人网络上的服务器视为如此。

内置的供应商（`codex`、`grok-subscription`、`openai`、`openrouter`、`anthropic`、`gemini`、`mimo`、`kimi-code`、`glm-coding`、`deepseek`、`qwen`、`opencode-go`、`minimax`）不能删除。`backends:` 底下同名的条目会整个取代内置的那一条，所以要写齐它的字段，包括 `backend_type`。生物的 `controller.base_url` 与 `controller.api_key_env` 不会改变供应商：它们只用于没有任何 preset 描述的 inline `model`。

`subagent_models` 让用户不用修改上游生物包，就能设置各 subagent 的默认模型。键会与最终的 `SubAgentConfig.name` 精确匹配。命中的用户设置会覆盖未设置的模型，以及 `parent`、`inherit`、`default`、`subagent-default`、`subagent_default`。直接写在该 subagent 设置上的具体 selector 仍然优先；没有命中时继承父 LLM。此映射在创建 subagent 时读取，因此修改只影响之后创建的 job。Conversation 与 Inspector Trace 会记录每个新 job 实际绑定的模型，优先显示正规化 profile selector，缺少时 fallback 到 raw model id。

`child_models` 为 `group_add_node` 提供同类的用户默认模型。它不影响 `kt run`、Studio、recipe 与直接 Python API。本次调用的 `llm` 参数优先。具名 `@pkg/...` 设置会覆盖具体模型，但表内 `default` 不会；它只用于未写模型或 `parent`、`inherit`、`default`。结果返回 `requested_llm`、`llm`、`llm_source`、`matched_key`、`llm_fallback_from` 与 `fallback_reason`，空的不列。查表时按正规化的 `@pkg/...`，从当前生物到 `base_config` 祖先，由近到远使用第一个命中的键。键不匹配 `config.name`、派生的 `name` 或本机路径。表内 `default` 是全局 child 默认，与设置哨兵 `default` 不是同一个意思。表中的 selector 不可用时，回退到调用者模型，再回退到 `default_model`。工具返回 `llm`、`llm_source` 与 `llm_fallback_from`。文件在派生时读取，修改只影响之后的派生。

### 为单一生物覆盖模型设置

在**调用端**的 `config.yaml` 顶层设置任一对照表：

```yaml
subagent_models:
  explore: fast
child_models:
  default: fast
  "@kt-biome/creatures/swe": strong
```

键与模型选择器都必须是非空字符串。`base_config` 依键合并；区域项目只覆盖 `llm_profiles.yaml` 中的同名键。运行时创建的子生物不会继承调用端的对照表来决定自己后续调用的模型。

- `subagents[].model` 指定的具体模型优先。否则即使写了 `inherit`，也会先依 Subagent 名称查表，未命中才继承父模型。`subagent_models.default` 不是通用默认值。
- 创建时明确传入的 `llm` 优先。合并后由近到远比对包参照，因此全局精确参照优先于区域祖先参照。子生物自身的具体模型优先于 `child_models.default`。

### OpenAI 兼容的重试

`OpenAIProvider` 用框架的 `retry_policy` 重试速率限制、服务器错误与暂时失败，包括 HTTP 408/409 与带 `x-should-retry: true` 的响应。OpenAI SDK 自己的自动重试是停用的，所以重试预算 `N` 对可重试的失败最多允许 `N + 1` 次 HTTP 尝试。使用默认的重试类时，`Cannot load local files without --allowed-local-media-path` 这类本机媒体设置错误一次请求就失败。这适用于流式传输与非流式传输的聊天，重新加载凭据或切换模型之后也有效。

`retry-after-ms` 与 `Retry-After`（秒数或 HTTP 日期）要求的延迟为正且不超过 60 秒时照它等待，与 SDK 的上限相同；否则使用规则的指数退避与抖动。

直接创建 `OpenAIProvider` 时，没写 `retry_policy` 就以 `max_retries` 作为预算；明确的规则优先。默认允许三次重试。`max_retries=0` 或 `retry_policy={"max_retries": 0}` 停用重试。溢出恢复是另一回事：它可能先压缩或去掉一轮工具，再发送较小的请求。

原生 Anthropic 客户端用同一套规则，也照 `Retry-After` 等待。Codex 客户端用同一套规则，但只用它的退避时间。LiteLLM 有自己的重试方式。

`retry_policy` 写在控制器块或 preset 上。没写的字段用默认值：

| 字段 | 类型 | 默认 | 说明 |
|---|---|---|---|
| `max_retries` | int | `3` | 第一次之后再试几次。`0`：不重试。 |
| `base_delay` | float | `1.0` | 第一次重试前等几秒；之后每次加倍。 |
| `max_delay` | float | `30.0` | 最久等几秒。 |
| `jitter` | float | `0.25` | 每次等待随机增减的比例。 |
| `retry_classes` | list[str] | `[rate_limit, server, transient]` | 会重试的失败种类。其他种类是 `user_error`、`overflow`、`oversize`、`content` 与 `unknown`。 |

### 服务没有响应时

上面的重试只有几秒。用完之后，如果是会过去的问题，轮次会继续开着：生物等待，然后再问一次。它说过的话和运行过的工具都留着。回答到一半中断时，会请它从中断的地方接着说，否则就再发送同一个请求。这适用于 KT 自己连接的每个供应商，也适用于子代理；子代理自己的时间上限在等待时不计。其他程序的 Agent（例如作为生物的 Claude Code）用自己的方式等待。

| 问题 | 会怎么做 |
|---|---|
| 连不上、超时、`408`、`429`、`5xx`、过载、流中断 | 等待。 |
| `Retry-After`，或说明配额何时恢复的 `429` | 等到那个时间，最多 6 小时；更久的话，轮次以错误结束并说明那个时间。从第二次尝试起，比一般等待更短的时间不算。 |
| 额度或配额用完，没有说时间 | 轮次以错误结束。 |
| 密钥被拒绝、模型不存在、请求被拒绝、上下文过长 | 轮次以错误结束，或由它自己的修复处理。 |

等待时间是 30 秒、1、2、5 分钟，之后每 10 分钟一次；20 次之后，轮次以错误结束。等同一个服务的生物会一个接一个地问。用户的消息或停止会立刻结束等待；换了模型就立刻问新的模型。等待不计入 `termination` 的 `max_duration` 与 `idle_timeout`。在 [`compose`](../guides/composition.md) 流程里，只有设置写了 `outage` 的生物才会等待，因为流程有自己的重试与备援。没有人在场时，也就是 `kt run --task` 或从管道读输入，只有生物的设置写了 `outage`，或供应商有设置时才会等待，否则轮次以错误结束。传给 `agent.run()` 的 `timeout` 在等待时照常计时。

供应商的设置在 `~/.kohakuterrarium/llm_profiles.yaml`，由“设置 → **供应商**”与 [`kt config provider outage`](cli.md#kt-config-provider-outage) 写入。worker 机器上的生物在启动或换模型时取得这项设置。没写的字段用默认值：

```yaml
outage:
  openrouter:
    enabled: true     # false：回合立刻以错误结束
    tries: 20         # 0 表示没有上限
    first_wait: 30    # 秒；之后的等待是它的 2、4、10、20 倍
```

生物的设置只写与供应商不同的字段，也可以只写 `false`：

```yaml
controller:
  llm: openrouter/some-model
  outage: { tries: 0 }
```

<a id="新增自定义-llm-backend-provider"></a>

### 新增自己的模型供应商

多数供应商只需要一个 backend entry 加上一个 preset：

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

供应商兼容 OpenAI 的 `/chat/completions` 时，用 `backend_type: openai`；兼容 Anthropic 的 `/v1/messages` 时，用 `backend_type: anthropic`。密钥先从 `~/.kohakuterrarium/api_keys.yaml` 读（`kt login <provider-name>` 或 `kt config key set <provider-name>` 存的），没有时才用 `api_key_env`。

直连的 Anthropic provider 在流式传输与非流式传输请求之前都会准备内嵌图片，包括工具结果里的图片。支持的静态图片会缩到 2000×2000 像素以内，并朝每张 512,000 字节压缩。完整的 JSON 请求超过 28 MB 时，供应商会降低每张图片的目标，但保留每个图片块。准备好的副本会缓存；来源文件与存下的对话不变。

压缩可能减少图片细节。透明会保留；转成 PNG 反而更大时，透明图片保留原本的编码。图片预算需要时，不透明的灰阶图片可能使用 JPEG。在每张目标之内的动画图片原样发送；超过的只送第一格，并像静态图片一样准备。损坏、不支持（包括高位元深度）或超过 4000 万像素的图片，由供应商的限制决定。字节目标是尽力而为：很长的文字、文档或压不小的图片仍可能造成供应商的大小错误。

若要在代码里加入新的 transport 实现，请在 `src/kohakuterrarium/llm/` 下创建 `BaseLLMProvider` 子类，用 KohakuTerrarium 内部 OpenAI-shaped message dict 实现 `_stream_chat()` 与 `_complete_chat()`，把 backend type 加进 `validate_backend_type()`，并扩展 `llm/create.py` 让解析后的 `LLMProfile.backend_type` 能实例化它。供应商专属的 request/response 转换应停留在这个边界，不要为了单一供应商改控制器或 conversation storage。

自定义后端还可以声明：

- `provider_name`：检查供应商原生工具是否支持这个后端时使用的身份。
- `provider_native_tools`：要自动加入使用这个后端的生物的内置供应商原生工具。

所有内置的模型见[内置功能参考：LLM presets](builtins.md#llm-presets)，每个模型的选项见 [Variation groups](builtins.md#variation-groups)，在生物的设置里怎么选见 [Variation selector](#variation-selector)。

---

## MCP server 目录 (`~/.kohakuterrarium/mcp_servers.yaml`)

全局 MCP registry。除了自己的 `mcp_servers:` 之外，每只生物都会得到这些 server。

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
| `name` | str |（无）| 唯一识别字。 |
| `transport` | `stdio` \| `streamable_http` \| `http` \| `sse` | `stdio` | Transport。`streamable_http` 是现代 HTTP MCP 首选；`http`/`sse` 是旧式 SSE alias。 |
| `command` | str |（无）| stdio 运行文件。 |
| `args` | list[str] | `[]` | stdio 参数。 |
| `env` | dict[str,str] | `{}` | stdio 环境变量。 |
| `cwd` | str | 工作文件夹 | stdio 服务器运行的文件夹；相对路径从工作文件夹算起。 |
| `url` | str |（无）| `streamable_http`、`http` 或 `sse` transport 的 URL。 |
| `headers` | dict[str,str] | `{}` | 发到 `url` 的 HTTP header，例如 `Authorization`。 |
| `connect_timeout` | float | 不限 | 连接最多花几秒。 |

---

## 包 manifest (`kohaku.yaml`)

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
| `name` | str | 包名称；会装在 `~/.kohakuterrarium/packages/<name>/`。 |
| `version` | str | Semver。 |
| `description` | str | 这个包的用途。 |
| `description_i18n` | dict[str,str] | 其他语言的 `description`，以界面语言为键：`zh-TW`、`zh-CN`、`ja`、`ko`、`de`。下面各列表的每一项也可以在自己的 `description` 旁边写一份。网页和 ktui 会显示它；没有那个语言时显示 `description`。 |
| `framework` | str | 作者测试过这个包的 KT 版本。 |
| `creatures` | list | `[{name, path?, description?}]`：生物 config，没写 `path` 时在 `creatures/<name>/` 下。 |
| `terrariums` | list | `[{name, path?, description?}]`：生态瓶 config，没写 `path` 时在 `terrariums/<name>/` 下。 |
| `tools` | list | `[{name, module, class}]`：提供的工具类。 |
| `plugins` | list | `[{name, module, class}]`：提供的插件。 |
| `subagents` | list | `[{name, module, config?}]`：提供的子代理。`config` 是模块里 `SubAgentConfig` 的名称；没有写时，用名称和 `name` 相同的，或模块里唯一的一个。 |
| `io` | list | `[{name, module, class}]`：提供的输入／输出模块，以包名称解析。 |
| `triggers` | list | `[{name, module, class}]`：提供的触发器类。 |
| `chat_apps` | list | `[{name, title?, module, class}]`：用来联系 Gems 的[聊天应用](../guides/custom-modules.md#聊天应用)。 |
| `stickers` | list | `[{name, path}]`：[贴纸包](../guides/stickers.md#自己的贴纸包)，各是有 `stickers.json` 的文件夹。 |
| `llm_backends` | list | 加入一种 `backend_type` 的 [LLM 后端](../guides/packages.md#自定义-llm-后端llm_backends)。 |
| `ui` | dict | 网页界面的部分。见 [UI 扩展](../guides/ui-extensions.md)。 |
| `skills` | list | `[{name, path, description?}]`：提供的 skill。 |
| `commands` | list | `[{name, module, class, override?}]`：控制器的 `##name##` 命令。 |
| `user_commands` | list | `[{name, module, class}]`：给用户的斜线命令。 |
| `drive_registrations` | list | `[{name, kind, module, class, description?}]`：确定性的 [驱力](../concepts/multi-agent/drive.md) kind/策略注册项。在这里被发现但 **在 [`drive-settings.yaml`](#drive-设置-drive-settingsyaml) 里启用之前是惰性的**；目录扫描列出它们而不 import 模块。 |
| `prompts` / `templates` | list | `[{name, path}]`：给 Jinja `{% include %}` 重用的提示词片段。 |
| `framework_hints` | dict[str,str] | 包层对框架提示文字的覆盖。`framework_hint_overrides` 是它的另一个名称。 |
| `llm_presets` | list | `[{name, provider, model, ...}]`：提供的 LLM preset，字段与 [LLM profile](#llm-profile-kohakuterrariumllm_profilesyaml) 的 preset 相同。 |
| `python_dependencies` | list[str] | Pip requirement 字符串。 |

`class` 可以是类、上面有 `@kohakuterrarium.tool` 的函数，或模块里已经做好的对象。
条目里的 `class` 也可以写成 `class_name`，`chat_apps` 除外。

安装模式：

- `kt install <git_url>`：clone。
- `kt install <path>`：复制。
- `kt install <path> -e`：写一个指到来源的 `<name>.link`。

---

## API key 保存 (`~/.kohakuterrarium/api_keys.yaml`)

由 `kt login` 与 `kt config key set` 管理。格式：

```yaml
openai: sk-...
openrouter: sk-or-...
anthropic: sk-ant-...
```

解析顺序：保存的文件 → 环境变量 (`api_key_env`) → 空。

在 Linux 与 macOS 上，存放密钥的文件（`api_keys.yaml`、`codex-auth.json`、`mcp_servers.yaml`、`config.toml` 与 `auth.db`）只有拥有者能读写（权限 `0600`）；既有文件若权限更宽，KT 下次读取时会收紧。在 Windows 上，它们沿用用户文件夹的访问规则。

Codex CLI 的登录（`~/.codex/auth.json`，或 `CODEX_HOME` 下）只有在你选用后才会使用，KT 不会另存一份。它的 refresh 令牌只能用一次，所以 KT 会把更新后的登录写回该文件：其他内容与权限都不变；如果 CLI 先更新了，就直接用 CLI 的。文件无法写入时，KT 不会更新登录，并会说明原因。Grok CLI 与 OpenCode 的登录只会读取。

---

## 延伸阅读

- 概念：[边界](../concepts/boundaries.md)、[组合一个 Agent](../concepts/foundations/composing-an-agent.md)、[多代理概览](../concepts/multi-agent/README.md)。
- 指南：[设置](../guides/configuration.md)、[撰写生物](../guides/creatures.md)、[生态瓶](../guides/terrariums.md)。
- 参考：[CLI](cli.md)、[内置模块](builtins.md)、[Python API](python.md)。
