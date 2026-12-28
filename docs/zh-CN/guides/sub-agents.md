---
title: 子代理
summary: "一只生物自己的帮手：KT 自带哪些、用 /btw 顺便问一句、你自己或某个项目的子代理、它们的模型和额度。"
tags:
  - guides
  - sub-agent
  - budget
---

# 子代理

生物派一个帮手去查点东西或检查它做的活，愿意的话一次派好几个，拿回来的只有答案，它自己的对话因此保持简短。你自己也能用一个：`/btw` 顺便问一句，它知道前面聊过什么，问完对话里不留痕迹。

`explore` 负责找，`critic` 负责检查，两个都只从任务开始；`fork` 知道它父级知道的一切。帮手读完汇报，决定由生物来做。要交出去的活比一个答案大时，就给[团队](terrariums.md)加一只生物。

## 在哪里设置

| 想做什么 | 网页、桌面应用 | ktui | 文件 |
|---|---|---|---|
| 给生物配子代理 | **Studio** → 这只生物 → **它由什么组成** → **子代理** | | 生物配置里的 `subagents:` |
| 指定子代理的模型、提示词和限制 | | | `subagents:` 下的那一项 |
| 让在某个项目里干活的每只生物都有一个子代理 | | | 项目里的 [`.kt/subagents/NAME.md`](#项目的子代理) |
| 查看全部子代理，给某只生物关掉一个 | 对话的**设置** → **工具与插件** → **子代理** | 设置 → 工具；`/module disable NAME` | |
| 看着或停掉正在运行的子代理 | 聊天里它那一块 | 工作（`alt+3`） | |

## 任务里提到的文件

子代理会被告知生物的工作目录，只说一次，附在任务下面。任务里提到的文件如果照写法找不到（比如 `bar.py`），但和生物读过、改过或看到过的某个文件对得上，KT 会补一行完整路径：

```
[Known files with these names: bar.py = src/deep/bar.py]
```

聊天里子代理那一块也会显示这行。你发给运行中子代理的消息同样会补上。`group_send` 和 `group_add_node` 也这么做；如果对方在别的目录或别的机器上，会写明这些文件在谁的目录里，并给出绝对路径。

## 子代理被停掉时

你可以在界面上停掉子代理，生物用 `stop_task`。它还没结束的工具调用会一起停掉；生物会知道是谁停的，并能读到子代理到那时为止说过的话。模型不响应时，子代理和生物一样，等一会儿再试；你换了模型，它就用生物的新模型接着跑。KT 被强制结束的话，记录里仍有子代理做过的事和你对它说过的话；这次运行算作被停止。不管你用什么方式重新打开对话，在应用里或用 `kt resume`，生物都会知道哪些工具和子代理被中断了。

## 内置的任务帮手

```yaml
subagents:
  - {name: explore, type: builtin}
  - {name: critic, type: builtin}
```

- **explore：** 回答一个范围明确的工作区问题。把问题、查找范围和已经掌握的情况告诉它。它返回答案、文件里的依据，以及哪些地方没查到。不用它写代码或做计划；已经知道是哪个文件时，也别多绕这一步。
- **critic：** 独立审查指定的改动、产出物或方案。把审查对象、要求、范围告诉它，审改动时附上 diff。它返回有依据的问题，并说明查了哪些。它不动手修，也不适合大范围审计或跑测试套件。

两者都只有 `read`、`glob`、`grep`、`tree`，没有 shell：需要命令输出或 diff 时由生物提供。自定义工具只靠 `can_modify: false` 挡不住，它不是沙箱；内置帮手的工具列表里本来就没有写文件和执行 shell 的。要给它更多能力并加以约束，用插件。

### 默认值

| 设置 | 两个帮手都是 |
| --- | --- |
| 收尾提醒 | 每 12 次模型调用、每 40 次工具调用 |
| `max_turns`、整次运行的 `timeout` | 无 |
| 自动压缩 | 预设不开启 |

`explore` 按给各子代理指定的模型来，没指定就用生物的模型。`critic` 明确继承生物的模型，除非在它那一项里改掉。这样可以给探索配一个快的、支持工具调用的模型，而独立审查不必跟着用更弱的。

到了提醒点，帮手会被要求根据已有内容写报告收尾。提醒本身不会让它停下，要停得用 `stop_task` 或界面。想给一次运行设上限，在条目里写 `max_turns`、`timeout`，或带硬限制的 budget 额度：到硬限制时，插件挡住工具调用，但还允许用文字汇报；到 `max_turns` 则算失败，已经写出的文字保留。

报告不完整或被卡住时，要写明缺什么上下文、哪些范围没查、下一步该查什么。运行成功只说明 Agent 正常返回了，不代表它查全了。

### 覆盖提示词、限制或模型

条目里写了的字段替换预设里对应的字段，没写的保持原样。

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
    extra_prompt: "End with PASS or FAIL."   # added after the preset's text
  - name: explore
    type: builtin
    system_prompt: "Answer from the tests only."   # or prompt_file: replaces it
    tools: [glob, grep, read]
```

`kt doctor <creature>` 会指出不起作用的字段。

`plugins` 列表整个替换预设的列表。同时设了模型调用硬限制和 `max_turns` 时，两者之间要留出写报告的余量。`timeout` 限的是整次运行，等人回答的时间不算在内。budget 插件目前的 `walltime_budget` 只计模型调用前后的时间，不是连工具在内的总耗时，别拿它给整次运行计时。

<a id="上下文-fork-与-btw"></a>

## `fork` 与 `/btw`

每只生物默认都注册了内置帮手 `fork`，没写 `subagents:` 列表也有。它拿生物当前生效分支的一份快照，去办一件范围有限的旁支任务。`explore` 和 `critic` 的行为**不**因此改变：它们仍从空白开始，问题和依据要给全。

`fork` 只有 `read`、`glob`、`grep`、`tree`：不能写文件，不能跑 shell，不能协调团队，也不能再往下派活。它用和生物相同的模型，但必须是独立的供应商实例。供应商没有可用的 `fork()`（能返回另一个实例）就直接拒绝，KT 绝不会悄悄复用生物的那个实例。它的提醒节奏和 `explore` 一样，不自动压缩，也不和生物共用迭代额度。快照里带着的工具清单只是背景信息，不代表它能用那些工具。

和所有子代理一样，`fork` 也[遵守生物的规则](#生物的规则子代理也要守)。

要在生物层面同时关掉内置的 `fork` 和用户的顺便问：

```yaml
fork_enabled: false
```

`fork` 开着时，在 `subagents:` 里显式写一个叫 `fork` 的条目，就覆盖隐含的预设。比如改它的超时：

```yaml
fork_enabled: true                 # default; can be omitted
subagents:
  - name: fork
    type: builtin
    timeout: 300
```

<a id="不打断主要任务地提问"></a>

### 不打断主任务，顺便问一句

```text
/btw What does the error we just saw mean?
/btw --continue Which file should I inspect next?
/btw --more
/btw --open
/btw --stop
```

后四条命令作用在最近一次顺便问上。只打 `/btw` 会列出全部，每条带一个 ID；要指较早的某一条，把 ID 写在命令后面（`/btw --open agent_fork_1a2b3c4d`）。

`/btw` 是给你用的顺便问，不是生物的新一轮。问题和回答都不会进生物的模型输入，答完也不会唤醒生物的控制器。生物正忙时也能问。追问接的是这段顺便问自己的聊天记录，不会重新截一份生物的最新聊天记录；要等上一个答完，或先停掉它，才能继续追问。花费算在这只生物头上，在 `kt usage` 里单列一行，也计入它的[花费上限](cost.md#在上限停下来)。被上限停住的问题，用 `--more` 或它窗口里的按钮放宽上限，再接着答同一个问题。

开启了记录保存时，顺便问的内容存在同一个子代理运行和 job ID 下，附带来源信息和继承了多少条消息。恢复对话后可以重新打开接着问。界面上显示时藏掉了从生物继承来的那段前缀；只是不显示，保存的上下文里并没有抹掉。`/btw --stop` 停的是顺便问的任务，不是生物。`fork_enabled: false` 时，`/btw` 返回已停用的错误。

网页上的顺便问面板，在任务运行时（包括追问）显示和主聊天一样的 “KohakUwUing…” 指示和停止按钮。显示名称先用问题里截出的短标签，不用内部 job ID。对已存盘的 Studio 对话，现有的对话摘要设置还会在后台把标题改得更好，只依据顺便问的往来内容，绝不用继承的生物历史。关掉摘要就一直用最初的标签；重新打开和追问都保留原标题。命令里仍可以用 job ID 指定。

控制器也可以把 `fork` 当普通子代理来调用，结果按常规的控制器结果路由走，这和面向用户的 `/btw` 是两回事。原有的 **`/fork` 命令行为没有变化**：它把对话复制到一个单独的 `.kohakutr` 记录文件，并不会启动带上下文的旁支任务。

要在代码里取快照，见 [`Agent.capture_context()`](../reference/python.md#上下文快照)。

<a id="服务型-preset"></a>

## 服务类预设

`summarize`、`memory_read`、`memory_write` 还在，行为和原来的服务用途一样。kt-biome 的 general 生物不会自动带上它们。默认额度是模型调用 40/60 次、工具调用 75/100 次，并选用了 `auto-compact` 插件包。

<a id="从旧配置迁移"></a>

## 迁移旧配置

`worker`、`plan`、`research`、`coordinator`、`response` 是 KT 3.0 之前的子代理名字。配置里写了未知或已移除的内置条目，KT 发警告指出是哪一条并跳过它，严格启动模式下也是如此。有效的条目照常注册，生物照样能运行。

升级 kt-biome，或者删掉过时的条目。计划留给生物自己做，大块的活交给团队里的生物；应用确实需要时再声明自定义子代理。从已移除的内置预设模块做 Python import 的代码必须改掉；上面说的兼容处理只针对配置加载。

<a id="自定义子代理"></a>

## 自定义子代理

自定义配置仍然支持；内置名单少，不代表运行时的通用能力变少了。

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

内联条目支持 `SubAgentConfig` 的字段，比如提示词、工具、模型、插件、压缩、`max_turns`、`timeout`。运行时额度的各项写在 budget 插件的 `options` 下，不直接写在 `SubAgentConfig` 上。应用需要共享 Python 定义时，用模块形式的配置。

## 项目的子代理

项目可以把子代理放在自己的文件夹里。在那里干活的每只生物都能用，不用改配置。每个子代理是一个 `.kt/subagents/NAME.md` 文件：

```markdown
---
description: Reviews a change for security. Use it before a release.
tools: [read, grep, glob]
---
You review the change you are given. Name file and line of every finding.
```

| 设置 | |
|---|---|
| `description` | 必填：做什么、什么时候用。生物靠它来挑 |
| `name` | 不写就用文件名；可用字母、数字、`_` 和 `-` |
| `tools` | 不写就是 `read`、`glob`、`grep`、`tree`。只给生物自己也有的那些 |
| `model` | KT 里的模型名；不写就用生物的模型 |
| `max_turns`、`timeout` | 限制；不写就没有 |
| `can_modify` | 是否告诉生物它会改文件；不写就按工具判断 |

- 从仓库根目录到工作目录之间的各级文件夹都算数，离得最近的优先。
- 新增或改过的文件从下一次向模型发请求起生效，正在进行的对话也一样。生物换到别的目录，就用那个目录的子代理。
- 重名时，生物自己配置里的子代理优先于项目的。
- 用不了的文件会被跳过，原因会告诉生物和你。
- 这种文件本身不运行任何代码，[生物的规则](#生物的规则子代理也要守)对它和对其他子代理一样生效。

配置里写 `project_subagents: false` 就不加载它们。[kt-biome](https://github.com/Kohaku-Lab/kt-biome) 的插件 `project_agents` 还会读项目为 Claude Code（`.claude/agents`）和 Codex（`.codex/agents`）准备的 Agent；kt-biome 的生物 `general` 默认开着它。

<a id="父代理的策略"></a>

## 生物的规则，子代理也要守

每个子代理都遵守生物正在执行的授权策略：内置的、自定义的、`fork` 和 `/btw`，以及插件或斜杠命令启动的子代理。内置的 `sandbox` 和 `permgate` 就属于这类策略。检查是实时的，每次工具调用都做，排在子代理自己的插件之后；子代理自己的插件照样生效，但只能收得更紧。生物的额度、上下文 hook 和生命周期 hook 不共享给子代理。

生物开着 `permgate` 时：

- 确认问题出现在生物自己提问的同一个地方，并写明是哪个子代理：`允许它写入 notes.md？（子代理 worker）`。
- “一律允许”对整个对话有效：在生物的问题上允许过的工具，子代理不会再问，反过来也一样。
- 后台子代理等回答时，生物继续干自己的。没人回答的话，它一直等到 `timeout_s` 到期（这次调用被拒绝）或任务被停止；运行中有问题挂着时，它自己的 `timeout` 暂停计时。没人能回答的场合（`kt run --task`、没有界面的脚本），`timeout` 照常走，到时结束等待；这种场合请设 `timeout_s` 或 `allowlist`。
- 写在 `default_plugins` 里的 `permgate` 留在生物那里；子代理在那里受它约束，不会另外拿到一份。写在子代理自己 `plugins:` 里的 `permgate` 没人可问：它管的工具一律拒绝，子代理启动时日志会写明。应该设在生物上。

问题还挂着时，生物的策略或策略选项变了，那次调用会被拦下，可以重试。自定义插件要加入继承，设 `inherit_fork_policy = True`，见[子代理的授权策略](../reference/plugin-hooks.md#子代理的授权策略)。这些只是针对已知工具的授权检查，不是能约束任意自定义工具代码的操作系统沙箱。

<a id="父代理预算与压缩"></a>

## 额度和压缩

budget 插件每次运行单独实例化。它记的模型和工具用量，与旧版可选的生物迭代额度池是两套。运行时，`budget_allocation` 分给子代理一份独立的旧版额度；没设的话，`budget_inherit: true` 可以复用生物的迭代额度池。共用额度池可能让子代理在达到自己的限制之前就停下。

自定义 Agent 需要较长上下文时，要显式开启压缩：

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

`auto-compact` 插件包选用 `compact.auto`；`compact` 配置块设置压缩管理器。那三个检查类预设默认两者都不开。与其悄悄把轻量运行拖长，不如把问题缩小，或者交给团队里的一只生物。
