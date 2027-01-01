"""The size that the author of a recipe planned for its group, told beside the real one.

It holds nobody back: a group may have more creatures than planned, and is told so.
"""

from kohakuterrarium.terrarium.graph.topology import GraphTopology


def grown_past_plan(graph: GraphTopology) -> str:
    """What who adds a creature reads once the group has more than planned, or empty."""
    planned, living = graph.max_creatures, len(graph.resident_ids)
    if not planned or living <= planned:
        return ""
    return f"The group has {living} creatures now; its recipe plans for {planned}."


def plan_in_words(planned: int, living: int) -> str:
    """The planned size beside how many there are; empty when none is planned."""
    if not planned:
        return ""
    creatures = "creature" if planned == 1 else "creatures"
    there = "there is" if living == 1 else "there are"
    return f"The recipe plans for {planned} {creatures}; {there} {living}."


__all__ = ["grown_past_plan", "plan_in_words"]
