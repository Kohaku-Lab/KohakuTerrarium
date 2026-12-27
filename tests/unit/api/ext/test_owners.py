"""Unit tests for ``api/ext/owners.py`` — owner resolution and the push bus."""

import asyncio
import importlib
import sys
import threading
from types import SimpleNamespace

import pytest
import yaml

from kohakuterrarium.api.auth.config import AuthConfig
from kohakuterrarium.api.ext.owners import (
    OwnerEventBus,
    OwnerUnsupportedError,
    resolve_owner,
)
from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.modules.ui_owner import (
    OwnerHasNoUIError,
    OwnerNotLoadedError,
    UICallContext,
)
from kohakuterrarium.packages.slots.ui import invalidate_ui_cache
from kohakuterrarium.studio.identity import ui_extensions
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError


async def test_bus_delivers_on_subscriber_loop_from_any_thread():
    bus = OwnerEventBus()
    got: list = []
    done = asyncio.Event()

    def deliver(event, data):
        got.append((event, data, threading.current_thread() is threading.main_thread()))
        done.set()

    token = bus.subscribe(("k",), deliver)
    assert bus.subscriber_count(("k",)) == 1
    thread = threading.Thread(target=bus.publish, args=(("k",), "tick", 1))
    thread.start()
    thread.join()
    await asyncio.wait_for(done.wait(), 10)
    assert got == [("tick", 1, True)]

    bus.publish(("other",), "tick", 2)
    bus.unsubscribe(("k",), token)
    bus.publish(("k",), "tick", 3)
    await asyncio.sleep(0)
    assert len(got) == 1
    assert bus.subscriber_count(("k",)) == 0
    bus.unsubscribe(("k",), token)


async def test_package_owner_failures(ui_package):
    ui_package("nohandler", ui={"handler": None})
    auth = AuthConfig()
    with pytest.raises(OwnerHasNoUIError):
        await resolve_owner(None, auth, "package:nohandler")
    with pytest.raises(OwnerNotLoadedError):
        await resolve_owner(None, auth, "package:ghost")
    with pytest.raises(InvalidRequestError):
        await resolve_owner(None, auth, "gadget:x")
    ui_package("alpha")
    ui_extensions.set_enabled("alpha", False)
    with pytest.raises(OwnerNotLoadedError):
        await resolve_owner(None, auth, "package:alpha")


async def test_a_node_of_an_older_version_knows_no_owners():
    class OutdatedNode:
        async def list_creatures(self):
            return [SimpleNamespace(creature_id="c", name="c", graph_id="s")]

        async def node_call(self, name, args, *, creature):
            raise NodeOperationError(name)

        node_stream = node_call

    auth = AuthConfig()
    owner = await resolve_owner(OutdatedNode(), auth, "plugin:budget", "s", "c")
    context = UICallContext(None, "", owner.owner, "c", False, True)
    with pytest.raises(OwnerUnsupportedError):
        await owner.state(context)
    with pytest.raises(OwnerUnsupportedError):
        await owner.follow(print, print, context)


async def test_a_handler_lives_until_its_own_package_changes(ui_package, packages_dir):
    module = ui_package("alpha")
    auth = AuthConfig()
    first = await resolve_owner(None, auth, "package:alpha")
    handler_cls = type(first.instance)
    ui_package("beta")
    again = await resolve_owner(None, auth, "package:alpha")
    assert again.instance is first.instance
    assert handler_cls.instances == 1
    assert sys._kt_ui_loads.count(module) == 1

    async def update(version):
        manifest = packages_dir / "alpha" / "kohaku.yaml"
        old = yaml.safe_load(manifest.read_text())
        manifest.write_text(yaml.safe_dump({**old, "version": version}))
        invalidate_ui_cache()
        return await resolve_owner(None, auth, "package:alpha")

    replaced = await update("0.4.0")
    assert replaced.instance is not first.instance
    assert importlib.import_module(module).CLOSED == [id(first.instance)]

    ended = []

    async def aclose():
        await asyncio.sleep(0)
        ended.append(True)

    replaced.instance.aclose = aclose
    await update("0.10.0")
    assert ended == [True]
