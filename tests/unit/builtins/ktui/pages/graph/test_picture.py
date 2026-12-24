"""Unit tests for :mod:`kohakuterrarium.builtins.ktui.pages.graph.picture`."""

import time
from types import SimpleNamespace

from kohakuterrarium.builtins.ktui.pages.graph.picture import (
    columns,
    legend,
    rows,
)
from kohakuterrarium.builtins.ktui.pages.graph.team import Spot, read
from kohakuterrarium.builtins.ktui.view_state import Job
from tests.unit.builtins.ktui.pages.graph.shell import entry, shell


def _shell(**kwargs):
    return shell(
        entry("a"),
        entry("root", privileged=True),
        entry("b"),
        send_edges={"a": {"tasks"}, "b": {"tasks"}},
        listen_edges={"b": {"tasks"}, "root": {"tasks"}},
        **kwargs,
    )


def test_the_marks_say_who_sends_who_listens_and_who_messages_whom():
    drawn = {r["value"]: r for r in rows(read(_shell()), Spot("channel:tasks", "a"))}
    assert drawn["channel:tasks"]["cells"] == {"a": "●", "root": "○", "b": "◉"}
    assert drawn["channel:review"]["cells"] == {}
    assert drawn["direct:root"]["cells"] == {"a": "◀", "root": "■", "b": "▶"}
    assert not any(r.get("tone") for r in drawn.values())


def test_on_a_creature_what_it_has_no_part_in_steps_back():
    drawn = {r["value"]: r.get("tone") for r in rows(read(_shell()), Spot(None, "a"))}
    assert drawn == {
        "channel:review": "faint",
        "channel:tasks": None,
        "direct:root": None,
    }


def test_the_legend_explains_only_what_is_drawn():
    assert "messages directly" in legend(read(_shell()))
    assert "messages directly" not in legend(read(shell(entry("a"), entry("b"))))


def test_a_column_says_what_its_creature_does():
    here = shell(
        entry("asks"),
        entry("works", busy=True),
        entry("off", running=False),
        entry("i"),
    )
    asks, works = here.entries["asks"], here.entries["works"]
    here.interactions.items.append(SimpleNamespace(view=asks.view))
    works.view.jobs["1"] = Job(job_id="1", name="bash", kind="tool")
    here.entries["i"].view.usage.max_context = 200
    here.entries["i"].view.usage.last_prompt = 50
    drawn = [(c["icon"], c["detail"]) for c in columns(here, read(here))]
    assert drawn == [
        ("!", "needs you\nctx —"),
        ("⚙", "bash 0:00\nctx —"),
        ("○", "stopped\nctx —"),
        ("●", "idle\nctx 25%"),
    ]


def test_an_agent_outside_kt_has_a_mark_and_a_state_of_its_own():
    away = {
        "waiting": False,
        "deaf_since": time.mktime((2026, 1, 5, 9, 7, 0, 0, 0, -1)),
    }
    here = shell(
        entry("claude", guest={"waiting": True, "last_seen": 0}),
        entry("codex", guest=away, running=False),
    )
    drawn = [(c["icon"], c["detail"]) for c in columns(here, read(here))]
    assert drawn == [
        ("◇", "waits for messages\noutside KT"),
        ("◇", "not listening since 2026-01-05 09:07\noutside KT"),
    ]
