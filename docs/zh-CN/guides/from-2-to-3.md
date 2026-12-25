---
title: 从 2.2 到 3.0
summary: 为 KohakuTerrarium 2.2 写的包、插件、工具、生物或 Python 程序，作者要改什么。
tags:
  - guides
  - migration
  - packages
---

# 从 2.2 到 3.0

给为 2.2 写过东西的作者。2.2.7 的文档教过的每个导入都还能用；模块换了位置的，日志会写一次新位置（见 [3.0 的模块位置](../reference/module-layout-3.0.md)）。`BaseTool` 和 `BasePlugin` 的方法也都还在。大多数包只要改 `kohaku.yaml` 的一行。

从 2.2 以前的版本来的话，请先读 [2.2 的模块位置](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/docs/en/reference/module-layout-2.2.md)（英文）。

## 从这里开始

```bash
kt validate ./my-pack
```

它不需要密钥，也不会调用模型。2.2 的包会得到这样的内容：

```text
kohaku.yaml:3: 提醒：field-kit 的作者还没有用 KohakuTerrarium 3.0.0 试过 0.4.0（作者写的是 >=2.2.0,<3.0.0）。
creatures/scout/config.yaml:8: 提醒：`show_card` 已经没有了，会略过
creatures/scout/config.yaml:12: 提醒：子代理“helper”设了 interactive，但没有作用：它就是一般的子代理。请从配置移除 interactive 和 context_mode。
field-kit [creatures: 1]：没有错误
```

“提醒：”不会让包停下来。没有这两个字的行才是要修的错误。接着用 3.0 跑你自己的测试。

## 包

试过 3.0 之后，把它写进范围：

```yaml
# 之前
framework: ">=2.2.0,<3.0.0"
# 之后：一个包支持 2.2 和 3.0
framework: ">=2.2.0,<4.0.0"
```

`pyproject.toml` 里 `kohakuterrarium` 的上限也一样。

## 生物

| 配置里写的 | 在 3.0 | 要做什么 |
|---|---|---|
| `ask_user` | 加载 `ask` | 不用改 |
| `search_memory` | 加载 `search_history` | 不用改 |
| `show_app`、`canvas_image` | 加载 `canvas` | 不用改 |
| `show_card` | 略过 | 移除；要让用户选择，用 `ask` |
| 子代理 `response` | 略过 | 移除；由生物自己回答 |
| 子代理的 `interactive`、`context_mode`、`output_to`、`output_module` | 没有作用 | 移除；结果交给上层 |

```yaml
# 之前
tools:
  - { name: read, type: builtin }
  - { name: ask_user, type: builtin }
  - { name: show_card, type: builtin }
subagents:
  - name: helper
    type: custom
    description: Looks at one file
    system_prompt: Read the file and report.
    tools: [read]
    interactive: true
    output_to: external
```

```yaml
# 之后，2.2 和 3.0 都能用
tools:
  - { name: read, type: builtin }
  - { name: ask_user, type: builtin }
subagents:
  - name: helper
    type: custom
    description: Looks at one file
    system_prompt: Read the file and report.
    tools: [read]
```

保留旧的工具名称，同一份配置就能在两个版本使用。简写 `- read` 需要 3.0：2.2.7 只读得懂 `{ name: read, type: builtin }`。

生物不再为频道的每条消息开一个回合。有 `@名字` 或回复是给它的、只有它在听，或用户在频道里
写话时，它立刻读；其他的稍后一起读。团队需要每条消息都让所有生物开回合的话，在频道加一行：

```yaml
channels:
  review: { description: 要看的修改, attention: everyone }
```

2.2 会忽略这一行。见[频道消息什么时候读](../reference/configuration.md#频道消息什么时候读)。

## 插件或工具

改了名字的工具，在生物里用的是新名字，配置写旧名字时也一样。比对名称的代码要两个都认得：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
if kwargs.get("tool_name") == "search_memory":
    return {**args, "k": 5}
# 之后
if kwargs.get("tool_name") in ("search_memory", "search_history"):
    return {**args, "k": 5}
```

有些文档从没提过的辅助函数已经没有了：

| 没有了 | 改用 |
|---|---|
| `utils.async_utils`：`run_with_timeout`、`to_thread`、`gather_with_concurrency`、`first_result`、`retry_async`、`collect_async_iterator`、`AsyncQueue` | `asyncio.wait_for`、`asyncio.to_thread`、`asyncio.Semaphore` 和 `asyncio.wait`，或自己写几行 |
| `utils.logging`：`suppress_logging`、`restore_logging`、`disable_colors` | 标准的 `logging` 模块 |
| `modules.subagent`：`InteractiveSubAgent`、`InteractiveOutput`、`ContextUpdate` | 没有：子代理向上层回答 |
| `llm.codex.auth.oauth_login` | 没有；测试里替换它时，给 `monkeypatch.setattr` 加上 `raising=False` |

工具、插件、触发器或子代理的代码如果导入了已经不在的东西，就会被略过，生物照常启动。消息会说明代码用到了什么；在 3.0 有新名称的，也会一并写出。`kt validate` 会把它列为错误。

有两件事不会出错，但行为不同：

- 你的代码放进 `context.session.scratchpad` 的东西，用名称仍然找得到，但模型列出笔记时不再看得到它。请在工具的回答里说出名称。
- `pre_llm_call` 如果在靠近开头的地方放入会变的文字，例如在系统提示词后面放时间，仍然能用，但供应商每次都要重新读整段对话。请把它加在最后一条消息。

测试如果期待内置的 `explore` 或 `critic` 是 `max_turns == 14`，会失败：它们没有固定的轮数。

## 包的页面（`ui.api`）

在 3.0，生物有自己的进程，除非设置改成别的。router 用了 `current_engine`，或它的模块导入 `LocalTerrariumService` 时，也会在那个进程里运行，所以 2.2 接触引擎的两种写法都还能用。请用比较短的那种：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
@router.get("/bots")
async def bots(service=Depends(current_service)):
    if not isinstance(service, LocalTerrariumService):
        raise HTTPException(409, "Local creature required.")
    return [c.name for c in service.engine.list_creatures()]
```

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之后，2.2 和 3.0 都能用
@router.get("/bots")
async def bots(engine=Depends(current_engine)):
    return [c.name for c in engine.list_creatures()]
```

`ui.handler` 留在服务器里。这样的 router 和 handler 不再共享内存：一边存在变量里的东西，另一边看不到。两者需要彼此时，把接触生物的部分移到 [`ui.node`](ui-extensions.md#在生物身边运行的代码uinode)，它只有 3.0 才有。

## Python 程序

2.2.7 有十二个不需要 Discord 机器人的示例程序，在 3.0 用同样的调用都能跑，其中一个要先做这里的第一项修改：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# 之前
alice = await engine.add_creature("@kt-biome/creatures/general")
bob = await engine.add_creature("@kt-biome/creatures/general")
await engine.connect(alice, bob, channel="a_to_b")   # GraphNameConflictError
# 之后，2.2 和 3.0 都能用
alice = await engine.add_creature("@kt-biome/creatures/general", name="alice", io="headless")
bob = await engine.add_creature("@kt-biome/creatures/general", name="bob", io="headless")
await engine.connect(alice, bob, channel="a_to_b")
```

- 同一个图里的两个生物要有不同的名字，2.2 也是这样。
- 有 `io="headless"` 时，生物不会读终端。没有它，程序在 2.2.7 可能跑完了也不会结束。
- `Terrarium.resume` 接续从别的电脑来的会话文件时，不会使用[只有文件提到的](sessions.md#从别处来的会话)工具、程序和地址。`use_all_parts=True`（只有 3.0 有）就会使用。

通过 HTTP 使用服务器的程序，2.2 的 REST 路由都还在，只少了列出可安装包的两个（`registry/remote` 和 `catalog/registry`）；这些包现在在 `GET /api/catalog/marketplace/packages`。

## 一个包支持 2.2 和 3.0

1. 配置里保留旧的工具名称，每一项都用完整写法。
2. 代码比对名称时，两个都要认得。
3. 写 `framework: ">=2.2.0,<4.0.0"`。
4. 用两个版本各跑一次你的测试，各在自己的虚拟环境里，再用 3.0 跑 `kt validate`。2.2 没有这个命令，请在那里用 `await Agent.build(path, llm=ScriptedLLM(["ok"]), io="headless")` 把生物创建一次。

包需要只有 3.0 才有的东西时，发布一个写 `>=3.0.0,<4.0.0` 的新版本，并保留最后一个给 2.2 的版本标签。`kt install @your-package` 会选范围包含当前 KohakuTerrarium 的最新版本。
