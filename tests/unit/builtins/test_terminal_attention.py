from io import StringIO

import pytest

from kohakuterrarium.builtins.terminal_attention import set_attention


@pytest.mark.parametrize(
    "terminal, written",
    [(True, "\x1b]2;KT]2;badnext - input required\x1b\\"), (False, "")],
)
def test_the_title_holds_no_control_of_the_terminal(monkeypatch, terminal, written):
    monkeypatch.delenv("TERM", raising=False)
    stream = StringIO()
    stream.isatty = lambda: terminal
    name = "KT\x1b]2;bad\a\nnext"
    assert set_attention("input required", base_title=name, stream=stream) is terminal
    assert stream.getvalue() == written
