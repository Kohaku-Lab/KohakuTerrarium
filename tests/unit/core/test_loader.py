"""Unit tests for :mod:`kohakuterrarium.core.loader`."""

import sys
import textwrap

import pytest

from kohakuterrarium.core.config.load import build_agent_config
from kohakuterrarium.core.loader import (
    ModuleLoadError,
    ModuleLoader,
)
from kohakuterrarium.packages import locations as loc_mod

# ── fixtures ──────────────────────────────────────────────────────


@pytest.fixture
def agent_dir(tmp_path):
    custom = tmp_path / "custom"
    custom.mkdir()
    return tmp_path


def _write_module(agent_dir, rel_path: str, src: str) -> None:
    full = agent_dir / rel_path
    full.parent.mkdir(parents=True, exist_ok=True)
    full.write_text(textwrap.dedent(src), encoding="utf-8")


@pytest.mark.parametrize("load", ["load_class", "load_config_object"])
@pytest.mark.parametrize(
    ("module", "kind"),
    [
        ("custom/bad.py", "custom"),
        ("@ghost/x.py", "custom"),
        ("collections", "package"),
        ("no_such_package_xyz", "package"),
    ],
)
def test_what_cannot_be_loaded_is_a_module_load_error(
    agent_dir, monkeypatch, load, module, kind
):
    """Whoever builds a creature catches this one error and leaves the part out."""
    _write_module(agent_dir, "custom/bad.py", "raise RuntimeError('boom')")
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", agent_dir / "none")
    loader = ModuleLoader(agent_path=agent_dir)
    with pytest.raises(ModuleLoadError):
        getattr(loader, load)(module, "Missing", module_type=kind)


def test_loads_from_package_ref(tmp_path, monkeypatch):
    pkg = tmp_path / "packages" / "toolkit"
    pkg.mkdir(parents=True)
    (pkg / "trace.py").write_text("class Trace:\n    NAME = 'trace'\n")
    monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
    # No agent_path needed — the @ref is self-contained.
    loader = ModuleLoader(agent_path=None)
    cls = loader.load_class("@toolkit/trace.py", "Trace", module_type="custom")
    assert cls.NAME == "trace"


# ── load_class — package ──────────────────────────────────────────


class TestLoadFromPackage:

    def test_linked_package_root_is_made_importable(self, tmp_path, monkeypatch):
        packages = tmp_path / "packages"
        packages.mkdir()
        root = tmp_path / "src" / "kt-linked"
        (root / "zz_linked_pkg").mkdir(parents=True)
        (root / "kohaku.yaml").write_text("name: kt-linked\nversion: 0.1.0\n")
        (root / "zz_linked_pkg" / "__init__.py").write_text("")
        (root / "zz_linked_pkg" / "tools.py").write_text("class T:\n    NAME = 't'\n")
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", packages)
        loc_mod.write_link("kt-linked", root)
        monkeypatch.setattr(sys, "path", [p for p in sys.path if p != str(root)])
        for mod in ("zz_linked_pkg", "zz_linked_pkg.tools"):
            monkeypatch.delitem(sys.modules, mod, raising=False)
        loader = ModuleLoader()
        cls = loader.load_class("zz_linked_pkg.tools", "T", module_type="package")
        assert cls.NAME == "t"


# ── load_instance ─────────────────────────────────────────────────


class TestLoadInstance:

    @pytest.mark.parametrize(
        "signature",
        [
            "options=None",
            "options=None, **kwargs",
            "*, a=None, options=None",
            "**options",
        ],
    )
    @pytest.mark.parametrize("nested", [True, False], ids=["in", "beside"])
    def test_a_class_with_options_gets_its_settings_there(
        self, agent_dir, signature, nested
    ):
        """However the config wrote them, a setting never gets lost or refused."""
        own = "({'a': a} if a else {})" if "a=None" in signature else "{}"
        _write_module(
            agent_dir,
            "custom/settled.py",
            f"""
            class Settled:
                def __init__(self, {signature}):
                    self.got = {{**{own}, **(options or {{}})}}
            """,
        )
        settings = {"a": 1, "b": 2}
        written = {"options": settings} if nested else settings
        tool = {"name": "s", "type": "custom", "module": "custom/settled.py", **written}
        entry = build_agent_config({"name": "x", "tools": [tool]}, agent_dir).tools[0]
        made = ModuleLoader(agent_path=agent_dir).load_instance(
            entry.module, "Settled", options=entry.options
        )
        assert made.got == settings


# ── sys.path management ───────────────────────────────────────────


class TestSysPath:
    def test_relative_import_works_then_path_cleaned(self, agent_dir):
        _write_module(
            agent_dir,
            "custom/sibling.py",
            "VALUE = 99",
        )
        _write_module(
            agent_dir,
            "custom/main.py",
            """
            from sibling import VALUE
            class T:
                v = VALUE
            """,
        )
        before = list(sys.path)
        loader = ModuleLoader(agent_path=agent_dir)
        cls = loader.load_class("custom/main.py", "T", module_type="custom")
        assert cls.v == 99
        # sys.path was modified only transiently — restored on return.
        assert sys.path == before

    def test_existing_path_entry_not_duplicated(self, agent_dir):
        custom_path = str(agent_dir / "custom")
        sys.path.insert(0, custom_path)
        try:
            _write_module(agent_dir, "custom/c.py", "class T: pass")
            loader = ModuleLoader(agent_path=agent_dir)
            loader.load_class("custom/c.py", "T", module_type="custom")
            # No double-removal: still present once.
            assert sys.path.count(custom_path) == 1
        finally:
            sys.path.remove(custom_path)
