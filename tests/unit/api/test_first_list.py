"""Unit tests for ``api/first_list.py``."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.api import first_list
from kohakuterrarium.api.first_list import FirstList, tells_first_list

pytestmark = pytest.mark.timeout(20)


async def test_it_waits_for_the_answer_of_the_route():
    first = FirstList()
    conn = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(first_list=first)))
    waiting = asyncio.create_task(first.wait())
    request = tells_first_list(conn)
    await anext(request)
    await asyncio.sleep(0.05)
    assert not waiting.done()
    await anext(request, None)
    await asyncio.wait_for(waiting, 1)
    # Who comes later does not wait.
    await asyncio.wait_for(first.wait(), 1)


async def test_a_server_without_a_page_goes_on(monkeypatch):
    monkeypatch.setattr(first_list, "WAITS_SECONDS", 0.05)
    await asyncio.wait_for(FirstList().wait(), 5)
