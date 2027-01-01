# studio

The management framework above the Terrarium engine. The web dashboard, the
desktop app and the `kt` CLI are all adapters over Studio: it is the shared
Python surface they delegate to, not a UI.

`Studio` (in `studio.py`) groups the work into seven namespaces. Each namespace
method stays thin so validation, persistence and runtime behaviour keep one
implementation in the owning sub-package.

```python
async with Studio() as s:
    sess = await s.sessions.start_creature("@kt-biome/creatures/general")
    packages = s.catalog.packages.list()
    profiles = s.identity.llm.list_profiles()
    saved = s.persistence.list()
```

## Layout

Families of files are sub-packages with the family prefix dropped; unit tests
mirror the tree under `tests/unit/studio/` where a test maps to one module.

```
studio/
├── studio.py                  Studio facade and the seven namespaces
├── facade_sessions.py  facade_persistence.py
├── hooks.py  nodes.py  at_login.py  files.py  happenings.py  deploy.py  _runtime.py
├── catalog/                   packages, creatures, modules, builtins, introspection
│   └── packages/              packages (installed list), aggregate, remote, scan
├── identity/                  settings, API keys, UI prefs, LLM and account identities
│   ├── llm/                   backends, default, native_tools, profiles
│   ├── codex/                 account, oauth
│   ├── grok/                  account, subscription
│   ├── glm/                   account, subscription (the GLM Coding Plan)
│   ├── mcp/                   servers, usage
│   └── drive_settings/        settings, io
├── sessions/                  live sessions of every node, as the callers see them
│   ├── creature/              chat, ctl, subagents
│   ├── drives/                drives operations, serde
│   ├── search/                build, search
│   ├── cluster/               fold, paths, the fork of a whole team, the order of its lists
│   ├── live/  summary/        live run tracking, session summaries
│   ├── deletion/              deleting on an older machine; the return and the real end of what was deleted
│   ├── giving/                the pictures a copy for another person brings along
│   ├── stop/                  marks of stopped sessions, stopping on other machines
│   └── lifecycle.py  registry.py  topology.py  ...
├── persistence/               saved sessions: store, fork, history, resume, artifacts, viewer,
│                              projects (working-folder groups and their MCP servers), giving (a copy for another person),
│                              deletion, recently_deleted (what can still come back, for how many days,
│                              and its real end), and what became of a session somebody remembers (known)
├── editors/                   creature / module / workspace editing
│   ├── deleted/               what Studio deletes: put aside for some days, brought back, ended; who is
│   │                          built on it, and what a creature lacks
│   ├── codegen/               common, init, io, plugin, subagent, tool, trigger
│   ├── workspace/             fs, manifest, wiring, package (parts of a workspace as a package)
│   ├── yaml/                  creature, manifest
│   └── creatures_crud.py  modules_crud.py  templates.py  validators.py  ...
├── lessons/                   short lessons on the pages, and what each user has seen (see
│                              lessons/README.md)
├── setup/                     setup and tutorial for every screen (see setup/README.md)
├── manage/                    operations on the whole KT for a manager: look, start, send, change/,
│                              adjust (settings; know/settings/write says how each is changed); its
│                              list (record/), what it hears (watch/), letters, and sessions that
│                              run on other machines (afar/)
├── raising/                   a creature being made: its trial, and the keeper that builds it
│                              (see raising/README.md)
├── gems/                      creatures that look after the whole KT (see gems/README.md)
├── symbionts/                 agents outside KT that manage it (see symbionts/README.md)
├── voice/                     what a user says and what is read to them (see voice/README.md)
├── chat/                      doors to chat apps: links, places, inbox, outbox (see chat/README.md)
├── attach/                    the caller's side of live views: io, io_cluster, bridge, log,
│   │                          trace, policies, given_task (a task followed over a lost line)
│   └── workspace/             files, roots, scoped, machine (files of a node), source
└── node/                      what runs where the creature lives (see below)
    ├── operations.py          the list of modules that offer operations
    ├── owners.py  find.py     plugin / tool / trigger pages; resolving an addressed creature
    ├── creature/              command, model, modules, plugins, runtime, state, task
    ├── sessions/              start, stopping, reading, ... ; changing/ = members, folder, wiring, configs
    ├── audit.py               what a node leaves open, from `audit/` (one function per finding)
    ├── files/                 actions (files.*: list, read, change, send), access, conversation
    └── attach/                chat, terminal, file_watch, input_ops, event_stream, gathered_text, pty/
```

## Node operations

Code that touches an engine, an agent or an open session store lives in `node/`.
It is offered by name with `@node_op` / `@node_stream`
(`terrarium/service/node/registry.py`) and asked through the service:
`service.node_call(name, args, creature=...)`, `node_stream(...)`, `start_job(...)`.
For the local engine that is a plain function call; for another node the call
travels as `terrarium.node`. Arguments and answers are plain data either way.

What a start does not need (Gems, Symbionts, desktops, the tutorial, the search) is
named in `LATER` of `node/operations.py`, and its module is imported when one of its
names is first asked. A new operation of such a module is added there too;
`tests/unit/studio/node/test_operations.py` compares the two.

A running session is asked of the node that writes this machine's session folder:
`ask_live(service, "sessions.<name>", session, ...)` (`persistence/live.py`). It
raises `SessionNotLiveError` when the session does not run there; its file is then
complete and is read instead.

`tests/unit/studio/test_node_boundary.py` fails when code outside `node/` reaches
an engine, an agent or an open store, and lists what still does.
`tests/integration/machines/test_studio_node.py` calls every operation directly and over a
link and compares the answers.

## Dependency direction

- Imports: `terrarium/` (the engine and `TerrariumService`), `session/`,
  `core/`, `llm/`, `modules/`, `packages/`, `utils/`, and `laboratory/`
  (protocols for multi-node operations).
- Imported by: `api/`, `cli/` and `laboratory/`.
- Nothing below `api/` knows about users, tokens or hosts; auth lives only in
  `api/auth/`.

## See also

- `../terrarium/README.md`: the engine Studio delegates to.
- `../api/README.md`: the HTTP layer over Studio.
