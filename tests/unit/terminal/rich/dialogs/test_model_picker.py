"""The list of models of the rich terminal: how the options of a model are chosen."""

import pytest
from rich.text import Text

from kohakuterrarium.terminal.rich.dialogs.model_picker import ModelPicker

LEVELS = {"reasoning": {"low": {}, "high": {}, "max": {}}}


def _picker(**more):
    entry = {"name": "m", "provider": "p", "model": "m", "variation_groups": LEVELS}
    picker = ModelPicker(lambda: [{**entry, **more}], lambda _: None)
    picker.open()
    return picker


@pytest.mark.parametrize(
    "of_the_preset, shown, went_through",
    [
        ({}, "reasoning=default", ["=low", "=high", "=max", "", "=low"]),
        ({"reasoning": "high"}, "reasoning=high", ["=max", "=low", "=high"]),
    ],
)
def test_levels_go_from_least_to_most_and_back_to_what_the_model_does(
    of_the_preset, shown, went_through
):
    picker = _picker(selected_variations=of_the_preset)
    assert f"[{shown}]" in Text.from_ansi(picker.render(100)).plain
    seen = []
    for _ in went_through:
        picker.handle_key("right")
        seen.append(picker.current_selector().removeprefix("p/m").removeprefix("@"))
    assert seen == [one and f"reasoning{one}" for one in went_through]
