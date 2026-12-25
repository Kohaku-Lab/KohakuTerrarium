"""Which packages KT recommends, to whom, and until when."""

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.packages import bundled
from kohakuterrarium.packages.locations import _packages_dir
from kohakuterrarium.studio.setup import offers


@pytest.fixture(autouse=True)
def computer(monkeypatch, tmp_path):
    """No program on PATH and nothing that came with KT."""
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setattr(bundled, "BUNDLE", tmp_path / "bundle")
    return tmp_path


def _names(**user) -> list[str]:
    return [offer.package for offer in offers.waiting(**user)]


def test_what_is_put_away_stays_away_for_that_account_only(monkeypatch):
    found = {"claude": "/bin/claude"}
    monkeypatch.setattr(offers.shutil, "which", found.get)
    assert _names(user_id=1) == ["kt-biome", "kt-claude-code"]
    offers.put_away("kt-biome", user_id=1)
    assert _names(user_id=1) == ["kt-claude-code"]
    assert _names(user_id=2) == ["kt-biome", "kt-claude-code"]
    with pytest.raises(InvalidRequestError):
        offers.put_away("kt-unknown", user_id=1)


def test_an_installed_package_is_not_mentioned():
    folder = _packages_dir() / "kt-biome"
    folder.mkdir(parents=True)
    (folder / "kohaku.yaml").write_text("name: kt-biome\nversion: 1.0.0\n")
    assert _names() == []
    assert offers.STARTER_OFFER.view("en")["state"] == "installed"


def test_a_phone_is_not_told_of_programs_it_cannot_run(monkeypatch):
    monkeypatch.setattr(offers.shutil, "which", lambda name: f"/bin/{name}")
    monkeypatch.setenv("KT_PROFILE", "mobile")
    assert _names() == ["kt-biome"]
