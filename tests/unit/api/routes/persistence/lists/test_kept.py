"""``api/routes/persistence/lists/kept.py``: which rows of the list are a Gem's own."""

import json
import math

import pytest

from kohakuterrarium.api.routes.persistence.lists.kept import kept_names
from kohakuterrarium.api.routes.persistence.saved import _list_via_index
from kohakuterrarium.session.files import session_key
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.live import tracking
from kohakuterrarium.utils.file.look import file_key
from kohakuterrarium.utils.timing.found_at import reading

from tests.helpers.sessions.old_sessions import OLD_FORMAT

RUBY = {"kind": "gem", "id": "ruby"}


@pytest.fixture
def save(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(tracking, "_kept", {})

    def _save(folder, name, *, gem=False, version=None):
        path = tmp_path / folder / f"{name}.kohakutr"
        noted = str(path)
        if version == FORMAT_VERSION:
            path = path.with_name(f"{path.name}-v{version}")
        path.parent.mkdir(exist_ok=True)
        store = SessionStore(path)
        store.init_meta(name, "agent", "", str(tmp_path), ["jewel"])
        store.meta["format_version"] = version or FORMAT_VERSION
        if gem:
            store.meta["started_by"] = RUBY
        store.close()
        if gem:
            tracking.keep(noted, RUBY)
        return path.parent

    yield _save
    close_session_index()


def _rows(*folders):
    page = _list_via_index(
        search="",
        sort="name",
        order="asc",
        status=None,
        config_type=None,
        node_id=None,
        limit=20,
        offset=0,
        refresh=True,
        full_rescan=False,
        listed=[(folder, None) for folder in folders],
    )
    return page["sessions"]


def _keepers(*folders):
    return {row["name"]: row["kept_by"] for row in _rows(*folders)}


def test_a_session_names_its_gems_as_it_is_called_now(tmp_path, save):
    """The file keeps the name of the day on which the session was started."""
    folder = save("own", "work")
    store = SessionStore(folder / f"work.kohakutr-v{FORMAT_VERSION}")
    store.meta["started_by"] = {**RUBY, "name": "Ruby"}
    store.close()
    gem = tmp_path / "gems" / "ruby" / "gem.json"
    gem.parent.mkdir(parents=True)
    for now, former in (("Ruby", []), ("Carnelian", ["Ruby"])):
        about = {"id": "ruby", "name": now, "state": {"former_names": former}}
        gem.write_text(json.dumps(about), encoding="utf-8")
        assert [row["started_by"] for row in _rows(folder)] == [now]


def test_a_name_in_two_folders_means_the_first_one(save):
    own = save("own", "same")
    shared = save("shared", "same", gem=True)
    save("shared", "gem", gem=True)
    assert _keepers(own, shared) == {"same": None, "gem": RUBY}
    assert _keepers(shared, own) == {"same": RUBY, "gem": RUBY}
    assert _keepers(shared) == {"same": RUBY, "gem": RUBY}


def test_the_file_in_use_says_who_keeps_a_converted_session(save):
    folder = save("own", "alone", gem=True, version=OLD_FORMAT)
    save("own", "alone", gem=True, version=FORMAT_VERSION)
    save("own", "joined", gem=True, version=OLD_FORMAT)
    save("own", "joined", version=FORMAT_VERSION)
    assert _keepers(folder) == {"alone": RUBY, "joined": None}


def test_a_kept_file_is_opened_again_only_when_it_changed(save, monkeypatch):
    folder = save("own", "gem", gem=True)
    path = folder / "gem.kohakutr"
    opened = []
    real = SessionReadView.__init__

    def counted(self, *args, **kwargs):
        opened.append(args)
        real(self, *args, **kwargs)

    monkeypatch.setattr(SessionReadView, "__init__", counted)
    assert kept_names(folder, but={file_key(path)}) == {}
    assert opened == []
    assert kept_names(folder) == kept_names(folder) == {"gem": RUBY}
    assert len(opened) == 1
    store = SessionStore(path)
    store.meta["started_by"] = {"kind": "user"}
    store.close()
    assert kept_names(folder) == {"gem": None} or kept_names(folder) == {}
    assert len(opened) == 2


def test_a_kept_session_that_goes_on_in_a_new_file_is_read_again(save):
    folder = save("own", "gem", gem=True, version=OLD_FORMAT)
    assert kept_names(folder) == {"gem": RUBY}
    assert kept_names(folder, but={session_key(folder / "gem.kohakutr-v4")}) == {}
    save("own", "gem", version=FORMAT_VERSION)
    assert kept_names(folder) == {}, "in its new file it was joined with the user's"


def test_a_kept_file_that_somebody_holds_is_looked_at_again(save, monkeypatch):
    folder = save("own", "gem", gem=True)
    tracking.keep(str(folder / "to_come.kohakutr"), RUBY)
    real, held = SessionReadView.__init__, True

    def open_if_free(self, *args, **kwargs):
        if held:
            raise OSError("database is locked")
        real(self, *args, **kwargs)

    monkeypatch.setattr(SessionReadView, "__init__", open_if_free)
    seen = []
    for held in (True, False):
        with reading() as this:
            names = kept_names(folder)
        assert names == {"gem": RUBY, "to_come": RUBY}
        seen.append(this.again_at < math.inf)
    assert seen == [True, False]
