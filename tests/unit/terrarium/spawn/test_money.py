"""Unit tests for :mod:`kohakuterrarium.terrarium.spawn.money`."""

import pytest

from kohakuterrarium.llm.cost import no_cost, paid_usd
from kohakuterrarium.terrarium.spawn.money import Spender, Team
from tests.helpers.machines.two_workers import team_of_two, two_workers


def _team(*rows) -> Team:
    """Members of (id, creator, dollars), and whose bud; one in capitals is privileged."""
    limits = {"ANN": {"hard": 5.0, "soft": 4.0}}
    return Team(
        {
            cid: Spender(
                cid,
                cid,
                parent,
                cid.isupper(),
                cost={**no_cost(), "cost_usd": dollars},
                limit=limits.get(cid),
                former_ids=(f"old-{cid}",),
                of="".join(of),
            )
            for cid, parent, dollars, *of in rows
        }
    )


@pytest.mark.parametrize(
    ("rows", "below", "is_spent"),
    [
        ([("ANN", None, 5)], 0, True),
        ([("ANN", None, 4)], 0, False),
        ([("ANN", None, 2), ("ben", "ANN", 1), ("cid", "ben", 2)], 3, True),
        # One the user added has a count of its own, and so has what it spawned.
        ([("ANN", None, 2), ("BOB", "ANN", 9), ("dan", "BOB", 9)], 0, False),
        # A bud counts for its original, also a privileged one, and once.
        ([("ANN", None, 2), ("ANN_2", None, 2, "ANN"), ("eve", "ANN_2", 1)], 3, True),
        ([("ANN", None, 2), ("ben", "ANN", 1), ("ben_2", "ANN", 1, "ben")], 2, False),
        # Its original is gone.
        ([("ANN", None, 2), ("BOB_2", None, 9, "BOB")], 0, False),
        # A creator is known by the id of an earlier run too.
        ([("ANN", None, 2), ("ben", "old-ANN", 3)], 3, True),
        # Whoever made whom may be damaged in a file; it must end all the same.
        ([("ANN", None, 2), ("ben", "cid", 9), ("cid", "ben", 9)], 0, False),
    ],
)
def test_whose_dollars_count_for_a_limit(rows, below, is_spent):
    team = _team(*rows)
    ann = team.members["ANN"]
    assert paid_usd(team.cost_below(ann)) == below
    assert team.is_spent(ann) is is_spent


@pytest.mark.timeout(60)
async def test_a_machine_has_no_word_in_the_money_of_another_team():
    """The host must not hand on what a worker says of a creature it did not spawn."""
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        for word in ("held", "go_on", "gone", "more"):
            value = {"x": {"cost_usd": 100}} if word == "gone" else a.creature_id
            line = {"creature_id": a.creature_id, "to": b.creature_id}
            assert await service.group.money("w1", **line, word=word, value=value)
        assert not any(
            paid_usd(cost) for _name, cost in await b.agent.team_money.costs()
        )
        assert not b.agent.team_money.release()
