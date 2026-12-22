"""Session files as releases wrote them that moved a creature's records on rename."""

import pytest

from kohakuterrarium.session.store import SessionStore


def manifest(*creatures):
    return {
        "creatures": [
            {"creature_id": cid, "name": name, "config_name": config}
            for cid, name, config in creatures
        ]
    }


def add_turn(store, name, turn, text, branch=1):
    common = {"turn_index": turn, "branch_id": branch}
    store.append_event(name, "user_input", {"content": text}, **common)
    store.append_event(name, "user_message", {"content": text}, **common)
    store.append_event(name, "processing_start", {}, **common)
    store.append_event(name, "assistant_message", {"content": f"re {text}"}, **common)
    store.append_event(name, "processing_end", {}, **common)


def said(store, name):
    return [e["content"] for e in store.get_events(name) if e["type"] == "user_message"]


@pytest.fixture
def saved(tmp_path):
    """Build a file from ``(name, turn, text[, branch])`` turns and close it."""

    def build(turns, *creatures, extra=None):
        path = tmp_path / f"s{len(list(tmp_path.iterdir()))}.kohakutr"
        store = SessionStore(path)
        store.init_meta("s", "agent", "", ".", [turns[0][0]])
        for name, *turn in turns:
            add_turn(store, name, *turn)
        store.meta["live_graph_manifest"] = manifest(*creatures)
        if extra is not None:
            extra(store)
        store.close(update_status=False)
        return path

    return build
