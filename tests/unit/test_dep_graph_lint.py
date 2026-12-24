"""Guard the dependency-graph linter.

Re-runs the same checks the CI lint job runs:
1. No file fails to read or parse.
2. The runtime import graph (including function-local imports) is acyclic.
3. Every in-function import is either auto-allowed (optional/platform/
   try-except ImportError) or explicitly listed in
   ``scripts/dep_graph_allowlist.json`` with a reason.

The script lives outside ``src/``; load it by path so the test runs from
the in-place layout without requiring a pip install of ``scripts``.
"""

import ast
import functools
import importlib.util
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT_PATH = REPO_ROOT / "scripts" / "dep_graph.py"


def _load_dep_graph():
    spec = importlib.util.spec_from_file_location("dep_graph", SCRIPT_PATH)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


@functools.cache
def _source_facts():
    """What the linter reads in src/, read once; call it from ``REPO_ROOT``."""
    return _load_dep_graph().collect_facts()


def test_dep_graph_passes_all_gates(monkeypatch):
    monkeypatch.chdir(REPO_ROOT)
    dep_graph = _load_dep_graph()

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

    # The browser runtime is a library: it never reaches the top tiers.
    assert dep_graph.check_tier_violations(
        {"kohakuterrarium.browser.session": {"kohakuterrarium.studio.studio"}}
    ) == [
        (
            "kohakuterrarium.browser.session",
            "kohakuterrarium.studio.studio",
            "browser",
            "studio",
        )
    ]
    browser_tier = [
        v for v in dep_graph.check_tier_violations(runtime) if v[2] == "browser"
    ]
    assert browser_tier == [], browser_tier


@pytest.mark.parametrize(
    "source",
    [
        'run = deferred(\n    "kohakuterrarium.studio.studio:Studio.open"\n)\n',
        'studio = deferred_module("kohakuterrarium.studio.studio")\n',
    ],
)
def test_a_deferred_import_is_an_edge_of_the_graph(source):
    dep_graph = _load_dep_graph()
    facts = dep_graph.extract_imports(
        ast.parse(source), "kohakuterrarium.core.events", Path("events.py")
    )
    modules = {"kohakuterrarium.core.events", "kohakuterrarium.studio.studio"}
    graph, _ = dep_graph.build_graph(facts, modules, include_in_function=True)
    assert [v[:2] for v in dep_graph.check_tier_violations(graph)] == [
        ("kohakuterrarium.core.events", "kohakuterrarium.studio.studio")
    ]
    eager, _ = dep_graph.build_graph(facts, modules, include_in_function=False)
    assert not eager


def test_browser_and_computer_import_only_the_screen_errors_and_utils(monkeypatch):
    """No ``browser/``, ``computer/`` or ``screen/`` module imports the rest of the framework, at any depth.

    Imports inside functions and under ``TYPE_CHECKING`` count too.
    """
    monkeypatch.chdir(REPO_ROOT)
    dep_graph = _load_dep_graph()
    facts, _, all_modules = _source_facts()
    assert dep_graph.check_allowed_tiers(facts, all_modules) == []
    shared = {"screen", "errors", "utils"}
    for tier in ("browser", "computer", "screen"):
        assert dep_graph.ALLOWED_TIER_TARGETS[tier] == {tier, *shared}


def test_the_browser_boundary_check_sees_every_kind_of_import():
    dep_graph = _load_dep_graph()
    modules = {
        "kohakuterrarium",
        "kohakuterrarium.browser.x",
        "kohakuterrarium.core.agent",
        "kohakuterrarium.builtins.plugins.browser.plugin",
        "kohakuterrarium.errors",
        "kohakuterrarium.utils.logging",
        "kohakuterrarium.browser.y",
    }

    def fact(target, **kind):
        return {
            "from_mod": "kohakuterrarium.browser.x",
            "target": target,
            "type_checking": kind.get("type_checking", False),
            "in_function": kind.get("in_function"),
        }

    allowed = [
        fact("kohakuterrarium.errors"),
        fact("kohakuterrarium.utils.logging", in_function="f"),
        fact("kohakuterrarium.browser.y", type_checking=True),
        fact("playwright.async_api", in_function="load"),
    ]
    assert dep_graph.check_allowed_tiers(allowed, modules) == []
    refused = [
        fact("kohakuterrarium.core.agent"),
        fact("kohakuterrarium.core.agent", type_checking=True),
        fact("kohakuterrarium.builtins.plugins.browser.plugin", in_function="g"),
        fact("kohakuterrarium"),
    ]
    found = dep_graph.check_allowed_tiers(refused, modules)
    assert sorted(found) == sorted(
        {
            (
                "kohakuterrarium.browser.x",
                "kohakuterrarium.core.agent",
                "browser",
                "core",
            ),
            (
                "kohakuterrarium.browser.x",
                "kohakuterrarium.builtins.plugins.browser.plugin",
                "browser",
                "builtins",
            ),
            ("kohakuterrarium.browser.x", "kohakuterrarium", "browser", ""),
        }
    )


def test_allowlist_entries_are_line_free_and_live(monkeypatch):
    """Every allowlist entry matches by file+function+target and still
    covers a real in-function import.

    Line-pinned entries break on any unrelated edit above them (comment
    rewrites shifted 22 entries at once), and stale entries accumulate
    silently because the linter never reports unused ones.
    """
    monkeypatch.chdir(REPO_ROOT)
    dep_graph = _load_dep_graph()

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
