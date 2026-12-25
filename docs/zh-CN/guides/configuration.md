---
title: 配置文件
summary: 生物的配置文件怎么写：换模型、加工具、子代理、触发器、插件，以及从另一只生物改起。
tags:
 - guides
 - config
 - creature
---

# 配置文件

这一页依你想做的事，说明生物的配置文件怎么写。

配置文件用 YAML 写（JSON 和 TOML 也可以）。这里只讲常用的，每个字段的说明在[配置文件参考](../reference/configuration.md)。

先看过[做一只生物](creatures.md)会更容易懂；想知道各部分怎么合在一起，见[组合 Agent](../concepts/foundations/composing-an-agent.md)。

任何地方都可以用环境变量：`${VAR}` 或 `${VAR:default}`。

## 怎么换 model？

连接供应商、密钥和默认模型，见[模型与密钥](models-and-keys.md)。只给一只生物换，写在它的设置里：

写 `kt model list` 列出的模型（用 `kt config llm add` 新增）：

```yaml
controller:
  llm: codex/gpt-6.2-sol
  reasoning_effort: high
```

也可以同时选模型的选项，例如推理强度（`reasoning`）、速度（`speed`）；有哪些见[内置功能参考](../reference/builtins.md#variation-groups)：

```yaml
controller:
  llm: anthropic/claude-opus-5.6@reasoning=xhigh
  # 或者分开写
  variation_selections:
    reasoning: xhigh
```

`reasoning_effort: xhigh` 则不论用哪个模型都这样设置。模型没有这一级时，用最接近、比较低的那一级。在会话里选的（例如 `/model anthropic/claude-opus-5.6@reasoning=low`）优先于两者。

每个供应商的写法不同，要自己写进请求里，见[配置文件参考：供应商专属的 `extra_body`](../reference/configuration.md#provider-专属-extra_body-说明)。

或只在这一次运行时换：

```bash
kt run path/to/creature --llm codex/gpt-6.2-sol
```

想全部写在配置文件里，用 `model`、`api_key_env` 和 `base_url`：

```yaml
controller:
  model: gpt-6.2-sol
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

<a id="浏览供应商的模型并添加"></a>

### 看供应商有哪些模型，并加入

先在 **设置 → 供应商** 设置密钥或登录。之后 KT 向供应商读取它有哪些模型：自己加的兼容 OpenAI 或 Anthropic 的供应商，从你填的地址读；Gemini、Codex、Grok、OpenRouter、DeepSeek、MiMo、Qwen 和 OpenCode Go 从各自的服务读。Qwen（阿里云 Model Studio）要选发出密钥的区域，默认是维吉尼亚，其他区域还要填 Model Studio 的 workspace ID。OpenRouter 和 OpenCode Go 没有密钥也看得到公开的列表。

**设置 → 模型** 最上面是默认模型和压缩用的模型，接着是每个供应商的模型；还没有密钥或登录的排在下面。按 **添加模型**（或供应商旁边的 **+**），点一个模型就会加入并打开。供应商不肯列出模型时会说明，仍然可以用 **自行填写** 加入。加入的模型存在这里，供应商连不上时也还在。

打开一个模型，可以改它平常的推理、速度、缓存、上下文长度和输出，改了马上保存，用到它的地方都会跟着变。改过的内置模型标示 **已修改**；你没改的部分，会继续随新版的 KT 更新。在 **…** 菜单按 **恢复原样** 就回到原来的设置。**所有设置** 里有其他字段、选项和 `extra_body`。

默认模型可以有自己的推理、速度和上下文长度，优先于那个模型平常的设置。在 **设置 → 模型 → 默认模型** 选，或在会话的模型菜单勾 **新的生物也用它**，或在终端写 `kt model default openai/gpt-6.2-sol@reasoning=high,context=200k`。

在这台电脑或家中网络里的供应商（例如 Ollama）不需要密钥。别处的服务器不需要密钥时，在 **设置 → 供应商** 按 **设置密钥 → 不需要密钥**。

在聊天里换模型时，选供应商会先看到 **KT 里的模型**：你加入的和 KT 推荐的，其他的在“显示更多”里。选 **供应商模型** 看供应商的完整列表；在 KT 里搜索不到时，也会自动去那里找。

自己加的兼容 OpenAI 的供应商（例如转送服务）通常只说得出模型的名称。这时 KT 会到 [models.dev](https://models.dev) 查那个模型原厂的数据，例如 `kimi-k3` 查的是 Moonshot 的。在这台电脑或家中网络里的服务器不查，因为它们的上限由自己决定。

- 上下文、最大输出、能不能看图、推理强度和速度，以 models.dev 为准；它没有的，用供应商说的。
- KT 内置的模型优先于两者。
- 上下文和输出是原厂的上限；在模型的页面可以用 `context=` 选小一点的。
- 有 fast 或 ultrafast（models.dev 标为实验性）的模型，会多出速度的选项。
- 每台机器每天最多查一次；连不上时等一会儿再试，最长隔一天，手动刷新在一小时后可以再查。请求里没有你的密钥。连不上时最多等 30 秒，然后只用供应商说的。

模型用 `provider/name` 分辨。同一个模型可以用不同的名称加入好几次，各有不同的上下文上限或选项。供应商列表里的名称和你已经有的相同时，会用你的那一个。想两个都留着，在 **设置 → 模型 → 添加模型 → 自行填写** 选同一个供应商，另外取一个名称，填入模型 ID。

删除自己加的供应商时，可以一起删除它的模型，也可以留着。留着的会有标记，用到时会说明供应商已经不在；加回同名的供应商就又能用。正在用它的会话不会自己换成别的模型。

在 ktui 里，`/model` 列出 KT 里的模型，旁边另有一组供应商自己的完整列表（例如 `codex · all`）。在那里选了 KT 没有的，会先加入；已经有的会更新成供应商现在的上限（那一列写着 `updates <name>`），然后换过去。会话在服务器上运行时，看到的是服务器的模型。

只想加入、不想换过去时，打开 `/config`，选 **浏览供应商模型**。

用命令行也可以。把 `MODEL_ID` 换成第一个命令行出的 ID。

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### 用 ChatGPT 登录使用 GPT 模型

运行 `kt login codex` 之后，KT 用 `codex/gpt-6.2-sol`，免费账号则用 `codex/gpt-6-luna`。`codex/gpt-6.3-astra` 最强，`codex/gpt-6.1-terra` 和 `codex/gpt-6-luna` 比较省额度。能用哪些看你的方案，见 [Codex 模型官方文档](https://learn.chatgpt.com/docs/models)。

```yaml
controller:
  llm: codex/gpt-6.2-sol@reasoning=high,speed=fast
```

这些模型的 `max_context` 是完整的 1M（输入加输出）。Codex 自己的程序用比较小的数字，那是它的选择；想早一点压缩，用 `context=<size>`（例如 `context=272000`）。

账号能用的其他模型，从模型列表加入后写成 `codex/<model>`。推理强度依照 Codex 的列表，速度选项依照 [models.dev](https://models.dev)。

### 用 ChatGPT 登录使用 Daybreak Blue

账号已经开通 [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest) 时，直接写它的名称；在列表里它在“更多”下面：

```yaml
controller:
  llm: codex/gpt-daybreak-blue-latest
```

只有通过 [Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety) 批准的账号能用。回答里可能会出现它背后的模型名称。

<a id="怎么继承-ootb-生物"></a>

## 怎么从现成的生物改起？

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh     # 模型没有这一级时，用低一点的
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

单一的值用你写的；`controller`、`input`、`output` 只换掉你写到的字段；列表加在一起，`name` 相同的用你写的。想整个换掉列表：

```yaml
no_inherit: [tools, subagents]
```

## 怎么加工具？

内置工具只要写名称：

```yaml
tools:
  - bash
  - read
  - web_search
```

要改它的选项：

```yaml
tools:
  - name: web_search
    backend: duckduckgo
    codex_model: gpt-6-luna
    deepseek_model: deepseek-v4-pro
    fallback: none
```

`web_search` 默认用 DuckDuckGo，不需要密钥。要用 Codex 订阅的搜索，先运行 `kt login codex`，再设置 `backend: codex`，或用 `/module set web_search backend codex`；生物本身用什么模型都可以。要用 DeepSeek，先运行 `kt config key set deepseek`，再设置 `backend: deepseek_api`。以前的 `backend: deepseek` 也还能用，默认模型是 `deepseek-v4-pro`；Flash 不能搜索，选了它会提示你换一个。加上 `fallback: duckduckgo`，供应商暂时出错时会改用 DuckDuckGo；密钥不对或余额不足时不会。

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

运行中的生物，用 `/module set web_search backend deepseek_api` 和 `/module set web_fetch backend deepseek` 切换。在网页和桌面应用：

- 会话的 **设置 → 工具与插件**：只改这只生物。改了自动保存，下一次调用就用新的，恢复后也还在。
- 左下的 **设置 → 工具与插件**：之后新开的会话都用这些，包括生态瓶里和其他机器上的生物。生物的配置文件里写明的优先。

改默认值不影响已经有的会话。它只改已经有的工具和插件的选项，不会加入新的。

默认值存在 `~/.kohakuterrarium/module-defaults.json`（设置了 `KT_CONFIG_DIR` 时在那个文件夹）。有管理员令牌时，要有它才能改。在 ktui 里，`/settings` → **工具** 列出生物的工具，在其中一个上按 `enter` 打开选项；`/module edit web_search` 则用你的编辑器打开。

DeepSeek 的搜索可以设置 `max_results`（1–50）、`need_content`、`ori_question`（1–128 个字）和 `localization`（一个 IP 地址，不是地区代码）。读网页可以设置 `max_length`（1–100000），默认的 `auto` 会依次试好几种方法。设置 `fallback: auto` 时，DeepSeek 暂时失败会改用这些方法；拒绝提供或找不到页面时不会。

每次最多等 30 秒，最多试三次。搜索和读网页都是成功而且有结果才计费，见 [DeepSeek 说明](https://api-docs.deepseek.com/zh-cn/guides/search/)。

Codex 搜索用的模型可以另外选，例如：

```yaml
tools:
  - name: web_search
    backend: codex
    codex_model: gpt-6.2-sol
```

也可以用 `gpt-6.3-astra`、`gpt-6.1-terra` 和默认的 `gpt-6-luna`。写了较早的模型时，会用接替它的新模型。

自己写的工具：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

包里的工具（写在包的 `kohaku.yaml`）：

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: kql
    type: package
```

怎么写一个工具，见[自定义模块](custom-modules.md)。

有些供应商自己带着工具，例如用 ChatGPT 或 Grok 订阅的生物会有 `image_gen`。不想要的话：

```yaml
disable_provider_tools:
  - image_gen
```

想留着但改它的选项，就在 `tools:` 里写出它，以你写的为准。

用其他供应商的生物，把这个工具写进去也能画图：

```yaml
tools:
  - image_gen
```

由哪个模型画，跟选对话的模型一样：网页在“设置”→“模型”→“图片用的模型”，单个对话在模型菜单的“图片”。如果这只生物一定要用某一个，就写在配置里：

```yaml
tools:
  - name: image_gen
    options:
      model: gemini/gemini-nano-banana-3
      last_pictures: 2   # 选用；不写就由生物每次自己决定
```

### 改东西前先询问

在新安装的 KT 里，有人看着的会话，生物改东西之前会先问你。这是插件 [`permgate`](../reference/builtin-plugins.md#permgate) 做的。怎么打开或关掉、怎么回答、哪些工具不会问，见[改东西前先询问](asking-before-changes.md)。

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

内置的有：`explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。`worker`、`coordinator`、`plan`、`research`、`response` 已经没有了，写了会警告并略过；这类工作请自己写子代理，或在关系图里加一只生物。

`fork` 不用写也会有。它带着到目前为止的对话，去做一件范围明确的事；`explore` 和 `critic` 则从头开始，不知道之前的对话。自己写了名为 `fork` 的，就用你的。不想要 `fork`，也不想要 `/btw`：

```yaml
fork_enabled: false
```

`explore`、`critic` 和 `fork` 只能看，用 `read`、`glob`、`grep` 和 `tree`。每 12 次模型调用或 40 次工具调用会提醒它收尾，但没有上限，也不会自动压缩。`fork` 用和生物一样的模型。其他的会自动压缩，上限是 `turn_budget: [40, 60]` 和 `tool_call_budget: [75, 100]`。怎么改、`/btw` 怎么用，见[子代理](sub-agents.md)。`/fork` 是另一回事：它复制整个会话。

只用配置文件、不写程序也可以做一个子代理：写 `type: custom`，不写 `module` 和 `config`，把 `SubAgentConfig` 的字段直接写在这里：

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

插件、额度和压缩的完整说明，见[子代理](sub-agents.md)。

生物设置了 `max_iterations` 时，子代理可以从同一份里扣，也可以有自己的一份：

```yaml
max_iterations: 30
subagents:
  - name: explore
    type: builtin
    options:
      budget_inherit: true      # 默认：和生物用同一份
  - name: critic
    type: builtin
    options:
      budget_allocation: 5      # 自己有 5 次
```

## 怎么加触发器？

```yaml
triggers:
  - type: timer
    options: { interval: 300 }
    prompt: "Check for pending tasks."
  - type: schedule
    options: { daily_at: "09:00" }
    prompt: "Say what is planned for today."
  - type: schedule
    options: { daily_at: "17:00", days: [mon, thu] }   # 或 days: [5, last]
    prompt: "Write down what is still open."
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context changed, re-plan if needed."
```

可以用的种类：`timer`、`schedule`、`context`、`channel`、`custom`、`package`。触发时，`prompt` 的内容会送给生物。`schedule` 按钟点触发：`daily_at`、`hourly_at` 或 `every_minutes`。加上 `days` 就只在某几天触发：星期（`mon` 到 `sun`）、日期（`1` 到 `31`）和 `last`（当月最后一天）。没有那一天的月份，就在当月最后一天触发，所以 `31` 在四月是 30 日，在二月是月底。要让生物自己定时间，给它 `add_schedule` 工具，见[怎么加工具？](#怎么加工具)和[内置功能参考](../reference/builtins.md#可安装的-trigger以-type-trigger-形式暴露为工具)。

## 怎么设置压缩？

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna
```

压缩做了什么，见[会话](sessions.md)。

<a id="怎么加自定义-input"></a>

## 怎么加自己的输入？

```yaml
input:
  type: custom
  module: ./inputs/discord.py
  class: DiscordInput
  options:
    token: "${DISCORD_TOKEN}"
    channel_id: 123456
```

内置的有 `cli`、`cli_nonblocking`、`tui`、`none`。语音输入要自己写，或用包里的；写法见[自定义模块](custom-modules.md)和示例 conversational。

<a id="怎么加-named-output-sink"></a>

## 怎么把输出送到别的地方？

让工具或子代理把内容送到特定的地方，例如语音、Discord 或文件：

```yaml
output:
  type: stdout
  named_outputs:
    tts:
      type: console_tts        # 一个字一个字打印出来，方便试试看
      options: { char_delay: 0.02 }
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

内置的有 `stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`。`console_tts` 和 `dummy_tts` 不会真的发出声音；要有声音，请自己写，或用包里的。

<a id="怎么用插件挡工具"></a>

## 怎么用插件拦下某些工具调用？

例如拦下危险的命令：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf", "dd if="]
```

插件怎么写，见[插件](plugins.md)；完整的例子在 [examples/plugins/tool_guard.py](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/plugins/tool_guard.py)。

<a id="怎么注册-mcp-server"></a>

## 怎么加 MCP 服务器？

只给一只生物：

```yaml
mcp_servers:
  - name: git
    transport: stdio
    command: uvx
    args: ["mcp-server-git"]
  - name: docs_api
    transport: streamable_http
    url: https://mcp.example.com/mcp
    headers: { Authorization: "Bearer ${DOCS_API_KEY}" }
```

给所有生物：写在 `~/.kohakuterrarium/mcp_servers.yaml`，格式相同。见 [MCP](mcp.md)。

<a id="怎么换工具调用格式"></a>

## 怎么换工具调用的格式？

```yaml
tool_format: bracket        # [/name]@@arg=value\n[name/]
# 或
tool_format: xml            # <name arg="value"></name>
# 或
tool_format: native         # 供应商自己的工具调用
```

每种格式长什么样子，见[做一只生物](creatures.md)；自己定义格式，见[配置文件参考：`tool_format`](../reference/configuration.md)。

<a id="怎么选择生物会扫描哪些-skill-目录"></a>

## 怎么选择从哪些文件夹找技能？

写在运行生物的那台电脑上的 `~/.kohakuterrarium/skill-settings.yaml`（或 `$KT_CONFIG_DIR/skill-settings.yaml`）。例如大多数生物只用 KT 的技能，工作用的那一只也用为其他程序安装的：

```yaml
skill_discovery:
  default: {user: [kt], project: [kt]}
  "@example/creatures/work": {user: [kt, claude, agents]}
  "@example/creatures/reviewer": {project: []}
```

KT 先找这只生物自己的那一项，再找它从哪只包里的生物改来，最后用 `default`。用户和项目分开找，各用第一个有写的。例如 `reviewer` 从 `work` 改来，就会看用户的三个文件夹，不看项目的。Studio 里的列表一律用 `default`。

| 来源 | 用户（home） | 项目（工作文件夹） |
| --- | --- | --- |
| `kt` | `.kohakuterrarium/skills` | `.kt/skills` |
| `claude` | `.claude/skills` | `.claude/skills` |
| `agents` | `.agents/skills` | `.agents/skills` |

都没有写时，三个来源都会看。名称相同时，表格里下面的优先，项目的优先于用户的。生物要写完整的名称，例如 `"@/creatures/work"`。改了之后要开新的会话，列表才会更新。这只决定从哪里找技能，不影响生物读得到哪些文件，也不影响包里的技能。

文件写错时，生物还是会启动，但没有技能，并在日志里写一笔警告。Studio 会显示错误。

## 提示词里放多少工具说明？

```yaml
tool_doc_mode: standard   # 默认：需要时用 `info` 读完整说明
# 或
tool_doc_mode: full       # 每个工具的用法都写进提示词
```

技能要另外打开。包里的技能默认不打开，写名称就会打开，`"*"` 是全部：

```yaml
skills:
  - repo-surgery
  - "*"
skill_index_budget_bytes: 4096
```

运行中，你可以用 `/skill ...` 打开或关掉；生物用 `skill` 工具：`skill()` 列出，`skill(query=...)` 搜索，`skill(name=..., arguments=...)` 使用。

<a id="怎么让生物没有用户输入也能持续工作"></a>

## 怎么让生物不用等人说话，自己做事？

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

输入设为 `none`，再加上任何一种触发器，就能做成定时检查或监看的生物。

<a id="怎么设运行上限"></a>

## 怎么让它到了某个时候就停？

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

符合任何一项就会停止。

想限制生物和子代理合起来调用模型几次，用共用的额度：

```yaml
max_iterations: 30
```

生物和写了 `budget_inherit: true` 的子代理（默认）都从这一份扣。

<a id="怎么接一条确定性的-pipeline-边"></a>

## 怎么让一只的结果一定送到另一只？

在生态瓶里，`output_wiring` 会在每一轮结束时，把这只生物的输出直接送给另一只，不经过频道，也不用靠模型记得传：

```yaml
output_wiring:
  - runner                                   # 只写名称：把输出送给 `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # {content} 会换成输出的内容
  - { to: root, with_content: false }        # metadata-only ping
```

不在生态瓶里时，它没有作用。所有写法见[配置文件参考：输出接线](../reference/configuration.md#输出接线)，怎么用在团队里，见[生态瓶](terrariums.md#输出接线)。

<a id="怎么让多只生物共用状态-不通过生态瓶"></a>

## 怎么让好几只生物共用记忆（不用生态瓶）？

写相同的 `session_key`：

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

在同一个程序里用 `Agent.build` 创建的这两只，现在共用记忆和频道。

<a id="怎么设置历史搜索与-embedding"></a>

## 怎么设置历史搜索？

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

见[历史搜索](history-search.md)。

<a id="怎么把生物固定在特定工作目录"></a>

## 怎么选择工作文件夹？

```bash
cd /path/to/project
kt run /path/to/creature
```

就是运行 `kt run` 时所在的文件夹，每个工具都从那里算起。存下的会话要换，用 `kt resume --pwd <path>`。

## 疑难排解

- **环境变量没有换成值。** 要写 `${VAR}`，有大括号；`$VAR` 只是一般的文字。
- **少了原来那只生物的某个工具。** 你写了 `no_inherit: [tools]`，拿掉它就会加在一起。
- **设置读得进来，但少了某个工具。** KT 不认识的工具会略过，并在日志里警告。`kt doctor path/to/creature` 会指出是哪一个。
- **供应商自己的工具没有出现。** 看看供应商的 `provider_native_tools` 有没有列出它，以及你有没有把它写在 `disable_provider_tools`。
- **不确定会换到哪个模型。** 写完整的 `provider/name`（`/model codex/gpt-6.2-sol`、`/model openai/gpt-6.2-sol`）。
- **好几个地方都写了模型。** 先用 `--llm`，再看生物的设置，最后是 `llm_profiles.yaml` 的 `default_model`。

## 延伸阅读

- [配置文件参考](../reference/configuration.md)：每个字段、类型和默认值。
- [做一只生物](creatures.md)：文件夹里有什么。
- [插件](plugins.md)、[自定义模块](custom-modules.md)、[MCP](mcp.md)、[历史搜索](history-search.md)。
