"""Compare a store's namespaces with its key list, and forbid reading that list."""

from kohakuterrarium.session.readonly import view as view_module
from kohakuterrarium.session.store.events import append, read
from kohakuterrarium.session.store.events.discovery import discover_namespaces
from kohakuterrarium.session.vault.io import key_text, scan_keys


def listed_namespaces(store) -> list[str]:
    """The namespaces as the complete list of event keys gives them."""
    store.flush()
    return discover_namespaces(map(key_text, scan_keys(store.events)))


def no_key_list(monkeypatch) -> None:
    """Fail every listing of event keys by a store or a read view."""

    def refuse(*_args, **_kwargs):
        raise AssertionError("the event keys were listed")

    monkeypatch.setattr(append, "scan_keys", refuse)
    monkeypatch.setattr(read, "scan_keys", refuse)
    monkeypatch.setattr(view_module.SessionReadView, "_event_keys", refuse)
