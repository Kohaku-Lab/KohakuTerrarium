---
title: 从 2.2 到 3.0
summary: 为 KohakuTerrarium 2.2 写的扩展包、插件、工具、生物或 Python 程序，作者要改哪些地方。
tags:
  - guides
  - migration
  - packages
---

# 从 2.2 到 3.0

这一页写给为 2.2 开发过东西的作者。2.2.7 文档里出现过的导入写法现在都还能用；模块换了位置的，日志会提示一次新位置（见 [3.0 的模块位置](../reference/module-layout-3.0.md)）。`BaseTool` 和 `BasePlugin` 的方法也都还在。大多数扩展包只需要改 `kohaku.yaml` 里的一行。

如果你是从 2.2 之前的版本升级，先读 [2.2 的模块位置](../reference/module-layout-2.2.md)。

## 从这里开始

```bash
kt validate ./my-pack
```

这条命令不需要密钥，也不会请求模型。一个 2.2 的扩展包会输出类似这样的内容：

```text
kohaku.yaml:3: note: The author of field-kit has not tried 0.4.0 with KohakuTerrarium 3.0.0 (they name >=2.2.0,<3.0.0).
creatures/scout/config.yaml:8: note: `show_card` no longer exists and is left out
creatures/scout/config.yaml:12: note: Sub-agent 'helper' sets interactive, which has no effect: it runs as a normal sub-agent. Remove interactive and context_mode from its config.
field-kit [creatures: 1]: no faults
```

`note:` 开头的行（中文环境下显示为“提醒：”）不会挡住这个扩展包。没有它的行才是必须修的错误。修完再用 3.0 跑一遍你自己的测试。

## 扩展包

在 3.0 上试过之后，把 3.0 写进版本范围：

```yaml
# before
framework: ">=2.2.0,<3.0.0"
# after: one package for 2.2 and 3.0
framework: ">=2.2.0,<4.0.0"
```

`pyproject.toml` 里给 `kohakuterrarium` 设了上限的，也一样要改。

## 生物

| 配置里写的 | 3.0 的行为 | 你要做什么 |
|---|---|---|
| `ask_user` | 加载 `ask` | 不用改 |
| `search_memory` | 加载 `search_history` | 不用改 |
| `show_app`、`canvas_image` | 加载 `canvas` | 不用改 |
| `show_card` | 忽略 | 删掉；要让用户做选择，用 `ask` |
| 子代理 `response` | 忽略 | 删掉；生物自己回答 |
| 子代理的 `interactive`、`context_mode`、`output_to`、`output_module` | 不起作用 | 删掉；结果交给调用它的生物 |
| kt-biome 的 `cost_tracker`，设了 `budget_usd: 5` | 上限改由插件 `budget` 继续负责，生物会告诉你 | 在 `budget` 下写 `cost_budget: {soft: 4, hard: 5}`，移除 `cost_tracker` |
| `memory: {path: X}` | `memory_read` 和 `memory_write` 用的是 `X`；2.2 总是用配置旁边的 `memory` | 把 `memory` 里的文件移到 `X`，或者去掉 `path` |

```yaml
# before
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
# after, for 2.2 and 3.0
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

保留旧的工具名，同一份配置在两个版本上都能用。简写 `- read` 要 3.0 才支持：2.2.7 至少要写 `{ name: read }`。

生物不再对频道里的每条消息都开一轮。有 `@name` 或回复是发给它的、频道里只有它一个在收听、或者用户往它最近发过言的频道里写消息时，它立刻读；其他消息稍后攒在一起读。如果你的团队依赖“每条消息都让所有生物开一轮”，在频道上加一行就能恢复：

```yaml
channels:
  review: { description: Changes to look at, attention: everyone }
```

2.2 会忽略这一行。见[频道消息什么时候读](../reference/configuration.md#频道消息什么时候读)。

## 插件或工具

改了名的工具，在生物里叫新名字，即使配置里写的是旧名字。按名字判断的代码要两个都认：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
if kwargs.get("tool_name") == "search_memory":
    return {**args, "k": 5}
# after
if kwargs.get("tool_name") in ("search_memory", "search_history"):
    return {**args, "k": 5}
```

有几个辅助函数删掉了，2.2 的指南和参考页里都没有提过它们：

| 删掉的 | 改用 |
|---|---|
| `utils.async_utils`：`run_with_timeout`、`to_thread`、`gather_with_concurrency`、`first_result`、`retry_async`、`collect_async_iterator`、`AsyncQueue` | `asyncio.wait_for`、`asyncio.to_thread`、`asyncio.Semaphore` 和 `asyncio.wait`，或者自己写几行 |
| `utils.logging`：`suppress_logging`、`restore_logging`、`disable_colors` | 标准库的 `logging` 模块 |
| `modules.subagent`：`InteractiveSubAgent`、`InteractiveOutput`、`ContextUpdate` | 没有替代品：子代理把结果回给调用它的生物 |
| `llm.codex.auth.oauth_login` | `llm.codex.sign_in.flow.oauth_login`，参数都要写名字；测试里要替换旧的那个时，给 `monkeypatch.setattr` 传 `raising=False` |
| `core.conversation.sanitize` | 没有替代品：请求里的每个工具调用本来就都有回答 |
| controller 的 `push_event` 和 `push_event_sync` | 插件里用 `context.inject_event(event)`，2.2 和 3.0 都能用；其他地方用 `agent.post_event(event)` |

工具、插件、触发器或子代理的代码如果导入了已经删掉的东西，它会被跳过，生物照常启动。提示消息会说明代码用到了什么，3.0 里有新名字的也会给出。`kt validate` 把这种情况报为错误。

消息进了对话之后就不再改变。直接给它的 `content` 或其他字段赋值会报错，错误信息里写着正确的写法。`change` 返回新的消息：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
message.content = "shorter"
controller.push_event_sync(event)
# after
conversation.change(message, content="shorter")
agent.post_event(event)  # 插件里用 context.inject_event(event)
```

hook 拿到的消息和 2.2 一样，是自己的一份字典，不用改。

有三处不报错，但行为变了：

- 没写 `execution_mode` 的工具类会直接执行，回合会等它的结果；在 2.2 是在后台执行。要跑好几分钟的工具，请写 `execution_mode = ExecutionMode.BACKGROUND`。用 `@kohakuterrarium.tool` 写的函数，在 2.2 就是直接执行。
- 插件调用 `context.inject_event(event)` 会叫醒空闲的生物，让它开始一轮。在 2.2，事件要等到下一轮才会被读到。
- 你的代码写进 `context.session.scratchpad` 的内容，按名字仍然查得到，但模型的记忆列表里看不到它了。要在工具的返回结果里把名字告诉模型。

`pre_llm_call` hook 在靠前的位置插入会变化的文字（比如在系统提示词后面放当前时间），和 2.2 一样可行，但供应商每次都得把整个上下文重新读一遍。改成追加在最后一条消息。

如果你的测试假定内置的 `explore` 或 `critic` 满足 `max_turns == 14`，测试会失败：它们现在没有固定轮数。

## 扩展包里的页面（`ui.api`）

在 3.0 上，除非设置另有指定，生物跑在单独的进程里。router 用到 `current_engine`，或者它的模块导入了 `LocalTerrariumService`，就也在那个进程里运行，所以 2.2 里访问引擎的两种写法都还有效。建议用短的那种：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
@router.get("/bots")
async def bots(service=Depends(current_service)):
    if not isinstance(service, LocalTerrariumService):
        raise HTTPException(409, "Local creature required.")
    return [c.name for c in service.engine.list_creatures()]
```

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# after, for 2.2 and 3.0
@router.get("/bots")
async def bots(engine=Depends(current_engine)):
    return [c.name for c in engine.list_creatures()]
```

`ui.handler` 仍然在服务器进程里。这样一来，这种 router 和 handler 不再共享内存：一边存进变量的东西，另一边看不到。如果它们要互相配合，把操作生物的部分挪到 [`ui.node`](ui-extensions.md#在生物身边运行的代码uinode)，这个只有 3.0 支持。

## Python 程序

2.2.7 有十二个不需要 Discord 机器人的示例程序，用到的调用在 3.0 上全都还在，其中一个要按下面第一处改一下：

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
alice = await engine.add_creature("@kt-biome/creatures/general")
bob = await engine.add_creature("@kt-biome/creatures/general")
await engine.connect(alice, bob, channel="a_to_b")   # GraphNameConflictError
# after, for 2.2 and 3.0
alice = await engine.add_creature("@kt-biome/creatures/general", name="alice", io="headless")
bob = await engine.add_creature("@kt-biome/creatures/general", name="bob", io="headless")
await engine.connect(alice, bob, channel="a_to_b")
```

- 同一个团队里的两只生物名字不能相同，2.2 上也是如此。
- 设了 `io="headless"` 的生物不读终端。不设的话，2.2.7 上的程序代码跑完了也可能不退出。
- 用 `Terrarium.resume` 继续从别的电脑拷来的记录文件时，[只在文件里提到的](sessions.md#从别处来的记录)工具、程序和地址不会用上。传 `use_all_parts=True`（只有 3.0 有）才会用。

通过 HTTP 访问服务器的程序，2.2 的 REST 路由都还在，只有两个列出可安装包的接口例外（`registry/remote` 和 `catalog/registry`）。它们现在是 `GET /api/catalog/marketplace/packages`。

## 用 pip 更新之后

KT 3.0 用的是 `pymupdf` 1.x。2.2 没有给 `pymupdf` 设版本上限，而 `pymupdf` 2.x 会多带大约 60 MB 的库，KT 用不到。更新时 `pymupdf` 会退回 1.x，那些库则留在原地，所以 pip 会说：

```text
pymupdf4llm 2.3 requires pymupdf==2.3, but you have pymupdf 1.28.2 which is incompatible.
```

这对 KT 没有影响：读 PDF、画 SVG、浏览器里的 PDF 页面，都和全新安装一样。`kt doctor` 会列出留下了什么，并给出移除它们的命令。

| 安装方式 | 留下什么 |
|---|---|
| `pip`、`uv pip`、`pipx` | 大约 60 MB，运行 `kt doctor` 给出的命令就会清掉 |
| `uv tool` | 没有 |
| 桌面应用、一行命令安装 | 没有，每个版本都有自己的文件夹 |

如果同一个环境里有你自己的程序在用 `pymupdf4llm`，请安装与 `pymupdf` 1.x 配套的版本：`pip install "pymupdf4llm<2"`。需要 `pymupdf` 2.x 的程序，请放在另外的环境里。

## 给别的电脑连的服务器

在 2.2，`kt host`、`kt-aio` 和 `python -m kohakuterrarium.api.main` 会把网页开在这台电脑的所有网络上，不管你有没有要求。在 3.0，你自己开放之前，网页只有这台电脑能打开。worker 照旧连得上。

| 怎么启动的 | 更新之后 | 要改的话 |
|---|---|---|
| `kohakuterrarium-all.service` | 只有这台电脑能打开网页 | 开放：把 `KT_HTTP_HOST=0.0.0.0` 写进 `/etc/kohakuterrarium/all.env`，再重启服务 |
| 你自己的 unit 或脚本，用 `kt host` 或 `api.main` 而没有 `--host` | 只有这台电脑能打开网页 | 开放：加上 `--host 0.0.0.0` |
| `kohakuterrarium-host.service` | 和以前一样开放，因为 unit 文件里写了地址 | 关闭：再运行一次 `sudo kt service install --host`，然后重启服务 |
| 用 `-p 8001:8001` 的容器 | 和以前一样开放 | 关闭：`-p 127.0.0.1:8001:8001` |

`sudo kt service status --all`（或 `--host`）会说谁能打开网页。再运行一次 `kt service install --host` 时，Token 和文件夹都保持原样，worker 照样连得上；加上 `--http-host 0.0.0.0`，网页就继续开放。

没有登录时，能连到网页的人都能在这台电脑上执行命令。开放之前，先设置[登录](authentication.md)。

## 一个扩展包同时支持 2.2 和 3.0

1. 配置里保留旧的工具名，每个条目用完整写法。
2. 代码里两个名字都要判断。
3. 写上 `framework: ">=2.2.0,<4.0.0"`。
4. 两个版本各在自己的虚拟环境里跑一遍测试，再在 3.0 上跑 `kt validate`。2.2 没有检查扩展包的命令：`kt doctor <文件夹>` 可以用你设好的模型构建一只生物；没有模型的话，用 `await Agent.build(path, llm=ScriptedLLM(["ok"]), io="headless")` 把生物构建一次。

当扩展包需要只有 3.0 才有的功能时，发一个写着 `>=3.0.0,<4.0.0` 的新版本，给 2.2 的最后一个版本打好标签留着。`kt install @your-package` 会装版本范围包含当前 KohakuTerrarium 的最新版。
