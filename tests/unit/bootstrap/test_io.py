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
    "entry,package,with_loader",
    [
        (dict(type="custom", class_name="X"), None, True),
        (dict(type="custom", module="m.py", class_name="X"), None, False),
        (dict(type="custom", module="missing.py", class_name="X"), None, True),
        (dict(type="nobody_knows_it"), None, True),
        (dict(type="of_a_package"), ("m.module", "X"), False),
        (dict(type="of_a_package"), ("missing/mod.py", "X"), True),
    ],
)
def test_one_that_cannot_be_loaded_gives_the_usual_one(
    tmp_path, monkeypatch, kind, usual, entry, package, with_loader
):
    monkeypatch.setattr(io_mod, "resolve_package_io", lambda name: package)
    loader = ModuleLoader(agent_path=tmp_path) if with_loader else None
    assert type(_made(kind, loader, **entry)) is usual


@pytest.mark.parametrize("kind,name", [("input", "MyInput"), ("output", "MyOutput")])
@pytest.mark.parametrize("packaged", [True, False])
def test_a_class_of_a_creature_or_a_package_is_loaded(
    tmp_path, monkeypatch, kind, name, packaged
):
    (tmp_path / "my_io_module.py").write_text(MODULES)
    monkeypatch.syspath_prepend(str(tmp_path))
    monkeypatch.setattr(io_mod, "resolve_package_io", lambda _: ("my_io_module", name))
    entry = (
        dict(type="of_a_package")
        if packaged
        else dict(type="custom", module="my_io_module.py", class_name=name)
    )
    made = _made(kind, ModuleLoader(agent_path=tmp_path), **entry)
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
    config = AgentConfig(
        name="a",
        output=OutputConfig(
            type="stdout", named_outputs={"discord": OutputConfigItem(type="stdout")}
        ),
    )
    default, named = create_output(config, None, loader=None)
    assert isinstance(named["discord"], StdoutOutput)
    assert named["discord"] is not default


class TestCreateInputOverride:

    def test_explicit_override_returned(self):
        override = CLIInput(prompt="x")
        cfg = AgentConfig(name="a", input=InputConfig(type="cli"))
        out = create_input(cfg, override, loader=None)
        assert out is override


class TestCreateOutputOverride:

    def test_override_used(self):
        out_override = StdoutOutput()
        cfg = AgentConfig(name="a", output=OutputConfig(type="stdout"))
        default_out, named = create_output(cfg, out_override, loader=None)
        assert default_out is out_override


class TestCreateInputTuiSessionKey:

    def test_tui_input_gets_session_key_from_config(self, monkeypatch):
        # TUI input must receive the agent's session key in its options.
        captured = {}

        def fake_builtin(input_type, options):
            captured.update(options)
            return CLIInput(prompt="x")

        monkeypatch.setattr(io_mod, "create_builtin_input", fake_builtin)
        monkeypatch.setattr(io_mod, "is_builtin_input", lambda t: t == "tui")
        cfg = AgentConfig(
            name="agentX",
            input=InputConfig(type="tui"),
            session_key="sess-9",
        )
        create_input(cfg, None, loader=None)
        assert captured["session_key"] == "sess-9"


class TestCreateOutputTuiSessionKey:

    def test_tui_output_gets_session_key(self, monkeypatch):
        captured = {}

        def fake_builtin(output_type, options):
            captured.update(options)
            return StdoutOutput()

        monkeypatch.setattr(io_mod, "create_builtin_output", fake_builtin)
        monkeypatch.setattr(io_mod, "is_builtin_output", lambda t: t == "tui")
        cfg = AgentConfig(
            name="a", output=OutputConfig(type="tui"), session_key="s-out"
        )
        create_output(cfg, None, loader=None)
        assert captured["session_key"] == "s-out"
