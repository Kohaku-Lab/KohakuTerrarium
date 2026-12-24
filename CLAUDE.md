# KohakuTerrarium

A universal agent framework for building any type of fully self-driven agent system.

## Project Overview

KohakuTerrarium is a Python framework that enables building any kind of agent system - from SWE agents like Claude Code to conversational bots like Neuro-sama to autonomous monitoring systems. The name "Terrarium" reflects how the framework allows you to build different self-contained agent ecosystems.

## Code Conventions

### File Organization
- Source code: `src/kohakuterrarium/`
- Frontend (Vue 3): `src/kohakuterrarium-frontend/`
- Creature templates: `creatures/`
- Terrarium templates: `terrariums/`
- Examples: `examples/` (agent-apps, terrariums, plugins, code)
- Documentation: `docs/` (en, zh-CN, zh-TW)
- File size is capped by AST statements (imports and docstrings excluded): over 500 warns, keep it only for one large coherent unit; over 1000 fails (`tests/unit/test_file_sizes.py`)
- Highly modularized - one responsibility per module; a family of files sharing a prefix is a sub-package with the prefix dropped, and a class too large for one file is a pseudo-class package (mixins per concern, each owning its state via `_init_<part>_state()`, assembled in one module; see `session/store/README.md` and `core/agent/README.md`)

### Coding style rules

Comment + code + docstring are all for **WHAT**. *How* and *why* live in docs
(`plans/`, `docs/`) — not in the source.

1. NO memo/noting/editorial comments (existing code may still violate this; new code must not)
2. A comment says what the code itself cannot say clearly
3. A docstring says what the class or function is *for*, so a reader can place it
4. Soft limits: inline comment blocks ≤ 2 lines, docstrings ≤ 14 lines.
   Not hard rules — exceeding one needs a reason, and "this is rationale"
   is not one (move it to a doc).

A local `PostToolUse` hook flags violations after each Python edit:
`.claude/hooks/comment_density.py`, wired in `.claude/settings.json`. Both live
under the gitignored `.claude/`, so the hook is **per-developer, not team-wide** —
a fresh clone will not have it. To adopt it, copy those two files, or run
`python .claude/hooks/comment_density.py` over a file with
`{"tool_input":{"file_path":"<abs path>"}}` on stdin. It only ever advises;
it exits 0 and blocks nothing.

### Import Rules
1. No imports inside functions (except optional dep and lazy import to avoid long init time)
2. Import grouping order:
   - Built-in modules
   - Third-party packages
   - KohakuTerrarium modules
3. Import ordering within groups:
   - `import` statements before `from` imports
   - Shorter paths before longer paths (by dot count)
   - Alphabetical order (a-z)

### Python Style
- Target: Python 3.10+ (CI runs 3.12 through 3.14)
- Use modern type hints: `list`, `tuple`, `dict`, `X | None` (NOT `List`, `Tuple`, `Dict`, `Optional`, `Union`)
- Prefer `match-case` over deeply nested `if-elif-else`
- Full asyncio throughout (mark sync modules as "require blocking" or "can be to_thread")
- Practical dependencies allowed (pydantic, httpx, rich, etc.)

### Frontend Style
- Vue 3 + Vite, JavaScript only (no TypeScript)
- Text sizes only by role: `kt-text-body`, `-caption`, `-micro`, ... (`docs/en/dev/frontend.md`, "Sizes of text")
- Run `npm run format:check` and `npm run build` before committing

### Development Setup
- Use `uv pip install -e ".[dev]"` for editable install
- **Never use `sys.path.insert` hacks** in examples or tests - always rely on proper package install
- Examples and tests should import from `kohakuterrarium.*` directly

### Logging (No print!)
- **Avoid naive `print()` in library code** - use structured logging
- Use custom logger based on `logging` module (NOT loguru)
- Format: `[HH:MM:SS] [module.name] [LEVEL] message`
- Color coding: DEBUG=gray, INFO=green, WARNING=yellow, ERROR=red
- **Avoid reserved LogRecord attributes** in extra kwargs: `name`, `msg`, `args`, `levelname`, `levelno`, `pathname`, `filename`, `module`, `lineno`, `funcName`, `created`, `msecs`, `relativeCreated`, `thread`, `threadName`, `process`, `processName`, `message`
- Exception: Test suites (`tests/`) can use simpler output

### Post-impl tasks
1. Verify all your impl follow the rules (ESPECIALLY in-function import!)
2. `black src/ tests/` and `ruff check src/ tests/`
3. Ensure new stuff has corresponding tests in the right tier (see "Test
   suite" below): the journey that uses it is extended first; a unit test
   only for cases a journey cannot reach
4. Logically separated git commits and push (user may explicitly say "draft"; if so, don't push)

### Audit loop (multi-step impl work: REQUIRED)

For any task larger than a one-file change, do NOT stop at "tests
pass." Run this loop until it converges:

1. **Implement** the slice.
2. **Extend the journey** that uses what you changed. Add a unit test
   only for cases the journey cannot reach, and name the fault each one
   catches.
3. **Run the affected tests** once the slice is finished: the journeys
   and unit tests of what changed, frontend vitest included. The whole
   suite is for a merge or a push. Lint too (`black`, `ruff`,
   `prettier`).
4. **Audit** the diff with a critical eye, in three categories:
   - **Clear bugs:** typos, wrong field names, off-by-ones,
     `await` missing on async calls, dead branches.
   - **Integrity bugs:** invariants you broke: state that's
     supposed to be in sync now drifts, two writers race a single
     dict, a cache outlives the thing it caches.
   - **Behavior bugs:** the code does what's typed but the wrong
     thing for the spec: wrong default, silently-swallowed
     error, condition gates the wrong branch.
5. **If you find any bug the tests didn't catch:** first augment
   the test so it *would* have caught it, confirm the augmented
   test fails on the unfixed code, then fix the bug. Tests that
   miss real bugs are evidence the test suite is the bug; patching
   tests first prevents the same blind spot next time.
6. **Loop** to step 3. Stop only when the audit finds nothing AND
   every test is green.

This loop is the difference between "I wrote code and tests passed"
and "I delivered working code." Treat the loop as part of the
definition-of-done, not optional polish.

### Test suite (three tiers)

`tests/README.md` is the full spec; the summary:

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

Not allowed in a new test: asserting private names (`obj._x`), asserting that a
stand-in was called, shape checks alone, the words of a text, real waiting time.
A refactor that forces a test to change shows that the test checked the code and
not the behaviour: rewrite it against the behaviour, or delete it.

Tier discipline: **behavior asserts, not shape asserts** (every mutation
test observes the side effect); **real collaborators, not mocks** (the
only seam is the LLM: `kohakuterrarium.testing.llm.ScriptedLLM`, wired by
`kohakuterrarium.testing.llm_seam`. `tests/conftest.py` applies it to every
test: all provider factories in `LLM_FACTORY_TARGETS` return `ScriptedLLM`,
constructing a real provider raises, non-loopback network is blocked, and
HOME / CODEX_HOME / KT_CONFIG_DIR are tmp. Inject `llm=` where you can;
tests that build provider classes against fake transports opt out with
`@pytest.mark.real_llm_provider` or a scoped `with real_llm_providers():`);
**a further step of the same story goes into its journey**, a different
story is a test of its own.

Unit + integration run in CI on the OS × Python matrix described under
"CI Matrix", e2e in two Linux jobs. Locally, run the e2e files of what you
changed; before shipping a change of the multi-node / Studio / serving stack,
the whole tier.

## Core Architecture Concepts (CRITICAL)

### The four-layer hierarchy

```
User <-> Studio (management framework)
              |
              v  catalog / identity / sessions / persistence / editors / attach
         +-----------+
         | Terrarium |  <-- runtime engine: graph topology, channels,
         +-----------+      hot-plug, output wiring, session bookkeeping.
              |             No LLM, no reasoning loop. Owns structure.
              v
         | creature | creature | ... |  <-- the agent framework runs here
              |
              v
         | controller + LLM + tools + triggers + sub-agents + plugins + I/O |
```

**Studio** (`src/kohakuterrarium/studio/`): the management framework above the
engine. Six namespaces: `catalog`, `identity`, `sessions`, `persistence`,
`editors`, `attach`. The web dashboard, desktop app, and `kt` CLI are all
adapters over Studio. Studio is *not* a UI; it's the shared Python surface UIs
delegate to.

**Terrarium** (`src/kohakuterrarium/terrarium/engine/engine.py`): the runtime engine
that hosts every running creature in the process. It runs no LLM and has no
reasoning loop; those live in the creatures it hosts. What it owns is
*structure*: which creatures share a connected component, which channels
exist between them, where each turn-end output is delivered, which session
store backs which graph, and the bookkeeping that follows when the topology
changes (auto-merge / auto-split, session lineage). One engine per process;
multiple disconnected graphs may coexist inside it.

**Creature**: dual concept. (1) Config: a folder with `agent.yaml` +
`system.md` defining an agent. (2) Runtime: a `Creature` handle
(`terrarium/creature/host.py`) wrapping a live `Agent` with engine-side
metadata (`graph_id`, `is_privileged`, `listen_channels`, `send_channels`,
`parent_creature_id`). Same agent config can run privileged in one terrarium
and unprivileged in another. Sub-agents inside a creature are VERTICAL
hierarchy (internal delegation, invisible to outside).

**Privileged node**: a creature that may change its whole graph with the
[group tools](#privileged-tools-and-the-group_-surface), except other privileged
nodes; an ordinary creature changes only the team below it. A creature the user
adds (web, CLI, API, `add_creature` without a parent) is privileged; one spawned
by a creature is NOT and gets a limited budget; a recipe states it with `root:`
or `privileged: true`, and its other members are ordinary. There is no "root"
beyond that: `root:` only makes a privileged node with the user-facing wiring.

**Two composition levels (never mix them):**
- VERTICAL (inside creature): controller → sub-agents (private, hierarchical)
- HORIZONTAL (terrarium graph): creature ↔ creature via channels (peer, opaque)

### Dynamic graph + session interaction

Topology can change at runtime. The engine keeps it consistent:
- Add a creature → joins a specific graph (default: fresh singleton).
- Remove a creature → may auto-split the graph if it was a bridge.
- Connect across graphs → auto-merge graphs, union environments, merge
  session stores into one (with `parent_session_ids` recording lineage).
- Disconnect / remove channel → may auto-split, allocate fresh environments
  per side, duplicate session store into each side.
- Each graph has one session store. Resume brings back the creatures, configs,
  channels and wiring the session was saved with (the live graph manifest in its
  metadata), not the recipe file as it is now; lineage metadata
  (`parent_session_ids`, `merged_at`, `split_at`) survives too.

### Privileged tools and the `group_*` surface

Every creature has `send_channel`, `group_send`, `group_status`,
`group_add_node`, `group_remove_node`, `group_control_node` (start, stop, pause,
resume, kill), `group_channel` and `group_wire`. The flag decides on what they act,
not which exist:

- An ordinary creature acts on its own team: itself, the creatures it spawned
  and the ones they spawned (`terrarium/graph/ownership.py`).
- A privileged one acts on the whole graph, but does not remove, stop, pause or
  kill another privileged one; only the user does.
- Every rule is a function in `terrarium/tools/permission.py`; a tool never
  decides by itself.
- How far a team may grow (`terrarium/spawn/budget.py`): a creature of the first
  generation may have `spawn.first` (default 16) living creatures below it, each
  further generation `spawn.ratio` (default 0.5) times as many: 16, 8, 4, 2, 1, 0;
  at 0 there is no `group_add_node`. A privileged creature has no limit;
  `spawn.limit` sets the number of one creature.
- `group_add_node` with `machine` starts the child on a connected worker, never on the
  host for a creature of a worker (`terrarium/tools/spawn_elsewhere.py`). The host checks
  the rules and counts the creatures of all machines (`terrarium/multi_node/group/spawns.py`).
- A channel has a creator and may be closed. A removed creature's children and
  channels go to its creator.

Mutations go through topology pure functions (`terrarium/graph/topology.py`) →
environment updates → session coordination → emit `EngineEvent`. Creator,
generation, spawn limits, channel owner, closed and `max_creatures` live in the live graph
manifest and survive resume, merge and split.

### Channels are broadcast-only at the graph layer

All terrarium graph channels are broadcast: every listener receives every
send. The `type:` field in older `terrarium.yaml` channel declarations is
ignored at the engine layer; new configs should omit it. The
`SubAgentChannel` queue primitive in `core/channel.py` still exists but is
internal to creature ↔ sub-agent plumbing, not user-facing.

### Built-in plugins (cross-cutting concerns are NOT framework features)

Four cross-cutting concerns ship as ordinary plugins, not framework code:
- `sandbox`: capability gating (filesystem / network / subprocess)
- `budget`: turn / tool-call / walltime accounting
- `permgate`: interactive user approval for tool calls
- `compact.auto`: trigger context compaction on high token use

The framework's tool executor knows nothing about any of these. They use
`pre_tool_execute` + `runtime_services` hooks like any other plugin. This
is the canonical example of where the framework / plugin boundary lives:
security, resource limits, and user gating are all *cross-cutting policies*,
not framework features. When designing new functionality, ask first whether
it could be a plugin instead; usually it should.

### Python API surface (post-2.0 redesign)

The programmatic entry points (see `examples/code/`):
- `await Agent.build(config, llm=, tools=, strict=True, …)`: canonical
  constructor; accepts a path, `@pkg/...` ref, or `AgentConfig`.
- Typed turns: `await agent.run(msg)` returns a `TurnResult`;
  `agent.run_stream(msg)` yields typed events (`TextChunk` / `Activity` /
  `TurnEnded`). The autonomous input-driven main loop is `run_forever()`;
  `run()` is no longer the loop.
- Strict-by-default typed errors: everything derives from
  `kohakuterrarium.errors.KTError` (subclasses also inherit the builtin
  exception the failure historically raised).
- Engine-owned sessions: `Terrarium(session_dir=...)` turns on autosession
  (one store per graph); `add_creature(session=...)` takes a path / `True` /
  `False` / `SessionStore`, so there is no manual store + attach ceremony.
- `@kohakuterrarium.tool` (`kt.tool`) wraps a plain function into a tool;
  pass instances via `tools=` to `Agent.build` / `add_creature`.
- `kohakuterrarium.packages` is a lazy public façade: `packages.ensure()`
  is the idempotent install, plus resolve / list / manifest helpers.
- Pre-flight validation: `kohakuterrarium.validate` (`config` / `llm` /
  `creature` / `ping`) raises typed errors loudly; `kt doctor` is the CLI
  wrapper over the same functions.

## Architecture Overview

### Key Design Principle: Controller as Orchestrator

**The controller's role is to dispatch tasks, not to do heavy work itself.**

- Controller outputs should be SHORT: tool calls, sub-agent dispatches, status updates
- Long work goes to sub-agents; their results come back to the controller, which gives the user the answer
- This keeps controller lightweight, fast, and focused on decision-making

### Five Major Systems
1. **Input** - Explicit input that triggers the agent (user request, ASR, group chat message)
2. **Trigger** - Automatic system that triggers agent (timers, events, conditions, composites)
3. **Controller** - Main LLM that **orchestrates** - dispatches tasks, makes decisions
4. **Tool Calling** - Background execution of tools/sub-agents (non-blocking)
5. **Output** - Final output routing (stdout, file, TTS stream, API)

### Unified Event Model

Everything flows through `TriggerEvent` (defined in `core/events.py`):
- Input completion → TriggerEvent
- Timer/condition triggers → TriggerEvent
- Tool completion → TriggerEvent
- Sub-agent output → TriggerEvent

Stackable events can be batched when occurring simultaneously.

### Key Concepts
- **Sub-agents**: Nested agents with own controller + tools
  - Their result goes to the parent controller, never directly to the user
- **Skills**: Procedural knowledge ("how to do something")
- **Tools**: Executable functions with documentation ("how to call, what happens")
- **First-citizen memory**: Folder with txt/md files, read-write (some can be protected)
- **Plugins**: Hook-based extension layer (pre/post around tool calls, LLM calls, sub-agent runs, etc.)

### Tool Execution Modes
1. **Direct/Blocking**: Complete all jobs, return results
2. **Background**: Periodic status updates, context refresh
3. **Stateful**: Multi-turn interaction (like Python generators with yield)

## Configuration Format

- **JSON/YAML/TOML**: Overall setup (controller, input, trigger, tools, output modules)
- **Markdown**: System prompts with Jinja-like templating
- **Call syntax**: Configurable format (short, easy to parse, state-machine friendly)

## Project Structure

```
src/kohakuterrarium/
├── core/                     # Runtime engine
│   ├── agent/                # Agent pseudo-class package (see agent/README.md):
│   │                         #   assembly.py builds Agent from mixins; __init__ is a lazy
│   │                         #   facade. construct, extensions, startup, session, lifecycle,
│   │                         #   model, workspace, mcp + turn/ (run, drive, interrupt,
│   │                         #   event_loop, handlers, mid_turn, input, pre_dispatch,
│   │                         #   budget_recovery), prompt/ (mixin, change, tools), tools/ (dispatch, gate, ...),
│   │                         #   history/ (messages, message_history, selection, compact)
│   ├── turn.py               # TurnResult / TextChunk / Activity / TurnEnded: typed turn events
│   ├── controller/           # Controller: LLM conversation loop + event queue
│   │                         #   (controller, context, messages, metrics, plugins, recovery)
│   ├── conversation/         # Context management (multimodal aware): conversation, elide,
│   │                         #   sanitize, snapshot, branch, continuation, pinned, ...
│   ├── compact/              # Non-blocking context compaction (manager = when, round = one from
│   │                         #   start to end, window, splice, writing, branch; see README.md)
│   ├── config/               # load (parsing), types (AgentConfig, ...), merge, serde, resolve
│   ├── jobs/                 # Background job runner: executor, job, label,
│   │                         #   backgroundify (mid-flight direct→background promotion)
│   ├── tools/                # Tool-call plumbing: dispatch, output (normalization),
│   │                         #   gate, native_validation, provider_tools, execution_context
│   ├── constants.py          # Shared constants
│   ├── channel.py            # Channel primitives (SubAgentChannel, AgentChannel)
│   ├── events.py             # TriggerEvent + related event types
│   ├── budget.py             # Shared budget primitives for agent / sub-agent loops
│   ├── metrics_hook.py       # Process-wide metrics observation hook
│   ├── loader.py             # Custom module loading from paths
│   ├── output_wiring.py      # Turn-end output wiring hook (routes to creature sinks)
│   ├── registry.py           # Per-agent module registration
│   ├── scratchpad.py         # Agent scratchpad state
│   ├── session.py            # Session reference (keyed shared state)
│   ├── environment.py        # Environment isolation for multi-agent
│   ├── termination.py        # Termination conditions
│   └── trigger_manager.py    # Runtime trigger management
│
├── bootstrap/                # Agent initialization factories
│   ├── agent_init.py         # Component initialization (AgentInitMixin)
│   ├── llm.py                # LLM provider creation
│   ├── tools.py              # Tool loading and registration
│   ├── triggers.py           # Trigger module creation
│   ├── subagents.py          # Sub-agent config loading
│   ├── io.py                 # Input/output module creation
│   └── plugins.py            # Plugin manager initialization
│
├── cli/                      # `kt` entry-point subcommands
│   ├── __init__.py           # main(): argparse + dispatch (+ _aliases, _config_layers,
│   │                         #   _aio_entrypoint)
│   ├── run.py                # kt run               : creature / recipe execution via the engine
│   ├── resume.py             # kt resume            : session resumption
│   ├── serve.py              # kt serve             : web API + frontend
│   ├── doctor.py             # kt doctor            : pre-flight env + config validation
│   ├── auth.py               # kt login             : provider authentication
│   ├── config/               # kt config            : settings (LLM profiles, MCP registry,
│   │                         #   defaults, …) (config, prompts)
│   ├── identity/             # settings backends (llm / keys / mcp / codex / settings / backend)
│   ├── extension/            # kt extension         : plugin/extension management
│   ├── memory.py             # kt embedding / search: session memory
│   ├── model.py              # kt model             : profile management
│   ├── packages.py           # kt list/info/install/uninstall/edit
│   ├── marketplace.py        # kt marketplace list/add/remove/refresh/search/info
│   ├── admin/                # admin-token / user administration (admin, qr)
│   ├── service.py            # multi-node service runner (+ lab_client.py)
│   ├── self_update.py        # launcher-managed self-update
│   └── version.py            # kt version
│
├── modules/                  # Plugin API for devs (extension protocols)
│   ├── input/                # Produces TriggerEvent(type="user_input")
│   ├── trigger/              # Produces TriggerEvent(type=...)
│   ├── tool/                 # On complete → TriggerEvent(type="tool_complete");
│   │                         #   function.py = @kohakuterrarium.tool function adapter
│   │                         #   doc_mode.py = brief / standard / full tier resolution
│   ├── output/               # State-machine router + output modules
│   │                         #   router/ (router, state, parsing, multi, interactive, widgets),
│   │                         #   widgets/ (service, legacy)
│   ├── subagent/             # Sub-agent lifecycle management
│   │   │                     #   (see subagent/README.md)
│   │   ├── base.py           # SubAgent: one run, on a Controller and an Executor of its own
│   │   ├── manager.py        # SubAgentManager (spawn, stop, settle)
│   │   ├── calls.py          # its tool calls; executor.py runs them in the creature's place
│   │   ├── record.py         # the run in the session; result.py: SubAgentResult
│   │   ├── live.py           # LiveChildrenMixin: read / message running sub-agents
│   │   └── config.py         # SubAgentConfig dataclass
│   ├── user_command/         # User slash command protocol
│   └── plugin/               # Plugin protocol: pre/post hooks + callbacks
│       ├── base.py           # BasePlugin, PluginContext, PluginBlockError
│       └── manager/          # manager.py = PluginManager (hooks run linearly by priority),
│                             #   commands.py = plugin command registration
│
├── builtins/                 # Built-in implementations
│   ├── tool_catalog.py       # Global builtin tool lookup (deferred loaders)
│   ├── subagent_catalog.py   # Global builtin sub-agent lookup
│   ├── plugin_catalog.py     # Global builtin plugin lookup
│   ├── tools/                # ~30 general tool classes, families as sub-packages:
│   │                         # files/ (read, write, edit, multi_edit, glob, grep, tree),
│   │                         # bash/, notebook/ (read, edit), web/ (fetch, search),
│   │                         # media/ (image_gen, video_gen), canvas/ (pages, docs, code, images),
│   │                         # ask/ (questions and work handed in to the user);
│   │                         # singles: python, info, scratchpad_tool,
│   │                         # send_message, stop_task, search_history, skill, …
│   │                         #: group_* terrarium tools live in terrarium/tools/
│   ├── subagents/            # Built-in sub-agent configs
│   │                         # (critic, explore, fork, summarize,
│   │                         #  memory_read, memory_write)
│   ├── plugins/              # Built-in plugins (sandbox, budget, permgate, compact, persistent, ...)
│   ├── inputs/               # cli, none
│   ├── outputs/              # stdout, tts, none
│   ├── user_commands/        # Slash commands (branch, channels, clear, compact, edit,
│   │                         # env, exit, fork, help, jobs, model, module, plugin,
│   │                         # regen, registry, scratchpad, …)
│   ├── command_words/        # What those commands say, in the six languages of the web page
│   ├── cli_rich/             # Rich-based CLI UI (default `kt run` frontend)
│   │                         #: app/ (RichCLIApp + output, multi, pickers, drive parts), runtime,
│   │                         #   input, output, composer, completer, live_region, blocks/,
│   │                         #   dialogs/ (settings/, drive/, module_picker/, ...)
│   └── tui/                  # Textual-based alternative TUI
│       ├── app.py            # AgentTUI Textual app
│       ├── input.py          # TUIInput module
│       ├── output.py         # TUIOutput module
│       ├── session.py        # TUISession shared state
│       └── widgets/          # Widget subpackage (blocks, messages, panels, input, modals)
│
├── builtin_skills/           # Markdown skill manifests for on-demand tool/subagent docs
│   ├── tools/                # One .md per built-in tool
│   └── subagents/            # One .md per built-in sub-agent
│
├── llm/                      # LLM abstraction
│   ├── base.py               # LLMProvider protocol
│   ├── message.py            # Message types (multimodal-aware ContentPart, etc.)
│   ├── litellm_provider.py   # LiteLLM provider (optional dep)
│   ├── deferred_provider.py  # Placeholder provider for "no model configured yet"
│   ├── openai/               # OpenAI-compatible provider (also OpenRouter):
│   │                         #   provider, helpers, sanitize, tool_calls, ws
│   ├── anthropic/            # Native Anthropic Messages API provider (official SDK):
│   │                         #   provider, format, pairing, cache, images
│   ├── codex/                # Codex OAuth provider (ChatGPT-subscription):
│   │                         #   provider, ws, stream, auth, format, rate_limits,
│   │                         #   web_search, presets, claims, image/{budget,gen}
│   ├── grok/                 # Grok subscription provider + xAI image/video clients
│   ├── responses/            # Responses-API transport shared by openai + codex:
│   │                         #   ws (previous_response_id continuation), ws_options,
│   │                         #   ws_recovery, reasoning, tools
│   ├── stream/               # Streaming-turn helpers: segments, tool_progress, replay
│   ├── recovery/             # errors, context_repair, request_budget, status
│   ├── media/                # Image preparation, media references, artifact resolution
│   ├── tools/                # Native tool schema builders (build) + schemas
│   ├── presets/              # 50+ model presets (catalog, pure data), aliases,
│   │                         #   groups, packages, store
│   └── profiles/             # resolve (profile resolution), types (LLMBackend /
│                             #   LLMPreset / LLMProfile), variations, backends,
│                             #   backend_registry, api_keys
│
├── prompt/                   # Prompt assembly and templating
│   ├── aggregator.py         # Gated composition of every framework section
│   ├── sections.py           # Section: one keyed part of a prompt, compose()
│   ├── framework_hints.py    # Six canonical, overrideable prose blocks
│   ├── loader.py             # Loads prompt files / inline strings
│   ├── tool_contributions.py # Tool-supplied prompt guidance fragments
│   ├── skill_loader.py       # On-demand built-in skill loading
│   └── template.py           # Jinja-like templating
│
├── parsing/                  # Stream parsing (state machine over LLM output)
│   ├── state_machine.py      # StreamParser: extracts tool calls / commands / text
│   ├── patterns.py           # Marker regexes
│   ├── events.py             # ToolCallEvent, CommandEvent, TextEvent, …
│   └── format.py             # ToolCallFormat enum (bracket, xml)
│
├── commands/                 # Framework commands (##info##, ##read##)
│
├── session/                  # Session persistence (KohakuVault-backed)
│   ├── store/                # SessionStore pseudo-class package (see store/README.md):
│   │                         #   assembly.py + lifecycle/ events/ records/ + meta, derived, fork,
│   │                         #   identity, token_views (key/branch index, artifacts, rollup, snapshot)
│   ├── vault/                # Native KohakuVault access: handles, io, read
│   ├── occupancy/            # Session-file admission: gate, registry, family, mutation
│   ├── readonly/             # metadata, view, reader (SessionReader), candidate
│   ├── history/              # replay, paging, records, selection, raw, assistant, branch_paths
│   ├── resume/               # Resume agent/terrarium from .kohakutr: resume, async_flow, build, ...
│   ├── memory/               # SessionMemory FTS5 + vector search (index), embedding providers
│   ├── output/               # SessionOutput: captures events via OutputModule (+ activity, widgets)
│   ├── attach/               # Attach/detach a store to a live agent (agent, service, compat)
│   ├── session.py            # Async wrapper around a running agent + SessionStore
│   ├── sync.py               # Event mirroring across the Laboratory layer
│   ├── run_state.py          # Crash-tolerant run records per process boot
│   └── errors.py             # Session-level exceptions (+ migrations/)
│
├── serving/                  # Web/desktop launch glue (no service manager: Studio/Terrarium
│   │                         #   own lifecycle; AgentSession / KohakuManager are gone)
│   ├── web.py                # Static web frontend serving (`kt web`)
│   ├── desktop/              # `kt app` pywebview shell: desktop (window + server child), server
│   │                         #   (child entry), links (external links), webview_probe (Linux
│   │                         #   backend check), chrome / titlebar / attention (native chrome)
│   ├── tunnel/               # Tunnel programs for api/remote_access: owner process, cloudflared
│   │                         #   (release fingerprints, download, both addresses), ngrok
│   └── process_metrics.py    # Process-wide metrics aggregator (canonical subscriber)
│
├── terrarium/                # Terrarium runtime engine (multi-agent graphs)
│   ├── engine/               # Terrarium engine: graph/session lifecycle, add/remove
│   │                         #   creatures, connect/disconnect, subscribe, output wiring
│   │                         #   (engine, creature_add, observability) + cli/ (tui, rich,
│   │                         #   commands, tabs, output: engine launchers)
│   ├── creature/             # host (Creature: chat(), inject_input(), graph metadata),
│   │                         #   handle (CreatureHandle), ids, ops (agent-touching helpers
│   │                         #   shared with studio.sessions), host_resources
│   ├── graph/                # topology (pure-data graph/channel model + merge/split deltas),
│   │                         #   snapshot (runtime snapshot/replay), leftovers, manifest,
│   │                         #   checkpoint, identity, identity_engine, ownership (who
│   │                         #   spawned whom, whose channel)
│   ├── spawn/                # budget: how many creatures may live below one
│   ├── events.py             # EngineEvent / EventKind / EventFilter observable surface
│   ├── channels/             # Channel layer for the engine (channels) + lifecycle
│   ├── session/              # Engine-owned session persistence: autosession (session_dir),
│   │                         #   coord (merge/split across graphs), event_copy, successor,
│   │                         #   unload, observers
│   ├── recipe/               # Apply a TerrariumConfig recipe to an engine: loader, apply,
│   │                         #   lineage (who created whom), discard, identity, transaction,
│   │                         #   remote; written/ = the recipe of a live graph
│   ├── resume/               # Engine-level resume: adopt a saved session (resume, manifest,
│   │                         #   workspace)
│   ├── root.py               # assign_root: privileged-node promotion + root wiring
│   ├── runtime_prompt.py     # Keeps creature system prompts in sync with the group
│   ├── tools/                # group_* tool surface: group (registration), permission (who
│   │                         #   may do what), spawn, lifecycle, channel, send, status,
│   │                         #   wire + base, deliver, common, hooks, context
│   ├── multi_node/           # Multi-node service: service, cluster fold, routing,
│   │                         #   replication, channels, runtime_options (lab-host mode); group/ = the group tools
│   │                         #   across machines
│   ├── service/              # TerrariumService: runtime abstraction Studio depends on
│   │                         #   (service, remote via Lab APP calls, dto, wire, history,
│   │                         #   subagent, local_command, command_inventory)
│   ├── wiring/               # Output-wiring helpers (wiring) + output resolver
│   ├── drive/                # Drive runtime resource (see drive/README.md)
│   ├── observer.py           # ChannelObserver for non-destructive monitoring
│   ├── output_log.py         # Capture and log creature output
│   └── config.py             # Terrarium config loading + topology prompt
│
├── studio/                   # Management framework above the engine (see studio/README.md)
│   ├── studio.py             # Studio facade: catalog / identity / sessions / persistence /
│   │                         #   editors / attach namespaces
│   ├── catalog/  identity/   # packages (+ packages/), creatures, modules; settings, API keys,
│   │                         #   llm/, codex/, grok/, mcp/, drive_settings/
│   ├── sessions/             # live sessions: creature/ (chat, command, ctl, model, ...),
│   │                         #   drives/, memory/, cluster/, lifecycle, registry, topology
│   ├── persistence/          # saved sessions: store, fork, history, resume, artifacts, viewer
│   ├── editors/              # creature / module editing: codegen/, workspace/, yaml/, CRUD
│   ├── attach/               # attach policies, I/O streams, pty/, workspace/
│   ├── node/                 # what runs where the creature lives; code that touches an engine
│   ├── manage/               # the operations (kt_look, kt_start, kt_send, ...) and news of
│   │                         #   whoever manages a whole KT: gems/ and symbionts/; know/ = the
│   │                         #   documentation and every group of settings, for their user
│   ├── gems/                 # Gems: creatures that wake by themselves and look after KT
│   └── symbionts/            # agents outside KT that manage it through kt-link
│
├── stickers/                 # sticker packs: reading, finding one by a mood, KT's own to download
│
├── link/                     # client of kt-link: an outside agent joins a session or KT
│
├── laboratory/               # Network layer between a host and its workers (see README.md):
│   │                         #   node/ (HostNode: engine, service and workers of one host),
│   │                         #   adapters/, delivery/, _internal/ (transport, host, client, door)
│
├── api/                      # FastAPI HTTP API (in-package)
│   ├── app.py                # FastAPI factory + middleware
│   ├── lifespan.py           # What a server starts and stops, one path for every mode
│   ├── node.py               # make_node(): the HostNode of one account or of the server
│   ├── main.py               # CLI entry point (default port 8001)
│   ├── deps.py               # Dependency injection (the service of the caller's account)
│   ├── schemas.py            # Pydantic request/response models
│   ├── routes/               # REST endpoints grouped by Studio namespace (catalog/,
│   │                         #   identity/, sessions_v2/, persistence/, attach/, plus
│   │                         #   app_update, health, metrics, runtime_graph, lab_*)
│   ├── remote_access/        # Use from other devices: guarded entrance port, QR pairing,
│   │                         #   self-check, ways in (see remote_access/README.md)
│   ├── ws/                   # WebSocket handlers (io, files, logs, daemon_logs,
│   │                         #   observer, pty, runtime_graph, trace, memory_build)
│   └── auth/                 # Four-layer auth: capabilities, L2 host token
│                             # middleware, L3 admin Depends, L4 user accounts +
│                             # one HostNode each (scopes.py), worker tokens.
│                             # Strictly API-server-scoped; nothing
│                             # below api/ imports from here (dep-graph guard).
│
├── compose/                  # Pythonic agent-composition algebra
│   ├── core.py               # BaseRunnable + Sequence/Product/Fallback/Retry/Router
│   ├── form.py               # Typed answers of .returns()
│   ├── record.py             # .trace(): the record of a run
│   └── agent.py              # AgentRunnable, AgentFactory (engine-backed)
│   # Operators: a >> b (sequence), a & b (parallel), a | b (fallback), a * N (retry)
│   # Imported by user code only: nothing inside the framework imports it.
│
├── screen/                   # A creature's desktop or browser, live for the user: control
│                             #   (who has it), steps (what goes on), panel, source protocol
│
├── mcp/                      # Model Context Protocol client integration
│   ├── client.py             # MCPClientManager, MCPServerConfig, MCPServerInfo
│   └── tools.py              # Six meta-tools: mcp_list / mcp_call / mcp_{list_resources,read_resource,connect,disconnect}
│   # MCP tools are NOT injected into the agent's tool list: the agent calls them
│   # via the meta-tools, keeping the system prompt small even with many MCP servers.
│
├── testing/                  # Test infrastructure
│   ├── llm.py                # ScriptedLLM: deterministic mock (+ fake_llm_provider.py)
│   ├── output.py             # OutputRecorder: capture for assertions
│   ├── events.py             # EventRecorder: timing assertions
│   ├── agent.py              # TestAgentBuilder: test harness
│   └── terrarium.py          # Engine test helpers (+ subprocess_seam.py)
│
├── utils/                    # Shared utilities (logging, async helpers, config_dir,
│                             #   mobile_sandbox) + file/ (guard, ignore, lock, walk, path),
│                             #   install/ (what a KT says that is not whole)
│
├── packages/                 # Package install / resolve / git-backend / marketplace
│   ├── __init__.py           # Lazy public façade (PEP 562): packages.ensure(),
│   │                         #   install / resolve / list re-exports for user code
│   ├── install.py            # install / update / uninstall + ensure() idempotent install
│   ├── manifest.py           # kohaku.yaml parsing + python_dependencies installer
│   ├── locations.py          # packages_dir() (honours KT_CONFIG_DIR) + .link helpers
│   ├── resolve.py            # @<pkg>/<sub/path> → absolute Path (installed packages)
│   ├── slots/                # Extra manifest slots (skills / commands / prompts)
│   ├── walk.py               # list_packages (installed scan)
│   ├── git_backend.py        # native git + dulwich fallback (Android)
│   └── marketplace/          # TerrariumMarket resolver (fetch + cache + search);
│                             #   types.py = frozen dataclasses + typed errors
├── launcher/                 # Runtime manager for packaged apps: versioned release trees +
│                             # self-update.  `sidecar.py` is the headless entry the Tauri
│                             # shell runs; `interpreter_mode.py` lets the Briefcase stub act
│                             # as `python`.  STRICT BOUNDARY: launcher/*.py imports nothing
│                             # from kohakuterrarium.<not launcher> (android.py excepted).
│                             # See plans/1.5.0-roadmap/06-app-update/ and plans/desktop-app/.
├── errors.py                 # Typed exception hierarchy: KTError base; bottom of the
│                             #   dep graph (imports nothing from kohakuterrarium)
├── validate.py               # kt.validate.config/llm/creature/ping: pre-flight checks
│                             #   that raise typed errors; `kt doctor` wraps these
├── doors.py                  # Console commands; an install that is not whole is told here
├── __briefcase__.py          # Briefcase desktop entry: delegates to launcher.main
├── app_icons/                # Icons of the apps, made by packaging/icons/make_icons.py
└── web_dist/                 # Built Vue frontend (output of `npm run build`)
```

## Major Systems

1. **Agent runtime** (`core/`): Turn-based LLM controller, async non-blocking tool execution, unified TriggerEvent queue, sub-agent dispatch.
2. **Multi-agent orchestration** (`terrarium/`): The `Terrarium` runtime engine. Channels between creatures, hot-plug with auto merge/split, the `group_*` management tools for each creature's own team, privileged nodes for the whole graph.
3. **Session persistence** (`session/`): `.kohakutr` files via KohakuVault (SQLite). Append-only event log + conversation snapshots + sub-agent capture + channel history + scratchpad. Resume via `kt resume`. Listing + search are backed by a sidecar SQLite cache at `<session_dir>/.kt-index.kvault` (`studio/persistence/session_index/`): one file open + FTS5 BM25 query for the whole list endpoint regardless of session count; incremental reconcile via `(mtime,size)` fingerprint diff so unchanged files skip the per-session SQLite open.
4. **Memory** (`session/memory/index.py` + `session/memory/embedding.py`): FTS5 + vector search over recorded events. Embedding via model2vec / sentence-transformer / API providers.
5. **HTTP API + Web dashboard** (`api/` + `src/kohakuterrarium-frontend/`): FastAPI REST + WebSocket. Vue 3 frontend served from `web_dist/`. Multi-tab chat, tool accordion, session resume.
6. **Plugin system** (`modules/plugin/`): Pre/post hooks around tool execution, LLM calls, sub-agent runs, plus fire-and-forget callbacks. `PluginBlockError` in a `pre_tool_execute` becomes the tool result. All plugins run linearly by priority.
7. **MCP integration** (`mcp/`): Stdio + HTTP transport. Tools indirected through four meta-tools instead of mirrored, which keeps the agent's prompt small.
8. **Compose algebra** (`compose/`): `>>` sequence, `&` parallel, `|` fallback, `*` retry. User-facing only; framework does not depend on it.
9. **Package system** (`packages/` + `kt install` / `kt uninstall`): Sharing creature / terrarium / plugin bundles.  Marketplace integration (`packages/marketplace/marketplace.py` + `kt marketplace …` + `/api/catalog/marketplace/*`) resolves `@<name>` install specs against [TerrariumMarket](https://github.com/Kohaku-Lab/TerrariumMarket) (default source; user-configurable list at `~/.kohakuterrarium/marketplace-sources.json`).  Cache at `~/.kohakuterrarium/marketplace/cache.json` (1h TTL, ETag-revalidated, `KT_MARKETPLACE_CACHE_TTL` overridable, `KT_MARKETPLACE_SOURCES` env override).  Frontend Settings → Extensions tab is now a two-pane Catalog view (Browse + Installed) backed by `features/catalog/store/marketplace.js` + `features/catalog/store/marketplaceApi.js`.
10. **Desktop packaging** (`packaging/desktop/`, a Tauri 2 shell): Windows / macOS installers that bundle a real interpreter, the launcher and one release tree and run the Python backend as a sidecar behind a per-launch token (`api/auth/launch_token.py`). The page talks to either shell (pywebview or Tauri) only through `platform/desktop/hostBridge.js`. `__briefcase__.py` + Briefcase remain for Android; see `packaging/desktop/README.md`.
11. **Auth** (`api/auth/`): four optional layers stacked at the API server: L1 host selection (frontend), L2 host token (middleware), L3 admin token (FastAPI Depends on config-mutating routes), L4 user accounts (sqlite + one `HostNode` per account, `api/auth/scopes.py`). Defaults to OFF; see `plans/1.5.0-roadmap/03-frontend-backend-connection/` + `docs/{en,zh-CN,zh-TW}/guides/authentication.md`.

## Auth invariant (CRITICAL)

**Auth lives entirely in `src/kohakuterrarium/api/auth/`.  Nothing
below `api/` knows about users / tokens / hosts.**  When L4 (multi-user)
is on, per-user isolation is achieved by routing each authenticated
request to the `HostNode` of its account (engine, workers, session folder);
the engine itself stays single-tenant.  CLI / TUI / `kt run` paths construct a
`Terrarium` directly and run unauthenticated; only the FastAPI server
multiplexes.

A dep-graph guard enforces `from kohakuterrarium.api.auth.*` cannot
appear outside `src/kohakuterrarium/api/`.  This isolation parallels
the launcher's strict-isolation rule.

## Plugin System

`modules/plugin/` defines two extension patterns:

- **Pre/post hooks**: wrap framework methods. Pre-hooks can transform input or block (`PluginBlockError`); post-hooks can transform output. Hooks are linear (not nested) by priority. Returning `None` keeps the value unchanged.
- **Callbacks**: fire-and-forget notifications.

Plugin context (`PluginContext`) exposes: `agent_name`, `working_dir`, `session_id`, `model`, `switch_model()`, `inject_event()`, plus plugin-scoped `get_state()` / `set_state()` persisted to the session store.

Loaded by `bootstrap/plugins.py`. Manager calls live in `core/agent/turn/handlers.py` (pre-LLM) and `core/agent/tools/dispatch.py` (pre/post tool, pre/post sub-agent).

## MCP Integration

`mcp/client.py` owns per-server `ClientSession`s for stdio and streamable-HTTP MCP servers. `MCPClientManager` is attached to `Agent._mcp_manager` when the agent config declares `mcp_servers`. The `mcp` SDK is a deferred import inside `connect()`, so frameworks without it installed start fine.

The agent does **not** see MCP tools as native tools. Instead, six meta-tools (`mcp_list`, `mcp_call`, `mcp_list_resources`, `mcp_read_resource`, `mcp_connect`, `mcp_disconnect`) route to the manager. This keeps the system prompt short regardless of how many MCP servers the user attaches, and contains MCP failures to a single tool call.

## Compose Algebra

Pythonic operators over engine-backed creatures and arbitrary callables. Lives in `compose/`:

```python
pipeline = explorer >> (planner & critic) >> writer
result = await (pipeline | fallback) * 3
```

| Op | Combinator | Semantics |
|----|------------|-----------|
| `a >> b` | `Sequence` | Run `a`, pipe output to `b`. |
| `a & b` | `Product`  | Run concurrently, return tuple. |
| `a \| b` | `Fallback` | Try `a`; on exception, run `b` with the original input. |
| `a * N`  | `Retry`    | Retry `a` up to `N` times. |

Pure async combinators with zero framework coupling beyond `terrarium/`. Nothing inside the framework imports `compose/`.

## Prompt System Design (CRITICAL - MUST FOLLOW)

### System Prompt Aggregation

Two payloads reach the model each turn: the assembled system prompt and the
native tool schemas. For a 20-callable creature the schemas are the larger half,
so prompt-size work that ignores `llm/tools/build.py` is optimizing the smaller one.

`prompt/aggregator.py` composes the prompt from **gated** sections. The rule:
**a block whose subject does not exist is not emitted.** An inapplicable block
is worse than a missing one — it teaches the model something false.

1. **Base prompt from system.md** — always. Personality and domain judgment only.
1b. **`## Presenting your answer`** — only when a plugin returns a part from
   `BasePlugin.presentation_contribution()` (inline UI while a client draws
   `kt.ui`, pages, documents and images while `canvas` is visible). Framework opening
   and closing lines around the parts; `prompt_renderers` refreshes it.
2. **`## Available Functions`** — only when `tool_format != "native"` or
   `tool_doc_mode == "full"`. Native providers already carry the inventory.
3. **`## Function Documentation`** — only for tools resolved to `full`.
4. **`## Tool guidance`** — `BaseTool.prompt_contribution()`, cache-stable order.
5. **Plugin contributions** — `modules/plugin/manager/manager.py`.
6. **`## Skills`** — byte-budgeted procedural-skill index.
7. **`## Working with the group`** / **`## Your place in the group`** (what changes with
   each channel or wire) / **`## Your team`** — injected by
   `terrarium/runtime_prompt.py` only when the creature is on channels or wires /
   shares its graph with others. A solo creature costs zero bytes for them; what the
   descriptions of the group tools say is not repeated there.
8. **`## Untrusted content`**, **`## Calling functions`** (text formats only),
   **`## Output format`** (text formats only), **`## Execution model`**.

### A Sent Prompt Stays

Once a request has gone out, its system prompt, pins and tool list stay byte for byte,
because a change would throw away the provider's cache of the whole conversation.
`core/agent/prompt/` tells what changed since as one slip beside the newest message, and
builds the prompt anew after a compaction or a clear, for another model and for
`update_system_prompt(replace=True)`. So never write
to the system message: change a section (`set_system_prompt_section`, a plugin or tool
contribution) and call `refresh_system_prompt()`; what a plugin's `get_prompt_content`
returns is compared before each request without that. A `pre_llm_call` hook adds at the end.

### Documentation tiers

`tool_doc_mode` is `brief` | `standard` (default) | `full`, overridable per tool
with `doc_mode` on a `tools:` entry. Files in `builtin_skills/` split at
`## Reference`: above it is the **usage** tier that `full` inlines, below it is
reachable only through `info`, in every mode. Plugins serve their own topics
through `info("<doc_prefix>:<topic>")` (`BasePlugin.doc_prefix` / `doc_topic`);
`ui.declarative` keeps its less common components there as `ui:<name>`.

### What Goes Where

| Content | Location |
|---------|----------|
| Agent personality / role / domain judgment | `system.md` |
| What is true about the runtime (dispatch, channels, graph) | framework blocks |
| Tool name + one-line description (≤160 chars): what it does, then a "Use it when/to …" trigger, then optionally "Not for X - use Y" | tool class, mirrored in the doc frontmatter |
| Argument tables, behavior, limits | `builtin_skills/<tool>.md` above `## Reference` |
| Output formats, edge cases, worked failures | below `## Reference` |
| A procedure for a task | a skill, not a creature prompt |

### NEVER Do These

1. **NEVER put a tool list in system.md** — it is auto-aggregated or carried as schema.
2. **NEVER put tool call syntax in system.md or a tool doc** — examples are
   generated from the active format, and native creatures get none.
3. **NEVER repeat framework semantics per tool** — `run_in_background` appears
   only on tools declaring `supports_background`; sub-agent isolation is stated
   once in `## Execution model`.
4. **NEVER hardcode a tool description** — it must equal its doc frontmatter;
   `tests/unit/test_tool_doc_shape.py` enforces that.
5. **NEVER add a framework section without asserting its gate in both
   directions** — present when true, absent when false.
6. **NEVER introduce a tool by its prohibitions** — every description and
   guidance block leads with a positive trigger ("Use it when …", "Dispatch it
   to …"). A "Not for X - use Y" clause is optional, comes last, and names one
   specific wrong use and the tool to use instead. Text that only says when a
   tool is *allowed* ("only when", "sparingly", "do not use unless") teaches
   the model that not calling it is safest.

### Budget

`tests/integration/test_prompt_budget.py` fails the build if the framework
payload for the reference creature exceeds its target, and
`tests/unit/test_tool_doc_shape.py` enforces the tier caps and the
schema ⟷ doc bijection. Design detail lives in `plans/sys-prompt-opt/`.

## Tool Execution Design (CRITICAL - MUST FOLLOW)

### Async Non-Blocking Execution

Tool execution follows this flow:
1. **During LLM streaming**: When `##tool##` block detected, start tool immediately via `asyncio.create_task()`
2. **Don't block streaming**: LLM continues outputting while tools run in background
3. **Parallel execution**: Multiple tools run simultaneously
4. **After streaming ends**: Wait for all direct tools with `asyncio.gather()`
5. **Batch results**: Combine all results into single event for controller

### NEVER Do These

1. **NEVER queue tools until LLM finishes**: start immediately when detected
2. **NEVER execute tools sequentially**: run in parallel with `gather()`
3. **NEVER block LLM output for tool execution**: they run concurrently

### Tool Execution Modes

- **Direct/Blocking**: All jobs complete before returning (default for SWE agents)
- **Background**: Periodic status updates, context refresh
- **Stateful**: Multi-turn interaction (sub-agents)

## Session System

Sessions store everything in a `.kohakutr` file (SQLite via KohakuVault):
- Conversation snapshots (raw message dicts via msgpack, preserves tool_calls)
- Append-only event log (every text chunk, tool call, trigger, token usage)
- Sub-agent conversation capture (saved before destruction)
- Channel message history
- Scratchpad state
- Plugin-scoped state (`plugin:<name>:<key>`)

Resume rebuilds the agent from config and injects the saved conversation.

Key files: `session/store/`, `session/output/output.py`, `session/resume/resume.py`, `session/history/replay.py`.

## CI Matrix

CI is defined in `.github/workflows/ci.yml`. PRs are not reviewed until CI is green on the contributor's fork. It runs on every pull request to `main`, on every push to `main`, once a day on a schedule, and by hand; a new push to a pull request cancels that pull request's older run. The jobs:

- **Matrix choice** (`plan`): `scripts/ci_matrix.py` picks the systems and Python versions of the `test` and `desktop-shell` jobs
- **Lint** (`lint`): `ruff check src/ tests/` + `black --check src/ tests/` (Python 3.13)
- **Tests** (`test`): `pytest tests/unit/` (without the two guard files below) then `pytest tests/integration/`, with kt-biome installed. Linux on Python 3.12, 3.13 and 3.14; Windows on 3.12 and 3.13 (pythonnet has no 3.14 wheel); macOS on 3.13 only for pull requests and pushes, and on 3.12, 3.13 and 3.14 in the scheduled and manual runs. Python 3.10 / 3.11 still install via `requires-python = ">=3.10"` but are supported best-effort; CI does not validate them.
- **End to end** (`test-e2e`, Linux, Python 3.13): `pytest tests/e2e/` in two jobs, one machine (with the built frontend and Chromium, `KT_TEST_REQUIRE_BROWSER=1`) and several machines (the files with `multinode` or `cross_node` in their name).
- **Browser** (`test-browser`, Linux, Python 3.13): installs `.[dev,browser-use]` plus Chromium with its system libraries (`playwright install --with-deps chromium`) and runs `pytest tests/unit/browser/ tests/integration/test_browser.py` with `KT_TEST_REQUIRE_BROWSER=1`, so a skip for want of Chromium fails the job (the `test` matrix installs no Chromium, so those tests skip there)
- **File-size guards** (`test-format-guards`, Python 3.13): `pytest tests/unit/test_file_sizes.py`
- **Dependency-graph guard** (`test-dep-graph`, Python 3.13): `pytest tests/unit/test_dep_graph_lint.py`
- **Desktop shell** (`desktop-shell`): `cargo fmt --check`, `cargo clippy` and the tests in `packaging/desktop/src-tauri/`, with and without the `source-dev` feature, on Windows, Linux x64 and Linux arm64; macOS is added except on a pull request that leaves the shell alone
- **Frontend** (`frontend-check`, Node 24): in `src/kohakuterrarium-frontend/`, `npm ci` + `npm run format:check` + `npm run test:desktop-dev` + selected vitest groups (not the whole suite) + `npm run build`, plus a check that the build output landed in `src/kohakuterrarium/web_dist/`
- **VS Code extension** (`vscode-extension-check`, Node 24): in `extensions/vscode/`, format check, tests, the package with a build of the web page in it, and a check of what it holds
- **Wheel build** (`package-check`, Python 3.13): build the frontend and the wheel, install it into a clean venv, run `--help` of `kt`, `kt app`, `kt-cli` and `kt-tui`, and `kt shims status`

Local pre-flight commands and the contribution policy are in [`CONTRIBUTING.md`](CONTRIBUTING.md).
