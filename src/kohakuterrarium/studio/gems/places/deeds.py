"""What a Gems does in a chat place: words, files, an answer to one message, a reaction,
or an action of the app's own."""

import json
import time

from kohakuterrarium.modules.chat_app.abilities import FILES, REACT, REPLY
from kohakuterrarium.studio.chat.door import ChatDoor
from kohakuterrarium.studio.chat.record import MINE, Place
from kohakuterrarium.studio.gems.talk.ways import possible_there, usage, way_name
from kohakuterrarium.studio.manage.caller import Outcome, Post
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

LAST_NAMED = 3
NO_STICKER = "No sticker fits these words, and there is nothing else to send."


async def carry_out(door: ChatDoor, place: Place, post: Post) -> Outcome:
    """Do all that ``post`` asks for in ``place``, or none of it and say why."""
    message = place.read or place.heard
    if post.reply_to:
        message = place.message_with(post.reply_to)
    if problem := _problem(door, place, post, message):
        return Outcome(problem, failed=True)
    said, did = [], []
    if post.react:
        door.react(place, post.react, message)
        said.append(f"{post.react} is on the message.")
    for name, arguments in post.act.items():
        try:
            came = await door.act(place, name, arguments)
        except Exception as exc:  # noqa: BLE001 - the code of a package
            logger.warning("An action of a chat app failed", error=str(exc))
            why = str(exc) or "the app did not answer"
            return Outcome(
                " ".join([*said, f"{name} did not work: {why}"]), failed=True
            )
        said.append(came)
        did.append(f"{name} {json.dumps(arguments, ensure_ascii=False)}")
    if post.text or post.files:
        goes = door.say(
            post.text,
            source=f"post:{time.time_ns():x}",
            to=[place.key],
            files=post.files,
            reply_to=message if post.reply_to else "",
        )
        if not goes:
            return Outcome(NO_STICKER, failed=True)
        waits = door.problem_of(place)
        said.append(f"It waits: {waits.text}" if waits else f"{place.address} gets it.")
        did.append(post.text)
    if place.kind == MINE:
        said.append("When that says it all, end your turn without a word.")
    entry = {"do": "wrote", "session": place.address, "text": "\n".join(did)}
    return Outcome(" ".join(said), did=entry if did else None)


def _problem(door: ChatDoor, place: Place, post: Post, message: str) -> str:
    """Why ``post`` is not possible in ``place``, with what is; empty when it is."""
    app, name = door.app_of(place), way_name(door, place)
    wanted = {REACT: post.react, REPLY: post.reply_to and not post.react}
    missing = [one for one, given in (*wanted.items(), (FILES, post.files)) if given]
    missing = [one for one in missing if one not in app.can]
    actions = {action.name: action for action in app.actions}
    missing += [one for one in post.act if one not in actions]
    if missing:
        possible = possible_there(door, place)
        return f"{name} has no {' and no '.join(missing)}. Possible there: {possible}."
    for one, given in post.act.items():
        action = actions[one]
        lacks = [a for a in action.arguments if a not in (*given, *action.optional)]
        if lacks or not set(given) <= set(action.arguments):
            return f"{one} takes these arguments: {usage(action) or 'none'}."
    if post.reply_to and not message:
        last = list(place.wrote.values())[-LAST_NAMED:]
        quoted = ", ".join(f'"{text}"' for text in reversed(last)) or "none"
        return (
            f'No message there begins with "{post.reply_to}". The last ones: {quoted}.'
        )
    if post.react:
        if not message:
            return f"{name} has no message to react to."
        if post.react.isascii() and not door.symbols.can_write(place, post.react):
            return f"There is no emoji {post.react} there; use one as a character, like 👍."
    return ""


__all__ = ["carry_out"]
