"""Sessions in the format before the current one, as an older KT has left them."""

from typing import Any

from kohakuterrarium.session.store import SessionStore

OLD_FORMAT = 3


def start_in_old_format(monkeypatch: Any) -> None:
    """New sessions get the old format until the end of the test.

    A session that is resumed goes on in the current format, in a file beside it.
    """
    init_meta = SessionStore.init_meta

    def old(self: SessionStore, *args: Any, **kwargs: Any) -> None:
        if self.meta.get("format_version") is None:
            self.meta["format_version"] = OLD_FORMAT
        init_meta(self, *args, **kwargs)

    monkeypatch.setattr(SessionStore, "init_meta", old)
