---
title: Testing
summary: Test layout, the ScriptedLLM and TestAgentBuilder helpers, and how to write deterministic agent tests.
tags:
  - dev
  - testing
---

# Testing

The test suite lives under `tests/` and splits into **three tiers**
(`tests/unit/`, `tests/integration/`, `tests/e2e/`); see
[Three-tier discipline](#three-tier-discipline) below. A reusable
harness under `src/kohakuterrarium/testing/` (and `tests/e2e/machines/_lab_harness.py`)
covers fake LLMs, real lab workers, and journey scaffolding.

## Three-tier discipline

The tiering is enforced by the [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) test
convention. Read `tests/README.md` for the full spec; the summary:

### `tests/e2e/`: a user's whole session, from the outside

Over HTTP, WebSocket, the `kt` command or a real page. A new feature a
user can see is added to a journey here or in integration first.

### `tests/integration/`: one workflow of one folder

Driven the way its real consumer drives it, from start to end in one
function.

### `tests/unit/`: only where a journey cannot reach well

Logic with many cases, data that could be lost, security, wire formats,
races. There is no coverage target and no rule of one test file per
source file. Before writing a test, name the fault in KT it would catch;
if you cannot, do not write it.

### Tier rules

- **Behavior asserts, not shape asserts.** Every mutation test
  observes the side effect, not just the return shape.
- **Real collaborators, not mocks.** The only seam is the LLM:
  `tests/conftest.py` applies `kohakuterrarium.testing.llm_seam` to every
  test, so that every way to a provider (`LLM_FACTORY_TARGETS`) gives a
  `ScriptedLLM`. Pass `llm=` where you can; a test of the provider classes
  themselves is marked `@pytest.mark.real_llm_provider`. Everything else is
  real (session store, engine, lab clients).
- **A further step of the same story goes into its journey.** A
  different story is a test of its own, so that one failure does not
  hide the rest.
- **All three tiers run in CI**: unit and integration on Linux, Windows
  and macOS (Python 3.12+), e2e in two Linux jobs.

## Audit loop (required for multi-step impl work)

For any task larger than a one-file change, passing tests are not the end:
extend the journey, run the affected tests, read the whole diff for faults, and
when one turns up make a test fail on it before you repair it. Go round until
the reading finds nothing. [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) has the steps.

## Running tests

```bash
pytest                                    # full suite
pytest tests/unit                         # unit only
pytest tests/integration                  # integration only
pytest -k channel                         # anything with "channel" in name
pytest tests/unit/core/test_channel.py
pytest -x                                 # stop at first failure
pytest --no-header -q                     # quieter output
```

An `async def test_…` needs no mark: `pyproject.toml` sets
`asyncio_mode = "auto"`. Avoid `asyncio.run()` inside a test; the plugin owns
the loop.

## Browser-backed tests

Most browser tests run without a browser: the session is driven by a scripted
driver (`tests/helpers/browser/driver.py`) that implements the real driver
protocol. A few run real Chromium through Playwright against a loopback
fixture site (`tests/helpers/browser/site.py`, pages in
`tests/fixtures/browser/site/`):

- `tests/integration/screen/test_browser.py`: the `browser/` workflow. A real agent
  with the `browser` plugin and a scripted LLM navigates, snapshots, acts in
  batches, answers a dialog, works in a new tab, uploads, downloads, takes a
  screenshot, evaluates script, hits the network policy, is interrupted
  mid-action, is disabled and re-enabled at runtime, and stops; the test
  checks the fixture server's state, the files on disk and that no Chromium
  process survives.
- `tests/unit/browser/driver/test_driver.py`: the Playwright driver behind a real
  session. `browser/driver/playwright.py` gets its coverage from it.
- `tests/unit/browser/page/test_hidden.py`: the hidden-text probe in a real page.

They need Playwright and its Chromium:

```bash
uv pip install -e ".[dev,browser-use]"
playwright install chromium
```

Without either they skip; any other launch failure fails. The CI job
`test-browser` installs both and fails on a skip; the other CI jobs skip
them, and `browser/driver/playwright.py` is a coverage carve-out. The tests find Playwright's browser cache in the operator's real
home even though the suite redirects `HOME`; set `PLAYWRIGHT_BROWSERS_PATH`
to use another cache, or `KT_CHROMIUM_PATH` (for the page-probe fixture) to
use a specific binary.

The integration workflow, `test_driver.py` and the Chromium tests in
`test_hidden.py` carry
`@pytest.mark.xdist_group("browser")`, so a parallel run puts them on one
worker, one after the other.

```bash
pytest tests/integration/screen/test_browser.py tests/unit/browser/driver/test_driver.py -n 0
```

## The testing harness

`src/kohakuterrarium/testing/` exports four primitives. Import from
the package root:

```python
from kohakuterrarium.testing import (
    ScriptedLLM, ScriptEntry,
    OutputRecorder,
    EventRecorder, RecordedEvent,
    TestAgentBuilder,
)
```

### ScriptedLLM: deterministic LLM mock

`testing/llm.py`. Implements the `LLMProvider` protocol without a real
API. Feed it a list of responses and it hands them out in order.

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

`ScriptEntry` (`testing/llm.py`) fields:

- `response: str`: full text, may include framework-format tool calls.
- `match: str | None`: if set, only this entry if the last user
  message contains the substring; otherwise skipped.
- `delay_per_chunk: float`: seconds between chunk yields.
- `breaks: bool`: the connection breaks after the response.
- `chunk_size: int`: characters per yield (default 10).
- `calls`: the tools the model calls, `("name", {"argument": value})`; for an
  agent with native tool calls.
- `usage: dict | None`: the token counts the call reports.
- `find: str | None`: a pattern; what its group finds in the last user message
  takes the place of `{found}` in the response.

After a run, inspect:

- `llm.call_count`
- `llm.call_log`: list of message lists seen per call
- `llm.last_user_message`: convenience extractor

If you need a single non-streaming response, call
`await llm.chat_complete(messages)` (returns a `ChatResponse`).

### TestAgentBuilder: lightweight agent wiring

`testing/agent.py`. Builds a `Controller` + `Executor` + `OutputRouter`
trio without loading a YAML config or running the full `Agent.start()`
bootstrap. Useful for unit-testing the controller loop and tool
dispatch in isolation.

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

`env` is a `TestAgentEnv` exposing `llm`, `output`, `controller`,
`executor`, `registry`, `router`, `session`. `env.inject(text)` runs
one call of the model: push a user-input event, stream from the scripted
LLM, parse tool/command events, start tools through the executor, route
everything else to the `OutputRouter`. The results of the tools do not go
back to the model; for a whole turn use `Agent.build(config, llm=ScriptedLLM([...]))`.
For raw events use
`env.inject_event(TriggerEvent(...))`.

Builder methods (see `testing/agent.py`):

- `with_llm_script(list)` / `with_llm(ScriptedLLM)`
- `with_output(OutputRecorder)`
- `with_system_prompt(str)`
- `with_session(key)`
- `with_builtin_tools(list[str])`: resolves via `get_builtin_tool`
- `with_tool(instance)`: register a custom tool
- `with_named_output(name, output)`
- `with_ephemeral(bool)`

### OutputRecorder: capture for assertions

`testing/output.py`. A `BaseOutputModule` subclass that records every
write, stream chunk, and activity notification.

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

State captured separately: `writes`, `streams`, `activities`,
`processing_starts`, `processing_ends`. `reset()` clears writes and
streams between turns (the `OutputRouter` calls this); `clear_all()`
also clears activities and lifecycle counts.

Assertion helpers: `assert_no_text`, `assert_text_contains`,
`assert_activity_count`.

### EventRecorder: timing and ordering

`testing/events.py`. Tracks events with monotonic timestamps and a
source label.

```python
er = EventRecorder()
er.record("tool_complete", "bash ok", source="tool")
er.record("channel_message", "hello", source="channel")

assert er.count == 2
er.assert_order("tool_complete", "channel_message")
er.assert_before("tool_complete", "channel_message")
```

Useful when the thing you care about is *when* something fires, not
the text content.

## Conventions

- **Use `ScriptedLLM`, not provider-level mocks.** Don't monkey-patch
  `httpx` or the OpenAI SDK. The scripted LLM sits at the
  `LLMProvider` protocol boundary, which is where the controller
  interacts with it.
- **No session store in tests unless you're testing persistence.** The
  harness skips `SessionStore` by default. For CLI integration tests
  that invoke `kt run`, pass `--no-session` (or its equivalent).
- **Clean up.** Pytest fixtures should construct one agent per test
  and tear it down. `TestAgentBuilder.build()` calls `set_session`,
  which writes to a module-level registry; if tests leak session
  keys, use distinct `with_session(...)` keys or clear in a
  `yield`-style fixture.
- **No real network.** `tests/conftest.py` blocks every address outside this
  computer. Answer an HTTP request with a server on loopback or a transport
  of the client.

## Where to add tests

The folders under `tests/unit/` are the folders of `src/kohakuterrarium/`:

| You changed | Add tests under |
|---|---|
| `core/agent/` | `tests/unit/core/agent/` |
| `core/controller/` | `tests/unit/core/controller/` |
| `core/jobs/` | `tests/unit/core/jobs/` |
| `core/environment.py` | `tests/unit/core/test_environment.py` |
| `modules/subagent/` | `tests/unit/modules/subagent/` |
| `session/store/` | `tests/unit/session/store/` |
| `terrarium/engine/` | `tests/unit/terrarium/engine/` |

Every core folder has one workflow file under `tests/integration/`, for example
`tests/integration/creature/test_core.py`, `tests/integration/sessions/test_session.py` and `tests/integration/teams/test_terrarium.py`. A further step of a workflow
goes into the function that is there.

Full user journeys go under `tests/e2e/`: one fat function per
journey. Examples:

- `tests/e2e/machines/test_journey.py`: `{programmatic, HTTP+WS} × multi-node`,
  drives two real lab workers (in-process via `RealLabWorker`)
  through the entire dashboard surface: spawn, chat, cross-node
  connect, hot-plug, close, list saved, resume, cluster resume.
- `tests/e2e/python/test_studio.py`, `tests/e2e/python/test_terrarium.py`: programmatic
  journeys exercising the Studio + Terrarium APIs directly.
- `tests/e2e/page/test_page.py`: the real page in Chromium on a real server.
- `tests/e2e/page/looks/test_figure_room.py`: what the page lays out at the end of a
  conversation, in Chromium and in WebKit (`playwright install webkit`).
- `tests/e2e/command/test_kt_command.py`: the `kt` command, from the marketplace to an answer.
- `tests/e2e/machines/test_host_killed.py`: real host and worker processes, with the
  host killed.
- `tests/e2e/server/test_creature.py`: the dashboard's HTTP+WS surface for a
  single creature.

## Testing multi-node code

Multi-node code (Lab adapters, `MultiNodeTerrariumService`,
session sync, cluster fold) needs at least one worker to be
meaningful. Three patterns:

### Unit: `_FakeNode` / `_RecordingNode`

When testing a worker-side adapter or `IdentityCache`, use a tiny
fake that implements `LabSender` / `LabRegistrar`. Example:
`tests/unit/machines/test_worker_session_snapshot.py`
drives the attacher of a real engine with a `_RecordingNode` in place of the
line to the host.

### Integration: `InProcTransport`

For workflows that span the actual Lab dispatch logic
(handshake → APP request → response), use `InProcTransport` from
`laboratory/_internal/transport/inproc.py`. It implements the
same `Transport` Protocol as the WebSocket transport but
keeps everything in one event loop. See
`tests/unit/laboratory/wire/test_client_host.py::_start_host` for
the canonical setup helper.

### E2E: `RealLabWorker`

The journey tier uses `tests/e2e/machines/_lab_harness.RealLabWorker`. It
is the worker of `kt lab-client`, with all its adapters,
against a real `HostEngine` on a real WebSocket transport.
Despite "real lab," it shares the test's event loop, so
breakpoints work.

For full prod-like isolation (separate process), `_lab_harness.py`
also has a subprocess-launched variant, used in the multinode
journey to verify Win32 process boundaries and signal handling.

Conventions:

- Spawn workers with `--home-dir` pointed at a `tmp_path`
  subdirectory so each test has its own credential store.
- Use the `_BugLog` fail-accumulator pattern (see
  `tests/e2e/machines/test_journey.py`) for journeys that should report
  multiple failures in one run instead of bailing on the first
  red assertion.
- Multi-node tests live alongside single-node ones; there's no
  separate directory. Tag with descriptive
  test function names (`test_full_creature_session_on_inprocess_workers`).

## Fast vs integration

- **Fast unit tests** should use `TestAgentBuilder` (no file I/O, no
  real LLM) and complete in well under a second. Most of the suite
  should be this.
- **Integration tests** exercise two or more subsystems together; for
  example, the controller's feedback loop with a real executor and
  real tools. They can touch the filesystem and use real session
  stores, but should still finish in single-digit seconds.
- **Measurements** and runs against real services do not belong in the suite.
  They are scripts in `tests/manual/`.

## Linting and formatting

Before committing:

```bash
python -m black src/ tests/
python -m ruff check src/ tests/
python -m isort src/ tests/
```

Ruff config lives in `pyproject.toml`. The `[dev]` extra installs all
three. Import ordering follows [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md): built-in,
third-party, then `kohakuterrarium.*`, alphabetical within groups,
`import` before `from`, shorter dotted paths before longer.

## Measuring startup

`KT_STARTUP_TRACE=<file>.jsonl` makes every process of KT write its startup milestones, one JSON
line each, into a file of its own (`<file>.<pid>.jsonl`). Without it nothing is written, and an
error while writing never stops a start.

```powershell
$env:KT_STARTUP_TRACE = "$PWD\startup.jsonl"
$env:KT_STARTUP_ORIGIN_NS = python -c "import time; print(time.time_ns())"
kt web
```

A line has the `event`, the `surface`, `pid`, `ppid`, a `run_id` shared by all processes of one
start, and `startup_ms`, the time since `KT_STARTUP_ORIGIN_NS`. Without that variable the time
counts from the moment the first process loads the trace module, so the start of Python is missing.
Look at the last milestone of a surface, such as `api_lifespan_ready` or `desktop_server_ready`,
not at `parser_ready`: imports that moved behind the parser still cost their time. Compare only
runs with the same settings on the same machine.

## Post-impl checklist

Cross-check [CLAUDE.md](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md) §Post-impl tasks:

1. No in-function imports (except optional deps or deliberate lazy
   loading for init-order issues).
2. Black + ruff + isort clean.
3. The journey that uses the new behavior shows it.
4. Logically separated commits. Don't push drafts unless asked.
