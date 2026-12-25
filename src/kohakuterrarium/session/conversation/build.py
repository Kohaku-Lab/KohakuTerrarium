"""Rebuild persisted conversation messages into a runtime Conversation.

Kept separate from :mod:`kohakuterrarium.session.resume.resume` so the resume
facade stays under the source-file size guard.
"""

from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.mend import normalize_tool_names
from kohakuterrarium.llm.message import saved_message


def build_conversation(messages: list[dict]) -> Conversation:
    """Build a conversation from persisted message dictionaries.

    Tool-call identifiers, names, metadata, and provider-owned extra fields
    (reasoning_content / reasoning_details / _kt_anthropic_content) are
    retained when present.
    """
    # Skip malformed persisted entries before repairing legacy tool labels.
    rows = normalize_tool_names([m for m in messages if isinstance(m, dict)])
    return Conversation.of([saved_message(row) for row in rows])
