"""The terminal screen among the built-in inputs and outputs: loaded late, replaceable."""

import subprocess
import sys
import threading

import kohakuterrarium.builtins.inputs as inputs
import kohakuterrarium.builtins.outputs as outputs
from kohakuterrarium.terminal.textual.input import TUIInput
from kohakuterrarium.terminal.textual.output import TUIOutput


def test_the_catalogs_do_not_load_textual():
    code = (
        "import sys, kohakuterrarium.builtins.inputs, kohakuterrarium.builtins.outputs\n"
        "assert not any(name.startswith('textual') for name in sys.modules)"
    )
    subprocess.run([sys.executable, "-c", code], check=True)


def test_one_that_replaces_it_during_its_load_stays(monkeypatch):
    entered, release = threading.Event(), threading.Event()
    load = inputs.importlib.import_module

    class Other:
        pass

    def import_module(name):
        entered.set()
        release.wait(10)
        return load(name)

    monkeypatch.setitem(inputs._BUILTIN_INPUTS, "tui", None)
    monkeypatch.delitem(inputs._BUILTIN_INPUTS, "tui")
    monkeypatch.setattr(inputs.importlib, "import_module", import_module)
    worker = threading.Thread(target=lambda: inputs.get_builtin_input("tui"))
    worker.start()
    entered.wait(10)
    inputs.register_builtin_input("tui", Other)
    release.set()
    worker.join(20)
    assert inputs.get_builtin_input("tui") is Other
    assert inputs.TUIInput is TUIInput


def test_it_is_listed_and_can_be_made():
    assert "tui" in inputs.list_builtin_inputs()
    assert "tui" in outputs.list_builtin_outputs()
    assert isinstance(inputs.create_builtin_input("tui"), TUIInput)
    assert isinstance(outputs.create_builtin_output("tui"), TUIOutput)
