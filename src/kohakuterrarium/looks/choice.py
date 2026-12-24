"""Which look a new creature or Gems gets."""

import random
from collections import Counter
from collections.abc import Iterable

from kohakuterrarium.looks.own import own_looks


def pick(
    near: Iterable[str], taken: Iterable[str] = (), elsewhere: Iterable[str] = ()
) -> str:
    """The id of a look at random, one that is told apart from its neighbours.

    ``near`` are the looks in the same session, one entry for each creature:
    none of them is given again while another is free, nor one much like them.
    ``taken`` are the looks of Gems, left to them as long as that is possible.
    ``elsewhere`` are those in other sessions, which come again only in turn.
    A look that is not ``given`` is never picked.
    """
    looks = {name: look for name, look in own_looks().items() if look.given}
    used = Counter(near)
    reserved = set(taken)
    around = Counter(elsewhere)

    def cost(name: str) -> tuple[int, bool, bool, int]:
        alike = any(used[one] for one in looks[name].like)
        return used[name], name in reserved, alike, around[name]

    least = min(map(cost, looks))
    return random.choice([name for name in looks if cost(name) == least])


__all__ = ["pick"]
