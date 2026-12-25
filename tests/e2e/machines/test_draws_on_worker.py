"""A creature on another machine draws with the model and the key of its host."""

import asyncio
import json
from pathlib import Path

import pytest

from tests.e2e.machines._lab_harness import (
    OP_TIMEOUT,
    RealLabHost,
    RealLabSubprocessWorker,
)
from tests.helpers.models.fake_model_server import Answer, fake_model_server
from tests.helpers.models.picture_server import PictureServer
from tests.helpers.network.local_server import serving

pytestmark = [pytest.mark.timeout(120), pytest.mark.real_llm_provider]

CREATURE = """\
name: painter
system_prompt: "You draw what is asked."
llm: house/talker
input: {type: none}
output: {type: stdout}
tools: [image_gen]
"""


async def test_a_worker_without_keys_draws_with_what_the_host_chose(
    monkeypatch, tmp_path: Path
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "host-sessions"))
    folder = tmp_path / "painter"
    folder.mkdir()
    (folder / "config.yaml").write_text(CREATURE, encoding="utf-8")
    services = PictureServer()
    with fake_model_server() as talker, serving(services.app) as drawing:
        async with RealLabHost(tmp_path) as host:

            async def ask(method: str, path: str, **body) -> dict:
                answer = await host.http.request(method, f"/api/{path}", json=body)
                assert answer.status_code == 200, answer.text
                return answer.json()

            places = {"house": f"http://127.0.0.1:{talker.port}/v1", "studio": drawing}
            for name, url in places.items():
                backend = {"name": name, "backend_type": "openai", "base_url": url}
                await ask("POST", "settings/backends", **backend)
                key = {"provider": name, "key": f"key-of-{name}"}
                await ask("POST", "settings/keys", **key)
            talks = {"name": "talker", "model": "talker-1", "provider": "house"}
            await ask("POST", "settings/profiles", **talks)
            for model in ("first", "second"):
                row = {"provider": "studio", "model": model, "format": "gemini"}
                await ask("POST", "settings/pictures/models", **row)
            await ask("PUT", "settings/pictures", model="studio/first")

            async with RealLabSubprocessWorker(
                "w1", host.lab_ws_url, tmp_path / "w1", use_test_llm_seam=False
            ) as worker:
                await worker.wait_for_join(host, timeout=OP_TIMEOUT * 4)
                start = {"config_path": str(folder), "on_node": worker.node_id}
                session = await ask("POST", "sessions/active/creature", **start)
                sid = session["session_id"]
                where = (
                    f"sessions/{sid}/creatures/{session['creatures'][0]['creature_id']}"
                )

                async def draw() -> tuple[str, str]:
                    before = len(services.asked)
                    call = ("image_gen", {"prompt": "a fox"})
                    talker.script.extend([Answer(call=call), Answer("Here it is.")])
                    async with host.api_ws(f"/ws/{where}/chat") as ws:
                        await ws.send(json.dumps({"type": "input", "content": "Draw"}))
                        while True:
                            frame = json.loads(await ws.recv())

                            if frame.get("type") == "processing_end" and not frame.get(
                                "awaiting_background"
                            ):
                                break
                    [asked] = services.asked[before:]
                    return asked.path, asked.key

                limit = OP_TIMEOUT * 4
                now = await ask("GET", f"{where}/pictures")
                assert (now["model"], now["whose"]) == ("studio/first", "settings")
                drawn = await asyncio.wait_for(draw(), limit)
                assert drawn == ("first", "key-of-studio")

                chosen = {"model": "studio/second"}
                now = await ask("PUT", f"{where}/pictures", **chosen)
                assert (now["model"], now["whose"]) == ("studio/second", "here")
                drawn = await asyncio.wait_for(draw(), limit)
                assert drawn == ("second", "key-of-studio")

                # A new default holds there without a restart.
                await ask("PUT", f"{where}/pictures", model=None)
                await ask("PUT", "settings/pictures", model="studio/second")
                assert (await ask("GET", f"{where}/pictures"))["whose"] == "settings"
                assert (await asyncio.wait_for(draw(), limit))[0] == "second"
