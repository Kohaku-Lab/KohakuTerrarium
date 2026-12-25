"""Build a retention-limited conversation candidate from replayed branch messages."""

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.llm.message import saved_message


def build_branch_conversation(
    current: Conversation, messages: list[dict]
) -> Conversation:
    """Construct branch messages with the current system prompts and retention policy."""
    candidate = Conversation(current.config)
    candidate.sent = current.sent
    for message in current.get_messages():
        if message.role == "system":
            candidate.append_message(message)
    for message in messages:
        role = message.get("role")
        if role == "system":
            continue
        candidate.append_message(saved_message(message))
    candidate.created_at = current.created_at
    return candidate
