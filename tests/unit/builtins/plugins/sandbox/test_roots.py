"""The folders of package runners that a confined command may write to."""

from pathlib import Path

from kohakuterrarium.builtins.plugins.sandbox import roots
from kohakuterrarium.modules.sandbox.presets import WORKSPACE


def test_a_cache_the_user_moved_may_be_written_but_nothing_above_it(
    tmp_path, monkeypatch
):
    monkeypatch.setenv("UV_CACHE_DIR", "/big/uv")
    found = {*roots.write_roots(WORKSPACE, tmp_path)}
    assert {"/big/uv", *roots.CACHE_ROOTS} <= found
    assert not {"~", "~/.local", "~/.local/share/uv/tools"} & found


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
