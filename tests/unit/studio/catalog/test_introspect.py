"""Unit tests for :mod:`kohakuterrarium.studio.catalog.introspect`."""

from kohakuterrarium.studio.catalog import introspect

# ── custom_schema ────────────────────────────────────────────


class TestCustomSchema:
    def test_syntax_error(self):
        out = introspect.custom_schema("def broken(:\n", class_name=None)
        assert out["params"] == []
        assert out["warnings"][0]["code"] == "syntax_error"

    def test_variadic_warning(self):
        out = introspect.custom_schema(
            (
                "class A:\n"
                "    def __init__(self, *args, **kwargs):\n"
                "        pass\n"
            ),
            class_name="A",
        )
        codes = [w["code"] for w in out["warnings"]]
        assert "variadic_ignored" in codes

    def test_self_and_hidden_params_excluded(self):
        out = introspect.custom_schema(
            (
                "class A:\n"
                "    def __init__(self, config: dict, x: int):\n"
                "        pass\n"
            ),
            class_name="A",
        )
        # config is hidden, only x surfaces.
        names = [p["name"] for p in out["params"]]
        assert names == ["x"]

    def test_sidecar_schema_used_for_options_init(self):
        sidecar = [{"name": "cost_per_token", "type_hint": "float"}]
        out = introspect.custom_schema(
            ("class A:\n" "    def __init__(self, options: dict):\n" "        pass\n"),
            class_name="A",
            sidecar_schema=sidecar,
        )
        assert out["params"][0]["name"] == "cost_per_token"

    def test_sidecar_ignored_for_rich_init(self):
        # Init has more than the single ``options: dict`` param, so
        # the sidecar is ignored.
        sidecar = [{"name": "k", "type_hint": "str"}]
        out = introspect.custom_schema(
            (
                "class A:\n"
                "    def __init__(self, host: str, options: dict):\n"
                "        pass\n"
            ),
            class_name="A",
            sidecar_schema=sidecar,
        )
        # Real init params used, not sidecar.
        names = [p["name"] for p in out["params"]]
        assert names == ["host", "options"]

    def test_default_with_unevaluable_value(self):
        # Default referencing a name that can't be literal_eval'd → None.
        out = introspect.custom_schema(
            (
                "class A:\n"
                "    def __init__(self, x = some_constant):\n"
                "        pass\n"
            ),
            class_name="A",
        )
        x = next(p for p in out["params"] if p["name"] == "x")
        assert x["default"] is None


# ── resolve_module_source ────────────────────────────────────


class TestResolveModuleSource:

    def test_package_ref_success(self, tmp_path, monkeypatch):
        f = tmp_path / "pkg.py"
        f.write_text("# pkg")
        monkeypatch.setattr(introspect, "resolve_package_path", lambda r: f)
        out = introspect.resolve_module_source(tmp_path, "@pkg/tool.py")
        assert out == "# pkg"

    def test_dotted_module_in_workspace(self, tmp_path):
        sub = tmp_path / "modules" / "tools"
        sub.mkdir(parents=True)
        (sub / "my_tool.py").write_text("# my_tool")
        out = introspect.resolve_module_source(tmp_path, "modules.tools.my_tool")
        assert out == "# my_tool"

    def test_dotted_module_resolved_via_installed_package(self, tmp_path, monkeypatch):
        # No workspace file, but importlib.find_spec locates the dotted
        # module in an installed package — its source is returned.
        pkg_file = tmp_path / "installed_mod.py"
        pkg_file.write_text("# installed source")

        class _Spec:
            origin = str(pkg_file)

        monkeypatch.setattr(introspect, "list_packages", lambda: [])
        monkeypatch.setattr(
            introspect.importlib.util, "find_spec", lambda name: _Spec()
        )
        out = introspect.resolve_module_source(tmp_path, "some.installed.module")
        assert out == "# installed source"
