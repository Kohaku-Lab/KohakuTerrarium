"""``api/routes/persistence/kept.py``: which rows of the list are a Gem's own."""

import pytest

from kohakuterrarium.api.routes.persistence.kept import kept_names
from kohakuterrarium.api.routes.persistence.saved import _list_via_index
from kohakuterrarium.session.readonly.view import SessionReadView
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.live import tracking
from kohakuterrarium.utils.file.look import file_key

RUBY = {"kind": "gem", "id": "ruby"}


@pytest.fixture
def save(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(tracking, "_kept", {})

    def _save(folder, name, *, gem=False):
        path = tmp_path / folder / f"{name}.kohakutr"
        path.parent.mkdir(exist_ok=True)
        store = SessionStore(path)
        store.init_meta(name, "agent", "", str(tmp_path), ["jewel"])
        if gem:
            store.meta["started_by"] = RUBY
        store.close()
        if gem:
            tracking.keep(str(path), RUBY)
        return path.parent

    yield _save
    close_session_index()


def _keepers(*folders):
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
    return {row["name"]: row["kept_by"] for row in page["sessions"]}


def test_a_name_in_two_folders_means_the_first_one(save):
    own = save("own", "same")
    shared = save("shared", "same", gem=True)
    save("shared", "gem", gem=True)
    assert _keepers(own, shared) == {"same": None, "gem": RUBY}
    assert _keepers(shared, own) == {"same": RUBY, "gem": RUBY}
    assert _keepers(shared) == {"same": RUBY, "gem": RUBY}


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
