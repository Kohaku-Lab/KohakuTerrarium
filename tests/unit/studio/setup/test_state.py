"""What setup remembers, and when it offers itself."""

import json
from pathlib import Path

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.profiles.api_keys import save_api_key
from kohakuterrarium.llm.profiles.resolve import set_default_model
from kohakuterrarium.studio.setup import readiness, start, state
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.utils.config_dir import config_dir


def test_changes_are_kept_and_unknown_or_wrong_fields_are_ignored():
    state.update(dismissed=True, lessons_done=("creature",))
    assert state.load() == state.SetupState(dismissed=True, lessons_done=("creature",))
    path = config_dir() / "setup.json"
    data = json.loads(path.read_text())
    path.write_text(json.dumps({**data, "dismissed": "yes", "future": 1}))
    assert state.load() == state.SetupState(lessons_done=("creature",))
    path.write_text("{broken")
    assert state.load() == state.SetupState()


def test_an_offered_login_alone_does_not_end_setup(monkeypatch):
    flow = SetupFlow()
    assert flow.needed()
    monkeypatch.setenv("OPENAI_API_KEY", "sk-x")
    assert readiness.usable_model() == "openai/gpt-6.2-sol"
    assert flow.needed()
    save_api_key("openai", "sk-x")
    assert not flow.needed()


def test_a_default_without_its_login_still_needs_setup():
    set_default_model("anthropic/claude-sonnet-5.6")
    assert readiness.usable_model() == "" and SetupFlow().needed()
    save_api_key("anthropic", "sk-ant-x")
    assert not SetupFlow().needed()


def test_a_saved_session_means_setup_never_opens(sessions):
    sessions.mkdir()
    (sessions / "a.kohakutr").write_bytes(b"")
    assert not SetupFlow().needed()


@pytest.mark.parametrize(
    ("after", "offered"),
    [
        ({}, True),
        ({"practice_sessions": ("a.kohakutr",)}, True),
        ({"offer_closed": True}, False),
        ({"first_answer": True}, False),
        ({"dismissed": True}, False),
    ],
)
async def test_how_to_begin_is_offered_until_closed_or_begun(sessions, after, offered):
    """Whoever begins in any way, from the box or a terminal, is a beginner no more."""
    flow = SetupFlow()
    flow.begin()
    save_api_key("openai", "sk-x")
    assert (await flow.view())["beginning"]
    state.update(**after)
    sessions.mkdir()
    if "practice_sessions" in after:
        (sessions / "a.kohakutr").write_bytes(b"")
    assert (await flow.view())["beginning"] == offered
    (sessions / "b.kohakutr").write_bytes(b"")
    assert not (await flow.view())["beginning"]


def test_leaving_is_remembered_until_setup_is_opened_again():
    flow = SetupFlow()
    flow.dismiss()
    assert not SetupFlow().needed()
    flow.reopen()
    assert flow.needed()


def test_a_program_that_is_its_own_creature_counts_while_installed():
    state.update(creature="@kt-agy/creatures/agy")
    assert SetupFlow().needed()
    (config_dir() / "packages" / "kt-agy").mkdir(parents=True)
    assert not SetupFlow().needed()
    assert start.creature(state.load()) == "@kt-agy/creatures/agy"


async def test_an_own_creature_is_made_once_and_becomes_the_first():
    flow = SetupFlow()
    assert await flow.choose_start("own") == start.OWN_CREATURE
    prompts = list((config_dir()).rglob("my-creature/config.yaml"))
    assert len(prompts) == 1
    prompts[0].write_text("name: mine\n")
    assert await flow.choose_start("own") == start.OWN_CREATURE
    assert prompts[0].read_text() == "name: mine\n"
    assert (await flow.view())["defaults"]["creature"] == start.OWN_CREATURE
    with pytest.raises(InvalidRequestError):
        await flow.choose_start("both")


def test_home_and_system_folders_give_way_to_the_practice_folder(tmp_path):
    practice = start.practice_folder()
    assert start.start_folder(None) == practice
    assert start.start_folder(Path.home()) == practice
    assert start.start_folder(Path.home().parent) == practice
    assert start.start_folder(Path(tmp_path.anchor)) == practice
    assert start.start_folder(tmp_path) == tmp_path
