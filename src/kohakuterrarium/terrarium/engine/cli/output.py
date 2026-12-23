"""CLI output module for headless terrarium mode."""

import sys

from kohakuterrarium.modules.output.base import BaseOutputModule
from kohakuterrarium.session.file_note import FILE_NOTE, file_note_text
from kohakuterrarium.session.history.inbound import as_shown
from kohakuterrarium.session.history.replay import (
    dedupe_adjacent_duplicate_events,
    select_live_event_ids,
)


class CLIOutput(BaseOutputModule):
    """Minimal stdout-backed terrarium output for headless CLI mode."""

    def __init__(self, speaker: str):
        super().__init__()
        self.speaker = speaker
        self._has_output = False
        self._streaming = False

    @property
    def _prefix(self) -> str:
        return f"[{self.speaker}] "

    async def write(self, content: str) -> None:
        if not content:
            return

        output = ""
        if not self._has_output:
            output += self._prefix

        output += content
        if not output.endswith("\n"):
            output += "\n"

        sys.stdout.write(output)
        sys.stdout.flush()
        self._has_output = True
        self._streaming = False

    async def write_stream(self, chunk: str) -> None:
        if not chunk:
            return

        if not self._streaming and not self._has_output:
            sys.stdout.write(self._prefix)

        sys.stdout.write(chunk)
        sys.stdout.flush()
        self._streaming = True
        self._has_output = True

    async def flush(self) -> None:
        if self._streaming:
            sys.stdout.write("\n")
        sys.stdout.flush()
        self._streaming = False

    async def on_processing_start(self) -> None:
        self.reset()

    async def on_processing_end(self) -> None:
        await self.flush()
        self.reset()

    async def on_resume(self, events: list[dict]) -> None:
        turns = _group_resume_events(events)
        if not turns:
            return

        print(f"\n--- Resumed {self.speaker} session ({len(turns)} turns) ---")
        for turn in turns:
            if turn["user"]:
                user_preview = turn["user"][:120]
                if len(turn["user"]) > 120:
                    user_preview += "..."
                print(f"[{self.speaker}] You: {user_preview}")

            if turn["text"]:
                text_preview = turn["text"].strip()[:200]
                if len(turn["text"].strip()) > 200:
                    text_preview += "..."
                tools_str = ""
                if turn["tools"]:
                    tools_str = f" [used {', '.join(turn['tools'])}]"
                print(f"[{self.speaker}]{tools_str} {text_preview}")
        for event in events:
            if event.get("type") == FILE_NOTE:
                print(f"[{self.speaker}] {file_note_text(event)}")
        print(f"--- End of {self.speaker} history ---\n")

    def reset(self) -> None:
        self._has_output = False
        self._streaming = False


def _group_resume_events(events: list[dict]) -> list[dict]:
    """Group persisted events into condensed turns for CLI replay."""
    if not events:
        return []

    events = dedupe_adjacent_duplicate_events(events)
    live_ids = select_live_event_ids(events)
    turns: list[dict] = []
    current: dict = {"user": "", "text": "", "tools": []}

    for evt in map(as_shown, events):
        etype = evt.get("type", "")
        eid = evt.get("event_id")
        if isinstance(eid, int) and eid not in live_ids:
            continue
        if etype == "user_input":
            if current["user"] or current["text"]:
                turns.append(current)
            current = {"user": evt.get("content", ""), "text": "", "tools": []}
        elif etype == "trigger_fired":
            if current["user"] or current["text"]:
                turns.append(current)
            channel = evt.get("channel", "")
            sender = evt.get("sender", "")
            current = {
                "user": f"[trigger: {channel} from {sender}]",
                "text": "",
                "tools": [],
            }
        elif etype in ("text", "text_chunk"):
            # Persisted full text and streaming chunks share one replay representation.
            current["text"] += evt.get("content", "")
        elif etype == "tool_call":
            name = evt.get("name", "tool")
            if name not in current["tools"]:
                current["tools"].append(name)

    if current["user"] or current["text"]:
        turns.append(current)

    return turns
