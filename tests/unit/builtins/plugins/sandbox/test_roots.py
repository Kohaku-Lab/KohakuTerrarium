"""Write roots shared by the sandbox's file checks and kernel backends."""

from pathlib import Path

from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.modules.sandbox.presets import WORKSPACE


class TestWriteRoots:
    def test_workspace_level_lists_cwd_temp_and_caches(self, tmp_path, monkeypatch):
        monkeypatch.setattr(roots, "temp_roots", lambda: ["/scratch"])
        monkeypatch.setenv("UV_CACHE_DIR", "/big/uv")
        found = roots.write_roots(WORKSPACE, tmp_path)
        assert found[:3] == ["/dev", str(tmp_path), "/scratch"]
        assert {*roots.CACHE_ROOTS, "/big/uv"} <= {*found}
        assert not {"~", "~/.local", "~/.local/share/uv/tools"} & {*found}

    def test_broad_level_is_the_whole_filesystem(self, tmp_path):
        profile = WORKSPACE.with_overrides(fs_write="broad")
        assert roots.write_roots(profile, tmp_path) == ["/"]

    def test_deny_level_is_devices_only(self, tmp_path):
        profile = WORKSPACE.with_overrides(fs_write="deny")
        assert roots.write_roots(profile, tmp_path) == ["/dev"]

    def test_temp_roots_include_tmpdir(self, monkeypatch):
        monkeypatch.setenv("TMPDIR", "/var/kt-tmp")
        assert roots.temp_roots()[0] == "/tmp"
        assert "/var/kt-tmp" in roots.temp_roots()


def test_missing_caches_are_made_for_the_package_runners_that_are_here(
    tmp_path, monkeypatch
):
    """Landlock allows only what exists: without them no ``npx`` or ``uvx`` starts."""
    for folders in roots.RUNNER_CACHES.values():
        for name, _ in folders:
            monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv("UV_TOOL_DIR", raising=False)
    monkeypatch.setenv("npm_config_cache", str(tmp_path / "npm"))
    here = {"uv", "npm", "pip"}
    monkeypatch.setattr(roots.shutil, "which", lambda name: name in here or None)
    home = Path.home()
    readonly = WORKSPACE.with_overrides(fs_write="deny")
    roots.make_runner_caches(readonly, tmp_path)
    assert not (home / ".cache").exists() and not (tmp_path / "npm").exists()
    profile = WORKSPACE.with_overrides(fs_deny=("~/.cache/pip",))
    roots.make_runner_caches(profile, tmp_path)
    roots.make_runner_caches(profile, tmp_path)
    assert [one.name for one in (home / ".cache").iterdir()] == ["uv"]
    assert (tmp_path / "npm").is_dir() and not (home / ".npm").exists()
    tools = home / ".local" / "share" / "uv" / "tools"
    assert (tools / ".lock").read_text() == ""
    assert (tools / ".gitignore").read_text() == "*"


class TestDeniedPaths:
    def test_tags_are_dropped(self):
        profile = WORKSPACE.with_overrides(fs_deny=("~/.ssh", "%secrets"))
        assert roots.denied_paths(profile) == ["~/.ssh"]


class TestExpand:
    def test_home_and_variables_expand(self, tmp_path, monkeypatch):
        monkeypatch.setenv("KT_ROOT_TEST", "sub")
        assert roots.expand("~/x", tmp_path) == Path("~/x").expanduser()
        assert roots.expand("$KT_ROOT_TEST/y", tmp_path) == tmp_path / "sub" / "y"

    def test_relative_paths_join_the_cwd(self, tmp_path):
        assert roots.expand("build", tmp_path) == tmp_path / "build"
