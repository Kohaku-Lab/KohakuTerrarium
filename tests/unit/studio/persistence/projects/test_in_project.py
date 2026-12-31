"""Unit tests for :mod:`kohakuterrarium.studio.persistence.listed.in_project`."""

import pytest

from kohakuterrarium.studio.persistence.listed.in_project import project_here
from kohakuterrarium.studio.persistence.projects import ProjectView


@pytest.mark.parametrize(
    ("team", "inside"),
    [((), False), (("parts",), True), (("also_in",), True)],
)
def test_a_team_is_where_one_of_its_parts_works(tmp_path, monkeypatch, team, inside):
    """The same path on another machine is another folder."""
    monkeypatch.chdir(tmp_path)
    far = {"node_id": "desk", "pwd": str(tmp_path)}
    project = project_here(ProjectView([{"id": "", "path": str(tmp_path)}], {}))
    known = {"parts": [far, {**far, "node_id": "_host"}], "also_in": [project.root.id]}
    assert project.has({**far, **{key: known[key] for key in team}}) is inside
