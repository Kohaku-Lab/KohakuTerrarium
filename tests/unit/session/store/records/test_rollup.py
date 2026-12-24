"""The summary row of every turn, by agent and in the order of the turns."""


def test_the_summaries_of_an_agent_come_in_the_order_of_its_turns(store):
    given = {"tokens_in": 1}
    for turn in (2, 0, 11, 1):
        store.save_turn_rollup("alpha", turn, given)
    store.save_turn_rollup("alphabet", 0, {"tokens_in": 9, "cost_usd": 1.25})
    assert given == {"tokens_in": 1}
    rows = store.list_turn_rollups("alpha")
    assert [row["turn_index"] for row in rows] == [0, 1, 2, 11]
    assert rows[0] == {**given, "agent": "alpha", "turn_index": 0, "cost_usd": None}
    assert store.get_turn_rollup("alpha", 11) == rows[-1]
    assert store.get_turn_rollup("alphabet", 0)["cost_usd"] == 1.25
    assert store.get_turn_rollup("alpha", 3) is None
    assert store.list_turn_rollups("beta") == []


def test_a_row_that_cannot_be_read_costs_only_itself(open_store, damage):
    store = open_store()
    for turn in range(4):
        store.save_turn_rollup("a", turn, {})
    keys = [key.decode() for key in store.turn_rollup.keys()]
    store.turn_rollup[keys[2]] = ["no", "summary"]
    store.close()
    damage(store.path, "turn_rollup", keys[1])
    store = open_store()
    assert [row["turn_index"] for row in store.list_turn_rollups("a")] == [0, 3]
    assert store.get_turn_rollup("a", 2) is None
