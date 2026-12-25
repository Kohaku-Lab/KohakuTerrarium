"""The screens of a node for the user: those of its creatures, and the browser to sign in with."""

import asyncio

from kohakuterrarium.browser.driver.playwright import PlaywrightDriver
from kohakuterrarium.browser.kept.browser import kept_browser
from kohakuterrarium.browser.kept.session import sign_in_session
from kohakuterrarium.browser.kept.signed_in import follow
from kohakuterrarium.screen.panel import Panel
from kohakuterrarium.terrarium.creature.screens import screen_of, screens_of
from kohakuterrarium.terrarium.service.node.registry import node_stream
from kohakuterrarium.terrarium.service.node.stream import NodePort
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.utils.limits import current_limits


@node_stream("attach.screen")
async def attach_screen(
    service: LocalTerrariumService, port: NodePort, *, creature_id: str, place: str = ""
) -> None:
    """Show the screen of ``creature_id`` in ``place`` until the client leaves.

    The stream ends at once, with no places named, for a creature without a screen.
    A caller with limits gets none, as with the terminal.
    """
    if current_limits() is not None:
        raise PermissionError("Your account is limited and has no computer.")
    agent = service.engine.get_creature(creature_id).agent
    source = await screen_of(agent, place)
    if source is None:
        port.ready({"place": "", "places": []})
        return
    port.ready({"place": source.where, "places": screens_of(agent)})
    await Panel(source, port.send, port.receive).run()


@node_stream("attach.sign_in")
async def attach_sign_in(service: LocalTerrariumService, port: NodePort) -> None:
    """Show a tab of the browser that keeps the logins, for the user to sign in.

    It is no creature's, and closes when the client leaves; the logins stay, and the
    settings name the websites.
    """
    if current_limits() is not None:
        raise PermissionError("Your account is limited and has no computer.")
    session = sign_in_session(service.engine.data_dir)
    port.ready({"place": session.where, "places": [session.where]})
    kept = kept_browser(service.engine.data_dir, PlaywrightDriver())
    left = asyncio.Event()
    following = asyncio.create_task(follow(session, kept.signed_in_to.add, left))
    kept.signing_in_here += 1
    try:
        await Panel(session, port.send, port.receive).run()
    finally:
        left.set()
        try:
            await asyncio.gather(following, return_exceptions=True)
        finally:
            await session.close()
            kept.signing_in_here -= 1


__all__ = ["attach_screen", "attach_sign_in"]
