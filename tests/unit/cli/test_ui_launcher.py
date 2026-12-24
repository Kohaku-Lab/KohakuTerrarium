"""``kt-ui`` with nothing to start: it says so, and offers the starter package."""

from kohakuterrarium.cli.entry import ui
from kohakuterrarium.studio.setup import start, state
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.start import OWN_CREATURE


class _Terminal:
    """``kt-ui``'s collaborators: what the launcher returns, the answers typed, the installs."""

    def __init__(self, monkeypatch, chosen, answer, installed=0):
        self.installs: list[str] = []
        self.runs: list[str] = []
        self.questions: list[str] = []
        self.answer = answer
        self.installed = installed
        chosen = iter(chosen)

        async def launch(url):
            return next(chosen)

        monkeypatch.setattr(ui, "launch", launch)
        monkeypatch.setattr(ui, "ktui_unavailable", lambda: None)
        monkeypatch.setattr(ui, "install_cli", self._install)
        monkeypatch.setattr(ui, "_run", lambda ns, ref: self.runs.append(ref) or 0)
        monkeypatch.setattr("builtins.input", self._input)
        monkeypatch.setattr("sys.stdin.isatty", lambda: True, raising=False)
        monkeypatch.setattr("sys.stdout.isatty", lambda: True, raising=False)

    def _install(self, source, ways):
        self.installs.append(source)
        return self.installed

    def _input(self, question=""):
        self.questions.append(question)
        if isinstance(self.answer, BaseException):
            raise self.answer
        return self.answer


NOTHING = ("install", "@kt-biome")


def test_yes_installs_the_starter_and_opens_the_launcher_again(monkeypatch):
    ref = "@kt-biome/creatures/general"
    t = _Terminal(monkeypatch, [NOTHING, ("run", ref)], " Yes ")
    assert ui.main([]) == 0
    assert t.installs == ["@kt-biome"] and t.runs == [ref]
    assert len(t.questions) == 1


def test_who_said_yes_is_not_asked_again_how_to_begin(monkeypatch, tmp_path):
    t = _Terminal(monkeypatch, [NOTHING], "y")

    def install(source, ways):
        monkeypatch.setattr(start, "get_package_root", lambda _name: tmp_path)
        return 0

    monkeypatch.setattr(ui, "install_cli", install)
    monkeypatch.setattr(start, "ensure", lambda _spec: None)
    assert ui.main([]) == 0
    assert t.runs == [start.READY_CREATURE]
    flow = SetupFlow()
    assert flow.chosen_start() == "ready"
    state.update(first_answer=True)
    assert flow.chosen_start() == ""


def test_a_failed_install_starts_the_plain_creature(monkeypatch, capsys):
    """Without a network the first ``kt`` still opens, and names the later way."""
    t = _Terminal(monkeypatch, [NOTHING], "y", installed=1)
    assert ui.main([]) == 0
    assert t.installs == ["@kt-biome"] and t.runs == [OWN_CREATURE]
    assert "kt install @kt-biome" in capsys.readouterr().out


def test_an_install_that_brings_nothing_is_not_offered_twice(monkeypatch, capsys):
    t = _Terminal(monkeypatch, [NOTHING, NOTHING], "y")
    assert ui.main([]) == 1
    assert t.installs == ["@kt-biome"] and len(t.questions) == 1
    assert "still nothing to start" in capsys.readouterr().out
