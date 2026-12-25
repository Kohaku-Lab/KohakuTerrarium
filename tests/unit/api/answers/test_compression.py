"""JSON answers are gzipped for clients that accept it; everything else passes."""

import gzip
import json

import pytest
from fastapi import FastAPI, Request, Response
from fastapi.responses import StreamingResponse
from fastapi.testclient import TestClient

from kohakuterrarium.api.answers import compression
from kohakuterrarium.api.answers.compression import JsonCompressionMiddleware
from kohakuterrarium.api.unchanged import answer_if_new

ROWS = [{"id": i, "title": "the same words again"} for i in range(200)]


@pytest.fixture
def client():
    app = FastAPI()
    app.add_middleware(JsonCompressionMiddleware)

    @app.get("/rows")
    @app.get("/api/auth/me")
    async def rows():
        return ROWS

    @app.get("/many")
    async def many():
        return ROWS * 20

    @app.get("/few")
    async def few():
        return ROWS[:2]

    @app.get("/refused")
    async def refused():
        return Response(json.dumps(ROWS), 409, media_type="application/json")

    @app.get("/stream")
    async def stream():
        async def parts():
            for row in ROWS:
                yield json.dumps(row) + "\n"

        return StreamingResponse(parts(), media_type="application/json")

    @app.get("/text")
    async def text():
        return Response("words " * 1000, media_type="text/event-stream")

    @app.get("/tagged")
    async def tagged():
        return Response(
            json.dumps(ROWS), media_type="application/json", headers={"ETag": '"1"'}
        )

    @app.get("/again")
    async def again(request: Request, count: int):
        return answer_if_new(ROWS[:count], request.headers)

    @app.get("/empty")
    async def empty():
        return Response(status_code=204, media_type="application/json")

    return TestClient(app)


def _raw(client, url, accept="gzip, deflate, br", method="GET"):
    with client.stream(method, url, headers={"Accept-Encoding": accept}) as resp:
        return resp, b"".join(resp.iter_raw())


def test_an_answer_that_is_asked_for_again_is_sent_only_when_it_is_another(client):
    first = client.get("/again?count=100")
    assert first.json() == ROWS[:100]
    assert first.headers["content-encoding"] == "gzip"
    known = {"If-None-Match": first.headers["etag"]}
    same = client.get("/again?count=100", headers=known)
    assert (same.status_code, same.content) == (304, b"")
    longer = client.get("/again?count=101", headers=known)
    assert (longer.status_code, longer.json()) == (200, ROWS[:101])


@pytest.mark.parametrize("url", ["/rows", "/many", "/refused"])
def test_a_json_answer_is_gzipped(client, url):
    plain, expected = _raw(client, url, accept="identity")
    resp, body = _raw(client, url)
    assert resp.status_code == plain.status_code
    assert resp.headers["content-encoding"] == "gzip"
    assert resp.headers["content-type"] == "application/json"
    assert int(resp.headers["content-length"]) == len(body) < len(expected) / 5
    assert gzip.decompress(body) == expected
    for answer in (plain, resp):
        assert answer.headers["vary"].lower() == "accept-encoding"


@pytest.mark.parametrize("accept", ["identity", "br", "gzip;q=0", ""])
def test_a_client_that_does_not_accept_gzip_gets_plain_json(client, accept):
    resp, body = _raw(client, "/rows", accept=accept)
    assert "content-encoding" not in resp.headers
    assert json.loads(body) == ROWS
    assert int(resp.headers["content-length"]) == len(body)


@pytest.mark.parametrize(
    "url", ["/few", "/stream", "/text", "/tagged", "/empty", "/api/auth/me"]
)
def test_what_must_not_change_passes_through(client, url):
    plain, expected = _raw(client, url, accept="identity")
    resp, body = _raw(client, url)
    assert "content-encoding" not in resp.headers
    assert (resp.headers, body) == (plain.headers, expected)


def test_a_large_body_is_compressed_off_the_event_loop(client, monkeypatch):
    sizes = []

    async def run(fn, body):
        sizes.append(len(body))
        return fn(body)

    monkeypatch.setattr(compression, "run_in_io_executor", run)
    _raw(client, "/rows")
    assert sizes == []
    _raw(client, "/many")
    assert len(sizes) == 1 and sizes[0] > compression.OFF_LOOP_BYTES
