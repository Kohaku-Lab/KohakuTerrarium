"""What is possible in a chat app beside plain text, as its class declares it.

Everything has the same name in every app. What only one app knows is a
:class:`ChatAction`.
"""

from dataclasses import dataclass, field

# An emoji on a message: ``ChatApp.react``.
REACT = "react"
# A message that answers another one: ``Outgoing.reply_to``.
REPLY = "reply"
# Files and pictures: ``Outgoing.files``.
FILES = "files"
# An answer that can be read while it is written: ``ChatApp.write``.
STREAM = "stream"


@dataclass(frozen=True)
class ChatAction:
    """Something of an app's own that a creature can do in a place of it.

    ``use`` says when to use it in half a sentence, such as "to let them choose". A
    creature reads it with the first message from the app, and ``arguments``, name and
    meaning of each, when it looks the action up.
    """

    name: str
    use: str
    arguments: dict[str, str] = field(default_factory=dict)
    # Those that may be left out.
    optional: tuple[str, ...] = ()


__all__ = ["FILES", "REACT", "REPLY", "STREAM", "ChatAction"]
