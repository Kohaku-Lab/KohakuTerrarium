"""Which libraries are told to be left of an earlier KT."""

import pytest

from kohakuterrarium.packages.libraries import left_behind as module
from kohakuterrarium.packages.libraries.left_behind import left_behind

# What pagelib 2.3 needed, which no installed library tells any more.
NEEDED = {
    ("pagelib", "2.3"): ["pageextra==2.3", "pagelayout", "netlib", "heavylib", "numlib"]
}


@pytest.fixture
def updated(site_folder, monkeypatch):
    """KT was updated: pagelib went back to 1.9, and what 2.3 had brought is there still."""
    monkeypatch.setattr(module, "list_packages", lambda: [])
    lay = site_folder.lay
    lay("kohakuterrarium", "3.0.0", "pagelib<2; and numlib")
    lay("pagelib", "1.9")
    lay("numlib")
    lay("pageextra", "2.3", "pagelib==2.3; and pagelayout==2.3")
    lay("pagelayout", "2.3", "pagelib==2.3; and pageextra==2.3")
    lay("heavylib", "1.0", "numlib; and bufferlib", model=4)
    lay("bufferlib")
    lay("netlib")
    return site_folder


ALL = {"pageextra", "pagelayout", "heavylib", "bufferlib", "netlib"}


def _left(needs=NEEDED) -> set[str]:
    found = left_behind(lambda *asked: needs.get(asked, []))
    return set(found.names) if found else set()


def test_all_that_the_old_version_had_brought_is_named(updated):
    assert left_behind(lambda *asked: NEEDED[asked]).size == 4
    assert _left() == ALL
    # Nobody answers: then nobody knows what the old version had brought.
    assert _left({}) == set()


@pytest.mark.parametrize(
    ("needs", "stays"),
    [
        ("heavylib", {"heavylib", "bufferlib"}),
        ("bufferlib>=1", {"bufferlib"}),
        ("netlib; extra == 'graphs'", {"netlib"}),
        # The old version itself is wanted, so all it needs is.
        ("pageextra", ALL),
        ("pagelib>=2", ALL),
        ("pagelib==2.3", ALL),
    ],
)
def test_what_another_library_needs_stays(updated, needs, stays):
    """The two that only need each other hold nobody; a library of the user does."""
    updated.lay("mylib", "1.0", f"{needs}\nProvides-Extra: graphs")
    assert _left() == ALL - stays


def test_what_the_user_asked_for_stays(updated, monkeypatch):
    info = updated.folder / "netlib-1.0.dist-info"
    (info / "REQUESTED").touch()
    (info / "INSTALLER").write_text("uv", encoding="utf-8")
    assert _left() == ALL
    (info / "INSTALLER").write_text("pip\n", encoding="utf-8")
    assert _left() == ALL - {"netlib"}

    package = updated.folder / "pack"
    package.mkdir()
    (package / "kohaku.yaml").write_text(
        "name: pack\npython_dependencies: [heavylib]\n", encoding="utf-8"
    )
    monkeypatch.setattr(module, "list_packages", lambda: [{"name": "pack"}])
    monkeypatch.setattr(module, "get_package_root", lambda _name: package)
    assert _left() == {"pageextra", "pagelayout"}


def test_a_library_nobody_needs_is_no_rest_of_kt(site_folder, monkeypatch):
    monkeypatch.setattr(module, "list_packages", lambda: [])
    site_folder.lay("kohakuterrarium", "3.0.0", "pagelib<2")
    site_folder.lay("pagelib", "1.9")
    site_folder.lay("mytool", "1.0", "pagelib<1.9")
    assert _left() == set()
