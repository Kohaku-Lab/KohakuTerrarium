"""Unit tests for :mod:`kohakuterrarium.api.answers.json_response`."""

import asyncio
import dataclasses
import datetime
import enum

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.answers import json_response as module
from kohakuterrarium.api.answers.json_response import json_response
from tests.helpers.loop_witness import LoopWitness


class _Name(str, enum.Enum):
    A = "a"


@dataclasses.dataclass
class _Point:
    x: int = 1


PAYLOADS = [
    None,
    [],
    {},
    {"events": [{"content": "é\u2028", "n": 1.5e-07, "deep": [[{"a": [1, None]}]]}]},
    {"tuple": (1, [2, (3,)]), "set": {4}},
    {1: "int", None: "none", True: "bool", 2.5: "float"},
    {"kept": 1, "_sa_dropped": 2, "in": [{"_sa_dropped": 3, "x": "_sa_text"}]},
    {"kind": _Name.A, _Name.A: 1},
    [_Point(), datetime.datetime(2026, 1, 2)],
]


@pytest.fixture
def client():
    app = FastAPI()

    @app.get("/plain/{index}")
    async def plain(index: int):
        return PAYLOADS[index]

    @app.get("/helper/{index}")
    async def helper(index: int):
        return await json_response(PAYLOADS[index])

    return TestClient(app)


class TestJsonResponse:
    @pytest.mark.parametrize("index", range(len(PAYLOADS)))
    def test_response_is_the_one_fastapi_gives(self, client, index):
        plain, helper = client.get(f"/plain/{index}"), client.get(f"/helper/{index}")
        assert helper.content == plain.content
        assert helper.status_code == plain.status_code == 200
        assert helper.headers == plain.headers

    async def test_values_json_cannot_hold_raise(self):
        with pytest.raises(ValueError):
            await json_response({"n": float("nan")})

    async def test_a_body_is_encoded_off_the_loop_in_pieces(self, monkeypatch):
        witness = LoopWitness(asyncio.get_running_loop())
        sizes = []
        encode = module._encode

        def observed(value):
            if isinstance(value, dict):
                witness.observe()
                sizes.append(len(value))
            return encode(value)

        monkeypatch.setattr(module, "_encode", observed)
        events = [{"id": i, "content": "x"} for i in range(5)]
        response = await json_response({"events": events})
        assert response.body == (
            b'{"events":['
            + b",".join(b'{"id":%d,"content":"x"}' % i for i in range(5))
            + b"]}"
        )
        assert sizes == [2] * 5
        assert witness.never_blocked
