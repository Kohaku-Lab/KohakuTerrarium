"""Unit tests for the output of the package commands (``kt install``, ``kt info``)."""

import json

import pytest

from kohakuterrarium.cli.packages import packages as packages_cli
from kohakuterrarium.packages import locations
from kohakuterrarium.studio.catalog.packages.packages import Installed
from tests.unit.cli.documented.grammar import problem


@pytest.mark.parametrize(
    ("holds", "starts"),
    [
        (
            {
                "creatures": [{"name": "a", "path": "creatures/a"}, {"name": "b"}],
                "terrariums": [{"name": "team"}],
            },
            ["ui @demo/creatures/a", "ui @demo/terrariums/team"],
        ),
        ({"plugins": [{"name": "p", "module": "m", "class": "P"}]}, []),
    ],
    ids=["creatures and terrariums", "a plugin only"],
)
def test_install_names_what_the_package_has(
    holds, starts, monkeypatch, tmp_path, capsys
):
    source = tmp_path / "demo"
    source.mkdir()
    # JSON is YAML as well.
    manifest = json.dumps({"name": "demo", "version": "1.0.0", **holds})
    (source / "kohaku.yaml").write_text(manifest, encoding="utf-8")
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path / "packages")

    assert packages_cli.install_cli(str(source)) == 0
    shown = [
        line.strip().removeprefix("kt ")
        for line in capsys.readouterr().out.splitlines()
        if line.strip().startswith("kt ")
    ]
    assert shown == starts
    assert [problem("kt", line, complete=True) for line in shown] == [""] * len(shown)


def test_install_and_update_say_when_the_author_has_not_tried_it(
    monkeypatch, tmp_path, capsys
):
    (tmp_path / "demo" / "creatures").mkdir(parents=True)
    monkeypatch.setattr(locations, "PACKAGES_DIR", tmp_path)
    done = Installed("demo", ["untried demo"])
    monkeypatch.setattr(packages_cli, "install_and_tell", lambda *a, **k: done)
    assert packages_cli.install_cli("@demo") == 0
    assert "untried demo" in capsys.readouterr().out


def test_info_takes_a_package_reference(monkeypatch, tmp_path, capsys):
    creature = tmp_path / "source" / "creatures" / "alice"
    creature.mkdir(parents=True)
    (creature / "config.yaml").write_text(
        "name: alice\ndescription: helps\nplugins: [{name: order_limit}]\n"
    )
    installed = tmp_path / "packages"
    installed.mkdir()
    monkeypatch.setattr(locations, "PACKAGES_DIR", installed)
    locations.write_link("demo", tmp_path / "source")

    assert packages_cli.show_agent_info_cli("@demo/creatures/alice") == 0
    out = capsys.readouterr().out
    assert out.startswith("alice\n") and "description: helps" in out
    assert "order_limit" in out

    assert packages_cli.show_agent_info_cli("@absent/creatures/alice") == 1
    assert "absent" in capsys.readouterr().out
