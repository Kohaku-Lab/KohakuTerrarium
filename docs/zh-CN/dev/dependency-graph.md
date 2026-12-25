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

## 规则

每个包都属于一层。它可以导入自己这一层与下面各层，绝不导入上面的层。顺序是数据，写在 `scripts/dep_graph_layers.json`；`scripts/dep_graph.py --fail` 与 CI 会依它检查每一个导入，函数内的导入与用 `deferred` 写的导入也包括在内。

## 分层

由上到下：

| 层 | 包 | 是什么 |
|---|---|---|
| top | `__main__`, `__briefcase__`, `doors` | 入口点。 |
| cli | `cli` | 命令 kt。 |
| programs | `serving` | 实际运行的服务器与窗口。 |
| faces | `terminal`, `api` | 人或浏览器看到的部分。 |
| machines | `machines`, `mcp_server` | 在另一台机器上、以及为外部程序回答的部分。 |
| studio | `studio`, `package_check`, `compose`, `validate`, `testing` | 管理整个 KT，以及 engine 之上的 Python 接口。 |
| terrarium | `terrarium` | graph 中的生物。 |
| hosting | `hosting`, `packaging` | 作为 KT 住处的这台电脑：进程、安装、隧道。 |
| assembly | `bootstrap`, `external`, `core/agent`, `session/resume`, `plugins_context` | 由各部分组成的生物。 |
| builtins | `builtins`, `stickers`, `mcp` | 随 KT 附带的工具、子代理、插件与命令。 |
| runtime | `modules`, `prompt`, `skills`, `commands`, `core`, `session` | 生物运行所依赖的部分；这些包可以互相导入。 |
| wire | `laboratory` | 机器之间的连接。 |
| llm | `llm` | 模型与它们的提供者。 |
| pieces | `looks`, `skill_docs`, `parsing`, `screen`, `builtin_skills`, `packages`, `browser`, `computer` | 各是一种能力，可单独使用。 |
| utils | `utils` | 没有自己主题的工具。 |
| ground | `errors`, `link`, `launcher` | 独立；其他程序与安装器不需要其余部分就能使用。 |

较长的路径优先于较短的：`core/agent` 是组装好的 agent，在 `builtins` 之上，`core` 的其余部分则在下面。`session/resume` 也一样。

`browser`、`computer`、`screen`、`launcher`、`link` 与 `errors` 各自独立：文件中的 `only` 列出它们可以导入的全部包，类型注解用的导入也算在内。

一个文件夹最多 20 个模块。超过的要在 `large_folders` 写明数量与理由，且不得再增加。

## 为什么需要这些规则

这些规则服务三个目标：

1. **没有循环。** 循环会导致初始化顺序脆弱、部分导入错误，以及在启动时容易出问题的导入期副作用。
2. **可测试性。** 如果 `core/` 永远不导入 `terrarium/`，你就能在不启动多 Agent 运行时的情况下单元测试控制器。如果 `modules/` 只放协议，你就能很容易替换实现。
3. **清楚的变更影响面。** 修改 `utils/` 时，所有东西都会重建。修改 `cli/` 时，其他部分都不会。分层让你能预期变更的爆炸半径。

`core/__init__.py` 使用模块层级的 `__getattr__` 做延迟的公开导出。函数内导入要在 dep-graph allowlist 说明理由，而不是用来绕过循环。若模块只在某条路径上需要较重的功能，请在文件顶部用 `deferred("package.module:name")`（`utils/deferred.py`）写出该函数：它在第一次调用时才导入，而依赖图与循环检查仍会看到这条边。

## 工具：`scripts/dep_graph.py`

静态 AST 分析器。会以 UTF-8 读取并遍历 `src/kohakuterrarium/` 下每个 `.py`，解析 `import` / `from ... import`，并把每条边分类为：

- **运行时**：在模块加载时于顶层运行的导入。
- **TYPE_CHECKING**：受 `if TYPE_CHECKING:` 保护，不会进入运行时图。
- **in-function**：函数内导入。默认/循环视图会包含这些边，以便找出隐藏循环；`--module-only` 只看顶层导入。

import hygiene lint 会根据 stdlib、必要依赖、可选依赖、平台限定模块与 `scripts/dep_graph_allowlist.json` 来分类函数内导入。每个 allowlist 条目都要写明 reason。

### 别人的模块

源代码里导入、用 `deferred` 延后或用 `import_module` 载入的每个第三方模块，在
`pip install kohakuterrarium` 之后都必须存在，否则 KT 必须知道它可能不在。由 `pyproject.toml` 决定：

- **一定在**：列在 `dependencies`，适用于所有系统，Android 应用也保留。
- **可能不在**：在某个 extra 里、`dependencies` 中只给部分系统、被 `packaging/android/postcreate.py`
  去掉，或来自别处（脚本里的 `FROM_ELSEWHERE` 写明来源）。它要在 `try`/`except ImportError`
  或函数里导入。任何模块的顶层导入都不能一路走到它，只有 `PARTS_FOR` 里的部分例外，例如 `terminal/ktui`。
- **不允许**：哪里都没列，或只在 `dev` 里；使用者没有 `dev`。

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

`--plot` 把 `dep-graph.png` 写到当前的工作文件夹（分组层级，环状排列），重构移动了许多边时方便审查。

### 什么时候运行

- 加入新的子包之前。
- 怀疑有循环导入时（症状：启动时出现 `ImportError`，提到只初始化了一部分的模块）。
- 大规模重构之后的确认。

运行 `python scripts/dep_graph.py --fail`，确认输出包含：

```
None found. The runtime import graph is acyclic.
```

以非零结束时，合并之前先修正解析错误、循环或 lint 违规。CI 的 `guards` 工作在 `tests/unit/test_dep_graph_lint.py` 运行同一个检查。

## 加入新的包

在 `scripts/dep_graph_layers.json` 给它一个位置：在它导入的一切之上的最低一层。没有位置的包会被检查指出来。

- **是运行时行为，还是只有基类与协议？** 协议放 `modules/`；运行时行为放 `core/` 或自己的包。
- **它是关于 graph、管理 KT、这台电脑，还是画面？** 那它属于 `terrarium/`、`studio/`、`hosting/` 或 `terminal/`，而不是放在第一个用到它的工具或命令旁边。
- **内置还是扩展？** 内置放在 `builtins/`；扩展是独立的包，通过包 manifest 接入。

检查拒绝一个导入时：

- 这个模块其实是关于上层包的：搬到那里。
- 它需要的只是一个类型或名称：把那个往下搬。
- 它只是要回调：由上层包把函数传进来。

写成函数内导入没有用，它一样会被检查。例外写进同一个文件的 `exceptions` 并附上理由；没有导入再用到它时就必须删除。

## 延伸阅读

- [CLAUDE.md 的 Import Rules](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)：这套规范所执行的约定。
- [`src/kohakuterrarium/README.md`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/README.md)：标准的 ASCII 流程图。
- [框架内部机制](internals.md)：逐条流程说明每个子包的用途。
