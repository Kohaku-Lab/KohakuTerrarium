"""A scan of every config or preset leaves the server free for other requests."""

import asyncio

import pytest

from kohakuterrarium.api.routes.catalog import models, terrariums_scan
from kohakuterrarium.api.routes.catalog.creatures import scan
from tests.helpers.loop_witness import LoopWitness
from tests.helpers.network.work_folders import ALL_PATHS


@pytest.mark.parametrize(
    "module, reads, route",
    [
        (
            scan,
            "scan_creatures_in_dirs",
            lambda: scan.list_creature_configs(paths=ALL_PATHS),
        ),
        (
            terrariums_scan,
            "scan_terrariums_in_dirs",
            lambda: terrariums_scan.list_terrarium_configs(paths=ALL_PATHS),
        ),
        (models, "list_all_models", models.list_models),
    ],
    ids=["creatures", "terrariums", "models"],
)
async def test_the_loop_goes_on_meanwhile(monkeypatch, module, reads, route):
    witness = LoopWitness(asyncio.get_running_loop())

    def read(*_):
        witness.observe()
        return []

    monkeypatch.setattr(module, reads, read)
    await route()
    assert witness.never_blocked
