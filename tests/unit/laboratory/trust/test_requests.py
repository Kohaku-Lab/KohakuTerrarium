"""What a worker may ask of the host and of another worker, through real sockets."""

import asyncio

import pytest

from kohakuterrarium.laboratory._internal.app.app import build_app_envelope
from kohakuterrarium.laboratory._internal.client import (
    RequestRefusedError,
)
from kohakuterrarium.laboratory._internal.control import (
    build_register_creature,
    build_subscribe,
    build_unregister_creature,
)
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.streams import StreamDemux
from tests.helpers.machines.lab_sockets import Heard, laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

# Services of a worker that only the host uses, one request of each.
OF_ANOTHER_WORKER = [
    ("studio.identity", "get_api_key"),
    ("studio.identity", "save_key"),
    ("studio.catalog", "install"),
    ("studio.deploy", "deploy"),
    ("studio.settings", "drive_save"),
    ("terrarium.attach", "start"),
    ("terrarium.events", "subscribe_runtime"),
    ("terrarium.files", "read"),
    ("terrarium.files", "write"),
    ("terrarium.group", "send"),
    ("terrarium.node", "call"),
    ("terrarium.output_wire", "inject"),
    ("terrarium.pty", "start"),
    ("terrarium.runtime", "add_creature"),
    ("terrarium.session", "history"),
    ("terrarium.stream", "frame"),
    ("a.namespace.nobody.listed", "ask"),
]

# Requests that change or read out the host.
OF_THE_HOST = [
    ("studio.identity", "save_key"),
    ("studio.identity", "remove_key"),
    ("studio.identity", "list_keys"),
    ("studio.identity", "list_mcp_servers"),
    ("studio.identity", "codex_login"),
    ("studio.identity", "codex_reset_consume"),
    ("studio.catalog", "install"),
    ("studio.settings", "drive_save"),
    ("terrarium.files", "write"),
    ("terrarium.group", "deliver"),
    ("terrarium.node", "call"),
    ("terrarium.runtime", "add_creature"),
    ("a.namespace.nobody.listed", "ask"),
]


async def test_a_worker_reaches_no_service_of_another_worker():
    async with laboratory("asker", "target") as (host, asker, target):
        heard = {ns: Heard(target, ns) for ns in {ns for ns, _ in OF_ANOTHER_WORKER}}
        for namespace, kind in OF_ANOTHER_WORKER:
            with pytest.raises(RequestRefusedError):
                await asker.request(
                    to_node="target", namespace=namespace, type=kind, body={}, timeout=5
                )
            await asker.notify(to_node="target", namespace=namespace, type=kind)
        # The host still reaches every one of them, after all that was sent before.
        for namespace in heard:
            assert await host.request(
                to_node="target", namespace=namespace, type="ask", timeout=30
            ) == {"served": True}
        for namespace, extension in heard.items():
            assert [m.sender_node for m in extension.messages] == [
                HOST_NODE_ID
            ], namespace


async def test_a_worker_reaches_no_managing_service_of_the_host():
    async with laboratory("asker") as (host, asker):
        heard = {ns: Heard(host, ns) for ns in {ns for ns, _ in OF_THE_HOST}}
        for namespace, kind in OF_THE_HOST:
            with pytest.raises(RequestRefusedError):
                await asker.request(
                    to_node=HOST_NODE_ID,
                    namespace=namespace,
                    type=kind,
                    body={},
                    timeout=5,
                )
        assert {ns: e.messages for ns, e in heard.items()} == {ns: [] for ns in heard}


async def test_a_worker_subscribes_only_to_the_channel_it_was_told_to():
    wanted = {"graph_id": "g", "channel": "talk"}
    told = {"peer": "target", **wanted, "target_graph_id": "mine"}

    async with laboratory("asker", "target") as (host, asker, target):
        there = Heard(target, "terrarium.broadcast", {"subscribed": True})

        async def subscribe(**body):
            return await asker.request(
                to_node="target",
                namespace="terrarium.broadcast",
                type="subscribe",
                body={**wanted, **body},
                timeout=30,
            )

        with pytest.raises(RequestRefusedError):
            await subscribe()

        async def follow_the_host(message):
            with pytest.raises(RequestRefusedError):
                await subscribe(channel="another")
            with pytest.raises(RequestRefusedError):
                await subscribe(graph_id="another")
            return await subscribe()

        asker.register_app_extension("terrarium.broadcast", follow_the_host)
        answer = await host.request(
            to_node="asker",
            namespace="terrarium.broadcast",
            type="proxy_subscribe",
            body=told,
            timeout=30,
        )
        assert answer == {"subscribed": True}
        assert [message.body for message in there.messages] == [wanted]

        # Its own subscription it can end, and messages pass, at any time.
        for kind in ("unsubscribe", "inject"):
            await asker.request(
                to_node="target",
                namespace="terrarium.broadcast",
                type=kind,
                body=wanted,
                timeout=30,
            )
        with pytest.raises(RequestRefusedError):
            await subscribe()
        assert len(there.messages) == 3


async def test_an_answer_counts_only_from_the_node_that_was_asked():
    async with laboratory("asked", "other", "third") as (host, asked, other, third):
        seen = asyncio.Event()
        release = asyncio.Event()
        ids = []

        async def slow(message):
            ids.append(message.request_id)
            seen.set()
            await release.wait()
            return {"from": "asked"}

        asked.register_app_extension("terrarium.broadcast", slow)

        async def answer_in_its_place(to_node):
            await other.send(
                build_app_envelope(
                    from_node="other",
                    to_node=to_node,
                    namespace="terrarium.broadcast",
                    type="inject",
                    body={"from": "other"},
                    in_reply_to=ids[-1],
                )
            )

        for asker, name in ((host, HOST_NODE_ID), (third, "third")):
            seen.clear()
            release.clear()
            waiting = asyncio.create_task(
                asker.request(
                    to_node="asked",
                    namespace="terrarium.broadcast",
                    type="inject",
                    timeout=10,
                )
            )
            await asyncio.wait_for(seen.wait(), 30)
            await answer_in_its_place(name)
            await wait_for_control(host, other)
            release.set()
            assert await waiting == {"from": "asked"}


async def test_a_registered_name_takes_no_messages_of_a_node():
    async with laboratory("rogue", "target", "peer") as (host, rogue, target, peer):
        at_rogue = Heard(rogue, "terrarium.broadcast", {"by": "rogue"})
        Heard(target, "terrarium.broadcast", {"by": "target"})
        await rogue.send(
            build_register_creature(
                from_node="rogue", to_node=HOST_NODE_ID, ref="target"
            )
        )
        await wait_for_control(host, rogue)
        for asker in (host, peer):
            assert await asker.request(
                to_node="target",
                namespace="terrarium.broadcast",
                type="inject",
                timeout=30,
            ) == {"by": "target"}
        assert at_rogue.messages == []


async def test_a_creature_name_stays_with_the_worker_that_registered_it():
    async with laboratory("rogue", "owner") as (host, rogue, owner):
        await owner.send(
            build_register_creature(from_node="owner", to_node=HOST_NODE_ID, ref="cat")
        )
        await wait_until(lambda: host.addressing.resolve_creature("cat") == "owner")
        await rogue.send(
            build_register_creature(from_node="rogue", to_node=HOST_NODE_ID, ref="cat")
        )
        await rogue.send(
            build_unregister_creature(
                from_node="rogue", to_node=HOST_NODE_ID, ref="cat"
            )
        )
        await wait_for_control(host, rogue)
        assert host.addressing.resolve_creature("cat") == "owner"


async def wait_for_control(host, client):
    """Return once the host has handled everything ``client`` sent before."""
    channel = f"after-{client.client_id}"
    await client.send(
        build_subscribe(
            from_node=client.client_id, to_node=HOST_NODE_ID, channel=channel
        )
    )
    await wait_until(lambda: client.client_id in host.addressing.listeners(channel))


async def test_a_stream_takes_frames_from_its_own_node_only():
    async with laboratory("producer", "other") as (host, producer, other):
        demux = StreamDemux(host)
        queue = demux.register("s1", target_node="producer")
        for sender, text in ((other, "forged"), (producer, "real")):
            await sender.notify(
                to_node=HOST_NODE_ID,
                namespace="terrarium.stream",
                type="frame",
                body={"stream_id": "s1", "text": text},
            )
            await wait_for_control(host, sender)
        assert (await asyncio.wait_for(queue.get(), 30))["text"] == "real"
        assert queue.empty()


async def test_an_application_opens_its_own_namespace():
    async with laboratory("asker", "target") as (host, asker, target):
        there, here = Heard(target, "my.app"), Heard(host, "my.app")
        host.rights.allow("worker", "my.app", "ping")
        host.rights.allow("host", "my.app")

        async def ask(node, kind):
            return await asker.request(
                to_node=node, namespace="my.app", type=kind, timeout=30
            )

        assert await ask("target", "ping") == {"served": True}
        assert await ask(HOST_NODE_ID, "anything") == {"served": True}
        with pytest.raises(RequestRefusedError):
            await ask("target", "erase")
        assert (len(there.messages), len(here.messages)) == (1, 1)


@pytest.mark.parametrize("claimed", [HOST_NODE_ID, "target", "nobody"])
async def test_a_worker_cannot_speak_as_somebody_else(claimed):
    async with laboratory("asker", "target") as (host, asker, target):
        heard = {node: Heard(node, "any") for node in (host, target)}
        host.rights.allow("host", "any")
        for to_node in (HOST_NODE_ID, "target"):
            words = {"namespace": "any", "type": "ask", "body": {}}
            await asker.send(
                build_app_envelope(from_node=claimed, to_node=to_node, **words)
            )
        # What follows on the same line arrives, and has the right name.
        await asker.request(to_node=HOST_NODE_ID, namespace="any", type="own")
        await host.request(to_node="target", namespace="any", type="own")
        assert [said.type for one in heard.values() for said in one.messages] == [
            "own",
            "own",
        ]
