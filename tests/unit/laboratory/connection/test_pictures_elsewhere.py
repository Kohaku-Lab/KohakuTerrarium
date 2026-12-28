"""The pictures of a session are there wherever it is looked at or goes on."""

import asyncio
import base64
import hashlib
import os
from contextlib import asynccontextmanager
from io import BytesIO
from types import SimpleNamespace
from urllib.parse import urlencode

import httpx
import pytest
from fastapi import FastAPI
from PIL import Image

from kohakuterrarium.api.answers.errors import kt_error_handler
from kohakuterrarium.api.deps import (
    get_service,
    get_service_factory,
    resolve_request_session_dir,
)
from kohakuterrarium.api.routes.attach import files as file_routes
from kohakuterrarium.api.routes.persistence import artifacts
from kohakuterrarium.api.routes.persistence.resume import (
    artifacts as resume_artifacts,
)
from kohakuterrarium.api.routes.persistence.resume import resume
from kohakuterrarium.api.routes.sessions_v2.creatures import pearls
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.core.tools.output import artifact_served_url
from kohakuterrarium.errors import KTError
from kohakuterrarium.machines.answers._worker_session import WorkerSessionAttacher
from kohakuterrarium.machines.answers.terrarium.broadcast import (
    TerrariumBroadcastAdapter,
)
from kohakuterrarium.machines.answers.terrarium.files import TerrariumFilesAdapter
from kohakuterrarium.machines.answers.terrarium.node import TerrariumNodeAdapter
from kohakuterrarium.machines.answers.terrarium.runtime import (
    TerrariumRuntimeAdapter,
)
from kohakuterrarium.machines.answers.terrarium.session import (
    TerrariumSessionAdapter,
)
from kohakuterrarium.laboratory.delivery.pictures import with_pictures
from kohakuterrarium.llm.media.reference import resolve_session_image_urls
from kohakuterrarium.llm.message import ImagePart, TextPart
from kohakuterrarium.session.artifact_sync.send import ArtifactTee
from kohakuterrarium.session.sync import SessionEventTee, SessionMirrorWriter
from kohakuterrarium.studio.attach.workspace.machine import NodeFiles
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.lab_sockets import laboratory
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)

PIXEL = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
)


@asynccontextmanager
async def machines(tmp_path, monkeypatch, *names):
    """A controller with its pages, and workers as ``kt lab-client`` puts them together."""
    saved = tmp_path / "sessions"
    monkeypatch.setenv("KT_SESSION_DIR", str(saved))
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    async with laboratory(*names) as (host, *nodes):
        here = Terrarium()
        service = MultiNodeTerrariumService(host=host, engine=here)
        TerrariumBroadcastAdapter(here, host)
        mirror = service.mirror = SessionMirrorWriter(
            host,
            saved / "mirror",
            is_here=lambda session_id: service.is_here(graph_id=session_id),
        )
        service._record.saved_owner = mirror.owner_of
        app = FastAPI()
        app.state.lab_mode = "lab-host"
        app.dependency_overrides[get_service] = lambda: service
        app.dependency_overrides[get_service_factory] = lambda: lambda: service
        app.dependency_overrides[resolve_request_session_dir] = lambda: saved
        app.add_exception_handler(KTError, kt_error_handler)
        app.include_router(resume.router, prefix="/api/sessions")
        app.include_router(artifacts.router, prefix="/api/sessions")
        app.include_router(file_routes.router, prefix="/api/files")
        engines, attachers = {"_host": here}, {}
        for node in nodes:
            name = node.client_id
            engine = engines[name] = Terrarium()
            attacher = WorkerSessionAttacher(
                engine, node, session_dir=tmp_path / name, worker_name=name
            )
            attachers[name] = attacher
            TerrariumRuntimeAdapter(engine, node, session_attacher=attacher)
            TerrariumSessionAdapter(engine, node, session_attacher=attacher)
            TerrariumFilesAdapter(engine, node)
            TerrariumBroadcastAdapter(engine, node)
            TerrariumNodeAdapter(engine, node)
            service.add_remote(name)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            try:
                yield SimpleNamespace(
                    service=service,
                    engines=engines,
                    attachers=attachers,
                    http=http,
                    saved=saved,
                )
            finally:
                for attacher in attachers.values():
                    attacher.close_all()
                for engine in engines.values():
                    await engine.shutdown()
                mirror.close()


async def session_with(kt, node, *pictures):
    """Start a session on ``node`` that sees ``pictures``; returns its id."""
    session = await lifecycle.start_creature(
        kt.service, config=AgentConfig(name="alpha"), on_node=node
    )
    await look_at(the_creature(kt, node), *pictures)
    return session.session_id


async def look_at(creature, *pictures):
    """One turn with pictures: bytes the session keeps as its own, or a URL."""
    parts = [TextPart(text="look")]
    for picture in pictures:
        if isinstance(picture, bytes):
            store = creature.agent.session_store
            name = f"tool_images/{hashlib.sha256(picture).hexdigest()}.png"
            path = store.write_artifact(name, picture)
            picture = artifact_served_url(store, name, path)
        parts.append(ImagePart(url=picture))
    assert (await creature.run(parts, timeout=10)).ok


def the_creature(kt, node):
    [creature] = kt.engines[node].list_creatures()
    return creature


def seen_by_model(creature):
    """The URLs of the pictures in the conversation, and what a provider is sent."""
    agent = creature.agent
    messages = agent.controller.conversation.to_messages()

    def urls(some):
        return [
            part["image_url"]["url"]
            for message in some
            if isinstance(message["content"], list)
            for part in message["content"]
            if part["type"] == "image_url"
        ]

    sent = resolve_session_image_urls(messages, session_path=agent.session_store.path)
    return urls(messages), [
        base64.b64decode(url.partition(",")[2]) for url in urls(sent)
    ]


async def move(kt, session_id, node):
    await lifecycle.stop_session(kt.service, session_id)
    answer = await kt.http.post(
        f"/api/sessions/{session_id}/resume", json={"on_node": node}
    )
    assert answer.status_code == 200, answer.text
    assert answer.json()["session"]["session_id"] == session_id


async def test_the_page_shows_a_picture_at_once_and_while_its_machine_is_away(
    tmp_path, monkeypatch
):
    async with machines(tmp_path, monkeypatch, "w1") as kt:
        with monkeypatch.context() as held_up:
            # Nothing reaches the copy: the page has to be served from the machine.
            held_up.setattr(ArtifactTee, "_send_file", _never)
            session_id = await session_with(kt, "w1", PIXEL)
            [url], _ = seen_by_model(the_creature(kt, "w1"))
            answer = await kt.http.get(url)
            assert (answer.status_code, answer.content) == (200, PIXEL)
            assert answer.headers["content-type"] == "image/png"
            missing = await kt.http.get(url + "x")
            assert missing.status_code == 404
        store = kt.engines["w1"]._session_stores[session_id]
        large = os.urandom(700_000)
        store.write_artifact("more/large.bin", large)
        copies = kt.saved / "mirror" / f"{session_id}.artifacts"
        arrived = [copies / "more" / "large.bin", copies / url.split("/artifacts/")[1]]
        await wait_until(lambda: all(one.exists() for one in arrived), timeout=30)
        kt.service.drop_remote("w1")
        assert (await kt.http.get(url)).content == PIXEL
        answer = await kt.http.get(
            f"/api/sessions/{session_id}/artifacts/more/large.bin"
        )
        assert answer.content == large


async def _never(self, name):
    raise ConnectionError("held up")


async def test_a_kept_picture_holds_nothing_up_and_comes_only_once(
    tmp_path, monkeypatch
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        app = FastAPI()
        app.dependency_overrides[get_service] = lambda: one.service
        app.include_router(pearls.router, prefix="/sessions")
        transport = httpx.ASGITransport(app=app)
        session = await lifecycle.start_creature(
            one.service, config=AgentConfig(name="alpha"), on_node="w1"
        )
        creature_id = session.creatures[0]["creature_id"]
        base = f"/sessions/{session.session_id}/creatures/{creature_id}/pearls"
        drawn = BytesIO()
        noise = os.urandom(1000 * 700 * 3)
        Image.frombytes("RGB", (1000, 700), noise).save(drawn, "PNG")
        store = one.engine._session_stores[session.session_id]
        async with httpx.AsyncClient(transport=transport, base_url="http://kt") as http:
            with monkeypatch.context() as held_up:
                held_up.setattr(ArtifactTee, "_send_file", _never)
                store.write_artifact("made/large.png", drawn.getvalue())
                made = {"kind": "image", "title": "x", "artifact": "made/large.png"}
                pearl = (await http.post(base, json=made)).json()
                [listed] = (await http.get(base)).json()["pearls"]
                [version] = listed["versions"]
                at = f"{base}/{pearl['pearl_id']}/versions/{version['version_id']}"
                one.wire.pace = (16384, 0.01)
                before = one.wire.carried
                large = asyncio.create_task(http.get(f"{at}/content"))
                await wait_until(lambda: one.wire.carried > before + 100_000)
                small = asyncio.create_task(http.get(base))
                await asyncio.wait({large, small}, return_when="FIRST_COMPLETED")
                assert small.done() and not large.done()
                answer = await large
                assert answer.content == drawn.getvalue()
                assert answer.headers["content-type"] == "image/png"
                assert "immutable" in answer.headers["cache-control"]
            one.wire.pace = (65536, 0.0)
            store.write_artifact("made/small.png", PIXEL)
            copies = one.service.mirror.folder / f"{session.session_id}.artifacts"
            arrived = [copies / "made" / "small.png", copies / version["artifact"]]
            await wait_until(lambda: all(p.exists() for p in arrived), timeout=30)
            before = one.wire.carried
            assert (await http.get(f"{at}/content")).content == drawn.getvalue()
            assert one.wire.carried < before + len(drawn.getvalue()) / 2


async def test_pictures_go_along_when_the_session_goes_on_elsewhere(
    tmp_path, monkeypatch
):
    on_disk = tmp_path / "from disk.png"
    on_disk.write_bytes(PIXEL + b"disk")
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        session_id = await session_with(kt, "w1", PIXEL, on_disk.as_uri())
        await move(kt, session_id, "w2")
        # Whatever lies at that path on the new machine is another file.
        on_disk.write_bytes(b"something else")
        creature = the_creature(kt, "w2")
        urls, sent = seen_by_model(creature)
        assert sent == [PIXEL, PIXEL + b"disk"]
        assert urls[1] == on_disk.as_uri()

        # A picture made there has an address the page finds, and goes along too.
        await look_at(creature, PIXEL + b"new")
        urls, _ = seen_by_model(creature)
        assert (await kt.http.get(urls[2])).content == PIXEL + b"new"
        on_disk.unlink()
        await move(kt, session_id, "w1")
        _, sent = seen_by_model(the_creature(kt, "w1"))
        assert sent == [PIXEL, PIXEL + b"disk", PIXEL + b"new"]


async def test_pictures_come_along_when_the_session_goes_on_on_this_computer(
    tmp_path, monkeypatch
):
    on_disk = tmp_path / "from disk.png"
    on_disk.write_bytes(PIXEL + b"disk")
    async with machines(tmp_path, monkeypatch, "w1") as kt:
        session_id = await session_with(kt, "w1", PIXEL, on_disk.as_uri())
        await lifecycle.stop_session(kt.service, session_id)
        answer = await kt.http.post(f"/api/sessions/{session_id}/resume")
        assert answer.status_code == 200, answer.text
        # Whatever lies at that path here is another file.
        on_disk.write_bytes(b"something else")
        creature = the_creature(kt, "_host")
        urls, sent = seen_by_model(creature)
        assert sent == [PIXEL, PIXEL + b"disk"]
        for url, content in zip(urls, sent, strict=True):
            where = url
            if url.startswith("file:"):
                where = "/api/files/raw?" + urlencode(
                    {"path": on_disk.as_posix(), "conversation": session_id}
                )
            assert (await kt.http.get(where)).content == content


async def test_a_picture_named_by_the_last_events_goes_along_too(tmp_path, monkeypatch):
    late = tmp_path / "late.png"
    late.write_bytes(PIXEL + b"late")
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        session_id = await session_with(kt, "w1", PIXEL)
        continue_in = SessionMirrorWriter.continue_in

        def last_events_first(self, saved_id, path):
            picture = {"type": "image_url", "image_url": {"url": late.as_uri()}}
            self.store_for(saved_id).append_event(
                "alpha", "user_message", {"content": [picture]}, turn_index=2
            )
            continue_in(self, saved_id, path)

        monkeypatch.setattr(SessionMirrorWriter, "continue_in", last_events_first)
        await move(kt, session_id, "w2")
        late.write_bytes(b"something else")
        _, sent = seen_by_model(the_creature(kt, "w2"))
        assert sent == [PIXEL, PIXEL + b"late"]


async def test_a_picture_still_on_its_way_to_the_host_goes_along_too(
    tmp_path, monkeypatch
):
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        with monkeypatch.context() as held_up:
            held_up.setattr(ArtifactTee, "_send_file", _never)
            session_id = await session_with(kt, "w1", PIXEL)
            await move(kt, session_id, "w2")
            assert seen_by_model(the_creature(kt, "w2"))[1] == [PIXEL]


async def test_a_picture_the_host_no_longer_takes_is_fetched(tmp_path, monkeypatch):
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        bring, mirror = ArtifactTee._bring, kt.service.mirror

        async def after_the_hand_over(self, named):
            await wait_until(lambda: mirror._handed_to, timeout=10)
            await bring(self, named)

        monkeypatch.setattr(ArtifactTee, "_bring", after_the_hand_over)
        session_id = await session_with(kt, "w1", PIXEL)
        fetch = resume_artifacts._bring_all

        async def once_refused(*args):
            await wait_until(lambda: not kt.attachers["w1"]._ending, timeout=10)
            await fetch(*args)

        monkeypatch.setattr(resume_artifacts, "_bring_all", once_refused)
        await move(kt, session_id, "w2")
        assert seen_by_model(the_creature(kt, "w2"))[1] == [PIXEL]


@pytest.mark.parametrize("node", ["w2", None])
async def test_the_last_records_are_waited_for(tmp_path, monkeypatch, node):
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        session_id = await session_with(kt, "w1")
        store = kt.engines["w1"]._session_stores[session_id]
        send = SessionEventTee._send

        async def slowly(self, *args):
            await asyncio.sleep(0.05)
            await send(self, *args)

        monkeypatch.setattr(SessionEventTee, "_send", slowly)
        for number in range(20):
            store.append_event("alpha", "text", {"content": f"last {number}"})
        await lifecycle.stop_session(kt.service, session_id)
        answer = await kt.http.post(
            f"/api/sessions/{session_id}/resume", json={"on_node": node} if node else {}
        )
        assert answer.status_code == 200, answer.text
        gone_on = kt.engines[node or "_host"]._session_stores[session_id]
        told = [e.get("content") for e in gone_on.get_events("alpha")]
        assert [one for one in told if str(one).startswith("last")] == [
            f"last {number}" for number in range(20)
        ]


async def test_a_picture_by_its_path_is_never_taken_from_this_disk(
    tmp_path, monkeypatch
):
    picture = tmp_path / "seen.png"
    picture.write_bytes(PIXEL)
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        session_id = await session_with(kt, "w1", picture.as_uri())
        asked = []
        part = NodeFiles.open

        async def note(self, path, *more):
            asked.append((self._node, path, self._private_closed))
            return await part(self, path, *more)

        monkeypatch.setattr(NodeFiles, "open", note)

        async def show(speaker="alpha"):
            return await kt.http.get(
                "/api/files/raw",
                params={
                    "path": picture.as_posix(),
                    "conversation": session_id,
                    "speaker": speaker,
                },
            )

        answer = await show()
        assert (answer.status_code, answer.content) == (200, PIXEL)
        assert asked == [("w1", picture.as_posix(), False)]

        # The file is on this disk as well, but it is not the one that was seen.
        kt.service.drop_remote("w1")
        for speaker in ("alpha", ""):
            answer = await show(speaker)
            assert (answer.status_code, answer.json()["code"]) == (503, "away")
            assert "w1" in answer.json()["detail"]
        kt.service.add_remote("w1")
        await kt.service.list_creatures()

        # Elsewhere the copy that came along is shown, whatever has that path there.
        await move(kt, session_id, "w2")
        picture.write_bytes(b"something else")
        kt.service.drop_remote("w1")
        kt.service.drop_remote("w2")
        asked.clear()
        assert (await show()).content == PIXEL
        assert asked == []


async def test_a_picture_that_is_gone_is_reported_as_before(tmp_path, monkeypatch):
    gone = tmp_path / "gone.png"
    gone.write_bytes(PIXEL)
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        session_id = await session_with(kt, "w1", gone.as_uri())
        await lifecycle.stop_session(kt.service, session_id)
        gone.unlink()
        answer = await kt.http.post(
            f"/api/sessions/{session_id}/resume", json={"on_node": "w2"}
        )
        assert answer.status_code == 409
        assert answer.json()["detail"]["code"] == "missing_resume_images"
        # Nothing of the attempt stays on the machine.
        staging = tmp_path / "config" / "resume"
        assert not staging.exists() or not list(staging.iterdir())


async def test_a_large_file_follows_after_the_start_and_is_not_sent_back(
    tmp_path, monkeypatch
):
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        session_id = await session_with(kt, "w1", PIXEL)
        store = kt.engines["w1"]._session_stores[session_id]
        video = os.urandom(9_000_000)
        store.write_artifact("generated_videos/clip.mp4", video)
        copy = kt.saved / "mirror" / f"{session_id}.artifacts/generated_videos/clip.mp4"
        await wait_until(copy.exists, timeout=30)
        sent_back = []
        bring = ArtifactTee._send_file

        async def note(self, name):
            sent_back.append(name)
            return await bring(self, name)

        monkeypatch.setattr(ArtifactTee, "_send_file", note)
        await move(kt, session_id, "w2")
        there = kt.engines["w2"]._session_stores[session_id].artifacts_dir
        clip = there / "generated_videos" / "clip.mp4"
        await wait_until(clip.exists, timeout=30)
        assert await asyncio.to_thread(clip.read_bytes) == video
        await lifecycle.stop_session(kt.service, session_id)
        await asyncio.sleep(0.5)
        assert sent_back == []


async def test_a_picture_in_a_message_reaches_a_creature_on_another_machine(
    tmp_path, monkeypatch
):
    seen, gone = tmp_path / "seen.png", tmp_path / "gone.png"
    seen.write_bytes(PIXEL + b"seen")
    async with machines(tmp_path, monkeypatch, "w1", "w2") as kt:
        session_id = await session_with(kt, "w1", PIXEL)
        [kept], _ = seen_by_model(the_creature(kt, "w1"))
        bob = await kt.service.add_creature(AgentConfig(name="bob"), on_node="w2")
        alpha = the_creature(kt, "w1").creature_id
        await kt.service.connect(alpha, bob.creature_id, channel="news")
        content = [
            {"type": "text", "text": "look at these"},
            *(
                {"type": "image_url", "image_url": {"url": url}}
                for url in (kept, seen.as_uri(), gone.as_uri())
            ),
        ]
        await kt.service.send_channel_message(session_id, "news", content)
        reader = the_creature(kt, "w2")
        await wait_until(lambda: len(seen_by_model(reader)[1]) == 2, timeout=10)
        _, sent = seen_by_model(reader)
        assert sent == [PIXEL, PIXEL + b"seen"]
        # What the sender's machine keeps still names the files.
        store = kt.engines["w1"]._session_stores[session_id]
        [saved] = store.get_channel_messages("news")
        assert saved["content"] == content


async def test_a_large_picture_in_a_message_is_made_smaller(tmp_path):
    picture = tmp_path / "large.bmp"
    Image.effect_noise((1800, 1500), 90).convert("RGB").save(picture)
    size = picture.stat().st_size
    part = {"type": "image_url", "image_url": {"url": picture.as_uri()}}
    png = tmp_path / "large.png"
    Image.open(picture).save(png)
    [small] = with_pictures([{**part, "image_url": {"url": png.as_uri()}}], None)
    head, _, data = small["image_url"]["url"].partition(",")
    assert head == "data:image/jpeg;base64"
    assert len(base64.b64decode(data)) <= 2 * 1024 * 1024 < size
    # A file nothing can be done about is only named.
    huge = tmp_path / "huge.png"
    huge.write_bytes(os.urandom(9 * 1024 * 1024))
    [note] = with_pictures([{**part, "image_url": {"url": huge.as_uri()}}], None)
    assert note["type"] == "text" and "huge.png" in note["text"]
