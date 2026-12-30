---
title: 依赖图
summary: 模块之间只能朝哪个方向导入，以及保证这一点的测试。
tags:
  - dev
  - internals
  - architecture
---

# 依赖规则

这个包的导入严格单向。靠约定维持，由 `scripts/dep_graph.py` 验证。运行时没有任何导入环，请保持下去。

## 规则

每个包属于一层。它可以导入自己这一层和下面的层，绝不能导入上面的层。层的顺序写成数据，放在 `scripts/dep_graph_layers.json` 里；`scripts/dep_graph.py --fail` 和 CI 按它检查每一条导入，包括函数里的导入和用 `deferred` 写的导入。

## 分层

从上到下：

| 层 | 包 | 是什么 |
|---|---|---|
| top | `__main__`, `__briefcase__`, `doors` | 入口点。 |
| cli | `cli` | `kt` 命令。 |
| programs | `serving` | 运行起来的服务器和窗口。 |
| faces | `terminal`, `api` | 人或浏览器看到的部分。 |
| machines | `machines`, `mcp_server` | 在另一台机器上应答、以及给外部程序应答的部分。 |
| studio | `studio`, `package_check`, `compose`, `validate`, `testing` | 管理整个 KT，以及引擎之上的 Python 接口。 |
| terrarium | `terrarium` | 组成图的生物。 |
| hosting | `hosting`, `packaging` | 这台电脑作为 KT 安家的地方：进程、安装、隧道。 |
| assembly | `bootstrap`, `external`, `core/agent`, `session/resume`, `plugins_context` | 把各个零件装成一只生物。 |
| builtins | `builtins`, `stickers`, `mcp` | KT 自带的工具、子代理、插件和命令。 |
| runtime | `modules`, `prompt`, `skills`, `commands`, `core`, `session` | 生物运行所依赖的东西；这几个包可以互相导入。 |
| wire | `laboratory` | 机器之间的通信线路。 |
| llm | `llm` | 模型和它们的供应商。 |
| pieces | `looks`, `skill_docs`, `parsing`, `screen`, `builtin_skills`, `packages`, `browser`, `computer` | 每个是一种能力，能单独使用。 |
| utils | `utils` | 不属于任何主题的工具代码。 |
| ground | `errors`, `link`, `launcher` | 完全独立；其他程序和安装器不带其余部分就能用它们。 |

路径长的优先于路径短的：`core/agent` 是装配好的 Agent，层级在 `builtins` 之上，`core` 的其余部分则在下面。`session/resume` 同理。

`browser`、`computer`、`screen`、`launcher`、`link` 和 `errors` 是独立的：JSON 文件里的 `only` 条目列出了它们能导入的全部内容，类型注解的导入也算。

一个文件夹最多放 20 个模块。超过的要在 `large_folders` 里登记数量和理由，并且不许再超过这个数。

## 为什么需要这些规则

这些规则为了三件事：

1. **没有环。** 导入环会让初始化顺序很脆弱，带来“模块只初始化了一半”的错误，以及启动时才发作的导入期副作用。
2. **好测试。** 只要 `core/` 从不导入 `terrarium/`，你就能不启动多 Agent 运行时，单独给控制器写单元测试。只要 `modules/` 里只有协议，换实现就很容易。
3. **改动影响面清楚。** 改 `utils/`，所有东西都要重新构建；改 `cli/`，别的都不受影响。分层让你能预判一处改动的波及范围。

`core/__init__.py` 用模块级的 `__getattr__` 做公共导出的延迟加载。函数内导入要在 dep-graph 的 allowlist 里说明理由，绝不能拿它来绕开导入环。某个模块只在一条执行路径上需要很重的东西时，在文件顶部用 `deferred("package.module:name")`（`utils/deferred.py`）指名那个函数：第一次调用时才导入，而依赖图和环检查照样看得到这条边。

好几个线程同时需要这样的模块时，一次只由一个线程来导入。模块名要到 KT 运行时才能拼出来的情况，以及包里按需加载各部分的 `__getattr__`，请用同一个文件的 `import_module`，不要用 `importlib` 的：两个线程在同一刻分别导入包和它里面的模块，最后会出现 `_DeadlockError`。

## 工具：`scripts/dep_graph.py`

静态 AST 分析器。它遍历 `src/kohakuterrarium/` 下的每个 `.py`，按 UTF-8 读取，解析 `import` / `from ... import`，把每条边归为：

- **runtime**：模块加载时就执行的顶层导入。
- **TYPE_CHECKING**：包在 `if TYPE_CHECKING:` 里，不进运行时图。
- **in-function**：函数体里的导入。默认视图和环检查把它们算进去，藏着的环因此也看得见；`--module-only` 只看顶层导入。

导入规范检查（import hygiene lint）把函数内导入对照标准库、必装依赖、可选依赖、平台专属模块和 `scripts/dep_graph_allowlist.json` 来归类。allowlist 里的每一条导入都要写理由。

### 别人的模块

源码里导入、用 `deferred` 延迟导入或用 `import_module` 加载的每个第三方模块，要么 `pip install kohakuterrarium` 之后一定装好了，要么 KT 得知道它可能缺失。哪个属于哪类，看 `pyproject.toml`：

- **一定在**：列在 `dependencies` 里，对所有系统都装，Android 应用里也保留。
- **可能缺**：在某个 extra 里；在 `dependencies` 里但只给部分系统装；被 `packaging/android/postcreate.py` 剔掉；或来自别处（脚本里的 `FROM_ELSEWHERE` 写明从哪来）。它只能在 `try`/`except ImportError` 里或函数里导入。任何模块顶层的导入链上都不能需要它，`PARTS_FOR` 里列的部分（比如 `terminal/ktui`）除外。
- **拒绝**：哪个列表里都没有，或者只在 `dev` extra 里（用户没有这个 extra）。

### 命令

```bash
# Summary stats + cross-group edge counts (default)
python scripts/dep_graph.py

# Runtime SCC cycle detection (includes in-function imports by default)
python scripts/dep_graph.py --cycles

# In-function import policy report
python scripts/dep_graph.py --lint-imports

# JSON dump (graph + lint result)
python scripts/dep_graph.py --json

# Exit non-zero on parse errors / cycles / lint violations
python scripts/dep_graph.py --fail

# Graphviz DOT output (pipe into `dot -Tsvg`)
python scripts/dep_graph.py --dot > deps.dot

# Render a matplotlib group + module plot into ./dep-graph.png
python scripts/dep_graph.py --plot

# Stats + cycles + import lint
python scripts/dep_graph.py --all
```

主要输出：

- **Top fan-out**：导入别人最多的模块。通常是装配代码（`bootstrap/`、`core/agent/`）。
- **Top fan-in**：被导入最多的模块。排在前面的应该是 `utils/`、`modules/` 和 `core/events.py`。
- **Cross-group edges**：像柱状图一样列出跨包边界的边有多少条。如果冒出一条从 `core/` 到 `terrarium/` 的新边，去查一下。
- **SCCs**：应当永远为空。Tarjan 算法只要找到非平凡的强连通分量，运行时图里就有环。环的报告附一条示例路径，以及构成它的导入语句。
- **Import hygiene**：`--lint-imports` 报告不允许的函数内导入。可选依赖和平台专属的导入自动放行；有意为之的例外写在 `scripts/dep_graph_allowlist.json` 里。

`--plot` 在当前工作目录写出 `dep-graph.png`（分组级别，环形布局）。重构挪动了很多边时，这张图对 PR 评审有用。

### 什么时候运行

- 提交新增子包的 PR 之前。
- 怀疑有循环导入时（症状：启动时的 `ImportError` 提到某个模块只初始化了一部分）。
- 大重构之后做一次检查。

运行 `python scripts/dep_graph.py --fail`，确认输出里有：

```
None found. The runtime import graph is acyclic.
```

如果退出码非零，合并前先修掉解析错误、环或 lint 违规。CI 的 `guards` job 通过 `tests/unit/test_dep_graph_lint.py` 跑同一道检查。

## 加入新的包

在 `scripts/dep_graph_layers.json` 里给它安排位置：放在比它导入的所有东西都高的最低一层。没有位置的包会被检查点名。

- **是运行时逻辑，还是只有基类和协议？** 协议放 `modules/`，运行时逻辑放 `core/` 或它自己的包。
- **它讲的是图、管理 KT、这台电脑，还是屏幕？** 那它属于 `terrarium/`、`studio/`、`hosting/` 或 `terminal/`，不要放在最先用到它的工具或命令旁边。
- **内置还是扩展？** 内置的放 `builtins/`；扩展是独立的扩展包，通过扩展包的 manifest 接入。

检查拒绝某条导入时：

- 这个模块其实讲的是上层包的事：挪到那里去。
- 它需要的只是一个普通类型或一个名字：把那个东西往下挪。
- 它只是要回调：让上层包把函数传进来。

改成函数内导入没有用，一样会算。例外写进同一个文件的 `exceptions` 并附理由；没有任何导入再用到它时，必须删掉。

## 延伸阅读

- [CLAUDE.md §Import Rules](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)：这套导入纪律要落实的约定。
- [`src/kohakuterrarium/README.md`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/README.md)：权威版的 ASCII 流程图。
- [框架内部机制](internals.md)：按流程讲每个子包是干什么的。
