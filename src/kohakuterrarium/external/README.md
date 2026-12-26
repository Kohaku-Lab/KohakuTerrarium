# external

`ExternalCreature`: a creature whose reasoning loop (controller + model) is an
external agent harness implemented by a subclass in a package. It inherits
`Agent`, so the engine, Studio, API, UIs, channels and sessions use it through
the unchanged agent surface. KT never runs its own controller loop for it and
never calls the harness as a model. The developer guide is
`docs/en/guides/external-creatures.md`.

## Layout

```
external/
├── __init__.py   lazy facade: ExternalCreature, ExternalHost, value types
├── assembly.py   class ExternalCreature(<parts>, Agent) + __init_subclass__ checks
├── types.py      INTERFACES, ExternalInput, ExternalTool, ExternalToolResult,
│                 HookDecision, ApprovalOption, check_interfaces
├── binding.py    which class a config + model selection builds (used by Agent.__new__)
├── handle.py     ExternalModelHandle: identity-only agent.llm; every model call refuses
├── harness.py    ExternalHarnessMixin  hook defaults; open/close; harness state save/restore
├── said.py       what was said so far as text, for a harness that begins a new conversation
├── turn.py       ExternalTurnMixin     run_turn instead of the requests to a model; steer; interrupt
├── unasked.py    what a turn that a limit stopped was to say, in the session until a turn begins
├── model.py      ExternalModelMixin    agent.llm from the bound profile; queued set_model; no compaction
├── history.py    ExternalHistoryMixin  regen/edit/rewind/branch refusal; prompt-change notice
├── guest.py      GuestCreature: the seat of an agent outside KT (used by terrarium/guest)
└── host/         ExternalHost (self.host), assembled from:
    ├── output.py   emit_text / emit_thought / emit_activity / emit_usage / emit_image / end_turn
    ├── tools.py    tools / execute_tool / subagents / run_subagent
    ├── policy.py   pre_tool_hook / request_approval (about a call: permgate's card)
    ├── waiting.py  the harness's open request at the creature's SilenceDesk
    └── prompt.py   system_prompt / begins_anew
```

## Rules

1. Parts follow `core/agent/README.md`: one concern per part, state in
   `_init_<part>_state()`, called by `ExternalCreature.__init__` before
   `Agent.__init__`.
2. Every override keeps the agent method's contract (return value, raised
   types), so callers outside this package need no change.
3. `binding.py`, `llm/profiles/access.py` (which models a creature may select) and `types.py` never import `assembly`;
   `core/agent/assembly` imports `binding` to choose the class, and every
   `switch_model` calls `access.check_model_selection`.
4. Tests mirror the tree under `tests/unit/external/`; the reusable fake is
   `kohakuterrarium.testing.external.ScriptedExternalCreature`.
