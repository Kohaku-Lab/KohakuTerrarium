---
title: 提示词聚合
summary: 框架在一轮里加入什么、按什么顺序，以及在什么条件下加入。
tags:
  - concepts
  - impl-notes
  - prompt
---

# 提示词聚合

## 这要解决的问题

Agent 的“system prompt”不是一个字符串，甚至不只是一份内容。每一轮有两样东西会送到模型：

1. 组装好的 system prompt，以及
2. 原生工具 schema，由供应商另外传送。

对有 20 个可调用项目的生物来说，schema 是比较大的那一半。只看 prompt 的计算，量到的是比较小的那一半。

两者都由框架负责。它加入的是生物作者无从得知的一切：工具如何派发、后台工作代表什么、现在有哪些频道、送达的消息如何标记。生物自己负责的是“它是谁”。

## 主导的规则

**框架的每个区段都有条件，主题不存在的块就不输出。** 不适用的块比缺少的块更糟，因为它教给模型错的东西：对使用原生函数调用的生物讲调用语法，或对没有频道的生物讲频道礼仪。

## 曾考虑的方案

- **手写 prompt。** 很脆弱，每加一个工具就会坏。
- **永远附上完整文档。** 完整但负担不起：光是工具文档就有数万 token。
- **按需加载。** 只附名称与描述，其余让 Agent 用 `info` 取得。这是业界“逐步揭露”的做法，也就是 `standard` 模式。
- **每个工具各自选择。** 取舍并非对每个工具都相同：有三个互相影响的策略标志的工具值得内嵌，读文件工具则不必。

## 实际的做法

### 三个层级，按生物与工具选择

`tool_doc_mode` 决定默认，`tools:` 的项目可以覆盖。

| 模式 | 描述 | 用法层 | 参数 schema |
| --- | --- | --- | --- |
| `brief` | 有 | 无 | 有，去掉说明文字；第一次使用前要先读 `info` |
| `standard`（默认） | 有 | 无 | 有，完整 |
| `full` | 有 | **内嵌** | 有，完整 |

层级直接对应到文档文件。`builtin_skills/` 里的每个文件以 `## Reference` 分开：上面是 `full` 会内嵌的**用法**层，下面在任何模式都只能通过 `info` 取得。

```yaml
tool_doc_mode: standard          # creature default

tools:
  - { name: read,       type: builtin }
  - { name: multi_edit, type: builtin, doc_mode: full }
```

### 区段的顺序与条件

`prompt/aggregator.py:prompt_sections` 按固定顺序输出这些区段，让供应商端的 prompt 缓存看到稳定的前缀：

| # | 区段 | 输出条件 |
| --- | --- | --- |
| 1 | 生物的基础 prompt | 一律 |
| 2 | `## Presenting your answer` | 有插件通过 `presentation_contribution()` 返回内容 |
| 3 | `## Available Functions` | `tool_format != "native"` |
| 4 | `## Function Documentation` | 有工具的层级为 `full` |
| 5 | `## Tool guidance` | 有工具返回 `prompt_contribution()` |
| 6 | 插件贡献 | 已注册的插件返回内容 |
| 7 | `## Skills` | 技能 registry 不是空的 |
| 8 | `## Working with the group` | 生物所在的图有频道或 wire |
| 9 | `## Your place in the group` | 同 8：它的名字、频道与输出 wire |
| 10 | `## Your team` | 生物与其他生物同在一张图 |
| 11 | `## Untrusted content` | `include_hints_in_prompt` |
| 12 | `## Calling functions` | `tool_format != "native"` |
| 13 | `## Output format` | `include_hints_in_prompt` 且 `tool_format != "native"` |
| 14 | `## Execution model` | `include_hints_in_prompt`，且有可见的工具或子代理；见下文 |
| 15 | 工作文件夹，一行 | `include_hints_in_prompt`，有在其中工作的可见工具，且基础提示词没有写出它 |

第 8 至第 10 区段由 `terrarium/runtime_prompt.py` 生成，放在有标记包围的块里，并在每次拓扑改变时重新组合，因此不会过时。单独的生物在这几段花费零字节；一接上线，块就会出现。这些区段不重复群组工具的描述已经说明的内容；随每个频道或 wire 改变的部分自成一个区段，所以告知这种改变时不必重述其余部分。

### 对话进行中的改变

供应商从对话的开头开始缓存：先是工具，再是 system prompt，然后是消息。所以请求一旦发出，KT 就让那次请求的 system prompt、固定消息与工具清单保持原样。每次请求之前，`core/agent/prompt/` 会询问插件的 `get_prompt_content`，逐个区段比较模型已经知道的内容与现在成立的内容，把差异放在最新一条消息旁边，用户看不到这段文字：

- 新的或改变的区段给出全文；结束的、或恢复原样的区段只用一行；
- 关掉、隐藏或已移除的工具用一行说明。它的 schema 留在清单里，但调用它不会执行；
- schema 改变的工具，给出不同的参数；
- 新的工具在供应商支持时以附加方式给出：Anthropic 自己的 API（Claude Opus 4.8、Sonnet 5.5、Haiku 5.5、Fable 5 及以后），以及 OpenAI 的 Responses WebSocket（GPT-5.4 及以后）。供应商仍拒绝这个请求时，KT 立刻把工具放进工具清单重新发送；直到 KT 结束为止，对这个供应商与模型都直接这样做。

两次请求之间的多个改变合成一段附加；改了又改回来的不会产生附加。

以下情况会重新构建 system prompt，附加内容随之离开上下文：压缩或清除之后、`update_system_prompt(..., replace=True)`、换了模型或供应商、供应商无法附加的新工具、在供应商那里运行的工具有改变、带图片的固定消息有改变，以及间隔超过供应商的缓存时间而又有改变要告知时（`llm/cache_lifetime.py`：Claude 是 5 分钟或 1 小时，GPT-5.6 起是 30 分钟或 12 小时，更早的 GPT 与没有说明的供应商是 24 小时）。恢复的会话沿用保存时的提示词。`agent.get_system_prompt()` 与 `/system_prompt` 给出现在成立的内容；`agent.prompt_changes()` 列出已发送的提示词还没有的部分。

### schema 的构建

`llm/tools/build.py` 只陈述一次框架语义，而不是每个工具各说一次：

- `run_in_background` 只出现在声明了 `supports_background` 的工具上。直接调用后才发现很慢的情况，由运行中的转后台（`core/jobs/backgroundify.py`）处理；为后台启动的命令也走这条路，启动后才转，所以模型读得到它最初的输出。
- 子代理的上下文隔离写在 `## Execution model`，不在每个 `task` 参数里重复。
- 工具的 `description` 上限是 160 个字符；有容易混淆的相近工具时，带有“Not for …”一句。它是永远加载的一层，也是模型据以选择的字段。

### 框架提示

`prompt/framework_hints.py` 里有六个标准、可覆盖的块：`framework.execution_model`、`framework.call_syntax`、`framework.output_model`、`framework.untrusted_content`、`framework.group_model`、`framework.group_growth`。`kohaku.yaml` 的包层级 `framework_hints:` 会并在生物层级的 `framework_hint_overrides` 之下；空字符串会完全省略该块。

覆盖只取代块的文字，不取代它的条件：主题存在时块才会出现。`## Execution model` 由几个部分组成，每个部分只在它的主题可见时保留（已扣除插件可见性、缺少的 renderer 与关掉的工具）：

| 部分 | 保留条件 |
| --- | --- |
| 工具结果在下一次调用模型时送达；调用纪律的那一句 | 一律（只要该区段存在） |
| 子代理默认在后台运行 | 有可见的子代理 |
| 接受 `run_in_background` 的工具 | 有声明 `supports_background` 的可见工具 |
| 后台工作只报告一次；说明启动了什么，不要轮询或重复做 | 上面两者之一 |
| 服务器、监视程序与守护进程可能永远不会结束；要在后台启动 | 有可在后台运行的可见工具 |
| 子代理调用的上下文是隔离的 | 有可见的子代理 |

`framework.execution_model` 的覆盖是原样的文字。它取代以上所有部分，也不会再依各部分的条件拆开。

调用语法的示例由使用中的格式定义**生成**，不是手写的，所以不会与 parser 接受的内容脱节。

## 维持不变的条件

- **具确定性。** 相同的设置、registry 与插件集合，生成逐字节稳定的 prompt。
- **两份内容不重复。** 供应商已经以 schema 传送的东西，不在文字里再说一次。
- **条件是双向的。** 每个区段的出现*与*不出现，都在 `tests/unit/prompt/test_aggregator.py` 中断言。
- **有预算。** 参考生物的框架内容超过目标时，`tests/integration/test_prompt_budget.py` 会让构建失败。
- **文档不会脱节。** `tests/unit/test_tool_doc_shape.py` 断言每个工具类的描述等于它文件里的描述，并且每个有 schema 的工具都有文档文件，反之亦然。

## 代码中的位置

- `src/kohakuterrarium/prompt/aggregator.py`：组合函数。
- `src/kohakuterrarium/prompt/framework_hints.py`：标准块。
- `src/kohakuterrarium/prompt/tool_contributions.py`：`## Tool guidance`。
- `src/kohakuterrarium/llm/tools/build.py`：构建原生 schema。
- `src/kohakuterrarium/modules/tool/doc_mode.py`：决定层级。
- `src/kohakuterrarium/terrarium/runtime_prompt.py`：实时的图块。
- `src/kohakuterrarium/builtin_skills/`：分层的文档。

## 另请参阅

- [Plugin](../modules/plugin.md)：在运行时贡献 prompt 区段。
- [Tool](../modules/tool.md)：工具文档如何注册。
- [reference/configuration.md：tool_doc_mode, tool_format, include_*](../../reference/configuration.md)
