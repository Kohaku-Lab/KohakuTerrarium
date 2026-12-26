---
title: Dependency graph
summary: Module import-direction invariants and the tests that enforce them.
tags:
  - dev
  - internals
  - architecture
---

# Dependency rules

The package has a strict one-way import discipline. Enforced by
convention and verified by `scripts/dep_graph.py`. There are zero
runtime cycles; keep it that way.

## The rule

Every package belongs to a layer. It imports its own layer and the layers below
it, never one above. The order is data, in `scripts/dep_graph_layers.json`;
`scripts/dep_graph.py --fail` and CI check every import against it, also those
inside functions and those written with `deferred`.

## The layers

From the top to the bottom:

| layer | packages | what it is |
|---|---|---|
| top | `__main__`, `__briefcase__`, `doors` | Entry points. |
| cli | `cli` | The command kt. |
| programs | `serving` | The servers and windows that run. |
| faces | `terminal`, `api` | What a person or a browser sees. |
| machines | `machines`, `mcp_server` | What answers on another machine, and for programs outside. |
| studio | `studio`, `package_check`, `compose`, `validate`, `testing` | Managing a whole KT, and the Python surface above the engine. |
| terrarium | `terrarium` | Creatures in graphs. |
| hosting | `hosting`, `packaging` | This computer as a home of KT: processes, installs, tunnels. |
| assembly | `bootstrap`, `external`, `core/agent`, `session/resume`, `plugins_context` | A creature put together from its parts. |
| builtins | `builtins`, `stickers`, `mcp` | The tools, sub-agents, plugins and commands that come with KT. |
| runtime | `modules`, `prompt`, `skills`, `commands`, `core`, `session` | What a creature runs on; these packages may import each other. |
| wire | `laboratory` | The line between machines. |
| llm | `llm` | Models and their providers. |
| pieces | `looks`, `skill_docs`, `parsing`, `screen`, `builtin_skills`, `packages`, `browser`, `computer` | One ability each, usable by itself. |
| utils | `utils` | Tools without a subject of their own. |
| ground | `errors`, `link`, `launcher` | Stand alone; other programs and the installers use them without the rest. |

A longer path beats a shorter one: `core/agent` is the assembled agent, above
`builtins`, while the rest of `core` is below. The same holds for
`session/resume`.

`browser`, `computer`, `screen`, `launcher`, `link` and `errors` stand alone:
the entry `only` in the file names all they may import, annotations included.

A folder holds at most 20 modules. One that holds more has an entry in
`large_folders` with its number and a reason, and does not grow past it.

## Why these rules

The rules serve three goals:

1. **No cycles.** Cycles cause init-order fragility, partial-import
   errors, and import-time side effects that bite at startup.
2. **Testability.** If `core/` never imports `terrarium/`, you can unit
   test the controller without spinning up a multi-agent runtime. If
   `modules/` is protocol-only, you can swap implementations trivially.
3. **Clear change surface.** When you modify `utils/`, everything
   rebuilds. When you modify `cli/`, nothing else does. Tiers give
   you a predictable blast radius.

`core/__init__.py` uses module-level `__getattr__` for lazy public exports.
A function-local import is justified in the dep-graph allowlist, never used
to work around a cycle. A module that needs something heavy on only one of its paths
names the function at its top with `deferred("package.module:name")`
(`utils/deferred.py`): it is imported at the first call, and the graph and
its cycle check still see the edge.

Of several threads that need such a module at once, one imports at a time. For a name that
is put together while KT runs, and in the `__getattr__` of a package that loads its parts on
demand, use `import_module` of the same file and not that of `importlib`: two threads that
import a package and a module of it at the same moment end in a `_DeadlockError`.

## The tool: `scripts/dep_graph.py`

Static AST analyzer. Walks every `.py` under `src/kohakuterrarium/`,
reads files as UTF-8, parses `import` / `from ... import`, and classifies
edges as:

- **runtime**: top-level import that executes on module load.
- **TYPE_CHECKING**: guarded by `if TYPE_CHECKING:`. Not in the
  runtime graph.
- **in-function**: import inside a function body. The default/cycle view
  includes these so hidden cycles are still visible; `--module-only`
  shows top-level imports only.

Import-hygiene linting classifies in-function imports against stdlib,
required deps, optional deps, platform-only modules, and
`scripts/dep_graph_allowlist.json`. Every allowlisted import needs a
reason.

### Modules of others

Every module of a third party that the source imports, defers or loads with
`import_module` has to be there after `pip install kohakuterrarium`, or KT has to know
that it may be missing. `pyproject.toml` says which is which:

- **Always there**: in `dependencies`, for every system, and kept in the Android app.
- **May be missing**: in an extra, in `dependencies` for some systems only, left out by
  `packaging/android/postcreate.py`, or from somewhere else (`FROM_ELSEWHERE` in the
  script says from where). It is imported inside `try`/`except ImportError` or in a
  function. No module may need it on the way of its imports at the top, except the parts
  in `PARTS_FOR`, such as `terminal/ktui`.
- **Refused**: in no list, or only in the extra `dev`, which no user has.

### Commands

```bash
# Summary stats + cross-group edge counts (default)
python scripts/dep_graph.py

# Runtime SCC cycle detection (includes in-function imports by default)
python scripts/dep_graph.py --cycles

# In-function import policy report
python scripts/dep_graph.py --lint-imports

# JSON dump (graph + lint result)
python scripts/dep_graph.py --json

# Exit non-zero on parse errors / cycles / lint violations
python scripts/dep_graph.py --fail

# Graphviz DOT output (pipe into `dot -Tsvg`)
python scripts/dep_graph.py --dot > deps.dot

# Render a matplotlib group + module plot into ./dep-graph.png
python scripts/dep_graph.py --plot

# Stats + cycles + import lint
python scripts/dep_graph.py --all
```

Key outputs:

- **Top fan-out**: modules that import the most. Usually assembly
  code (`bootstrap/`, `core/agent/`).
- **Top fan-in**: modules imported the most. `utils/`, `modules/` and
  `core/events.py` should dominate.
- **Cross-group edges**: a bar-chart-style readout of how many edges
  cross package boundaries. If a new edge appears from `core/` into
  `terrarium/`, investigate.
- **SCCs**: should always be empty. If Tarjan's algorithm finds a
  non-trivial SCC, the runtime graph has a cycle. Cycle reports include
  a sample path and the import statements that form it.
- **Import hygiene**: `--lint-imports` reports disallowed in-function
  imports. Optional/platform imports are auto-allowed; intentional
  exceptions live in `scripts/dep_graph_allowlist.json`.

The `--plot` flag writes `dep-graph.png` in the current working
directory (group-level, circular layout). It is useful for PR review
when a refactor shuffles edges.

### When to run it

- Before a PR that adds a new subpackage.
- When you suspect a circular import (symptom: `ImportError` at
  startup mentioning a partially initialized module).
- As a sanity check after a large refactor.

Run `python scripts/dep_graph.py --fail` and confirm the output includes:

```
None found. The runtime import graph is acyclic.
```

If it exits non-zero, fix parse errors, cycles, or lint violations before merging. CI runs the same guard in `tests/unit/test_dep_graph_lint.py` in its `guards` job.

## Adding a new package

Give it a place in `scripts/dep_graph_layers.json`: the lowest layer that is
above everything it imports. The check names a package that has none.

- **Runtime, or only base classes and protocols?** Protocols go to
  `modules/`, the runtime to `core/` or a package of its own.
- **Is it about graphs, about managing a KT, about this computer, about the
  screen?** Then it belongs to `terrarium/`, `studio/`, `hosting/` or
  `terminal/`, not beside the tool or command that first needed it.
- **Built-in or extension?** Built-ins go under `builtins/`; extensions are
  packages of their own and plug in through the package manifest.

When the check refuses an import:

- The module is about the upper package: move it there.
- What it needs is a plain type or a name: move that down.
- It only calls back: let the upper package pass the function in.

An import inside a function does not help; it counts as well. An exception goes
to `exceptions` in the same file with a reason, and has to go once no import
uses it.

## See also

- [CLAUDE.md §Import Rules](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/CLAUDE.md): the conventions this
  discipline enforces.
- [`src/kohakuterrarium/README.md`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/src/kohakuterrarium/README.md):
  the canonical ASCII flow diagram.
- [internals.md](internals.md): flow-by-flow map of what each
  subpackage is for.
