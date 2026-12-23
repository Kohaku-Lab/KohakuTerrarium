"""Unit tests for :mod:`kohakuterrarium.core.slips.model`."""

from dataclasses import replace

from kohakuterrarium.core.slips.model import Slip, slip_from_info


def test_a_slip_comes_back_from_its_message_and_from_its_event():
    slip = Slip("text", "a", "k", in_summary=True, meta={"n": 1}, pair=(2, 1), back=2)
    bare = replace(slip, pair=None)
    assert slip_from_info("text", slip.info()) == bare
    assert slip_from_info("text", slip.payload()) == bare


def test_the_event_keeps_the_text_out_of_the_searched_fields():
    payload = Slip("only for the model", "memory").payload()
    assert payload["slip_text"] == "only for the model"
    assert not {"content", "output", "text"} & payload.keys()


def test_damaged_info_gives_an_empty_slip():
    slip = slip_from_info("t", {"meta": "broken", "back": "x"})
    assert (slip.source, slip.key, slip.in_summary, slip.meta) == ("", None, False, {})
    assert slip.id and slip.back is None
