---
title: Plugin hooks
summary: Every lifecycle hook plugins can register, when it fires, and what payload it receives.
tags:
  - reference
  - plugin
  - hooks
---

# Plugin hooks

Everything a plugin can hook into, bring along, ask of its creature and declare about itself. Subclass
`BasePlugin` from `kohakuterrarium.modules.plugin` and write only the hooks you need; every
other one does nothing.

| A plugin can | Where |
|---|---|
| Change or refuse a request to the model, a tool call, a sub-agent run | [LLM hooks](#llm-hooks), [Tool hooks](#tool-hooks), [Sub-agent hooks](#sub-agent-hooks) |
| Hear of a turn, an event, a stop, a compaction | [Callback hooks](#callback-hooks) |
| Bring tools, sub-agents, commands, prompt text, manual pages | [What a plugin brings](#what-a-plugin-brings) |
| Read the conversation, notes, costs and Drives, ask a model, run an agent beside the creature | [What a plugin can ask of its creature](#what-a-plugin-can-ask-of-its-creature) |
| Guard calls, for sub-agents and spawned creatures too | [Authorization policies](#authorization-policies-for-sub-agents) |
| Say how it is shown and what its options are | [What a plugin says of itself](#what-a-plugin-says-of-itself) |

For the mental model, read [concepts/modules/plugin](../concepts/modules/plugin.md).
For task-oriented walkthroughs, see
[guides/plugins](../guides/plugins.md) and
[guides/custom-modules](../guides/custom-modules.md).

## Return-value semantics

- **Transform hooks** (`pre_*`, `post_*`): return `None` to keep the
  value unchanged, or return a new value to replace the input going
  into the next plugin / the framework.
- **Callback hooks** (`on_*`): they only notify, and their return value is ignored
  except where the tables below say.

A hook that raises, or returns another type than its table names, counts as
failed: its result is dropped, the turn goes on, and the session says once which
hook of which plugin failed and why (an `Activity` of kind `file_note`). A failure in a
sub-agent is said in the session of its parent. An `async def` where the table has a plain
`def` counts as failed too.

## Blocking

Any `pre_*` hook may raise `PluginBlockError` to short-circuit the
operation. The framework surfaces the error, the request does not
proceed, and the matching `post_*` hook is **not** fired. Callback
hooks cannot block.

---

## Lifecycle hooks

| Hook | Signature | Fired when | Return |
|---|---|---|---|
| `on_load` | `async on_load(ctx: PluginContext) -> None` | Plugin is loaded into an agent. | ignored |
| `on_unload` | `async on_unload() -> None` | Plugin is unloaded or agent stops. | ignored |
| `on_disable` | `def on_disable() -> None` | After `PluginManager.disable()` took effect at runtime (state changed, inventories refreshed); `on_unload` is not called then. Called once per effective disable: not for a disable that changed nothing, not on unload. Synchronous (an `async def` hook is not run; a warning is logged) and must return promptly. It is a lifecycle notification, not a teardown barrier: the manager does not wait for cleanup started here, and a hook call already in progress may still be running. Re-enabling calls `on_load` again, possibly before that cleanup has finished, so a plugin that owns resources orders its own cleanup against a later `on_load` and awaits it in `on_unload`. An exception is logged and does not undo the disable. | ignored |
| `should_apply` | `def should_apply(ctx: PluginContext) -> bool` | Evaluated before each hook call. | `False` skips this plugin for that context. |
| `refresh_options` | `def refresh_options() -> None` | After options were set or changed, also while the creature runs. | ignored |
| `turned_on_by_hand`, `turned_off_by_hand` | `def turned_on_by_hand() -> None` | The user switched the plugin on or off in a running creature. | ignored |
| `keeps_awake` | `def keeps_awake() -> bool` | Before KT ends an [idle process](../guides/serving.md#creatures-in-a-process-of-their-own) of creatures. | `True` when something of the plugin would be missed or lost: a thread, a program, a connection. Its tasks and triggers count by themselves. |

`context.working_dir`, `context.model` and `context.session_id` are those of this moment,
also after a switch.
`PluginContext` gives the plugin access to the host agent, session store,
memory (`context.scratchpad`), registry, controller, subagent manager, and helper methods like
`switch_model(...)`, `inject_event(...)`, and `inject_message_before_llm(...)`.
`inject_event(...)` queues the event before it returns; a running turn takes it
at its next round boundary, an idle agent opens a turn.
`inject_message_before_llm(...)` puts a message beside the newest one of the next
request only; use the role `user`, since most providers read `system` as part of the
system prompt, which their cache then does not know.
Plugins can also declare a static filter with `applies_to = {agent_names, model_patterns}`.

`add_slip(text, key=None, in_summary=False, meta=None)` gives the model a text
with its next request that the user does not see in the conversation; it
returns an id for `withdraw_slip(id)`, which works until the slip is placed. It
starts no turn. A waiting slip with the same `key` is replaced, and one of a
branch that is left is dropped. A slip is recorded with the session and leaves
the context at the next compaction; `in_summary=True` lets the summary use it.
Say in the text itself where it comes from.

Read `context.model_identity` inside a hook to get the host controller's current
selection, including switches that change only a variation. Each read returns a
read-only `ModelIdentity` with `provider` (configuration key), `provider_name`
(configured name), `preset`, `model`, and `selected_variations` (normalized
choices). Unknown values are `None`; an empty mapping means a known profile
with no variations selected. A saved identity stays unchanged across switches.
Clients without a profile may report only the model name. For external creatures,
this reflects KT's selection even while the harness is considering a switch. If
it rejects the switch, the next read reflects the restored selection.
This describes the host controller, not a separate sub-agent or compaction call.

`context.room` is the context of the same model. `room.small` is true below 100,000 tokens,
`room.tokens` is the size (0 when unknown), and `room.of(limit)` is the part of a limit of
yours that is in proportion to it. A plugin that adds much to the prompt should follow it.

---

## What a plugin can ask of its creature

`PluginContext` also has what a plugin with a model or files of its own needs.
The types are exported from `kohakuterrarium.modules.plugin`.

| Member | Gives |
|---|---|
| `await conversation()` | `list[ConversationRecord]`: what happened on the creature's current branch, oldest first. Empty when the session is not saved. |
| `creature` | `CreatureInfo` with `name` (the name it was created with; a rename does not change it), `config_ref` (the reference it was built from, a path as a whole one that stays the same after a move KT was told of; else the name of its config), `project_key`, `working_dir` and `called` (the name it has now). |
| `agent_name`, `record_name` | The name the creature was created with, for what you compare or show, and the name its records in the session are kept under, for reading them from `session_store`. They differ when the session had a creature of that name before. |
| `await memory()` | `list[MemoryNote]`: the notes the creature has now, those of the session, of its team and the kept ones, and with `where` = `elsewhere` what KT keeps in front of it beside its memory, such as the list and the book of a Gems; each with `name`, `text`, `where`, `changed` and `whole`. `whole` is `False` when the creature gets only the name or the beginning of the note at the start of a session and after a compaction. |
| `await sessions(ids)` | `dict[str, SessionInfo]`: what became of the sessions whose ids the plugin kept, one for each id. See [below](#sessions-that-a-plugin-remembers). |
| `await drives()` | `list[DriveInfo]`: the goals and other Drives the creature works on, oldest first, ended ones too. Each has `drive_id`, `kind` (`goal` for a goal), `title`, `status`, `objective` (what a goal asks for), `stopped` (why an active or blocked one has no next turn, else empty), `created` and `changed`. |
| `data_dir()` | A folder for the plugin's files that outlives sessions: `<account data>/plugins/<plugin name>`, created when missing. Without accounts it is in the config directory. A UI owner finds the same folder at `context.data_dir`. |
| `await cost()` | What the creature and its sub-agents cost in this session so far, in the shape of `kohakuterrarium.llm.cost`. In a sub-agent, what this run of it cost. |
| `await team_cost()`, `await team_costs()` | The same for the creatures it spawned and those below them, together or as a list with the name of each, removed ones too. |
| `counted_apart` | The creature this one is a [bud](../guides/become-two.md) of, and its own buds: their money is in neither of the two above. |
| `uncounted` | The model whose money cannot be counted, and why; two empty texts when it can. |
| `background_model(selector="")` | `BackgroundModel` with `llm`, `name`, `is_own` and `parallel`, or `None` when the creature has no usable model. The caller closes `llm`. |
| `await build_agent(config, role="child", ...)` | An `Agent` that the plugin runs beside the creature, not started yet. It takes what `Agent.build` takes. The session keeps [a record of it](#an-agent-beside-the-creature). |
| `spawn_child_agent(config, role="child")` | The same without waiting, from a path or a dict: an `Agent` that is recorded in the session of the creature. Prefer `build_agent`, which also takes a model and tools. |
| `emit(event)`, `await emit_and_wait(event, timeout_s=None)` | Sends an output event to whoever watches; the second waits for the answer of a card or a question. |
| `widgets` | The service that draws blocks and pages of the creature; `None` while no creature has it. |
| `tell_user(note)` | Shows a line in the conversation, such as that a file could not be written. `note` is one of the kinds in `kohakuterrarium.session.file_note`. |
| `history_index` | The search index of the session, or `None`. |
| `record_usage(role, usage, llm=None)` | Adds `prompt_tokens`, `completion_tokens`, `cached_tokens` and `total_tokens` of one request to the session totals under `role`. They do not count as the creature's context. `llm` is the model that was asked: with it the tokens get their cost. |

A `ConversationRecord` has these fields:

| Field | Meaning |
|---|---|
| `event_id`, `time`, `turn` | Where it is in the session. |
| `kind` | `message`, `tool`, `slip`, `memory` or `compaction`. |
| `sender` | `user`, `creature`, or the name of another creature. Empty for what nobody wrote, such as a timer. |
| `text` | The message, the main argument of a tool, or the new text of a memory entry. Never tool output. |
| `name` | The tool, the memory entry or the key of the slip. |
| `source` | Who added a slip: the name of a plugin or a part of KT. For a memory entry its place: `session`, `team` for a note the whole graph shares, or `kept` for a note that later sessions have too; each may have an entry of the same name. The records of a creature hold the team notes it or its user changed. For a user's message, where it came in: `chat`, `cli`, `mcp`, `programmatic`, or the name another frontend gave. `unknown` in sessions that did not record it. |
| `ok` | `False` for a call that failed or was stopped. |
| `visible` | Whether the creature still has it in its context: not compacted away and not cleared. |
| `written_by` | For a message with the sender `user`: the name of the person who wrote it, when that is not the user here but somebody who gave them the session. Else empty. |
| `pearls` | The Pearls that a call of a tool made or changed, each a `PearlRef` with `pearl_id`, `number` (the version, as the page shows it), `kind` and `title`. Without those the user has deleted. Calls recorded before KT 3.0 have only the pictures they showed. |

A message of another creature is the exact text this creature read. Sessions
recorded before KT 3.0 have only a shortened one.

### An agent beside the creature

`build_agent()` makes an agent of the plugin's own, for work that takes several steps:

```python
async def watch(context, llm):
    agent = await context.build_agent(
        AgentConfig(name="watcher", system_prompt=PROMPT, tool_format="native"),
        role="watcher",
        llm=llm,
        tools=[look_up],
        io="headless",
    )
    async with agent:
        result = await agent.run("What matters in this?")
```

- What it is shown, thinks, calls and answers is recorded in the session of the creature, from its
  first turn on. The user reads it on the page under Debug > Trace or in the Trace tab of a saved
  session, and in the terminal with `w` on the Debug page. The creature notices nothing, and
  `conversation()` does not have it.
- Each agent you build gets a record of its own, numbered on for the same `role`. Keep one agent
  for work that belongs together.
- What it and its sub-agents use counts in the session under the name of the plugin. Do not
  report it with `record_usage()` as well.
- A resumed session does not start it again: build a new one. A fork takes along the records up to
  its place. A session that is given to somebody or downloaded does not have them, and search does
  not find them.
- Only work whose words belong into this session goes here. For anything else use `Agent.build()`,
  which records nothing, and report the tokens yourself.
- Without a saved session nothing is recorded. Outside a running creature it raises `RuntimeError`.

### Sessions that a plugin remembers

A plugin with files in `data_dir()` may know a session longer than the user keeps it. Ask before
you quote one:

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginContext

class Diary(BasePlugin):
    name = "diary"

    def __init__(self, options=None):
        super().__init__()
        self.notes = {}                 # the ids it kept, by session

    async def on_load(self, context: PluginContext) -> None:
        for session_id, info in (await context.sessions(self.notes)).items():
            if info.state == "deleted":
                del self.notes[session_id]
```

The id of the session a creature is in is `context.session_store.load_meta()["session_id"]`.
A `SessionInfo` has:

| Field | Meaning |
|---|---|
| `session_id` | The id you asked for. |
| `state` | `saved`; `deleted`: the user deleted it, so forget what you know from it; or `unknown`. |
| `hidden` | Whether the user has archived it, or deleted it and can still bring it back. Do not name it by yourself then; the user may show it again, so keep what you know. |
| `given_by` | The name of the person who gave the user a copy of it, else empty. What that person wrote has `written_by` in the conversation. |

`unknown` is not a deletion. KT says it of a session that was deleted in the file manager or before
KT 3.0, that lies in a folder KT does not list, and of every session while a worker does not reach its host.
A session that was joined with another one, or divided, is `saved` for as long as one with its content is.
A fork is a session of its own: its original can be `deleted` while the fork is `saved`.
On a worker the host answers, because it has the list. A session file from another computer that
nobody gave through KT says nothing of who wrote it.

`project_key` is the same for every subfolder and every Git worktree of a
project, and can be used as a folder name.

Give `background_model()` the `provider/model` the user chose in your options, and
it takes that one or raises. Without one it stays at the creature's provider, so nothing goes to
anyone who has not seen it already. It takes a model you marked with
`background: true` ([configuration](configuration.md)), else the small model
KT knows for that provider and vendor, else the creature's own (`is_own`). The last two run with the
least reasoning they offer; a model that you marked, or whose effort you changed, stays as you set it. `parallel` is `False` when the server should not get a
request beside the creature's own; wait for the end of the turn then.

When a creature [becomes two](../guides/become-two.md), the second one begins with a copy of what
the plugin keeps in the session with `set_state`. Name the keys that are true of the first one alone, such as
a count of what it spent, in the class attribute `not_for_buds = frozenset({"spent"})`.

`examples/plugins/turn_journal.py` uses all of them but `build_agent()`,
`memory()`, `sessions()` and `drives()`.

---

## LLM hooks

| Hook | Signature | Fired when | Return semantics |
|---|---|---|---|
| `pre_llm_call` | `async pre_llm_call(messages: list[dict], **kwargs) -> list[dict] \| None` | Before every LLM request (controller, sub-agent, compact). | `None` keeps the list; a new list replaces it. May raise `PluginBlockError`. |
| `post_llm_call` | `async post_llm_call(messages: list[dict], response: str, usage: dict, **kwargs) -> str \| None` | After the final assistant message is assembled. | `None` keeps the text; a returned string rewrites it for the next plugin / final output. |

Where a `pre_llm_call` hook adds text decides what the request costs. Providers cache a
conversation from its beginning, so a text put before or into earlier messages makes
everything behind it uncached, with every change of that text. Add at the end: to the
last message, or as a `user` message behind it. For most cases there is a simpler way
than the hook:

| The text | Give it with |
|---|---|
| holds always and changes from time to time | `get_prompt_content(context)`: KT asks before each request and tells the model a difference beside the newest message |
| is said once and stays in the conversation | `context.add_slip(text)` |
| is different with every request, such as the time | `context.inject_message_before_llm("user", text)`: in the next request only |

When a `post_llm_call` rewrite changes the final assistant text, the runtime emits an `assistant_message_edited` activity marker so UIs can audit that rewrite.

---

## Tool visibility contributions

Plugins can restrict the catalog exposed to the model without touching
the registry. `PluginManager` intersects multiple contributions per
category, so each plugin can only narrow the catalog.

| Hook | Signature | Fired when | Return semantics |
|---|---|---|---|
| `get_tool_visibility` | `def get_tool_visibility(context: PluginContext) -> ToolVisibility \| None` | Before each native request's tool schemas and provider-native tools are built, and whenever the system prompt is assembled. | `None` keeps the catalog unrestricted. A `ToolVisibility(allowed_tools=..., allowed_subagents=...)` keeps only the named members; an empty `frozenset` hides the whole category. |

`ToolVisibility` fields:

- `allowed_tools: frozenset[str] | None` — `None` means unrestricted.
- `allowed_subagents: frozenset[str] | None` — `None` means unrestricted.
- `hidden_tools: frozenset[str]`: tools to hide by name. Unlike `allowed_tools`
  it leaves every other tool alone, so use it to hide a plugin's own tool.

The resulting catalog is intersected with renderer availability (tools
declaring `requires_renderers` are hidden while no attached output reports
those renderers). It governs the native schemas and every prompt section
that names tools: `## Available Functions`, `## Function Documentation`,
`## Tool guidance`, call examples and the `{{ tools }}` template variable.
The prompt is assembled at construction and on refresh, so a contribution
that changes from request to request only reaches the prompt on the next
refresh.

## What a plugin brings

<a id="tool-contributions"></a>

| Hook | Signature | Fired when | Return semantics |
|---|---|---|---|
| `contribute_user_commands` | `def contribute_user_commands() -> dict[str, UserCommand]` | When the plugin is loaded or enabled. | Slash commands for the user, by name. They leave with the plugin. Two commands of one name are an error, unless exactly one of them sets `override = True`. |
| `contribute_commands` | `def contribute_commands() -> dict[str, BaseCommand]` | After load, during controller wiring. | Commands for the model in the text formats, by name. |
| `runtime_services` | `def runtime_services(context: ToolContext) -> dict[str, Any]` | At each tool call. | Services the tool finds in `context.runtime_services`, by name. `sandbox` gives its process runner and its `network_policy` in this way. |
| `doc_topics`, `doc_topic` | `def doc_topics(context) -> list[str]`, `def doc_topic(topic, context) -> str \| None` | When the model asks `info("<doc_prefix>:<topic>")`. | The names, and the text of one; `None` for a topic that is not there. |
| `contribute_termination_check` | `def contribute_termination_check() -> Callable[[TerminationContext], TerminationDecision \| None] \| None` | During termination wiring. | Checker function or `None`. |
| `contribute_tools` | `def contribute_tools() -> list[BaseTool]` | Once per plugin instance, when the agent is built or the plugin is added, enabled or loaded. | The tools are registered while the plugin is enabled and removed when it is disabled or unregistered. A name already taken raises `PluginToolConflictError`. |
| `contribute_subagents` | `def contribute_subagents(folders: list[Path]) -> list[SubAgentConfig]` | When the agent is built, when its working folder changes, and before every model request, then in a thread. | The sub-agents exist as long as they are returned and the plugin is enabled. `folders` are those of the project, the root of the repository first and the working folder last; none with `project_subagents: false`. A sub-agent of the config or of `.kt/subagents` with the same name goes first; tools the agent lacks are left out. |

---

## Tool hooks

| Hook | Signature | Fired when | Return semantics |
|---|---|---|---|
| `pre_tool_dispatch` | `async pre_tool_dispatch(call: ToolCallEvent, context: PluginContext) -> ToolCallEvent \| None` | After parsing, before executor submission. | `None` keeps the call; a returned event rewrites tool name/args. May raise `PluginBlockError`. |
| `pre_tool_execute` | `async pre_tool_execute(args: dict, **kwargs) -> dict \| None` | Just before tool execution. | `None` keeps `args`; a new dict replaces them. May raise `PluginBlockError`. `kwargs` include `tool_name`, `job_id`. |
| `post_tool_execute` | `async post_tool_execute(result: ToolResult, **kwargs) -> ToolResult \| None` | After a tool completes (including error results). | `None` keeps the result; a new `ToolResult` replaces it. `kwargs` include `tool_name`, `job_id`, `args`. |
| `on_call_end` | `async on_call_end(call: CallEnd) -> StopTurn \| None` | A tool or sub-agent call is over, refused ones included; before the next request to the model. | `None` changes nothing. `StopTurn(reason)` ends the turn: the model is not asked again, the user reads `Stopped: <reason>`, and the agent waits for the next input. |
| `on_request` | `async on_request() -> StopTurn \| None` | Before each request to the model, those of sub-agents too, and before a turn of an outside agent. Between turns too, while a Drive of the creature waits for one: that rests until `None` comes. | `None` lets it go. `StopTurn(reason)` ends the turn instead, also when the user wrote something new. |
| `allow_more` | `allow_more() -> bool` | The user lets the creature go on beyond a limit that ended its turn. Offered when the `StopTurn` had `more` among its `parts`. | `True` when this plugin had such a limit and raised it; the creature then goes on. |
| `money_limit` | `money_limit() -> dict \| None` | Whenever a creature that this one spawned is about to ask its model, and for its system prompt. | `{"hard": dollars, "soft": dollars}`, as the user raised it: at `hard`, counted over the creature and those it spawned, the turns of these end too. `None` without a limit. |

`CallEnd` and `StopTurn` come from `kohakuterrarium.modules.plugin`. A `CallEnd`
has `kind` (`"tool"` or `"subagent"`), `name`, `args`, `ran` (false when the call
was refused or could not start), `success` and `error`. A cancelled call is not
reported. When new input from outside joined the turn, a `StopTurn` is ignored so
that the input is answered. In a sub-agent the hook ends the run, and the parent
reads the reason in the result. `StopTurn(reason, parts={"code": ..., ...})` also
sends what the reason is made of; the web page says it in the user's language
when it has a text for the `code`, and shows `reason` otherwise.

---

### Authorization policies for sub-agents

Parent plugins do not automatically become child plugins. A plugin may set
`inherit_fork_policy = True` (default: `False`) to contribute a pre-tool
authorization guard to every sub-agent. `fork_tool_policy() -> Callable[..., Any]`
returns the guard for one sub-agent run; the default implementation returns
`self.pre_tool_execute`. Stateful policies should override this factory to
allocate child-private state rather than mutate the parent.

The runtime checks the parent's live enabled/applicable plugin set for every
child tool call, after the child's argument transformations. The guard receives
`args`, `tool_name`, `subagent` (the sub-agent's name), and execution keyword
arguments, and may be sync or async.
Return `None` or unchanged arguments to allow execution; raise `PluginBlockError`
to deny it. Argument mutations, rewritten return values, and unexpected guard
exceptions block the call. These inherited guards authorize, not transform.
If the applicable parent policy identities or options change while an async
approval is pending, the invocation is blocked with a retry error rather than
executed under stale approval. Parent budget accounting, context hooks, and
lifecycle hooks are not inherited.

A guard sets `guards_calls = True`, as `sandbox` and `permgate` do. When it raises anything
but `PluginBlockError`, what happens to the call follows its `refuses_unchecked`:

- `False` (default, also `permgate`): a call of the creature itself goes on, and the user reads
  for each such call that it was not checked. A call of a sub-agent is refused.
- `True` (`sandbox` while it blocks): every call is refused with `GuardFailedError`. The
  creature reads that the guard itself failed and that trying again does not help. The user
  sees a warning of the creature until the guard works again or is switched off. KT asks a
  guard that failed again every few seconds.

Other plugins that raise in a hook are told of, and the call goes on.

The builtin `sandbox` and `permgate` opt in. `permgate` honors live parent policy,
and "Always allow" counts for the whole session: parent, sub-agents and the other
creatures of the graph.

`copied_to_subagents = False` (default: `True`) keeps a plugin listed in the
parent's `default_plugins` from being instantiated again in each sub-agent.
`permgate` sets it, because only the parent has an output to ask on.

A creature spawned with `group_add_node` has plugins of
its own. `options_for_child(configured, working_dir, *, active) -> dict | None`
returns the options it must run this plugin with, applied before it starts and
saved in its session; `configured` is what the child's config sets, `active`
whether that config runs the plugin. The default `None` passes nothing on.
`sandbox` and `permgate` implement it. `refuses_child_workspace(path)` returns a reason when a creature may not be
spawned in that folder, else `None`.

More for a guard:

| Member | Answers |
|---|---|
| `lets_more_through(options) -> bool` | Whether more calls would pass with these options than now. By default yes for every change. The user is asked before a creature loosens its own guard. |
| `gaps() -> list[dict]` | What the guard covers and yet cannot hold back. Each has `what`, a key the page has a text for, and `names`; `first: True` shows it without being asked. |
| `refuses_disable() -> bool`, `pins_working_dir() -> bool` | Whether switching it off, or changing the working folder, is refused while the creature runs. |
| `is_kept_on_by_hand() -> bool` | Whether a creature spawned by this one has the plugin on too, because the user switched it on. |

This is an authorization contract for tools the guards understand, not an
OS-level sandbox or automatic containment of arbitrary custom tool code.

---

## Sub-agent hooks

| Hook | Signature | Fired when | Return semantics |
|---|---|---|---|
| `pre_subagent_run` | `async pre_subagent_run(task: str, **kwargs) -> str \| None` | Before a sub-agent is spawned and started. | `None` keeps the task; a returned string replaces it. May raise `PluginBlockError`. `kwargs` include `name`, `job_id`, `is_background`. |
| `post_subagent_run` | `async post_subagent_run(result: Any, **kwargs) -> Any \| None` | After a sub-agent completes (its result is about to reach the parent), or was cancelled: `result.cancelled` when the user did it, `result.interrupted` when the agent stopped. | `None` keeps the result; a returned value replaces it, except that of a cancelled one. `kwargs` include `name`, `job_id`. |

---

## Callback hooks

A callback only notifies. Its return value is ignored except where the table says.

| Hook | Signature | Fired when |
|---|---|---|
| `on_agent_start` | `async on_agent_start() -> None` | `agent.start()` completed. |
| `on_agent_stop` | `async on_agent_stop() -> None` | `agent.stop()` has ended the running turn (its `on_turn_end` came before) and the background sub-agents. `on_unload` follows. |
| `on_event` | `async on_event(event: TriggerEvent) -> None` | Any event is injected into the controller. `event.context["routine"]` is true when nobody says anything new with it, as when a Gems wakes at a time of its own. |
| `on_turn_end` | `async on_turn_end(event: TriggerEvent, interrupted: bool) -> None` | The turn `event` opened has finished, before `processing_end` is emitted. `interrupted` is true when the user cut it short. |
| `on_interrupt` | `async on_interrupt() -> None` | The user interrupts the agent. |
| `on_session_attach` | `async on_session_attach() -> None` | A session store is attached while the event loop runs (the engine may attach one after `start()`). |
| `on_task_promoted` | `async on_task_promoted(job_id: str, tool_name: str) -> None` | A direct task is promoted to background. |
| `on_compact_start` | `async on_compact_start(context_length: int) -> bool \| None` | Before a compaction, of a sub-agent too for its own plugins. Return `False` to veto this one. |
| `on_compact_end` | `async on_compact_end(summary: str, messages_removed: int) -> None` | After compaction finishes. |

---

## Prompt contributions

`BasePlugin` (in `kohakuterrarium.modules.plugin.base`) can also add prose
to the system prompt that `prompt/aggregator.py` assembles:

```python
from kohakuterrarium.modules.plugin.base import BasePlugin, PluginContext

class HouseRules(BasePlugin):
    name = "house_rules"
    priority = 50                      # lower = earlier
    prompt_renderers = frozenset()     # renderer ids whose attach/detach changes the text

    def get_prompt_content(self, context: PluginContext) -> str | dict[str, str] | None:
        return "Answer in short sentences."

    def presentation_contribution(self, context: PluginContext) -> str | None:
        return None
```

- `get_prompt_content(context) -> str | dict[str, str] | None`: Return the text block to
  insert, or `None` to contribute nothing. KT asks before each request of a
  creature; a text that differs from the one the model has is told beside the newest
  message, and the system prompt has it from its next build on. Return the same text
  while nothing changed, and answer quickly: the hook is not async. A `dict` holds
  several parts by name, each told alone when it changes; begin each with a heading of
  its own.
- `presentation_contribution(context) -> str | None`: Return this plugin's
  part of `## Presenting your answer`, or `None`.
- `priority`: ordering key among plugin contributions.

The framework's own sections are listed in
[Prompt sections in builtins.md](builtins.md#prompt-sections). Custom
plugins register via the `plugins` field of a creature config, the same as
any other plugin.

---

## What a plugin says of itself

Attributes of the class, all optional but `name`:

| Attribute | Meaning |
|---|---|
| `name`, `description` | How configs and commands call it, and one sentence for lists. |
| `priority` | Order among plugins, lowest first; 50 unless you say otherwise. |
| `applies_to` | `{"agent_names": [...], "model_patterns": [...]}`: only for these creatures or models. |
| `listed`, `group_order`, `settings_at` | [How lists show it](../guides/plugins.md#how-lists-show-a-plugin). |
| `doc_prefix` | The prefix of its manual pages in `info`. |
| `prompt_renderers` | Renderers whose coming and going changes its prompt text. |
| `inherit_fork_policy`, `guards_calls`, `refuses_unchecked`, `copied_to_subagents` | For a guard, see [above](#authorization-policies-for-sub-agents). |
| `kept_by_creature` | Options that stay with the creature: the copy of the plugin in a sub-agent does not get them, because the instance of the creature counts for both. |
| `joins_services` | In a sub-agent, its `runtime_services` go before those of the creature. |
| `not_for_buds` | Keys of its state that a [bud](../guides/become-two.md) begins without. |
| `runs_code` | Whether it starts programs or runs code, for the security check. |

| Method | Answers |
|---|---|
| `option_schema()` (class method) | The [options](../guides/plugins.md#settings-of-a-plugin) with type, default, limits and text. |
| `current_options(values)` (class method) | The same values in the names of today, for an option that was renamed. |
| `standing()` | One word for its state now, which the page shows beside it where it has a text for it. |

A plugin can also bring parts of the web page and functions for them; see
[UI extensions](../guides/ui-extensions.md).

---

## Writing a plugin

Minimal lifecycle plugin:

```python
from kohakuterrarium.modules.plugin import BasePlugin, PluginBlockError

class GuardPlugin(BasePlugin):
    async def pre_tool_execute(self, args, **kwargs):
        if kwargs.get("tool_name") == "bash" and "rm -rf" in args.get("command", ""):
            raise PluginBlockError("unsafe command")
        return None  # keep args unchanged
```

Register in a creature config:

```yaml
plugins:
  - name: guard
    type: custom
    module: ./plugins/guard.py
    class: GuardPlugin
```

Enable/disable at runtime via `/plugin toggle guard` (see
[User commands in builtins.md](builtins.md#user-commands)) or the HTTP
plugin toggle endpoint.

---

## See also

- Concepts:
  [plugin](../concepts/modules/plugin.md),
  [patterns](../concepts/patterns.md).
- Guides:
  [plugins](../guides/plugins.md),
  [custom modules](../guides/custom-modules.md).
- Reference: [python](python.md), [configuration](configuration.md),
  [builtins](builtins.md).
