"""The projects over a real index of sessions."""

import os

import pytest

from kohakuterrarium.errors import (
    InvalidRequestError,
    NotFoundError,
    ProjectsFileError,
)
from kohakuterrarium.studio.persistence.projects import paths as paths_mod
from kohakuterrarium.studio.persistence.projects.ops import (
    add_project,
    annotate_teams,
    forget_project,
    last_folder,
    list_projects,
    session_scope,
    update_project,
)
from kohakuterrarium.studio.persistence.projects.paths import (
    normalize_path,
    project_id,
)
from kohakuterrarium.studio.persistence.projects.store import projects_path
from kohakuterrarium.studio.persistence.session_index.entry import (
    SessionIndexEntry,
)
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex


def local_id(folder) -> str:
    """The id of the project at a local folder, keyed the way the code keys it."""
    return project_id("", normalize_path(str(folder), "")[1])


@pytest.fixture(autouse=True)
def host_local_paths(monkeypatch):
    """Local folders here are real temp folders, so they follow this host's rules."""
    monkeypatch.setattr(paths_mod, "LOCAL_WINDOWS", os.name == "nt")


@pytest.fixture
def config(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "cfg"))
    return tmp_path / "cfg"


@pytest.fixture
def index(tmp_path):
    instance = SessionIndex(tmp_path / "sessions" / ".kt-index.kvault")
    try:
        yield instance
    finally:
        instance.close()


def _session(index, name, pwd, *, node_id="", last_active="2026-01-01"):
    index.upsert(
        SessionIndexEntry(
            filename=f"{name}.kohakutr",
            name=name,
            file_mtime=1.0,
            file_size=1,
            preview="",
            config_path="",
            agents=["a"],
            pwd=pwd,
            config_type="agent",
            status="paused",
            last_active=last_active,
            created_at=last_active,
            format_version=2,
            node_id=node_id,
        )
    )


def test_a_user_sees_only_the_projects_of_their_own(config, index, tmp_path):
    add_project(index, str(tmp_path), name="Mine", user_id=1)
    names = {
        user: [row["name"] for row in list_projects(index, user_id=user)["projects"]]
        for user in (1, 2, None)
    }
    assert names == {1: ["Mine"], 2: [], None: []}


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "repo-x"
    (folder / "frontend").mkdir(parents=True)
    return folder


def test_forgetting_takes_one_record_of_its_user_and_no_session(config, index, repo):
    gone = add_project(index, str(repo), name="Gone", user_id=1)["id"]
    add_project(index, "/srv", node="w1", name="Kept", user_id=1)
    _session(index, "s", str(repo))
    with pytest.raises(NotFoundError):
        forget_project(gone, user_id=2)
    forget_project(gone, user_id=1)
    left = {
        (row["name"], row["saved"], row["session_count"])
        for row in list_projects(index, user_id=1)["projects"]
    }
    assert left == {("Kept", True, 0), ("repo-x", False, 1)}


def test_the_order_of_the_first_list_stays(config, index, repo, tmp_path):
    """A project does not jump up because somebody works in it."""
    beta = tmp_path / "demo-beta"
    beta.mkdir()
    _session(index, "a1", str(repo), last_active="2026-03-01")
    _session(index, "b1", str(beta), last_active="2026-01-01")
    order = [local_id(repo), local_id(beta)]
    assert [p["id"] for p in list_projects(index)["projects"]] == order
    _session(index, "b2", str(beta), last_active="2026-04-01")
    assert [p["id"] for p in list_projects(index)["projects"]] == order


def test_adding_again_returns_the_same_project(config, index, repo):
    first = add_project(index, str(repo), name="One")
    for change in ({"pinned": True}, {"hidden": True}):
        update_project(index, first["id"], change)
    again = add_project(index, str(repo))
    assert again["id"] == first["id"]
    assert (again["name"], again["pinned"], again["hidden"]) == ("One", True, False)
    assert add_project(index, str(repo), name="Two")["name"] == "Two"
    assert len(list_projects(index)["projects"]) == 1


@pytest.mark.parametrize("path", ["", "   ", "relative/dir"])
def test_an_empty_or_relative_folder_is_refused(config, index, path):
    with pytest.raises(InvalidRequestError):
        add_project(index, path)


def test_a_team_is_also_in_the_projects_of_its_parts_elsewhere(config, index, repo):
    """The project of another machine would say that nothing is done in it."""
    _session(index, "a", str(repo))
    there = [add_project(index, f"/srv/{name}", node="desk") for name in "xy"]
    view, _ = session_scope(index, "")
    row = {"node_id": "_host", "pwd": str(repo)}
    parts = [("", str(repo)), ("desk", "/srv/x/deep"), ("desk", "/srv/x")]
    parts += [("desk", "/nowhere"), ("other", "/srv/y")]
    annotate_teams(view, [(row, parts)])
    assert row["also_in"] == [there[0]["id"]]


def test_strict_view_raises_on_corrupt_file_and_lenient_view_ignores_it(
    config, index, repo
):
    _session(index, "a", str(repo))
    projects_path().parent.mkdir(parents=True, exist_ok=True)
    projects_path().write_text("[1]")
    with pytest.raises(ProjectsFileError):
        list_projects(index)
    view, _ = session_scope(index, None)
    assert [p["saved"] for p in view.projects()] == [False]


def test_the_folder_a_gem_lives_in_is_no_project(index, config, tmp_path):
    home = tmp_path / "gems" / "ruby" / "home"
    work = tmp_path / "work"
    for folder in (home, work, tmp_path / "gems-of-mine"):
        folder.mkdir(parents=True)
    _session(index, "own", str(home))
    _session(index, "task", str(work))
    _session(index, "other", str(tmp_path / "gems-of-mine"))
    live = [("", str(home)), ("", str(work))]
    listed = list_projects(index, live=live)
    assert sorted(p["name"] for p in listed["projects"]) == ["gems-of-mine", "work"]
    assert listed["unassigned"]["session_count"] == 1
    joined = JoinedIndex((index, None))
    assert len(list_projects(joined)["projects"]) == 2


def test_a_new_session_begins_where_the_last_one_worked(index, config, repo, tmp_path):
    package = config / "packages" / "kt-biome"
    package.mkdir(parents=True)
    assert last_folder(index) == ""
    _session(index, "old", str(repo), last_active="2026-01-01")
    _session(index, "sub", str(repo / "frontend"), last_active="2026-01-02")
    _session(index, "gone", str(tmp_path / "gone"), last_active="2026-01-03")
    _session(index, "away", "/srv/app", node_id="bay", last_active="2026-01-04")
    _session(index, "tried", str(package), last_active="2026-01-05")
    assert os.path.samefile(last_folder(index), repo / "frontend")
    assert last_folder(index, "bay") == "/srv/app"
    assert last_folder(index, "elsewhere") == ""
    names = [p["name"] for p in list_projects(index)["projects"]]
    assert "kt-biome" not in names and "repo-x" in names
