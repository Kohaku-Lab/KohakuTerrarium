"""Unit tests for :mod:`kohakuterrarium.terrarium.multi_node.names`."""

from types import SimpleNamespace

from kohakuterrarium.terrarium.multi_node.names import places


def test_a_machine_may_join_while_a_thread_reads_which_creatures_run():
    near, far = ("g1", "w1", "near"), ("g2", "w2", "far")
    cache = {"near": {near}, "assistant": {near}}
    found = places(SimpleNamespace(_creature_name_cache=cache))
    seen = {next(found)}
    cache["far"] = {far}
    cache["near"].add(far)
    assert seen | set(found) == {near}
