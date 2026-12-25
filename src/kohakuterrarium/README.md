# kohakuterrarium package

Root package for the KohakuTerrarium agent framework.

## Top-Level Files

- `__init__.py`: public exports (`Agent`, `Studio`, `Terrarium`, `Creature`,
  `TurnResult` + turn events, `tool`, `errors`, `validate`), version info
- `__main__.py`: CLI entry point (`python -m kohakuterrarium ...`)
- `__briefcase__.py`: Briefcase desktop-app bootstrap
- `errors.py`: typed exception hierarchy (`KTError` base; imports nothing from the framework)
- `validate.py`: pre-flight validation (`config` / `llm` / `creature` / `ping`; `kt doctor` wraps it)
- `doors.py`: where every console command begins; needs only the standard library, and says what is missing when an install is not whole

## Runtime hierarchy

- `core/` owns the creature/agent runtime: controller, executor, events,
  conversation, tools, triggers, sub-agents, plugins, compact, and session state.
- `terrarium/` owns the no-LLM graph runtime for running creatures: topology,
  channels, lifecycle, output wiring, hot-plug, engine events, and session attach.
- `studio/` owns management concerns above the engine: catalog, identity,
  active sessions, saved-session persistence, attach policies, and editor flows.
- `api/`, `cli/`, the web dashboard, and desktop app are adapters over
  Studio/Terrarium plus launch/UI glue.

## Subpackages

Each has a README of its own.

### One creature

| Package | Purpose |
| --- | --- |
| `core/` | the agent: events, controller, turns, conversation, tools, jobs, compaction, waiting for a model service |
| `bootstrap/` | builds the parts of an agent from its config |
| `modules/` | what an extension implements: input, output, tool, trigger, sub-agent, user command, plugin, chat app |
| `builtins/`       | Built-in tools, sub-agents, inputs, outputs, TUI, rich-CLI, user commands                     |
| `builtin_skills/` | the texts about built-in tools and sub-agents that a model reads on demand |
| `skills/` | skills of the user, the project and packages: finding, choosing, showing them to the model |
| `llm/` | model services: providers, presets, profiles, prices, keys, retries |
| `parsing/` | tool calls and commands in the text of a model that has no native tool calls |
| `prompt/` | the system prompt, from sections that are there only when their subject is |
| `commands/` | framework commands of creatures with a text format (`info`, `read`, `jobs`, `wait`) |
| `mcp/` | MCP servers a creature uses, reached through meta-tools |

### Screens

| Package | Purpose |
| --- | --- |
| `browser/` | the browser of a creature, and the kept one whose logins an account's creatures share |
| `computer/` | the desktops a creature works at: Linux, Windows, Android |
| `screen/` | a desktop or browser shown to the user live, and who has mouse and keyboard |

### Several creatures and machines

| Package | Purpose |
| --- | --- |
| `terrarium/` | the engine: graphs, channels, output wiring, `group_*` tools, Drives, `TerrariumService` |
| `laboratory/` | the network between a host and its workers, and the node process beside the web server |
| `session/` | saved sessions (`.kohakutr`): store, history, resume, search |

### Managing KT

| Package | Purpose |
| --- | --- |
| `studio/` | what every surface shares: catalog, identity, sessions, persistence, editors, Gems, symbionts |
| `packages/` | installing, finding and reading packages; the marketplace |
| `package_check/` | whether a package, creature or recipe can be used, by file and line |
| `looks/` | which figure stands for a creature |
| `stickers/` | sticker packs: reading them, finding one by a mood |

### Ways in

| Package | Purpose |
| --- | --- |
| `api/` | the server: HTTP, WebSocket, accounts, use from other devices |
| `cli/` | the `kt` command |
| `serving/`        | Web/desktop launch helpers + process-metrics aggregator                                       |
| `launcher/` | the start of the packaged app, its releases side by side, updates |
| `mcp_server/` | KT as an MCP server (`kt mcp-serve`) |
| `external/` | agents outside KT that take part in a session |
| `link/` | `kt-link`, the command those agents use |
| `compose/` | the composition algebra (`>>`, `&`, `\|`, `*`) for user code |

### Below everything

| Package | Purpose |
| --- | --- |
| `utils/` | logging, files, processes, paths and other helpers |
| `testing/` | a scripted model, recorders and builders for tests |

## Dependency flow

```text
api/, cli/, frontend, desktop
          |
          v
       studio/          serving/ (launch glue + process metrics)
          |
          v
      terrarium/
          |
          v
bootstrap/ + builtins/ + modules/
          |
          v
        core/
          |
          v
parsing/ + prompt/ + llm/ + session/ + mcp/ + utils/
```

Key principles:

- `utils/` is a leaf: imported by everything, imports nothing from the framework.
- `modules/` defines protocols/base classes and stays implementation-light.
- `core/` must never import `terrarium/`, `studio/`, `api/`, or `cli/`.
- `terrarium/` may import `core/` and bootstrap/builtin factories; it does not make decisions or call LLMs itself.
- `studio/` sits above `terrarium/` and centralizes user-facing management policies.
- `api/` and `cli/` are top-layer adapters; they should delegate management work to `studio/` and runtime work to `terrarium/`.
- Zero runtime import cycles are verified via `scripts/dep_graph.py` and `tests/unit/test_dep_graph_lint.py`.

## See also

- `docs/en/concepts/studio.md`: Studio management layer.
- `docs/en/concepts/multi-agent/terrarium.md`: Terrarium runtime model.
- `docs/en/guides/programmatic-usage.md`: public Python embedding surface.
