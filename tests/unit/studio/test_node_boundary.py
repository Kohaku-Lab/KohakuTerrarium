"""Only the node side of Studio touches an engine, an agent or an open session store.

The API and the rest of Studio ask a node by the name of an operation, so that
the node may run in another process or on another machine.
"""

import ast
from pathlib import Path

import kohakuterrarium

SOURCE = Path(kohakuterrarium.__file__).parent
ACQUIRE = {"as_engine", "host_engine_or_none", "get_engine"}
NAMES_ONE = {"request", "payload", "block", "one"}
INTERNALS = {"_creatures", "_topology", "_environments", "_session_stores"}
SERVICES = {"service", "svc", "here", "runtime", "local"}

# Runs beside the engine: the operations of a node, and the managers that live in it.
NODE_SIDE = (
    "studio/node/",
    "studio/audit/creatures.py",
    "studio/gems/",
    "studio/manage/",
    "studio/symbionts/",
)

# File → what it still does itself.
EXCEPTIONS = {
    "api/deps.py": "starts and stops the node of a server without accounts",
    "api/ext/__init__.py": "current_engine for packages",
    "studio/_runtime.py": "wraps an engine given in place of a service",
    "studio/facade_sessions.py": "the Python facade works beside its engine",
    "studio/setup/tutorial/run.py": "the lessons beside the engine of this computer",
    "studio/hooks.py": "Python hooks on creatures of this process",
    "studio/attach/policies.py": "synchronous hints of the facade",
    "studio/persistence/resume/resume.py": "adopts a saved session; run by the node",
    "studio/persistence/workspace_move.py": "moves a workspace; run by the node",
    "studio/raising/compare.py": "two generations side by side; run by the node",
    "studio/raising/from_session.py": "keeps a team or a creature; run by the node",
    "studio/raising/keeper/desk.py": "shows the keeper its trial; run by the node",
    "studio/raising/sessions.py": "the trial and the keeper; run by the node",
    "studio/sessions/live/after_start.py": "brings sessions back; run by the node",
    "studio/sessions/live/restore.py": "restarts sessions at boot",
    "studio/sessions/live/run_classes.py": "restarts sessions at boot",
    "studio/sessions/search/search.py": "searches an open store; run by the node",
    "studio/sessions/naming.py": "shows a name; run by the node",
    "studio/sessions/registry.py": "synchronous session readers",
    "studio/sessions/store_attach.py": "attaches a store; run by the node",
    "studio/sessions/summary/tracking.py": "follows sessions; run by the node",
}


def _name(node: ast.AST) -> str:
    match node:
        case ast.Name():
            return node.id
        case ast.Attribute():
            return node.attr
        case ast.Call():
            return _name(node.func)
    return ""


def _reaches(node: ast.AST) -> bool:
    """Whether ``node`` takes an engine, an agent or the inside of an engine."""
    match node:
        case ast.Call(func=ast.Name(id="getattr"), args=[_, ast.Constant(value=v), *_]):
            return v in INTERNALS or v == "agent"
        case ast.Call():
            return _name(node.func) in ACQUIRE
        case ast.Attribute(value=ast.Name(id="self")):
            return False
        # The browser of a request, and the name of an agent in a row or a body.
        case ast.Attribute(value=ast.Name(id=name), attr="agent") if name in NAMES_ONE:
            return False
        case ast.Attribute():
            of_service = node.attr == "engine" and _name(node.value) in SERVICES
            return of_service or node.attr in INTERNALS or node.attr == "agent"
    return False


def _reaching(area: str) -> dict[str, list[int]]:
    found = {}
    for path in (SOURCE / area).rglob("*.py"):
        name = path.relative_to(SOURCE).as_posix()
        if name.startswith(NODE_SIDE):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        lines = sorted({n.lineno for n in ast.walk(tree) if _reaches(n)})
        if lines:
            found[name] = lines
    return found


def test_only_the_node_reaches_into_the_runtime():
    found = _reaching("api") | _reaching("studio")
    assert {n: at for n, at in found.items() if n not in EXCEPTIONS} == {}
    assert sorted(EXCEPTIONS) == sorted(found), "an exception is no longer needed"


def test_the_check_sees_each_way_in():
    for code in (
        "host_engine_or_none(service)",
        "service.engine.list_graphs()",
        "engine._session_stores",
        "getattr(engine, '_topology', None)",
        "creature.agent.stop()",
        "getattr(creature, 'agent', None)",
    ):
        assert any(_reaches(n) for n in ast.walk(ast.parse(code))), code
    for code in (
        "self.engine",
        "service.list_creatures()",
        "request.engine",
        "request.agent",
    ):
        assert not any(_reaches(n) for n in ast.walk(ast.parse(code))), code
