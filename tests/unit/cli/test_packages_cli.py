"""Unit tests for the output of the package commands (``kt install``, ``kt info``)."""

from kohakuterrarium.cli import packages as packages_cli
from kohakuterrarium.packages import locations
from tests.unit.cli.documented.grammar import problem


def test_install_names_commands_that_exist(monkeypatch, capsys):
    monkeypatch.setattr(packages_cli, "install_package_op", lambda *a, **k: "demo")
    assert packages_cli.install_cli("./demo") == 0
    shown = [
        line.strip().removeprefix("kt ")
        for line in capsys.readouterr().out.splitlines()
        if line.strip().startswith("kt ")
    ]
    assert any("@demo/terrariums/" in line for line in shown)
    assert [problem("kt", line, complete=True) for line in shown] == [""] * len(shown)


def test_install_and_update_say_when_the_author_has_not_tried_it(monkeypatch, capsys):
    monkeypatch.setattr(packages_cli, "install_package_op", lambda *a, **k: "demo")
    monkeypatch.setattr(packages_cli, "untried_note", lambda name: f"untried {name}")
    assert packages_cli.install_cli("@demo") == 0
    assert "untried demo" in capsys.readouterr().out


def test_info_takes_a_package_reference(monkeypatch, tmp_path, capsys):
    creature = tmp_path / "source" / "creatures" / "alice"
    creature.mkdir(parents=True)
    (creature / "config.yaml").write_text("name: alice\ndescription: helps\n")
    installed = tmp_path / "packages"
    installed.mkdir()
    monkeypatch.setattr(locations, "PACKAGES_DIR", installed)
    locations.write_link("demo", tmp_path / "source")

    assert packages_cli.show_agent_info_cli("@demo/creatures/alice") == 0
    assert "Agent: alice" in capsys.readouterr().out

    assert packages_cli.show_agent_info_cli("@absent/creatures/alice") == 1
    assert "absent" in capsys.readouterr().out
