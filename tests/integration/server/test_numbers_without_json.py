"""A conversation in whose record a number stands that JSON has no form for."""

import json
import math
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

MEASURED = {"loss": math.nan, "best": [math.inf, -math.inf, 0.5]}
SHOWN = {"loss": None, "best": [None, None, 0.5]}


@pytest.fixture
def client():
    set_service(None)
    with TestClient(create_app()) as client:
        yield client
    set_service(None)


def _refuse(constant):
    raise AssertionError(f"a browser reads no {constant}")


def _read(client, url, **params):
    answer = client.get(url, params=params)
    assert answer.status_code == 200, (url, answer.text)
    return json.loads(answer.text, parse_constant=_refuse)


async def test_a_page_reads_a_record_with_nan_and_infinity(client, tmp_path):
    folder = tmp_path / "ann"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: ann\nsystem_prompt: Answer.\ninput: {type: none}\noutput: {type: none}\n",
        "utf-8",
    )
    path = tmp_path / "measured.kohakutr"
    async with Terrarium() as engine:
        ann = await engine.add_creature(
            str(folder), llm=ScriptedLLM(["done"]), session=str(path)
        )
        await ann.run("measure it")
    with closing(SessionStore(str(path))) as store:
        [agent] = store.load_meta()["agents"]
        call = {"name": "measure", "call_id": "c1", "metadata": MEASURED}
        store.append_event(agent, "tool_result", {**call, "output": "0.5"})
        assert math.isnan(store.get_events(agent)[-1]["metadata"]["loss"])

    sent = client.post(
        "/api/sessions/import", params={"name": path.name}, content=path.read_bytes()
    )
    name = sent.json()["name"]
    saved = f"/api/sessions/{name}"
    page = _read(client, f"{saved}/history/{agent}", limit=50)
    [row] = [event for event in page["events"] if event["type"] == "tool_result"]
    assert row["metadata"] == SHOWN

    resumed = client.post(f"{saved}/resume", json={"pwd": str(folder)}).json()
    session = resumed["session"]["session_id"]
    live = f"/api/sessions/{session}/creatures/{agent}"
    page = _read(client, f"{live}/history", limit=50)
    [again] = [event for event in page["events"] if event["type"] == "tool_result"]
    assert again["metadata"] == SHOWN
    whole = _read(client, f"{live}/events/{row['event_id']}")
    assert whole["event"]["metadata"] == SHOWN
