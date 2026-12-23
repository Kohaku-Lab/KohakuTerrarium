"""Unit tests for :mod:`kohakuterrarium.studio.editors.codegen.init`."""

import subprocess
import sys

import pytest

from kohakuterrarium.studio.editors.codegen.init import get_codegen

_SERVER_LOADS = (
    "import sys, kohakuterrarium.api.app; "
    "print(sorted({'libcst', 'truststore'} & set(sys.modules)))"
)


def test_each_kind_has_a_generator_that_writes_source():
    for kind in ("tools", "subagents", "plugins", "triggers", "inputs", "outputs"):
        assert callable(get_codegen(kind).render_new)
    with pytest.raises(ValueError):
        get_codegen("creatures")


@pytest.mark.skipif(sys.platform == "darwin", reason="MCP needs truststore there")
def test_a_server_starts_without_the_source_parser():
    run = [sys.executable, "-c", _SERVER_LOADS]
    done = subprocess.run(run, capture_output=True, text=True, timeout=120)
    assert done.stdout.strip().splitlines()[-1:] == ["[]"], done.stderr
