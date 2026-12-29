"""``kt resume``: which surface opens a saved session, in which folder, with what in it."""

import asyncio
import json
import shutil
import sys
from pathlib import Path

import pytest

from kohakuterrarium.cli import main
from kohakuterrarium.cli.entry import follow
from kohakuterrarium.cli.resume import resume
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.identity.drive_settings.settings import save_settings
from kohakuterrarium.terminal.launch.ktui_support import request_creature
from kohakuterrarium.terrarium.creature.kept_inputs import KeptInput
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.llm import ScriptedLLM

SURFACES = {"ktui": "ktui", "rich_cli": "rich", "tui": "tui"}


@pytest.fixture
def work(tmp_path):
    """The folder the session was made in."""
    folder = tmp_path / "work"
    folder.mkdir()
    return folder


@pytest.fixture
async def session(tmp_path, work):
    """A conversation of one turn, left with a message that was not sent."""
    path = tmp_path / "s.kohakutr"
    async with Terrarium(drive_config=DriveRuntimeConfig(enabled=False)) as engine:
        creature = await engine.add_creature(
            AgentConfig(name="worker"),
            session=path,
            pwd=work,
            llm=ScriptedLLM(["saved reply"]),
            io="headless",
        )
        await creature.run("saved question")
        kept = KeptInput(creature, "p1")
        kept.entry = {"content": "typed, not sent"}
        await kept.leave_unsent()
    return path


@pytest.fixture
def opened(monkeypatch):
    """The surfaces that opened; ``act`` is what happens in them."""
    seen = []

    async def nothing(_engine, _focus, _store):
        return None

    def surface(name):
        async def run(engine, focus, store):
            seen.append(name)
            await opened.act(engine, focus, store)

        return run

    def opened():
        return seen

    opened.act = nothing
    for name in SURFACES:
        monkeypatch.setattr(resume, f"run_engine_with_{name}", surface(name))
    monkeypatch.setattr(resume, "stdin_is_piped", lambda: False)
    return opened


@pytest.fixture
def person(monkeypatch):
    """Somebody at a terminal who answers the questions."""

    def answers(*said):
        monkeypatch.setattr(sys.stdin, "isatty", lambda: True, raising=False)
        waiting = list(said)
        monkeypatch.setattr("builtins.input", lambda _text: waiting.pop(0))
        return waiting

    return answers


def kt(monkeypatch, *words) -> int:
    monkeypatch.setattr(sys, "argv", ["kt", "resume", *map(str, words)])
    return main()


@pytest.mark.parametrize(
    ("mode", "surface"),
    [
        (None, "ktui"),
        ("ktui", "ktui"),
        ("cli", "rich_cli"),
        ("plain", "rich_cli"),
        ("tui", "tui"),
    ],
)
def test_each_mode_opens_its_surface(
    session, opened, monkeypatch, capsys, mode, surface
):
    if surface == "ktui":
        pytest.importorskip("kohakutui")
    assert kt(monkeypatch, session, *(["--mode", mode] if mode else [])) == 0
    assert opened() == [surface]
    assert "saved. To resume:" in capsys.readouterr().out


def test_what_is_chosen_inside_runs_next(session, opened, monkeypatch):
    pytest.importorskip("kohakutui")

    async def choose(*_surface):
        request_creature("@helpers/creatures/next")

    started = []
    opened.act = choose
    monkeypatch.setattr(
        follow, "run_agent_cli", lambda ref, *_a, **_k: started.append(ref) or 0
    )
    assert kt(monkeypatch, session) == 0
    assert started == ["@helpers/creatures/next"]


def test_without_kohakutui_the_one_before_opens(session, opened, monkeypatch):
    monkeypatch.setitem(sys.modules, "kohakutui", None)
    assert kt(monkeypatch, session) == 0 and opened() == ["tui"]


@pytest.mark.parametrize("enabled", [False, True])
async def test_the_conversation_goes_on_with_the_drive_settings_of_now(
    session, opened, enabled
):
    runtime = {"enabled": enabled, "max_pending_per_graph": 23}
    save_settings({"runtime": runtime, "registrations": {"generic": {"enabled": True}}})
    said = []

    async def look(engine, focus, store):
        assert (engine.drives is not None) is enabled
        if enabled:
            assert engine.drives.config.max_pending_per_graph == 23
        worker = engine.get_creature(focus)
        await asyncio.sleep(0)
        (unsent,) = worker.agent.waiting_events
        assert unsent["unsent"] and unsent["preview"] == "typed, not sent"
        assert (await worker.run("next question")).text == "resumed reply"
        said.extend(event.get("content") for event in store.get_events("worker"))

    opened.act = look
    assert await resume._run(session, None, ScriptedLLM(["resumed reply"]), "cli") == 0
    assert "saved question" in said


def test_a_resume_that_failed_is_not_told_as_saved(
    session, opened, monkeypatch, capsys
):
    async def fail(*_surface):
        raise RuntimeError("the terminal is gone")

    opened.act = fail
    assert kt(monkeypatch, session, "--mode", "cli") == 1
    out, err = capsys.readouterr()
    assert "the terminal is gone" in err and "saved" not in out + err


class TestTheFolderIsGone:
    @pytest.fixture(autouse=True)
    def _gone(self, session, work, opened, tmp_path):
        self.moved = work.rename(tmp_path / "moved")

        async def look(engine, focus, _store):
            self.works_in = Path(engine.get_creature(focus).agent.workspace.get())

        opened.act = look

    def test_a_script_is_told_how_to_name_another(
        self, session, opened, monkeypatch, capsys
    ):
        assert kt(monkeypatch, session, "--mode", "cli") == 1
        assert "--pwd" in capsys.readouterr().err and opened() == []
        assert kt(monkeypatch, session, "--mode", "cli", "--pwd", self.moved) == 0
        assert self.works_in == self.moved

    def test_a_person_names_one_that_exists(self, session, monkeypatch, person):
        person("not a folder", str(self.moved))
        assert kt(monkeypatch, session, "--mode", "cli") == 0
        assert self.works_in == self.moved

    def test_a_person_leaves(self, session, opened, monkeypatch, person):
        person("")
        assert kt(monkeypatch, session, "--mode", "cli") == 0 and opened() == []


def test_the_answer_as_json_stays_alone_when_a_person_is_asked(
    session, work, opened, person, monkeypatch, capsys, tmp_path
):
    """Faults: a question goes into the file of ``--json``, or leaving counts as done."""
    monkeypatch.setenv("KT_SESSION_DIR", str(tmp_path))
    shutil.copy(session, tmp_path / "s2.kohakutr")
    moved = work.rename(tmp_path / "moved")
    task = ("saved question", "--task", "go on", "--json")
    waiting = person("2", str(moved))
    assert kt(monkeypatch, *task) == 0
    out, err = capsys.readouterr()
    assert waiting == [] and json.loads(out)["exit_code"] == 0
    assert "saved question" in err and "Number [1-2]" in err and str(work) in err
    # Whoever leaves has no answer for the script.
    for said in (("",), ("2", "")):
        person(*said)
        assert kt(monkeypatch, *task) == 1
        assert capsys.readouterr().out == ""


def test_a_missing_picture_is_replaced_only_after_a_yes(
    session, opened, tmp_path, monkeypatch, capsys, person
):
    url = (tmp_path / "removed.png").as_uri()
    picture = {"content": [{"type": "image_url", "image_url": {"url": url}}]}
    store = SessionStore(session)
    store.append_event("worker", "user_message", picture, turn_index=2, branch_id=1)
    store.append_event("worker", "processing_end", {}, turn_index=2, branch_id=1)
    store.close(update_status=False)

    waiting = person("")
    assert kt(monkeypatch, session, "--mode", "tui") == 0
    said = capsys.readouterr()
    assert waiting == [] and url in said.err
    assert "saved" not in said.out
    # With the answer given beforehand nobody is asked.
    options = ("--mode", "tui", "--missing-images", "error")
    assert kt(monkeypatch, session, *options) == 1
    assert opened() == []
