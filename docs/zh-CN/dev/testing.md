---
title: 测试
summary: 测试目录怎么分，ScriptedLLM 和 TestAgentBuilder 这些辅助工具，以及怎么写结果确定的 Agent 测试。
tags:
  - dev
  - testing
---

# 测试

测试都在 `tests/` 下，分成**三层**（`tests/unit/`、`tests/integration/`、`tests/e2e/`），见下面的[三层测试规则](#三层测试规则)。`src/kohakuterrarium/testing/`（还有 `tests/e2e/machines/_lab_harness.py`）里有一套可复用的 harness：假 LLM、真的 lab worker，以及写 journey 要用的脚手架。

<a id="三层纪律"></a>

## 三层测试规则

分层规则来自 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) 里的测试约定。完整说明看 `tests/README.md`，这里是要点：

<a id="testse2e从外面看用户的一整个-session"></a>

### `tests/e2e/`：从外面看用户的一整个对话

走 HTTP、WebSocket、`kt` 命令或真实页面。用户看得到的新功能，先加进这里或 integration 的某个 journey（从头到尾走一遍的用户流程）。

<a id="testsintegration一个文件夹的一个工作流程"></a>

### `tests/integration/`：一个文件夹的一条工作流程

按它真正的调用方怎么用它来驱动，在一个函数里从头跑到尾。

<a id="testsunit只给-journey-不容易测到的地方"></a>

### `tests/unit/`：只测 journey 够不着的地方

分支情况很多的逻辑、可能丢失的数据、安全、线上传输格式、竞态。没有覆盖率指标，也不要求一个源文件对应一个测试文件。写测试之前，先说清它能抓到 KT 的哪个故障；说不出来就别写。

<a id="分层规则"></a>

### 各层通用规则

- **断言行为，不断言形状。** 每个会改变状态的测试都要观察副作用，而不只看返回值长什么样。
- **用真的协作对象，不用 mock。** 唯一换成替身的地方是 LLM：`tests/conftest.py` 对每个测试应用 `kohakuterrarium.testing.llm_seam`，于是所有拿供应商的途径（`LLM_FACTORY_TARGETS`）给出的都是 `ScriptedLLM`。能传 `llm=` 就传；测供应商类本身的测试，标上 `@pytest.mark.real_llm_provider`。其他一切都是真的（记录存储、引擎、lab client）。
- **同一个故事的下一步，写进它的 journey。** 另一个故事就单独写一个测试，这样一处失败不会把其他的盖住。
- **三层都在 CI 里跑**：unit 和 integration 跑在 Linux、Windows、macOS 上（Python 3.12+），e2e 跑在两个 Linux job 里。

<a id="审计循环多步实现工作必做"></a>

## 审查循环（多步实现必做）

改动超过一个文件时，测试通过不算完：把 journey 补上，跑受影响的测试，通读整个 diff 找错；找到一个，先写出能因它失败的测试，再去修。一直循环到读不出问题为止。具体步骤见 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)。

## 运行测试

```bash
pytest                                    # full suite
pytest tests/unit                         # unit only
pytest tests/integration                  # integration only
pytest -k channel                         # anything with "channel" in name
pytest tests/unit/core/test_channel.py
pytest -x                                 # stop at first failure
pytest --no-header -q                     # quieter output
```

`async def test_…` 不用加标记：`pyproject.toml` 设了 `asyncio_mode = "auto"`。测试里不要自己调 `asyncio.run()`，event loop 归插件管。

<a id="依赖真实浏览器的测试"></a>

## 用到浏览器的测试

大部分浏览器测试不需要真浏览器：对话由一个脚本化的 driver（`tests/helpers/browser/driver.py`）驱动，它实现了真 driver 的协议。少数测试通过 Playwright 跑真的 Chromium，访问回环地址上的 fixture 站点（`tests/helpers/browser/site.py`，页面在 `tests/fixtures/browser/site/`）：

- `tests/integration/screen/test_browser.py`：`browser/` 的工作流程。一个装了 `browser` 插件、接脚本化 LLM 的真实 Agent 依次导航、做快照、批量操作、回应弹窗、在新标签页里操作、上传、下载、截图、执行脚本、撞上网络策略、操作到一半被打断、运行中停用再启用，最后停止。测试检查 fixture 服务器的状态和磁盘上的文件，并确认没有任何 Chromium 进程残留。
- `tests/unit/browser/driver/test_driver.py`：真实对话背后的 Playwright driver。`browser/driver/playwright.py` 的覆盖率靠它。
- `tests/unit/browser/page/test_hidden.py`：真实页面里的隐藏文字探测。

它们需要 Playwright 和它的 Chromium：

```bash
uv pip install -e ".[dev,browser-use]"
playwright install chromium
```

缺任何一个，这些测试就跳过；别的启动错误算失败。CI 的 `test-browser` job 两个都装，有跳过就算失败；其他 CI job 会跳过它们，`browser/driver/playwright.py` 因此不计入覆盖率。测试套件会把 `HOME` 换掉，但这些测试仍会到运行者真正的主目录里找 Playwright 的浏览器缓存；要用别处的缓存，设 `PLAYWRIGHT_BROWSERS_PATH`；要指定某个可执行文件（给页面探测的 fixture 用），设 `KT_CHROMIUM_PATH`。

集成工作流程、`test_driver.py` 和 `test_hidden.py` 里的 Chromium 测试都带 `@pytest.mark.xdist_group("browser")`，所以并行跑时它们会分到同一个 worker 上，一个接一个执行。

```bash
pytest tests/integration/screen/test_browser.py tests/unit/browser/driver/test_driver.py -n 0
```

## 测试 harness

`src/kohakuterrarium/testing/` 导出四个基本组件，从包根导入：

```python
from kohakuterrarium.testing import (
    ScriptedLLM, ScriptEntry,
    OutputRecorder,
    EventRecorder, RecordedEvent,
    TestAgentBuilder,
)
```

<a id="scriptedllm可控的-llm-mock"></a>

### ScriptedLLM：结果确定的 LLM mock

在 `testing/llm.py`。实现了 `LLMProvider` 协议，但不调任何真实 API。给它一组回复，它按顺序一条条给出。

```python
# Simplest: just strings
llm = ScriptedLLM(["Hello.", "I'll use a tool.", "Done."])

# Advanced: ScriptEntry with match-based selection and streaming control.
# A reply is text, so a tool call needs an agent with tool_format: bracket:
# [/name]@@arg=value\nbody[name/]
llm = ScriptedLLM([
    ScriptEntry("I'll search.", match="find"),   # only fires if last user msg contains "find"
    ScriptEntry("Sorry, can't.", match="help"),
    ScriptEntry("[/bash]@@command=echo hi\n[bash/]", chunk_size=5),
])
```

`ScriptEntry`（`testing/llm.py`）的字段：

- `response: str`：完整文本，可以带框架格式的工具调用。
- `match: str | None`：设了的话，只有最后一条用户消息包含这个子串时才用这一条，否则跳过。
- `delay_per_chunk: float`：两个 chunk 之间隔几秒。
- `breaks: bool`：回复给完后连接断掉。
- `chunk_size: int`：每次 yield 多少个字符（默认 10）。
- `calls`：模型调用的工具，`("name", {"argument": value})`；给用原生工具调用的 Agent。
- `usage: dict | None`：这次调用报告的 Token 数。
- `find: str | None`：一个 pattern；它的 group 在最后一条用户消息里匹配到的内容，替换掉回复里的 `{found}`。

跑完之后可以检查：

- `llm.call_count`
- `llm.call_log`：每次调用看到的消息列表
- `llm.last_user_message`：直接取最后一条用户消息

如果只要一个非流式回复，调 `await llm.chat_complete(messages)`（返回 `ChatResponse`）。

<a id="testagentbuilder轻量搭一个-agent"></a>

### TestAgentBuilder：轻量组装一个 Agent

在 `testing/agent.py`。它组装出 `Controller` + `Executor` + `OutputRouter` 三件套，不加载 YAML 配置，也不跑完整的 `Agent.start()` bootstrap。适合把控制器循环和工具派发单独拿出来测。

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

`env` 是一个 `TestAgentEnv`，带 `llm`、`output`、`controller`、`executor`、`registry`、`router`、`session`。`env.inject(text)` 只调用一次模型：推入一个用户输入事件，从脚本化 LLM 读流，解析工具和命令事件，通过执行器启动工具，其余内容交给 `OutputRouter`。工具结果不会再送回模型；要跑完整的一轮，用 `Agent.build(config, llm=ScriptedLLM([...]))`。想直接送原始事件，用 `env.inject_event(TriggerEvent(...))`。

Builder 方法（见 `testing/agent.py`）：

- `with_llm_script(list)` / `with_llm(ScriptedLLM)`
- `with_output(OutputRecorder)`
- `with_system_prompt(str)`
- `with_session(key)`
- `with_builtin_tools(list[str])`：通过 `get_builtin_tool` 解析
- `with_tool(instance)`：注册自定义工具
- `with_named_output(name, output)`
- `with_ephemeral(bool)`

<a id="outputrecorder捕获输出做断言"></a>

### OutputRecorder：记下输出用来断言

在 `testing/output.py`。`BaseOutputModule` 的子类，记下每一次 write、流式 chunk 和 activity 通知。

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

分开记录的状态：`writes`、`streams`、`activities`、`processing_starts`、`processing_ends`。`reset()` 在两轮之间清掉 writes 和 streams（`OutputRouter` 会调它）；`clear_all()` 连 activities 和生命周期计数一起清。

断言辅助方法：`assert_no_text`、`assert_text_contains`、`assert_activity_count`。

<a id="eventrecorder记录时序"></a>

### EventRecorder：时机和顺序

在 `testing/events.py`。记录事件，带单调递增的时间戳和一个 source 标签。

```python
er = EventRecorder()
er.record("tool_complete", "bash ok", source="tool")
er.record("channel_message", "hello", source="channel")

assert er.count == 2
er.assert_order("tool_complete", "channel_message")
er.assert_before("tool_complete", "channel_message")
```

当你关心的是某件事**什么时候**发生，而不是文字内容时，用它。

## 约定

- **用 `ScriptedLLM`，不要在供应商那一层打 mock。** 别 monkey-patch `httpx` 或 OpenAI SDK。脚本化 LLM 正好卡在 `LLMProvider` 协议的边界上，控制器就是在这里和它打交道。
- **除非测的就是持久化，否则测试里不带记录存储。** harness 默认跳过 `SessionStore`。调用 `kt run` 的 CLI 集成测试，传 `--no-session`（或等价写法）。
- **用完清理。** pytest fixture 每个测试建一个 Agent，用完拆掉。`TestAgentBuilder.build()` 会调 `set_session`，它写的是模块级 registry；如果测试之间串了 session key，就用不同的 `with_session(...)` key，或在 `yield` 式 fixture 里清掉。
- **不走真实网络。** `tests/conftest.py` 挡掉这台电脑以外的所有地址。要应答 HTTP 请求，用回环地址上的服务器，或客户端自带的 transport。

<a id="测试该放哪"></a>

## 测试写在哪里

`tests/unit/` 下的文件夹和 `src/kohakuterrarium/` 的一一对应：

| 你改了 | 测试加到 |
|---|---|
| `core/agent/` | `tests/unit/core/agent/` |
| `core/controller/` | `tests/unit/core/controller/` |
| `core/jobs/` | `tests/unit/core/jobs/` |
| `core/environment.py` | `tests/unit/core/test_environment.py` |
| `modules/subagent/` | `tests/unit/modules/subagent/` |
| `session/store/` | `tests/unit/session/store/` |
| `terrarium/engine/` | `tests/unit/terrarium/engine/` |

每个核心文件夹在 `tests/integration/` 下都有一个工作流程文件，例如 `tests/integration/creature/test_core.py`、`tests/integration/sessions/test_session.py` 和 `tests/integration/teams/test_terrarium.py`。流程多出一步，就加进现有的那个函数。

完整的用户 journey 放在 `tests/e2e/`：一个 journey 一个大函数。例如：

- `tests/e2e/machines/test_journey.py`：`{programmatic, HTTP+WS} × multi-node`，驱动两个真的 lab worker（用 `RealLabWorker` 跑在同一进程里）走遍网页界面的全部接口：创建生物、聊天、跨节点连接、热插拔、关闭、列出已保存的记录、继续、集群继续。
- `tests/e2e/python/test_studio.py`、`tests/e2e/python/test_terrarium.py`：直接调用 Studio 和生态瓶 API 的程序化 journey。
- `tests/e2e/page/test_page.py`：真实服务器上、Chromium 里的真实页面。
- `tests/e2e/page/looks/test_figure_room.py`：对话末尾的排版，在 Chromium 和 WebKit 里各跑一次（`playwright install webkit`）。
- `tests/e2e/command/test_kt_command.py`：`kt` 命令，从市场一直到拿到回答。
- `tests/e2e/machines/test_host_killed.py`：真的主机和 worker 进程，中途杀掉主机。
- `tests/e2e/server/test_creature.py`：网页界面针对单只生物的 HTTP+WS 接口。

<a id="测试多节点代码"></a>

## 测多节点代码

多节点代码（Lab 适配器、`MultiNodeTerrariumService`、session 同步、cluster fold）至少要有一个 worker 才测得出东西。三种做法：

<a id="单元_fakenode--_recordingnode"></a>

### 单元测试：`_FakeNode` / `_RecordingNode`

测 worker 侧的适配器或 `IdentityCache` 时，用一个实现了 `LabSender` / `LabRegistrar` 的小假对象。例子：`tests/unit/machines/test_worker_session_snapshot.py` 用 `_RecordingNode` 顶替通向主机的线路，去驱动真实引擎的 attacher。

<a id="集成inproctransport"></a>

### 集成测试：`InProcTransport`

要跑过 Lab 真正的派发逻辑（握手 → APP 请求 → 响应）时，用 `laboratory/_internal/transport/inproc.py` 里的 `InProcTransport`。它实现了和 WebSocket transport 相同的 `Transport` Protocol，但一切都在一个 event loop 里。标准的搭建辅助函数看 `tests/unit/laboratory/wire/test_client_host.py::_start_host`。

### E2E：`RealLabWorker`

journey 层用 `tests/e2e/machines/_lab_harness.RealLabWorker`。它就是 `kt lab-client` 的那个 worker，适配器齐全，通过真的 WebSocket transport 连真的 `HostEngine`。虽说是“real lab”，它和测试共用一个 event loop，所以断点照样能停。

要像生产环境那样完全隔离（独立进程），`_lab_harness.py` 里还有一个用子进程启动的版本，多节点 journey 用它验证 Win32 的进程边界和信号处理。

约定：

- 启动 worker 时，把 `--home-dir` 指向 `tmp_path` 下的子目录，让每个测试有自己的凭据存储。
- 希望一次运行就报出多个失败、而不是第一个断言变红就退出的 journey，用 `_BugLog` 累积失败的写法（见 `tests/e2e/machines/test_journey.py`）。
- 多节点测试和单节点测试放在一起，不另开目录。靠描述清楚的测试函数名来区分（例如 `test_full_creature_session_on_inprocess_workers`）。

## 快速测试和集成测试

- **快速单元测试**应该用 `TestAgentBuilder`（不做文件 I/O，不接真 LLM），远远不到一秒就跑完。测试套件大部分应该是这种。
- **集成测试**把两个以上子系统放在一起跑，比如控制器的反馈循环配真执行器和真工具。可以读写文件系统、用真的记录存储，但仍应在个位数秒内结束。
- **性能测量**和访问真实服务的运行不进测试套件，它们是 `tests/manual/` 里的脚本。

## Lint 和格式化

提交前运行：

```bash
python -m black src/ tests/
python -m ruff check src/ tests/
python -m isort src/ tests/
```

Ruff 配置在 `pyproject.toml`。`[dev]` extra 会装好这三个工具。import 顺序按 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md)：内置、第三方、`kohakuterrarium.*`，组内按字母序，`import` 排在 `from` 前面，点号路径短的排前面。

## 测量启动时间

设置 `KT_STARTUP_TRACE=<file>.jsonl` 后，KT 的每个进程都会把启动过程中的关键时间点写进自己的文件（`<file>.<pid>.jsonl`），每行一条 JSON。不设就什么都不写，写的时候出错也绝不会让启动中断。

```powershell
$env:KT_STARTUP_TRACE = "$PWD\startup.jsonl"
$env:KT_STARTUP_ORIGIN_NS = python -c "import time; print(time.time_ns())"
kt web
```

每一行有 `event`、`surface`、`pid`、`ppid`、同一次启动的所有进程共用的 `run_id`，以及 `startup_ms`，即距 `KT_STARTUP_ORIGIN_NS` 过了多久。没设这个变量时，从第一个进程加载 trace 模块那一刻起算，Python 自身的启动时间就不包含在内。看某个 surface 时看它最后一个时间点，比如 `api_lifespan_ready` 或 `desktop_server_ready`，不要看 `parser_ready`：挪到参数解析之后的 import 照样花时间。只有同一台机器、相同设置下的结果才能互相比较。

## 实现后检查清单

对照 [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) 的 §Post-impl tasks：

1. 函数里不写 import（可选依赖，或为了解决初始化顺序而故意的延迟加载除外）。
2. Black、ruff、isort 全部通过。
3. 用到新行为的那个 journey 能体现它。
4. 提交按逻辑拆分。没人要求就不要推送草稿。
