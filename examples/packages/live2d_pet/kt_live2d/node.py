"""What the page asks where the creatures run (``ui.node`` in kohaku.yaml)."""

import asyncio

from kohakuterrarium.errors import ConflictError, InvalidRequestError

from .actions import ACTION_SETS, validate_action_set
from .bindings import attach, bindings, remove_binding, renew
from .control import is_live2d_tool
from .ownership import claim_controller, controller_view


def controller(engine):
    return {"controller": controller_view(engine)}


def update_controller(engine, *, client, operation, token):
    """The controller afterwards; ``refused`` says why it is not the caller."""
    try:
        return {"controller": claim_controller(engine, client, operation, token)}
    except ValueError as exc:
        return {"controller": controller_view(engine), "refused": str(exc)}


def companions(engine):
    """List loaded, explicitly configured companions without creating agents."""
    rows = []
    for creature in engine.list_creatures():
        tool = creature.agent.registry.get_tool("l2d")
        if (
            is_live2d_tool(tool)
            and tool.purpose == "companion"
            and creature.status not in {"stopped", "killed"}
        ):
            rows.append(
                {
                    "sessionId": creature.graph_id,
                    "creatureId": creature.creature_id,
                    "label": creature.name or creature.config_name,
                }
            )
    return {"companions": rows}


def bind(
    engine,
    *,
    lease,
    creature,
    controller,
    model="dragon",
    mode="expression",
    renewal=False,
    waiting=False,
    actions=None,
):
    """Let the page with ``lease`` show one creature and its gestures."""
    _check_controller(engine, controller)
    if model not in ACTION_SETS:
        raise InvalidRequestError("Unknown model adapter.")
    try:
        catalog = validate_action_set(
            actions if actions is not None else ACTION_SETS[model], model
        )
    except ValueError as exc:
        raise InvalidRequestError(str(exc)) from exc
    agent = engine.get_creature(creature).agent
    current = bindings.get(engine)
    owns = current and current.agent is agent and current.tool.lease == lease
    if (current and not owns) or (renewal and not owns):
        raise ConflictError("Pet is controlled by another page or the lease expired.")
    try:
        attachment = attach(engine, agent, lease, mode)
    except ValueError as exc:
        raise ConflictError(str(exc)) from exc
    attachment.tool.bind(lease, model, waiting, catalog)
    renew(engine, attachment)
    return {"enabled": True, "creatureId": creature, "mode": mode}


def unbind(engine, *, lease, controller):
    _check_controller(engine, controller)
    current = bindings.get(engine)
    if current and current.tool.lease == lease:
        remove_binding(engine)
    return {"enabled": False}


async def next_command(engine, *, lease):
    """The next gesture of the creature; None when there is none for a while."""
    current = bindings.get(engine)
    if not current or current.tool.lease != lease:
        raise ConflictError("Binding changed.")
    tool = current.tool
    try:
        command = await asyncio.wait_for(tool.events.get(), timeout=15)
    except asyncio.TimeoutError:
        return {"command": None}
    if tool.lease != lease or bindings.get(engine) is not current:
        return {"command": None}
    return {"command": command}


def _check_controller(engine, token):
    owner = controller_view(engine)
    if (token and not owner) or (owner and owner["token"] != token):
        raise ConflictError("Controller changed.")
