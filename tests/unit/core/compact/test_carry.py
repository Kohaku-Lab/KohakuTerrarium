"""Exact values of an earlier summary survive a new one that left them out."""

import time

import pytest

from kohakuterrarium.core.compact.carry import (
    CARRIED,
    carry_over,
    earlier_summary,
    exact_values,
    left_out,
)
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.llm.message import create_message

EARLIER = """### Current Goal
Read poppy-controller.txt, step 17-B

### Progress
- [DONE] Answered the flour valve's next service: **2027-07-01**.
- [DONE] Read `rye-motor.txt`.

### Files Modified
- src/bakery/oven.py (line 4711)

### Key Facts
- Flour valve budget: **4002 EUR**; its next service is **2027-07-01**.
- Reports begin with `PX-82`.
- Ask oswin.flour@example.org for access.

### Keywords
K-998877, flour
"""


@pytest.mark.parametrize(
    ("text", "values"),
    [
        ("serial **K12179**, 725 Nm on 2027-03-10", ["K12179", "725", "2027-03-10"]),
        ("run `make verify` in C:\\work\\kt", ["make verify", "C:\\work\\kt"]),
        ("see src/kt/a.py:12, not and/or.", ["src/kt/a.py:12"]),
        ("预算是4002欧元，版本4.13.8。", ["4002", "4.13.8"]),
        ("3 of 12 steps, e.g. the first", []),
        ("costs 4,002 EUR", ["4002"]),
        ("mail oswin@example.org", ["oswin@example.org"]),
    ],
)
def test_exact_values_are_numbers_codes_dates_paths_and_quoted_code(text, values):
    assert exact_values(text) == values


def test_only_facts_with_a_missing_value_are_left_out_once():
    summary = "### Key Facts\n- Reports begin with PX-82.\n- Budget 4,002 EUR"

    assert left_out(EARLIER, summary) == [
        "Flour valve budget: **4002 EUR**; its next service is **2027-07-01**.",
        "Ask oswin.flour@example.org for access.",
    ]


def test_the_heading_of_a_summary_message_is_no_fact():
    message = create_message(
        "assistant", "[Previous context summary (compact round 1207)]\n\nTorque 725 Nm"
    )
    earlier = earlier_summary([create_message("user", "K12179"), message])
    assert left_out(earlier, "nothing") == ["Torque 725 Nm"]


def test_part_of_a_longer_value_is_not_the_value():
    earlier = "### Key Facts\n- Torque 725 Nm\n- Firmware 4.13"
    assert left_out(earlier, "7250, K725, 725.5 and 4.13.8") == [
        "Torque 725 Nm",
        "Firmware 4.13",
    ]
    assert left_out(earlier, "扭矩是725，版本4.13。") == []


def test_the_list_says_that_newer_text_holds():
    carried = carry_over(
        "### Key Facts\n- Budget 4002 EUR", "- Budget now 4221 EUR", 500
    )
    assert (
        carried.index("4221") < carried.index("the newer holds") < carried.index("4002")
    )


def test_a_summary_with_every_value_stays_as_it_is():
    summary = "Valve 4002 EUR, 2027-07-01; PX-82; oswin.flour@example.org"
    assert carry_over(EARLIER, summary, 500) == summary
    assert carry_over("", summary, 500) == summary


def test_what_was_left_out_follows_the_summary_and_survives_the_next_one():
    first = carry_over(EARLIER, "### Key Facts\n- nothing much", 500)
    assert first.startswith("### Key Facts\n- nothing much\n\n" + CARRIED)
    assert "4002 EUR" in first and "oswin.flour@example.org" in first

    second = carry_over(first, "### Key Facts\n- still nothing", 500)
    assert "4002 EUR" in second and "oswin.flour@example.org" in second
    assert second.count(CARRIED) == 1


def test_the_list_keeps_to_its_budget_with_whole_facts():
    earlier = "### Key Facts\n" + "\n".join(
        f"- Part {number} has the serial number K{number}"
        for number in range(1000, 1400)
    )
    carried = carry_over(earlier, "Nothing.", 300)

    assert text_tokens(carried) <= 300 + text_tokens("Nothing.")
    lines = [line for line in carried.splitlines() if line.startswith("- Part")]
    assert lines[0] == "- Part 1000 has the serial number K1000"
    assert len(lines) > 10
    assert carry_over(earlier, "Nothing.", 20) == "Nothing."


def test_many_facts_in_one_line_are_carried_one_by_one():
    parts = [f"part number {n} has the torque {n} Nm" for n in range(500, 520)]
    earlier = "### Key Facts\n- Still relevant: " + "; ".join(parts)
    summary = "; ".join(parts[:-1])
    assert left_out(earlier, summary) == [parts[-1]]


def test_a_summary_of_any_shape_is_read_fast():
    start = time.perf_counter()
    left_out("### Key Facts\n- " + "a" * 200_000 + "\n- " + "1-" * 100_000, "x")
    assert time.perf_counter() - start < 2
