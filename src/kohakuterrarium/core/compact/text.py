"""Text-extraction helpers for the auto-compact summary builder.

Lives in its own module so ``core/compact/manager.py`` stays under the 600-line
soft cap. Callers should treat this as private compact-side glue —
do not depend on it from elsewhere.
"""

from itertools import islice, takewhile
from typing import Any

from kohakuterrarium.core.compact.words import (
    HEADING as WORDS_HEADING,
    answer_of_user,
    summaries_without_words,
    tool_calls_of,
)
from kohakuterrarium.core.conversation.context_snapshot import capture_context
from kohakuterrarium.core.conversation.conversation import Conversation
from kohakuterrarium.core.conversation.locator import TOOL_FEEDBACK_KIND
from kohakuterrarium.core.conversation.slips import (
    SLIPS_KEY,
    render_slips,
    slips_message,
    summary_slips,
)
from kohakuterrarium.core.conversation.text_size import text_tokens
from kohakuterrarium.core.incoming.pointing import is_pointing, pointing_text
from kohakuterrarium.core.jobs.label import call_subject
from kohakuterrarium.core.memory.compaction import without_notes
from kohakuterrarium.core.memory.render import AT_THIS_POINT
from kohakuterrarium.llm.message import FilePart, content_display_text

# Messages converted at once; a conversion holds the interpreter lock throughout.
_SLICE = 128
# A longer tool result is shortened for the summary.
TOOL_RESULT_CHARS = 500
# Of the messages behind the summarized ones, how many are shown, and how far.
_SHOWN_AFTER, _SHOWN_CHARS = 2, 300


def file_mention(part: FilePart) -> str:
    """A given file in one line: its name, and where it is."""
    if is_pointing(part):
        return pointing_text(part.content)
    path = (part.shown or {}).get("path") or part.path or ""
    name = part.name or path or "file"
    return f"[file: {name}, at {path}]" if path else f"[file: {name}]"


def extract_message_text(msg: Any) -> str:
    """Extract text from plain, framework-part, or raw-dict message content."""
    raw = getattr(msg, "content", "")
    if isinstance(raw, str):
        return raw
    if isinstance(raw, list):
        chunks: list[str] = []
        for part in raw:
            text: str | None = None
            if isinstance(part, FilePart):
                chunks.append(file_mention(part))
                continue
            # Framework ContentPart has ``.text`` (TextPart) — no
            # ``.text`` for ImagePart / AudioPart, those have nothing
            # to feed a text summariser.
            if hasattr(part, "text"):
                text = getattr(part, "text") or ""
            elif isinstance(part, dict):
                # Raw web payload. Tolerate a few shapes the various
                # providers + frontend pickers emit.
                if isinstance(part.get("text"), str):
                    text = part["text"]
                elif isinstance(part.get("content"), str):
                    text = part["content"]
            if text:
                chunks.append(text)
        return " ".join(chunks)
    return ""


COMPACT_PROMPT = """You are summarizing a conversation between an AI agent and a user (or between agents in a team).

Create a structured summary with these exact sections:

### Current Goal
What is the agent currently trying to achieve?

### Key Decisions
What important choices were made, and why? Include approximate position (early/mid/late in conversation).

### Progress
List completed, in-progress, and pending tasks. Use [DONE], [IN PROGRESS], [PENDING] markers.

### Files Modified
List files that were read, written, or edited with brief context.

### Key Facts
Every exact value, name, date, code, command and remark of the user known so far, one line per thing. This section may be long: shorten the others first.

### Keywords
Comma-separated list of important terms for keyword search.

### Key Sentences
Exact quotes whose wording matters and that no section above has yet.

Rules:
- Write in the language of the conversation, that of the user's messages; only the headings above stay as they are
- Preserve decision rationale ("X because Y", not just "decided X")
- Keep exact file paths, line numbers, error codes verbatim
- When a value or decision was changed, give the new one and say that, and when, it replaced the old one
- Use relative temporal markers ("early in session", "after fixing X")
- Do NOT include raw tool output (it's searchable in session history)
- Focus on what the agent needs to CONTINUE working, not a narrative
- A previous summary at the start is deleted once yours is written, and nobody can look it up. Carry every fact in it over with its exact value, also those that nobody asked about; give a changed one in its new form. Its section "Carried Over" is older than all other text: where they differ, the other text holds. Never point to it ("as recorded in the previous summary")
- Bracketed lines such as "[The user sent ...]" are runtime notes, not the user's words: use what they say, never quote them
"""

SUMMARY_HEADINGS = tuple(
    line for line in COMPACT_PROMPT.splitlines() if line.startswith("### ")
)

# Of the tokens of an answer, the words that fit beside the model's reasoning.
_WORDS_PER_TOKEN = 0.35


def summary_prompt(max_tokens: int) -> str:
    """The instructions for a summary of at most ``max_tokens``."""
    words = int(max_tokens * _WORDS_PER_TOKEN) // 10 * 10
    return (
        f"{COMPACT_PROMPT}- Stay below {words} words, or the end is cut off; when room "
        "gets short, keep the key facts and shorten the rest\n"
    )


def _shortened(text: str) -> str:
    """The beginning and the end of a tool result that is long."""
    if len(text) <= TOOL_RESULT_CHARS:
        return text
    end = TOOL_RESULT_CHARS // 3
    return (
        f"{text[: TOOL_RESULT_CHARS - end]}\n[...]\n{text[-end:]}\n"
        f"... ({len(text)} chars total)"
    )


def format_messages_for_summary(messages: list, calls: dict | None = None) -> str:
    """Format messages into text for the summarization prompt.

    Handles every ``msg.content`` shape :func:`extract_message_text`
    does; very long tool results are truncated. Slips meant for it are included.
    ``calls`` are the tool calls that the results answer.
    """
    parts, calls = [], tool_calls_of(messages) if calls is None else calls
    for msg in messages:
        role = msg.role
        slips = summary_slips((getattr(msg, "metadata", None) or {}).get(SLIPS_KEY))
        if slips and role == "user":
            content = content_display_text(render_slips(msg.content, slips))
        else:
            content = extract_message_text(msg)

        if answer := answer_of_user(msg, calls):
            role, content = "user", answer
        elif role == "tool":
            name, args = calls.get(getattr(msg, "tool_call_id", None), ("", {}))
            role = " ".join(filter(None, ("tool", name, call_subject(args))))
            content = _shortened(content)

        if content:
            parts.append(f"[{role}]: {content}")
        if slips and msg.role != "user":
            parts.append(f"[user]: {slips_message(slips)['content']}")

    return "\n\n".join(parts)


def summary_input(messages: list) -> str:
    """The text of detached ``messages`` a summary is written from (blocking).

    Of a message too long for the context it is what the model got of it.
    """
    parts, calls = [], tool_calls_of(messages)
    for start in range(0, len(messages), _SLICE):
        piece = Conversation()
        read = [message.as_sent() for message in messages[start : start + _SLICE]]
        part = without_notes(read)
        piece._messages = summaries_without_words(part)
        shown = capture_context(piece, provider_safe=False).conversation()
        parts.append(format_messages_for_summary(shown.get_messages(), calls))
    return "\n\n".join(part for part in parts if part)


def what_follows(messages: list) -> str:
    """Tell a summary that the conversation goes on with ``messages``, which stay.

    Only the rest of the turn is shown: other branches use the same summary, and
    their later turns are different ones.
    """
    if not messages:
        return ""
    shown = []
    same_turn = takewhile(lambda message: message.role != "user", messages)
    for message in islice(same_turn, _SHOWN_AFTER):
        text = " ".join(extract_message_text(message).split())
        if message.role != "tool" and text:
            more = "..." if len(text) > _SHOWN_CHARS else ""
            shown.append(f"[{message.role}]: {text[:_SHOWN_CHARS]}{more}")
    begins = "\n\nThey begin:\n\n" + "\n\n".join(shown) if shown else ""
    return (
        "\n\n[The part to summarize ends here, but the conversation goes on: the "
        "messages after it stay as they are and are read right after your summary. The "
        "last request may be answered there, so say what was asked last and not that it "
        f"is open, pending or unanswered.{begins}]"
    )


def _named(message: Any, end: bool) -> str:
    """One message by its role and its first or last words, on one line."""
    text = " ".join(extract_message_text(message).split())
    if len(text) > _SHOWN_CHARS:
        text = f"...{text[-_SHOWN_CHARS:]}" if end else f"{text[:_SHOWN_CHARS]}..."
    calls = getattr(message, "tool_calls", None) or []
    names = [str((call.get("function") or {}).get("name")) for call in calls]
    called = f" (calls {', '.join(names)})" if names else ""
    return f"[{message.role}]{called}: {text}"


def summary_request(covered: list, staying: list, answer: int) -> str:
    """Ask, behind the conversation itself, for a summary of its messages ``covered``.

    ``staying`` are the messages behind them that the summary must not tell of.
    """
    shown = "\n\n".join(_named(message, False) for message in staying[:_SHOWN_AFTER])
    asked = [
        message
        for message in covered
        if message.role == "user"
        and (message.metadata or {}).get("kind") != TOOL_FEEDBACK_KIND
    ]
    last = ""
    if asked:
        last = f"In it the user said last:\n\n{_named(asked[-1], False)}\n\n"
    stays = (
        "The messages after it are not part of it. They stay as they are and are read "
        f"right after your summary. They begin:\n\n{shown}\n\n"
        "Write as if you had stopped reading before them: no request, decision, file or "
        "result that comes only there. What the user said last in the part may be "
        "answered there, so say what was asked and not that it is open, pending or "
        "unanswered."
    )
    return (
        "[From the runtime, not from the user. The older part of this conversation is "
        "about to be replaced by a summary, and you write it now. Do not go on with the "
        "work, do not answer the user and call no tool: your whole answer is the text "
        "of the summary.]\n\n"
        f"{summary_prompt(answer)}"
        f'- Of an earlier summary, the notes from "{AT_THIS_POINT}" on and the part '
        f'"{WORDS_HEADING}" come back by themselves: leave them out\n\n'
        "The part to summarize begins after the system prompt and ends with this "
        f"message:\n\n{_named(covered[-1], True)}\n\n{last}"
        f"{stays if staying else 'Nothing comes after it.'}"
    )


EARLIER_SUMMARY_PREFIX = "[Summary of the earlier part of this conversation]\n"


def summary_input_tokens(window: int, answer: int) -> int:
    """The text that fits one request to a model with ``window`` tokens of context.

    Beside it go the instructions, an answer of ``answer`` tokens and the summary of
    the text before, with what was carried over into it.
    """
    beside = text_tokens(summary_prompt(answer)) + answer + answer * 5 // 4
    return max(window - beside, window // 4)


def pieces_for_summary(text: str, tokens: int) -> list[str]:
    """``text`` in pieces of at most ``tokens``, cut at line breaks where there are any."""
    pieces = []
    while (size := text_tokens(text)) > tokens:
        cut = max(1, len(text) * tokens // size)
        while text_tokens(text[:cut]) > tokens and cut > 1:
            cut = cut * 9 // 10
        line = text.rfind("\n", cut // 2, cut)
        cut = line if line > 0 else cut
        pieces.append(text[:cut])
        text = text[cut:]
    return [*pieces, text]


def split_for_summary(text: str) -> tuple[str, str]:
    """Split ``text`` at the line break nearest its middle; the tail is empty if it cannot split."""
    middle = len(text) // 2
    before, after = text.rfind("\n", 0, middle), text.find("\n", middle)
    cuts = [cut for cut in (before, after) if 0 < cut < len(text) - 1]
    cut = min(cuts, key=lambda c: abs(c - middle)) if cuts else middle
    return (text[:cut], text[cut:]) if 0 < cut < len(text) else (text, "")
