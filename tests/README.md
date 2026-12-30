# Test suite

`tests/` has three tiers (`unit/`, `integration/`, `e2e/`). This file is the
source of truth for what each tier is and how to write them. Read it
before adding or reviewing any test.

## Running the tests

```bash
# Unit tier: fast, per-file. The file-size + dep-graph guards have
# their own CI jobs, so exclude them from the everyday run.
pytest tests/unit/ -q --ignore=tests/unit/test_file_sizes.py --ignore=tests/unit/test_dep_graph_lint.py

# The guard suites (run them too before pushing)
pytest tests/unit/test_file_sizes.py tests/unit/test_dep_graph_lint.py -q

# Integration + e2e tiers: workflow / journey tests, slower
pytest tests/integration/ tests/e2e/ -q

# Everything
pytest tests/ -q

# Coverage for one tier
pytest tests/unit/ -q --cov=src/kohakuterrarium --cov-report=term-missing

# One focused test: skip the worker spawn
pytest tests/unit/core/jobs/test_executor.py::TestCallOrder -n 0
```

`pytest` is configured in `pyproject.toml` with `asyncio_mode = "auto"`
(no `@pytest.mark.asyncio` needed) and a per-test timeout.

On Windows a test over its time limit ends its whole process. Under xdist the
failure then reads `Timed out after 60 s: <test>` with the place where every
thread waited; `worker 'gwN' crashed` means that the process ended for another
reason. On Linux and macOS only the test itself fails, and its error output says where
each task of the event loop waited. Where the limit does not reach, in a library that
waits, the process ends a minute later on every system, and the failure reads `Stood
still past its limit: <test>` with the place of every thread
(`tests/helpers/system/standstill.py`).

A run fails at its end when a test left a worktree in the repository of the checkout, and in
CI also for a branch (`tests/helpers/system/checkout.py`). A creature without a `pwd` works in
the checkout: one that may use Git, as `/bud` does, gets a folder of its own (`Tree`).

### Parallel runs

Every run is parallel through pytest-xdist (`addopts = "-n auto --dist
loadgroup"`). `-n auto` resolves in `tests/conftest.py`:
`KT_TEST_WORKERS` when set, otherwise `min(16, cpu_count)`, never above
64. Measured on an 86-core machine: 16 workers 204 s, 32 workers 251 s,
64 workers 306 s (the suite is I/O- and startup-bound past 16). On a 4-vCPU
hosted runner the auto value (4) is the measured best: unit 573 s serial →
199 s, integration 204 s → 118 s; 8–16 workers are no faster.

What keeps tests independent across workers:

- Every test gets a private root (`kt-<uuid>/`): `HOME`, `USERPROFILE`,
  `XDG_*`, `TMP`/`TEMP`/`TMPDIR` and `tempfile.tempdir` point inside it,
  and `KT_CONFIG_DIR` points into the test's `tmp_path`. `KT_SESSION_DIR`,
  `KT_AUTH_DB` and `KT_CONFIG_FILE` of your shell are unset. Child processes
  inherit all of it. The operator's real home is only readable through
  `tests/helpers/packages/kt_biome.real_home()` (captured before redirection).
- Home is a temporary folder before KT is imported, so a path computed at
  import stays out of the real one. A write of the test process into the real
  `~/.kohakuterrarium`, `~/.codex`, `~/.grok` or OpenCode folder raises
  `PermissionError` before it happens (`tests/helpers/real_config_guard.py`).
- A child process that would find the real home or KT folder, because the test
  gave it an environment without one, gets those of the test. A script outside
  pytest that starts KT sets `KT_CONFIG_DIR` itself.
- Tests that share one real resource carry `@pytest.mark.xdist_group(...)`
  and run in order on one worker: `ports` (probe-a-free-port-then-reuse),
  `browser` (real Chromium:
  `tests/integration/screen/test_browser.py`, `tests/unit/browser/driver/test_driver.py` and
  the Chromium probe tests in `tests/unit/browser/page/test_hidden.py`).
  Everything else is distributed per test, e2e too: each journey has servers,
  folders and ports of its own.
- A connect to a closed port of this computer is refused at once on Windows too
  (`tests/helpers/network/closed_ports.py`); by itself Windows takes two seconds.
- On Windows every event loop uses two of the machine's 16,000 temporary TCP
  ports. `tests/helpers/system/windows_runs.py` closes them so that they are free at
  once; otherwise several runs together use them all up, and a new loop waits
  for ever.
- "The event loop was not blocked" is witnessed by
  `tests/helpers/loop_witness.py` (the loop runs a callback while the
  operation is in flight), never by wall-clock gaps. Ordering and
  overlap are asserted with counters or events, not elapsed seconds.
  A new test that bounds elapsed time is a check on the machine, not the
  design.

### On a slow machine

A machine of GitHub is several times slower than one of ours, and stands still for a
second now and then. A test holds there when it follows the order of the work, not its
speed:

- A wait for something that must happen names no seconds
  (`wait_until(..., what=...)`), or at least ten. When it comes, the wait costs
  nothing; when it never comes, a longer wait tells it as well.
- KT writes the log of a session on a thread of its own. `rows_of(agent)`
  (`tests/helpers/sessions/log_rows.py`) reads behind what is under way; a read from the
  test's own thread may come before the last row.
- A patience of KT that a test shortens also runs out while the server only thinks.
  Shorten it for the step that is about it, not for the whole story.
- A copy of a folder that KT writes in is made with `copy_of_live`
  (`tests/helpers/sessions/live_copy.py`): the `-wal` of a database goes when it is closed.
- What a test leaves behind is found by its name, or among what began since; threads and
  processes of earlier tests end and begin at any time.
- A test that needs more than half of its limit on one of GitHub's machines
  (`test-times-…`) gets a larger one: over its limit it takes the whole worker along.

`tests/unit/about_tests/test_slow_computers.py` refuses the plain cases. Before a release
`python scripts/slow_tests/run.py OUT --rate 40 tests/unit tests/integration`, and again
with `--delays 1` instead of `--rate 40`, runs them all as a slow computer would.

### Browser-backed tests

`tests/integration/screen/test_browser.py`, `tests/unit/browser/driver/test_driver.py` and
the page-probe tests in `tests/unit/browser/page/test_hidden.py` run real Chromium
through Playwright against a loopback fixture site
(`tests/helpers/browser/site.py`, pages in `tests/fixtures/browser/site/`).
They need the `browser-use` extra and Playwright's Chromium:

```bash
uv pip install -e ".[dev,browser-use]"
playwright install chromium
```

Without Playwright or Chromium they skip; any other launch failure fails.
With `KT_TEST_REQUIRE_BROWSER=1` that skip is reported as a failure instead
(`enforce_browser` in `tests/helpers/browser/site.py`, applied by
`tests/conftest.py`), so a run that installed Chromium cannot pass on skips.
They read Playwright's browser cache from the operator's real home
(`KT_TEST_REAL_HOME`; `%LOCALAPPDATA%` on Windows) unless
`PLAYWRIGHT_BROWSERS_PATH` is set. CI's `test` matrix installs no Playwright,
so there they skip; the `test-browser` job (Ubuntu, Python 3.13) installs
Chromium with its system libraries and runs `tests/unit/browser/` and
`tests/integration/screen/test_browser.py` with `KT_TEST_REQUIRE_BROWSER=1`. The page journeys in `tests/e2e/page/` run in Chromium; one with the fixture
`each_browser` runs in WebKit too, the engine of the desktop app on macOS and Linux
(`playwright install webkit`): use it for what the page lays out. Every other browser test drives the session through the scripted
driver in `tests/helpers/browser/driver.py` and needs no browser.

The terminal is driven without a terminal: `tests/helpers/terminal/screens.py` types into
and reads the full-screen TUI and the inline CLI of `kt run` and `kt resume`
(`tests/integration/terminal/test_terminal_run.py`), and `tests/helpers/terminal/kt_here.py` runs
the other `kt` commands in the test process and returns what they print
(`tests/integration/models/test_settings.py`).

**CI policy (`.github/workflows/ci.yml`).** A push and a pull request run the whole unit
and integration tiers on Linux, Windows and macOS, each with Python 3.13. The two nightly
runs and a run by hand add the other versions (`PYTHONS` in `scripts/ci_matrix.py`) and
Linux on ARM, with the browser and page tests, where they also build the package `kt`, install
it there and on Debian and go through `tests/e2e/command/test_built_kt.py` with it. A change of the packages in `pyproject.toml` or
of how CI works brings 3.12 and 3.14 on Linux and Windows at once. What one version
alone fails at night stands on the page of that run and in its artifact `one-python`.
Several jobs share the files of both tiers (`test (windows-latest, 3.13, 2-of-5)`);
`scripts/ci_parts.py` puts every test file into one part by its size, and
`PARTS` in `scripts/ci_matrix.py` says how many there are.
The e2e tier runs in three Linux jobs (`test-e2e`, Python 3.13): two for `one
machine` with the built frontend, Chromium, WebKit and `KT_TEST_REQUIRE_BROWSER=1`, and
`several machines` for `tests/e2e/machines/`.
Every test job keeps the seconds of each test as an artifact (`test-times-…`, JUnit XML, 30 days). Locally:

```bash
pytest tests/e2e/ --ignore=tests/e2e/machines -q
pytest tests/e2e/machines -q
```

`tests/e2e/page/test_page.py` opens the built page (`npm run build` in
`src/kohakuterrarium-frontend/`); without it, it skips. `tests/e2e/server/test_full_disk.py` fills a
small disk of its own, which `KT_TEST_SMALL_DISK` names (CI mounts one); without it, it skips.

### Commands in the documentation

`tests/unit/cli/documented/` reads every `kt` command line in `README*`,
`docs/` and `examples/` (code blocks, inline code, comments of example
files) and checks its words against the parser; nothing is run. It also
checks that the reference of `kt` in each language covers every command and flag.

A line that shows something else on purpose, such as a command of an older
version, takes the words `kt-docs: skip` and a reason, in a comment at its end
or alone on the line before it (before a code block it covers the block):

```markdown
<!-- kt-docs: skip: a command of the old version -->
```

A marker that no wrong command needs fails the test too.

### Code in the documentation

`tests/integration/packages/test_pages.py` uses the English pages, `README.md` and the
READMEs of `examples/` as a reader does, with kt-biome installed and a scripted
model. The Python blocks of a page run from its top to its end in one folder and
one session, so a block may go on with the names of those above it. A YAML block
with the config of a creature, a team or a package is built; an entry with a
Python file of the reader's own is left out. The frontend test
`src/ext/sdk/pages.test.js` runs the JavaScript of the guide on UI extensions.
Shell blocks are not run; `tests/unit/cli/documented/` reads their `kt` lines
with KT's own parser.

A block that cannot run as it stands says why, on the line before it:

```markdown
<!-- kt-docs: not run: needs a connected worker -->
```

`<!-- kt-docs: needs kt-biome 4.2.0 -->` in the same place leaves a block out, with
a warning, while the installed kt-biome is older.

`tests/unit/docs/test_code_blocks.py` compiles every Python block, marked ones
too, reads every YAML, TOML and JSON block, and compares the code of the other
languages with the English page; comments and texts may differ.

### Links in the documentation

`tests/unit/docs/links/` reads every link in `README*`, `docs/`, `examples/`
and the READMEs under `src/`, offline: the file must be in the repository
(upper and lower case count) and the heading must exist, by GitHub's anchor
rule. Links to this repository on GitHub (`…/blob/main/…`) are checked too.

The docs site turns a relative link into a page only when it names a `.md`
file of the same language. So under `docs/<language>/`, a link to anything
else in the repository is written as its full GitHub address.

A link that is wrong on purpose takes `docs-link: skip` and a reason, in the
same places as the marker above:

```markdown
<!-- docs-link: skip: a page of the next release -->
```

### Paths in the documentation

`tests/unit/docs/paths/` reads every path in backticks: in the READMEs, in
`docs/<language>/dev` and `concepts`, and elsewhere those that begin with a
folder of the repository. Each has to name a file or folder, seen from the
root, `src/kohakuterrarium`, the page's `src`, `tests` and its tiers, or the
folder of the document or one above it; a README may shorten what lies below
it. What a build or a KT that runs makes is listed as `MADE` in `reading.py`.

## The three tiers: what each one actually is

- **`tests/e2e/`: a user's whole session, from the outside** (HTTP, WebSocket,
  the `kt` command, a real page). Runs in CI on Linux. A new feature a user can
  see is added to a journey here or in integration first.
- **`tests/integration/`: one workflow of one folder**, driven the way its real
  consumer drives it, from start to end in one function.
- **`tests/unit/`: only where a journey cannot reach well**: logic with many
  cases, data that could be lost, security, wire formats, races. There is no
  coverage target and no rule of one test file per source file.

Before writing a test, name the fault in KT it would catch. If you cannot, do
not write it. Cases that differ in one value are one parametrized table. Test a
behaviour once, at the layer where it can break.

`tests/unit/test_file_sizes.py` counts the lines of each folder of `tests/unit` and
fails when one grows by more than 3 % over the number written there. The way out is
a journey that goes one step further, not a larger number. Raise the number only for
tests that no journey can hold, in the same commit, and say there why.

Not allowed in a new test: asserting private names (`obj._x`), asserting that a
stand-in was called, shape checks alone, the words of a text, real waiting time.
A refactor that forces a test to change shows that the test checked the code and
not the behaviour: rewrite it against the behaviour, or delete it.

## The discipline rules (every tier)

1. **Behavior asserts, not shape asserts.** A test that calls a mutation
   MUST observe the side effect: exact state change, event fired, file
   written, message delivered, exact return value. `assert status in
   {200, 400}` is forbidden.

2. **Use real collaborators, not mocks.** The only legitimate seam is a
   genuine external dependency: the LLM (use
   `kohakuterrarium.testing.llm.ScriptedLLM`. **Prefer direct
   injection**: every construction entry point takes the instance via
   `llm=`, e.g. `Agent.build(cfg, llm=ScriptedLLM([...]))` /
   `engine.add_creature(path, llm=...)`. Where the framework builds a
   provider itself (config files, resume, recipes, model switch,
   compaction, summaries), the autouse seam from
   `kohakuterrarium.testing.llm_seam` already routes every factory in
   `LLM_FACTORY_TARGETS` to `ScriptedLLM`; a test that needs its own
   doubles calls `install_llm_seam(monkeypatch, factory)`. Under the seam
   constructing a real provider raises `RealProviderBlocked`: a test
   that drives a provider class against a fake transport marks itself
   `@pytest.mark.real_llm_provider`, or wraps just that construction in
   `with real_llm_providers():`. Non-loopback sockets are blocked, and so
   are ports 8001 and 8100, where the operator's own KT server may listen:
   a test server binds port 0, a lab host gets `lab_bind="127.0.0.1:0"`
   (`@pytest.mark.allow_network` lifts both). HOME, CODEX_HOME and
   KT_CONFIG_DIR point at tmp. A test that starts a KT **process** sets
   `KT_TEST_LLM_SCRIPT` to a `{"script": ["reply", ...]}` file: every `kt`
   entry and the server processes it starts then answer from that file and
   cannot build a real provider, and an unusable file ends the process.
   The variable is about models only: a paid tool that calls a service
   itself, such as web search or image generation, is not replaced, so
   start the process without API keys in its environment),
   the filesystem (`tmp_path`), the network. **Never invent a method on a
   fake that the real class does not have**; that bakes a bug in as the
   expected behavior. Use the real engine, real `SessionStore`, real
   `InProcTransport`, real
   `TestClient`.

3. **Integration tests must mirror how the codebase actually uses the
   folder.** The test is not just "the shape of how this system should
   work"; it is also "how this system *should be used*". After an
   integration test is green, ask: *does the rest of the codebase drive
   this folder the same way my test does?* If there is a usage paradigm
   the test doesn't reproduce, either extend the test to cover it, or,
   if that usage path is actually broken, file it as a bug. This is why
   integration tests are meaningful: they pin the real contract between
   layers, not a parallel test-only wiring. (Concretely: the
   `laboratory/` integration test builds `MultiNodeTerrariumService`
   exactly as `cli/serve/serve.py` does, not a hand-wired host/client rig.)

4. **No global state leaks.** Tests that mutate a module-global registry
   (`api.deps._service`, `llm.profiles.api_keys._resolver`, …) must snapshot +
   restore; the `isolate_global_state` autouse fixture in
   `tests/conftest.py` handles the known ones. (Studio session
   bookkeeping is no longer module-global: it lives per-engine/service
   in `studio/sessions/registry.py`; reach it via
   `lifecycle.meta_for(service)` / `lifecycle.stores_for(service)`.)

5. **A further step of the same story goes into its journey.** A
   different story is a test of its own, so that one failure does not
   hide the rest.

6. **Bugs surface as a failing assertion, then a regression guard.** A
   test that reveals a bug pins it: `xfail(strict=True, reason="BUG:
   ...")` for a whole test, or an inline `# BUG:` assertion for a single
   point inside a fat workflow. The bug is logged in `temp/BUGS.md`.
   Fixing the bug must flip the pin to assert the *correct* behavior;
   that's the regression guard. A test that *can't* surface bugs
   (because it only re-asserts current behavior) is worthless.

7. **A journey compares the fields it is about**, never a whole list or
   record that new features add to.

## Integration tier: one test-class per folder

`tests/integration/<what it is about>/test_<workflow>.py`: `creature`, `models`,
`sessions`, `work`, `teams`, `machines`, `server`, `terminal`, `screen`, `managers`,
`outside`, `packages`, and `says_no` for services and computers that refuse. A file
with the name of a folder of KT holds a single test-class whose
methods are **full feature workflows** (one workflow = one function).
Each mirrors how the **real consumer** drives that folder.

| File | Folder | The workflow it runs | Real consumer it mirrors |
|---|---|---|---|
| `creature/test_core.py` | `core/` | build an `Agent` → inject input → controller loop → direct + background tool dispatch → sub-agent dispatch → output routing → compaction → termination → interrupt → history ops | `terrarium/creature/host.py`, `bootstrap/agent_init.py` |
| `creature/test_bootstrap.py` | `bootstrap/` | `Agent.from_path` on a real on-disk config → every factory fires → run a turn proving the wiring is live | `terrarium/creature/host.py`, `core/agent/construct.py` |
| `sessions/beside/test_beside_a_creature.py` | `session/`, `modules/plugin/` | a plugin runs an agent of its own beside a creature → its record is in the session and the creature notices nothing → killed → resumed → a second record → usage counted once → fork → a copy for somebody else → search | `modules/plugin/base.py` (`PluginContext.build_agent`), `studio/persistence/viewer/` |
| `sessions/test_session.py` | `session/` | init store → creature writes events → record turns → read back → close → resume → verify → memory search → fork → migration | `terrarium/session/autosession.py`, `studio/sessions/lifecycle.py`, `session/resume/resume.py` |
| `teams/test_terrarium.py` | `terrarium/` | build graph → add creatures → wire channels → broadcast → privileged node mutates → auto-merge/split → session lineage → hot-plug → recipe apply: driven through `LocalTerrariumService` | `studio/sessions/lifecycle.py` |
| `machines/test_laboratory.py` | `laboratory/` | real host+client over `InProcTransport`, wired as `cli/serve/serve.py` does → `MultiNodeTerrariumService` → spawn-on-worker → remote chat → remote ops → deploy → session sync | `cli/serve/serve.py` boot dispatch, `api/deps.py` |
| `server/test_studio.py` | `studio/` | `Studio` façade → catalog → editors create workspace creature → sessions start+chat → persistence save/resume/fork → identity → attach | `api/routes/*`, `cli/*` |
| `server/test_api.py` | `api/` | `create_app()` + `TestClient` → create session → WS chat → settings → history → hot-plug → save/resume → delete | frontend `platform/api/api.js` call sequence |
| `creature/test_modules.py` | `modules/` | load real plugin/tool/trigger/subagent/output/user_command modules into a real `Agent` → exercise each protocol through a real turn | `bootstrap/*` loads, `core/agent/` invokes |
| `creature/test_prompt.py` | `prompt/` | assemble a real agent's system prompt through the aggregator → on-demand `##info##` skill load → template rendering | `bootstrap/agent_init.py` |
| `creature/test_parsing.py` | `parsing/` | feed real streamed LLM output through `StreamParser` across chunk boundaries → exact tool-call/command/text events | `core/controller/controller.py` |
| `creature/test_commands.py` | `commands/` | a real controller turn emits `##info##` / `##read##` → command resolves docs/skills into the conversation | `core/controller/controller.py` |
| `creature/test_mcp.py` | `mcp/` | real in-process stdio MCP server → connect → list → call → disconnect, cross-task as `core/agent/mcp.py` drives it | `core/agent/mcp.py` |
| `teams/test_compose.py` | `compose/` | build real `>>` / `&` / `\|` / `*` pipelines over engine-backed runnables and run them | user code (compose is a public API) |
| `server/test_serving.py` | `serving/` | `KohakuManager` + `AgentSession` → create session → stream chat → lifecycle | `api/`, `compose/` |
| `packages/test_packages.py` | `packages/` | install a local package → list → info → resolve a `pkg:` ref → uninstall | `cli/packages/packages.py`, `terrarium/config.py` |
| `screen/test_browser.py` | `browser/` | a real `Agent` from an on-disk config with the `browser` plugin and a native-tool-call `ScriptedLLM`, against the loopback fixture site through real Chromium and the real proxy → navigate → snapshot → act batch + delta → dialog → new tab → upload → download → screenshot → eval → blocked egress → stale ref → interrupt → runtime disable / enable → stop, no Chromium left; and a second workflow with no plugin and no agent: a session reads pages under an external check → refused redirect and loopback URL → download-only URL → `async with` exit, no Chromium left → the one-shot `read_page` | `builtins/plugins/browser/plugin.py` + the `browser_*` tools, toggled via `terrarium/creature/ops.py`; a component such as `web_fetch` using `kohakuterrarium.browser` directly |
| `models/test_llm.py` | `llm/` | define profiles/presets → save/load the store → resolve a provider config → build tool schemas + messages → api-key round-trip (live providers excluded) | `bootstrap/llm.py` |

`utils/` has no standalone cross-folder workflow; its helpers are
exercised *through their consumers* (`file_guard` / `file_walk` via real
tool calls in `creature/test_core.py` / `creature/test_modules.py`).

## E2E tier: whole sessions of a user

`tests/e2e/<how the user comes in>/test_<journey>.py`, each a user's session from
start to end: `page` (the browser), `command` (`kt`), `python`, `server` (HTTP and
WebSocket), and `machines` for more than one computer.
`tests/e2e/_kt.py` starts the `kt` command, a server or a worker as a process
with a home of its own.

When an e2e test fails, its report has the end of the log of each KT process it started
through `_kt.py`, the requests that were open then, by route and age, with the lines of KT
they waited in, and the address and the text of each page of the `browser` fixtures
(`tests/e2e/_words.py`). With `KT_TEST_PICTURES=<folder>` a picture of each page is put there;
in CI they are in the artifact with the seconds, below `pages/`. Whoever starts a process in
another way passes `telling(log, env)` and calls `started`; for a browser it is `watch`.

A page with a `route` and a listener on its requests (`page.on("request", …)` or its end)
stands still while Python sleeps, as in `wait_until_sync`: after a few requests none gets
through any more. Such a test waits with `page.wait_for_timeout` or has no listener.

| File | Journey (one fat test) |
|---|---|
| `python/test_creature.py` | programmatic: one creature: multi-turn chat → tool calls → sub-agent dispatch → change model → toggle plugin → adjust setting → interrupt → resume → branch/regenerate → memory search |
| `python/test_terrarium.py` | programmatic: recipe apply → multi-creature graph → channel broadcast → privileged node mutates the team → hot-plug → auto-split → stop → resume |
| `python/test_studio.py` | programmatic: Studio: catalog → create workspace creature → start → chat → save → list → resume → fork → viewer → delete |
| `server/test_creature.py` | HTTP+WS: `TestClient`: create session → WS chat stream → model/plugin endpoints → interrupt → history/branch → resume |
| `server/test_terrarium.py` | HTTP+WS: create terrarium → runtime-graph WS → channel send → hot-plug via API → topology endpoints |
| `server/test_studio.py` | HTTP+WS: workspace CRUD → catalog → saved-session list/viewer/diff/resume/fork → attach |
| `server/test_settings.py` | HTTP+WS: the configuration surface: identity/profiles/keys, MCP registry, default-model, UI prefs, native-tool & plugin options |
| `page/test_page.py` | the real page in Chromium on a real server: new session → chat → Allow and Deny → reload → connection ends with a message under way → server killed and started again under the open page |
| `command/test_kt_command.py` | the `kt` command, each step a process: doctor → marketplace → install → run a task → search the history → go on in a background server → uninstall |
| `command/test_kt_not_whole.py` | a checkout is pulled and not installed again: every door names the library that is missing or too old, and the command that brings it |
| `page/outside/test_machines_page.py` | the page Machines in Chromium: a Gems frames the switch → a port in use → another port → the copied command run by a second `kt` → off → on, at the width of a phone too |
| `machines/joining/test_paired.py` | multi-node, real processes, a tunnel that leads to this computer: computers of another network are paired with `kt join`, get a new address after a restart, know another host apart, are removed while on and while off; with a fixed address they come back by themselves; the same in ktui |
| `machines/joining/test_join.py` | multi-node, real processes: machines join by the switch, are away while it is off with their creatures at work, come back, also after a restart; `--mode lab-host` wins |
| `machines/test_host_killed.py` | multi-node, real processes: messages between two workers and from the user while the host is killed twice; each arrives once |
| `machines/test_journey.py` | multi-node: lab-host + subprocess lab-client → spawn-on-worker → cross-node chat streaming → remote ops → session sync → resume on a different node |
| `machines/test_real.py` | multi-node: real uvicorn + WebSocket Lab transport API journeys, including worker spawn/chat/control, identity sync, resume, and topology |
| `test_multinode_*audit*.py` / probe files | multi-node regression probes for cross-node forwarding, orphan tool calls, and API/local-vs-remote parity |

## Coverage

Coverage is a map for finding code that no journey runs, never a goal.

`temp/BUGS.md` is the internal bug tracker (not part of the public tree;
`temp/` is gitignored).

## Generated runs: jobs, compaction and the history

Three small state graphs say what may happen when a background job, a
compaction and a change of the history meet. `edge_cover`
(`tests/helpers/protocols/edge_cover.py`) walks each graph in a few runs that together
take every transition, and an adapter plays each run against the real runtime.
Barriers (`asyncio.Event`) hold the tool, the summary, the flush and the model
reply; nothing sleeps.

| Graph | Holds | Played in |
|---|---|---|
| `helpers/protocols/history_protocol.py` | one job (declared, requested or promoted to the background) beside one compaction, with branch switches refused until all is settled | `session/conversation/test_continuation.py -k history_model` |
| `helpers/protocols/two_job_protocol.py` | two background jobs, their results taken together or one by one | `session/conversation/test_continuation.py -k two_job` |
| `helpers/protocols/compact_protocol.py` | two compactions, the second one also started while the first is being cancelled | `core/compact/test_manager.py -k compact_model` |

After every step the adapter compares the state, the events, the stored history
and the next request with what the graph says; a failure names the shortest
beginning of the run that goes wrong. A few runs of each graph are played with
stop, close and resume in `tests/integration/creature/test_core.py` (`-k history_ops`,
`-k compaction_and_termination`). The graphs do not hold crashes, more than two
jobs or compactions, or other orders of the event loop.

## Out-of-scope (deterministic test is impractical)

Covered by e2e where possible, manual testing otherwise.

| Path | Reason |
|---|---|
| `cli/` | argparse + interactive prompts; covered by e2e for the resumable paths |
| `terminal/rich/`, `terminal/textual/` | Rich / Textual terminal UI; visual |
| `llm/openai/provider.py`, `llm/codex/`, `llm/litellm_provider.py` | Need a live provider |
| `terminal/launch/tui.py`, `terminal/launch/rich.py` | How it looks; what it does is in `tests/integration/terminal/test_terminal_run.py` |
| `studio/node/attach/pty/posix.py`, `studio/node/attach/pty/windows.py`, `studio/node/attach/pty/router.py` | Platform-specific PTY backends, gated at import |
| `studio/identity/codex/oauth.py` | 3rd-party OAuth flow |
| `session/search/models/embedding.py` (non-deterministic embedders) | 3rd-party model dependency |
| `laboratory/_internal/transport/ws.py` | `websockets` library: `InProcTransport` is the test transport |
| `builtins/inputs/cli*.py`, `builtins/inputs/tui*.py`, `builtins/outputs/*` (terminal/audio) | CLI / TUI / audio UI |
| `serving/web.py` (the pywebview / uvicorn boot path) | Desktop bundling, manual test only |
| `browser/driver/playwright.py` (without Chromium) | The only module that imports Playwright; covered by the browser-backed tests, which skip where Playwright's Chromium is missing (CI's `test` matrix; the `test-browser` job runs them) |
| `api/main.py`, `__briefcase__.py` | Server / bundler entry points: module-level side effects only |
