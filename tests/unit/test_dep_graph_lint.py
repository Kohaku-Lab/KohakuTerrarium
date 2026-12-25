"""Guard the dependency-graph linter.

Re-runs the same checks the CI lint job runs:
1. No file fails to read or parse.
2. The runtime import graph (including function-local imports) is acyclic.
3. Every in-function import is either auto-allowed (optional/platform/
   try-except ImportError) or explicitly listed in
   ``scripts/dep_graph_allowlist.json`` with a reason.
4. A plain installation has every module of others, or KT knows that it may be missing.
5. Every package imports only its own layer and those below, and no folder
   outgrows its number (``scripts/dep_graph_layers.json``).
"""

import ast
import functools
from pathlib import Path

import pytest

from tests.helpers.scripts import ROOT, load_script

dep_graph = load_script("scripts/dep_graph.py")

# One worker reads the sources, once for all tests of this group.
over_the_sources = pytest.mark.xdist_group("dep_graph")


@functools.cache
def _source_facts():
    """What the linter reads in src/, read once; call it from ``ROOT``."""
    return dep_graph.collect_facts()


@over_the_sources
def test_dep_graph_passes_all_gates(monkeypatch):
    monkeypatch.chdir(ROOT)
    facts, parse_errors, all_modules = _source_facts()
    assert parse_errors == [], f"unexpected parse errors: {parse_errors}"

    runtime, _ = dep_graph.build_graph(facts, all_modules, include_in_function=True)
    sccs = dep_graph.find_sccs(runtime)
    assert sccs == [], (
        "runtime import graph has cycles; run "
        "`python scripts/dep_graph.py --cycles` for sample paths"
    )

    required, optional = dep_graph.load_dependencies()
    violations, _allowed = dep_graph.lint_imports(facts, required, optional)
    assert violations == [], (
        "in-function-import policy violations; run "
        "`python scripts/dep_graph.py --lint-imports` for the full list"
    )

    problems = dep_graph.check_declared(facts, all_modules, required, optional)
    assert problems == [], "\n".join([*problems, dep_graph.DECLARED_HELP])

    problems = dep_graph.check_layers(facts, all_modules)
    problems += dep_graph.check_folders(dep_graph.folder_sizes())
    assert problems == [], "\n".join([*problems, dep_graph.LAYERS_HELP])


@pytest.mark.parametrize(
    "source",
    [
        'run = deferred(\n    "kohakuterrarium.studio.studio:Studio.open"\n)\n',
        'studio = deferred_module("kohakuterrarium.studio.studio")\n',
    ],
)
def test_a_deferred_import_is_an_edge_of_the_graph(source):
    facts = dep_graph.extract_imports(
        ast.parse(source), "kohakuterrarium.core.events", Path("events.py")
    )
    modules = {"kohakuterrarium.core.events", "kohakuterrarium.studio.studio"}
    graph, _ = dep_graph.build_graph(facts, modules, include_in_function=True)
    assert graph == {"kohakuterrarium.core.events": {"kohakuterrarium.studio.studio"}}
    eager, _ = dep_graph.build_graph(facts, modules, include_in_function=False)
    assert not eager


LAYERS = {
    "layers": [
        {"name": "low", "packages": ["errors", "utils"]},
        {"name": "alone", "packages": ["browser"]},
        {"name": "middle", "packages": ["core"]},
        {"name": "assembled", "packages": ["core.agent"]},
        {"name": "high", "packages": ["studio", ""]},
    ],
    "only": {"browser": ["errors", "utils"]},
    "exceptions": [],
    "large_folders": {"studio": {"files": 25, "reason": "one per page"}},
}


@pytest.mark.parametrize(
    ("module", "source", "refused"),
    [
        ("core.events", "from kohakuterrarium.utils import x", ""),
        ("studio.x", "from kohakuterrarium.core.agent.y import run", ""),
        ("core.events", "from kohakuterrarium import __version__", ""),
        (
            "core.events",
            "from kohakuterrarium import Studio",
            "core is below kohakuterrarium",
        ),
        ("core.events", "import kohakuterrarium.studio.x", "core is below studio"),
        ("core.events", "from kohakuterrarium.core import agent", "below core.agent"),
        (
            "core.events",
            "def f():\n    import kohakuterrarium.studio.x",
            "below studio",
        ),
        ("core.x", 'f = deferred("kohakuterrarium.studio.x:run")', "below studio"),
        ("core.x", "if TYPE_CHECKING:\n    import kohakuterrarium.studio.x", ""),
        ("browser.x", "import kohakuterrarium.errors", ""),
        (
            "browser.x",
            "if TYPE_CHECKING:\n    import kohakuterrarium.core.x",
            "browser imports only",
        ),
        ("utils", "import kohakuterrarium.browser.x", "utils is below browser"),
    ],
)
def test_an_import_goes_down_the_layers_only(module, source, refused):
    names = "utils errors browser.x core.events core.x core.agent core.agent.y"
    modules = {f"kohakuterrarium.{name}" for name in (*names.split(), "studio.x")}
    facts = dep_graph.extract_imports(
        ast.parse(source), f"kohakuterrarium.{module}", Path("x.py")
    )
    problems = dep_graph.check_layers(facts, modules | {"kohakuterrarium"}, LAYERS)
    assert len(problems) == bool(refused) and refused in "".join(problems)


@pytest.mark.parametrize(
    ("sources", "refused"),
    [
        ({"core.x": "import psutil"}, "psutil"),
        ({"core.x": 'f = deferred("psutil:Process")'}, "psutil"),
        ({"core.x": 'def f():\n    import_module("psutil")'}, "psutil"),
        ({"core.x": "import httpx, json"}, None),
        # In an extra, for Windows only, left out of the Android app.
        ({"core.x": "import keyring"}, "core.x"),
        ({"core.x": "import winpty"}, "core.x"),
        ({"core.x": "import pymupdf"}, "core.x"),
        ({"core.x": "try:\n    import keyring\nexcept ImportError:\n    pass"}, None),
        ({"core.x": "def f():\n    import keyring"}, None),
        # A part that needs its extra, and what imports it on a way around.
        ({"terminal.ktui.x": "import kohakutui"}, None),
        (
            {
                "terminal.ktui": "import kohakutui",
                "terminal.ktui.words": "",
                "cli.y": "from kohakuterrarium.terminal.ktui import words",
                "cli.x": "import kohakuterrarium.cli.y",
            },
            "cli.x",
        ),
    ],
)
def test_a_plain_installation_has_what_kt_imports(monkeypatch, sources, refused):
    monkeypatch.chdir(ROOT)
    modules = {f"kohakuterrarium.{name}" for name in sources}
    facts = [
        fact
        for name, source in sources.items()
        for fact in dep_graph.extract_imports(
            ast.parse(source), f"kohakuterrarium.{name}", Path("x.py")
        )
    ]
    monkeypatch.setattr(dep_graph, "FROM_ELSEWHERE", {})
    monkeypatch.setattr(dep_graph, "PARTS_FOR", {"terminal.ktui": "kohakutui"})
    problems = dep_graph.check_declared(facts, modules, *dep_graph.load_dependencies())
    problems = [one for one in problems if "take it from" not in one]
    assert bool(problems) == bool(refused), problems
    assert not refused or any(refused in one for one in problems)


def test_a_new_package_needs_a_place_and_an_unused_exception_goes():
    layers = {
        **LAYERS,
        "exceptions": [{"from": "core.x", "to": "studio.x", "reason": "once"}],
    }
    problems = dep_graph.check_layers([], {"kohakuterrarium.new.x"}, layers)
    assert ["new.x is in no layer" in p for p in problems] == [True, False]
    assert "core.x -> studio.x" in problems[1]


def test_a_folder_grows_only_with_a_reason():
    assert dep_graph.check_folders({"studio": 25, "core": 20}, LAYERS) == []
    (full,) = dep_graph.check_folders({"studio": 25, "core": 21}, LAYERS)
    assert full.startswith("core has 21 files")
    (more,) = dep_graph.check_folders({"studio": 26}, LAYERS)
    assert more.startswith("studio has 26 files")
    (small,) = dep_graph.check_folders({"studio": 9}, LAYERS)
    assert "take it from large_folders" in small


@over_the_sources
def test_allowlist_entries_are_line_free_and_live(monkeypatch):
    """Every allowlist entry matches by file+function+target and still
    covers a real in-function import.

    Line-pinned entries break on any unrelated edit above them (comment
    rewrites shifted 22 entries at once), and stale entries accumulate
    silently because the linter never reports unused ones.
    """
    monkeypatch.chdir(ROOT)
    facts, parse_errors, _ = _source_facts()
    assert parse_errors == []
    fn_facts = [f for f in facts if f["in_function"]]

    for entry in dep_graph.load_allowlist():
        where = f"{entry.get('file')}:{entry.get('function')}"
        assert "line" not in entry, f"line-pinned allowlist entry: {where}"
        assert entry.get("function") and entry.get(
            "target"
        ), f"allowlist entry must name function and target: {where}"
        assert entry.get(
            "reason", ""
        ).strip(), f"allowlist entry needs a reason: {where}"
        assert any(
            dep_graph._matches(entry, f) for f in fn_facts
        ), f"stale allowlist entry (no matching in-function import): {where}"
