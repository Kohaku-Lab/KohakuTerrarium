"""A worker whose connection ended comes back, through real sockets."""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal.client import LinkLostError
from tests.helpers.machines.lab_sockets import TOKEN, Heard, Wire, join, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

ASK = dict(namespace="terrarium.files", type="read", timeout=5.0)


async def test_a_worker_takes_over_its_own_dead_connection():
    async with laboratory() as (host,), Wire(host) as wire:
        worker = await join(host, "w1", over=wire)
        Heard(worker, "terrarium.files", {"by": "w1"})
        try:
            before = worker.link
            wire.cut_at_worker()
            await asyncio.sleep(0.3)
            assert "w1" in host.alive_clients()
            wire.repair()
            assert await asyncio.wait_for(worker.linked(), 30) > before
            assert await host.request(to_node="w1", **ASK) == {"by": "w1"}
        finally:
            await worker.stop()


async def test_a_refused_worker_comes_back_when_its_token_counts_again():
    async with laboratory() as (host,), Wire(host) as wire:
        worker = await join(host, "w1", over=wire)
        try:
            host.set_token("another")
            wire.cut_at_worker()
            wire.repair()
            await asyncio.sleep(1.0)
            assert not worker.is_connected
            host.set_token(TOKEN)
            await asyncio.wait_for(worker.linked(), 30)
            assert host.alive_clients() == {"w1"}
        finally:
            await worker.stop()


async def test_a_message_for_one_connection_does_not_go_over_the_next():
    async with laboratory() as (host,), Wire(host) as wire:
        host.rights.allow("host", "app")
        heard = Heard(host, "app")
        worker = await join(host, "w1", over=wire)
        said = dict(to_node="_host", namespace="app", type="x")
        try:
            first = worker.link
            await worker.notify_over(first, **said, body="over the first")
            await wait_until(lambda: len(heard.messages) == 1)
            wire.cut_at_worker()
            wire.repair()
            while worker.link in (0, first):
                await asyncio.sleep(0.02)
            with pytest.raises(LinkLostError):
                await worker.notify_over(first, **said, body="too late")
            await worker.notify_over(worker.link, **said, body="over the second")
            await wait_until(lambda: len(heard.messages) == 2)
            assert [one.body for one in heard.messages] == [
                "over the first",
                "over the second",
            ]
        finally:
            await worker.stop()
