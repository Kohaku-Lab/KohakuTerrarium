"""Unit tests for :mod:`kohakuterrarium.laboratory.adapters.terrarium.team_notes`."""

import asyncio
from types import SimpleNamespace

from kohakuterrarium.laboratory.adapters.terrarium.team_notes import (
    NAMESPACE,
    TeamNotesEar,
    TeamNotesLink,
)


class _Node:
    def __init__(self, fails=False):
        self.sent, self.handlers, self.fails = [], {}, fails

    async def notify(self, **message):
        if self.fails:
            raise ConnectionError("away")
        self.sent.append(message)

    def register_app_extension(self, namespace, handler):
        self.handlers[namespace] = handler

    def unregister_app_extension(self, namespace):
        return self.handlers.pop(namespace, None) is not None


def test_only_a_graph_with_a_link_goes_on_elsewhere():
    engine = SimpleNamespace()
    link = TeamNotesLink(engine, _Node())
    assert engine._team_link is link and not link.linked("g")
    links = {"g": {"w2": {"far"}}}
    engine._broadcast_adapter = SimpleNamespace(
        links_of=lambda g: links.get(g, {}), listeners_changed=lambda: None
    )
    assert link.linked("g") and not link.linked("other")


async def test_the_host_hears_of_the_graph_that_changed():
    worker, host, woken = _Node(), _Node(), []
    ear = TeamNotesEar(host, woken.append)
    link = TeamNotesLink(SimpleNamespace(), worker)
    link.changed("g")
    await asyncio.sleep(0)
    (message,) = worker.sent
    assert (message["to_node"], message["namespace"]) == ("_host", NAMESPACE)
    assert "text" not in str(message["body"])
    handler = host.handlers[NAMESPACE]
    await handler(SimpleNamespace(type=message["type"], body=message["body"]))
    await handler(SimpleNamespace(type="changed", body=None))
    await handler(SimpleNamespace(type="other", body={"graph_id": "g"}))
    assert woken == ["g"]
    ear.detach()
    assert host.handlers == {}


async def test_a_host_that_is_away_does_not_fail_the_change():
    link = TeamNotesLink(SimpleNamespace(), _Node(fails=True))
    link.changed("g")
    await asyncio.gather(*link._tasks)
