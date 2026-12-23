"""Unit tests for :mod:`kohakuterrarium.core.memory.kept.place`."""

from types import SimpleNamespace

from kohakuterrarium.core.memory.kept import place as module
from kohakuterrarium.core.memory.kept.place import place_of
from kohakuterrarium.utils.config_dir import config_dir


def _agent(folder=None, *, name="ada", agent_path=None, account_dir=None):
    memory = {} if folder is None else {"folder": folder}
    config = SimpleNamespace(name=name, memory=memory, agent_path=agent_path)
    return SimpleNamespace(config=config, account_dir=account_dir)


def test_sessions_of_one_project_share_and_other_projects_do_not(tmp_path):
    one, two = tmp_path / "one", tmp_path / "two"
    place = place_of(_agent(), one)
    assert place.path.parent == config_dir() / "memory" / "projects"
    assert (place.to_dict(), place.about) == (
        {"kind": "project", "name": "one", "path": str(place.path)},
        str(one),
    )
    assert place_of(_agent("project", name="bob"), one).path == place.path
    assert place_of(_agent(), two).path != place.path


def test_every_account_has_its_own(tmp_path):
    for folder in (None, "creature"):
        place = place_of(_agent(folder, account_dir=str(tmp_path / "u1")), tmp_path)
        assert place.path.is_relative_to(tmp_path / "u1" / "memory")


def test_a_creature_shares_with_itself_in_every_project(tmp_path):
    agent = _agent("creature", name="Ada / 龍", agent_path=tmp_path / "ada")
    place = place_of(agent, tmp_path / "one")
    assert place.to_dict() == {
        "kind": "creature",
        "name": "Ada / 龍",
        "path": str(place.path),
    }
    assert place_of(agent, tmp_path / "two") == place
    other = _agent("creature", name="Ada / 龍", agent_path=tmp_path / "copy")
    assert place_of(other, tmp_path / "one").path != place.path


def test_a_path_starts_at_the_creature_and_a_closed_one_is_not_used(
    tmp_path, monkeypatch
):
    agent = _agent("./memory", agent_path=tmp_path / "ada")
    place = place_of(agent, tmp_path)
    assert place.path == tmp_path / "ada" / "memory"
    assert place.to_dict() == {
        "kind": "folder",
        "name": "memory",
        "path": str(place.path),
    }
    limits = SimpleNamespace(refusal=lambda path, access: "closed")
    monkeypatch.setattr(module, "limits_of", lambda agent: limits)
    assert place_of(agent, tmp_path).kind == "project"
