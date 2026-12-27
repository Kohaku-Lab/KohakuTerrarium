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
still works. Where a module has moved, the log names its new place once
([Module layout in 3.0](../reference/module-layout-3.0.md)). The methods of `BaseTool` and
`BasePlugin` are still there too. Most packages need one line in `kohaku.yaml`.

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
| `cost_tracker` of kt-biome, with `budget_usd: 5` | the limit goes on in the plugin `budget`, and the creature says so | write `cost_budget: {soft: 4, hard: 5}` under `budget` and remove `cost_tracker` |
| `memory: {path: X}` | `memory_read` and `memory_write` work in `X`; 2.2 always took `memory` beside the config | move the files from `memory` to `X`, or remove `path` |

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
2.2.7 needs at least `{ name: read }`.

A creature no longer takes a turn for every message of a channel. It reads one at once
when `@name` or an answer is for it, when it is the only listener, or when the user
writes to a channel in which it wrote lately; the others together a little later. A team that relied on
every message opening a turn for everyone gets that back with one line at the channel:

```yaml
channels:
  review: { description: Changes to look at, attention: everyone }
```

2.2 ignores the line. See
[When a channel message is read](../reference/configuration.md#when-a-channel-message-is-read).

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

Some helpers that no guide and no reference page of 2.2 showed are gone:

| Gone | Instead |
|---|---|
| `utils.async_utils`: `run_with_timeout`, `to_thread`, `gather_with_concurrency`, `first_result`, `retry_async`, `collect_async_iterator`, `AsyncQueue` | `asyncio.wait_for`, `asyncio.to_thread`, `asyncio.Semaphore` and `asyncio.wait`, or a few lines of your own |
| `utils.logging`: `suppress_logging`, `restore_logging`, `disable_colors` | the standard `logging` module |
| `modules.subagent`: `InteractiveSubAgent`, `InteractiveOutput`, `ContextUpdate` | nothing: sub-agents answer their parent |
| `llm.codex.auth.oauth_login` | `llm.codex.sign_in.flow.oauth_login`, with keyword arguments only; in a test that replaces the old one, pass `raising=False` to `monkeypatch.setattr` |
| `core.conversation.sanitize` | nothing: every tool call in a request has its answer by itself |
| `push_event` and `push_event_sync` of the controller | `context.inject_event(event)` in a plugin, for 2.2 and 3.0; `agent.post_event(event)` elsewhere |

A tool, plugin, trigger or sub-agent whose code imports something that is gone is left out,
and the creature starts without it. A message says what the code uses and, where there is
one, its name in 3.0. `kt validate` reports it as a fault.

A message that stands in a conversation never changes. Setting its `content` or another
field raises an error that names the way to do it. `change` returns the new message:

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
message.content = "shorter"
controller.push_event_sync(event)
# after
conversation.change(message, content="shorter")
agent.post_event(event)  # in a plugin: context.inject_event(event)
```

The hooks get the messages as dictionaries of their own, as in 2.2, and nothing changes there.

Three things act differently without an error:

- A tool class without `execution_mode` runs direct: the turn waits for its result. In 2.2 it ran in the background.
  If your tool works for minutes, write `execution_mode = ExecutionMode.BACKGROUND`. Functions with
  `@kohakuterrarium.tool` ran direct in 2.2 too.
- `context.inject_event(event)` of a plugin wakes a creature that is at rest: it begins a turn. In 2.2 the event waited there for the next turn.
- What your code puts into `context.session.scratchpad` is found by its name, but the model no
  longer sees it in the list of its notes. Say the name in the answer of the tool.

As on 2.2, a `pre_llm_call` hook that puts changing text near the beginning, such as the time after the
system prompt, works, and makes the provider read the whole conversation anew each time. Add it as the
last message.

A test that expects `max_turns == 14` of the built-in `explore` or `critic` fails: they have
no fixed number of turns.

## A page of a package (`ui.api`)

On 3.0 the creatures run in a process of their own, unless the settings say otherwise. A
router that asks for `current_engine`, or whose module imports `LocalTerrariumService`, runs
there too, so both ways of 2.2 to reach the engine still work. Write the shorter one:

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# before
@router.get("/bots")
async def bots(service=Depends(current_service)):
    if not isinstance(service, LocalTerrariumService):
        raise HTTPException(409, "Local creature required.")
    return [c.name for c in service.engine.list_creatures()]
```

<!-- kt-docs: not run: a piece of a larger file, before and after -->
```python
# after, for 2.2 and 3.0
@router.get("/bots")
async def bots(engine=Depends(current_engine)):
    return [c.name for c in engine.list_creatures()]
```

`ui.handler` stays in the server. Such a router and a handler no longer share memory: what
one keeps in a variable, the other does not see. When they need each other, move what touches
creatures to [`ui.node`](ui-extensions.md#code-that-runs-beside-the-creatures-uinode), which
only 3.0 has.

## A Python program

3.0 still has every call of the twelve example programs of 2.2.7 that need no Discord bot.
One of them needs the first change here:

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
- `Terrarium.resume` of a session file from another computer leaves out the tools, programs
  and addresses that only [the file names](sessions.md#a-session-from-elsewhere).
  `use_all_parts=True`, which only 3.0 has, uses them.

A program that talks to the server over HTTP finds the REST routes of 2.2, except
the two that listed packages to install (`registry/remote` and `catalog/registry`). Those are at
`GET /api/catalog/marketplace/packages`.

## After an update with pip

KT 3.0 works with `pymupdf` 1.x. KT 2.2 set no upper limit, and `pymupdf` 2.x brings about 60 MB of libraries
that KT does not use. An update takes `pymupdf` back and leaves those. pip then says:

```text
pymupdf4llm 2.3 requires pymupdf==2.3, but you have pymupdf 1.28.2 which is incompatible.
```

This does no harm to KT: PDF files, drawings and the browser's PDF pages work as in a fresh
install. `kt doctor` names what is left and gives the one command that removes it.

| Installed with | What is left |
|---|---|
| `pip`, `uv pip`, `pipx` | about 60 MB, until you run the command of `kt doctor` |
| `uv tool` | nothing |
| the desktop app, the one-line install | nothing: each version has a folder of its own |

If a program of yours in the same environment uses `pymupdf4llm`, install the version that
goes with `pymupdf` 1.x: `pip install "pymupdf4llm<2"`. A program that needs `pymupdf` 2.x
belongs in an environment of its own.

## A server that other computers open

In 2.2, `kt host`, `kt-aio` and `python -m kohakuterrarium.api.main` opened their page on every
network of the computer, whether you had said so or not. In 3.0 the page is for this computer
only until you open it. Workers connect as before.

| What starts it | After the update | To change it |
|---|---|---|
| `kohakuterrarium-all.service` | only this computer opens the page | open: put `KT_HTTP_HOST=0.0.0.0` into `/etc/kohakuterrarium/all.env` and restart the service |
| your own unit or script with `kt host` or `api.main` and no `--host` | only this computer opens the page | open: add `--host 0.0.0.0` |
| `kohakuterrarium-host.service` | open as before, because its unit file names the address | close: run `sudo kt service install --host` again, then restart the service |
| a container with `-p 8001:8001` | open as before | close: `-p 127.0.0.1:8001:8001` |

`sudo kt service status --all` (or `--host`) says who can open the page. Running
`kt service install --host` again keeps the token and the folder, so workers connect as before.
With `--http-host 0.0.0.0` the page stays open.

Without a login, anyone who reaches an open page can run commands on the computer. Set a
[login](authentication.md) before you open it.

## One package for 2.2 and 3.0

1. Keep the old tool names in configs and the long form of each entry.
2. Compare both names in code.
3. Write `framework: ">=2.2.0,<4.0.0"`.
4. Run your tests with both versions, each in its own virtual environment, and
   `kt validate` with 3.0. 2.2 has no such command for a package; there, `kt doctor <folder>` builds one
   creature with the model you have set up. Without a model, build it once with
   `await Agent.build(path, llm=ScriptedLLM(["ok"]), io="headless")`.

When a package needs something only 3.0 has, publish it as a new version with
`>=3.0.0,<4.0.0` and leave the last one for 2.2 tagged. `kt install @your-package` takes the
newest version whose range names the running KohakuTerrarium.
