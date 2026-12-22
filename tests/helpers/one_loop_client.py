"""A test client for tables of many requests to one app."""

from collections.abc import Iterator
from contextlib import contextmanager, nullcontext

from fastapi import FastAPI
from fastapi.testclient import TestClient


@contextmanager
def one_loop_client(app: FastAPI, **options) -> Iterator[TestClient]:
    """Answer every request on one event loop, without the app's startup.

    A ``TestClient`` that is not entered makes a loop and a thread per request.
    """
    app.router.lifespan_context = lambda _app: nullcontext()
    with TestClient(app, **options) as client:
        yield client
