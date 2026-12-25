---
title: 子代理
summary: 生物可以把一件小事交给子代理：内置的有哪些、怎么改模型和限制、怎么自己写一个，以及 /btw。
tags:
  - guides
  - sub-agent
  - budget
---

# 子代理

子代理是生物自己用的小帮手，别的生物看不到。`explore` 和 `critic` 只知道自己的提示词和交代的工作，看不到生物的对话。`fork` 一开始就有，它带着生物目前对话的一份副本。子代理适合查东西；大量的工作请交给团队里的其他生物，计划和决定留给生物自己。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 文件 |
|---|---|---|---|
| 给生物子代理 | **Studio** → 该生物 → **它由什么组成** → **子代理** | | 生物设置的 `subagents:` |
| 选择子代理的模型、提示词与限制 | | | `subagents:` 底下的那一项 |
| 让在某个项目里工作的每只生物都有一个子代理 | | | 项目里的 [`.kt/subagents/NAME.md`](#项目的子代理) |
| 看全部的子代理、对一只生物关掉其中一个 | 对话的**设置** → **工具与插件** → **子代理** | 设置 → 工具；`/module disable NAME` | |
| 查看或停止运行中的子代理 | 聊天里它的块 | 工作（`alt+3`） | |

## 任务里提到的文件

子代理会知道生物的工作文件夹在哪里。工作里提到的文件，如果照写的路径找不到（例如 `bar.py`），但是生物读过、改过或看过同名的文件，KT 会在后面加上一行完整路径：

```
[Known files with these names: bar.py = src/deep/bar.py]
```

聊天里子代理的区块也看得到这一行。你写给运行中子代理的消息、`group_send` 和 `group_add_node` 也一样；对方在别的文件夹或别的机器上时，会写出文件在谁的文件夹里和完整路径。

## 子代理被停止时

你可以在界面上停止子代理，生物则用 `stop_task`。它还在执行的工具调用会一起停止；生物会知道是谁停止了它，并读到它到那时为止说过的话。模型没有回应时，子代理会和生物一样等待并重试；你换了模型，它就用生物的新模型继续。KT 被强制结束后，会话里留有子代理最多 15 秒前做过的一切，这次运行算作已停止。无论你在应用里还是用 `kt resume` 重新打开会话，生物都会知道哪些工具和子代理被中断了。

## 内置任务型子代理

```yaml
subagents:
  - {name: explore, type: builtin}
  - {name: critic, type: builtin}
```

- **explore：**回答一个关于工作文件夹的问题。告诉它问题、在哪里找、你已经知道什么。它会给答案、写出在哪个文件看到的，以及哪里没有找。不要用它来写程序或做计划；已经知道是哪个文件时，也不必用它。
- **critic：**用另一双眼睛审查一项修改、成果或计划。告诉它看什么、要求是什么、范围多大，审查修改时附上 diff。它会列出有根据的问题。它不会修，也不适合一次看完整个项目或跑测试。

两者都只有 `read`、`glob`、`grep` 和 `tree`，不能运行命令；需要命令的输出或 diff 时，由生物给它。自己写的工具只设 `can_modify: false` 并不能真的挡住修改。其他限制请用插件。

### 默认值

| 配置 | 两者相同 |
| --- | --- |
| 提醒收尾 | 每 12 次模型调用、每 40 次工具调用 |
| `max_turns`、整次运行的 `timeout` | 无 |
| 自动压缩 | 没有 |

`explore` 用你为子代理设置的模型，没有设置就用生物的。`critic` 用生物的模型，除非你在它的条目里改掉。所以可以让找东西用便宜的模型，审查还是用好的。

收到提醒时，子代理会照现有的结果写报告，没有东西会硬要它停；要停就用 `stop_task` 或画面上的按钮。想限制它，可以在条目里写 `max_turns`、`timeout`，或带硬限制的 `budget`。到了 `budget` 的硬限制，工具不能再用，但还可以写报告；到了 `max_turns` 会算失败，已经写的文字会留着。

报告没有做完时，要写清楚少了什么、哪里没看、下一步看什么。运行成功只表示它正常结束，不表示全部都找过了。

### 覆盖提示词、限制或模型

你在条目里写的字段会取代原本的，没写的照旧。

```yaml
subagents:
  - name: explore
    type: builtin
    max_turns: 18
    timeout: 900
    model: my-fast-profile
    plugins:
      - name: budget
        options:
          turn_budget: [10, 16]
          tool_call_budget: [30, 50]
```

```yaml
subagents:
  - name: critic
    type: builtin
    extra_prompt: "End with PASS or FAIL."   # 接在原本的提示词后面
  - name: explore
    type: builtin
    system_prompt: "Answer from the tests only."   # 或 prompt_file：整个换掉
    tools: [glob, grep, read]
```

`kt doctor <creature>` 会指出没有作用的字段。

`plugins` 会整个取代原本的列表。同时设了模型调用的硬限制和 `max_turns` 时，两个数字之间要留一点空间，它才写得完报告。`timeout` 算的是整次运行的时间，等人回答的时间不算。`budget` 的 `walltime_budget` 只算模型调用的时间，不含工具，所以不能当成整次运行的计时。

<a id="上下文-fork-与-btw"></a>

## `fork` 与 `/btw`

每只生物都有 `fork`，设置里没有 `subagents:` 也一样。它带着目前对话的一份副本，去做一件小事。`explore` 和 `critic` 则不同，它们什么都不知道，要把问题和已知的事写清楚。

`fork` 只有 `read`、`glob`、`grep` 和 `tree`：不能写文件、不能运行命令、不能管团队，也不能再叫别的子代理。它和生物用同一个模型，但是走另外一条连接，供应商不支持这样时就不能用。它收到的提醒和 `explore` 一样，不会自动压缩，也不占生物的额度。副本里看得到生物有哪些工具，但它不能用。

和所有子代理一样，`fork` 也[照生物的规则来](#父代理的策略)。

不要这个子代理，也不要 `/btw` 时，在生物里关掉：

```yaml
fork_enabled: false
```

开着的时候，在 `subagents:` 写一个叫 `fork` 的条目就能改它。例如改它的时限：

```yaml
fork_enabled: true                 # 默认；可省略
subagents:
  - name: fork
    type: builtin
    timeout: 300
```

<a id="不打断主要任务地提问"></a>

### 不打断工作，另外问一件事

```text
/btw What does the error we just saw mean?
/btw --continue Which file should I inspect next?
/btw --more
/btw --open
/btw --stop
```

后面四个都接着最新的那一段。只打 `/btw` 会列出全部，每段有一个编号；要指较早的一段，就把编号接在命令后面（`/btw --open agent_fork_1a2b3c4d`）。

`/btw` 是另外开的一段小对话。问题和答案都不会进到原本的对话，回答完也不会叫醒生物；生物正在忙的时候也能用。再问下去会接着这段小对话，不会重新读一次原本对话的最新内容。上一个还没回答完时，先等它，或停止它。它花的算在生物身上：`kt usage` 里自成一行，也计入生物的[费用上限](cost.md)。问题被上限停下时，用 `--more` 或按它窗口里的按钮，就会放宽上限，并接着回答同一个问题。

有存会话时，这段小对话也会存下来，恢复之后可以再打开、接着问。画面上不会显示从原本对话带来的部分，但它仍然存在文件里。`/btw --stop` 停的是小对话，不是生物。设了 `fork_enabled: false` 时，`/btw` 会说它已停用。

回答的时候，网页上的小对话和主要的聊天一样会显示“KohakUwUing…”，也只有这时才有停止的按钮。标题先用你的问题，之后可能换成更好的一句（和会话摘要用同一个设置，只看小对话的内容）。关掉摘要时就一直用你的问题。命令里也可以用它的 job ID 指定是哪一段。

生物自己也能叫 `fork` 去做事，结果和其他子代理一样交给生物。另外，**`/fork` 命令**是别的东西：它把整个会话复制成另一个 `.kohakutr` 文件。

在程序里取得这份副本，见 [`Agent.capture_context()`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/python.md#context-snapshots)（英文）。

<a id="服务型-preset"></a>

## 其他内置的子代理

`summarize`、`memory_read` 和 `memory_write` 也能用，要自己加到生物里。它们的默认额度是 40/60 次模型调用、75/100 次工具调用，并且会自动压缩。

<a id="从旧配置迁移"></a>

## 旧的设置

`worker`、`plan`、`research`、`coordinator` 和 `response` 已经不是内置的子代理。设置里写了不存在的内置名称时，KT 会警告并跳过，其他的照常，生物也能运行。所以先更新 KT、再更新 kt-biome 没有问题。

更新 kt-biome，或把这些条目删掉就好。计划交给生物自己，大量的工作交给团队里的生物，真的需要时再自己写一个。在 Python 里 import 这些模块的程序则一定要改。

<a id="自定义子代理"></a>

## 自己写一个

子代理可以自己写，和内置的能做一样的事。

```yaml
subagents:
  - name: dependency_mapper
    type: custom
    description: Map dependency edges without editing files
    system_prompt: |
      Map the requested import relationships. Return file evidence and gaps.
    tools: [glob, grep, read, tree]
    can_modify: false
    max_turns: 14
    timeout: 600
    plugins:
      - name: budget
        options:
          turn_budget: [8, 12]
          tool_call_budget: [24, 40]
```

条目里可以写 `SubAgentConfig` 的所有字段，例如提示词、工具、模型、插件、压缩、`max_turns` 和 `timeout`。额度写在 `budget` 插件的 `options` 里，不是直接写在条目上。好几个地方要共用时，把它写成 Python 模块。

## 项目的子代理

项目可以把子代理放在自己的文件夹里。在那里工作的每只生物都会有，不必改它的配置。每个子代理是一个文件 `.kt/subagents/NAME.md`：

```markdown
---
description: 检查改动有没有安全问题。发布之前用它。
tools: [read, grep, glob]
---
检查交给你的改动。每个问题都写出文件和行号。
```

| 设置 | |
|---|---|
| `description` | 必填：它做什么、什么时候用。生物看这个来选 |
| `name` | 没写就用文件名；可用字母、数字、`_` 和 `-` |
| `tools` | 没写就是 `read`、`glob`、`grep` 和 `tree`。只会得到生物自己也有的工具 |
| `model` | KT 里的模型名称；没写就用生物的模型 |
| `max_turns`、`timeout` | 限制；没写就没有 |
| `can_modify` | 是否告诉生物它会改文件；没写就看工具决定 |

- 从仓库根目录到工作文件夹，每一层都算，最近的优先。
- 新的或改过的文件从下一次问模型开始有效，进行中的对话也一样。生物换到别的文件夹，就用那里的子代理。
- 名称相同时，生物自己配置里的子代理优先。
- 不能用的文件会略过，并告诉生物和你原因。
- 这种文件不会运行自己的代码，[父代理的策略](#父代理的策略)和其他子代理一样有效。

在配置里写 `project_subagents: false` 就不使用。[kt-biome](https://github.com/Kohaku-Lab/kt-biome) 的插件 `project_agents` 还会读取项目为 Claude Code（`.claude/agents`）和 Codex（`.codex/agents`）准备的 agent；它的生物 `general` 默认打开。

## 父代理的策略

每个子代理都照着生物的规则来，包括内置的、自己写的、`fork`、`/btw`，以及插件或命令启动的。这里的规则指 `sandbox` 和 `permgate` 这类插件，每次用工具时都会检查。子代理自己的插件只能再加限制，不能放宽。生物的额度和其他插件不会跟着过去。

生物开着 `permgate` 时：

- 子代理要问的事，出现在生物平常问你的地方，并写明是哪个子代理：`允许它写入 notes.md？（子代理 worker）`。
- **这个会话都允许**对整个会话有效：在父代理的问题上允许的工具，子代理不会再问，反过来也一样。
- 后台子代理等待回答时，生物继续工作。没人回答时，它会一直等到 `timeout_s` 到期（该调用被拒绝）或工作被停止；这次运行有问题等待回答时，它自己的 `timeout` 暂停计时。在没有人能回答的环境（`kt run --task`、没有 UI 的脚本），`timeout` 照常计时并结束等待；请在那里设置 `timeout_s` 或 `allowlist`。
- `default_plugins` 里的 `permgate` 只留在父代理；子代理遵循父代理的那一个，不会得到自己的副本。写在子代理自己 `plugins:` 里的 `permgate` 没有人可问：所以要问的工具一律拒绝，启动时日志会说明。请写在生物身上。

等你回答的时候规则改了，那次调用会被拦下，可以再试一次。自己写的插件要加入，设 `inherit_fork_policy = True`，见[子代理的授权策略](../reference/plugin-hooks.md#子代理的授权策略)。这些检查只管 KT 认识的工具，不是操作系统的沙盒，挡不住工具自己的代码想做的事。

<a id="父代理预算与压缩"></a>

## 额度和压缩

`budget` 插件每次运行都重新计算，和生物自己的额度分开。条目里的 `budget_allocation` 给它一份自己的额度；`budget_inherit: true` 则和生物共用，这时它可能比自己的限制更早停下。改内置的子代理时，用 `plugins`、`max_turns` 和 `timeout` 就好。

需要较长上下文的自定义子代理，请明确启用压缩：

```yaml
subagents:
  - name: document_reader
    type: custom
    system_prompt: "Read the supplied documents and report evidence and uncertainty."
    tools: [read, grep]
    default_plugins: [auto-compact]
    compact:
      max_tokens: 120000
      threshold: 0.75
      keep_recent_turns: 4
    max_turns: 30
    timeout: 900
    plugins:
      - name: budget
        options:
          turn_budget: [20, 28]
          tool_call_budget: [40, 60]
```

`auto-compact` 插件包会选用 `compact.auto`；`compact` 区块则配置 manager。三个检查型 preset 默认两者都不选用。与其悄悄延长轻量的运行，不如缩小问题，或改用图中的生物。
