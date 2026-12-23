---
title: 子代理
summary: 配置范围明确的检查型子代理、服务型 preset、自定义子代理与预算。
tags:
  - guides
  - sub-agent
  - budget
---

# 子代理

子代理是生物内部私有的纵向委派。`explore` 与 `critic` 从自己的提示词和收到的任务开始，看不到父代理的对话。默认启用的 `fork` 则继承父代理有效上下文的一份独立快照。轻量的子代理负责检查；大量的委派工作由图中的生物负责。规划与决策留在父代理。

## 在哪里设置

| 要做的事 | 网页、桌面应用 | ktui | 文件 |
|---|---|---|---|
| 给生物子代理 | **Studio** → 该生物 → **子代理** | | 生物设置的 `subagents:` |
| 选择子代理的模型、提示词与限制 | | | `subagents:` 底下的那一项 |
| 查看或停止运行中的子代理 | 聊天里它的块 | Work（`alt+3`） | |

## 任务里提到的文件

子代理会在任务下面得知父代理的工作目录，只写一次。任务里提到的文件如果照写的路径不存在（例如 `bar.py`），但符合父代理读过、编辑过或看到过的文件，KT 会加上一行完整路径：

```
[Known files with these names: bar.py = src/deep/bar.py]
```

聊天里子代理的块也会显示这一行；你写给运行中子代理的消息也一样。`group_send` 与 `group_add_node` 也是如此；在其他目录或其他机器上的生物会得知这些文件在谁的目录里，并附上绝对路径。

## 内置任务型子代理

```yaml
subagents:
  - {name: explore, type: builtin}
  - {name: critic, type: builtin}
```

- **explore：** 回答一个范围明确的工作区问题。请提供问题、搜索范围与已有的发现。它会返回答案、文件证据与覆盖范围的限制。不适合实现或规划；已知是哪个文件时，也不必多这一层。
- **critic：** 独立审查指定的变更、产物或提案。请提供对象、要求、范围；审查变更时附上 diff。它会返回有证据的发现与覆盖范围。不做修复、大范围审计或测试套件。

两者都只有 `read`、`glob`、`grep` 与 `tree`，没有 shell：需要命令输出或 diff 时由父代理提供。对自定义工具来说，只设 `can_modify: false` 并不是沙箱；内置的工具选择本身就排除了写入工具与 shell。其他能力的策略应放在插件。

### 默认值

| 配置 | 两者相同 |
| --- | --- |
| 提醒收尾 | 每 12 次模型调用、每 40 次工具调用 |
| `max_turns`、整次运行的 `timeout` | 无 |
| 自动压缩 | preset 不启用 |
| 交互式 | 否 |

`explore` 按照各子代理的模型映射，没有配置时使用父代理的模型。`critic` 明确继承父代理的模型，除非在它的条目里覆盖。可以为探索挑一个快速、能用工具的 profile，而不必让独立审查也用较弱的模型。

收到提醒时，子代理会被要求用现有的结果写报告。没有东西会强制停下它；要停就用 `stop_task` 或界面。想限制一次运行，可以在条目里写 `max_turns`、`timeout`，或带硬限制的预算：到达硬限制时插件会阻止工具，但仍允许用文字报告；到达 `max_turns` 会报告失败并保留已收集的文字。

这些限制是上限，不是目标。部分完成或受阻的报告必须写明缺少的上下文、未检查的范围与下一个有用的检查。运行成功表示代理正常返回，不代表它的发现已完整覆盖。

### 覆盖提示词、限制或模型

条目上写出的每个字段会取代 preset 的同一字段，其余保持不变。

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
    extra_prompt: "End with PASS or FAIL."   # 加在 preset 的文字后面
  - name: explore
    type: builtin
    system_prompt: "Answer from the tests only."   # 或 prompt_file：取代它
    tools: [glob, grep, read]
```

`kt doctor <creature>` 会写明没有意义的字段。

`plugins` 列表会取代 preset 的列表。同时使用硬性的模型调用预算与 `max_turns` 时，请在两者之间留下报告的余量。`timeout` 限制整次运行的时间，不含运行等待人回答的时间。预算插件目前的 `walltime_budget` 量的是 LLM 调用前后的时间，不是包含工具的总经过时间；不要把它当作整次运行的计时器。

## 上下文 fork 与 `/btw`

每只生物默认都会注册内置的 `fork`，即使没有 `subagents:` 列表。它用父代理目前有效分支的快照回答一个范围明确的侧边任务。这**不会**改变 `explore` 或 `critic`：对这些从新上下文开始的子代理，仍要提供自成一体的问题与证据。

`fork` 只有 `read`、`glob`、`grep` 与 `tree`：不能写入、没有 shell、不能协调图，也不能递归委派。它继承父代理的模型，但必须使用独立的 provider 实例。provider 若没有能返回不同实例的 `fork()`，会被拒绝；KT 绝不会悄悄重用父代理的 provider。这个 preset 的提醒与 `explore` 相同，不自动压缩，也不共享父代理的迭代预算。继承到的工具栏表只是背景信息，不是授予子代理的能力。

与所有子代理相同，上下文 fork 会[遵循父代理的策略](#父代理的策略)。

在生物层面停用这个内置子代理与用户侧边对话：

```yaml
fork_enabled: false
```

启用 fork 时，`subagents:` 里名为 `fork` 的明确条目会覆盖隐含的 preset。例如覆盖它的 timeout：

```yaml
fork_enabled: true                 # 默认；可省略
subagents:
  - name: fork
    type: builtin
    timeout: 300
```

### 不打断主要任务地提问

```text
/btw What does the error we just saw mean?
/btw --continue JOB_ID Which file should I inspect next?
/btw --open JOB_ID
/btw --stop JOB_ID
```

`/btw` 是面向用户的侧边对话，不是父代理的新回合。问题与答案都不会成为父代理的 LLM 输入，完成时也不会唤醒父控制器。父代理忙碌时也能运行。后续提问会接续侧边对话的记录，不是重新获取父代理最新对话的快照；请先等它完成或停止它，再接续。

启用会话持久化时，对话记录会存在同一个子代理 run 与 job ID 下，并记录来源与继承消息的数量。恢复会话后可以重新打开并接续。可见的侧边记录会隐藏继承自父代理的前缀；隐藏只是呈现上的界线，并未从保存的上下文删去。`/btw --stop` 停止的是侧边工作，不是父代理。设置 `fork_enabled: false` 时，`/btw` 会返回已停用的错误。

侧边任务运行中（包括后续提问）时，web 的侧边对话面板会显示与主聊天相同的「KohakUwUing…」指示。显示名称先取自侧边问题的简短标签，而不是内部 job ID。对持久化的 Studio 会话，既有的会话摘要配置也会在后台改善侧边标题，只使用侧边的往来，绝不使用继承的父代理历史。停用摘要时保留最初的标签；重新打开与后续提问都会保留标题。命令仍可用 job ID 指定对象。

控制器也能把 `fork` 当作一般子代理调用；结果按一般的控制器结果路由。这与面向用户的 `/btw` 不同。既有的 **`/fork` 命令没有改变**：它把会话复制成另一个 `.kohakutr` 文件，而不是启动了解上下文的侧边任务。

用代码获取快照，见 [`Agent.capture_context()`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/python.md#context-snapshots)（英文）。

## 服务型 preset

`summarize`、`memory_read` 与 `memory_write` 仍可使用，保有各自的服务行为。它们不会自动加入 kt-biome 的 general Creature。它们的默认预算是 40/60 次模型调用与 75/100 次工具调用，并选用 `auto-compact` 插件包。

## 从旧配置迁移

`worker`、`plan`、`research`、`coordinator` 与 `response` 不是内置子代理。未知或已移除的内置条目会产生一则写明条目名称的警告并被跳过，严格启动时也一样。有效的条目仍会注册，生物也仍可运行。因此先更新 KT 再更新 kt-biome，不会让旧的生物配置坏掉。

请更新 kt-biome 或移除过时的条目。规划留给父代理，大量工作交给图中的生物；应用确实需要时，再声明自定义子代理。从已移除的内置 preset 模块 import 的 Python 代码必须迁移；这项兼容行为只涵盖配置加载。

## 自定义子代理

自定义配置仍受支持；内置列表虽小，并不限制运行时的通用能力。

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

内联条目支持 `SubAgentConfig` 的字段，例如提示词、工具、模型、插件、压缩、`max_turns` 与 `timeout`。运行时预算轴写在 budget 插件的 `options` 下，不是直接写在 `SubAgentConfig` 上。应用需要共享 Python 定义时，使用以模块提供的配置。

## 父代理的策略

每个子代理都遵循父代理正在运行的授权策略：内置与自定义子代理、上下文 fork 与 `/btw`，以及由插件或斜杠命令启动的子代理。内置的 `sandbox` 与 `permgate` 就是这类策略。它们在每次工具调用时、在子代理自己的插件处理之后即时检查；子代理自己的插件照常生效，只能再加限制。父代理的预算、上下文 hook 与生命周期 hook 不共享。

父代理启用 `permgate` 时：

- 问题出现在父代理自己的问题出现的地方，并写明是哪个子代理：`Allow tool: write? (sub-agent worker)`。
- 「Always allow」对整个会话有效：在父代理的问题上允许的工具，子代理不会再问，反过来也一样。
- 后台子代理等待回答时，父代理继续工作。没人回答时，它会一直等到 `timeout_s` 到期（该调用被拒绝）或任务被停止；这次运行有问题等待回答时，它自己的 `timeout` 暂停计时。在没有人能回答的环境（`kt run --task`、没有 UI 的脚本），`timeout` 照常计时并结束等待；请在那里设置 `timeout_s` 或 `allowlist`。
- `default_plugins` 里的 `permgate` 只留在父代理；子代理遵循父代理的那一个，不会得到自己的副本。写在子代理自己 `plugins:` 里的 `permgate` 没有人可问：它会拒绝所有受管的工具，子代理启动时日志会说明。请改设在父代理上。

如果提问期间父代理的策略或其选项有变动，该调用会被阻止，可以重试。自定义插件用 `inherit_fork_policy = True` 加入，见[子代理的授权策略](../reference/plugin-hooks.md#子代理的授权策略)。这些是针对已知工具的授权检查，不是能约束任意自定义工具代码的操作系统沙箱。

## 父代理预算与压缩

预算插件每次运行都会创建新实例。它的模型/工具计数与可选的旧式父代理迭代池分开。运行时，`budget_allocation` 选用一份独立的旧式配额；否则 `budget_inherit: true` 可以重用父代理的迭代池。共享的池可能让子代理比自己的限制更早停止。覆盖内置子代理时，请使用受支持的 `plugins`、`max_turns` 与 `timeout`，不要假设每个配置字段都会叠加。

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
