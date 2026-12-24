"""Unit tests for :mod:`kohakuterrarium.studio.catalog.catalog_sources` and
:mod:`kohakuterrarium.studio.catalog.creatures`.
"""

from types import SimpleNamespace


from kohakuterrarium.studio.catalog import (
    catalog_sources as cs_mod,
)

# ── load_workspace_manifest ─────────────────────────────────


class TestLoadWorkspaceManifest:

    def test_yaml_parse_error_returns_empty(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text(":\n: not yaml")
        ws = SimpleNamespace(root_path=tmp_path)
        assert cs_mod.load_workspace_manifest(ws) == {}


# ── classify_io ─────────────────────────────────────────────


class TestClassifyIo:
    def test_input_by_name(self):
        assert cs_mod.classify_io({"name": "stdin_input"}) == "input"

    def test_output_by_name(self):
        assert cs_mod.classify_io({"name": "stdout_output"}) == "output"

    def test_input_by_class(self):
        assert cs_mod.classify_io({"class": "MyInput"}) == "input"

    def test_output_by_class(self):
        assert cs_mod.classify_io({"class_name": "MyOutput"}) == "output"

    def test_unknown(self):
        assert cs_mod.classify_io({"name": "weird"}) == "unknown"


# ── workspace_manifest_entries ──────────────────────────────


class TestWorkspaceManifestEntries:

    def test_non_dict_items_skipped(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text("tools:\n  - 'not-a-dict'\n  - name: x\n")
        ws = SimpleNamespace(root_path=tmp_path)
        out = cs_mod.workspace_manifest_entries(ws, "tools")
        assert len(out) == 1
        assert out[0]["name"] == "x"

    def test_inputs_filters_io(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text(
            "io:\n  - {name: my_input, class: MyInput}\n"
            "  - {name: my_output, class: MyOutput}\n"
        )
        ws = SimpleNamespace(root_path=tmp_path)
        out = cs_mod.workspace_manifest_entries(ws, "inputs")
        assert len(out) == 1
        assert out[0]["name"] == "my_input"

    def test_outputs_filters_io(self, tmp_path):
        (tmp_path / "kohaku.yaml").write_text(
            "io:\n  - {name: my_input, class: MyInput}\n"
            "  - {name: my_output, class: MyOutput}\n"
        )
        ws = SimpleNamespace(root_path=tmp_path)
        out = cs_mod.workspace_manifest_entries(ws, "outputs")
        assert len(out) == 1
        assert out[0]["name"] == "my_output"


# ── package_entries ─────────────────────────────────────────


class TestPackageEntries:

    def test_list_packages_failure_returns_empty(self, monkeypatch):
        def boom():
            raise RuntimeError("bad")

        monkeypatch.setattr(cs_mod, "list_packages", boom)
        assert cs_mod.package_entries("tools") == []
