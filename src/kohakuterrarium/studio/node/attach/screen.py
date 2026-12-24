"""The ``attach.screen`` stream: the computer a creature works at, for the user."""

from kohakuterrarium.computer.session.panel import Panel
from kohakuterrarium.terrarium.creature.screens import PLUGIN, screens_of
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.limits import current_limits


@node_stream("attach.screen")
async def attach_screen(
    service: LocalTerrariumService, port: NodePort, *, creature_id: str, place: str = ""
) -> None:
    """Show the screen of ``creature_id`` in ``place`` until the client leaves.

    The stream ends at once, with no places named, for a creature without a computer.
    A caller with limits gets none, as with the terminal.
    """
    if current_limits() is not None:
        raise PermissionError("Your account is limited and has no computer.")
    agent = service.engine.get_creature(creature_id).agent
    places = screens_of(agent)
    if not places:
        port.ready({"place": "", "places": []})
        return
    session = agent.plugins.get_plugin(PLUGIN).session(place)
    port.ready({"place": session.place.id, "places": places})
    await Panel(session, port.send, port.receive).run()


__all__ = ["attach_screen"]
