"""A list that the threads of a server, and several servers, read and change at once."""

import json

import pytest

from kohakuterrarium.api.machines.paired.store import MachineStore
from kohakuterrarium.api.push.devices import PushDevices
from kohakuterrarium.api.remote_access.agents.store import AgentStore
from kohakuterrarium.api.remote_access.pairing.devices import DeviceStore


def _push(name: str) -> dict:
    texts = dict.fromkeys(("p256dh", "auth", "key"), "")
    tables = {"proof": {}, "words": {}, "wants": {}}
    url = f"https://push.example/{name}"
    return {"name": name, "endpoint": url, "user": None, **texts, **tables}


STORES = {
    "devices": (DeviceStore, lambda store, name: store.add(name, "home")),
    "machines": (MachineStore, lambda store, name: store.add(name, name, None, "")),
    "agents": (
        AgentStore,
        lambda store, name: store.add_key(name, "https://a.example"),
    ),
    "push": (PushDevices, lambda store, name: store.put(**_push(name))),
}


@pytest.mark.parametrize("kind", STORES)
def test_a_change_during_a_reading_loses_nobody(kind, tmp_path, monkeypatch):
    """A reader has seen that the file is new and not yet what is in it, when another
    thread of the same server changes the list."""
    make, add = STORES[kind]
    path = tmp_path / "remote" / "list.json"
    store, beside = make(path), make(path)
    add(store, "first")
    add(beside, "second")
    parse, waiting = json.loads, ["third"]

    def interrupted(text, **options):
        if waiting:
            add(store, waiting.pop())
        return parse(text, **options)

    with monkeypatch.context() as patched:
        patched.setattr(json, "loads", interrupted)
        store.all()
    add(store, "fourth")
    assert not waiting and len(make(path).all()) == len(store.all()) == 4
