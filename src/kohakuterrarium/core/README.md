# core/ (Runtime and Orchestration)

The core module contains the runtime engine that powers every KohakuTerrarium
agent. All components communicate through a unified `TriggerEvent` model.

Families of files are packages with the family prefix dropped; single-file
concerns stay at the top level.

## Layout

| Path                  | Responsibility                                                                                           |
| --------------------- | -------------------------------------------------------------------------------------------------------- |
| `agent/`              | `Agent`, assembled from per-concern mixins (`assembly.py`); `turn/`, `tools/`, `history/`; see `agent/README.md` |
| `controller/`         | `controller` (`Controller`: one request to a model, from the conversation to the message of its answer), `context`, `messages`, `metrics`, `plugins`, `recovery` |
| `conversation/`       | `conversation` (`Conversation`: a line of messages and what may be done with it), `mend` (calls and answers of a saved one in pairs), `elide`, `old_pictures`, `branch`, `file_note`, `locator`, `settled_identity`, `context_snapshot`, `pinned` |
| `compact/`            | `manager` (`CompactManager`: when a compaction begins, and the one that runs), `round` (one from start to end), `window`, `splice`, `writing`; see `compact/README.md` |
| `config/`             | `load` (`load_agent_config` / `build_agent_config`), `types` (`AgentConfig`, …), `merge`, `serde`, `resolve`, `judged` (what was found out about a config, kept while its content is the same), `creature_servers` (which MCP servers a creature has, of the five places they can be in), `session_servers` (those of its whole session), `foreign/` (what of a saved config is installed on this computer) |
| `loop/`               | `host` (`Loop`: what stands around the core of one agent, which decides what comes next), `calls` (`ModelCall`); see `loop/README.md` |
| `jobs/`               | `executor` (runs the tools), `job` (`JobStore`, `JobState`), `left_running` (`LeftRunning`: what ended commands left running, one list for an engine), `left_kept` (the same on disk, for the next KT), `ending` (how a call ended, for everybody who hears of it), `call_order`, `label`, `waited` (`WaitedJob`: a job whose caller may leave it to the background) |
| `tools/`              | `settle` (arguments as the tool takes them), `dispatch` (pre-dispatch policy), `results` (what the model and the plugins hear of ended calls), `output` (normalization), `gate`, `native_validation`, `schemas`, `switch`, `execution_context`; see `tools/README.md` |
| `given/`              | `part` (what a model gets of a file), `long_text` (what it gets of a message too long for it), `share` (what files and pictures may take of a small context), `fitting` (how much of them fits, said before they are sent), `files` (pictures and files kept with the session), `reader` (`GivenFiles`: puts them into a request), `unseen` (pictures for a model that sees none), `own` (calls of a fork on its own copies), `carried` (what a waiting message has beside its words), `played/` (sounds and videos: `converter/` opens them, `pcm/` measures and draws a sound and reads a plain WAV without a converter) |
| `known_files/`        | `record` (`KnownFiles`: files a conversation named, also after compaction), `reading` (paths in text), `reads` (which files may be written, as they were read), `handover` (the line about files below a task or message) |
| `incoming/ways.py`             | By which way a message came, told to the creature when it changes                                        |
| `incoming/readers.py`          | Who reads along where the words of a turn came from, for tools that bring private words                  |
| `events.py`           | `TriggerEvent`, `EventType`, constructors (`create_tool_complete_event`, …)                              |
| `incoming/inbox.py`      | What waits for a turn: `EventEnvelope`, and `EventInbox`, the view of it that the loop keeps |
| `incoming/pending.py`    | Stable identities and edit/cancel helpers for queued input                                               |
| `recovery/outage.py`           | `OutageDesk`: the waits of a creature and its sub-agents while a model's service does not answer: told, ended, given up |
| `recovery/broken_answer.py`     | `BrokenAnswers`: has a model go on whose call or thought was cut at the output limit, or whose call did not arrive |
| `recovery/lost_call.py`         | `ends_in_lost_call`: a call that came as plain text, in the marks of the known models |
| `recovery/silence.py`          | `SilenceDesk`: the requests of a creature and its sub-agents that a service has taken and not begun to answer |
| `incoming/pointing.py`, `incoming/viewing.py` | What the user points at, what they have open beside the chat and what their window can show, as the model reads it |
| `turn.py`             | `TurnResult` / `TextChunk` / `Activity` / `TurnEnded`: typed turn events + capture                       |
| `channel.py`          | `AgentChannel`, `ChannelMessage`, `ChannelRegistry`: named pub/sub channels                              |
| `session.py`          | `Session`: keyed shared state registry (channels, scratchpad, TUI, extras)                               |
| `environment.py`      | `Environment`: inter-creature state per user request                                                     |
| `scratchpad.py`       | The memory's notes as a key-value store (`memory/` holds what they are, `slips/` text only the model reads) |
| `termination.py`      | `TerminationConfig`, `TerminationChecker`: max_turns / max_tokens / max_duration / idle / keywords                         |
| `trigger_manager.py`  | `TriggerManager`: owns trigger instances + async tasks, hot-add/remove                                   |
| `output_wiring.py`    | Turn-end event delivery between creatures through configured wiring                                      |
| `budget.py`           | Shared budget primitives for agent / sub-agent loops                                                     |
| `token_ledger.py`     | Per-agent running token totals, context fill and window                                                  |
| `jobs/child_costs.py`      | What the sub-agents and helpers of a creature cost, by job                                               |
| `metrics_hook.py`     | Process-wide metrics observation hook                                                                    |
| `constants.py`        | Framework magic numbers (truncation limits, status preview lengths)                                      |
| `loader.py`           | `ModuleLoader`: dynamic import of custom tools / inputs / outputs / subagents                            |
| `config/own_imports.py` | Imports of those files: each folder has its own helpers, whichever creatures share the process           |
| `registry.py`         | `Registry`: generic module registry for tools and sub-agents                                             |
| `hands.py`            | `hands_of`: what works at another place for an agent, or None; the one way to ask                        |
| `config/mcp_servers.py`     | Global MCP server registry shared by config assembly and the identity surface                            |

## Messages and lines

A `Conversation` holds a line of the library `karyo` (`karyo.creature.Line`) and the
same messages as `llm.message.Message` objects.

- **A message never changes**, nor do its metadata and its parts, which are copies of those
  it was made of. `changed(message, content=...)`
  and `message.with_metadata(...)` give another object that counts as the same message
  (`is_same`). `Conversation.change(message, content=...)` puts it in the place of the old one.
- **A line only grows.** An edit, a rewind, a branch, a compaction and shortening make a new
  line out of pieces of the old one (`rebuild`, `replace`), and the messages that stay are
  shared. `copy()` gives another conversation in the time it takes to copy a list, so whoever
  prepares a change beside the event loop holds what was there, whatever happens meanwhile.
- **Every call has its answer directly behind it.** Calls that nobody answered go when something
  else is said, and an answer that no call waits for is not taken. A saved conversation is
  made so when it is opened (`Conversation.of`).
- What the requests carry before the messages (`Conversation.sent`) is saved with the system
  message, but is no part of it while the creature runs.

## Dependency direction

- Leaves: `constants`, `events`, `config/types`, `jobs/waited`,
  `jobs/job`, `scratchpad`, `session`, `environment`, `channel`,
  `termination`, `registry`, `loader` (each imports only `utils/` + stdlib).
- Mid-layer: `loop/`, `controller/`, `conversation/`, `jobs/executor`, `compact/`,
  `trigger_manager`, `config/load`.
- Top: `agent/` and its mixins. They also mix in `AgentInitMixin` from
  `../bootstrap/agent_init.py`.

Imports across package boundaries: `core/` is imported by almost everything
(`bootstrap/`, `builtins/`, `terrarium/`, `serving/`, `api/`, `compose/`),
but NEVER imports them back.

## Key entry points

- `await Agent.build(config, …)`: canonical constructor (path, `@pkg/...`
  ref, or `AgentConfig`); `Agent.from_path(path, …)` is the sync low-level
  variant
- `Agent.run(content)`: typed single-turn driver returning `TurnResult`
  (`run_stream` for live events)
- `Agent.run_forever()`: main event loop; drives input → controller → tools
- `TriggerEvent` (in `events.py`): the single event type that flows through the system
- `Controller` (in `controller/controller.py`): one request to the model
- `Loop` (in `loop/host.py`): the queue, the turns and the calls of one agent
- `CompactManager` (in `compact/manager.py`): background context compaction
- `TriggerManager`: runtime trigger add/remove

## Dependency diagram

```
    agent/  (mixes in Init / Construct / Course / Tools / Messages / …)
        │
        ├── bootstrap/*                      (factories)
        ├── loop/ ─── conversation/ ─── karyo
        ├── controller/ ─── conversation/
        │       │
        │       ├── parsing/                 (stream parser)
        │       └── llm/                     (provider)
        │
        ├── agent/tools/ ─── loop/calls
        │       │
        │       └── jobs/executor ─── jobs/job
        │
        ├── compact/                         (runs alongside controller)
        ├── trigger_manager.py               (fires TriggerEvents into controller)
        └── session.py + environment.py + channel.py + scratchpad.py
                │
                └── events.py + config/types + constants.py (leaves)
```

## Notes

- `compact/` is non-blocking: the agent keeps producing output during
  summarization; the splice happens atomically when the summary lands.
- A call that the turn waits for may move to the background: by the user, a new message, or
  by itself (a long `bash`). The core of the loop is told, and the task keeps running. Who runs
  a tool without a loop, as KT does as an MCP server, uses `jobs/waited.py`.

## See also

- `../bootstrap/README.md`: how the init factories plug into `AgentInitMixin`
- `docs/en/dev/internals.md` §Agent runtime: lifecycle, controller loop, tool pipeline
- `docs/en/concepts/foundations/`: event model + execution semantics
