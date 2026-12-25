"""What the start list of ``kt-cli`` / ``kt-tui`` offers, and how its cursor moves."""

import pytest

from kohakuterrarium.packages.locations import packages_dir
from kohakuterrarium.terminal.select.select import NavState, enumerate_runnables


@pytest.fixture
def groups(tmp_path, monkeypatch):
    """A creature in the folder of the user, and a package with two creatures and a team."""
    monkeypatch.chdir(tmp_path)
    pack = packages_dir() / "pack"
    creature = "name: {}\ndescription: |\n  Says {}\n  twice\n"
    for folder, name in (
        (tmp_path / "creatures", "own"),
        (pack / "creatures", "zeta"),
        (pack / "creatures", "alpha"),
    ):
        (folder / name).mkdir(parents=True)
        text = creature.format(name, name)
        (folder / name / "config.yaml").write_text(text, encoding="utf-8")
    team = pack / "terrariums" / "team"
    team.mkdir(parents=True)
    (team / "terrarium.yaml").write_text(
        "terrarium:\n  name: team\n  creatures: [{name: a}, {name: b}]\n"
    )
    (pack / "kohaku.yaml").write_text(
        "name: pack\ncreatures: [{name: zeta}, {name: alpha}]\n"
        "terrariums: [{name: team}]\n"
    )
    return enumerate_runnables()


def _shown(nav):
    return [row.runnable.name if row.runnable else row.source for row in nav.rows]


def test_what_is_installed_is_offered_in_order_by_the_name_that_starts_it(
    groups, tmp_path
):
    assert [group.source for group in groups] == ["local", "pack"]
    [own], pack = groups[0].creatures, groups[1]
    assert own.ref == str(tmp_path / "creatures" / "own")
    assert own.description == "Says own twice"
    assert [one.ref for one in pack.creatures] == [
        "@pack/creatures/alpha",
        "@pack/creatures/zeta",
    ]
    [team] = pack.terrariums
    assert (team.ref, team.members) == ("@pack/terrariums/team", ("a", "b"))


def test_the_cursor_goes_through_the_groups(groups):
    nav = NavState(groups=groups)
    everything = ["local", "own", "pack", "alpha", "zeta", "team"]
    assert _shown(nav) == everything and nav.current().runnable.name == "own"
    nav.move(-50)
    assert nav.cursor == 0
    assert nav.toggle() is None and _shown(nav) == ["local", *everything[2:]]
    assert nav.toggle() is None and _shown(nav) == everything
    nav.move(50)
    assert nav.toggle() == "@pack/terrariums/team"
    # From an entry the first step back goes to its group, the second closes it.
    nav.collapse()
    assert nav.current().source == "pack" and _shown(nav) == everything
    nav.collapse()
    assert _shown(nav) == ["local", "own", "pack"]


def test_typing_finds_by_name_description_and_source(groups):
    nav = NavState(groups=groups)
    for typed, found in (("eta", ["zeta"]), ("says al", ["alpha"]), ("x", [])):
        for char in typed:
            nav.add_char(char)
        assert _shown(nav)[1:] == found
        if found:
            assert nav.toggle() == f"@pack/creatures/{found[0]}"
        for _ in typed:
            nav.backspace()
    # What was closed opens for what is found in it.
    nav.move(50)
    nav.collapse()
    nav.collapse()
    assert "alpha" not in _shown(nav)
    for char in "pack":
        nav.add_char(char)
    assert _shown(nav) == ["pack", "alpha", "zeta", "team"]


def test_an_empty_kt_offers_nothing():
    assert enumerate_runnables() == []
