---
title: 依赖图
summary: 模块导入方向的不变量，以及用于强制验证这些规则的测试。
tags:
  - dev
  - internals
  - architecture
---

# 依赖规则

这个包有严格的单向导入规范。规则通过约定维持，并由
`scripts/dep_graph.py` 验证。目前运行时依赖图没有循环；请继续保持。

## 一句话说清规则

`utils/` 是叶子节点，所有内容都可以导入它；它自身不从框架导入任何内容。`modules/` 只放协议。`core/` 是生物运行时：它会导入 `modules/` 和 `utils/`，但 **绝不** 导入 `builtins/`、`terrarium/`、`studio/`、`bootstrap/`、`api/` 或 `cli/`。`bootstrap/` 和 `builtins/` 在 `core/` + `modules/` 之上装配具体组件。`terrarium/` 托管 graph 中的生物并导入 `core/` + `bootstrap/`。`studio/` 位于 `terrarium/` 之上，负责管理策略。`cli/` 与 `api/` 是 `studio/` / `terrarium/` 加启动 glue 的顶层适配器。

## 分层

从叶节点（底部）到用户/API 层（顶部）：

```text
  cli/, api/                    <- 用户/API adapter
  studio/                       <- 管理 facade 与策略
  serving/                      <- 启动 helper
  terrarium/                    <- Creature graph runtime engine
  bootstrap/, builtins/         <- 组装 + 实现
  core/                         <- Creature runtime
  modules/                      <- 协议（以及一些基底类）
  parsing/, prompt/, llm/, …    <- 支持包
  testing/                      <- 依赖整个堆叠，只供测试使用
  utils/                        <- 叶节点
```

各层细节：

- **`utils/`**：日志、异步辅助工具、文件保护。不得从框架导入任何内容。在这里加入框架导入几乎一定是错的。
- **`modules/`**：协议与基类定义。像是 `BaseTool`、`BaseOutputModule`、`BaseTrigger` 等。不含实现，因此上层任何模块都能依赖它们。
- **`core/`**：`Agent`、`Controller`、`Executor`、`Conversation`、`Environment`、`Session`、频道、事件、registry。也就是 Creature runtime。`core/` 绝不能导入 `terrarium/`、`studio/`、`builtins/`、`bootstrap/`、`serving/`、`cli/` 或 `api/`。这么做会重新引入循环。
- **`bootstrap/`**：从设置创建 `core/` 组件的工厂函数（LLM、工具、IO、子 Agent、触发器）。会导入 `core/` 与 `builtins/`。
- **`builtins/`**：具体工具、子 Agent、输入、输出、TUI、用户命令。内部 catalog（`tool_catalog`、`subagent_catalog`）是具有延迟加载器的叶模块。
- **`terrarium/`**：生物 graph runtime。导入 `core/`、`bootstrap/`、`builtins/`。但它们都不会反向导入 `terrarium/`。
- **`studio/`**：catalog、identity、active sessions、saved-session persistence、attach policy 与 editor 的管理 facade。依赖 `terrarium/` 以及更低层。
- **`serving/`**：Web/desktop 的启动 helper。管理用的代码放在 `studio/`。
- **`cli/`、`api/`**：最上层。一个是 argparse 入口点，另一个是 FastAPI 应用。它们把管理工作交给 `studio/`，把运行时机制交给 `terrarium/`。

请参阅 [`src/kohakuterrarium/README.md`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/README.md)，其中的 ASCII 依赖流程图是唯一可信来源。

## 为什么需要这些规则

这些规则服务三个目标：

1. **没有循环。** 循环会导致初始化顺序脆弱、部分导入错误，以及在启动时容易出问题的导入期副作用。
2. **可测试性。** 如果 `core/` 永远不导入 `terrarium/`，你就能在不启动多 Agent 运行时的情况下单元测试 controller。如果 `modules/` 只放协议，你就能很容易替换实现。
3. **清楚的变更影响面。** 修改 `utils/` 时，所有东西都会重建。修改 `cli/` 时，其他部分都不会。分层让你能预期变更的爆炸半径。

`core/__init__.py` 使用模块层级的 `__getattr__` 做延迟的公开导出。函数内导入要在 dep-graph allowlist 说明理由，而不是用来绕过循环。若模块只在某条路径上需要较重的功能，请在文件顶部用 `deferred("package.module:name")`（`utils/deferred.py`）写出该函数：它在第一次调用时才导入，而依赖图与循环检查仍会看到这条边。

## 工具：`scripts/dep_graph.py`

静态 AST 分析器。会以 UTF-8 读取并遍历 `src/kohakuterrarium/` 下每个 `.py`，解析 `import` / `from ... import`，并把每条边分类为：

- **runtime**：在模块加载时于顶层运行的导入。
- **TYPE_CHECKING**：受 `if TYPE_CHECKING:` 保护，不会进入运行时图。
- **in-function**：函数内导入。默认/循环视图会包含这些边，以便找出隐藏循环；`--module-only` 只看顶层导入。

import hygiene lint 会根据 stdlib、必要依赖、可选依赖、平台限定模块与 `scripts/dep_graph_allowlist.json` 来分类函数内导入。每个 allowlist 条目都要写明 reason。

### 命令

```bash
# 摘要统计 + 跨分组的边数（默认）
python scripts/dep_graph.py

# 运行时 SCC 循环检查（默认含函数内导入）
python scripts/dep_graph.py --cycles

# 函数内导入的策略报告
python scripts/dep_graph.py --lint-imports

# JSON 输出（图 + lint 结果）
python scripts/dep_graph.py --json

# 有解析错误、循环或 lint 违规时以非零结束
python scripts/dep_graph.py --fail

# Graphviz DOT 输出（接到 `dot -Tsvg`）
python scripts/dep_graph.py --dot > deps.dot

# 以 matplotlib 画出分组与模块图到 ./dep-graph.png
python scripts/dep_graph.py --plot

# 统计 + 循环 + 导入 lint
python scripts/dep_graph.py --all
```

主要输出：

- **Top fan-out**：导入最多的模块，通常是组装用的代码（`bootstrap/`、`core/agent/`）。
- **Top fan-in**：被导入最多的模块。应以 `utils/`、`modules/` 与 `core/events.py` 为主。
- **Cross-group edges**：以长条列出跨包边界的边数。出现从 `core/` 到 `terrarium/` 的新边时，请查明原因。
- **SCCs**：应该永远是空的。找到非平凡的 SCC 就表示运行时图有循环；报告附上一条示例路径与形成它的导入语句。
- **Import hygiene**：`--lint-imports` 报告不允许的函数内导入。选用与平台限定的导入自动允许；刻意的例外列在 `scripts/dep_graph_allowlist.json`。

`--plot` 把 `dep-graph.png` 写到当前的工作目录（分组层级，环状排列），重构移动了许多边时方便审查。

### 什么时候运行

- 加入新的子包之前。
- 怀疑有循环导入时（症状：启动时出现 `ImportError`，提到只初始化了一部分的模块）。
- 大规模重构之后的确认。

运行 `python scripts/dep_graph.py --fail`，确认输出包含：

```
None found. The runtime import graph is acyclic.
```

以非零结束时，合并之前先修正解析错误、循环或 lint 违规。CI 以独立的 `test-dep-graph` 工作在 `tests/unit/test_dep_graph_lint.py` 运行同一个检查。

## 加入新的包

先选对层级：

- **它有运行时行为，还是只有基类 / 协议？** 协议放 `modules/`；运行时行为放 `core/` 或专属的子包。
- **它需要 `core.Agent` 吗？** 需要的话，它在 `core/` 之上，不在里面。
- **它是内置（随 KT 发布）还是扩展？** 内置放在 `builtins/`；扩展是独立的包，通过包 manifest 接入。

再遵守该层的导入规则：

- `utils/` 不导入框架的任何东西。
- `modules/` 只导入 `utils/` 与 core 的类型。
- `core/` 导入 `modules/`、`utils/`、`llm/`、`parsing/`、`prompt/`，绝不导入 `terrarium/`、`serving/`、`builtins/`、`bootstrap/`。
- `bootstrap/` 与 `builtins/` 导入 `core/` + `modules/`。
- 其他的都在这之上。

新的边觉得别扭时，多半真的有问题。请加一个叶节点 helper 模块（像 `tool_catalog`）来打断循环，而不是用函数内导入掩盖。函数内导入是最后手段，不是第一选择（见 CLAUDE.md 的 Import Rules）。

## 延伸阅读

- [CLAUDE.md 的 Import Rules](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)：这套规范所执行的约定。
- [`src/kohakuterrarium/README.md`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/README.md)：标准的 ASCII 流程图。
- [internals.md](internals.md)：逐条流程说明每个子包的用途。
