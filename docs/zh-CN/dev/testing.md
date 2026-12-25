---
title: 测试
summary: 测试目录结构、ScriptedLLM 与 TestAgentBuilder 辅助工具，以及如何编写确定性的 Agent 测试。
tags:
  - dev
  - testing
---

# 测试

测试都在 `tests/` 下，分为 **三层**（`tests/unit/`、
`tests/integration/`、`tests/e2e/`）。详见下文的
[三层纪律](#三层纪律)。`src/kohakuterrarium/testing/`（以及
`tests/e2e/machines/_lab_harness.py`）中提供了一套可复用的 harness，
覆盖假 LLM、真实 lab 工作节点和 journey 脚手架。

## 三层纪律

这种分层由 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) 的测试约定强制
执行。完整规格请见 `tests/README.md`，这里是要点：

### `tests/e2e/`：从外面看，用户的一整个 session

通过 HTTP、WebSocket、`kt` 命令或真正的页面。用户看得到的新功能，
先加进这里或 integration 的 journey。

### `tests/integration/`：一个文件夹的一个工作流程

按真实用户调用它的方式，在一个函数里从头跑到尾。

### `tests/unit/`：只给 journey 不容易测到的地方

情况很多的逻辑、可能丢失的数据、安全性、传输格式、竞争条件。没有
覆盖率目标，也不要求每个源文件都有一个测试文件。写测试之前，先说出它能
抓到 KT 的哪一种错误；说不出来就不要写。

### 分层规则

- **行为断言，不是形状断言。** 每个变更测试都观察副作用，
  不只是返回值的形状。
- **真实协作者，不是 mock。** 唯一的接缝是 LLM：
  `tests/conftest.py` 对每个测试套用 `kohakuterrarium.testing.llm_seam`，
  所有取得供应商的途径（`LLM_FACTORY_TARGETS`）都给出 `ScriptedLLM`。
  能传 `llm=` 就传；测试供应商类本身的测试标上
  `@pytest.mark.real_llm_provider`。其他一切都是真的（会话存储、引擎、
  lab client）。
- **同一个故事的下一步，加进它的 journey。** 不同的故事就写成另一个
  测试，这样一处失败不会盖住其他的。
- **三层都在 CI 中运行**：unit 与 integration 在 Linux、Windows 与
  macOS（Python 3.12+），e2e 在两个 Linux 任务里。

## 审计循环（多步实现工作必做）

任何大于一个文件的改动，测试通过都还不是结束：把 journey 往下写、运行受影响的
测试、读完整份 diff 找错；找到一个错，就先让一个测试因它失败，再修。反复进行，
直到读不出错为止。步骤写在 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)。

## 运行测试

```bash
pytest                                    # 全量测试
pytest tests/unit                         # 只跑单元测试
pytest tests/integration                  # 只跑集成测试
pytest -k channel                         # 运行名字里带 "channel" 的测试
pytest tests/unit/core/test_channel.py
pytest -x                                 # 遇到第一个失败就停止
pytest --no-header -q                     # 输出更精简
```

`async def test_…` 不需要标记：`pyproject.toml` 设置了
`asyncio_mode = "auto"`。不要在测试里手写 `asyncio.run()`，
让插件自行管理 event loop。

## 依赖真实浏览器的测试

大多数浏览器测试不需要浏览器：会话由一个实现了真实 driver 协议的脚本化 driver
（`tests/helpers/browser/driver.py`）驱动。少数测试会通过 Playwright 运行真正的
Chromium，访问一个回环地址上的 fixture 站点（`tests/helpers/browser/site.py`，
页面放在 `tests/fixtures/browser/site/`）：

- `tests/integration/screen/test_browser.py`：`browser/` 的工作流。一个启用了 `browser`
  插件、配有脚本化 LLM 的真实 Agent 依次完成导航、快照、批量操作、回答对话框、在新
  标签页中操作、上传、下载、截图、执行脚本、触发网络策略、在动作中途被中断、运行时
  停用再启用、最后停止；测试检查 fixture 服务器的状态、磁盘上的文件，以及没有任何
  Chromium 进程残留。
- `tests/unit/browser/driver/test_driver.py`：真实会话背后的 Playwright driver。
  `browser/driver/playwright.py` 的覆盖率来自它。
- `tests/unit/browser/page/test_hidden.py`：在真实页面中运行的隐藏文字探测。

它们需要 Playwright 及其 Chromium：

```bash
uv pip install -e ".[dev,browser-use]"
playwright install chromium
```

缺少任何一个时它们会跳过；其他启动失败则判为失败。CI 的
`test-browser` job 会安装这两者，一旦跳过就算失败；其他 CI job 会跳过，
`browser/driver/playwright.py` 属于覆盖率例外。即使测试包重定向了 `HOME`，
这些测试也会到操作者真实的主目录里找 Playwright 的浏览器缓存；设置
`PLAYWRIGHT_BROWSERS_PATH` 可改用别的缓存，设置 `KT_CHROMIUM_PATH`（用于页面
探测 fixture）可指定某个浏览器可执行文件。

集成工作流、`test_driver.py` 以及 `test_hidden.py` 中的 Chromium 测试都带有 `@pytest.mark.xdist_group("browser")`，
并行运行时它们会被放到同一个 worker 上依次执行。

```bash
pytest tests/integration/screen/test_browser.py tests/unit/browser/driver/test_driver.py -n 0
```

## 测试 harness

`src/kohakuterrarium/testing/` 导出四个原语，可直接从包根
import：

```python
from kohakuterrarium.testing import (
    ScriptedLLM, ScriptEntry,
    OutputRecorder,
    EventRecorder, RecordedEvent,
    TestAgentBuilder,
)
```

### ScriptedLLM：可控的 LLM mock

位于 `testing/llm.py`。它实现了 `LLMProvider` 协议，但不会真
的调用 API。你给它一组响应，它就按顺序输出。

```python
# 最简单：直接给字符串
llm = ScriptedLLM(["Hello.", "I'll use a tool.", "Done."])

# 复杂一点：使用 ScriptEntry，支持按 match 选择，也能控制流式输出。
# 回复是文本，所以工具调用需要 tool_format: bracket 的 agent：
# [/name]@@arg=value\nbody[name/]
llm = ScriptedLLM([
    ScriptEntry("I'll search.", match="find"),   # 只有最后一条用户消息里包含 "find" 才会触发
    ScriptEntry("Sorry, can't.", match="help"),
    ScriptEntry("[/bash]@@command=echo hi\n[bash/]", chunk_size=5),
])
```

`ScriptEntry`（`testing/llm.py`）包含以下字段：

- `response: str`：完整文本，可以带框架格式的 tool call。
- `match: str | None`：设置后，只有最后一条用户消息中包含
  该子串时才会使用这条。
- `delay_per_chunk: float`：每个 chunk 之间等待多久。
- `breaks: bool`：说完这段回答后连接中断。
- `chunk_size: int`：每次 yield 多少个字符，默认 10。
- `calls`：模型调用的工具，`("name", {"argument": value})`；给使用原生工具调用的
  Agent。
- `usage: dict | None`：这次调用报告的 token 数。
- `find: str | None`：一个 pattern；它的 group 在最后一条用户消息里找到的内容，
  会取代回复里的 `{found}`。

运行结束后，常看的字段有：

- `llm.call_count`
- `llm.call_log`：每次调用时看到的 message 列表
- `llm.last_user_message`：最后一条用户消息

如果你只需要一个非流式响应，直接调用：
`await llm.chat_complete(messages)`，它会返回 `ChatResponse`。

### TestAgentBuilder：轻量搭一个 Agent

位于 `testing/agent.py`。它会直接组装一个 `Controller`、
`Executor`、`OutputRouter`，无需加载 YAML，也不用跑完整的
`Agent.start()`。用它单测 controller loop 和 tool dispatch 很
方便。

```python
from kohakuterrarium.testing import TestAgentBuilder

env = (
    TestAgentBuilder()
    .with_llm_script(["[/bash]@@command=echo hi\n[bash/]"])
    .with_builtin_tools(["bash", "read"])
    .with_system_prompt("You are a test agent.")
    .with_session("test_session")
    .build()
)

await env.inject("please echo")

env.output.assert_activity_count("tool_start", 1)
results = await env.executor.wait_all()
assert "hi" in next(iter(results.values())).get_text_output()
```

`env` 是一个 `TestAgentEnv`，其中包含 `llm`、`output`、
`controller`、`executor`、`registry`、`router`、`session`。
`env.inject(text)` 会调用模型一次：塞入一个 user-input event，
读取 scripted LLM 的流式输出，解析 tool/command event，由
executor 启动工具，其他内容交给 `OutputRouter`。工具的结果不会送回模型；
要跑完整一轮，用 `Agent.build(config, llm=ScriptedLLM([...]))`。如果你想直
接喂原始事件，可以用 `env.inject_event(TriggerEvent(...))`。

Builder 方法见 `testing/agent.py`：

- `with_llm_script(list)` / `with_llm(ScriptedLLM)`
- `with_output(OutputRecorder)`
- `with_system_prompt(str)`
- `with_session(key)`
- `with_builtin_tools(list[str])`：通过 `get_builtin_tool` 解析
- `with_tool(instance)`：注册自定义工具
- `with_named_output(name, output)`
- `with_ephemeral(bool)`

### OutputRecorder：捕获输出做断言

位于 `testing/output.py`。它是 `BaseOutputModule` 的子类，会
记录每次 write、stream chunk 和 activity 通知。

```python
recorder = OutputRecorder()
await recorder.write("final text")
await recorder.write_stream("chunk1")
await recorder.write_stream("chunk2")
recorder.on_activity("tool_start", "[bash] job_123")

assert recorder.all_text == "chunk1chunk2final text"
assert recorder.stream_text == "chunk1chunk2"
assert recorder.writes == ["final text"]
recorder.assert_text_contains("chunk1")
recorder.assert_activity_count("tool_start", 1)
```

它会分别记录这些状态：`writes`、`streams`、`activities`、
`processing_starts`、`processing_ends`。`reset()` 会在每轮之
间清掉 writes 和 streams（`OutputRouter` 会调用它）；
`clear_all()` 会把 activities 和生命周期计数一并清掉。

断言辅助方法有：`assert_no_text`、`assert_text_contains`、
`assert_activity_count`。

### EventRecorder：记录时序

位于 `testing/events.py`。它会带着单调递增的时间戳和 source
label 记录事件。

```python
er = EventRecorder()
er.record("tool_complete", "bash ok", source="tool")
er.record("channel_message", "hello", source="channel")

assert er.count == 2
er.assert_order("tool_complete", "channel_message")
er.assert_before("tool_complete", "channel_message")
```

适用于关注先后顺序而不是具体文本的场景。

## 约定

- **用 `ScriptedLLM`，不要去 mock provider 底层。** 不要
  monkey-patch `httpx` 或 OpenAI SDK。`ScriptedLLM` 就卡在
  `LLMProvider` 这一层，控制器也是在这里与 LLM 交互。
- **除非你就是在测持久化，否则不要带会话存储。**
  harness 默认会跳过 `SessionStore`。如果是 `kt run` 的 CLI
  集成测试，就传 `--no-session` 或等价参数。
- **记得清理。** Pytest fixture 最好一测一个 Agent，用完就
  拆。`TestAgentBuilder.build()` 会调用 `set_session`，会往
  模块级 registry 写入内容。如果 session key 泄漏了，就给
  `with_session(...)` 换个 key，或者在 `yield` fixture 中清
  掉。
- **不要走真实网络。** `tests/conftest.py` 会挡住这台电脑以外的所有地址。
  HTTP 请求请用 loopback 上的服务器，或客户端的 transport 来回答。

## 测试该放哪

`tests/unit/` 下的文件夹与 `src/kohakuterrarium/` 相同：

| 你改了 | 测试加在 |
|---|---|
| `core/agent/` | `tests/unit/core/agent/` |
| `core/controller/` | `tests/unit/core/controller/` |
| `core/jobs/` | `tests/unit/core/jobs/` |
| `core/environment.py` | `tests/unit/core/test_environment.py` |
| `modules/subagent/` | `tests/unit/modules/subagent/` |
| `session/store/` | `tests/unit/session/store/` |
| `terrarium/engine/` | `tests/unit/terrarium/engine/` |

每个核心文件夹在 `tests/integration/` 有一个工作流程文件，例如 `tests/integration/creature/test_core.py`、
`tests/integration/sessions/test_session.py` 和 `tests/integration/teams/test_terrarium.py`。同一个流程的下一步，加进原来的函数。

完整的用户 journey 放到 `tests/e2e/`，一个 journey 对应一
个胖函数。例子：

- `tests/e2e/machines/test_journey.py`：`{programmatic, HTTP+WS} ×
  多节点`，通过 `RealLabWorker` 用进程内的方式驱动两个真实
  lab 工作节点，跑遍整个网页界面：生成、聊天、跨节点
  connect、热插拔、关闭、列出已保存、恢复、cluster resume。
- `tests/e2e/python/test_studio.py`、`tests/e2e/python/test_terrarium.py`：直接驱
  动 Studio + Terrarium API 的程序化 journey。
- `tests/e2e/page/test_page.py`：在真实服务器上，用 Chromium 打开真正的页面。
- `tests/e2e/command/test_kt_command.py`：`kt` 命令，从市场一路到得到回答。
- `tests/e2e/machines/test_host_killed.py`：真正的主机与 worker 进程，途中主机被强制结束。
- `tests/e2e/server/test_creature.py`：单生物的网页界面 HTTP+WS 面。

## 测试多节点代码

多节点代码（Lab 适配器、`MultiNodeTerrariumService`、
会话同步、cluster fold）至少需要一个工作节点才有意义。
有三种 pattern：

### 单元：`_FakeNode` / `_RecordingNode`

在测试工作节点侧的适配器或 `IdentityCache` 时，使用一个实现
了 `LabSender` / `LabRegistrar` 的小型 fake。例：
`tests/unit/machines/test_worker_session_snapshot.py` 用 `_RecordingNode`
代替连到 host 的线路，直接驱动真实引擎的 attacher。

### 集成：`InProcTransport`

对于横跨真实 Lab 派发逻辑的工作流（握手 → APP request →
response），使用
`laboratory/_internal/transport/inproc.py` 中的
`InProcTransport`。它实现了与 WebSocket 传输相同的
`Transport` Protocol，但把一切都保留在同一个 event loop
里。规范的 setup helper 请见
`tests/unit/laboratory/wire/test_client_host.py::_start_host`。

### E2E：`RealLabWorker`

journey 层使用 `tests/e2e/machines/_lab_harness.RealLabWorker`。它就是
`kt lab-client` 的 worker，带着全部的适配器，通过真实的 WebSocket
传输连到真实的 `HostEngine`。
虽然是 "真实 lab"，它共享测试的 event loop，所以断点能正常
工作。

如果要做完整的类生产隔离（独立进程），`_lab_harness.py` 也
有一个子进程启动的变体，在多节点 journey 中用来验证
Win32 进程边界与信号处理。

约定：

- 用 `--home-dir` 指向某个 `tmp_path` 子目录来生成工作节
  点，让每个测试都有自己独立的凭据存储。
- 用 `_BugLog` 累积失败的 pattern（见
  `tests/e2e/machines/test_journey.py`）来跑那些应该在一次运行中报告
  多个失败、而不是在第一个红色断言就退出的 journey。
- 多节点测试与单节点测试放在一起。用描述性的测试函数名打标签（例如
  `test_full_creature_session_on_inprocess_workers`）。

## 快速测试和集成测试

- **快速单元测试** 使用 `TestAgentBuilder`，不要碰文件 I/O，
  不要走真实 LLM，最好在一秒内跑完。默认测试集应以这类测试
  为主。
- **集成测试** 会把两个或更多子系统一起跑起来，比如
  控制器的反馈循环配合真实 executor 和真实工具。可以
  访问文件系统，也可以使用真正的会话存储，但最好仍控
  制在几秒内。
- **测量**与访问真实服务的运行不属于测试集，它们是 `tests/manual/`
  里的脚本。

## Lint 和格式化

提交前运行一遍：

```bash
python -m black src/ tests/
python -m ruff check src/ tests/
python -m isort src/ tests/
```

Ruff 配置在 `pyproject.toml`。`[dev]` extra 会安装这三个工
具。import 排序与 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) 一致：先内
建，再第三方，再 `kohakuterrarium.*`；组内按字母序；先
`import` 后 `from`；点路径短的排前面。

## 测量启动时间

设置 `KT_STARTUP_TRACE=<文件>.jsonl` 之后，KT 的每个进程都会把启动过程中的各个时间点写进自己的文件
（`<文件>.<pid>.jsonl`），每行一条 JSON。没有设置时什么都不写；写入出错也不会影响启动。

```powershell
$env:KT_STARTUP_TRACE = "$PWD\startup.jsonl"
$env:KT_STARTUP_ORIGIN_NS = python -c "import time; print(time.time_ns())"
kt web
```

每行包含 `event`、`surface`、`pid`、`ppid`、同一次启动的所有进程共享的 `run_id`，以及
`startup_ms`，也就是从 `KT_STARTUP_ORIGIN_NS` 起算的时间。没有这个变量时，会从第一个进程加载
追踪模块时起算，不包含 Python 本身的启动时间。请看该界面的最后一个时间点，例如
`api_lifespan_ready` 或 `desktop_server_ready`，不要只看 `parser_ready`：移到解析参数之后的
import 仍然要花时间。只有在同一台机器、相同设置下的结果才能互相比较。

## 实现后检查清单

对照 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) 中的 §Post-impl tasks：

1. 不要在函数里 import（可选依赖，或者为了处理初始化顺序而
   故意做的 lazy loading 除外）。
2. Black、ruff、isort 都要保持干净。
3. 用到新行为的 journey 会测到它。
4. commit 按逻辑拆分。没有要求的话，不要推送草稿。
