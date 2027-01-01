---
title: Studio from Python
summary: "The Studio class: catalog, settings, active and saved sessions, attach policies and editors, for a service or a script of your own."
tags:
  - guides
  - studio
  - python
  - embedding
---

# Studio from Python

For a Python service, a script or a page of your own. The page Studio, where creatures are made, is in [Studio: raise a creature](raising-creatures.md).

`Studio` is the management facade above the `Terrarium` runtime engine.
It wraps an engine and groups the shared operations that CLI commands
and HTTP routes also use: catalog, identity, sessions, persistence,
attach policies, and editors.

Concept primer: [Studio](../concepts/studio.md), [Terrarium](../concepts/multi-agent/terrarium.md). Exact method names live in [Python API](../reference/python.md).

## Quick start

```python
import asyncio
from kohakuterrarium import Studio

async def main():
    async with Studio() as studio:
        session = await studio.sessions.start_creature(
            "@kt-biome/creatures/general"
        )
        cid = session.creatures[0]["creature_id"]

        stream = studio.sessions.chat.chat(
            session.session_id,
            cid,
            "Explain what KohakuTerrarium is in one paragraph.",
        )
        async for chunk in stream:
            print(chunk, end="", flush=True)

asyncio.run(main())
```

Use `async with Studio()` for scripts. It starts/owns a `Terrarium`
engine and shuts it down on exit. If you already have an engine, pass it
in:

```python
from kohakuterrarium import Studio, Terrarium

engine = Terrarium()
studio = Studio(engine=engine)
```

## Construction patterns

### Empty Studio

```python
async with Studio() as studio:
    print(studio.sessions.list())
```

This creates an empty engine. Add sessions with `studio.sessions`.

### One creature

```python
studio = await Studio.with_creature("@kt-biome/creatures/general")
try:
    sessions = studio.sessions.list()
    print(sessions[0].session_id)
finally:
    await studio.shutdown()
```

`with_creature()` is convenient for simple embedding. It returns a
`Studio`; get the created session via `studio.sessions.list()`.

### Terrarium recipe

```python
studio = await Studio.from_recipe("@kt-biome/terrariums/swe_team")
try:
    session = studio.sessions.list()[0]
    print(session.name, session.creatures)      # swe_team 3
finally:
    await studio.shutdown()
```

A recipe creates one graph/session containing every creature declared in
the terrarium config. The session is fully registered: it has a session
store, appears in `studio.sessions.list()` by name, and is resumable
later, the same path `start_terrarium` takes.

### Resume saved session

```python
async with Studio() as studio:
    saved = studio.persistence.list(refresh=True)[0]["name"]     # the newest one
    session = await studio.persistence.resume(saved)
    print(session.session_id)
```

Or make a Studio around it:

```python
async with await Studio.resume(saved) as studio:
    print(studio.sessions.list())
```

Both take a path or the name of the file in the default session directory.
The title a session has in the list is not its name.

## Active sessions

Studio calls a live `Terrarium` graph a **session**. A one-creature graph
is a creature session; a recipe graph is a terrarium session.

The pieces from here on use one `studio`; end it with `await studio.shutdown()`.

```python
studio = Studio()
session = await studio.sessions.start_creature(
    "@kt-biome/creatures/general",
    pwd=".",                      # the folder it works in
    llm="openai/gpt-6-luna",      # profile / preset / selector
    name="scratch-helper",        # display-name override
)

print(session.session_id)
print(session.name)        # "scratch-helper"
print(session.creatures)   # list of creature summary dicts

await studio.sessions.stop(session.session_id)
```

(In a multi-node lab deployment, `start_creature(..., on_node="worker-a")`
places the creature on a specific worker; the default `"_host"` runs it
locally.)

Start a multi-creature recipe:

```python
session = await studio.sessions.start_terrarium(
    "@kt-biome/terrariums/swe_team",
    pwd=".",
    llm="openai/gpt-6-luna",
)
```

List and inspect:

```python
for item in studio.sessions.list():
    print(item.session_id, item.name, item.creatures, item.running)

handle = studio.sessions.get(session.session_id)
```

Find a creature inside a session:

```python
creature = studio.sessions.find_creature(session.session_id, "swe")
print(creature.agent.config.name)
```

## Chat and creature-scoped operations

Creature operations are scoped by `(session_id, creature_id)`.

```python
sid = session.session_id
cid = session.creatures[0]["creature_id"]

stream = studio.sessions.chat.chat(sid, cid, "Hello")
async for chunk in stream:
    print(chunk, end="")

history = await studio.sessions.chat.history(sid, cid)
branches = await studio.sessions.chat.branches(sid, cid)
```

Regenerate, edit, and rewind: the branch-aware keywords
(`turn_index=`, `user_position=`, `branch_view=`) match what the web
viewer sends, so a script can target a specific branch of an edited
conversation:

```python
await studio.sessions.chat.regenerate(sid, cid)
await studio.sessions.chat.regenerate(sid, cid, turn_index=1)
await studio.sessions.chat.edit_message(sid, cid, msg_idx=1, content="better prompt")
await studio.sessions.chat.rewind(sid, cid, msg_idx=1)
```

Control jobs and interrupts:

```python
await studio.sessions.ctl.interrupt(sid, cid)
for job in await studio.sessions.ctl.list_jobs(sid, cid):
    await studio.sessions.ctl.cancel_job(sid, cid, job["job_id"])
```

State inspection:

```python
scratchpad = studio.sessions.state.scratchpad(sid, cid)
studio.sessions.state.patch_scratchpad(sid, cid, {"phase": "review"})
print(studio.sessions.state.env(sid, cid))
print(studio.sessions.state.working_dir(sid, cid))
print(studio.sessions.state.system_prompt(sid, cid)["text"])
```

Plugins, model switching, and slash commands:

```python
plugins = studio.sessions.plugins.list(sid, cid)
await studio.sessions.plugins.toggle(sid, cid, "permgate")

studio.sessions.model.switch(sid, cid, "openai/gpt-6.2-sol")
options = studio.sessions.model.native_tool_options(sid, cid)
await studio.sessions.command.execute(sid, cid, "status")
```

## Topology management

Studio exposes session-scoped topology helpers over the underlying
engine.

```python
swe = "@kt-biome/creatures/swe"
coder = await studio.sessions.start_creature(swe, name="coder")
reviewer = await studio.sessions.start_creature(swe, name="reviewer")
a, b = coder.creatures[0]["creature_id"], reviewer.creatures[0]["creature_id"]

await studio.sessions.add_channel(coder.session_id, "review")
await studio.sessions.connect(a, b, channel="review")
await studio.sessions.disconnect(a, b, channel="review")
```

When a connection joins two previously separate graphs, the Terrarium
engine merges them and Studio sees one session. When a disconnect splits
a graph, the engine copies the parent session history into each child
store.

Use raw `studio.engine` when you need lower-level engine access:

```python
async def watch():
    async for ev in studio.engine.subscribe():
        print(ev.kind, ev.creature_id, ev.payload)
```

## Catalog

Catalog helpers are read/management operations shared by CLI and HTTP.

<!-- kt-docs: not run: installs from GitHub -->
```python
packages = studio.catalog.packages.list()
scanned = studio.catalog.packages.scan()

pkg_name = studio.catalog.packages.install(
    "https://github.com/Kohaku-Lab/kt-biome.git"
)
studio.catalog.packages.update(pkg_name)
```

Built-ins and schemas:

```python
tools = studio.catalog.builtins.list("tools")
bash_info = studio.catalog.builtins.info("bash")
schema = studio.catalog.introspect.builtin_schema("tools")
```

Workspace-backed catalog calls take a workspace, the folder that the web Studio
edits:

```python
from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace

workspace = LocalWorkspace.open(".")    # the folder that holds creatures/ and modules/
creatures = studio.catalog.creatures.list(workspace)
modules = studio.catalog.modules.list(workspace, "tools")
```

## Identity

Identity groups LLM profiles/backends, API keys, Codex OAuth, MCP
servers, and UI preferences.

```python
for backend in studio.identity.llm.list_backends():
    print(backend["name"], backend["backend_type"])

print("default:", studio.identity.llm.get_default())
studio.identity.llm.set_default("openai/gpt-6-luna")

profiles = studio.identity.llm.list_profiles()
models = studio.identity.llm.list_models()
```

API keys:

```python
studio.identity.keys.set("openai", "sk-...")
print(studio.identity.keys.list())
studio.identity.keys.delete("openai")
```

MCP registry:

```python
studio.identity.mcp.upsert({
    "name": "git",
    "transport": "stdio",
    "command": "uvx",
    "args": ["mcp-server-git"],
})
print(studio.identity.mcp.list())
```

## Saved-session persistence

List saved sessions:

```python
for row in studio.persistence.list(refresh=True):
    print(row["name"], row["status"])
```

Resolve and view a saved session:

```python
name = studio.persistence.list()[0]["name"]
path = studio.persistence.resolve_path(name)
targets = studio.persistence.history_index(path)["targets"]   # creatures, then "ch:<channel>"
history = studio.persistence.history(path, targets[0])
```

Resume into the live engine:

```python
session = await studio.persistence.resume(name)
```

Viewer helpers build the payloads used by the web session viewer:

```python
from kohakuterrarium.session.store import SessionStore

store = SessionStore.open_readonly(path)
try:
    tree = studio.persistence.viewer.tree(store, name)
    summary = studio.persistence.viewer.summary(store, name)
finally:
    store.close()
```

Delete a saved session with all its versions. It can be brought back from **Recently deleted** for
the days that are set (30):

```python
await studio.sessions.stop(session.session_id)      # a session that runs is not deleted
deleted_paths = studio.persistence.delete(name)
```

The sessions that were joined into it go with it. Its pictures, videos and other files go along; with 0 days only
with `artifacts=True`, and never when another saved session may show them;
`describe_deletion(name)` tells how many there are, and in `joined` what goes along.

## Attach policies

Ask which attach modes make sense for a creature or session:

```python
policies = studio.attach.policies_for_creature(cid)
session_policies = studio.attach.policies_for_session(sid)
```

The current facade exposes policy advertisement. The concrete live
streams are used by the HTTP/WebSocket adapters (`/ws/sessions/...`,
`/ws/logs`, `/ws/files/...`, `/ws/sessions/.../pty`). Programmatic
streaming helpers can be added under `studio.attach` without changing
`Terrarium`.

## Editors

The editor namespace is for workspace files and scaffolding. It is the
Python layer below the web Studio editor.

```python
from pathlib import Path

creatures_dir = Path("./creatures")
path = studio.editors.creatures.scaffold(creatures_dir, "my-agent")
studio.editors.creatures.write_prompt(
    creatures_dir,
    "my-agent",
    "prompts/system.md",
    "You are a concise assistant.",
)
```

Module helpers mirror the custom-module editor flows:

```python
workspace.scaffold_module("tools", "my_tool", None)     # None: the first starter
workspace.save_module_doc("tools", "my_tool", "# My tool")
```

## Errors are typed Python exceptions

Studio is plain Python; it never raises HTTP errors. Failures surface
as the `kohakuterrarium.errors` hierarchy, so embedding code catches
real exception types:

```python
from kohakuterrarium import errors

try:
    await studio.persistence.resume("no-such-session")
except errors.NotFoundError as e:
    print("nothing to resume:", e)
except errors.KTError as e:
    print("studio operation failed:", e)
```

The HTTP layer (`api/`) converts these in one adapter: `NotFoundError`
→ 404, `ConflictError` → 409, `InvalidRequestError`/`ValueError` → 400,
other `KTError` → 500. If you build your own transport on Studio, do
the same mapping at your boundary.

Two Studio instances are independent: session registries live on the
instance (anchored to its engine), so embedding several studios in one
process (or one per request in a multi-user server) does not
cross-contaminate.

## Studio vs Terrarium

Use `Terrarium` when you only need runtime mechanics:

```python
async with Terrarium() as engine:
    a = await engine.add_creature("@kt-biome/creatures/general", name="a")
    b = await engine.add_creature("@kt-biome/creatures/general", name="b")
    await engine.connect(a, b, channel="handoff")
```

Use `Studio` when you also need management concerns:

```python
async with Studio() as studio:
    print(studio.catalog.packages.list())
    session = await studio.sessions.start_creature("@kt-biome/creatures/general")
    print([row["name"] for row in studio.persistence.list(refresh=True)])
```

`Studio.engine` is available when you need to drop down to raw runtime
operations.

## Common pitfalls

- **Using Studio as if it were an agent.** Studio does not have an LLM.
  It manages sessions; creatures inside the engine run LLM controllers.
- **Forgetting session scope.** Per-creature operations need both
  `session_id` and `creature_id`.
- **Keeping Studio open forever in scripts.** Use `async with Studio()`
  or call `await studio.shutdown()`.
- **Re-implementing settings/package/session logic in a UI.** Call
  Studio or the HTTP routes that delegate to Studio; do not duplicate
  those policies.

## See also

- [Programmatic Usage](programmatic-usage.md): full Python embedding guide.
- [Terrariums](terrariums.md): runtime topology and recipes.
- [Sessions](sessions.md): saved `.kohakutr` files and resume.
- [Python API](../reference/python.md): method reference.
