# KohakuTerrarium

A Python framework for building any kind of agent system: SWE agents, conversational bots, monitoring systems, and teams of them. The name reflects how it lets you build self-contained agent ecosystems.

This file holds the rules and the ideas one must know before changing code. What a folder contains is in its own `README.md`; the map is [`src/kohakuterrarium/README.md`](src/kohakuterrarium/README.md), how things run is `docs/en/dev/internals.md`.

## Code Conventions

### File Organization
- Source code: `src/kohakuterrarium/`; frontend (Vue 3): `src/kohakuterrarium-frontend/`
- Agents, terrariums, plugins and Python code to copy from: `examples/`
- Documentation: `docs/` in three languages (en, zh-CN, zh-TW)
- File size is capped by AST statements (imports and docstrings excluded): over 500 warns, keep it only for one large coherent unit; over 1000 fails (`tests/unit/test_file_sizes.py`)
- One responsibility per module; a family of files sharing a prefix is a sub-package with the prefix dropped, and a class too large for one file is a pseudo-class package (mixins per concern, each owning its state via `_init_<part>_state()`, assembled in one module; see `session/store/README.md` and `core/agent/README.md`)
- A package that changes its layout changes its `README.md` in the same commit

### Coding style rules

Comment + code + docstring are all for **WHAT**. *How* and *why* live in `docs/`, not in the source.

1. NO memo/noting/editorial comments (existing code may still violate this; new code must not)
2. A comment says what the code itself cannot say clearly
3. A docstring says what the class or function is *for*, so a reader can place it
4. Soft limits: inline comment blocks ≤ 2 lines, docstrings ≤ 14 lines. Exceeding one needs a reason, and "this is rationale" is not one (move it to a doc)

### Import Rules
1. No imports inside functions (except optional dependencies). What only one path of a module needs and is slow to load is named at the top with `deferred("package.module:name")` (`utils/deferred.py`)
2. Groups in this order: built-in modules, third-party packages, KohakuTerrarium modules
3. Within a group: `import` before `from`, shorter paths before longer ones (by dot count), then a-z
4. A package imports its own layer and those below, in the order of `scripts/dep_graph_layers.json` (`docs/en/dev/dependency-graph.md`)

### Python Style
- Python 3.10+ (CI runs 3.12 through 3.14); modern type hints: `list`, `tuple`, `dict`, `X | None` (NOT `List`, `Tuple`, `Dict`, `Optional`, `Union`)
- Prefer `match-case` over deeply nested `if-elif-else`
- Full asyncio throughout; mark sync modules as "require blocking" or "can be to_thread"
- Practical dependencies are allowed (pydantic, httpx, rich, etc.)
- Errors a caller may handle derive from `kohakuterrarium.errors.KTError`

### Frontend Style
- Vue 3 + Vite, JavaScript only (no TypeScript)
- A file belongs to the feature whose subject it is about (`src/kohakuterrarium-frontend/README.md`)
- Text sizes only by role: `kt-text-body`, `-caption`, `-micro`, ... (`docs/en/dev/frontend.md`, "Sizes of text")
- Run `npm run format:check` and `npm run build` before committing

### Development Setup
- `uv pip install -e ".[dev]"` for an editable install
- **Never use `sys.path.insert` hacks** in examples or tests; they import from `kohakuterrarium.*`

### Logging (No print!)
- No `print()` in library code: `get_logger(__name__)` from `utils/logging.py` (built on `logging`, NOT loguru), format `[HH:MM:SS] [module.name] [LEVEL] message`
- **Avoid reserved LogRecord attributes** in extra kwargs: `name`, `msg`, `args`, `levelname`, `levelno`, `pathname`, `filename`, `module`, `lineno`, `funcName`, `created`, `msecs`, `relativeCreated`, `thread`, `threadName`, `process`, `processName`, `message`
- Test suites can use simpler output

### Post-impl tasks
1. Verify that all of it follows the rules (ESPECIALLY in-function imports)
2. `black src/ tests/` and `ruff check src/ tests/`
3. New behaviour has a test in the right tier (see "Test suite"): the journey that uses it is extended first
4. Logically separated git commits and push (the user may say "draft"; then don't push)

### Audit loop (multi-step impl work: REQUIRED)

For any task larger than a one-file change, "tests pass" is not the end. The order is: write all of it, read all of it, then test once.

1. **Implement** the whole change, not a slice at a time.
2. **Extend the journey** that uses what you changed. Add a unit test only for cases the journey cannot reach, and name the fault each one catches.
3. **Audit** the whole diff with a critical eye:
   - **Clear bugs:** typos, wrong field names, off-by-ones, a missing `await`, dead branches.
   - **Integrity bugs:** state that should be in sync drifts, two writers race one dict, a cache outlives what it caches.
   - **Behavior bugs:** the code does what is typed but the wrong thing for the spec: wrong default, swallowed error, a condition that gates the wrong branch.
4. **Run the affected tests once**, frontend vitest included, and lint (`black`, `ruff`, `prettier`). Repair all failures together, then rerun only those that failed. The whole suite is for a merge or a push.
5. **A bug the tests didn't catch** gets a test that would have, before or with its repair.

Done means: the audit finds nothing more AND the affected tests are green. Do not run tests after every small edit.

### Test suite (three tiers)

`tests/README.md` is the full spec; the summary:

- **`tests/e2e/`: a user's whole session, from the outside** (HTTP, WebSocket, the `kt` command, a real page). A new feature a user can see is added to a journey here or in integration first.
- **`tests/integration/`: one workflow of one folder**, driven the way its real consumer drives it, from start to end in one function.
- **`tests/unit/`: only where a journey cannot reach well**: logic with many cases, data that could be lost, security, wire formats, races. There is no coverage target and no rule of one test file per source file.

Before writing a test, name the fault in KT it would catch. If you cannot, do not write it. Cases that differ in one value are one parametrized table. Test a behaviour once, at the layer where it can break. A further step of the same story goes into its journey; a different story is a test of its own.

Not allowed in a new test: asserting private names (`obj._x`), asserting that a stand-in was called, shape checks alone, the words of a text, real waiting time. A refactor that forces a test to change shows that the test checked the code and not the behaviour: rewrite it against the behaviour, or delete it.

**Real collaborators, not mocks.** The only seam is the LLM: `kohakuterrarium.testing.llm.ScriptedLLM`. `tests/conftest.py` puts it in place of every provider factory, makes building a real provider raise, blocks the network beyond this computer, and gives every test its own HOME and `KT_CONFIG_DIR`. Inject `llm=` where you can; tests of provider classes opt out with `@pytest.mark.real_llm_provider`.

CI (`.github/workflows/ci.yml`) must be green before a PR is reviewed; its jobs and the local pre-flight commands are in [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Core Architecture Concepts (CRITICAL)

### The layers

```
User <-> web page, desktop app, terminal (kt, ktui), editor
              |
              v
         Studio       management: catalog, identity, sessions, persistence, editors, attach
              |
              v
         Terrarium    runtime engine: graph topology, channels, hot-plug, output wiring,
              |        session bookkeeping. No LLM, no reasoning loop. Owns structure.
              v
         creature | creature | ...    the agent framework runs here:
                                      controller + LLM + tools + triggers + sub-agents + plugins + I/O
```

- **Studio** (`studio/`) is the shared Python surface that the page, the app and the command are adapters over. It is not a UI. Policy about sessions, settings and packages goes here, never into a route or a command. Code that touches an engine or a live agent lives in `studio/node/` and is asked through the `TerrariumService`, so that it also works for a creature on another machine.
- **Terrarium** (`terrarium/engine/engine.py`) hosts every creature of its process: which creatures share a connected component, which channels exist, where each turn-end output goes, which session store backs which graph.
- **Creature**: (1) a config, a folder with `config.yaml` + `system.md`; (2) at runtime a `Creature` handle (`terrarium/creature/host.py`) around a live `Agent`, with `graph_id`, `is_privileged`, its channels and its parent.

**Two composition levels, never mixed:**
- VERTICAL, inside a creature: controller → sub-agents (private; their result goes to the controller, never to the user)
- HORIZONTAL, in a graph: creature ↔ creature through channels and output wiring (peers, opaque to each other)

A graph is not a tree. Creatures may be equals; never route by who gave the work. What needs the user's answer or decision (a question, a choice, finished work) goes to the user through the one tool `ask`.

### Graphs and sessions

Topology changes at runtime, and each graph has one session store:
- Adding a creature puts it into a graph (default: one of its own); removing one may split the graph.
- Connecting across graphs merges them, their environments and their session stores; disconnecting may split them, and each side gets a copy of the store. Lineage is kept (`parent_session_ids`, `merged_at`, `split_at`).
- Resume brings back the creatures, configs, channels and wiring the session was saved with (the live graph manifest in its metadata), not the recipe file as it is now.
- Mutations go through the pure functions of `terrarium/graph/topology.py` → environment → session coordination → an `EngineEvent`.
- Channels are broadcast: every listener receives every send. `type:` of an older channel declaration is ignored.

### Privileged nodes and the `group_*` tools

A creature the user adds is privileged; one spawned by a creature is not; a recipe says it with `root:` or `privileged: true`. There is no other "root". Every creature has `send_channel`, `group_send`, `group_status`, `group_add_node`, `group_remove_node`, `group_control_node`, `group_channel` and `group_wire`. The flag decides on what they act, not which exist:

- An ordinary creature acts on its own team: itself, those it spawned and those they spawned (`terrarium/graph/ownership.py`).
- A privileged one acts on the whole graph, but does not remove, stop, pause or kill another privileged one; only the user does.
- Every rule is a function in `terrarium/tools/permission.py`; a tool never decides by itself.
- A team may grow to `spawn.first` (default 16) living creatures below one of the first generation, each further generation `spawn.ratio` (default 0.5) times as many (`terrarium/spawn/budget.py`). A privileged creature has no limit.
- `group_add_node` with `machine` starts the child on a connected worker, never on the host for a creature of a worker.
- A removed creature's children and channels go to its creator.

### Machines

A host and its workers form a laboratory (`laboratory/`, `machines/`). A graph may have creatures on several of them. The host keeps a copy of every session; when a worker is away its creatures are shown as away and come back with it. A new operation on a creature must work across that line: write it as an operation of `studio/node/`, never against an engine found locally.

### When a model service does not answer

A creature waits and asks again by itself (`core/recovery/outage.py`), and so do its sub-agents; the user sees the wait and can end it. Code around a turn must not treat such a wait as a hang or a failure.

### Plugins before framework features

`sandbox` (files, network, subprocess), `budget`, `permgate` (asking before a call) and `compact.auto` are ordinary plugins on `pre_tool_execute` + `runtime_services` hooks; the tool executor knows nothing of them. Policies that cut across tools belong there. When you design something new, ask first whether it could be a plugin; usually it should.

Hooks (`modules/plugin/`): pre-hooks may change the input or block (`PluginBlockError` becomes the tool result), post-hooks may change the output; they run one after the other by priority, and `None` keeps the value. Callbacks only notify.

### Python API

- `await Agent.build(config, llm=, tools=, …)` takes a path, an `@pkg/...` ref or an `AgentConfig`; `await agent.run(msg)` returns a `TurnResult`, `agent.run_stream(msg)` yields `TextChunk` / `Activity` / `TurnEnded`; `run_forever()` is the autonomous loop.
- `Terrarium(session_dir=...)` keeps one session per graph by itself; `add_creature(session=...)` chooses otherwise.
- `@kohakuterrarium.tool` turns a function into a tool; `kohakuterrarium.packages.ensure()` installs; `kohakuterrarium.validate` checks before a run.
- `compose/` (`>>`, `&`, `|`, `*`) is for user code; nothing inside the framework imports it.

## What KT assumes of an agent

An agent is not taken for hostile, and not for faultless: its behaviour drifts from what it means to do. So:

1. **Put the doing into its context, then let it judge.** A model can tell whether something it does is right, but only once the doing stands in its context, not while it does it. What is mostly fine is done and told in the result (`Note: '...' is outside the working directory`). What is often a mistake is told at the first try and done when the model asks for the same again. Neither a ban nor a silent yes.
2. **A stop is not a claim to be done.** Most early stops just happen. `/goal` says that the turn ended while the goal is open; closing the goal is an act of the creature. No second model examines a stop.
3. **A refusal is for what cannot be undone or is the user's to decide**, and lives in a plugin (`permgate`, `sandbox`), never in a tool.

## Runtime rules

### Events and turns

Everything reaches a creature as a `TriggerEvent` (`core/events.py`): user input, timers, channel messages, results of tools and sub-agents. It is queued at once and enters the conversation at the next boundary, never in the middle of running text. One turn runs at a time.

The controller orchestrates: its outputs are short, long work goes to sub-agents.

### Tool execution (MUST FOLLOW)

1. Every call runs as an `asyncio` task of its own and never waits for the user's next step. Native calls (the default) start together the moment the answer is complete; with a text format (bracket, XML) each starts the moment its block is complete, while the model goes on writing. NEVER start them one after another, NEVER block the stream for one.
2. Calls of one answer run in parallel. Only direct calls of tools with `is_concurrency_safe = False` (`bash`, `edit`, `write`, ...) keep the order they have in the answer (`core/jobs/call_order.py`); safe ones do not wait for them.
3. The turn waits for direct calls and gives all results back as one event. A tool that names no `execution_mode` is direct. One with `supports_background` goes to the background when the model asks for it (`run_in_background`) and tells its result later; `moves_to_background` first shows how it started.

### A sent prompt stays

Once a request has gone out, its system prompt, pins and tool list stay byte for byte, because a change throws away the provider's cache of the whole conversation. What changed since is told as one slip beside the newest message; the prompt is built anew after a compaction or a clear, for another model and for `update_system_prompt(replace=True)`. So NEVER write to the system message: change a section (`set_system_prompt_section`, a plugin or tool contribution) and call `refresh_system_prompt()`. A `pre_llm_call` hook adds at the end.

### Memory

Every creature has the tool `memory`: named notes that come back word for word after compaction (`core/memory/`). `search_history` searches the record of the session, which is something else.

### Sessions

A session is one `.kohakutr` file (SQLite through KohakuVault): an append-only event log, the conversation, sub-agents, channels, state of plugins. The format is version 4 (`session/store/lifecycle/version.py`). A file of an older format is converted into a new one beside it and stays untouched. The order in which rows are written is a promise (`session/README.md`, "The life of a row").

### Browser and screens

`browser/` and `computer/` know nothing of agents, tools or `core/`; the plugins `browser` and `computer` connect them. The logins of an account live in one kept browser that its sessions share, each seeing only its own tabs (`browser/README.md`, "The kept browser"). A new kind of screen implements the source protocol of `screen/`.

## Prompt System Design (MUST FOLLOW)

Two payloads reach the model each turn: the system prompt and the native tool schemas (`core/tools/schemas.py`). For a creature with 20 tools the schemas are the larger half.

`prompt/aggregator.py` composes the prompt from **gated** sections: **a block whose subject does not exist is not emitted**, because it teaches the model something false. The sections and their gates are in `docs/en/concepts/impl-notes/prompt-aggregation.md`; two that are often missed: `## Available Functions` appears only when `tool_format` is not `native`, and the group sections (`terrarium/runtime_prompt.py`) cost a creature alone in its graph nothing.

**Documentation tiers:** `tool_doc_mode` is `brief` | `standard` (default) | `full`, per tool with `doc_mode`. A file in `builtin_skills/` splits at `## Reference`: what is above it `full` puts into the prompt, what is below is reachable only through `info`. A plugin serves topics of its own with `info("<doc_prefix>:<topic>")`.

| Content | Location |
|---------|----------|
| Personality, role, domain judgment | `system.md` |
| What is true about the runtime (dispatch, channels, graph) | framework blocks |
| Tool name + one-line description (≤160 chars): what it does, then a "Use it when/to …" trigger, then optionally "Not for X - use Y" | tool class, mirrored in the doc frontmatter |
| Argument tables, behavior, limits | `builtin_skills/<tool>.md` above `## Reference` |
| Output formats, edge cases, worked failures | below `## Reference` |
| A procedure for a task | a skill, not a creature prompt |

1. **NEVER put a tool list or call syntax in system.md or a tool doc.** Both are generated from the active format.
2. **NEVER repeat framework semantics per tool.** `run_in_background` appears only on tools that declare `supports_background`; the isolation of sub-agents is stated once in `## Execution model`.
3. **NEVER hardcode a tool description**: it equals its doc frontmatter (`tests/unit/test_tool_doc_shape.py`).
4. **NEVER add a framework section without asserting its gate in both directions.**
5. **NEVER introduce a tool by its prohibitions.** Text that only says when a tool is *allowed* ("only when", "sparingly") teaches the model that not calling it is safest. Lead with a positive trigger; a "Not for X - use Y" comes last and names one wrong use.

`tests/integration/creature/test_prompt_budget.py` fails when the framework payload of the reference creature exceeds its target.

## Server rules

- **Auth lives entirely in `api/auth/`** and defaults to off. Nothing below `api/` knows about users, tokens or hosts; a guard test enforces it. With accounts on, each request goes to the `HostNode` (engine, workers, session folder) of its account; the engine stays single-tenant. `api/account_mode.py` switches a running server between the two. `kt run` and the terminal UIs use a `Terrarium` directly, without auth.
- A module of `api/routes/` declares the `Router` of `api/routing.py`, not FastAPI's `APIRouter`: its routes are analysed at their first request, not at the start of the server.
- What a server starts and stops, and in which order, is in `api/lifespan.py`, one path for every mode.
- Console commands start in `doors.py`, which needs only the standard library, so that an install that is not whole is told in sentences.
- `launcher/` imports nothing from the rest of `kohakuterrarium`: it must run when the rest does not.
- MCP servers a creature uses (`mcp/`) are reached through meta-tools (`mcp_list`, `mcp_call`, ...), never injected as tools of their own; KT as an MCP server is `mcp_server/`.

## Where things are

Everything below is in `src/kohakuterrarium/`. Each package describes itself in its `README.md`.

| Package | What it is |
|---|---|
| `core/`, `bootstrap/` | the runtime of one creature (agent, controller, jobs, conversation, compaction, config), and what assembles it |
| `modules/`, `builtins/`, `builtin_skills/` | the protocols (input, trigger, tool, output, sub-agent, plugin, command), what ships with KT, its docs for the model |
| `llm/`, `parsing/`, `prompt/`, `skills/`, `commands/` | providers and presets, the stream parser, prompt assembly, skills, commands of the text formats |
| `session/` | session files: store, history, resume, search, migrations |
| `terrarium/` | the engine: graphs, channels, recipes, Drives |
| `laboratory/`, `machines/` | the line between machines; what runs at both ends of it |
| `studio/` | management; also Gems (`gems/`: creatures that wake by themselves), Symbionts (`symbionts/`: outside agents that manage KT) and chat apps (`chat/`) |
| `api/`, `serving/` | the server; the web server and the desktop app as programs |
| `cli/`, `terminal/`, `link/` | the command `kt`; the interfaces in a terminal (rich, KohakuTUI, textual); the client an outside agent uses |
| `hosting/` | KT on this computer: installs, start at login, tunnels |
| `browser/`, `computer/`, `screen/` | screens a creature works on, live for the user |
| `packages/`, `external/`, `mcp/`, `mcp_server/` | packages and marketplace, creatures run by other programs, MCP in both directions |
| `looks/`, `stickers/` | pictures of creatures, sticker packs |
| `launcher/`, `testing/`, `utils/` | versions and updates of packaged apps, test doubles, shared leaves |

The desktop shell is `packaging/desktop/` (Tauri 2), the VS Code extension `extensions/vscode/`.
