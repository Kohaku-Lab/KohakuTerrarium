---
title: External creatures
summary: Run an external agent harness as a creature, bind it to a package backend, and choose which KT interfaces it uses.
tags:
  - guides
  - creature
  - packages
---

# External creatures

An external creature is a creature whose controller (its reasoning loop and
its model) is an external agent harness: a program or service that runs its
own loop. A package implements it as a subclass of
`kohakuterrarium.external.ExternalCreature`.

`ExternalCreature` inherits KT's creature runtime class (`Agent`). The engine,
Studio, the HTTP/WS API, the web UI, the TUI, channels, output wiring and
sessions use it exactly like any other creature. Only one step changes: where a
normal creature runs KT's controller loop, an external creature calls the
subclass's `run_turn`.

Two packages bring one that is ready to use, with the program installed and signed in on this
computer: [`@kt-claude-code`](https://github.com/Kohaku-Lab/kt-claude-code) for Claude Code and
[`@kt-agy`](https://github.com/Kohaku-Lab/kt-agy) for Google Antigravity
(`kt install @kt-agy`, then `kt run @kt-agy/creatures/agy`).
[Connect Claude Code, Codex, agy and others](connect-agents.md) installs and starts them for you. The rest of this page is for writing
your own.

**The harness owns its loop.** KT never drives the harness step by step, and
never uses the harness or its backend as a model. Everything KT offers the
harness (tools, sub-agents, policy, approvals, output) is a service the
harness calls.

## Writing a subclass

```python
from kohakuterrarium.external import ExternalCreature


class MyHarnessCreature(ExternalCreature):
    interfaces = frozenset({"converse", "tools", "steer", "interrupt", "usage"})

    async def open_harness(self):
        self.client = await connect_to_harness(
            model=self.llm.model,
            system_prompt=self.host.system_prompt(),
            tools=self.host.tools(),
        )

    async def close_harness(self):
        await self.client.close()

    async def run_turn(self, inputs):
        async for event in self.client.turn([item.text for item in inputs]):
            if event.kind == "text":
                await self.host.emit_text(event.text)
            elif event.kind == "tool_call":
                result = await self.host.execute_tool(event.name, event.args, event.id)
                await self.client.send_tool_result(event.id, result.text, result.is_error)
            elif event.kind == "usage":
                await self.host.emit_usage({"context_used": event.used, "context_size": event.size})

    async def steer(self, inputs):
        await self.client.add_input([item.text for item in inputs])

    async def interrupt_turn(self):
        await self.client.cancel()
```

`run_turn` returns when the harness turn ends. Everything the harness says or
does is reported through `self.host`; KT turns it into the same output events,
activity and session records a normal turn produces.

## Subclass hooks

| Hook | Interface | Called |
| --- | --- | --- |
| `async open_harness()` | always | after the agent starts (retried on the next turn if it fails) |
| `async close_harness()` | always | after the agent stops |
| `async run_turn(inputs)` | `converse` | once per turn, with a list of `ExternalInput` |
| `async steer(inputs)` | `steer` | input that arrives while a turn runs; a user's message begins with KT's note that the current task still stands |
| `async interrupt_turn()` | `interrupt` | the user interrupts the running turn |
| `harness_state() -> dict` | `resume` | after every turn and on stop; saved in the session |
| `async restore_harness(state)` | `resume` | before the first turn of a resumed session, on the machine that saved the state; raises when it cannot go on with it |
| `harness_place() -> str` | `fork` | with `harness_state()`: where the harness's conversation stands after this turn, `""` when it cannot say |
| `async fork_harness(state, place)` | `fork` | when a copy of the session opens for the first time (the branch button under an answer, `/fork`), instead of `restore_harness`: go on in a copy of the conversation of `state`, cut after `place`, and leave the conversation itself alone; raises when no such copy can be made |
| `async set_model(model, options)` | `model` | before the next turn after a model switch |
| `async system_prompt_changed(prompt)` | `system_prompt` | `host.system_prompt()` is a new text: before the first turn, after the harness compacted (`compact_done`), after `update_system_prompt(replace=True)`, for another model, when no saved state was restored, and with a change after a day without a turn |

Declaring an interface whose hook is not implemented raises `TypeError` when
the class is defined, as does an unknown interface name or a missing
`converse`.

`ExternalInput` carries `text`, `kind` (the KT event type: `user_input`,
`channel_message`, `trigger`, ...), `images` (image parts with their bytes,
as `data:` URLs), `source`, `channel`, `sender`, the raw event `metadata`, and
`files`: the files, and without `images` the pictures, that `text` names with
their place on this machine.

## Interfaces and their defaults

`ExternalCreature.interfaces` is the subset a subclass implements. Every
interface can be left out; KT then applies the default below, and every other
part of KT keeps working unchanged.

| Interface | Declared | Not declared (default) |
| --- | --- | --- |
| `converse` | required | — |
| `system_prompt` | harness takes `host.system_prompt()`; a later change comes as text in front of the next input | harness uses its own prompt |
| `tools` | `host.tools()` / `host.execute_tool()` | harness gets no KT tools |
| `subagents` | `host.subagents()` / `host.run_subagent()` | no sub-agents offered |
| `triggers` | inputs carry the raw message text; `kind`, `channel`, `sender` say where it came from | trigger and channel events arrive as converse input, formatted like KT's controller formats them |
| `steer` | mid-turn input goes to `steer()` | mid-turn input is queued and becomes the next turn |
| `plugin_hooks` | `host.pre_tool_hook()` for harness built-in tools | built-ins get no KT plugin verdict (KT tools run through `execute_tool` always run the plugin chain) |
| `approvals` | `host.request_approval()` | no approval round-trips |
| `interrupt` | `interrupt_turn()` asks the harness to stop | interrupt only marks the turn and cancels the KT tool calls it awaits; the turn ends when the harness ends |
| `resume` | harness state saved and restored; on another machine, or when `restore_harness` raises, a new conversation begins and the chat says so (`resumes_anywhere = True` on the class: the state is valid on every machine) | a resumed session starts a fresh harness; the session history is still shown |
| `fork` | a copy of a session gets a copy of the harness's conversation, cut where the copy begins | the copy begins a new conversation, which is given what was said before as text; the chat says so. The same happens where no place is known, on another machine, or when `fork_harness` raises |
| `model` | an allowed switch goes to `set_model()` | model switch is refused with a clear message |
| `usage` | `host.emit_usage()` updates tokens, context fill and, with `cost_usd`, the dollars the agent reports. `prompt_tokens` is all input of the round, the cached part included; `context_used` is how full the context is | no usage updates |
| `activity` | `host.emit_activity()` shows built-in tool calls | built-in tool calls are not shown |
| `thoughts` | `host.emit_thought()` shows reasoning | reasoning is dropped |
| `images` | input images are passed; `host.emit_image()` shows images | `text` names each input image with the path of its file; output images are dropped |
| `compaction` | `emit_activity("compact_start" / "compact_done")` shows harness compaction | not shown |
| `history_edit` | the subclass overrides `regenerate_last_response`, `edit_and_rerun`, `rewind_to` | regenerate / edit / rewind / continuing another branch answer "not supported by this creature"; `/branch` switching also needs `select_branch` overridden |

Always true for an external creature: KT compaction is off (`/compact` answers
"Compaction not configured."), and LLM-level plugin hooks (`pre_llm_call`,
`post_llm_call`) never fire, because no KT model call happens. It cannot
[become two](become-two.md), because KT has only a part of its conversation; no
interface offers it.

## Host services

`self.host` is an `ExternalHost`.

- **`system_prompt()`**: the creature's rendered `system.md` (or a prompt set
  with `update_system_prompt(replace=True)`), the "Presenting your answer"
  section when a plugin contributes one, the group and MCP sections when the
  creature declares `tools`, and every `update_system_prompt` append. KT's tool
  inventory, tool docs, calling syntax, output format and execution model
  sections are never included. It returns the same text for as long as the harness's
  conversation goes on, so the harness's prompt cache stays valid; pass it on as it is
  when a conversation is opened or resumed.
- **`begins_anew()`**: call it when the harness lost its conversation while the creature runs
  and a new one begins, before you take `system_prompt()` for that. The chat says that the
  creature does not know what was said before, and the prompt and the notes in its memory are
  given again. A conversation that is lost while a session is resumed is told by
  `restore_harness` raising.
- **`tools()`** returns `ExternalTool(name, description, parameters)` for the
  creature's visible, turned-on tools (tool switches and plugin visibility
  apply). **`execute_tool(name, args, call_id)`** runs the real KT tool through
  `pre_tool_dispatch`, the executor and its `pre/post_tool_execute` chain
  (sandbox, permgate, repeat guard, budget, ...), records the call like a model
  tool call, and returns `ExternalToolResult(text, images, is_error, job_id,
  metadata)`. Calls always run to completion before returning; an interrupt
  cancels them.
- **`subagents()`** / **`run_subagent(name, task, call_id)`** run a normal KT
  sub-agent. It needs a model of its own: one that would inherit the parent's
  model fails with a clear error, and context-fork sub-agents are not offered.
- **`pre_tool_hook(name, args, *, call_id="", call_name="")`** runs the `pre_tool_execute` plugin chain for a
  harness built-in tool without executing anything and returns a
  `HookDecision` (`allow`, `modify` with new `args`, or `deny` with a
  `message`). Name built-ins after the KT tool they resemble (`bash`, `read`,
  `write`, ...) so path- and command-aware plugins apply their rules. `agreed` is
  true when the user was asked about this very call and allowed it: let the harness
  run it without a question of its own. `call_id` and `call_name` are the `id` and
  `name` that the call has in `emit_activity`; its row then shows what the user said.
- **`request_approval(title, details, options, *, default=None, timeout_s=None, tool="",
  args=None, call_id="", call_name="")`** asks the user and returns the chosen option id (the default
  when nobody answers). For a question about a tool call, give `tool` and `args` as for
  `pre_tool_hook`, and options with the `kind` that ACP has for them: `allow_once` and
  `reject_once`, one of each. The user then sees KT's own question before a tool call, in
  their language, with "Always allow" and "Never ask again, in any conversation". Nothing is
  asked where they said one of these before, and the id of `allow_once` comes back. An
  option of the kind `allow_always` is not shown, since "Always allow" of KT stands in
  its place. `call_id` and `call_name` are as for `pre_tool_hook`. Without `tool` the
  question has your `title`, `details` and labels as they are.
- **Output sinks**: `emit_text`, `emit_thought`, `emit_activity(kind, payload)`
  (`tool_start` / `tool_update` / `tool_done` / `tool_error` with `id`, `name`,
  `args`, `output`, `error`), `emit_usage`, `emit_image`, and
  `end_turn(reason, error=None)`. A sink for an undeclared interface drops its
  input. Output after `end_turn` is dropped.
- **While nothing comes** for 20 seconds, the chat says that the service has the request
  and has not begun to answer, as it does for a model. The time counts from the start of the
  turn and from the end of the last tool call, until text or the next call. A thought says
  that the model thinks. Inside `run_turn`, `tell_sign(Sign.THINKS)` tells it without a text and
  `tell_sign(Sign.WORKS)` is a sign of life (`kohakuterrarium.llm.stream.signs`).
  `tell_again(attempt, of)` there says that the harness asks a service again that did not
  answer; the chat shows it at once. A harness
  that does not declare `activity` gets no such line: KT would not know of its tool calls.
- **`session_store`**: the creature's session store, or `None`.

## Binding a backend to the creature class

A package's `llm_backends:` entry gains `creature_class`:

```yaml
llm_backends:
  - name: my-harness
    module: my_pkg.harness
    class: HarnessProvider        # optional when creature_class is set
    creature_class: MyHarnessCreature   # or "other.module:Class"
    credentials: external

llm_presets:
  - {name: fast, provider: my-harness, model: fast-model}
  - {name: deep, provider: my-harness, model: deep-model}
```

- Selecting a model of a bound backend (`llm=`, `llm_profile:`, the default
  model, a recipe, a resumed session) builds the bound class instead of a
  plain creature. Every construction path goes through `Agent(...)`, which
  makes the choice.
- `agent.llm` of an external creature is an identity handle (model name,
  identifier, context size) for status displays. Any attempt to use it as a
  model raises `ExternalBackendBindingError`. The provider `class`, when
  present, serves model listing (`model_discovery`) and `kt doctor`; KT never
  builds it as a model.
- KT refuses to use a bound backend as a model anywhere else: as the model of
  a normal creature, a compaction or summary model, a sub-agent model, or
  `validate.ping`. `validate.llm` / `kt doctor` check that the creature class
  imports instead.

### Model selection flags

Two optional booleans on a bound entry restrict which models a creature may
select. Both default to `false` and both need `creature_class`:

```yaml
llm_backends:
  - name: my-harness
    creature_class: my_pkg.harness:MyHarnessCreature
    exclusive_models: true   # only MyHarnessCreature creatures may select these models
    locked_creature: true    # MyHarnessCreature creatures may select only these models
```

| Flag | Effect | Refusal message |
| --- | --- | --- |
| `exclusive_models` | Only creatures of this entry's `creature_class` may select this backend's models. | `Models of backend 'X' can only be used by <class> creatures` |
| `locked_creature` | Creatures of this entry's `creature_class` may select only this backend's models. | `This creature ('name') can only use models of backend 'X'` |

- Every model switch checks the flags: `agent.switch_model()`, `/model` in
  the CLI and TUI, Studio, and the HTTP switch route (which answers `400`). A
  refusal raises `ModelSelectionRestrictedError` (a `ValueError`) and keeps
  the current model.
- Pickers use the same rule. Model listings (`/api/settings/models`,
  `/api/configs/models`, profiles, backend records and types, discovery rows)
  carry `exclusive_to`: the `creature_class` id, or `null`. Creature status
  carries `creature_class` (the id when a backend binds the creature's class)
  and `locked_backend` (a backend name, or `null`). The web model switcher
  hides a backend whose `exclusive_to` differs from the creature's class, and
  shows only `locked_backend` when it is set. `/model` and the TUI picker
  list only selectable models.
- With both flags off, KT adds no selection rule. A normal creature that
  selects a bound backend's model still reaches provider construction, which
  refuses a bound backend (`ExternalBackendBindingError`). An external
  creature with `model` declared receives every selection in `set_model()`
  before the next turn, also a model of another backend, and may refuse it
  there; the old model is restored when it fails. Without `model` declared,
  every switch is refused with `ExternalCreatureUnsupportedError`.

## Testing a package

`kohakuterrarium.testing.external.ScriptedExternalCreature` plays turn scripts
through the host and records what KT hands it. Subclass it with a narrower
`interfaces` set to exercise a default, or bind it to a test backend to test a
package's binding end to end.
