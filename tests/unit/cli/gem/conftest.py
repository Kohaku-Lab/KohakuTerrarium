"""A server in memory for ``kt gems``."""

import argparse
import json

import httpx
import pytest

from kohakuterrarium.cli.gem import gem as gem_module
from kohakuterrarium.cli.parser.gem import add_gem_subparser


@pytest.fixture
def server(monkeypatch):
    """Answers by path; ``asked`` has method, path and body of every request."""
    asked, answers = [], {}

    def handle(request):
        body = json.loads(request.content) if request.content else None
        asked.append((request.method, request.url.raw_path.decode(), body))
        answer = answers.get(request.url.path, (404, {"detail": "no Gems"}))
        status, value = answer() if callable(answer) else answer
        return httpx.Response(status, json=value)

    real = httpx.Client
    monkeypatch.setattr(gem_module, "ensure_server", lambda: {"url": "http://kt"})
    monkeypatch.setattr(
        gem_module.httpx,
        "Client",
        lambda **more: real(**more, transport=httpx.MockTransport(handle)),
    )
    return asked, answers


def run(*words):
    parser = argparse.ArgumentParser()
    add_gem_subparser(parser.add_subparsers())
    return gem_module.gem_cli(parser.parse_args(["gems", *words]))
