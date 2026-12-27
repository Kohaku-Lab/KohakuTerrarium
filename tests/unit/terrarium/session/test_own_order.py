import pytest

from kohakuterrarium.terrarium.session.own_order import in_order, order_now


def _creature(name: str, *before: str) -> dict:
    return {"creature_id": name, "former_ids": list(before)}


def _channel(name: str, *before: str) -> dict:
    return {"name": name, "former_names": list(before)}


@pytest.mark.parametrize(
    ("order", "rows", "shown", "kept"),
    [
        ([], "abc", "abc", ""),
        (["c", "a", "b"], "abc", "cab", "cab"),
        # Who came since stands at the end, who is gone leaves no gap.
        (["c", "x", "a"], "abdc", "cabd", "ca"),
    ],
)
def test_an_order_and_who_is_there(order, rows, shown, kept):
    assert in_order(rows, order, lambda name: [name]) == [*shown]
    now = order_now({"creatures": order}, map(_creature, rows), [])
    assert now == {"creatures": [*kept], "channels": []}


def test_who_has_another_name_since_keeps_its_place():
    order = {"creatures": ["b", "a"], "channels": ["news", "work"]}
    creatures = [_creature("a2", "a"), _creature("b3", "b", "b2")]
    # A new channel took a name that another one had.
    channels = [_channel("log", "work", "news"), _channel("news"), _channel("new")]
    assert order_now(order, creatures, channels) == {
        "creatures": ["b3", "a2"],
        "channels": ["news", "log"],
    }
