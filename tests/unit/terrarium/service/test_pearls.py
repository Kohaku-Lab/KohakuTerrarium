"""Unit tests for :mod:`kohakuterrarium.terrarium.service.pearls`."""

import pytest

from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


async def test_local_without_a_session_lists_nothing_and_finds_nothing():
    engine = await TestTerrariumBuilder().with_creature("alice").build()
    try:
        service = LocalTerrariumService(engine)
        assert (await service.list_pearls("alice"))["pearls"] == []
        with pytest.raises(NotFoundError):
            await service.read_pearl_version("alice", pearl_id="p", version_id="v")
        of = {"pearl_id": "p", "version_id": "v"}
        with pytest.raises(NotFoundError):
            await service.report_page_errors("alice", **of, errors=[])
        with pytest.raises(NotFoundError):
            await service.save_pearl(
                "alice", pearl_id="p", based_on="v", content="x", title=None
            )
        with pytest.raises(NotFoundError):
            await service.make_pearl(
                "alice", kind="doc", title="T", content="x", artifact=None
            )
    finally:
        await engine.shutdown()
