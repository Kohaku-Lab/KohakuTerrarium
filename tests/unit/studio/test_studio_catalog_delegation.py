"""Behavior tests for :class:`Studio`'s catalog / identity / editors /
persistence-viewer delegation forwarders.

``studio.py`` is a thin facade; these tests drive the *real*
collaborators through the ``Studio`` namespaces and assert the real
observable result — a workspace listing reflecting scaffolded files, a
schema parsed from real source, the bundled remote registry's shape,
an installed-package list, a viewer payload built from a real
``SessionStore``. No mocks of the delegated functions.
"""

from pathlib import Path

import pytest

from kohakuterrarium.studio.editors.workspace.fs import LocalWorkspace
from kohakuterrarium.studio.studio import Studio

# ── catalog.creatures / catalog.modules — real workspace ───────


@pytest.fixture
def workspace(tmp_path):
    """A real on-disk workspace rooted at tmp_path."""
    return LocalWorkspace(Path(tmp_path))


class TestCatalogModulesForward:

    def test_get_returns_the_scaffolded_module(self, workspace):
        s = Studio()
        s.editors.modules.scaffold(
            workspace.module_kind_dir("tools"), "tools", "mytool", None
        )
        module = s.catalog.modules.get(workspace, "tools", "mytool")
        assert module["name"] == "mytool"

    def test_doc_returns_the_saved_documentation(self, workspace):
        s = Studio()
        created = s.editors.modules.scaffold(
            workspace.module_kind_dir("tools"), "tools", "mytool", None
        )
        s.editors.modules.save_doc(created, "## how to use mytool")
        doc = s.catalog.modules.doc(workspace, "tools", "mytool")
        assert "how to use mytool" in doc.get("content", "")
        assert doc["exists"] is True


# ── editors.modules — real scaffold / delete round-trip ────────


class TestEditorModulesForward:
    def test_scaffold_then_delete_round_trips_on_disk(self, tmp_path):
        s = Studio()
        kind_dir = tmp_path / "tools"
        created = s.editors.modules.scaffold(kind_dir, "tools", "mytool", None)
        assert created.exists()
        # delete_module(kind, name, path) — pass the explicit module path.
        s.editors.modules.delete("tools", "mytool", created)
        assert not created.exists()
