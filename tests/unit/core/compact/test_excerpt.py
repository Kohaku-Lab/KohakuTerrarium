"""A long tool result is shortened to what a summary can use of it."""

import time

from kohakuterrarium.core.compact.excerpt import excerpt


def _log(lines: int = 200, **changes: str) -> str:
    parts = ("poppy", "malt", "rye", "flour")
    rows = [
        f"06:{n % 60:02} oven {n % 40} {parts[n % 4]} level {n / 7:.2f} ok"
        for n in range(lines)
    ]
    for at, row in changes.items():
        rows[int(at[1:])] = row
    return "\n".join(rows)


def test_a_short_text_stays_as_it_is():
    assert excerpt("one\ntwo", 500) == "one\ntwo"


def test_a_repetitive_text_shows_its_unusual_lines_in_order():
    text = _log(
        r40="08:10 correction: torque of the malt motor is now 737 Nm",
        r150="Traceback (most recent call last):",
        r151="ValueError: 4711",
    )
    short = excerpt(text, 500)
    lines = short.splitlines()
    assert lines[0] == text.splitlines()[0]
    assert "737 Nm" in short and "ValueError: 4711" in short
    assert short.index("737") < short.index("Traceback") < short.index("4711")
    assert len(short) < 500
    assert f"200 lines, {len(text)} chars" in lines[-1]


def test_unusual_lines_have_room_for_twice_the_limit_and_no_more():
    changes = {f"r{n}": f"error{n}x broke part number {n}" for n in range(1, 199, 25)}
    assert all(f"number {n}" in excerpt(_log(**changes), 200) for n in (1, 101, 176))

    long = {f"r{n}": f"failure {'x' * 90} {n}" for n in range(60, 69)}
    short = excerpt(_log(**long), 200)
    assert "failure" in short and len(short) < 550


def test_a_text_without_a_pattern_shows_its_beginning_and_its_end():
    text = "\n".join(
        f"def name{n}_{'abcdefgh'[n % 8] * n}(): pass" for n in range(1, 90)
    )
    short = excerpt(text + "\nLAST LINE", 300)
    assert short.startswith("def name1_") and "LAST LINE" in short
    assert f"({len(text) + 10} chars total)" in short
    assert len(short) < 400


def test_common_lines_of_many_forms_are_no_pattern():
    dots = ["." * n + "s" + "." * (70 - n) + f" [{n:3}%]" for n in range(60)]
    text = "\n".join([*dots, "== warnings summary ==", "59 passed, 1 failed"])
    short = excerpt(text, 500)
    assert "differ from the rest" not in short
    assert short.startswith(dots[0]) and "59 passed, 1 failed" in short


def test_a_log_of_three_kinds_of_lines_is_a_pattern():
    kinds = ("INFO job {0} done in {0} ms", "DEBUG hit key=user:{0}", "GET /health {0}")
    rows = [kinds[n % 3].format(n) for n in range(300)]
    rows[222] = "ERROR worker lost its lease"
    assert "ERROR worker lost its lease" in excerpt("\n".join(rows), 500)


def test_one_endless_line_is_cut_too():
    short = excerpt("a" * 100_000, 500)
    assert len(short) < 600 and "(100000 chars total)" in short


def test_a_long_text_is_read_fast():
    text = _log(100_000)
    start = time.perf_counter()
    assert len(excerpt(text, 500)) < 600
    assert time.perf_counter() - start < 3
