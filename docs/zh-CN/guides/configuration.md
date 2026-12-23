---
title: 编写配置文件
summary: Creature 设置的结构、继承、提示词链，以及日常编写会用到的重要字段。
tags:
 - guides
 - config
 - creature
---

# 设置

给想要微调一只现成的Creature、或接一只新的Creature，而不想把参考文件每个字段都读过的人。

Creature 设置用 YAML (也支持 JSON/TOML)。每个顶层 key 对映到 `AgentConfig` 的一个字段；`controller`、`input`、`output` 这类子区块是自己的 dataclass、有自己的字段。这份指南以任务为导向，完整的字段清单请看 [配置参考](../reference/configuration.md)。

相关概念：[Creatures 指南](creatures.md)、[组合一个 agent](../concepts/foundations/composing-an-agent.md)。

任何地方都能用环境变量插值：`${VAR}` 或 `${VAR:default}`。

## 怎么换 model？

从 `~/.kohakuterrarium/llm_profiles.yaml` 挑一个 preset (或用 `kt config llm add` 新增)：

```yaml
controller:
  llm: anthropic/claude-opus-4.7
  reasoning_effort: high
```

你也可以固定到 preset 的某个 **variation**：内置 preset 会暴露像 `reasoning`、`speed`、`thinking` 等 group (见 [reference/builtins 的 Variation groups](../reference/builtins.md#variation-groups))：

```yaml
controller:
  llm: anthropic/claude-opus-4.7@reasoning=xhigh
  # 或者显式形式
  variation_selections:
    reasoning: xhigh
```

每个 provider 读 effort 旋钮的路径都不同。Codex 是 `reasoning_effort`，OpenAI direct 与 OpenRouter 是 `extra_body.reasoning.effort`，Anthropic direct 是 `extra_body.output_config.effort`，Gemini direct 是 `extra_body.google.thinking_config.thinking_level`。Variation 会帮你接好；手动设定的话请看 [reference/configuration 的 Provider 专属 `extra_body` 说明](../reference/configuration.md#provider-专属-extra_body-说明)。

或是在命令列只为这次执行覆盖：

```bash
kt run path/to/creature --llm codex/gpt-6-sol
```

网页版和桌面版的模型切换器会优先显示当前 provider 下用户保存的 **Saved presets**。点 **Provider models** 可以查看远端目录。切换到另一个支持该页签的 provider 时，会保留刚才手动选择的页签。远端目录离线时，手动 preset 仍可查看。

同一 provider 下，如果目录建议的名称与手动 preset 重名，切换时会使用手动配置的实际模型和参数。同一模型 ID 可以有多个别名，在 **Saved presets** 中可按名称选择不同的上下文长度或 variations。

如果重名时还想保留目录里的原始模型，在 **设置 → 模型 → 新增 → 空白预设** 中选同一个 provider，另取一个名称，模型 ID 填目录里的原值。保存后，就能在 **Saved presets** 中按名称切换这两个模型。

如果想全部写死在 config 里、不要 profile 档，就用 `model` + `api_key_env` + `base_url`：

```yaml
controller:
  model: gpt-4o
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

## 怎么继承 OOTB Creature？

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

纯量会覆盖；`controller`/`input`/`output` 是浅层合并；列表会延伸、并依 `name` 去重。如果要取代整个列表而不是延伸：

```yaml
no_inherit: [tools, subagents]
```

## 怎么加工具？

内置工具的简写：

```yaml
tools:
  - bash
  - read
  - web_search
```

带选项的：

```yaml
tools:
  - name: web_search
    backend: duckduckgo
    codex_model: gpt-5.6-luna
    deepseek_model: deepseek-v4-pro
    fallback: none
```

`web_search` 默认仍使用无需 Key 的 DuckDuckGo。若要明确使用 Codex
订阅托管搜索，先执行 `kt login codex`，再设置 `backend: codex`，或通过
`/module set web_search backend codex` 切换；此后端独立于当前 Creature
的主模型。若要使用 DeepSeek，先执行 `kt config key set deepseek`，再选择
`backend: deepseek_api` 直连 Search，无需指定模型。旧 `backend: deepseek`
保留 Responses 搜索，默认模型为 `deepseek-v4-pro`；保存的 Flash 选项仍可读取，
但执行时会提示切换，因为 Flash 不执行 Responses 搜索。
`fallback: duckduckgo` 仅允许临时故障回退，鉴权和余额错误不回退。

```yaml
tools:
  - name: web_search
    backend: deepseek_api
    need_content: false
    fallback: none
  - name: web_fetch
    backend: deepseek
    fallback: none
```

可用 `/module set web_search backend deepseek_api` 和
`/module set web_fetch backend deepseek` 切换运行中的 Creature。
网页版与桌面 GUI 的入口一致：

- **会话设置 → 工具与插件**：编辑所选代理的当前配置，修改自动保存、对后续调用生效，并随会话保存和恢复。
- **全局设置 → 工具与插件**：设置新建 Studio 会话的默认值，包括 Terrarium 成员和实验室工作节点上的新会话。Creature 显式指定的选项和插件开关优先。

全局默认值不影响已有、恢复或分叉的会话。会话修改只更新所选代理和指定字段，其他设置行为不变。
默认值只配置已有组件，不会添加工具或安装插件。全局目录包含可配置的内置工具和已发现的插件；会话设置还包含该代理已加载的可配置自定义工具。

默认值保存在 `~/.kohakuterrarium/module-defaults.json`；设置了 `KT_CONFIG_DIR` 时使用该目录。启用管理员令牌的主机需要管理员权限才能保存全局配置。
Textual TUI 按 **F2 → Tools**，选择工具后编辑并按 **Save**；
Rich CLI 也可用 `/module edit web_search` 或 `/module edit web_fetch` 打开编辑器。

搜索支持 `max_results`（1–50）、`need_content` 和 `ori_question`（1–128 字符）；
`localization` 配置需填写 IP，不能使用地区码。抓取支持 `max_length`（1–100000）。
抓取默认仍为 `auto`；显式设置 `fallback: auto` 才在临时故障后使用原抓取链，
安全策略拒绝、无可用正文、鉴权或余额错误不触发回退。
直连请求总时限 30 秒、最多三次尝试，进程内按接口限速；账号额度仍与其他进程共享。
计费以[官方说明](https://api-docs.deepseek.com/zh-cn/guides/search/)为准。

本地 custom 模块：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

来自已安装包的 `kohaku.yaml`：

```yaml
tools:
  - name: kql
    type: package
```

协定请看 [自定义模块指南](custom-modules.md)。

### 改东西前先询问

新安装的 KohakuTerrarium 里，有人看着的会话会在工具执行命令或改动内容之前先询问：
`kt run` 的 `--mode cli`、`tui`、`ktui`，网页、桌面应用和 VS Code 扩展。读取、搜索、
记笔记和队内消息不需要回答。`kt run --task`、使用自己配置的输入输出的生物，以及
Python API 不会因此询问。

它就是上面所说新会话默认值里的 [`permgate`](../reference/builtin-plugins.md#permgate) 一项，只决定
一次。已经有保存的会话、或已经设过 `permgate` 默认值的安装保持原样。要调整哪些
工具不需要询问，请到 **Tools & Plugins**。

设置向导在每个界面都会问一次要不要先询问；脚本里用 `kt setup --approvals ask|free` 回答。
答案适用于整个 KT：

- **先询问**：对之后开始的会话生效。
- **永远不再询问**：立刻对所有生物生效，包括正在运行的，以及自己的配置里写了 `permgate`
  的；正在等回答的调用也会放行。每个问题上都有这个选项，设置里也有按钮。想再被询问，请在
  设置里选回来，或在某只生物上打开 `permgate`。

启用账号时，普通用户在自己生物的问题上选「永远不再询问」，只对该用户自己的生物有效。答案存在
配置目录的 `approvals.json`。

## 怎么加子代理？

```yaml
subagents:
  - plan
  - worker
  - name: my_critic
    type: custom
    module: ./subagents/critic.py
    config: CRITIC_CONFIG
    can_modify: true
```

内置：`explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。`worker`、`coordinator`、`plan`、`research`、`response` 这些旧条目会产生警告并被跳过；这类工作请用自定义子代理或图中的 Creature。

即使没有 `subagents:` 列表，也会自动加入 `fork`。它用父代理上下文的快照处理范围明确的侧边任务；`explore` 与 `critic` 仍从新的上下文开始。名为 `fork` 的明确条目会覆盖隐含的 preset。要停用上下文 fork 并拒绝 `/btw` 侧边提问：

```yaml
fork_enabled: false
```

三个检查型子代理使用 `read`、`glob`、`grep` 与 `tree`，模型调用的软/硬预算是 8/12，工具调用是 24/40，绝对上限 14 次调用，timeout 600 秒，不自动压缩。服务型 preset 使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 与 `tool_call_budget: [75, 100]`。限制与 `/btw` 命令见[子代理指南](sub-agents.md)。

对于纯 YAML 专家，使用不带 `module`/`config` 的 `type: custom`，并把 `SubAgentConfig` 字段直接写在条目里：

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    description: Map dependency edges without editing files
    system_prompt: "Map dependencies and return a compact summary."
    tools: [glob, grep, read, tree]
    default_plugins: ["auto-compact"]
    plugins:
      - name: budget
        options:
          turn_budget: [40, 60]
          tool_call_budget: [75, 100]
```

运行时插件包、预算与压缩的完整说明见 [子代理指南](sub-agents.md)。

如果你还在父 Creature 上设置了 `max_iterations`，子代理可以共享这份旧式 turn 预算，也可以拿到一份独立切片：

```yaml
max_iterations: 30
subagents:
  - name: explore
    type: builtin
    options:
      budget_inherit: true      # 默认：子代理消耗同一池预算
  - name: critic
    type: builtin
    options:
      budget_allocation: 5      # 子代理获得自己的 5-turn 旧式预算
```

## 怎么加触发器？

```yaml
triggers:
  - type: timer
    options: { interval: 300 }
    prompt: "Check for pending tasks."
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context changed, re-plan if needed."
```

内置：`timer`、`context`、`channel`、`custom`、`package`。触发器触发时 `prompt` 会塞进 `TriggerEvent.prompt_override`。若要时钟对齐的排程器，请改以 setup 工具的形式暴露 `SchedulerTrigger`，见 [怎么加工具？](#怎么加工具)，以及 [reference/builtins](../reference/builtins.md#可安装的-trigger以-type-trigger-形式暴露为工具) 里的 `add_schedule` 条目。

## 怎么设置压缩？

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: gpt-4o-mini
```

压缩在做什么请看 [会话](sessions.md)。

## 怎么加自定义 input？

```yaml
input:
  type: custom
  module: ./inputs/discord.py
  class: DiscordInput
  options:
    token: "${DISCORD_TOKEN}"
    channel_id: 123456
```

内置型别：`cli`、`cli_nonblocking`、`tui`、`none`。音频/ASR 输入应配置为 custom 或 package 模块；协议请看 conversational 示例与[自定义模块指南](custom-modules.md)。

## 怎么加 named output sink？

当工具或子代理想把东西导到特定频道 (TTS、Discord、文件) 时很实用：

```yaml
output:
  type: stdout
  named_outputs:
    tts:
      type: console_tts        # 一个字一个字印出来，适合 demo
      options: { char_delay: 0.02 }
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

内置 output 型别：`stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`。没有纯 `tts` 型别：`console_tts` 与 `dummy_tts` 是出厂的 TTS 形态输出；更完整的 TTS 后端请以 `custom`/`package` 输出提供。

## 怎么用插件挡工具？

一个会挡掉危险指令的 lifecycle 插件：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf", "dd if="]
```

插件类别怎么写请看 [插件指南](plugins.md)，参考实作在 [examples/plugins/tool_guard.py](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/plugins/tool_guard.py)。

## 怎么注册 MCP server？

每只 Creature：

```yaml
mcp_servers:
  - name: sqlite
    transport: stdio
    command: mcp-server-sqlite
    args: ["/var/db/my.db"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    env: { API_KEY: "${DOCS_API_KEY}" }
```

全域 (`~/.kohakuterrarium/mcp_servers.yaml`) 用同一份 schema。请看 [MCP 指南](mcp.md)。

## 怎么换工具调用格式？

```yaml
tool_format: bracket        # 默认：[/name]@@arg=value\n[name/]
# 或
tool_format: xml            # <name arg="value"></name>
# 或
tool_format: native         # provider 原生的 function calling
```

每种格式的具体样子看 [Creature指南的工具格式一节](creatures.md)；要做完全自定义的分隔符看 [配置参考](../reference/configuration.md)。

## 怎么选 dynamic 或 static skill mode？

```yaml
tool_doc_mode: standard   # 默认：`info` 框架指令会在需要时才载完整文件
# 或
tool_doc_mode: full    # 完整工具文件直接塞进 system prompt
```

## 怎么让Creature 没有用户输入也能持续工作？

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

`none` input 加任何一种触发器就是标准的 monitor agent 模式。

## 怎么设执行上限？

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

任一条件符合就会停下代理。

## 怎么接一条确定性的 pipeline 边？

当 creature 跑在 terrarium 里时，`output_wiring` 会把每回合结束变成一个 `creature_output` 事件，直接落到另一只 creature 的 queue，完全绕过 channel：

```yaml
output_wiring:
  - runner                                   # 简写：把输出送到 `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # 模板；{content} 等会被填入
  - { to: root, with_content: false }        # metadata-only ping
```

在 terrarium 外，`output_wiring` 是无操作。完整的条目形状见 [reference/configuration 的 Output wiring 一节](../reference/configuration.md#输出接线)，terrarium 那一侧的视角见 [Terrarium 指南的 output wiring 一节](terrariums.md#输出接线)。

## 怎么让多只Creature共用状态 (不通过Terrarium)？

给它们一样的 `session_key`：

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

这两只Creature现在会共用 `Scratchpad` 与 `ChannelRegistry`。当多只Creature跑在同一个程序、又不想搭Terrarium时很方便。

## 怎么设置历史搜索与 embedding？

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

详情看 [历史搜索指南](history-search.md)。

## 怎么把Creature固定在特定工作目录？

```bash
cd /path/to/project
kt run /path/to/creature
```

执行 `kt run` 时所在的目录就是工作目录，会作为 `pwd` 传进每个工具的 `ToolContext`。已保存的会话用 `kt resume --pwd <path>` 更改。

## 疑难排解

- **环境变量没有展开**。 用 `${VAR}` (有大括号)。`$VAR` 会被当字面字符串。
- **子 config “丢失” 了父层的某个工具**。 因为你写了 `no_inherit: [tools]`。移除就会改成延伸。
- **Config 加载成功但工具不见了**。 简写名称会去查内置工具目录，拼错会静静 fall through。跑 `kt info path/to/creature` 检查。
- **两个配置互相冲突**。 CLI 覆盖 (`--llm`) > config > `llm_profiles.yaml` 的 `default_model`。

## 延伸阅读

- [配置参考](../reference/configuration.md)：每个字段、型别、默认值。
- [Creatures 指南](creatures.md)：目录结构与解剖。
- [插件指南](plugins.md)、[自定义模块指南](custom-modules.md)、[MCP 指南](mcp.md)、[历史搜索指南](history-search.md)：特定介面怎么接。
