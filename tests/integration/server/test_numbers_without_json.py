"""A tool whose result holds a number that JSON has no form for."""

import json

import pytest
from fastapi.testclient import TestClient

from kohakuterrarium.api.app import create_app
from kohakuterrarium.api.deps import set_service
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam

# With a key that is no text the row is stored as a pickle, which keeps NaN.
SHOWN = {"best": [None, None, 0.5], "epochs": {"1": None}}
MEASURE = """
import math

from kohakuterrarium.modules.tool.base import BaseTool, ToolResult


class Measure(BaseTool):
    tool_name = "measure"
    description = "Measure."

    async def _execute(self, args, **kwargs):
        measured = {"best": [math.inf, -math.inf, 0.5], "epochs": {1: math.nan}}
        return ToolResult(output="no", metadata={"session_metadata": measured})
"""
CONFIG = """
name: ann
system_prompt: Answer.
input: {type: none}
output: {type: none}
tools:
  - {name: measure, type: custom, module: ./measure.py, class: Measure}
"""


@pytest.fixture
def client():
    set_service(None)
    with TestClient(create_app()) as client:
        yield client
    set_service(None)


def _refuse(constant):
    raise AssertionError(f"a browser reads no {constant}")


def _as_a_browser(text):
    return json.loads(text, parse_constant=_refuse)


def _read(client, url, **params):
    answer = client.get(url, params=params)
    assert answer.status_code == 200, (url, answer.text)
    return _as_a_browser(answer.text)


def _frames_of_a_turn(client, place, groups):
    """Every frame the page gets while the creature answers."""
    frames = []
    with client.websocket_connect(f"/ws/{place}/chat?groups={groups}") as ws:
        ws.send_json({"type": "input", "content": "measure it"})
        while not any(frame["type"] == "processing_end" for frame in frames):
            message = _as_a_browser(ws.receive_text())
            frames += message.get("frames", [message])
    return frames


def _measured(events):
    [row] = [event for event in events if event["type"] == "tool_result"]
    return row


def test_a_page_reads_what_a_tool_measured(client, tmp_path, monkeypatch):
    folder = tmp_path / "ann"
    folder.mkdir()
    (folder / "config.yaml").write_text(CONFIG, "utf-8")
    (folder / "measure.py").write_text(MEASURE, "utf-8")
    script = [ScriptEntry(calls=[("measure", {})]), "It is no number."]
    install_llm_seam(monkeypatch, lambda: ScriptedLLM(script))

    for groups in (False, True):
        started = client.post(
            "/api/sessions/active/creature",
            json={"config_path": str(folder), "pwd": str(folder)},
        )
        assert started.status_code == 200, started.text
        session = started.json()["session_id"]
        [ann] = client.get(f"/api/sessions/active/{session}/creatures").json()
        place = f"sessions/{session}/creatures/{ann['creature_id']}"

        frames = _frames_of_a_turn(client, place, groups)
        [done] = [f for f in frames if f["type"] == "tool_done"]
        assert done["tool_metadata"] == SHOWN

        row = _measured(_read(client, f"/api/{place}/history", limit=50)["events"])
        assert row["tool_metadata"] == SHOWN
        whole = _read(client, f"/api/{place}/events/{row['event_id']}")
        assert whole["event"]["tool_metadata"] == SHOWN
