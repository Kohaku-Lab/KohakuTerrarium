---
title: 按任务查配置
summary: 生物配置的“怎么做”：换模型，加工具、子代理或触发器，设上限，让它在服务器上干活，把几只生物接起来。
tags:
 - guides
 - config
 - creature
---

# 按任务查配置

找到你想改的那一项，把那几行抄走。它们都写进生物的 `config.yaml`（JSON、TOML 也行）；这样一个文件夹由什么组成见[做一只生物](creatures.md)，每个字段的类型和默认值见[配置文件参考](../reference/configuration.md)。

| | |
|---|---|
| **用什么思考** | [模型](#怎么换模型)、[压缩](#怎么设置压缩)、[工具调用格式](#怎么换工具调用的格式) |
| **能做什么** | [工具](#怎么加工具)、[子代理](#怎么加子代理)、[MCP 服务器](#怎么注册-mcp-服务器)、[技能](#怎么选择从哪些文件夹找技能)、[插件](#怎么用插件给工具把关) |
| **什么时候运行** | [触发器](#怎么加触发器)、[没有用户时](#没有用户输入时怎么让生物一直跑)、[输入](#怎么加自定义输入)、[输出](#怎么添加具名输出) |
| **走多远** | [轮数和时间](#怎么给一次运行设上限)、[花钱](#怎么按美元设上限)、[先问一声](#改东西前先询问) |
| **在哪里干活** | [服务器或容器](#怎么让它在服务器上干活)、[某个文件夹](#怎么让生物在指定的工作目录里干活) |
| **和别的生物** | [在另一只生物上改](#怎么从现成的生物改起)、[把回答交下去](#怎么接一条固定的流水线) |

任何地方都能用 `${VAR}` 或 `${VAR:default}` 从环境变量取值。生物要用的密钥或密码最好这样给：你在 KT 里为它填过一次，它就待在密钥库里，不会出现在记录文件中。

<a id="怎么换-model"></a>

## 怎么换模型？

连接供应商、设置密钥和默认模型，见[模型与密钥](models-and-keys.md)。只给一只生物换，写在它的配置里。

写一个 `kt model list` 能列出的模型（用 `kt config llm add` 添加）：

```yaml
controller:
  llm: codex/gpt-6.2-sol
  reasoning_effort: high
```

还可以固定模型的某个变体：内置模型有 `reasoning`、`speed`、`thinking` 这样的分组（见[内置功能参考里的 Variation groups](../reference/builtins.md#变体组)）：

```yaml
controller:
  llm: anthropic/claude-opus-5.6@reasoning=xhigh
  # or, the explicit form
  variation_selections:
    reasoning: xhigh
```

`reasoning_effort: xhigh` 意思一样，只是生物不管拿到哪个模型都生效，默认的也好，后来选的也好。模型没有这一档时，取最接近的低一档。在对话里选的选项（比如 `/model anthropic/claude-opus-5.6@reasoning=low`）比这两种都优先。

推理强度在请求里放在哪，各家供应商不一样。要自己手写的话，见[配置文件参考：供应商专属的 `extra_body`](../reference/configuration.md#各供应商的-extra_body)。

也可以只在这一次运行时从命令行换掉：

```bash
kt run path/to/creature --llm codex/gpt-6.2-sol
```

想把设置全写在配置里（不用 profile 文件），用 `model` + `api_key_env` + `base_url`：

```yaml
controller:
  model: gpt-6.2-sol
  api_key_env: OPENAI_API_KEY
  base_url: https://api.openai.com/v1
  temperature: 0.3
```

<a id="浏览供应商的模型并添加"></a>

### 看供应商有哪些模型，挑一个添加

在 **设置 → 供应商** 里，给你用的服务配好密钥或登录。KT 拿你的密钥向那个服务读模型列表。用 Qwen（阿里云 Model Studio）时，选发给你密钥的那个区域，并保存它的接口地址；默认是弗吉尼亚，其他区域还要填 Model Studio 里的 workspace ID。OpenRouter 和 OpenCode Go 在你还没有密钥时给的是公开列表。

**设置 → 模型** 最上面是默认模型和压缩用的模型，下面是每个可用供应商的模型。还没有密钥或登录的供应商排在最下面，一家一行。点 **添加模型**（或供应商旁边的 **+**）会列出这家供应商有什么：点一下就添加并打开，KT 已经有的则只打开。打开列表、选供应商或点 **刷新**，都只读取当前选中的供应商。分页的目录一次取一页。接口不让列出模型时，页面会显示错误，这时仍然可以用 **自行填写** 添加。你的模型存在本地，目录连不上时照样能用完整的 `provider/name` 选中。

打开一个模型，就能改它平时用的推理、速度、缓存、上下文长度和输出。每改一项立刻保存，用到这个模型的地方都跟着变。改过的内置模型名字不变，标着 **已修改**。KT 只记你改过的部分，其余的照样跟着后续版本更新；在它的 **…** 菜单里点 **恢复原样**，你的改动就撤掉了。**所有设置** 里有其他字段、可选项和 `extra_body`。

默认模型自带推理、速度和上下文长度。可以在 **设置 → 模型 → 默认模型** 里和模型一起选，可以在某个对话的模型菜单里勾 **新的生物也用它**，也可以在终端里写：`kt model default openai/gpt-6.2-sol@reasoning=high,context=200k`。它们优先于这个模型平时用的设置。

地址在本机或所在网络内的供应商（比如 Ollama）不用密钥。别处的服务器如果不要密钥，在 **设置 → 供应商** 里点 **设置密钥 → 不需要密钥**。

在桌面应用或网页的聊天里换模型时，打开一个供应商，先看到的是 **KT 里的模型**：你自己的和 KT 推荐的，其余的收在 **显示更多模型** 后面。点 **供应商的模型** 可以浏览接口返回的全部模型；在 KT 里搜不到时，搜索会自己接着去那里找。换到另一个同样支持你选项的供应商时，切换菜单会保留你明确选过的设置。读不到供应商的列表时，你的模型照样显示。

自定义的 OpenAI 兼容接口（用自己 base URL 的中转服务，而不是 OpenAI 官方目录）通常只返回一串模型 ID。下面的做法适用于用自己 base URL 的 OpenAI 和 Codex 中转服务；本地服务器（`localhost`、回环地址或内网地址）跳过，因为它们的上限由自己决定。

对这类接口，KT 会到 [models.dev](https://models.dev) 查模型原厂的条目。只认第一方供应商，所以 `kimi-k3` 那一行来自 Moonshot，而不是某个网关抄的一份。

- 上下文、最大输出、模态、推理档位和速度这几项，models.dev 的值优先于接口上报的值；models.dev 没有的字段保留接口的值。
- KT 内置的模型仍然优先：只有当 KT 没有对应的内置模型或模型系列时（随 KT 发布的系列总是优先），才用目录里的推理档位和上限。
- 上下文和输出的值是原厂的上限，在模型页面上可以用 `context=` 选一个小一些的额度。
- fast 和 ultrafast 速度模式（即 `service_tier`，models.dev 标为实验性）在要添加的模型自己没有速度分组时，会变成它的速度分组。

KT 查 models.dev 很克制：每台机器每天最多查一次，带上存下的 ETag，数据没变就只返回一个没有正文的 304；连不上时退避（从 10 分钟起，每次翻倍，最长一天）；手动刷新目录时，过一小时就可以重新查。请求里不带供应商凭据。models.dev 连不上时，读模型列表最多多等约 30 秒，然后用接口的值。

保存下来的模型用 `provider/name` 区分。目录里推荐的模型和你的某个模型重名时，切换过去用的是你那个模型的 ID 和设置。几个名字可以指向同一个模型 ID，各配不同的上下文上限或变体。在 **KT 里的模型** 下面选你要的名字。选中一个新模型时点 **保存并切换**，它就加进你的模型里。

重名之后两个都想留着：打开 **设置 → 模型 → 添加模型 → 自行填写**，选同一个供应商，另起一个名字，填上目录里的模型 ID，保存。之后就能在 **KT 里的模型** 下面切换这两个名字。

删除自己添加的供应商时，可以连它的模型一起删，也可以留下模型。留下的会打上标记，用到时会提示供应商已经没了；再添加一个同名供应商，它们就又能用。正在用这种模型的对话会继续用它，不会自己换成别的。

在 ktui 里，`/model` 两样都列：KT 里某个供应商的模型，旁边还有一组供应商自己报告的全部模型（比如 `codex · 全部`）。在那里选一个 KT 没有的，就会把它添加进来；选一个保存过的，会按供应商现在的上限更新它（那一行写着 `会更新 <name>`），然后让生物切过去。对话跑在服务器上时，模型列表和保存的模型都是服务器上的。

只想添加、不切换：打开 `/config`，选 **浏览供应商模型**，在供应商目录里过滤，确认你要的模型。

命令行也能走同样的流程。把 `MODEL_ID` 换成第一条命令列出的某个 ID。

```sh
kt config provider models deepseek
kt config provider models deepseek --save MODEL_ID
kt config llm show deepseek/MODEL_ID
```

### 用 ChatGPT 登录使用 GPT 模型

运行 `kt login codex` 之后，KT 默认用 `codex/gpt-6.2-sol`，免费账号用 `codex/gpt-6-luna`。`codex/gpt-6.3-astra` 最强，`codex/gpt-6.1-terra` 和 `codex/gpt-6-luna` 更省套餐额度。账号能用哪些模型取决于套餐，见 [Codex 模型官方文档](https://learn.chatgpt.com/docs/models)。

```yaml
controller:
  llm: codex/gpt-6.2-sol@reasoning=high,speed=fast
```

这些预设把模型完整的 1M 窗口（输入加输出）作为 `max_context`。Codex 客户端用的数字小一些，那是它自己的运行限制；想给 KT 的压缩阈值一个更小的额度，写 `context=<size>`（比如 `context=272000`），多小都行。

账号里的其他模型都在 Codex 模型目录里：从模型列表里保存下来，再用 `codex/<model>` 选它。它的思考档位和默认档位跟着目录走，速度选项跟着 [models.dev](https://models.dev)。

### 用 ChatGPT 登录使用 Daybreak Blue

开通了 [Daybreak Blue](https://developers.openai.com/api/docs/models/gpt-daybreak-blue-latest) 的账号，直接写它的预设名；列表里它收在“更多”后面：

```yaml
controller:
  llm: codex/gpt-daybreak-blue-latest
```

Daybreak 的访问权限按 [Trusted Access for Cyber](https://learn.chatgpt.com/docs/cyber-safety) 授予，只限通过审批的身份、workspace、模型和产品入口。供应商的回复里可能会报出它背后那个模型的名字。

<a id="怎么继承-ootb-生物"></a>

## 怎么从现成的生物改起？

```yaml
name: my-swe
base_config: "@kt-biome/creatures/swe"
controller:
  reasoning_effort: xhigh     # the nearest lower level where a model has none
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

单个的值直接覆盖；`controller`、`input`、`output` 做合并；列表在原有基础上追加，按 `name` 去重。想整个换掉某个列表，而不是追加：

```yaml
no_inherit: [tools, subagents]
```

## 怎么加工具？

内置工具可以简写：

```yaml
tools:
  - bash
  - read
  - web_search
```

带选项：

```yaml
tools:
  - name: web_search
    backend: duckduckgo
    codex_model: gpt-6-luna
    deepseek_model: deepseek-v4-pro
    fallback: none
```

`web_search` 默认还是不需要密钥的 DuckDuckGo。要改用 Codex 订阅自带的搜索，先运行 `kt login codex`，再设 `backend: codex`，或用 `/module set web_search backend codex`；这和生物当前用哪个模型无关。要用 DeepSeek，先运行 `kt config key set deepseek`，再选 `backend: deepseek_api`，它是和模型无关的 Search API。旧的 `backend: deepseek` 走 Responses，默认模型是 `deepseek-v4-pro`。以前保存的 Flash 选择还能读出来，但会返回一条迁移提示，因为 Flash 会忽略 Responses 的搜索。设了 `fallback: duckduckgo`，供应商暂时出错时会回退到 DuckDuckGo；认证错误和余额错误不回退。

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

要给运行中的生物切换，用 `/module set web_search backend deepseek_api` 和 `/module set web_fetch backend deepseek`。在网页和桌面应用的界面里：

- 对话里的 **设置 → 工具与插件** 改的是所选生物当前的配置。改动自动保存，从下一次调用起生效，对话保存后再继续也还在。
- 侧边栏的 **设置 → 工具与插件** 设的是 Studio 新对话的默认值，包括生态瓶的成员，以及在 laboratory 的 worker 上创建的对话。生物自己明确写的选项和插件启用状态优先。

全局默认值从不改动已经有的、继续的或开了分支的对话。在对话里改，只更新选中的生物和你填的字段。默认值只配置已经有的组件，不会添加工具，也不会安装插件。全局目录列出可配置的内置工具和发现到的插件；对话的设置里还有已经加载的、可配置的自定义工具。

默认值保存在 `~/.kohakuterrarium/module-defaults.json`（设了 `KT_CONFIG_DIR` 就在那个目录下）。启用了管理员 Token 时，保存全局默认值需要它。在 ktui 里，`/settings` → **工具** 列出这只生物的工具，在某一个上按 `enter` 打开它的选项。`/module edit web_search` 则在你的编辑器里打开这些选项。

搜索支持 `max_results`（1–50）、`need_content` 和可选的 `ori_question`（1–128 个字符）。可选的 `localization` 填的是 IP 地址，不是地区代码。抓取支持 `max_length`（1–100000）。抓取的默认后端是 `auto`：KT 自己读网页，拿到的文字太少时用一个空白浏览器打开，再不行就问阅读服务 Jina。写了 `fallback: auto`，DeepSeek 暂时失败后才会改走这条链；被策略拒绝和页面不存在这两类错误不会触发。

直接请求的总时限是 30 秒，最多试三次，并在进程内按接口地址控制请求节奏。账号的远程配额和其他进程共用。搜索和抓取按成功且有结果的请求计费，见 [DeepSeek 指南](https://api-docs.deepseek.com/zh-cn/guides/search/)。

Codex 的搜索模型可以单独选，例如：

```yaml
tools:
  - name: web_search
    backend: codex
    codex_model: gpt-6.2-sol
```

还可以选 `gpt-6.3-astra`、`gpt-6.1-terra` 和默认的 `gpt-6-luna`。设置里写了更早的模型时，会用接替它的新模型。

自定义工具（本地模块）：

```yaml
tools:
  - name: my_tool
    type: custom
    module: ./tools/my_tool.py
    class: MyTool
```

扩展包里的工具（来自已安装包的 `kohaku.yaml`）：

<!-- kt-docs: not run: a package of your own -->
```yaml
tools:
  - name: kql
    type: package
```

接口协议见[自定义模块](custom-modules.md)。

供应商提供的工具也可能自动出现。比如用 ChatGPT 或 Grok 订阅的生物会自动加上 `image_gen`，除非你关掉：

```yaml
disable_provider_tools:
  - image_gen
```

想留着这个工具但改它的参数，就在 `tools:` 下面明确写出来；你写的条目优先于自动加上的。

其他供应商的生物，列出这个工具后也能画图：

```yaml
tools:
  - image_gen
```

画图用哪个模型，[和选对话模型一样选](models-and-keys.md#画图用的模型)。总要用某一个模型的生物，直接写明：

```yaml
tools:
  - name: image_gen
    options:
      model: gemini/gemini-nano-banana-3
      last_pictures: 2   # optional; without it the creature decides per picture
```

### 改东西前先询问

新装的 KT 里，有人盯着的对话在改东西之前会先问。这来自新对话默认值里的 [`permgate`](../reference/builtin-plugins.md#permgate) 条目（见上文）。怎么开关、怎么回答、哪些工具不用问，见[改东西前先询问](asking-before-changes.md)。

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

内置的有：`explore`、`critic`、`fork`、`memory_read`、`memory_write`、`summarize`。旧的内置条目 `worker`、`coordinator`、`plan`、`research`、`response` 会报警告并跳过；这类工作用自定义子代理，或者用团队里的生物来做。

即使没写 `subagents:` 列表，`fork` 也会自动加上。它拿父级上下文的一份快照，去做范围明确的支线任务；`explore` 和 `critic` 仍然从零开始。自己写一个名为 `fork` 的条目，会覆盖这个隐含预设。想关掉上下文分叉、不接受 `/btw` 顺便问：

```yaml
fork_enabled: false
```

三个只做查看的子代理用 `read`、`glob`、`grep` 和 `tree`，每 12 次模型调用、每 40 次工具调用会提醒它收尾，没有上限，也不自动压缩。`fork` 通过一个隔离的供应商实例继承父级的模型；创建不出独立实例的供应商会被拒绝。服务类预设保留 `default_plugins: ["auto-compact"]`、`turn_budget: [40, 60]` 和 `tool_call_budget: [75, 100]`。限额，以及 `/btw` 的打开、继续、停止命令，见[子代理](sub-agents.md)。`/fork` 是另一回事：它复制整个对话。

只用 YAML 就能写专门的子代理：写 `type: custom`，不写 `module` 和 `config`，把 `SubAgentConfig` 的字段直接写在条目里：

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

运行时插件包、额度和压缩见[子代理](sub-agents.md)。

如果父级生物还设了 `max_iterations`，子代理可以共用这份旧式的轮数额度，也可以单独分一份：

```yaml
max_iterations: 30
subagents:
  - name: explore
    type: builtin
    options:
      budget_inherit: true      # default: child consumes from the same pool
  - name: critic
    type: builtin
    options:
      budget_allocation: 5      # child gets its own 5-turn pool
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
    options: { daily_at: "17:00", days: [mon, thu] }   # or days: [5, last]
    prompt: "Write down what is still open."
  - type: channel
    options: { channel: alerts }
  - type: context
    options: { debounce_ms: 200 }
    prompt: "Context changed; re-plan if needed."
```

内置的有：`timer`、`schedule`、`happening`、`context`、`channel`、`custom`、`package`。触发时，`prompt` 会作为 `TriggerEvent.prompt_override` 注入。

`schedule` 按时钟走：`daily_at`、`hourly_at` 或 `every_minutes`。加上 `days` 就只在某些天触发：星期几（`mon` 到 `sun`）、每月几号（`1` 到 `31`）和 `last`（当月最后一天）。某个月没有你写的那一天时，就算在当月最后一天，所以 `31` 会落在 4 月 30 日和 2 月底。`happening` 则在手机上发生某件事时触发：`what: charging`、`unplugged`、`tag`、`arrived` 或 `left`，见[生物](creatures.md#手机上发生的事)。想让生物自己定时间，给它 `add_schedule` 工具；见[怎么加工具？](#怎么加工具)和[内置功能参考](../reference/builtins.md#可以装上的触发器用-type-trigger-变成工具)。

## 怎么设置压缩？

```yaml
compact:
  enabled: true
  threshold: 0.8
  target: 0.5
  keep_recent_turns: 5
  compact_model: openai/gpt-6-luna
```

压缩做什么，见[对话与继续](sessions.md)。

<a id="怎么加自定义-input"></a>

## 怎么加自定义输入？

```yaml
input:
  type: custom
  module: ./inputs/discord.py
  class: DiscordInput
  options:
    token: "${DISCORD_TOKEN}"
    channel_id: 123456
```

内置类型有：`cli`、`cli_nonblocking`、`tui`、`none`。音频和语音识别（ASR）输入要做成自定义模块或扩展包里的模块；协议见 conversational 示例和[自定义模块](custom-modules.md)。

<a id="怎么加-named-output-sink"></a>

## 怎么添加具名输出？

工具或子代理想把内容送到某个特定通道（TTS、Discord、文件）时用得上：

```yaml
output:
  type: stdout
  named_outputs:
    tts:
      type: console_tts        # prints character-by-character for quick demos
      options: { char_delay: 0.02 }
    discord:
      type: custom
      module: ./outputs/discord.py
      class: DiscordOutput
      options: { webhook_url: "${DISCORD_WEBHOOK}" }
```

内置输出类型有：`stdout`、`stdout_prefixed`、`console_tts`、`dummy_tts`、`tui`。没有单纯的 `tts` 类型：自带的 TTS 式输出是 `console_tts` 和 `dummy_tts`；功能更全的 TTS 后端要靠自定义输出或扩展包里的输出。

<a id="怎么用插件挡工具"></a>

## 怎么用插件给工具把关？

一个拦截危险命令的生命周期插件：

```yaml
plugins:
  - name: tool_guard
    type: custom
    module: ./plugins/tool_guard.py
    class: ToolGuard
    options:
      deny_patterns: ["rm -rf", "dd if="]
```

插件类怎么写，见[插件](plugins.md)；参考实现是 [examples/plugins/tool_guard.py](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/plugins/tool_guard.py)。

<a id="怎么注册-mcp-server"></a>

## 怎么注册 MCP 服务器？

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

全局的写在 `~/.kohakuterrarium/mcp_servers.yaml`，格式相同。见 [MCP](mcp.md)。

<a id="怎么换工具调用格式"></a>

## 怎么换工具调用的格式？

```yaml
tool_format: bracket        # [/name]@@arg=value\n[name/]
# or
tool_format: xml            # <name arg="value"></name>
# or
tool_format: native         # provider-native function calling
```

每种格式具体长什么样，见[做一只生物](creatures.md)里讲工具格式的那一节；要完全自定义分隔符，见[配置文件参考里的 `tool_format`](../reference/configuration.md)。

<a id="怎么选择生物会扫描哪些-skill-目录"></a>

## 怎么选择从哪些文件夹找技能？

在构建 Agent 的那台主机上创建 `~/.kohakuterrarium/skill-settings.yaml`（或 `$KT_CONFIG_DIR/skill-settings.yaml`）。比如让多数生物只用 KT 的技能，干活的生物还能用为其他工具安装的技能：

```yaml
skill_discovery:
  default: {user: [kt], project: [kt]}
  "@example/creatures/work": {user: [kt, claude, agents]}
  "@example/creatures/reviewer": {project: []}
```

用户范围和项目范围分别决定：依次看生物的扩展包引用、离它最近的打包 `base_config` 祖先、最后是 `default`，取第一个明确写出来的列表。比如 `reviewer` 继承自 `work`，它会扫描三个用户根目录，不扫任何项目根目录。Studio 里工作区的技能目录和开关只用 `default`，不看针对单只生物的条目。

| 来源 | 用户（home） | 项目（工作目录） |
| --- | --- | --- |
| `kt` | KT 文件夹里的 `skills`：`~/.kohakuterrarium`，还有 `KT_CONFIG_DIR` 指定的那个 | `.kt/skills` |
| `claude` | `.claude/skills` | `.claude/skills` |
| `agents` | `.agents/skills` | `.agents/skills` |

没有匹配到任何列表时，三个来源都扫。列表只决定扫哪些目录，不决定优先级：重名时表里靠下的行胜出，项目技能覆盖用户技能。扩展包引用要像 `child_models` 里那样写准确，包括 `"@/creatures/work"` 这样的本地项目引用。继续对话时会重建 Agent，它的技能注册表用当前的设置。恢复出来的系统消息里可能还列着以前发现的技能，想要一份新索引就开一个新对话。这项设置不限制文件系统访问，也不影响 `prompts/skills` 和扩展包技能的 `skills:` 声明。

只有匹配到的条目才检查范围和来源是否有效。文件解析失败，或者用得上的条目无效时，Agent 在日志里记一条技能发现警告，然后带着空的技能注册表继续运行。Studio 的技能目录会报告发现错误，而不是把没选中目录里的技能列出来。

## 提示词里放多少工具文档？

```yaml
tool_doc_mode: standard   # default; `info` loads the full docs on demand
# or
tool_doc_mode: full       # every tool's usage tier inlined into the prompt
```

流程类的技能是另一层。扩展包里的技能默认关闭，要按名字打开（`"*"` 表示所有扩展包技能）：

```yaml
skills:
  - repo-surgery
  - "*"
skill_index_budget_bytes: 4096
```

之后用户可以在运行时用 `/skill ...` 管理发现到的技能，模型则通过 `skill` 工具发现它们：`skill()` 浏览，`skill(query=...)` 按名称和描述搜索，`skill(name=..., arguments=...)` 调用。

<a id="怎么让生物没有用户输入也能持续工作"></a>

## 没有用户输入时，怎么让生物一直跑？

```yaml
input:
  type: none
triggers:
  - type: timer
    options: { interval: 60 }
    prompt: "Check for anomalies."
```

`none` 输入加任意一个触发器，就是监控型 Agent 的标准写法。

<a id="怎么设运行上限"></a>

## 怎么给一次运行设上限？

```yaml
termination:
  max_turns: 15
  max_duration: 600
  idle_timeout: 120
  keywords: ["DONE", "ABORT"]
```

任一条件满足，Agent 就停。

如果你要的是“整棵 Agent 树最多调 N 次模型”，改用共享的迭代额度：

```yaml
max_iterations: 30
```

父级控制器从这份额度里扣；写了 `budget_inherit: true` 的子代理默认也从里面扣。

## 怎么按美元设上限？

```yaml
plugins:
  - name: budget
    options:
      cost_budget: [4, 5]      # a reminder at $4, the end at $5
```

生物本身、它的子代理、`/btw` 和它创建的每一只生物花的钱都算在内，别的机器上的也一样。到了上限，按一下或发 `/more` 就能让它接着做。同一个插件还能限制模型调用次数（`turn_budget`）、工具调用次数和时间；见[参考](../reference/builtin-plugins.md#budget)和[费用](cost.md)。

## 怎么让它在服务器上干活？

```yaml
works_at: dev@vps.example:/srv/bot      # or container:my-box:/work
```

生物、它的对话和你的密钥留在本机；命令和文件在那一边。见[在服务器或容器里工作](work-elsewhere.md)。

<a id="怎么接一条确定性的-pipeline-边"></a>

## 怎么接一条固定的流水线？

生物跑在生态瓶里时，输出转发（output wiring，配置项 `output_wiring`）把每一轮结束变成一个 `creature_output` 事件，直接放进另一只生物的队列，完全绕过频道：

```yaml
output_wiring:
  - runner                                   # shorthand: ship output to `runner`
  - to: analyzer
    prompt: "[From coder] {content}"         # template; {content} etc. filled in
  - { to: root, with_content: false }        # metadata-only ping
```

不在生态瓶里，`output_wiring` 什么也不做。条目的完整写法见[配置文件参考：输出转发](../reference/configuration.md#输出转发)，团队那一侧的说明见[生态瓶里的输出转发](terrariums.md#输出转发)。

<a id="怎么让多只生物共用状态-不通过生态瓶"></a>

## 不用生态瓶，怎么让几只生物共享状态？

给它们写同一个 `session_key`：

```yaml
name: writer
session_key: shared-workspace
---
name: reviewer
session_key: shared-workspace
```

这两只生物现在共用一份记忆和一套频道。几只生物跑在同一个进程里、又不用生态瓶时，很合适。

<a id="怎么设置历史搜索与-embedding"></a>

## 怎么设置历史搜索和它的 embedding？

```yaml
history:
  embedding:
    provider: model2vec
    model: "@retrieval"
```

见[历史搜索](history-search.md)。

<a id="怎么把生物固定在特定工作目录"></a>

## 怎么让生物在指定的工作目录里干活？

```bash
cd /path/to/project
kt run /path/to/creature
```

在哪个目录启动 `kt run`，哪里就是工作目录：它作为 `pwd` 传给每个工具的 `ToolContext`。已经保存的对话要换目录，用 `kt resume --pwd <path>`。

## 排查问题

- **环境变量没有展开。** 要写成 `${VAR}`（带大括号）。`$VAR` 会原样保留。
- **子配置里“丢了”父级的某个工具。** 你声明了 `no_inherit: [tools]`。去掉它就变回追加。
- **配置加载成功，工具却不在。** KT 不认识的工具会被略过，日志里有一条警告。`kt doctor path/to/creature` 会指出是哪一个。
- **供应商原生工具没出现。** 确认后端在 `provider_native_tools` 里声明了它，并且你没有用 `disable_provider_tools` 关掉它。
- **切换模型时拿不准会切到哪个。** 写完整的 `provider/name`（`/model codex/gpt-6.2-sol`、`/model openai/gpt-6.2-sol`）。
- **两处设置打架。** 命令行覆盖（`--llm`）优先于配置；配置优先于 `llm_profiles.yaml` 里的 `default_model`。

## 延伸阅读

- [配置文件参考](../reference/configuration.md)：每个字段、类型和默认值。
- [做一只生物](creatures.md)：文件夹结构和各个组成部分。
- [插件](plugins.md)、[自定义模块](custom-modules.md)、[MCP](mcp.md)、[历史搜索](history-search.md)：怎么接上这几块功能。
