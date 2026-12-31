"""What is left of the subscriptions a machine is signed in to."""

from typing import Any

from kohakuterrarium.studio.usage.plans import plan_view, use_reset_card
from kohakuterrarium.terrarium.service.node.registry import node_op


@node_op("plans.usage")
async def usage(service: Any, *, provider: str) -> dict[str, Any]:
    """What is left at ``provider``, with the sign-in of this machine."""
    return await plan_view(provider)


@node_op("plans.use_reset_card")
async def use_card(service: Any, *, provider: str, card: str) -> dict[str, str]:
    """Use up a reset card of ``provider``, with the sign-in of this machine."""
    return await use_reset_card(provider, card)
