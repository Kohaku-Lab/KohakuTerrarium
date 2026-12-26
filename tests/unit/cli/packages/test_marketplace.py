"""``kt marketplace``: sources, search and one package, against a marketplace that answers."""

import json
from datetime import datetime

import pytest

from kohakuterrarium.cli import main
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.utils.config_dir import config_path
from tests.helpers.packages.market import offers

BIOME = {
    "name": "kt-biome",
    "repo": "https://example.test/kt-biome",
    "description": "Creatures to begin with",
    "tags": ["creatures", "official"],
    "author": "somebody",
    "versions": [{"tag": "v1.0.0", "notes": "first"}, {"tag": "v0.9.0"}],
}


@pytest.fixture
def kt(monkeypatch, capsys):
    def run(*words) -> tuple[int, str]:
        monkeypatch.setattr("sys.argv", ["kt", "marketplace", *words])
        code = main()
        said = capsys.readouterr()
        return code, said.out + said.err

    return run


def test_sources_are_added_searched_and_removed(kt, tmp_path):
    default = marketplace.DEFAULT_SOURCE_URL
    assert default in kt()[1]
    assert kt("refresh")[0] == 1
    with offers(tmp_path, [BIOME, {**BIOME, "name": "other"}]) as address:
        assert kt("add", address, "--alias", "ex")[0] == 0
        assert kt("add", address)[0] == 1
        assert kt("remove", "default")[0] == 0
        listed = kt("list")[1]
        assert "[ex]" in listed and address in listed

        code, said = kt("refresh")
        assert (code, said) == (0, "Refreshed. Packages in all sources: 2\n")
        code, found = kt("search", "biome")
        assert code == 0 and "v1.0.0" in found and "kt install @kt-biome" in found
        [entry] = json.loads(kt("search", "kt-biome", "--json")[1])
        assert (entry["name"], entry["tags"]) == ("kt-biome", BIOME["tags"])
        assert [version["tag"] for version in entry["versions"]] == ["v1.0.0", "v0.9.0"]
        code, nothing = kt("search", "zebra")
        assert code == 0 and "kt install" not in nothing

        shown = kt("info", "kt-biome")[1]
        assert "v1.0.0" in shown and kt("info", "@kt-biome")[1] == shown
        # The command it names must not find the same name in another source.
        assert "kt install @ex/kt-biome" in kt("info", "@ex/kt-biome")[1]
        code, said = kt("info", "ghost")
        assert code == 1 and "ghost" in said
    # Nobody answers there any more: what it said last is still found.
    assert "kt-biome" in kt("search")[1]
    # A refresh then does not pass for one, and tells how old the stored list is.
    store = config_path() / "marketplace" / "cache.json"
    kept = json.loads(store.read_text(encoding="utf-8"))
    kept["sources"][address]["fetched_at"] = datetime(2026, 1, 2, 3, 4).timestamp()
    store.write_text(json.dumps(kept), encoding="utf-8")
    code, said = kt("refresh")
    assert code == 0 and "Refreshed" not in said
    assert "ex did not answer" in said and "2026-01-02 03:04" in said
    assert "in stored lists: 2" in said

    assert kt("remove", "ex")[0] == 0 and kt("remove", "ex")[0] == 1
    assert kt("reset")[0] == 0
    assert default in kt("list")[1] and address not in kt("list")[1]
