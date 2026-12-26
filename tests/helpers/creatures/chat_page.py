"""A browser page at a creature's chat, without the browser."""

import asyncio
import json

from fastapi import WebSocketDisconnect

from kohakuterrarium.studio.attach.io import attach_io


class ChatPage:
    """A browser page that is connected to a creature's chat."""

    def __init__(self, service, info, groups=False) -> None:
        self.frames: list[dict] = []
        self.messages = 0
        self.closed_with = None
        self._typed: asyncio.Queue = asyncio.Queue()
        self._serving = asyncio.create_task(
            attach_io(self, service, info.graph_id, info.creature_id, groups=groups)
        )

    async def send_text(self, text) -> None:
        await self.send_json(json.loads(text))

    async def send_json(self, frame) -> None:
        self.messages += 1
        self.frames += frame["frames"] if frame["type"] == "frames" else [frame]

    async def receive_json(self) -> dict:
        frame = await self._typed.get()
        if frame is None:
            raise WebSocketDisconnect()
        return frame

    async def close(self, code=1000, reason="") -> None:
        self.closed_with = code

    def type(self, text: str, event_id: str) -> None:
        self._typed.put_nowait({"type": "input", "content": text, "event_id": event_id})

    def cancel(self, event_id: str) -> None:
        self._typed.put_nowait({"type": "input_cancel", "event_id": event_id})

    def answer(self, question: str, text: str) -> None:
        said = {"type": "ui_reply", "target": "alice", "event_id": question}
        frame = {**said, "action_id": "submit", "values": {"text": text}}
        self._typed.put_nowait(frame)

    def of_type(self, kind: str) -> list[dict]:
        """The frames of a type, or the activities of that kind."""
        return [
            frame
            for frame in self.frames
            if kind in (frame.get("type"), frame.get("activity_type"))
        ]

    async def leave(self) -> None:
        self._typed.put_nowait(None)
        await asyncio.gather(self._serving, return_exceptions=True)
