"""The creatures of another machine are its answer, and never those of this one."""

from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.api.routes.catalog.creatures import scan


@pytest.mark.parametrize(
    "node, answer, status",
    [
        ("gone", {"creatures": []}, 404),
        ("worker", TimeoutError("worker timed out"), 502),
        ("worker", {"error": {"kind": "unknown_type", "message": "too old"}}, 502),
        ("worker", {"error": "invalid response"}, 502),
        ("worker", {"creatures": None}, 502),
        ("worker", None, 502),
    ],
)
def test_a_machine_that_does_not_tell_is_named(node, answer, status):
    async def request(**_):
        if isinstance(answer, Exception):
            raise answer
        return answer

    app = FastAPI()
    app.include_router(scan.router, prefix="/creatures")
    app.dependency_overrides[get_service] = lambda: SimpleNamespace(
        host=SimpleNamespace(request=request),
        connected_nodes=lambda: ("_host", "worker"),
    )
    told = TestClient(app).get("/creatures", params={"on_node": node})
    assert told.status_code == status and node in told.json()["detail"]
