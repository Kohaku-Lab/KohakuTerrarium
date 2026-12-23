---
title: 编写配置文件
summary: 生物设置的结构、继承、提示词链，以及日常编写会用到的重要字段。
tags:
 - guides
 - config
 - creature
---

# 设置

给想要微调一只现成的生物、或接一只新的生物，而不想把参考文件每个字段都读过的人。

生物设置用 YAML (也支持 JSON/TOML)。每个顶层 key 对映到 `AgentConfig` 的一个字段；`controller`、`input`、`output` 这类子区块是自己的 dataclass、有自己的字段。这份指南以任务为导向，完整的字段清单请看 [配置参考](../reference/configuration.md)。

相关概念：[生物指南](creatures.md)、[组合一个 agent](../concepts/foundations/composing-an-agent.md)。

任何地方都能用环境变量插值：`${VAR}` 或 `${VAR:default}`。

## 怎么换 model？

从 `~/.kohakuterrarium/llm_profiles.yaml` 挑一个 preset (或用 `kt config llm add` 新增)：

```yaml
controller:
  llm: anthropic/claude-opus-4.7
  reasoning_effort: high
```

你也可以钉住 preset 的某个 **variation**：内置 preset 会暴露 `reasoning`、`speed`、`thinking` 这类 group (见 [reference/builtins：Variation groups](../reference/builtins.md#variation-groups))：

```yaml
controller:
  llm: anthropic/claude-opus-4.7@reasoning=xhigh
  # 或，明确形式
  variation_selections:
    reasoning: xhigh
```

每个 provider 的 effort 旋钮路径不同。Codex 设 `reasoning_effort`；OpenAI 直连与 OpenRouter 设 `extra_body.reasoning.effort`；Anthropic 直连设 `extra_body.output_config.effort`；Gemini 直连设 `extra_body.google.thinking_config.thinking_level`。用 variation 会自动帮你接好；如果要手动设，见 [reference/configuration：Provider 专属 `extra_body` 说明](../reference/configuration.md#provider-专属-extra_body-说明)。

或是在命令行只为这次运行覆盖：

```bash
kt run path/to/creature --llm codex/gpt-6-sol
```

如果想全部写在 config 里、不要 profile 文件，就用 `model` + `api_key_env` + `base_url`：

```yaml
controller:
  model: gpt-4o
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

### 浏览提供者的模型并存成 preset

先在 **设置 → 提供者** 设好密钥或登录。兼容 OpenAI 与 Anthropic 的 backend 从各自设置的端点读取。Gemini、Codex、Grok、OpenRouter、DeepSeek、MiMo、Qwen 与 OpenCode Go 使用自家服务的目录与凭证。MiniMax 是内置的 OpenAI 兼容提供者。包可以提供自己的目录 hook。Qwen（阿里云 Model Studio）要选择发出密钥的区域并保存它的端点，默认是维吉尼亚；其他区域还需要 Model Studio 的 workspace ID。OpenCode Go 在登录前提供公开目录，设好 Go 密钥后提供工作区目录。OpenRouter 在登录前使用公开目录，有密钥时使用依用户筛选的目录。

打开 **设置 → 模型 → 浏览提供者模型**，选一个提供者，依名称或模型 ID 搜索。选择模型后，在 preset 编辑器检查上下文与输出上限，再保存。已有 preset 的模型会打开那个 preset。打开选择器、选择提供者或按 **刷新** 都只读取所选的提供者；分页的目录一次读一页。端点拒绝列出模型时，选择器会显示错误。已保存的 preset 留在本机，目录离线时仍可用完整的 `provider/name` 选用。

在桌面版或网页版聊天的切换器里，有用户 preset 的提供者会先打开 **已保存的预设**。选 **提供者模型** 可以浏览端点。换到另一个支持的提供者时，切换器会保留你刚才的选择。

自定义的 OpenAI 兼容端点（有自己 base URL 的转送服务，不是官方 OpenAI 目录）通常只列出模型 ID。对这类 OpenAI 与 Codex 端点，KT 会到 [models.dev](https://models.dev) 查模型原厂的条目：只看第一方提供者，所以 `kimi-k3` 那一行来自 Moonshot，不是网关的副本。本机服务器（`localhost`、loopback 或私有地址）会略过，因为它们的上限是自己的。

- 上下文、最大输出、模态、推理等级与速度以 models.dev 的值优先；它没有的字段保留端点的值。
- KT 内置的 preset 优先于两者：只有 KT 没有这个模型或它家族的 preset 时，才套用 models.dev 的推理等级与上限。
- 上下文与输出是原厂的上限；在 preset 编辑器里可以用 `context=` 选更小的值。
- 草稿没有自己的速度分组时，fast 与 ultrafast（以 `service_tier` 设置，models.dev 标为实验性）会成为一个速度分组。
- 每台机器每天最多查一次，并带上存下的 ETag；连不上时延后再试（10 分钟，每次加倍，最长一天），手动刷新在一小时后可以再查。请求不带任何提供者凭证。连不上时，浏览最多等约 30 秒，然后只用端点的值。

已保存的 preset 以 `provider/name` 识别。目录建议的名称和你的 preset 相同时，切换会使用你的 preset 的模型与设置。同一个模型 ID 可以有多个名称，各有不同的上下文上限或 variation；在 **已保存的预设** 里选你要的名称。选择新的模型时，**保存并切换** 会创建 preset。同名而想两个都保留时，打开 **设置 → 模型 → 新增 → 空白预设**，选同一个提供者，另取名称并填入目录里的模型 ID，再保存。

删除自己添加的 provider 时，可以连同它的 preset 一起删除，也可以保留 preset。保留的 preset 会有标记，使用时会说明它的 provider 已不存在；重新添加同名 provider 后就能继续使用。使用这种 preset 的会话会保留所选的模型，不会自行换成别的模型。

在 `kt-ui` 里，`/model` 两者都列出：提供者已保存的 preset，以及旁边一组由提供者自己报告的所有模型（例如 `codex · all`）。在那里选择模型时，没有 preset 会先存一个，已有的会更新成提供者当前的上限（那一行写着 `updates <name>`），然后切换生物。在服务器上运行的会话，列出与保存的都是服务器的 preset。

在 `kt-cli` 或 `kt-tui` 里，打开 `/config`，选 **Browse provider models**，筛选目录并确认 preset，再用 `/model` 选用。

CLI 也有相同的流程。把 `MODEL_ID` 换成第一个命令列出的 ID。

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### 通过 Codex OAuth 使用 GPT-6

运行 `kt login codex` 后，可以选 `codex/gpt-6.2-sol`、`codex/gpt-6.2-astra`、`codex/gpt-6.1-sol`、`codex/gpt-6.1-terra`、`codex/gpt-6-sol`、`codex/gpt-6-luna` 或 `codex/gpt-6-astra`。更新的 Codex 模型来自 Codex 模型目录：默认与可选的推理等级依照目录（例如 GPT-6.3 Astra 默认 `low`，并提供 `persistent`）；先从目录的模型列表保存它，才能以 `codex/<model>` 可选。速度选项（fast/ultrafast）依照 [models.dev](https://models.dev)，那里标为实验性；默认是 normal。从目录得到的模型，`context_window` 是目录的 `max_context_window` 加上 128K 的 Codex 输出保留量：872K + 128K = 1M。能不能使用某个模型仍取决于账户与开放进度；本机的 preset 不会给你访问权。见 [Codex 模型官方文档](https://learn.chatgpt.com/docs/models)。

```yaml
controller:
  llm: codex/gpt-6.1-sol@reasoning=high,speed=fast
```

GPT-6 家族的 preset 以模型完整的 1M 窗口（输入加输出）作为 `max_context`，并记录为 `context_window`。Codex 客户端自己的 272K/500K 是它的运作上限，这里不套用；`context=<size>`（例如 `context=872k` 或 `context=272000`）可为 KT 的压缩门槛选更小的值。GPT-6 preset 提供 low 到 max 的推理等级。这些是订阅的控件，和直接使用 OpenAI API 的设置分开。

`sol` 这类名指向较早的模型；要用新的 preset，请写明确的 provider/model。

### 通过 Codex OAuth 使用 Daybreak Blue

已开通 [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest) 的账户可以直接选用内置的 Codex OAuth preset：

```yaml
controller:
  llm: gpt-daybreak-blue-latest
```

选用前先运行 `kt login codex`。Daybreak 的访问限于依 [Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety) 审批的身份、工作区、模型与产品界面。Daybreak Blue 这个别名指向 `gpt-5.6-sol`，所以提供者的响应可能显示那个模型名称。

## 怎么继承 OOTB 生物？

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

`web_search` 默认使用不需密钥的 DuckDuckGo。要用 Codex 订阅的托管搜索，先运行 `kt login codex`，再设置 `backend: codex`，或用 `/module set web_search backend codex`；这和生物的主模型无关。要用 DeepSeek，先运行 `kt config key set deepseek`，再选 `backend: deepseek_api` 使用不绑模型的 Search API。旧的 `backend: deepseek` 使用 Responses，默认模型是 `deepseek-v4-pro`；存下的 Flash 选项仍可读取，但会返回改用其他模型的提示，因为 Flash 不运行 Responses 搜索。设置 `fallback: duckduckgo` 时，提供者暂时失败会退回 DuckDuckGo；验证与余额错误不会。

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

用 `/module set web_search backend deepseek_api` 与 `/module set web_fetch backend deepseek` 切换运行中的生物。网页版与桌面版：

- **会话设置 → 工具与插件**：编辑所选生物当前的设置。修改会自动保存，套用到之后的调用，保存与恢复后仍在。
- **全域设置 → 工具与插件**：设置新的 Studio 会话的默认值，包括生态瓶成员与在 laboratory worker 上创建的会话。生物明确写出的选项与插件开关优先。

全域默认值不会改变已存在、恢复或复制的会话。会话的修改只更新所选生物与写出的字段。默认值只设置已有的组件，不会加入工具或安装插件。全域目录列出可设置的内置工具与找到的插件；会话设置还包含已加载的可设置自定义工具。

默认值存在 `~/.kohakuterrarium/module-defaults.json`（设置了 `KT_CONFIG_DIR` 时在该目录下）。启用管理令牌时，保存全域设置需要它。Textual TUI 按 **F2 → Tools**，选工具后按 **Save**。Rich CLI 也可以用 `/module edit web_search` 与 `/module edit web_fetch`。

搜索接受 `max_results`（1–50）、`need_content` 与可选的 `ori_question`（1–128 个字符）；可选的 `localization` 是 IP 地址，不是地区码。获取接受 `max_length`（1–100000），默认 backend 是 `auto`（一串获取器）。设置 `fallback: auto` 时，DeepSeek 暂时失败后会改用这一串；政策拒绝与找不到页面不会触发。

直连请求总时限 30 秒，最多三次尝试，并在进程内依端点限速；其他进程共享账户的远程额度。搜索与获取依成功且有结果的请求计费，见 [DeepSeek 说明](https://api-docs.deepseek.com/zh-cn/guides/search/)。

Codex 搜索的模型可以单独选择，例如：

```yaml
tools:
  - name: web_search
    backend: codex
    codex_model: gpt-6.1-sol
```

可选的还有 `gpt-6-sol`、`gpt-6-luna`、`gpt-6-astra` 与 5.x 的模型，默认是 `gpt-5.6-luna`。

自定义（本机模块）：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

包（来自已安装包的 `kohaku.yaml`）：

```yaml
tools:
  - name: kql
    type: package
```

协议请看[自定义模块](custom-modules.md)。

提供者自己的工具也可能自动出现。例如使用 Codex 的生物会自动加入 `image_gen`，除非你不要它：

```yaml
disable_provider_tools:
  - image_gen
```

想保留工具而改它的选项，就在 `tools:` 里明确写出它；明确的条目优先于自动加入的。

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
  - explore
  - critic
  - name: my_critic
    type: custom
    module: ./subagents/critic.py
    config: CRITIC_CONFIG
    can_modify: true
    options:
      budget_inherit: true
```

内置：`explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。`worker`、`coordinator`、`plan`、`research`、`response` 这些旧条目会产生警告并被略过；这类工作请用自定义子代理或图中的生物。

即使没有 `subagents:` 列表，也会自动加入 `fork`。它用父代理上下文的快照处理范围明确的侧边任务；`explore` 与 `critic` 从新的上下文开始。名为 `fork` 的明确条目会覆盖隐含的 preset。要停用上下文 fork 并拒绝 `/btw` 侧边提问：

```yaml
fork_enabled: false
```

三个检查型子代理使用 `read`、`glob`、`grep` 与 `tree`，每 12 次模型调用、每 40 次工具调用提醒一次收尾，没有上限，不自动压缩。`fork` 通过独立的 provider 实例沿用父代理的模型；无法创建另一个实例的 provider 会被拒绝。服务型 preset 使用 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 与 `tool_call_budget: [75, 100]`。限制与 `/btw` 的打开、继续、停止命令见[子代理指南](sub-agents.md)。`/fork` 是另一回事：它复制会话。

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

运行时插件包、预算与压缩的完整说明见[子代理指南](sub-agents.md)。

如果你还在父生物上设置了 `max_iterations`，子代理可以共享这份旧式 turn 预算，也可以拿到一份独立切片：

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
      budget_allocation: 5      # 子代理获得自己的 5-turn 预算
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

每只生物：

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

每种格式的具体样子看 [生物指南的工具格式一节](creatures.md)；要做完全自定义的分隔符看 [配置参考](../reference/configuration.md)。

## 怎么选择生物会扫描哪些 skill 目录？

在创建代理的主机上创建 `~/.kohakuterrarium/skill-settings.yaml`（或 `$KT_CONFIG_DIR/skill-settings.yaml`）。例如，多数生物只用 KT 的 skill，但让工作用的生物也使用为其他工具安装的 skill：

```yaml
skill_discovery:
  default: {user: [kt], project: [kt]}
  "@example/creatures/work": {user: [kt, claude, agents]}
  "@example/creatures/reviewer": {project: []}
```

每个范围取第一个明确写出的列表：先看生物的包参照，再看最近的、来自包的 `base_config` 祖先，最后看 `default`。如果 `reviewer` 继承自 `work`，它会扫描三个用户目录，不扫描任何项目目录。Studio 的工作区目录与开关使用 `default`，不看个别生物的条目。

| 来源 | 用户（home） | 项目（工作目录） |
| --- | --- | --- |
| `kt` | `.kohakuterrarium/skills` | `.kt/skills` |
| `claude` | `.claude/skills` | `.claude/skills` |
| `agents` | `.agents/skills` | `.agents/skills` |

没有符合的列表时，三个来源都会扫描。列表只选择目录，不决定优先顺序：同名时表格里较下面的列优先，项目的 skill 覆盖用户的。包参照要写得和 `child_models` 一样精确，包括 `"@/creatures/work"` 这类本机项目参照。恢复时重建代理，它的 registry 使用当前的设置；恢复的 system 消息仍可能列出先前找到的 skill，要新的索引请开新的会话。这不限制文件系统的访问，也不影响 `prompts/skills` 或包 skill 的 `skills:` 声明。

只检查符合的条目是否写了不存在的范围或来源。文件无法解析，或需要的条目不合规则时，代理会记录警告并以空的 skill registry 继续。Studio 目录会显示错误，不会列出未选目录里的 skill。

## 怎么选 dynamic 或 static skill mode？

```yaml
tool_doc_mode: standard   # 默认：需要时用 `info` 加载完整文档
# 或
tool_doc_mode: full       # 每个工具的用法直接放进 prompt
```

程序性的 skill 是另一层。包的 skill 默认停用，用名称（或 `"*"` 代表所有包 skill）打开：

```yaml
skills:
  - repo-surgery
  - "*"
skill_index_budget_bytes: 4096
```

之后用户可以在运行中用 `/skill ...` 管理找到的 skill；模型则用 `skill` 工具：`skill()` 浏览，`skill(query=...)` 搜索名称与说明，`skill(name=..., arguments=...)` 使用。

## 怎么让生物没有用户输入也能持续工作？

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

`none` input 加任何一种触发器就是标准的 monitor agent 模式。

## 怎么设运行上限？

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

任一条件符合就会停下代理。

如果你要的是「整棵代理树一共只有 N 次 LLM 调用」，用共享的次数预算：

```yaml
max_iterations: 30
```

这份预算由父 controller 使用；`budget_inherit: true` 的子代理默认也从同一份扣。

## 怎么接一条确定性的 pipeline 边？

当生物跑在生态瓶里时，`output_wiring` 会把每回合结束变成一个 `creature_output` 事件，直接落到另一只生物的 queue，完全绕过 channel：

```yaml
output_wiring:
  - runner                                   # 简写：把输出送到 `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # 模板；{content} 等会被填入
  - { to: root, with_content: false }        # metadata-only ping
```

在生态瓶外，`output_wiring` 是无操作。完整的条目形状见 [reference/configuration 的 Output wiring 一节](../reference/configuration.md#输出接线)，生态瓶那一侧的视角见 [生态瓶指南的 output wiring 一节](terrariums.md#输出接线)。

## 怎么让多只生物共用状态 (不通过生态瓶)？

给它们一样的 `session_key`：

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

这两只生物现在共用同一份记忆与同一组频道。当多只生物跑在同一个程序、又不想搭生态瓶时很方便。

## 怎么设置历史搜索与 embedding？

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

详情看 [历史搜索指南](history-search.md)。

## 怎么把生物固定在特定工作目录？

```bash
cd /path/to/project
kt run /path/to/creature
```

执行 `kt run` 时所在的目录就是工作目录，会作为 `pwd` 传进每个工具的 `ToolContext`。已保存的会话用 `kt resume --pwd <path>` 更改。

## 疑难排解

- **环境变量没展开。** 用 `${VAR}` (有大括号)。`$VAR` 会被当字面字符串。
- **子 config「搞丢」了父层的某个工具。** 因为你写了 `no_inherit: [tools]`。拿掉就会改成延伸。
- **Config 加载成功但工具不见。** 简写名称会去查内置工具目录，拼错会静静 fall through。跑 `kt info path/to/creature` 检查。
- **提供者原生的工具没出现。** 确认 backend 在 `provider_native_tools` 里列出它，而且你没有用 `disable_provider_tools` 关掉。
- **换模型时不确定会换到哪一个。** 用完整的 `provider/name`（`/model codex/gpt-6-sol`、`/model openai/gpt-5.4`）。
- **两个设置互相打架。** CLI 覆盖 (`--llm`) > config > `llm_profiles.yaml` 的 `default_model`。

## 延伸阅读

- [配置参考](../reference/configuration.md)：每个字段、型别、默认值。
- [生物指南](creatures.md)：目录结构与解剖。
- [插件指南](plugins.md)、[自定义模块指南](custom-modules.md)、[MCP 指南](mcp.md)、[历史搜索指南](history-search.md)：特定介面怎么接。
