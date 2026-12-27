"""Unit tests for :mod:`kohakuterrarium.terrarium.config`."""

import pytest
import yaml

from kohakuterrarium.errors import PackageNotInstalledError
from kohakuterrarium.packages import locations as loc_mod
from kohakuterrarium.terrarium.config import load_terrarium_config

# ── _parse_creature ──────────────────────────────────────────────


def _written(folder, text):
    (folder / "terrarium.yaml").write_text(text, encoding="utf-8")
    return load_terrarium_config(folder)


def test_the_short_and_the_older_forms(tmp_path):
    """No ``terrarium:`` around it, a text for a channel, ``config`` for the base."""
    team = _written(
        tmp_path,
        "name: direct\n"
        "channels: {a: {type: broadcast, description: shared}, b: who does what, c: }\n"
        "creatures:\n"
        "  - {name: x, config: ./other, privileged: true}\n"
        "  - {name: y, base_config: z}\n",
    )
    assert team.name == "direct"
    assert [(c.name, c.channel_type, c.description) for c in team.channels] == [
        ("a", "broadcast", "shared"),
        ("b", "queue", "who does what"),
        ("c", "queue", ""),
    ]
    x, y = team.creatures
    assert (x.is_privileged, y.is_privileged) == (True, False)
    assert x.config_data["base_config"] == "./other"
    assert not {"config", "privileged"} & set(x.config_data)
    assert _written(tmp_path, "").name == "terrarium"


@pytest.mark.parametrize(
    ("member", "reason"),
    [
        ("{base_config: x}", "missing 'name'"),
        ("{name: a, privileged: 'yes'}", "privileged must be true or false"),
    ],
)
def test_a_member_that_says_too_little_or_nonsense(tmp_path, member, reason):
    with pytest.raises(ValueError, match=reason):
        _written(tmp_path, f"creatures: [{member}]")


# ── load_terrarium_config ────────────────────────────────────────


class TestLoadTerrariumConfig:

    def test_environment_fills_the_fields_of_the_recipe(self, tmp_path, monkeypatch):
        monkeypatch.setenv("TEAM_ROOM", "talk")
        path = tmp_path / "terrarium.yaml"
        path.write_text(
            "name: ${TEAM:crew}\nchannels: {talk: {description: '${TEAM_ROOM}'}}\n"
            "creatures:\n  - name: ${WHO:ada}\n    channels: {listen: ['${TEAM_ROOM}']}\n"
            "    output_log: ${LOG:false}\n    privileged: ${LEADS:true}\n"
            "root: {system_prompt: '${LEFT}', output_log: '${LOG:true}', "
            "output_log_size: 3}\n"
        )
        cfg = load_terrarium_config(path)
        assert (cfg.name, cfg.channels[0].description) == ("crew", "talk")
        [member] = cfg.creatures
        assert (member.name, member.listen_channels) == ("ada", ["talk"])
        assert (member.output_log, member.is_privileged) == (False, True)
        assert (cfg.root.output_log, cfg.root.output_log_size) == (True, 3)
        # The rest is an agent config, which fills its variables itself.
        assert cfg.root.config_data == {"system_prompt": "${LEFT}"}

    def test_loads_from_package_ref(self, tmp_path, monkeypatch):
        # @pkg refs resolve at the loader chokepoint (E1).
        pkg = tmp_path / "packages" / "biome"
        terr = pkg / "terrariums" / "team"
        terr.mkdir(parents=True)
        (terr / "terrarium.yaml").write_text(yaml.safe_dump({"name": "team"}))
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "packages")
        cfg = load_terrarium_config("@biome/terrariums/team")
        assert cfg.name == "team"

    def test_package_ref_uninstalled_raises_typed(self, tmp_path, monkeypatch):
        monkeypatch.setattr(loc_mod, "PACKAGES_DIR", tmp_path / "none")
        with pytest.raises(PackageNotInstalledError):
            load_terrarium_config("@ghost/terrariums/x")
