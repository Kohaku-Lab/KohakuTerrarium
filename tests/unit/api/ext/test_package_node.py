"""Unit tests for ``api/ext/package_node.py`` and ``studio/node/package_code.py``."""

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.ext.package_node import PackageNode
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.packages.slots.ui import get_package_ui, invalidate_ui_cache
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService

NODE_SOURCE = """
from os import getpid

from kohakuterrarium.errors import InvalidRequestError


def names(engine, *, prefix):
    return {prefix + c.name for c in engine.list_creatures()}


async def later(engine):
    return VERSION


def refuse(engine):
    raise InvalidRequestError("no such bot")


def _hidden(engine):
    return 1


VERSION = 1
"""

PAGE_SOURCE = """
from fastapi import APIRouter, Depends

from kohakuterrarium.api.ext import package_node

router = APIRouter()


@router.get("/names")
async def names(node=Depends(package_node)):
    return {"names": await node.call("names", prefix="x-")}


@router.get("/refuse")
async def refuse(node=Depends(package_node)):
    return await node.call("refuse")


class Handler:
    async def ui_state(self, context=None):
        return {"version": await context.node.call("later")}
"""


@pytest.fixture
def package(ui_package, packages_dir):
    """A package with ``ui.node``; gives the path of that module."""
    module = ui_package("alpha", ui={"node": "{module}_node"})
    (packages_dir / "alpha" / f"{module}.py").write_text(PAGE_SOURCE)
    path = packages_dir / "alpha" / f"{module}_node.py"
    path.write_text(NODE_SOURCE)
    return path


def test_the_page_and_the_handler_ask_the_module(package, reset_service):
    with TestClient(create_app()) as client:
        assert client.get("/api/ext/alpha/names").json() == {"names": []}
        refused = client.get("/api/ext/alpha/refuse")
        assert refused.status_code == 400
        assert refused.json() == {"detail": "no such bot"}
        state = client.post(
            "/api/extensions/owner/state", json={"owner": "package:alpha"}
        )
        assert state.json()["state"] == {"version": 1}


async def test_only_functions_the_module_defines_can_be_called(package):
    async with Terrarium() as engine:
        node = PackageNode("alpha", LocalTerrariumService(engine), list)
        assert await node.call_all("later") == [1]
        for name in ("_hidden", "getpid", "VERSION", "InvalidRequestError", "gone"):
            with pytest.raises(NotFoundError):
                await node.call(name)
        other = PackageNode("beta", LocalTerrariumService(engine), list)
        with pytest.raises(NotFoundError, match="ui.node"):
            await other.call("later")


async def test_all_accounts_answer_or_none_does(package):
    class Starting:
        def connected_nodes(self):
            return ()

        async def node_call(self, *args, **kwargs):
            raise ConnectionError("the node is starting")

    async with Terrarium() as one, Terrarium() as two:
        mine, theirs = LocalTerrariumService(one), LocalTerrariumService(two)
        everyone = [mine, theirs]
        node = PackageNode("alpha", mine, lambda: everyone)
        assert await node.call_all("later") == [1, 1]
        everyone.append(Starting())
        with pytest.raises(ConnectionError):
            await node.call_all("later")


async def test_an_updated_package_is_read_again(package):
    async with Terrarium() as engine:
        node = PackageNode("alpha", LocalTerrariumService(engine), list)
        assert await node.call("later") == 1
        package.write_text(NODE_SOURCE.replace("VERSION = 1", "VERSION = 22"))
        manifest = package.parent / "kohaku.yaml"
        manifest.write_text(manifest.read_text().replace("0.3.0", "0.3.10"))
        invalidate_ui_cache()
        assert await node.call("later") == 22


def test_a_wrong_name_marks_the_slot(ui_package):
    ui_package("alpha", ui={"node": "module:function"})
    assert "dotted.module" in get_package_ui("alpha").error
