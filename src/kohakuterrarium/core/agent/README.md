# core/agent

`Agent`: the orchestrator that wires LLM, controller, executor, I/O, plugins
and sessions. The class is assembled in `assembly.py` from per-concern mixins;
`__init__.py` is a lazy facade, so `from kohakuterrarium.core.agent import Agent`
keeps working while leaf modules stay importable without building the class.

## Layout

```
agent/
├── __init__.py            lazy facade: Agent, run_agent
├── assembly.py            class Agent(<mixins>) + __init__ ordering + run_agent
├── construct.py           AgentConstructMixin   Agent.build / Agent.from_path
├── extensions.py          AgentExtensionsMixin  add_tool / add_plugin at runtime
├── startup.py             AgentStartupMixin     start(), module wiring, MCP, compaction, plugins
├── session.py             AgentSessionMixin     attach_session_store, session_info, prompt edits, state
├── lifecycle.py           AgentLifecycleMixin   stop / pause / resume / hold_turns
├── restore_hold.py        plugin state while the saved session is not attached yet
├── shutdown.py            the deadline of a stop and the report of it
├── given.py               checks of tools and plugins a program hands in
├── missing_folder.py      tells that the working folder is not there
├── missing_keys.py        secrets a saved session names and this computer lacks
├── model.py               AgentModelMixin       switch_model, llm_identifier
├── model_name.py          the canonical name of the model that is asked for
├── model_room.py          the context the model's server gives, and what is less there
├── observability.py       session-info + observer wiring helpers
├── standing.py            what stands over the creature until the user acts
├── slips.py               AgentSlipsMixin       add_slip / withdraw_slip, placement
├── place.py               AgentPlaceMixin       where its tools work (`hypha/`)
├── workspace.py           WorkspaceController   per-agent working directory
├── mcp.py                 MCP connections + prompt wiring
├── mcp_servers.py         AgentServersMixin     which MCP servers it has: switch, add, remove
├── mcp_start.py           McpStart              servers connect beside the start; the first turn waits
├── helpers.py             attach_session_helpers
├── prompt/                the system prompt and what the model hears of its changes
│   ├── mixin.py           AgentPromptMixin      compose, settle before a request, build anew
│   ├── change.py          PromptChange          the difference and its words
│   ├── fit.py             what a prompt leaves out for a model with little context
│   ├── sizes.py           the tokens of each part that a request carries
│   └── tools.py           the tool list that was sent, and what differs from it
├── turn/                  driving turns
│   ├── run.py             AgentTurnMixin        typed run / run_stream
│   ├── drive.py           AgentDriveMixin       run_forever, inject_input / inject_event
│   ├── interrupt.py       AgentInterruptMixin   interrupt, cancel job, promote to background
│   ├── requests.py        AgentRequestsMixin    notes on separate messages and on work "Send now" cut off
│   ├── course.py          AgentCourseMixin      everything the loop asks of a creature (`core/loop`)
│   ├── steps/             the steps of a turn
│   │   ├── running.py    RunningTurn           what one turn has taken in and said so far
│   │   ├── opening.py    AgentOpeningMixin     the beginning of a turn: recorded, shown, first messages
│   │   ├── rounds.py     AgentRoundsMixin      one request after the other, and the wait for the service
│   │   ├── closing.py    AgentClosingMixin     the end of a turn, told to all who wait for it
│   │   └── captures.py   AgentCapturesMixin    who listens to the text of a turn
│   ├── intake.py          AgentIntakeMixin      the queue, and which turn takes what of it
│   ├── choosing.py        which of the waiting events a turn takes
│   ├── call_ends.py       AgentCallEndsMixin    reports finished calls to plugins, ends a turn for them
│   ├── ending.py          AgentEndingMixin      ends the creature at a `termination` limit, watches `idle_timeout`
│   ├── mid_turn.py        AgentMidTurnMixin     what joins a turn between two requests
│   ├── inbound.py         the session record of what joins a turn
│   ├── later.py           ReadsLater            opens the turn for channel messages that need not be read at once
│   ├── crossed.py         says when the sender of a message had not read the last one here
│   ├── own_chat.py        channel messages that were answered in the creature's own chat
│   ├── waiting.py         AgentWaitingMixin     publishes what waits for a turn
│   ├── input.py           input polling + startup trigger
│   ├── pre_dispatch.py    pre-dispatch plugin chain
│   └── output_wiring.py   turn-end output wiring
├── tools/                 tools as the agent sees them
│   ├── dispatch.py        AgentToolsMixin       the calls: started, followed to their end, told to the model
│   ├── told.py            what the model is told of its jobs, and the record of it
│   ├── runtime_tools.py   what the outputs hear of calls, commands and usage
│   ├── enablement.py      AgentToolEnablementMixin  turn a tool off or on
│   ├── gate.py            AgentToolGateMixin
│   ├── options.py         ToolOptions
│   ├── native_tools.py    NativeToolOptions
│   ├── plugin_tools.py    AgentPluginToolsMixin
│   ├── project_subagents.py AgentProjectSubagentsMixin  sub-agents of the folder and of plugins
│   ├── plugin_options.py  PluginOptions
│   └── metrics.py         tool metrics
└── history/               conversation history
    ├── messages.py        AgentMessagesMixin    edit / regenerate / rewind
    ├── message_history.py replay and branch history
    ├── beside.py          prepares a history change away from the event loop
    ├── clear_way.py       AgentClearWayMixin    stops what is in the way of an edit
    ├── carry.py           what a new branch repeats of the one it replaces
    ├── last_answer.py     the conversation before the last answer of a turn
    ├── raw_history.py     raw history protocol
    ├── selection.py       model / plugin selection tracking
    ├── settings.py        the settings a session keeps, for a copy of it
    └── compact.py         AgentCompactMixin     compaction + resume state
```

`AgentInitMixin` (component construction) lives in `bootstrap/agent_init.py`.

Runtime prompt refreshes compose the generated base, owner-managed sections
(including MCP and graph context), and public `update_system_prompt()` appends.
Updating an owner replaces its section without duplicating it. A public
`replace=True` replaces the whole prompt and clears existing sections/appends;
subsequent owner updates and appends compose with that replacement.

A prompt that a request has carried stays byte for byte, with its pins and tool list.
The conversation has a record of it (`core/conversation/sent_prompt.py`), and
`settle_system_prompt()` puts what changed since into a slip of the source `prompt`
beside the newest message. What the model was told is read from the conversation
itself, so it is right after a rewind, on a branch and in a resumed session.
`renew_system_prompt()` drops the record; the next request then carries a new prompt.

## Rules

1. **One part, one concern**, named `Agent<Concern>Mixin`.
2. **A part owns its state** through `_init_<concern>_state()`; `Agent.__init__`
   only calls the hooks in order, then builds the components.
3. **Parts new to the class sit first in the base list** so they keep the
   precedence the methods had when they were defined on `Agent` itself.
4. **Parts never import `assembly`** at run time.
5. **Package import stays light.** Modules outside this package import its
   leaves (for example `turn.budget_recovery`), and `assembly` depends on those
   modules, so `__init__` must not import `assembly` eagerly.
6. **Tests mirror the tree** under `tests/unit/core/agent/`. Patch the module
   that uses a name (`startup.init_plugins`, `turn.input.asyncio.sleep`), not
   the facade.

## The life of a turn

An event is in the queue (`core/incoming/inbox.py`) from the moment it is produced. It leaves
it when a turn opens or between two requests, and never enters running text. The order of
the steps is decided by the core of the loop (`core/loop/README.md`); the creature does them.

| Step | What happens | When it is stopped or breaks here |
| ---- | ------------ | --------------------------------- |
| queued (`post_event`, `run`) | whoever wants to wait gets a future; an event that joins the running turn has none | taken back, or `rejected` when the creature stops |
| chosen (`before_choice`, `choose_events`) | a change of the folder is made first; then the oldest event, alone when it keeps its own turn, else with all that may share one | `stop` leaves the choice, and the events are turned away |
| waits for stopped tools | the calls of a stopped turn answer before the next one opens; what arrives joins | an interrupt lets the messages be kept without an answer |
| opens (`write_messages`, `_begin_batch`) | written to the session, shown, told to plugins; what arrives joins | stopped: no model is asked. Broken: the events go into the conversation |
| rounds (`ask_model`) | a request, its tools at the same time, their results, then the queue | half an answer stays; each call gets a result when it has ended |
| ends (`end_turn`) | usage, `on_turn_end`, output wires, `processing_end`, compaction, for every turn however it ended | the later steps are taken all the same |
| told (`_resolve_run`) | all futures of the run: `ok`, or `interrupted` when it was cut short | `error`, or `interrupted` when a stop gives the turn up |

`TurnEnding` (`turn/steps/running.py`) carries how a turn ended from the rounds to those
who are told. It is `stopped` whoever cut it short; `interrupted_by_user` in the context of
its first event says that the user did, which plugins and Drives need to know.

### States

A creature is in one of these. Each arrow is the only way between the two.

| State | What holds in it | Leaves it |
| ----- | ---------------- | --------- |
| idle | `in_turn` is false, `running_turn` is None | an event → opening; `pause` → paused; `stop` → stopping |
| paused | the loop is held (`PAUSED`), the inbox fills | `resume` → idle or opening; `stop` → stopping |
| opening | `running_turn` is set, no model was asked | waiting for the model; interrupt → ending |
| waiting for the model | `loop.asks`, nothing came back yet | first piece → streaming; fault that passes → outage; other fault, interrupt → ending |
| streaming | pieces go to the outputs; calls written as text start at once, native calls when the stream ends | end with calls → tools; end without → between rounds; fault → outage or ending; interrupt → ending, with what was said |
| tools | the loop follows each direct call; one may move to the background and is answered by "runs in background" | all answered → between rounds; interrupt → ending, and each call is answered when it has ended |
| between rounds | results are in the conversation, then what waits in the queue joins; compaction may be due | something to read → waiting for the model; nothing → ending; a limit, a plugin → ending |
| compaction | runs beside the turn and swaps the messages at a round boundary; only a full context makes the turn wait for it | → where it was |
| outage | the turn is alive and waits at the `OutageDesk`; limits stand still | service back, model switched, user message, button → waiting for the model; interrupt → ending |
| ending | usage, `on_turn_end`, wires, `processing_end`; the futures are resolved last | → idle, or → opening when something waits |
| stopping | background sub-agents and jobs are ended, then the running turn; only then `on_agent_stop`, `on_unload`, triggers and outputs | → stopped |
| stopped | nothing runs, events are refused | `start` → idle |
| resumed | built from the session; `RestoreHold` keeps turns back until the session is attached | → idle; what was cut off opens a turn that says so |

`works` is what the interfaces show: true from the moment something opens a turn until the
outputs are told of its end (`processing_end`), and on when another turn follows at once.
What is left of the ending, a pause with messages in the queue and background jobs are no
work. `work_told()` gives it with a number that grows with every change; each change goes to
the outputs that have `on_work`, and a history carries it too, so that one that was read
late takes nothing back. `is_processing` is wider: it counts the ending and all that waits.

Who stops what: `interrupt()` stops the turn and its direct calls, never background jobs. A
request that is no longer waited for (`run(timeout=...)`, its caller cancelled) stops the
turn it is in; what others said in that turn opens the next one, and a turn that is all
theirs goes on. `stop()` stops everything.

### The end of a call

The loop follows every call, direct or in the background, also of a turn that was stopped,
and asks `call_ended` (`tools/dispatch.py`) what the model reads of it. That reads the
result with `ending_of()` (`core/jobs/ending.py`), and `_tell_ended` tells the plugins, the
outputs, the counters and the termination checkers of that one `Ending`. The model is told
by the same: in the answer to its call, or for a background call as the event that
`Ending.event()` makes of it. The answers stand in the order of the calls.

An external creature replaces the rounds and nothing else. A sub-agent
(`modules/subagent/base.py`) has the same loop: the calls of one answer run together, it
waits at the desk of its creature, its queue is read between rounds, and every result, also
of a run that was stopped or failed, carries what it had said.

## While the model's service does not answer

`wait_for_service` (`turn/steps/rounds.py`) asks `agent.outage`, an `OutageDesk`
(`core/recovery/outage.py`), what to do with a fault that ended a request. For one that passes
(`llm/recovery/outage.py`) it waits inside the turn, then sends the same request again,
or, after half an answer, a `service_back` event that says where to go on. The desk tells
the output `service_outage` with each wait; a user message, a stop, a model switch and the
buttons end it. Sub-agents wait at the desk of their creature, and take over the
creature's new model. A service that says it returns only after more than six hours ends the
turn; the error carries the time as `returns_at`. The limits of `core/termination.py` and the
idle time of `run_until_settled` stand still with `OutageDesk.waits`. A request that is only
sent again begins no new round, so the tries leave nothing in the session.

A request without an answer yet is not such a wait. `agent.silence`, a `SilenceDesk`
(`core/recovery/silence.py`), tells the output `service_silence` when one has been out for 20 seconds, its
own or that of a sub-agent, and again when the service gives a sign or begins to answer.

## Constructor order

`Agent.__new__` first picks the class: a plain `Agent(...)` whose selected
model belongs to a backend bound to an external creature class builds that
class (`external/binding.py`, `external/README.md`). The package listing it
reads is reused by `__init__`.

`config, strict` → `_init_event_state` → `_init_model_state` → `_init_session_state`
→ `_init_interrupt_state` → session helpers and branch state → loader and
termination checker → component construction from `AgentInitMixin`.
