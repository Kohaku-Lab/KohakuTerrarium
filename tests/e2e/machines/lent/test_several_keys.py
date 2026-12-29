"""E2E journey: a creature on another machine works with the several keys of its host.

The worker is a process with a home of its own and no key. One key is spent: the creature
goes on with the next one, the host knows it too, and the key it is told to use there is
used. The service is one of the test that knows each key.
"""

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
from tests.helpers.waiting import not_in_use, wait_until

pytestmark = [pytest.mark.timeout(120), pytest.mark.real_llm_provider]

ONE, TWO = KEYS = ("sk-first-0000000001", "sk-second-000000002")
SPENT = Answer(status=429, error={"message": "No.", "code": "insufficient_quota"})
CREATURE = """\
name: clerk
system_prompt: "You help."
llm: house/talker
input: {type: none}
output: {type: stdout}
"""


async def test_a_worker_goes_on_with_the_next_key_of_the_host(
    monkeypatch, tmp_path: Path
):
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path / "host-sessions"))
    folder = tmp_path / "clerk"
    folder.mkdir()
    (folder / "config.yaml").write_text(CREATURE, encoding="utf-8")
    with fake_model_server() as service:
        async with RealLabHost(tmp_path) as host:

            async def ask(method: str, path: str, **body) -> dict:
                answer = await host.http.request(method, f"/api/{path}", json=body)
                assert answer.status_code == 200, answer.text
                return answer.json()

            backend = {"name": "house", "backend_type": "openai"}
            await ask("POST", "settings/backends", **backend, base_url=service.base_url)
            await ask("POST", "settings/keys", provider="house", key=ONE)
            named = {"provider": "house", "key": TWO, "name": "Second"}
            second = (await ask("POST", "settings/keys", **named))["id"]
            talks = {"name": "talker", "model": "talker-1", "provider": "house"}
            await ask("POST", "settings/profiles", **talks)

            async def states() -> list[str | None]:
                rows = (await ask("GET", "settings/keys"))["providers"]
                [row] = [one for one in rows if one["provider"] == "house"]
                return [one["state"] and one["state"]["kind"] for one in row["keys"]]

            async with RealLabSubprocessWorker(
                "w1", host.lab_ws_url, tmp_path / "w1", use_test_llm_seam=False
            ) as worker:
                await worker.wait_for_join(host, timeout=OP_TIMEOUT * 4)
                start = {"config_path": str(folder), "on_node": worker.node_id}
                session = await ask("POST", "sessions/active/creature", **start)
                creature = session["creatures"][0]["creature_id"]
                where = f"sessions/{session['session_id']}/creatures/{creature}"

                async def say(text: str) -> list[str]:
                    """The keys that were asked for the answer."""
                    before = len(service.keys_asked)
                    async with host.api_ws(f"/ws/{where}/chat") as ws:
                        await ws.send(json.dumps({"type": "input", "content": text}))
                        while json.loads(await ws.recv())["type"] != "processing_end":
                            pass
                    return service.keys_asked[before:]

                limit = OP_TIMEOUT * 4
                assert await asyncio.wait_for(say("Hello"), limit) == [ONE]
                service.refuses[ONE] = SPENT
                assert await asyncio.wait_for(say("Go on"), limit) == [ONE, TWO]

                async def host_knows() -> bool:
                    return await states() == ["spent", None]

                async with asyncio.timeout(limit):
                    while not await host_knows():
                        await asyncio.sleep(0.05)
                now = await ask("GET", f"{where}/keys")
                assert [one["used"] for one in now["keys"]] == [False, True]

                # The first one is paid for again, and the user keeps this conversation
                # with the second all the same.
                del service.refuses[ONE]
                now = await ask("PUT", f"{where}/keys", key_id=second)
                assert (now["wanted"], now["whose"]) == (second, "here")
                assert await asyncio.wait_for(say("And now"), limit) == [TWO]
            left = [path for path in (tmp_path / "w1").rglob("*") if path.is_file()]
            said = {path: await _content(path) for path in left}
            for key in KEYS:
                assert [path for path in left if key.encode() in said[path]] == []


async def _content(path: Path) -> bytes:
    return (await wait_until(not_in_use(lambda: [path.read_bytes()])))[0]
