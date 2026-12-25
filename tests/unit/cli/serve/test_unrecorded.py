"""The address of a server that a full disk kept from being recorded."""

import os

import pytest
from fastapi import FastAPI

from kohakuterrarium.api.routes import health
from kohakuterrarium.cli.serve.unrecorded import address_without_record
from kohakuterrarium.serving.web import (
    find_free_port,
    start_uvicorn_with_port_fallback,
)
from tests.helpers.network.ports import free_port


@pytest.fixture
def serve():
    running = []

    def start(app: FastAPI, port: int) -> int:
        server, taken = start_uvicorn_with_port_fallback(app, requested_port=port)
        running.append(server)
        return taken

    yield start
    for server in running:
        server.should_exit = True
    for server in running:
        server._kt_thread.join(30)


@pytest.mark.xdist_group("ports")
def test_the_server_is_found_behind_the_port_that_another_one_has(serve):
    other = FastAPI()
    other.get("/healthz")(lambda: {"status": "ok"})
    asked = serve(other, free_port())
    own = FastAPI()
    own.include_router(health.router)
    taken = serve(own, find_free_port(asked + 1))

    found = address_without_record(os.getpid(), "0.0.0.0", asked)
    assert found == f"http://127.0.0.1:{taken}"
