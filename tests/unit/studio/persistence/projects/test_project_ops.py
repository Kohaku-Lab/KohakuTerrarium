"""Unit tests for ``studio.persistence.projects.ops`` over a real index."""

import json
import os

import pytest

from kohakuterrarium.errors import InvalidRequestError, ProjectsFileError
from kohakuterrarium.studio.persistence.projects import paths as paths_mod
from kohakuterrarium.studio.persistence.projects.ops import (
    add_project,
    annotate_rows,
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
from kohakuterrarium.studio.persistence.projects.store import (
    load_document,
    projects_path,
)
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


@pytest.fixture
def repo(tmp_path):
    folder = tmp_path / "repo-x"
    (folder / "frontend").mkdir(parents=True)
    return folder


class TestList:
    def test_found_projects_and_unassigned_tally(self, config, index, repo):
        _session(index, "s1", str(repo), last_active="2026-02-01")
        _session(index, "s2", str(repo / "frontend"), last_active="2026-03-01")
        _session(index, "old", "")
        result = list_projects(index, live=[("_host", str(repo / "frontend"))])
        assert result["unassigned"] == {
            "session_count": 1,
            "running_count": 0,
            "last_active": "2026-01-01",
        }
        assert result["projects"] == [
            {
                "id": local_id(repo),
                "path": str(repo),
                "node": None,
                "name": "repo-x",
                "above": "",
                "pinned": False,
                "hidden": False,
                "saved": False,
                "exists": True,
                "session_count": 2,
                "running_count": 1,
                "last_active": "2026-03-01",
            }
        ]
        document = json.loads(projects_path().read_text())
        assert document["order_initialized"] is True

    def test_users_see_their_own_saved_projects(self, config, index, repo):
        add_project(index, str(repo), name="Mine", user_id=1)
        assert list_projects(index, user_id=1)["projects"][0]["name"] == "Mine"
        assert list_projects(index, user_id=2)["projects"] == []

    def test_first_list_freezes_the_order_and_later_activity_cannot_re_sort(
        self, config, index, repo, tmp_path
    ):
        beta = tmp_path / "demo-beta"
        beta.mkdir()
        _session(index, "a1", str(repo), last_active="2026-03-01")
        _session(index, "b1", str(beta), last_active="2026-01-01")
        first = [p["id"] for p in list_projects(index)["projects"]]
        assert first == [local_id(repo), local_id(beta)]
        document = json.loads(projects_path().read_text())
        assert document["order_initialized"] is True
        assert [r["position"] for r in document["projects"]] == [0, 1]
        frozen_mtime = projects_path().stat().st_mtime_ns
        _session(index, "b2", str(beta), last_active="2026-04-01")
        second = [p["id"] for p in list_projects(index)["projects"]]
        assert second == first
        assert projects_path().stat().st_mtime_ns == frozen_mtime
        refrozen = json.loads(projects_path().read_text())
        assert refrozen["projects"] == document["projects"]


class TestAdd:

    def test_adding_again_returns_the_same_project(self, config, index, repo):
        first = add_project(index, str(repo), name="One")
        update_project(index, first["id"], {"hidden": True})
        again = add_project(index, str(repo))
        assert again["id"] == first["id"]
        assert again["name"] == "One"
        assert again["hidden"] is False
        assert len(load_document()["projects"]) == 1
        renamed = add_project(index, str(repo), name="Two")
        assert renamed["name"] == "Two"

    @pytest.mark.parametrize("path", ["", "   ", "relative/dir"])
    def test_empty_or_relative_local_path_is_rejected(self, config, index, path):
        with pytest.raises(InvalidRequestError):
            add_project(index, path)

    def test_remote_folder_is_not_checked_on_this_host(self, config, index):
        project = add_project(index, "/srv/app/", node="w1")
        assert (project["node"], project["exists"], project["path"]) == (
            "w1",
            None,
            "/srv/app",
        )
        assert project["id"] == project_id("w1", "/srv/app")


class TestUpdate:
    def test_patching_a_found_project_saves_it_with_the_same_id(
        self, config, index, repo
    ):
        _session(index, "s1", str(repo))
        pid = local_id(repo)
        project = update_project(index, pid, {"pinned": True})
        assert (project["id"], project["saved"], project["pinned"]) == (
            pid,
            True,
            True,
        )
        assert project["session_count"] == 1
        assert [r["id"] for r in load_document()["projects"]] == [pid]

    def test_only_sent_fields_change(self, config, index, repo):
        pid = add_project(index, str(repo), name="Keep")["id"]
        update_project(index, pid, {"pinned": True})
        project = update_project(index, pid, {"hidden": True})
        assert (project["name"], project["pinned"], project["hidden"]) == (
            "Keep",
            True,
            True,
        )


class TestForget:
    def test_forget_removes_only_the_record(self, config, index, repo):
        _session(index, "s1", str(repo))
        pid = local_id(repo)
        update_project(index, pid, {"hidden": True, "name": "Gone"})
        assert list_projects(index)["projects"] == []
        assert forget_project(pid) == {"status": "forgotten", "id": pid}
        again = list_projects(index)["projects"]
        assert [(p["id"], p["saved"], p["hidden"], p["name"]) for p in again] == [
            (pid, False, False, "repo-x")
        ]
        assert index.count() == 1

    def test_forget_keeps_unknown_fields_of_other_records(self, config, index, repo):
        pid = add_project(index, str(repo))["id"]
        add_project(index, "/srv", node="w1")
        document = json.loads(projects_path().read_text())
        document["projects"][1]["color"] = "blue"
        projects_path().write_text(json.dumps(document))
        forget_project(pid)
        remaining = json.loads(projects_path().read_text())["projects"]
        assert [(r["path"], r["color"]) for r in remaining] == [("/srv", "blue")]


class TestSessionScope:
    def test_filter_and_annotation(self, config, index, repo, tmp_path):
        _session(index, "a", str(repo))
        _session(index, "b", str(repo / "frontend"))
        _session(index, "c", str(tmp_path / "other"))
        _session(index, "d", "")
        pid = local_id(repo)
        view, locations = session_scope(index, pid)
        page = index.list(locations=locations, sort="name", order="asc")
        annotate_rows(view, page.rows)
        assert [r["name"] for r in page.rows] == ["a", "b"]
        assert {r["project"]["id"] for r in page.rows} == {pid}
        assert page.rows[0]["project"]["name"] == "repo-x"

        view, locations = session_scope(index, "none")
        page = index.list(locations=locations)
        annotate_rows(view, page.rows)
        assert [(r["name"], r["project"]) for r in page.rows] == [("d", None)]

        view, locations = session_scope(index, "")
        assert locations is None
        view, locations = session_scope(index, "p_unknown")
        assert index.list(locations=locations).total == 0

    def test_a_team_is_also_in_the_projects_of_its_parts_elsewhere(
        self, config, index, repo
    ):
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
