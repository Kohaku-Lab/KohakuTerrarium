"""``terrarium/service/node/registry.py``: operations that are loaded when asked."""

import sys

import pytest

from kohakuterrarium.terrarium.service.node import registry

LATE = '''
from kohakuterrarium.terrarium.service.node.registry import node_op, node_stream

@node_op("late.look")
async def look(service):
    return "seen"

@node_stream("late.watch")
async def watch(service, port):
    """Nothing to watch."""
'''


@pytest.fixture
def late(tmp_path, monkeypatch):
    for table in ("_operations", "_streams", "_later_operations", "_later_streams"):
        monkeypatch.setattr(registry, table, dict(getattr(registry, table)))
    (tmp_path / "late_operations.py").write_text(LATE, encoding="utf-8")
    monkeypatch.syspath_prepend(tmp_path)
    yield "late_operations"
    sys.modules.pop("late_operations", None)


async def test_what_is_offered_later_is_named_now_and_loaded_when_asked(late):
    names = ("late.look", "late.gone")
    registry.offer_later(late, operations=names, streams=("late.watch",))
    assert {*names} <= {*registry.operation_names()}
    assert "late.watch" in registry.stream_names()
    assert late not in sys.modules

    assert await registry.operation("late.look").run(None) == "seen"
    assert registry.stream_handler("late.watch").__name__ == "watch"
    with pytest.raises(registry.NodeOperationError, match="late.gone"):
        registry.operation("late.gone")


def test_an_unknown_name_loads_nothing(late):
    registry.offer_later(late, operations=("late.look",))
    with pytest.raises(registry.NodeOperationError):
        registry.operation("late.other")
    assert late not in sys.modules
