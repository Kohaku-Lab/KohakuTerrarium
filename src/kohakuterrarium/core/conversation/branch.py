"""Build a retention-limited conversation candidate from replayed branch messages."""

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.llm.message import Message, saved_message


def build_branch_conversation(
    current: Conversation,
    messages: list[dict],
    line: dict | None = None,
) -> Conversation:
    """Construct branch messages with the current system prompts and retention policy.

    ``line`` is what a session said of ``messages``, if they come from its rows.
    """
    candidate = Conversation(current.config)
    candidate.sent = current.sent
    prompts = {}
    for message in current.get_messages():
        if message.role == "system":
            candidate.append_message(message)
            prompts[message.content] = message
    known: list[Message] = []
    for message in messages:
        made = saved_message(message)
        if made.role != "system":
            candidate.append_message(made)
        known.append(prompts.get(made.content, made) if made.role == "system" else made)
    candidate.created_at = current.created_at
    if line is not None and "origin" in line:
        number, count = line["origin"]
        for at in line.get("changed", ()):
            known[at] = Message("user", "")
        candidate.origin = known[:count], number
    return candidate
