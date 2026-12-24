---
title: From 2.2 to 3.0
summary: What an author changes in a package, plugin, tool, creature or Python program written for KohakuTerrarium 2.2.
tags:
  - guides
  - migration
  - packages
---

# From 2.2 to 3.0

For authors of something written for 2.2. Every import that the 2.2.7 documentation shows
still works, and the methods of `BaseTool` and `BasePlugin` are still there. Most packages
need one line in `kohaku.yaml`.

Coming from a version before 2.2, read [Module layout in 2.2](../reference/module-layout-2.2.md) first.

## Start here

```bash
kt validate ./my-pack
```

It needs no key and asks no model. A 2.2 package gives lines like these:

```text
kohaku.yaml:3: note: The author of field-kit has not tried 0.4.0 with KohakuTerrarium 3.0.0 (they name >=2.2.0,<3.0.0).
creatures/scout/config.yaml:8: note: `show_card` no longer exists and is left out
creatures/scout/config.yaml:12: note: Sub-agent 'helper' sets interactive, which has no effect: it runs as a normal sub-agent. Remove interactive and context_mode from its config.
field-kit [creatures: 1]: no faults
```

A `note:` does not stop the package. A line without it is a fault to repair. Then run your
own tests on 3.0.

## A package

Name 3.0 in the range, once you have tried it:

```yaml
# before
framework: ">=2.2.0,<3.0.0"
# after: one package for 2.2 and 3.0
framework: ">=2.2.0,<4.0.0"
```

The same holds for an upper limit on `kohakuterrarium` in `pyproject.toml`.

## A creature

| In the config | On 3.0 | What to do |
|---|---|---|
| `ask_user` | loads `ask` | nothing |
| `search_memory` | loads `search_history` | nothing |
| `show_app`, `canvas_image` | load `canvas` | nothing |
| `show_card` | left out | remove it; `ask` puts a choice to the user |
| sub-agent `response` | left out | remove it; the creature answers itself |
| `interactive`, `context_mode`, `output_to`, `output_module` of a sub-agent | no effect | remove them; the result goes to the parent |

```yaml
# before
tools:
  - { name: read, type: builtin }
  - { name: ask_user, type: builtin }
  - { name: show_card, type: builtin }
subagents:
  - name: helper
    type: custom
    description: Looks at one file
    system_prompt: Read the file and report.
    tools: [read]
    interactive: true
    output_to: external
```

```yaml
# after, for 2.2 and 3.0
tools:
  - { name: read, type: builtin }
  - { name: ask_user, type: builtin }
subagents:
  - name: helper
    type: custom
    description: Looks at one file
    system_prompt: Read the file and report.
    tools: [read]
```

The old tool names keep one config working on both. The short form `- read` needs 3.0:
2.2.7 reads only `{ name: read, type: builtin }`.

## A plugin or a tool

A renamed tool has its new name in the creature, also when the config says the old one.
Code that compares names has to know both:

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
if kwargs.get("tool_name") == "search_memory":
    return {**args, "k": 5}
# after
if kwargs.get("tool_name") in ("search_memory", "search_history"):
    return {**args, "k": 5}
```

Some helpers that the documentation never showed are gone:

| Gone | Instead |
|---|---|
| `utils.async_utils`: `run_with_timeout`, `to_thread`, `gather_with_concurrency`, `first_result`, `retry_async`, `collect_async_iterator`, `AsyncQueue` | `asyncio.wait_for`, `asyncio.to_thread`, `asyncio.Semaphore` and `asyncio.wait`, or a few lines of your own |
| `utils.logging`: `suppress_logging`, `restore_logging`, `disable_colors` | the standard `logging` module |
| `modules.subagent`: `InteractiveSubAgent`, `InteractiveOutput`, `ContextUpdate` | nothing: sub-agents answer their parent |
| `llm.codex.auth.oauth_login` | nothing; in a test that replaces it, pass `raising=False` to `monkeypatch.setattr` |

A test that expects `max_turns == 14` of the built-in `explore` or `critic` fails: they have
no fixed number of turns.

## A page of a package (`ui.api`, `ui.handler`)

On 3.0 the creatures may run in a process of their own. A route that takes the engine out of
`LocalTerrariumService` then finds none. Move that part to the module that `ui.node` names:

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before, my_pkg/api.py
@router.get("/bots")
async def bots(service=Depends(current_service)):
    if not isinstance(service, LocalTerrariumService):
        raise HTTPException(409, "Local creature required.")
    return [c.name for c in service.engine.list_creatures()]
```

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# after, my_pkg/node.py                (ui.node: my_pkg.node)
def bots(engine):
    return [c.name for c in engine.list_creatures()]

# after, my_pkg/api.py
@router.get("/bots")
async def bots(node=Depends(package_node)):
    return await node.call("bots")
```

2.2 has no `package_node`, so this version of the package names `framework: ">=3.0.0,<4.0.0"`.
[Code that runs beside the creatures](ui-extensions.md#code-that-runs-beside-the-creatures-uinode)
has the rules.

## A Python program

The twelve example programs of 2.2.7 that need no Discord bot run on 3.0 with the same
calls, one of them only after the first change here:

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
alice = await engine.add_creature("@kt-biome/creatures/general")
bob = await engine.add_creature("@kt-biome/creatures/general")
await engine.connect(alice, bob, channel="a_to_b")   # GraphNameConflictError
# after, for 2.2 and 3.0
alice = await engine.add_creature("@kt-biome/creatures/general", name="alice", io="headless")
bob = await engine.add_creature("@kt-biome/creatures/general", name="bob", io="headless")
await engine.connect(alice, bob, channel="a_to_b")
```

- Two creatures of one graph need different names, on 2.2 as well.
- With `io="headless"` a creature does not read from the terminal. Without it, a program on
  2.2.7 may not end when its code ends.

## One package for 2.2 and 3.0

1. Keep the old tool names in configs and the long form of each entry.
2. Compare both names in code.
3. Write `framework: ">=2.2.0,<4.0.0"`.
4. Run your tests and `kt validate` with both versions, each in its own virtual environment.
   2.2 has no `kt validate`; there, build the creature once with
   `await Agent.build(path, llm=ScriptedLLM(["ok"]), io="headless")`.

When a package needs something only 3.0 has, publish it as a new version with
`>=3.0.0,<4.0.0` and leave the last one for 2.2 tagged. `kt install @your-package` takes the
newest version whose range names the running KohakuTerrarium.
