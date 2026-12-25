"""The words around a channel message in the text a creature gets, and the text without them."""

import re

MESSAGE_PROMPT = "[Channel '{channel}' from {sender}, id {short_id}]: {content}"

# Messages from before ids were shown have none in their heading.
_HEADING = re.compile(
    r"\[Channel '.*?' from [^\]\n]*\]: ?" r'(?:\(in reply to .*? message: ".*?"\)\s*)?'
)
_STARTS = re.compile(rf"^{_HEADING.pattern}", re.MULTILINE)
_SENDER = re.compile(r"^\[Channel '.*?' from (.+?)(?:, id [^\]\s,]+)?\]:", re.MULTILINE)
_EARLIER = re.compile(
    r"\s*\((?:Said before you joined\.\)|(?:Said before you joined\. )?"
    r"(?:Earlier messages in the channel: \d+|The channel may have earlier messages)"
    r"; read them with .*?(?:\.\)|$))",
    re.MULTILINE,
)
_NOW_TOO = re.compile(r"\s*\([^\n()]+ reads? this now too\.\)")


def read_now_too(names: list[str]) -> str:
    """The line under a message that others read now as well, or ""."""
    if not names:
        return ""
    if len(names) == 1:
        return f"({names[0]} reads this now too.)"
    return f"({', '.join(names[:-1])} and {names[-1]} read this now too.)"


def channel_senders(text: str) -> list[str]:
    """Who sent the channel messages ``text`` consists of; empty for any other text."""
    text = text.lstrip()
    return _SENDER.findall(text) if _STARTS.match(text) else []


def said_in_channel(text: str) -> str:
    """What was said in ``text``: without the heading of each channel message, the
    line about the message it answers, who reads it too and the note on earlier ones.

    The text may be shortened to one line. Any other text comes back unchanged.
    """
    if not _STARTS.search(text):
        return text
    return _EARLIER.sub("", _NOW_TOO.sub("", _HEADING.sub("", text))).strip()
