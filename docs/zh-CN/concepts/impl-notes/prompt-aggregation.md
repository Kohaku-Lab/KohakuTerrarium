---
title: 提示词聚合
summary: 框架在一轮里往提示词里放什么、按什么顺序、在什么条件下放。
tags:
  - concepts
  - impl-notes
  - prompt
---

# 提示词聚合

<a id="这要解决的问题"></a>

## 要解决什么问题

Agent 的“系统提示词”不是一个字符串，甚至不止一份东西。每一轮有两样东西发给模型：

1. 组装好的系统提示词，以及
2. 原生工具 schema，由供应商另外传送。

对有 20 个可调用项的生物来说，schema 才是大头。只算提示词，量到的是小的那一半。

两样都归框架管。框架注入的全是生物作者没法知道的东西：工具怎么派发、后台任务意味着什么、现在有哪些频道、送到的消息怎么打标记。“它是谁”归生物自己。

<a id="主导的规则"></a>

## 总原则

**框架的每个区段都带条件：它讲的东西不存在，这一块就不输出。** 不适用的一块比缺一块更糟，因为它在教模型错误的事：给用原生函数调用的生物讲调用语法，给没有频道的生物讲频道礼仪。

<a id="曾考虑的方案"></a>

## 考虑过的方案

- **手写提示词。** 脆弱，一加工具就坏。
- **永远带完整文档。** 齐全但负担不起：光工具文档就有几万 Token。
- **按需加载。** 只发名字和描述，其余让 Agent 用 `info` 去拿。这就是业界说的“渐进式披露”，`standard` 模式就是这么做的。
- **按工具分别选。** 每个工具的取舍不一样：有三个互相影响的策略开关的工具值得内联，读文件的工具不值得。

<a id="实际的做法"></a>

## 实际怎么做

<a id="三个层级按生物与工具选择"></a>

### 三个层级，按生物和工具选

`tool_doc_mode` 定默认值，`tools:` 里的某一项可以单独覆盖。

| 模式 | 描述 | 用法层 | 参数 schema |
| --- | --- | --- | --- |
| `brief` | 有 | 无 | 有，去掉说明文字；第一次使用前要先 `info` |
| `standard`（默认） | 有 | 无 | 有，完整 |
| `full` | 有 | **内联** | 有，完整 |

层级直接对应文档文件本身。`builtin_skills/` 里每个文件在 `## Reference` 处分成两段：上面是**用法**层，`full` 会把它内联进提示词；下面的内容在任何模式下都只能通过 `info` 读到。

```yaml
tool_doc_mode: standard          # creature default

tools:
  - { name: read,       type: builtin }
  - { name: multi_edit, type: builtin, doc_mode: full }
```

<a id="区段的顺序与条件"></a>

### 区段顺序和条件

`prompt/aggregator.py:prompt_sections` 按固定顺序输出这些区段，让供应商那边的提示词缓存看到稳定的前缀：

| # | 区段 | 什么时候输出 |
| --- | --- | --- |
| 1 | 生物的基础提示词 | 总是 |
| 2 | `## Presenting your answer` | 有插件的 `presentation_contribution()` 返回了内容 |
| 3 | `## Execution model` | `include_hints_in_prompt`，且有可见的工具或子代理；见下文 |
| 4 | `## Untrusted content` | `include_hints_in_prompt` |
| 5 | `## Available Functions` | `tool_format != "native"` |
| 6 | `## Function Documentation` | 有工具的层级是 `full` |
| 7 | `## Tool guidance` | 有工具的 `prompt_contribution()` 返回了内容 |
| 8 | 插件贡献 | 已注册的插件返回了内容 |
| 9 | `## Skills` | 技能 registry 不为空 |
| 10 | `## Calling functions` | `tool_format != "native"` |
| 11 | `## Output format` | `include_hints_in_prompt` 且 `tool_format != "native"` |
| 12 | 工作目录和操作系统，一行 | `include_hints_in_prompt`，且有在文件夹里干活的可见工具；基础提示词提过工作目录就不再写它，工具在别处干活时不写操作系统 |
| 13 | 工具所在的另一处 | 生物的工具在另一台电脑上干活 |
| 14 | `## The graph` | 生物能调用 `group_add_node`，或条件同 15 |
| 15 | `## Working with the group` | 生物和别的生物在同一张关系图里，或者有频道或输出转发 |
| 16 | `## Your place in the group` | 条件同 15：它的名字、频道和输出转发 |
| 17 | `## Your team` | 生物和别的生物在同一张关系图里 |

顺序从一般到具体：这只生物是谁、怎么回答、每次调用都要守什么、它能做什么，最后才是只属于这次对话的内容。最后这部分每个对话都不一样，所以它前面的文字保持不变，供应商的缓存用得上。

每件事只说一次，说在用得到的地方：每次调用都适用的写在区段里，某个调用才需要的写在工具上，少见的情况放在 `## Reference` 之下。

第 14 到第 17 区段由 `terrarium/runtime_prompt.py` 渲染进一个带哨兵标记的块，每次拓扑变化都重新组合，所以不会过时。`## The graph` 说清团队是什么：一张成员彼此平等的关系图，而不是一棵树；以及什么时候用消息、频道还是输出转发。单独一只生物，只要能创建帮手就带着这一段，因为它在有团队之前就要决定团队怎么组；不能创建帮手的，单独时在这几段上花 0 字节。一接上线，另外三段就出现在它旁边。它们不重复团队工具描述里已经说过的内容；随每条频道或转发变化的部分单独成段，这样告知这类变化时不用带上其余内容。

<a id="对话进行中的改变"></a>

### 对话途中的变化

供应商从开头缓存一段对话：先是工具，然后系统提示词，然后消息。所以请求一旦发出，KT 就让那次请求里的系统提示词、置顶的内容和工具列表原样不动。每次请求之前，`core/agent/prompt/` 逐个区段对比“模型被告知的内容”和“现在实际成立的内容”，再向插件要它们的 `get_prompt_content`，把差异放在最新一条消息旁边，是一段用户看不到的文字：

- 新增或改过的区段给全文；结束了、或变回原样的区段只用一行；
- 关掉、隐藏或已移除的工具用一行说明。它的 schema 还留在列表里，调用它也不会执行；
- schema 变了的工具，给出有差异的参数；
- 新工具在供应商支持时以追加方式给出：Anthropic 自家的 API（Claude Opus 4.8、Sonnet 5.5、Haiku 5.5、Fable 5 及之后），以及 OpenAI 的 Responses WebSocket（GPT-5.4 及之后）。如果供应商还是拒绝了请求，KT 立刻把工具放进工具列表重发，并且在 KT 退出之前，对这个供应商和模型一开始就这么做。

一次请求之前的多处变化合成一段追加；改了又改回去的不会追加。

下面这些情况，系统提示词会重新构建，追加的内容也从上下文里去掉：压缩或清空之后；调用了 `update_system_prompt(..., replace=True)`；换了模型或供应商；出现供应商没法追加的新工具；运行在供应商那边的工具有改动；带图片的置顶内容有改动；以及停顿时间超过供应商的缓存时间、又有变化要告知（`llm/cache_lifetime.py`：Claude 是 5 分钟或 1 小时，GPT-5.6 及之后是 30 分钟或 12 小时，更早的 GPT 模型和没有说明的供应商是 24 小时）。继续一个对话时沿用当时保存的提示词。`agent.get_system_prompt()` 和 `/system_prompt` 给的是现在实际成立的内容；`agent.prompt_changes()` 列出已发送的提示词里还没有的部分。

<a id="schema-的构建"></a>

### schema 怎么构建

`core/tools/schemas.py` 把框架语义只说一次，不在每个工具上重复：

- `run_in_background` 只出现在声明了 `supports_background` 的工具上。直接调用之后才发现很慢的，由中途转后台（`core/agent/tools/dispatch.py`）处理；本来就要放后台的命令也归它：启动之后才转过去，所以模型读得到它最初的输出。
- 子代理的上下文隔离在 `## Execution model` 里解释，不写进每个 `task` 参数。
- 工具的 `description` 最多 160 个字符；有容易混淆的兄弟工具时带一句“Not for …”。它是始终加载的那一层，模型就靠这个字段选工具。

### 框架提示

`prompt/framework_hints.py` 里有六个标准、可覆盖的块：`framework.execution_model`、`framework.call_syntax`、`framework.output_model`、`framework.untrusted_content`、`framework.group_model`、`framework.group_growth`。`kohaku.yaml` 里扩展包级别的 `framework_hints:` 合并在生物级别的 `framework_hint_overrides` 之下；空字符串表示整块不要。

覆盖只换掉块的文字，不换它的条件：主题存在时这块才出现。覆盖了 `framework.group_model` 的话，这一份同时顶替 `## The graph` 和 `## Working with the group`。`## Execution model` 由几个部分拼成，每个部分只在它讲的东西可见时保留（扣掉插件可见性、缺失的渲染器和关掉的工具之后）：

| 部分 | 保留条件 |
| --- | --- |
| 工具结果在下一次调用时送达 | 总是（只要这个区段存在） |
| 发调用时只写调用本身，旁边不写别的 | `tool_format != "native"` |
| 子代理默认在后台运行 | 有可见的子代理 |
| 接受 `run_in_background` 的工具 | 有声明了 `supports_background` 的可见工具 |
| 后台工作只汇报一次；说一下启动了什么，不要轮询或重复做 | 上面两个条件任一成立 |
| 服务器、监视器和守护进程可能永远不结束；要放后台启动 | 有能在后台运行的可见工具 |
| 子代理调用的上下文是隔离的 | 有可见的子代理 |

`framework.execution_model` 的覆盖是原样使用的文字。它替换以上全部部分，不再按各部分的条件拆开。

调用语法的示例是从当前格式定义**生成**的，不是手写的，所以不会和解析器能接受的写法对不上。

<a id="维持不变的条件"></a>

## 始终成立的条件

- **发出去的开头不动。** 发过一次的内容，在提示词重建之前都逐字节原样再发（`tests/integration/creature/test_sent_prompt.py`）。
- **确定性。** 相同的配置、registry 和插件集合，生成的提示词逐字节一致。
- **两份内容不重复。** 供应商已经用 schema 带上的东西，不在文字里再写一遍。
- **条件双向验证。** 每个区段该出现*和*不该出现，在 `tests/unit/prompt/test_aggregator.py` 里都有断言。
- **有预算。** 参考生物的框架内容超过目标时，`tests/integration/creature/test_prompt_budget.py` 会让构建失败。
- **文档不会走样。** `tests/unit/test_tool_doc_shape.py` 断言每个工具类的描述和它文件里的一致，而且每个有 schema 的工具都有文档文件，反之亦然。

<a id="代码中的位置"></a>

## 代码在哪

- `src/kohakuterrarium/prompt/aggregator.py`：组合函数。
- `src/kohakuterrarium/prompt/framework_hints.py`：标准块。
- `src/kohakuterrarium/prompt/tool_contributions.py`：`## Tool guidance`。
- `src/kohakuterrarium/core/tools/schemas.py`：构建原生 schema。
- `src/kohakuterrarium/modules/tool/doc_mode.py`：决定层级。
- `src/kohakuterrarium/terrarium/runtime_prompt.py`：实时的团队块。
- `src/kohakuterrarium/builtin_skills/`：分层的文档库。

<a id="另请参阅"></a>

<a id="另见"></a>

## 延伸阅读

- [插件](../modules/plugin.md)：在运行时加一个提示词区段。
- [工具](../modules/tool.md)：工具文档怎么注册。
- [配置文件参考里的 tool_doc_mode、tool_format、include_*](../../reference/configuration.md)
