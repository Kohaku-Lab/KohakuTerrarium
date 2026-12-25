"""A server with one Gem, whose first wake is over."""

import pytest

from kohakuterrarium.studio.persistence.session_index import close_session_index

from tests.helpers.managers.gem_life import HOUR, MONDAY, new_life


@pytest.fixture
async def life(tmp_path, monkeypatch):
    life, life_minds = new_life(tmp_path, monkeypatch, MONDAY + 10 * HOUR)
    life.minds = life_minds
    await life.begin()
    yield life
    await life.end()
    close_session_index()


@pytest.fixture
async def ruby(life, tmp_path):
    await life.host.create(
        {
            "name": "Ruby",
            "creature": str(tmp_path / "jewel"),
            "settings": {"timezone": "UTC", "worker": str(tmp_path / "helper")},
        }
    )
    await life.settled()
    await life.pass_time(1)
    return life.ruby
