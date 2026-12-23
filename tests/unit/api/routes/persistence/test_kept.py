"""``api/routes/persistence/kept.py``: which rows of the list are a Gem's own."""

import pytest

from kohakuterrarium.api.routes.persistence.saved import _list_via_index
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.store.lifecycle.version import FORMAT_VERSION
from kohakuterrarium.studio.persistence.session_index import close_session_index
from kohakuterrarium.studio.sessions.live import tracking

from tests.helpers.old_sessions import OLD_FORMAT

RUBY = {"kind": "gem", "id": "ruby"}


@pytest.fixture
def save(tmp_path, monkeypatch):
    monkeypatch.setenv("KT_CONFIG_DIR", str(tmp_path / "config"))
    monkeypatch.setattr(tracking, "_kept", {})

    def _save(folder, name, *, gem=False, version=None):
        path = tmp_path / folder / f"{name}.kohakutr"
        noted = str(path)
        if version == FORMAT_VERSION:
            path = path.with_name(f"{path.name}.v{version}")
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


def test_the_file_in_use_says_who_keeps_a_converted_session(save):
    folder = save("own", "alone", gem=True, version=OLD_FORMAT)
    save("own", "alone", gem=True, version=FORMAT_VERSION)
    save("own", "joined", gem=True, version=OLD_FORMAT)
    save("own", "joined", version=FORMAT_VERSION)
    assert _keepers(folder) == {"alone": RUBY, "joined": None}
