"""Thinking that a service sends within the content of an answer.

Mistral sends parts of the type ``thinking`` and wants them back; a server without a
parser for the model leaves the thinking in the text, between ``<think>`` tags.
"""

from typing import Any

from kohakuterrarium.llm.openai.sanitize import strip_surrogates

# On the answer that thought: where it came from and the parts to send back there.
THINKING_KEY = "_kt_thinking_parts"
_OPEN = "<think>"
_CLOSE = "</think>"


class AnswerReader:
    """Tells the text of one answer from the thinking among it, piece by piece."""

    def __init__(self) -> None:
        self.parts: list[dict[str, Any]] = []
        self._held = ""
        self._state = "begin"

    def feed(self, content: Any) -> list[tuple[bool, str]]:
        """The pieces that ``content`` adds: whether it is thinking, and the words."""
        if isinstance(content, list):
            return [piece for part in content for piece in self._part(part)]
        if not isinstance(content, str) or not content:
            return []
        text = strip_surrogates(content)
        if self._state == "text":
            return [(False, text)]
        self._held += text
        return self._sorted_out()

    def rest(self) -> list[tuple[bool, str]]:
        """What was held back in case that a tag begins with it."""
        held, self._held = self._held, ""
        return [(self._state == "thinking", held)] if held else []

    @property
    def only_thinks(self) -> bool:
        """Whether a ``<think>`` tag is open or nothing has come after it."""
        return self._state in ("thinking", "gap")

    def _part(self, part: Any) -> list[tuple[bool, str]]:
        if not isinstance(part, dict):
            return []
        if part.get("type") == "text":
            self._state = "text"
            return self.feed(part.get("text"))
        if part.get("type") != "thinking":
            return []
        thought = part.get("thinking")
        if isinstance(thought, list):
            words = "".join(str(t.get("text") or "") for t in thought if t)
        else:
            words = str(thought or "")
        if not self.parts:
            self.parts.append(
                {"type": "thinking", "thinking": [{"type": "text", "text": ""}]}
            )
        self.parts[0]["thinking"][0]["text"] += words
        others = {k: v for k, v in part.items() if k not in ("type", "thinking")}
        self.parts[0].update({k: v for k, v in others.items() if v is not None})
        return [(True, words)] if words else []

    def _sorted_out(self) -> list[tuple[bool, str]]:
        found: list[tuple[bool, str]] = []
        if self._state == "begin":
            begun = self._held.lstrip()
            if _OPEN.startswith(begun[: len(_OPEN)]) and len(begun) < len(_OPEN):
                return []
            if not begun.startswith(_OPEN):
                self._state = "text"
                held, self._held = self._held, ""
                return [(False, held)]
            self._state, self._held = "thinking", begun[len(_OPEN) :]
        if self._state == "thinking":
            thought, closed, after = self._held.partition(_CLOSE)
            if not closed:
                kept = _begun_tag(thought)
                self._held = thought[len(thought) - kept :]
                thought = thought[: len(thought) - kept]
            if thought:
                found.append((True, thought))
            if not closed:
                return found
            self._state, self._held = "gap", after
        self._held = self._held.lstrip()
        if self._held:
            self._state = "text"
            found.append((False, self._held))
            self._held = ""
        return found


def _begun_tag(text: str) -> int:
    """How many characters at the end of ``text`` may begin the closing tag."""
    return next(
        (n for n in range(len(_CLOSE) - 1, 0, -1) if text.endswith(_CLOSE[:n])), 0
    )


def kept_thinking(parts: list[dict[str, Any]], base_url: str) -> dict[str, Any]:
    """The field of an answer that keeps ``parts`` for the service at ``base_url``."""
    return {THINKING_KEY: {"from": base_url, "parts": parts}} if parts else {}


def restore_thinking(
    messages: list[dict[str, Any]], base_url: str
) -> list[dict[str, Any]]:
    """Put thinking back into the content for the service that it came from."""
    if not any(THINKING_KEY in message for message in messages):
        return messages
    restored = []
    for message in messages:
        kept = message.get(THINKING_KEY)
        if isinstance(kept, dict) and kept.get("from") == base_url:
            content = message.get("content") or []
            if isinstance(content, str):
                content = [{"type": "text", "text": content}]
            message = {**message, "content": [*kept["parts"], *content]}
        restored.append(message)
    return restored


__all__ = ["AnswerReader", "THINKING_KEY", "kept_thinking", "restore_thinking"]
