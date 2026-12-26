"""Looks: which figure stands for a creature or a Gems.

``looks.json`` names KT's own set: for each id its name in every language, the
colour behind its face, those it is mistaken for (``like``), whether it is given
at random, and its acts of one picture: what each shows and for which mood. The pictures belong to the web page: ``features/looks``.
``stills.json`` names the frame that stands for each state where the figures do not move.
"""

from kohakuterrarium.looks.choice import pick
from kohakuterrarium.looks.own import named, own_looks

__all__ = ["named", "own_looks", "pick"]
