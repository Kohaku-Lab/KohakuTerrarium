"""Unit tests for :mod:`kohakuterrarium.bootstrap.io`."""

import pytest

from kohakuterrarium.bootstrap import io as io_mod
from kohakuterrarium.bootstrap.io import create_input, create_output
from kohakuterrarium.builtins.inputs.cli import CLIInput
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.core.config.types import (
    AgentConfig,
    InputConfig,
    OutputConfig,
    OutputConfigItem,
)
from kohakuterrarium.core.loader import ModuleLoader

MODULES = """
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.output.base import BaseOutputModule


class MyInput(BaseInputModule):
    def __init__(self, **kw):
        super().__init__()

    async def get_input(self):
        return None


class MyOutput(BaseOutputModule):
    def __init__(self, **kw):
        super().__init__()

    async def write(self, content, **kw):
        return None
"""


def _made(kind: str, loader=None, **entry):
    """The input or output a creature gets from ``entry``."""
    if kind == "input":
        config = AgentConfig(name="a", input=InputConfig(**entry))
        return create_input(config, None, loader)
    config = AgentConfig(name="a", output=OutputConfig(**entry))
    return create_output(config, None, loader)[0]


@pytest.mark.parametrize("kind,usual", [("input", CLIInput), ("output", StdoutOutput)])
@pytest.mark.parametrize(
    "entry,package",
    [
        (dict(type="custom", module="missing.py", class_name="X"), None),
        (dict(type="of_a_package"), ("missing/mod.py", "X")),
    ],
)
def test_one_that_cannot_be_loaded_gives_the_usual_one(
    tmp_path, monkeypatch, kind, usual, entry, package
):
    monkeypatch.setattr(io_mod, "resolve_package_io", lambda name: package)
    made = _made(kind, ModuleLoader(agent_path=tmp_path), **entry)
    assert type(made) is usual


@pytest.mark.parametrize("kind,name", [("input", "MyInput"), ("output", "MyOutput")])
def test_the_name_that_a_package_gives_is_enough(tmp_path, monkeypatch, kind, name):
    (tmp_path / "my_io_module.py").write_text(MODULES)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(io_mod, "resolve_package_io", lambda _: ("my_io_module", name))
    made = _made(kind, ModuleLoader(agent_path=tmp_path), type="of_a_package")
    assert type(made).__name__ == name


@pytest.mark.parametrize(
    "kind,usual,broken",
    [
        ("input", CLIInput, "create_builtin_input"),
        ("output", StdoutOutput, "create_builtin_output"),
    ],
)
def test_a_builtin_one_that_fails_gives_the_usual_one(monkeypatch, kind, usual, broken):
    def fail(*_):
        raise RuntimeError("broken")

    monkeypatch.setattr(io_mod, broken, fail)
    assert type(_made(kind, type="tui")) is usual


def test_named_outputs_are_made_beside_the_default_one():
    """Fault: what is written to a chat app comes out on the screen."""
    config = AgentConfig(
        name="a",
        output=OutputConfig(
            type="stdout", named_outputs={"discord": OutputConfigItem(type="stdout")}
        ),
    )
    default, named = create_output(config, None, loader=None)
    assert isinstance(named["discord"], StdoutOutput)
    assert named["discord"] is not default
