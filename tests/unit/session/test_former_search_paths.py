"""The import paths ``session.memory.*`` lead to :mod:`kohakuterrarium.session.search`."""

from kohakuterrarium.session.memory import embedding as former_embedding
from kohakuterrarium.session.memory.index import SessionMemory
from kohakuterrarium.session.memory.source_events import (
    sourced_events as former_events,
)
from kohakuterrarium.session.search.index import HistoryIndex
from kohakuterrarium.session.search.models import embedding
from kohakuterrarium.session.search.source_events import sourced_events


def test_former_paths_give_the_same_objects():
    assert SessionMemory is HistoryIndex
    assert former_events is sourced_events
    for name in ("BaseEmbedder", "NullEmbedder", "create_embedder"):
        assert getattr(former_embedding, name) is getattr(embedding, name)
