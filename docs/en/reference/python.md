---
title: Python API
summary: The public kohakuterrarium surface: errors, Agent, turn results, the Terrarium engine, Creature, sessions, packages, browser, compose, validate, and testing.
tags:
  - reference
  - python
  - api
---

# Python API

The reference for the public Python surface.
`tests/unit/test_docs_python_reference.py` checks most names on this page, and
their parameters, against the source.

Everything you normally need is importable from the package root:

```python
import kohakuterrarium as kt

kt.Agent          # single-agent runtime
kt.Terrarium      # multi-agent engine
kt.Creature       # running-agent handle inside the engine
kt.Studio         # management facade (catalog / sessions / persistence)
kt.tool           # @kt.tool: plain function -> agent tool
kt.FunctionTool   # the class @kt.tool produces
kt.SessionReader  # read-only .kohakutr inspection
kt.SessionStore   # raw session persistence
kt.TurnResult, kt.TextChunk, kt.Activity, kt.TurnEnded   # turn surface
kt.EngineEvent, kt.EventKind, kt.EventFilter             # engine events
kt.ConnectionResult, kt.DisconnectionResult              # topology results
kt.errors         # typed exception hierarchy
kt.validate       # pre-flight validation helpers
kt.ContextSnapshot                                       # a copy of a conversation
kt.__version__    # the version of KT
```

`compose`, `packages`, `browser` and `testing` are subpackages that you import yourself
(`from kohakuterrarium import packages`,
`from kohakuterrarium.compose import agent, factory, pure`,
`from kohakuterrarium.testing.llm import ScriptedLLM`).

Narrative walkthroughs: [programmatic usage](../guides/programmatic-usage.md),
[Flows in Python](../guides/composition.md), [sessions](../guides/sessions.md),
[packages](../guides/packages.md). `Studio` is covered in
[guides/studio](../guides/studio.md) and [concepts/studio](../concepts/studio.md).

---

## Errors & strictness

Module: `kohakuterrarium.errors`. Every error the framework raises on a
programmatic surface derives from `KTError`, so one `except` catches
them all. Many subclasses ALSO derive from the builtin exception the
same failure historically raised (`FileNotFoundError` / `ValueError` /
`TimeoutError`), so existing `except` sites keep working.

- `KTError`: base class for every KohakuTerrarium error.
- `InstallNotWholeError(KTError, ImportError)`: a library KT needs is missing or does not fit; the message names it and the command that repairs the install. Raised where a name is taken from `kohakuterrarium` itself (`from kohakuterrarium import Agent`).
- Configuration:
  - `ConfigError(KTError, ValueError)`: invalid agent / terrarium config content.
  - `ConfigNotFoundError(ConfigError, FileNotFoundError)`: config path or `@pkg` ref not found.
  - `ClosedPathError(ConfigError, PermissionError)`: the config, or a file it names, lies in a folder closed to creatures.
- Packages:
  - `PackageError(KTError, RuntimeError)`: base for package-system errors.
  - `PackageRefError(PackageError, ValueError)`: malformed `@` reference.
  - `PackageNotInstalledError(PackageError, FileNotFoundError)`: `@<pkg>/...` names an uninstalled package.
  - `PackagePathNotFoundError(PackageError, FileNotFoundError)`: package exists, sub-path doesn't.
- LLM:
  - `LLMError(KTError)`: provider construction or call failure.
  - `LLMNotConfiguredError(LLMError, ValueError)`: no usable LLM resolves (missing key, unknown profile).
  - `ProviderMissingError(LLMNotConfiguredError)`: the model names a provider that is not set up.
  - `NoModelYetError(LLMNotConfiguredError)`: no model is connected and none is named.
  - `UnusableResponseError(LLMError)`: the provider declined the request, or finished a response the turn cannot use (schema never matched, or no answer within the output limit); carries `reason`, `category`, `declined` and `keep_text`.
  - `CutCallError(UnusableResponseError)`: the output limit cut an answer inside a tool call; carries the name of the call in `tool`, the number of characters in `size`, and pieces of its arguments in `start` and `end`.
  - `CutThoughtError(UnusableResponseError)`: the whole output limit went into thinking, before a word or a call.
  - `ResponseStreamError(LLMError)`: a response failed or ended without a confirmed end; `code` is `response_unconfirmed`, `response_failed` or `response_incomplete`.
  - `ForeignAnswerError(LLMError)`: what answered at the address is not a model's service; carries `address`, `body` and `status_code`.
  - `MediaReferenceError(LLMError)`: a picture or file that the request needs cannot be read.
- Sessions:
  - `SessionError(KTError)`: persistence / resume failure.
  - `SessionNotResumableError(SessionError, ValueError)`: file exists but cannot be resumed.
  - `SessionNotFoundError(SessionError, NotFoundError, FileNotFoundError)`: named session doesn't exist.
  - `SessionDamagedError(SessionNotResumableError, ConflictError)`: the file is damaged; `damage` is `repairable` when a resume can recover something, else `unreadable`.
  - `SessionLockedError(SessionError, ConflictError, RuntimeError)`: another writer has the file open; `holder_pid` when it is known.
  - `GraphManifestError(SessionNotResumableError)`: the saved graph cannot be used. Below it are `GraphManifestVersionError` and `GraphManifestPersistenceError`.
- Turn execution:
  - `TurnError(KTError)`: a turn failed (provider error, unrecoverable tool crash).
  - `TurnTimeoutError(TurnError, TimeoutError)`: turn exceeded its `timeout=` budget and was cancelled.
  - `HeldUpError(KTError, RuntimeError)`: code of a package ran without an `await` until KT [ended it](../guides/serving.md#when-the-server-stops-responding); `seconds`, and `place`, the line it was at.
  - `FlowStoppedError(TurnError)`: a person stopped a creature that was a step of a [pipeline](#compose), and with it the pipeline.
  - `NotDoneError(TurnError)`: `.until()` used up its rounds; `last` is the last output.
  - `AgentNotRunningError(KTError, RuntimeError)`: operation needed a started agent.
  - `WrongLoopError(KTError, RuntimeError)`: a turn was asked for from another event loop than the one the agent runs in.
  - `ShutdownIncompleteError(KTError, TimeoutError)`: `stop` returned before every task had settled; `report` is the `ShutdownReport`.
  - `ConversationSealedError(KTError, RuntimeError)`: something wrote to the conversation after such a stop.
  - `HistoryMutationConflictError(ConflictError)`: an edit, a regenerate or a change of branch cannot run now, for example during a turn; carries `code` and `data`.
- MCP:
  - `MCPError(KTError)`: base for MCP server entry and connection failures.
  - `MCPConfigError(MCPError, ConfigError)`: invalid entry (unknown transport, unset `${VAR}`).
  - `MCPConnectionError(MCPError, ConnectionError)`: server unreachable or rejected the handshake; carries `server`, `url`, `status`.
  - `MCPCommandNotFoundError(MCPConnectionError, FileNotFoundError)`: a stdio server's command could not be started.
  - `MCPTimeoutError(MCPConnectionError, TimeoutError)`: handshake did not finish within `connect_timeout`.
- Request-shaped (used by the studio tier; the HTTP adapter maps them
  to status codes): `NotFoundError(KTError, KeyError)`,
  `InvalidRequestError(KTError, ValueError)`, `ConflictError(KTError)`. More precise ones:
  `ArtifactDeletedError(NotFoundError)`, `ChannelRenameError(ConflictError)` and
  `WorkspaceMoveError(ConflictError)` with `code`, `WorkspaceFileError(KTError)` with
  `code`, `ProjectsFileError(KTError, RuntimeError)`, and
  `UnansweredError(KTError, ConnectionError)` when a machine gave no answer (`machine`, `code`).
- Plugins: `PluginToolConflictError(ConflictError, ValueError)`: a plugin
  contributed a tool whose name is already registered.
- External creatures (a creature that another program runs): `ExternalCreatureError(KTError)`;
  below it `ExternalCreatureUnsupportedError` (it cannot do this),
  `ExternalBackendBindingError(ExternalCreatureError, LLMNotConfiguredError)` (its
  provider was used as a model for another creature) and `ModelSelectionRestrictedError`
  (it does not allow this model).
- Output: `RendererUnavailable(KTError, RuntimeError)`: no attached output can draw the
  renderer that was asked for.
- `PluginBlockError`, which a plugin raises to refuse a call, is in
  `kohakuterrarium.modules.plugin`.

**Strict by default.** Programmatic constructors (`Agent.build`,
`Agent.from_path`, `Terrarium.add_creature`, `Terrarium.apply_recipe`)
take `strict: bool = True`: an unresolvable LLM, unknown tool, broken
plugin, or a trigger or sub-agent entry that cannot be loaded raises
instead of degrading silently. Interactive
frontends pass `strict=False`. `Agent.run` / `Creature.run` raise
`TurnError` / `TurnTimeoutError` on failure unless you pass
`raise_on_error=False`.

```python
import kohakuterrarium as kt

try:
    agent = await kt.Agent.build("@kt-biome/creatures/general")
except kt.errors.KTError as e:
    print(f"setup failed: {e}")
```

---

## Agent

Module: `kohakuterrarium.core.agent` (re-exported as
`kohakuterrarium.Agent`). The single-agent runtime: LLM controller,
tools, triggers, sub-agents, I/O.

Construction:

- `await Agent.build(config, *, llm=None, pwd=None, works_at=None, package_tools_here=None, io="config", strict=True, tools=None, plugins=None, subagents=None, outputs=None, user_commands=None, input_module=None, output_module=None, session=None, environment=None) -> Agent`:
  the canonical programmatic constructor.
  - `config`: config folder path, `@pkg/...` reference, or an
    `AgentConfig` instance.
  - `llm`: provider instance (e.g. `ScriptedLLM`), selector string
    (profile / preset name, `provider/model[@variations]`, or `default` for
    the user's default model),
    `LLMProfile`, or `None` (resolve from config).
  - `works_at`, `package_tools_here`: let its tools [work at another place](../guides/work-elsewhere.md), as the fields of the config do.
  - `io`: `"config"` (boot I/O as declared), `"none"` (input
    suppressed), `"headless"` (input suppressed AND default output
    silenced; the batch default). Explicit `input_module` /
    `output_module` win over `io`.
  - `pwd`: the folder the creature works in; without one the folder of the
    process. When it does not exist the creature starts all the same, and a
    `MissingFolderWarning` names the folder.
  - `tools` / `plugins` / `subagents`: instances registered before
    the system prompt aggregates (`kt.tool` adapters, `BasePlugin`
    objects, `SubAgentConfig`s).
  - `outputs`: extra named outputs `{name: OutputModule}`;
    `user_commands`: extra slash commands `{name: UserCommand}`.
  - Returns a configured agent that is **not started**.
- `Agent.from_path(config_path, *, input_module=None, output_module=None, session=None, environment=None, llm=None, pwd=None, strict=True, tools=None, plugins=None) -> Agent`:
  sync low-level constructor; prefer `build` in new code.

Lifecycle:

- `async with agent:` starts it and stops it at the end; or pair
  `await agent.start()` / `await agent.stop()` yourself.
- `await agent.run_forever()`: the autonomous main loop
  (input module + triggers drive the agent until the input exits).
  This is what `kt run` does; one-shot scripts use `run` instead.
- `await agent.stop(*, grace=None, force=False) -> ShutdownReport`: without `grace` it
  waits until everything has ended. With `grace` (seconds) it cancels what still runs
  then, and with `force=True` at once. It raises `ShutdownIncompleteError` when it had
  to force something or something did not end.
- `agent.interrupt()`: cancel the active turn (non-blocking). With
  `send_now=True` the user's next message tells the model which requests that
  cut off, so that it returns to them. `send_now="<pending_id>"` sends that queued
  message alone; the others stay queued.
- `await agent.interrupt_and_wait(*, timeout=10.0, send_now=False)`: the same, and wait
  until the turn has ended.
- `agent.pause()` / `agent.resume()`, read with `agent.paused`: a paused agent starts no
  turn; what arrives waits in the queue.

Turn drivers (see [Turn results & events](#turn-results--events)):

- `await agent.run(content, *, timeout=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`:
  `commands=True` reads text that starts with `/` as a slash command. A command
  that needs no turn gives an empty result.
- `agent.run_stream(content, *, timeout=None, source="programmatic", commands=False) -> AsyncIterator[TurnEvent]`
- `await agent.run_until_settled(content, *, timeout=None, idle_timeout=None, on_wait=None, wait_notice_every=None, enough=None, source="programmatic", raise_on_error=True, commands=False) -> TurnResult`:
  the turn, and every later turn that its background work brings back. `text` is the last
  reply; one ends where a result, a message or a timer joins the turn.
  `await agent.wait_until_settled(...)` waits without sending anything, and
  `agent.settled` says whether nothing is left. `enough`, asked every few seconds while
  only background jobs run, ends the wait of either with `True`.
- `await agent.run_event(event, *, timeout=None, raise_on_error=False) -> TurnResult`: a turn from a `TriggerEvent`.

Runtime extension (the model knows of each from its next request on):

- `agent.add_tool(tool, origin=None)`: registry + executor + prompt in one call; idempotent on `tool_name` (a re-add replaces the tool and its origin). `origin` is a `ToolOrigin` and defaults to `runtime`.
- `agent.set_tool_enabled(name, enabled) -> bool`: turn a tool off or on for this agent (hidden from the model, refused when called, saved with the session); returns whether the state changed. An unregistered name raises `NotFoundError`. Read with `agent.is_tool_enabled(name)` and `agent.disabled_tools`.
- `await agent.add_plugin(plugin, *, enabled=True)`: fires the plugin's `on_load` even when added after `start()`.
- `agent.add_subagent(config)`: register a `SubAgentConfig`; the model can call it from the next turn. A config of the same name is replaced.
- `agent.remove_subagent(name) -> bool`: withdraw a sub-agent; its running jobs finish. Returns whether it was registered.
- `await agent.add_trigger(trigger, trigger_id=None) -> str` / `await agent.remove_trigger(id_or_trigger) -> bool`: add and start a trigger, or stop and remove it.
- `agent.set_system_prompt_section(owner, content)`: a part of the prompt that `owner` manages; empty `content` removes it. `agent.update_system_prompt(content, replace=False)` adds to the prompt, or stands instead of all of it.
- `agent.add_slip(text, *, source, key=None, in_summary=False, meta=None, lasting=False, any_branch=False) -> str`: give the model a text with its next request that the user does not see in the conversation; `agent.withdraw_slip(id)` takes it back while it waits.
- `agent.refresh_system_prompt()`: compose the prompt from what holds now. Once a request has carried the prompt, the model reads the difference beside its newest message, and the prompt itself changes with the next compaction.
- `agent.get_system_prompt() -> str`: the prompt that holds now. `agent.prompt_changes() -> list[str]` names the parts that the sent prompt does not have yet.

Other runtime controls:

- `agent.post_event(event) -> asyncio.Future | None`: queue a `TriggerEvent` at once, from any task of the agent's loop. The future ends with the turn that took the event; `None` when the agent takes no more events.
- `agent.controller.conversation.change(message, **fields) -> Message`: put a message with these `fields`, such as `content`, in the place of `message`, and return it. A `Message` itself never changes; setting a field raises `FrozenInstanceError`. `get_messages()` lists what stands there.
- `agent.waiting_events -> list[dict]`: what waits for the running (or paused) agent, oldest first: `id`, `kind`, `from`, `channel`, `preview`, `editable`; of a user message with files also `files` (their names) and `text` (its words).
- `await agent.inject_input(content, source="programmatic", pending_id=None) -> bool`: push input without consuming output. `False` when the running turn takes it along instead of a turn of its own.
- `agent.edit_pending(pending_id, content) -> bool` / `agent.cancel_pending(pending_id) -> bool`: change or drop a message that still waits.
- `await agent.regenerate_last_response(...)`, `await agent.edit_and_rerun(message_idx, new_content, ...) -> bool`, `await agent.rewind_to(message_idx)`, `await agent.select_branch(turn_index=None, branch_id=None) -> int`: answer again on a new branch, change a message and rerun, drop what came after, go on from a recorded branch. They raise `HistoryMutationConflictError` while the agent is busy.
- `await agent.conversation_records() -> list[ConversationRecord]`: what happened on the current branch, oldest first ([fields](plugin-hooks.md#what-a-plugin-can-ask-of-its-creature)).
- `agent.turn_input_ids -> tuple[str, ...]`: pending ids of the fresh user inputs the running turn has claimed, oldest first; an input folded mid-turn is listed from the moment it is claimed, even if it turns out empty. `()` when no turn is running. Reruns (regenerate / edit) and inputs without a string id are left out.
- `agent.switch_model(profile_name) -> str` / `agent.llm_identifier() -> str`
- `agent.attach_session_store(store, *, capture_activity=True)`: wire a `SessionStore` sink.
- `agent.set_output_handler(handler, replace_default=False)`
- Properties: `is_running`, `tools`, `subagents`, `conversation_history`.

```python
import kohakuterrarium as kt

agent = await kt.Agent.build("@kt-biome/creatures/general", io="headless")
await agent.start()
try:
    result = await agent.run("Summarize ./README.md", timeout=300)
    print(result.text)
finally:
    await agent.stop()
```

### Context snapshots

- `agent.capture_context() -> ContextSnapshot` is **synchronous**: do not await it.
  It captures a detached, immutable snapshot of the effective conversation branch
  without changing the parent. Unfinished native-tool groups are excluded so the
  captured prefix is provider-valid.
- `creature.capture_context() -> ContextSnapshot` and
  `engine.capture_context(creature) -> ContextSnapshot` synchronously forward to
  that creature's agent.
- `ContextSnapshot` is exported from `kohakuterrarium`. `messages` and
  `provenance` return fresh decoded containers; mutating them cannot mutate the
  snapshot or parent. `to_dict()` / `ContextSnapshot.from_dict(data)` provide a
  serializable round trip. `conversation()` creates a separate `Conversation`.
- Provenance records the source agent, branch path/view, turn and branch IDs,
  event watermark, session path, and model where available. It describes where
  the context came from; it is not a live reference to the source branch.

```python
from kohakuterrarium import ContextSnapshot

snapshot = agent.capture_context()
serialized = snapshot.to_dict()
restored = ContextSnapshot.from_dict(serialized)
side_context = restored.conversation()
```

Snapshot capture itself makes no LLM call. The default-on `fork` sub-agent uses
one when dispatched, then requires an isolated provider (a distinct instance
returned by `fork()` for the inherited model). Providers without that isolation
are rejected rather than reused. `/btw` exposes a retained user-audience side
conversation; neither its question nor answer enters the parent's LLM input.
See the [sub-agent guide](../guides/sub-agents.md#context-forks-and-btw) for
limits, continuation, persistence, and `fork_enabled: false`.

### `@kt.tool` / `FunctionTool`

Module: `kohakuterrarium.modules.tool.function` (re-exported as
`kohakuterrarium.tool` / `kohakuterrarium.FunctionTool`). Turns a plain
sync or async function into an agent tool: name from the function name,
description from the first docstring line, JSON-schema parameters from
the type hints. Sync functions run via `asyncio.to_thread`. A `context`
parameter receives the `ToolContext`.
What the function returns becomes text. Return an `ImagePart`, or a list with
parts in it (`["Here it is:", ImagePart(url=...)]`), to show the model a picture.

- `tool(fn=None, *, name=None, description=None, execution_mode=ExecutionMode.DIRECT, url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False) -> FunctionTool | decorator`:
  works as `@tool`, `@tool(name=..., description=...)`, or a direct
  call `tool(existing_fn)`. The network keywords set the same-named
  `BaseTool` attributes the sandbox plugin gates on (see
  [Custom modules](../guides/custom-modules.md#network-use)).
  `changes_nothing` is `True`, or a function of the arguments, for calls that need no approval.
- `FunctionTool(fn, *, name=None, description=None, execution_mode=..., url_arguments=(), network_hosts=(), network_access=False, changes_nothing=False)`: the class behind it.

```python
import kohakuterrarium as kt

@kt.tool
def check_stock(item: str) -> str:
    """Look up how many units of an item are in stock."""
    return f"{item}: 3 in stock"

agent = await kt.Agent.build("@kt-biome/creatures/general", tools=[check_stock])
```

---

## Turn results & events

Module: `kohakuterrarium.core.turn` (all four types re-exported from
the package root). The typed observation surface returned / yielded by
`run`, `run_stream`, and `attach`.

- `TurnResult`: outcome of one full turn:
  - `status: str`: `"ok"` | `"error"` | `"timeout"` | `"interrupted"` |
    `"stopped"` (a plugin ended the turn; `error` says why) | `"rejected"` (the turn
    never ran: the agent is stopped or paused).
  - `ok: bool`: property, `status == "ok"`.
  - `text: str`: all that the creature said, with a paragraph between what comes
    before and after a tool call. The `TextChunk`s of a stream come as the model writes them.
  - `error: str | None`: failure detail when status != ok.
  - `tool_calls: list[Activity]`: the `tool_start` / `tool_done` / `tool_error` activities.
  - `activities: list[Activity]`: every non-text event of the turn.
  - `usage: dict | None`: token usage when the provider reported it.
  - `duration_s: float`
  - `error_details: dict`: what is known of a failure besides `error`. `refusal` is what the
    model's service said no to: its `kind` (`key`, `credit`, `model`, `context` ...) and what it `said`.
  - `interrupted_by_user: bool`: whether a person interrupted the turn.
  - `correlation_id: str | None`: which event this turn answered.
- `TextChunk`: `text: str`; one streamed piece of assistant text.
- `Activity`: `kind: str`, `detail: str`, `metadata: dict`; a
  non-text event (`tool_start`, `tool_done`, `tool_error`,
  `subagent_start`, `subagent_done`, `processing_start`,
  `processing_end`, `processing_error`, `session_info`, `ask_text`,
  `assistant_image` with its `url`, `file_note` for what the session has to say
  beside the answer, such as a plugin that failed, ...).
- `TurnEnded`: `result: TurnResult`; terminal event of a `run_stream`.
- `TurnEvent = TextChunk | Activity | TurnEnded`: the union the
  streams yield.
- `AgentEventStream`: the observer behind
  `Creature.attach()`: async context manager + async iterator of
  `TurnEvent`s; non-destructive and multi-consumer. It ends when the
  creature stops.

Semantics worth knowing:

- `run` raises `TurnTimeoutError` for `"timeout"` and `TurnError` for `"error"`; the
  other results are returned. Pass `raise_on_error=False` to always get the
  `TurnResult` and branch on `result.status` yourself.
- `timeout=` actually **interrupts** the turn (the controller loop is
  cancelled and unwound); it does not abandon a still-burning turn. It counts
  from the call, the wait behind a running turn included, and cleaning up may take
  up to ten seconds more. Time spent on a question somebody can answer does not count.
- `run_stream` never raises mid-iteration: errors surface as
  `Activity(kind="processing_error")` and in the final
  `TurnEnded(result)`. To leave the loop early, wrap the stream in
  `contextlib.aclosing`, so that the turn is interrupted at once.

```python
async with await kt.Agent.build("@kt-biome/creatures/general", io="headless") as agent:
    async for ev in agent.run_stream("Refactor utils.py"):
        match ev:
            case kt.TextChunk(text=t):
                print(t, end="", flush=True)
            case kt.Activity(kind="tool_start", detail=d):
                print(f"\n[tool] {d}")
            case kt.TurnEnded(result=r):
                print(f"\n[done: {r.status}]")
```

---

## Terrarium engine

Module: `kohakuterrarium.terrarium.engine.engine` (re-exported as
`kohakuterrarium.Terrarium`). The multi-agent runtime engine. It hosts
every running creature in the process; a solo agent is a 1-creature
graph.

Construction:

- `Terrarium(*, pwd=None, session_dir=None, drive_config=None, drive_registrations=None, drive_store=None, host_resources=True, data_dir=None, limits=None, served=False)`: bare engine.
  - `session_dir` turns on **autosession**: every new graph gets a
    `.kohakutr` file there. A creature added alone names it after its id
    (`<creature_id>.kohakutr`); the graph of a recipe, and what a merge or a split
    makes, after the graph (`<graph_id>.kohakutr`).
  - `data_dir`: where plugins of its creatures keep files that outlive a
    session; without it they use the config directory.
  - `drive_config`, `drive_registrations`, `drive_store`: see
    [Drives in Python](../guides/programmatic-drive.md). `from_recipe`, `resume` and
    `with_creature` take them too.
  - `host_resources=False`: its creatures may not use what belongs to the whole computer,
    such as the installed browser ([Host-wide resources](../guides/ui-extensions.md#host-wide-resources)).
  - `limits`: a `kohakuterrarium.utils.limits.Limits`, what an account may do. `None`: no limits.
  - `served=True`: somebody sees what creatures ask, so a question waits for its answer.
- `await Terrarium.from_recipe(recipe, *, pwd=None, llm=None, io="config", session=None) -> Terrarium`:
  engine with a recipe applied (`TerrariumConfig` or YAML path / `@pkg` ref);
  the arguments are those of `apply_recipe`.
- `await Terrarium.resume(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False) -> Terrarium`:
  fresh engine + adopt a saved session (`SessionStore` or path;
  `llm` is a selector string or a provider). `io` as in `add_creature`; the
  default leaves out the saved config's input. `workspace_overrides` gives single
  creatures another folder and does not go with `pwd` ([Sessions](../guides/sessions.md#cli-resume)).
  `missing_images` is `"warn"`, `"ignore"` or `"error"` for pictures whose files are gone.
  `use_all_parts=True` uses what only the file of
  [a session from elsewhere](../guides/sessions.md#a-session-from-elsewhere) names; without it
  that is left out, with a `LeftOutWarning`.
- `await Terrarium.with_creature(config, *, pwd=None, io=None) -> tuple[Terrarium, Creature]`:
  engine + one creature in one call; `io` as in `add_creature`.
- `async with Terrarium() as engine: ...`: `__aexit__` calls `shutdown()`.

Creature CRUD:

- `await engine.add_creature(config, *, graph=None, creature_id=None, llm=None, pwd=None, works_at=None, package_tools_here=None, start=True, is_privileged=None, parent_creature_id=None, spawn_limit=None, io=None, strict=True, session=None, name=None, tools=None, plugins=None) -> Creature`
  - `config`: path / `@pkg/...` ref, `AgentConfig`, `CreatureConfig`,
    or a pre-built `Creature` (build-time kwargs raise on a pre-built one).
  - `session`: persistence control: a path mints a store at exactly
    that file; `True` mints in the default session dir
    (`session_dir`, else `KT_SESSION_DIR`, else `sessions` in the config directory); `False`
    disables persistence even under autosession; a `SessionStore`
    attaches as-is; `None` (default) follows the engine (autosession /
    graph's existing store / nothing).
  - `is_privileged`: the creature changes the whole graph with the `group_*`
    tools, not only its own team. `None` (default) means yes, unless
    `parent_creature_id` names the creature that spawned it. Never demotes a
    pre-built creature.
  - `spawn_limit`: how many creatures may live below it; only lowers what its
    place in the line and its config give.
  - `io`: by default `"config"` (the declared input and output run) for a path
    or an `AgentConfig`, and `"none"` for a `CreatureConfig`, which then uses its
    declared input only with `io="config"`. `"hosted"` is `"none"` without the
    output that prints on the terminal: what `Studio` and the servers use.
  - `llm` / `strict` / `tools` / `plugins`: same contract as `Agent.build`.
  - `works_at`, `package_tools_here`: let its tools [work at another place](../guides/work-elsewhere.md), as the fields of the config do.
  - `name`: spawn-time display-name override.
- `await engine.remove_creature(creature, *, split=True, subtree=False)`: stop + remove (the copies of
  projects that stay of removed buds: `engine.copies_left(creature_ids)`); may
  auto-split the graph (`split=False` keeps it one). Its children and channels go to its
  creator; `subtree=True` removes everything below it too.
- `await engine.bud(creature, *, name="", turn=None, branch=None, folder="", task="", word="") -> Creature`:
  a second creature with the same conversation, settings and notes, in the same
  graph; the first one is not interrupted. It needs a session. It begins after
  `turn`, else with everything up to now. `folder` is `"own"` (a worktree of the
  Git project), `"same"`, or empty for the first where there can be one. `task`
  is said to the new one, `word` to the first. See
  [One creature becomes two](../guides/become-two.md).
- `await engine.give_back(bud) -> Creature`: it writes down what its original should
  know and leaves. Returns the original, before that turn is over.
- `await engine.set_spawn_budget(creature, *, limit=..., first=..., ratio=...)`:
  change how many creatures may live below it (`limit`), or below each one of its
  whole line (`first`, `ratio`). `"unlimited"` removes a limit, `"default"` clears
  what was set.
- `engine.get_creature(creature_id) -> Creature` / `engine.list_creatures() -> list[Creature]`
- Pythonic accessors: `engine[id]`, `id in engine`, `for c in engine`, `len(engine)`.

Channels and topology (all graph channels are broadcast: every
listener receives every send):

- `await engine.add_channel(graph, name, description="", *, direct=False, creator=None, closed=None) -> ChannelInfo`
- `await engine.update_channel(graph, name, *, description=None, closed=None) -> ChannelInfo`:
  `None` keeps a field. Into a closed channel only its creator's side and
  privileged creatures add members.
- `await engine.rename_channel(graph, old, new) -> str`
- `await engine.remove_channel(graph, name) -> TopologyDelta`: may auto-split.
- `await engine.connect(sender, receiver, *, channel=None) -> ConnectionResult`:
  cross-graph connect auto-merges (environments union, session stores merge).
- `await engine.join_channel_graph(creature, graph_id, channel) -> str`: bring the graph of a creature into that of a
  channel, so that it can be wired there; returns the graph's id.
- `await engine.enroll_members(graph) -> str`: keep all present members of a graph together, also without a common
  channel, until one is removed.
- `await engine.disconnect(sender, receiver, *, channel=None) -> DisconnectionResult`:
  the receiver stops listening; the sender leaves the channel when nobody else
  listens to it. May auto-split (each side gets its own store copy).
- `engine.environment(graph) -> Environment`: public handle for a
  graph's live environment (raises `KeyError` on unknown graph).
- `engine.channel(graph, name)`: live broadcast-channel handle (or
  `None`): `await ch.send(ChannelMessage(...))` to seed a graph,
  `ch.history` to observe traffic.
- `engine.get_graph(graph_id) -> GraphTopology` / `engine.list_graphs() -> list[GraphTopology]`
- `await engine.assign_root(creature, *, report_channel="report_to_root") -> RootAssignment`:
  elevate a creature to the privileged node of its graph and wire
  report channels.

Recipes and resume-into:

- `await engine.apply_recipe(recipe, *, graph=None, pwd=None, llm=None, strict=True, start=True, session=None, session_name="", creature_builder=None, created_ids=None, io="config", on_applied=None) -> GraphTopology`:
  `io` is `"config"` (each creature's declared input runs, except one that
  reads the terminal), `"none"`, `"hosted"` or `"headless"`, as in `add_creature`.
  `session` follows the `add_creature` contract but mints one
  terrarium-typed store for the whole graph, which a non-empty
  `session_name` names from its first record on.
- `await engine.adopt_session(store, *, pwd=None, workspace_overrides=None, llm=None, io="none", missing_images="warn", image_repair_confirmation=None, use_all_parts=False, graph_id=None, closed_members=()) -> str`:
  resume a saved session into this running engine; returns the
  `graph_id`. Saved ids are kept unless a live creature or graph has them;
  see [Ids after resuming](../guides/session-files.md#ids-after-resuming).
- `await engine.attach_session(graph, store)`: attach a
  `SessionStore` (or mint one at a path) to a graph.
- `engine.successor_of(graph_id) -> str | None`: the running graph that a merged one is part of now.
- `await engine.checkpoint_graph(graph) -> bool`: save the graph as it is now.

Lifecycle and output wiring:

- `await engine.start(creature)` / `await engine.stop(creature)` / `await engine.stop_graph(graph)`
- `await engine.wake(creature) -> bool`: start the creature unless it is
  running (no-op once shutdown began); True when it was started. User input
  from the web chat (WebSocket attach, HTTP chat, lab workers) and
  `TerrariumService.inject_input` / `chat` go through it, so a message to a
  stopped (not removed) creature reactivates it.
- `await engine.shutdown()`: stop everything, close every store the
  engine minted, terminate subscribers; idempotent.
- `await engine.wire_output(creature, target) -> str` / `await engine.unwire_output(creature, edge_id) -> bool`
- `engine.list_output_wiring(creature) -> list[dict]`
- `engine.set_limits(limits)` / `engine.set_host_resources(allowed)`: change what the constructor set.
- `engine.drives`: its [Drive runtime](../guides/programmatic-drive.md), or `None` when Drives are off.
- `await engine.wire_output_sink(creature, sink) -> str` / `await engine.unwire_output_sink(creature, sink_id) -> bool`

Observability:

- `engine.subscribe(filter=None) -> AsyncIterator[EngineEvent]`: the
  subscriber registers immediately at the call (events between
  `subscribe()` and the first `await` are buffered); breaking out
  de-registers; `shutdown()` terminates it.
- `engine.status()` (roll-up) / `engine.status(creature)` (per-creature dict).

Anywhere a `CreatureRef` / `GraphRef` is accepted you may pass the
object or its string id.

### Engine events

Module: `kohakuterrarium.terrarium.events` (re-exported from the root).
The engine bus carries **structure** events only; per-creature content
(text, tool activity) flows through the typed turn surface instead.

- `EventKind` (`str` enum): `CHANNEL_MESSAGE`, `TOPOLOGY_CHANGED`,
  `SESSION_KIND_CHANGED`, `CREATURE_ADDED`, `CREATURE_STARTED`,
  `CREATURE_STOPPED`, `CREATURE_TURN` (a turn began or ended; `payload` has
  `is_processing` and `turn`), `CREATURE_LOOK`, `CREATURE_PLACE` (another place to work at, or
  the line there was lost or found), `OUTPUT_WIRE_ADDED`, `OUTPUT_WIRE_REMOVED`,
  `PARENT_LINK_CHANGED`; for Drives `DRIVE_CREATED`, `DRIVE_UPDATED`, `DRIVE_ASSIGNED`, `DRIVE_UNASSIGNED`,
  `DRIVE_STATUS_CHANGED`, `DRIVE_PROPOSAL_PENDING`, `DRIVE_PROGRESS`, `DRIVE_READY`,
  `DRIVE_DELIVERY_ADMITTED`, `DRIVE_DELIVERY_ACKNOWLEDGED`, `DRIVE_DELIVERY_RETRYING`,
  `DRIVE_DELIVERY_DEAD_LETTERED`, `DRIVE_REGISTRATION_CHANGED`,
  `DRIVE_RUNTIME_RECONFIGURE_REQUIRED`, `DRIVE_ORPHANED`, `DRIVE_RETIRED`.
- `EngineEvent`: `kind`, `creature_id`, `graph_id`, `channel`,
  `payload: dict`, `ts: float`.
- `EventFilter(kinds=None, creature_ids=None, graph_ids=None, channels=None)`:
  fields AND-combine; `None` means "any"; `matches(ev) -> bool`.
- `ConnectionResult`: `channel`, `trigger_id`, `delta_kind`
  (`"nothing"` | `"merge"`), `graph_id`.
- `DisconnectionResult`: `channels: list[str]`, `delta_kind`
  (`"nothing"` | `"split"`).

```python
import kohakuterrarium as kt

async with kt.Terrarium(session_dir="runs/") as engine:
    alice = await engine.add_creature("@kt-biome/creatures/general", name="alice")
    bob = await engine.add_creature("@kt-biome/creatures/general", name="bob")

    # Subscribe BEFORE mutating: events emitted between subscribe()
    # and the first await are buffered, so none are lost.
    events = engine.subscribe(kt.EventFilter(kinds={kt.EventKind.TOPOLOGY_CHANGED}))
    result = await engine.connect(alice, bob, channel="alice_to_bob")
    assert result.delta_kind == "merge"   # two graphs became one
    ev = await anext(events)
    print(ev.kind, ev.payload)
```

---

## Creature

Module: `kohakuterrarium.terrarium.creature.host` (re-exported as
`kohakuterrarium.Creature`). The engine's handle for one running agent.
Returned by `add_creature` / `with_creature`; not constructed directly.

Attributes: `creature_id`, `name`, `agent: Agent`, `graph_id`,
`listen_channels`, `send_channels`, `is_privileged`,
`parent_creature_id`, `is_running`, `status` (one of `"not_started"`,
`"error"`, `"busy"`, `"idle"`, `"stopped"`).

Turn drivers (delegate to the underlying `Agent`):

- `await creature.run(content, **kwargs) -> TurnResult`: same
  `timeout=` / `raise_on_error=` semantics as `Agent.run`.
- `creature.run_stream(content, **kwargs) -> AsyncIterator[TurnEvent]`
- `creature.attach() -> AgentEventStream`: non-destructive,
  multi-consumer observer; captures out-of-band turns (triggers,
  channel messages) too:

  ```python
  async def listen(creature):
      async with creature.attach() as stream:
          async for ev in stream:
              print(ev)
  ```

- `creature.chat(message) -> AsyncIterator[str]`: text only (`async for piece in
  creature.chat("...")`); prefer `run` / `run_stream` in new code.
- `await creature.inject_event(event, *, correlation_id=None, timeout=None, raise_on_error=False) -> TurnResult`:
  a turn from a `TriggerEvent`; `creature.withdraw_event(correlation_id) -> bool`
  takes it back while its turn has not begun.
- `await creature.inject_input(message, *, source="chat")`: push
  input without consuming output.

Lifecycle / introspection:

- `await creature.start()` / `await creature.stop()`: idempotent.
- `creature.pause()` / `creature.resume()`: those of its agent.
- `creature.get_status() -> dict`: model, provider, session_id,
  tools, subagents, pwd, channels, privilege.
- `creature.get_log_entries(last_n=20)` / `creature.get_log_text(last_n=10)`:
  the newest entries (`timestamp`, `content`, `entry_type`, `metadata`) and the newest
  texts of a recipe member with [`output_log: true`](configuration.md#terrarium-config-terrariumyaml);
  empty for any other creature.

---

## Sessions

### `SessionReader`: read-only inspection

Module: `kohakuterrarium.session.readonly.reader` (re-exported as
`kohakuterrarium.SessionReader`). The one-stop read-only surface over a
`.kohakutr` file. Opens via `SessionStore.open_readonly`, so reading never
bumps `last_active` or flips `status`. Context-manager friendly.

- `SessionReader(path)`: raises `FileNotFoundError` if missing;
  `~` expands.
- Properties: `path: Path`, `meta: dict` (session_id, config_type /
  config_path, status, ...), `agents: list[str]`.
- `reader.events(agent=None) -> list[dict]`: the append-only event
  log; `None` concatenates every agent's events.
- `reader.conversation(agent=None) -> list[dict]`: the final
  conversation snapshot (OpenAI message dicts); `None` is the first agent's.
- `reader.channel_messages(channel) -> list[dict]`: one terrarium
  channel's history.
- `reader.turns(agent=None) -> list[TurnView]`: live-branch turns
  reassembled from the event log. `TurnView`: `index`, `user_text`,
  `assistant_text`, `tool_calls: list[dict]`, `source`, `ts`.
- `reader.search(query, *, mode="fts", k=10, agent=None) -> list[SearchResult]`:
  `mode` is `"fts"` (words), `"semantic"` (vectors, when they were built),
  `"hybrid"` (both) or `"auto"`; a session without an index returns no hits.
- `reader.index() -> int`: build the FTS index for `search` ad hoc, in a file
  of its own in `.kt-search` beside the session.
- `reader.close()`: or use `with SessionReader(...) as r:`.

```python
import kohakuterrarium as kt

async with kt.Terrarium() as engine:
    creature = await engine.add_creature(
        "@kt-biome/creatures/general", session="runs/student-42.kohakutr", io="headless"
    )
    await creature.run("Hello")

with kt.SessionReader("runs/student-42.kohakutr") as r:
    print(r.meta["status"], r.agents)
    for turn in r.turns():
        print(turn.user_text, "->", turn.assistant_text[:80])
```

### Engine-owned persistence and resume

Persistence is an engine feature, with no manual `SessionStore` +
`init_meta` + `attach_session` ceremony:

- `Terrarium(session_dir="runs/")`: autosession for every graph.
- `engine.add_creature(..., session="runs/x.kohakutr")`: per-creature
  store (path | `True` | `False` | `SessionStore` | `None`).
- `engine.apply_recipe(..., session=...)`: one store for the recipe graph.
- `await Terrarium.resume(store_or_path, ...)`:
  fresh engine from a saved session.
- `await engine.adopt_session(store_or_path, ...) -> str`:
  resume into a running engine.
- `await engine.shutdown()` closes every store the engine minted
  (files no longer get stuck at `status: "running"`).

`SessionStore` (module `kohakuterrarium.session.store`, re-exported at
the root) remains the raw layer:

- `SessionStore(path, *, flush_every_n_events=None, flush_every_n_seconds=None, writer_lock=False, read_only=False)`:
  open read-write. Several events go to disk together, after so many events or
  seconds; `None` takes the usual numbers. `writer_lock=True` refuses a second writer
  with `SessionLockedError`.
- `SessionStore.open_readonly(path)`: `close()` never mutates meta;
  use for every listing / preview consumer.
- `store.close(update_status=True)`: idempotent; `update_status=True`
  marks the session paused + bumps `last_active` (ignored on
  read-only stores).
- Event / conversation / state / channel / job accessors: see the
  [sessions guide](../guides/sessions.md).

---

## Packages

Module: `kohakuterrarium.packages`, a lazy facade (PEP 562): names
resolve on first attribute access so importing it stays cheap.

Install lifecycle:

- `ensure(spec, *, deps="auto") -> str`: idempotent install; returns
  the package name immediately if already installed (no version check,
  even for pinned specs). The right call at the top of a batch script.
- `install_package_spec(spec, editable=False, name_override=None, *, deps="auto") -> str`:
  `@name` / `@name@version` / `@source/name` resolve through the
  marketplace; git URLs and local paths fall through.
- `install_package(source, editable=False, name_override=None, ref=None, *, deps="auto") -> str`:
  git URL or local directory.
- `update_package(name, *, deps="auto") -> str`: a package from the marketplace
  installed without a version gets the newest one; a plain git clone is
  fast-forwarded. A package pinned to a version, an editable one and one that is no
  git clone are refused.
- `untried_note(name) -> str | None`: the sentence to show when the installed version
  was not tried with this KT.
- `uninstall_package(name) -> bool`

`deps` is the Python-dependency policy: `"auto"` installs the
manifest's `python_dependencies` + `requirements.txt` via
`sys.executable -m pip`; `"never"` skips them. An unknown policy or a
failed install raises `PackageError`.

Reference resolution and layout:

- `is_package_ref(path) -> bool`: is this an `@pkg/...` path ref?
- `resolve_package_path(ref) -> Path` / `resolve_any_path(path) -> Path`
- `packages_dir() -> Path`: the active packages directory; honours
  `KT_CONFIG_DIR` (default `~/.kohakuterrarium/packages`).
- `get_package_root(name) -> Path | None` / `find_package_root_for_path(path) -> Path | None`
- `list_packages()` / `get_package_modules(...)`

Manifest-slot resolvers: `resolve_package_tool`, `resolve_package_io`,
`resolve_package_trigger`, `resolve_package_command`,
`resolve_package_user_command`, `resolve_package_prompt`,
`resolve_package_skills`, `get_package_framework_hints`,
`resolve_package_drive_registration`, `list_package_drive_registrations`.

Typed errors re-exported: `PackageError`, `PackageRefError`,
`PackageNotInstalledError`, `PackagePathNotFoundError`.

```python
from kohakuterrarium import packages

packages.ensure("@kt-biome")                  # idempotent install
path = packages.resolve_package_path("@kt-biome/creatures/swe")
for pkg in packages.list_packages():
    print(pkg["name"], pkg["version"])
```

---

## Browser

Module: `kohakuterrarium.browser`, a lazy facade (PEP 562): importing
it loads no submodule and never Playwright. The runtime behind the
`browser` plugin, usable on its own; see
[guides/browser](../guides/browser.md#using-the-browser-from-your-own-tool-or-code).

Sessions and reads:

- `BrowserSession(options, *, downloads_dir=None, driver=None, external_check=None, ...)`:
  one lazily launched Chromium behind a filtering proxy. Operations run
  one at a time; the browser closes after `options.idle_close_s` idle and
  relaunches on the next call; `await session.close()` is final.
  `async with BrowserSession(...) as session:` closes it on exit.
  Without `downloads_dir`, downloads are cancelled.
  `external_check(host, port) -> str | None` is asked for every
  connection (a reason refuses it). `reach() -> Reach` says what may be opened
  besides the web; without it everything is.
- `await session.read_page(url, *, max_chars=1_000_000) -> PageRead`:
  load `url` in a temporary tab invisible to the session's other
  operations and return it as data. Same URL check, proxy and network
  policy as `navigate`. Not isolated: the tab shares the session's
  cookies, storage, cache and service workers.
- `await read_page(url, options=None, *, external_check=None, max_chars=1_000_000, driver=None) -> PageRead`:
  the same with a browser of its own, closed before it returns. Like
  `BrowserSession`, it applies no framework policy beyond `external_check`.
- `await read_page_for(context, url, options=None, *, max_chars=1_000_000, driver=None) -> PageRead`
  (module `kohakuterrarium.builtins.plugins.browser.reading`, not the
  facade): the read for framework tools. It takes the tool's `ToolContext`
  and applies the checks the browser plugin applies to its own calls,
  whether or not the plugin is loaded: `BrowserUnavailableError` before any
  launch when the sandbox requires OS confinement or `options` ask for host
  resources the creature may not use, the bundled Chromium only for such a
  creature, the sandbox's network rules on every connection, no download
  written. The sandbox is the one among the context's runtime services when
  the call began: its option changes apply during the read, services added or
  removed afterwards do not.
- `PageRead`: frozen dataclass. `url` (final, after redirects),
  `status` (`int | None`), `title`, `html` (serialized DOM after
  scripts ran), `text` (`document.body.innerText`), `html_truncated`,
  `text_truncated`. Secrets configured in `options.secrets` and the
  values of the page's password fields are redacted from every field;
  the content is otherwise untrusted page text.
- `BrowserOptions`: frozen dataclass of the plugin's options;
  `BrowserOptions.from_mapping(dict)` validates plain data.
- `BrowserResult`: what the agent-facing operations (`navigate`,
  `snapshot`, `act`, `screenshot`, `evaluate`, `tab_*`) return; `text`
  is formatted for a model.

The agent's shared session:

- `BROWSER_SERVICE`: the `runtime_services` key the plugin publishes
  under (`"browser"`).
- `BrowserAccess`: protocol with `session` and
  `await prepare(context) -> BrowserSession`, which applies the
  publisher's per-call gates.
- `browser_access(context) -> BrowserAccess | None`
- `await agent_session(context) -> BrowserSession | None`: the agent's
  session for a tool call, `None` when no browser plugin is loaded.

Typed errors (all `BrowserError(KTError)`): `BrowserUnavailableError`
(Playwright or Chromium missing), `BrowserLaunchError`,
`BrowserClosedError`, `BrowserTimeoutError` (also a `TimeoutError`),
`BrowserStateLostError`, `NavigationBlockedError` (also a
`PermissionError`), `NavigationError`, `PageNavigatingError`.

<!-- kt-docs: not run: opens example.com -->
```python
from kohakuterrarium import browser

page = await browser.read_page(
    "https://example.com/",
    browser.BrowserOptions(allow_hosts=("example.com",)),
)
print(page.status, page.title, len(page.html))
```

---

## Compose

Module: `kohakuterrarium.compose`. Pipeline algebra over agents and
plain callables. Exports: `agent`, `factory`, `step`, `AgentRunnable`,
`AgentFactory`, `ResidentStep`, `CreatureStep`, `BaseRunnable`, `Runnable`,
`Pure`, `pure`, `Sequence`, `Product`, `Fallback`, `FailsWhen`, `Retry`,
`Router`, `Each`, `Until`, `First`, `first`, `Within`, `PipelineIterator`,
`Trace`, `StepRecord`, `StepEvent`, `FlowEnded`.

Agent wrappers:

- `await agent(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentRunnable`:
  persistent agent (conversation accumulates across calls); async
  context manager. `config` is an `AgentConfig`, a path, or an
  `@pkg/...` ref; `llm` follows the standard selector grammar. `io` is
  that of `add_creature`, with `"none"` as default: a piece of a pipeline
  does not read the keyboard. With
  `engine=None` a private `Terrarium` is created and torn down with the
  runnable; pass a shared engine to amortize startup (closing then only
  removes the creature).
- `factory(config, *, engine=None, pwd=None, llm=None, io="none") -> AgentFactory`:
  ephemeral. A fresh agent per call, destroyed after.
  Both also take the `drive_*` arguments of `Terrarium` for the private engine.
- `step(creature) -> ResidentStep`: a creature of a terrarium. It is not
  closed, and keeps its conversation and session.
- `.returns(kind, *, tries=3)`, on these three and on a sequence that ends with
  one: the answer as `kind`, a pydantic model or a type pydantic can check. An
  answer that does not fit goes back to the creature; after `tries` answers it
  raises `TurnError`.

A creature reads text as it is, tuples and lists as paragraphs, and models,
dataclasses and dicts as JSON. Text that starts with `/` is a command only when
the caller of the pipeline handed it in.

Operators (all return a `BaseRunnable`):

- `a >> b`: sequence; pipes output to input. Plain callables
  auto-wrap with `Pure`; a dict on the right becomes a `Router`.
- `a & b`: parallel product; returns a tuple. On the first failure
  the surviving siblings are **cancelled and awaited** before the
  exception propagates.
- `a | b`: fallback; on exception run `b` with the original input.
  When the fallback also fails, the primary's exception is chained as
  `__cause__`.
- `a * N`: retry up to `N` attempts (immediate). `FlowStoppedError` passes through
  `|` and `*`: what a person stopped is not tried again.
- `.retry(max_attempts, *, backoff=0.0, max_backoff=30.0)`: retry
  with exponential backoff (sleep doubles per attempt, capped).
- `.iterate(initial_input)`: async iterator feeding output back as
  the next input (`it.feed(value)` overrides the next input).
- `.map(fn)` / `.contramap(fn)`: post- / pre-transform.
- `.fails_when(predicate)`: raise `ValueError` when the predicate
  matches the output (turns a bad success into a fallback trigger).
- `.each(limit=None)`: takes a list or an async iterable and returns a list;
  the first failure stops the others.
- `.until(done, limit=None)`: at least one round; `done` may be async.
- `first(*steps)`: the first result; raises the last failure when all fail.
- `.within(seconds)`: raises `TurnTimeoutError`; waiting for a person does not
  count.

Runs with a record:

- `await flow.trace(x) -> Trace`: `value` (raises the failure), `ok`, `error`,
  `steps`, `tokens`, `usage` (tokens and cost, sub-agents included),
  `duration_s`; `str(trace)` has one line for each step.
- `flow.stream(x)`: yields `StepEvent(step, event)`, where `event` is a
  `TurnEvent`, and at the end `FlowEnded(trace)`.
- `StepRecord`: `name`, `input`, `output`, `error`, `turns` (a `TurnResult` for
  each turn; empty for a function), `usage`, `duration_s`.

```python
from kohakuterrarium.compose import agent, factory, pure

async with await agent("@kt-biome/creatures/swe", llm="default") as swe:
    pipeline = swe >> pure(str.strip) >> (lambda t: f"Review:\n{t}")
    result = await (pipeline.retry(3, backoff=1.0))("Implement the feature")
```

---

## Validate

Module: `kohakuterrarium.validate` (re-exported as
`kohakuterrarium.validate`). Pre-flight checks that raise typed errors
on the first problem; `kt doctor` is the CLI wrapper.

- `validate.config(path) -> AgentConfig`: agent config folder /
  `@pkg` ref parses with full strictness.
- `validate.terrarium_config(path) -> TerrariumConfig`: terrarium
  recipe parses.
- `validate.llm(selector=None) -> str`: selector resolves AND the
  provider constructs (credential check, no network); returns the
  canonical `provider/name[@variations]` identifier. Raises
  `LLMNotConfiguredError` / `ValueError`.
- `validate.creature(path, *, llm_binding=None) -> ValidationReport`:
  full dry-run build (`strict=True`, headless IO, never started).
  `ValidationReport`: `name`, `config_path`, `model_identifier`,
  `tools`, `plugins`, `subagents`, `warnings` (what the config says and KT
  does not use).
- `await validate.terrarium(path, *, llm_binding=None) -> TeamReport`: the same
  for the whole team of a recipe, wired as it would run. `TeamReport`: `name`,
  `config_path`, `creatures` (a `ValidationReport` each), `channels`, `warnings`.
- `validate.package(path=".") -> Checked`: a package folder with all that it lists, its
  creatures and its recipes; it need not be installed, and its code is imported. Raises a
  `PackageError` with one line for each fault. `Checked`: `name`, `parts` (how many of each
  kind), `faults`, `warnings` (each with `file`, `line`, `text`).
- `await validate.ping(selector_or_provider=None, *, timeout=30.0) -> str`:
  makes one minimal LLM round-trip and returns the reply text.
- `await validate.answers(selector, *, timeout=20.0) -> str`: sends one short request and
  returns the first text that comes back; faster than `ping`. These two are the ones
  that touch the network.

```python
import kohakuterrarium as kt

kt.validate.config("@kt-biome/creatures/general")
kt.validate.llm("openai/gpt-6.2-sol@reasoning=high")
report = kt.validate.creature("@kt-biome/creatures/general")
await kt.validate.ping("openai/gpt-6.2-sol")
```

---

## Testing

Module: `kohakuterrarium.testing`.

- `ScriptedLLM(script: list[ScriptEntry] | list[str] | None = None)`
  (module `kohakuterrarium.testing.llm`): a deterministic provider.
  **Prefer direct injection**: every construction entry point accepts
  the instance via `llm=`: `Agent.build(cfg, llm=ScriptedLLM([...]))`,
  `engine.add_creature(path, llm=...)`, `compose.agent(cfg, llm=...)`.
  Assertion surface: `call_count`, `call_log`,
  `last_messages`, `last_user_message`.
  `ScriptEntry(response="", match=None, delay_per_chunk=0, chunk_size=10, usage=None, breaks=False, find=None, calls=())`.
- `OutputRecorder` (`testing.output`): captures `writes` (whole texts), `streams`
  (streamed pieces) and `activities`; `all_text` and `stream_text` join them.
  `reset()` / `clear_all()`, `assert_text_contains(...)`, `assert_no_text()`,
  `assert_activity_count(...)`.
- `EventRecorder` (`testing.events`): `record`, `events`, `of_type`,
  `of_source`, `types_in_order`, `sources_in_order`, `count`, `clear`, `assert_order`, `assert_before`.
- `TestAgentBuilder` (`testing.agent`): fluent harness for unit-style
  agent tests (`with_llm_script`, `with_llm`, `with_builtin_tools`, `with_tool`,
  `with_system_prompt`, `with_session`, `with_output`, `with_named_output`,
  `with_ephemeral`, `build()`). `TestTerrariumBuilder` does the same for an engine.
- `ScriptedExternalCreature` (`testing.external`): an [external creature](../guides/external-creatures.md) that plays
  turns from a script instead of driving a program: `queue(...)`, `release()`, `is_parked`.
- `FakeChatApp` and `FakeChat` (`testing.chat_app`): a [chat app](../guides/custom-modules.md#chat-apps) in memory. `FakeChat`
  is the side of the people: `bot`, `place`, `write`, `react`, `edit`, `cut` (the connection breaks), `texts(place)`.
- `FakeClock(start)` (`testing.clock`): a clock that only the test moves, for timers and times:
  `await advance(seconds, settled)`, `set(now)`, `sleep(seconds)` for a computer that slept, `waiters`.
- `install_llm_seam`, `real_llm_providers`, `LLM_FACTORY_TARGETS`, `RealProviderBlocked` (`testing.llm_seam`):
  put `ScriptedLLM` in place of every provider of a test run. `install_llm_seam` returns an `LLMSeam`, whose `built`
  lists the models it handed out; `real_llm_providers` is a context in which real ones may be built.
- `FakeLLMProvider` (`testing.fake_llm_provider`): for tests that go through profiles and keys: it answers from the file
  `script_path` names, read anew for each turn, and keeps the `api_key` it was given.

The monkeypatch seam at `bootstrap.llm.create_llm_provider` +
`bootstrap.agent_init.create_llm_provider` remains only for paths where
the framework constructs agents internally (config files, resume,
recipes).

```python
import kohakuterrarium as kt
from kohakuterrarium.testing.llm import ScriptedLLM

agent = await kt.Agent.build(
    "@kt-biome/creatures/general", llm=ScriptedLLM(["Hello!"]), io="headless"
)
await agent.start()
result = await agent.run("hi")
assert result.text == "Hello!"
await agent.stop()
```

---

## See also

- Guides: [programmatic usage](../guides/programmatic-usage.md),
  [Flows in Python](../guides/composition.md),
  [sessions](../guides/sessions.md), [packages](../guides/packages.md),
  [studio](../guides/studio.md), [custom modules](../guides/custom-modules.md),
  [plugins](../guides/plugins.md).
- Tutorial: [first Python embedding](../tutorials/first-python-embedding.md).
- Reference: [cli](cli.md), [http](http.md),
  [configuration](configuration.md), [builtins](builtins.md),
  [plugin-hooks](plugin-hooks.md).
- Runnable scripts: [`examples/code/`](https://github.com/Kohaku-Lab/KohakuTerrarium/tree/main/examples/code);
  `batch_grading.py` is the canonical batch pattern.
