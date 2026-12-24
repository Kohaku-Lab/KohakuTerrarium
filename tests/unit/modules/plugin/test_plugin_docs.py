"""Which plugin answers for a documentation name, and what it says when it cannot."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.modules.plugin.base import BasePlugin
from kohakuterrarium.modules.plugin.docs import split_doc_name
from kohakuterrarium.modules.plugin.manager.manager import PluginManager


class _Docs(BasePlugin):
    def __init__(self, name, prefix, topics, priority=50):
        super().__init__()
        self.name, self.doc_prefix, self.priority = name, prefix, priority
        self.topics = topics

    def doc_topics(self, context):
        return list(self.topics)

    def doc_topic(self, topic, context):
        return self.topics.get(topic)


class _Broken(_Docs):
    def doc_topics(self, context):
        raise RuntimeError("boom")

    doc_topic = lambda self, topic, context: self.doc_topics(context)  # noqa: E731


@pytest.mark.parametrize(
    "name, parts",
    [
        ("ui:quiz", ("ui", "quiz")),
        (" my.pkg-x_1: a b ", ("my.pkg-x_1", "a b")),
        ("ui:", ("ui", "")),
        *((n, None) for n in ("bash", ":quiz", "UI:quiz", "1ui:q", "a b:c")),
        ("x" * 33 + ":t", None),
    ],
)
def test_a_name_of_a_plugin_has_a_prefix(name, parts):
    assert split_doc_name(name) == parts


def test_a_name_is_answered_by_the_first_plugin_that_is_on_and_owns_it():
    manager = PluginManager()
    for plugin in (
        _Docs("late", "gloss", {"a": "late"}, priority=90),
        _Docs("early", "gloss", {"a": "early", "b": "2"}, priority=10),
        _Docs("bad", "Bad Prefix", {"a": "1"}),
        _Docs("none", "", {"a": "1"}),
        _Broken("broken", "broken", {}),
    ):
        manager.register(plugin)
    assert manager.lookup_doc("gloss:a") == "early"
    assert [manager.lookup_doc(n) for n in ("other:a", "bash", "bad:a")] == [None] * 3
    listed = manager.lookup_doc("gloss: ")
    assert "`gloss:a`" in listed and "`gloss:b`" in listed
    with pytest.raises(NotFoundError, match="gloss:zzz.*`gloss:a`"):
        manager.lookup_doc("gloss:zzz")
    with pytest.raises(NotFoundError, match="broken:x"):
        manager.lookup_doc("broken:x")
    assert manager.lookup_doc("broken:")
    manager.disable("early")
    assert manager.lookup_doc("gloss:a") == "late"
