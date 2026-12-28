"""The chat socket's frames as the calls a creature's output makes (mixed into
``RemoteSession``): text, processing, activity, images, the user's messages, widgets and
questions, ``<ui>`` block state, channel messages and errors.
"""

from collections import deque
from collections.abc import Awaitable, Callable
from math import inf
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.agent.place import PLACE_ACTIVITY
from kohakuterrarium.builtins.outputs.file_note import file_note_line
from kohakuterrarium.terminal.ktui.remote.outbox import (
    BLOCK_STATE,
    CANCEL,
    CLICK,
    INPUT,
    REPLY,
    STATE,
    Outbox,
)
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.core.memory.model import CHANGED_EVENT
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.core.conversation.file_note import AWAY, FILE_NOTE, NOT_SAVED
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.studio.node.attach.input_ops import INPUT_TAKEN
from kohakuterrarium.studio.node.attach.widget_frames import CONFIRMS
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.proxies import RemoteCreature

logger = get_logger(__name__)

# the frames of widgets, by what their answer calls them
OF_WIDGETS = {"message": CLICK, "state": STATE, "inline_ui_state": BLOCK_STATE}
# activities that the history draws as well
RECORDED = {
    "background_result",
    "compact_complete",
    "context_cleared",
    "drive_turn",
    "file_note",
    "interrupt",
    "page_message",
    "processing_error",
    "subagent_done",
    "subagent_error",
    "subagent_start",
    "token_usage",
    "tool_done",
    "tool_error",
    "tool_start",
    "trigger_fired",
    "user_input_injected",
    "wire_inbound",
}
# frame fields that are not activity metadata
FRAME_KEYS = {"type", "activity_type", "name", "detail", "id", "source", "ts"}


def _is_drawn(frame: dict, shown_up_to: int) -> bool:
    """Whether the history drawn last, which reaches to ``shown_up_to``, has this frame."""
    recorded = frame.get("activity_type") in RECORDED
    if not recorded and frame.get("type") not in ("text", "image"):
        return False
    return frame.get("log_position", inf) <= shown_up_to


def _waits_for_turn(frame: dict) -> bool:
    """Whether a turn takes this input; a command runs at once."""
    content = frame.get("content", "")
    command = isinstance(content, str) and content.startswith("/")
    return bool(frame.get("pending_id")) and not command


def with_its_machine(note: dict, home: str) -> dict:
    """What is told of the file of a session, with ``home`` as the ``machine`` that keeps
    it when that is not the server itself."""
    if note.get("kind") != NOT_SAVED or home == HOST_NODE:
        return note
    return note | {"machine": home}


class FrameDispatch:
    session_id: str
    creatures: dict[str, Any]
    channel_history: dict[str, list[dict]]
    _seen_messages: set[str]
    on_state: Any
    on_refused: Any
    spawn: Any
    refresh_creatures: Any
    follow_members: Any
    read_again: Any
    history: Any

    def __init__(self) -> None:
        self.outbox = Outbox()
        # draws the conversation of a creature that is new here
        self.on_join: Callable[[RemoteCreature], Awaitable[Any]] | None = None
        # what creatures did that are not drawn yet, by name
        self._early: dict[str, deque[dict]] = {}

    def _publish(self, ev: EngineEvent) -> None:
        raise NotImplementedError

    async def inline_media(self, url: str) -> str:
        raise NotImplementedError

    async def inline_parts(self, parts: list) -> list:
        """Pictures a server serves (``/api/...`` URLs) fetched in, so they are drawn here."""
        out = []
        for part in parts:
            image = part.get("image_url") if isinstance(part, dict) else None
            if isinstance(image, dict) and str(image.get("url", "")).startswith("/"):
                image = {**image, "url": await self.inline_media(str(image["url"]))}
                part = {**part, "image_url": image}
            out.append(part)
        return out

    # -- frames to output calls -----------------------------------------

    def _by_name(self, name: str) -> "RemoteCreature | None":
        for creature in self.creatures.values():
            if creature.name == name:
                return creature
        for creature in self.creatures.values():
            if name in creature.former_names:
                return creature
        return None

    def input_waits(self, machine: str, why: str = "") -> None:
        """A message waits at the server; ``why`` when its machine is there."""
        said = (
            say("{why} · the message waits for it", why=why)
            if why
            else say(
                "not on {where} yet: the message arrives there once it is back",
                where=machine,
            )
        )
        self.on_state("warning", said)

    def answer_waits(self, machine: str, why: str = "") -> None:
        """An answer waits at the server; ``why`` when its machine is there."""
        said = (
            say("{why} · the answer waits for it", why=why)
            if why
            else say("{machine} gets the answer once it is back", machine=machine)
        )
        self.on_state("warning", said)

    def answer_settled(self, frame: dict) -> None:
        """An answer arrived; what was typed for one that did not is shown again."""
        typed = self.typed_answers.pop(frame.get("event_id"), "")
        if frame.get("status") in (None, "accepted", "ok"):
            return
        said = say("reply not taken ({status})", status=frame.get("status"))
        if typed:
            said = say("your answer did not arrive: {text}", text=typed)
        self.on_state("warning", said)

    def _click_settled(self, frame: dict) -> None:
        """Says it when a click in a widget came too late or was one too many."""
        status = frame.get("status")
        if frame.get("kind") == "message" and status in ("unknown", "rate_limited"):
            said = say("reply not taken ({status})", status=status)
            self.on_state("warning", said)

    async def _too_late(self, frame: dict) -> None:
        """A message was not taken back: says so and draws it, if the creature had it."""
        creature = self._by_name(str(frame.get("source", "")))
        events = await self.history(creature, anew=False) if creature else ()
        if any(event.get("pending_id") == frame.get("event_id") for event in events):
            said = say("too late: the creature already took it")
            self.on_state("warning", said)
            self.read_again()

    async def _look_for(self, name: str) -> None:
        """Read who is in the session; frames of one that is not are dropped."""
        known = set(self.creatures)
        try:
            await self.follow_members()
        finally:
            creature = self._by_name(name)
            if creature is None:
                self._early.pop(name, None)
            elif creature.creature_id in known:
                # it has another name since
                await self._catch_up(creature, name)

    async def _meet(self, creature: "RemoteCreature") -> None:
        """Draw a creature that is new here: its history, then what it did since."""
        name = creature.name
        try:
            if self.on_join is not None:
                await self.on_join(creature)
        finally:
            await self._catch_up(creature, name)

    async def _catch_up(self, creature: "RemoteCreature", name: str) -> None:
        """Draw the frames that came under ``name`` while the creature was not known by it."""
        try:
            while frames := self._early.get(name):
                try:
                    await self._show(creature, frames.popleft())
                except Exception as exc:
                    logger.warning("remote frame failed", error=str(exc), exc_info=True)
        finally:
            self._early.pop(name, None)

    def _arrived(self, kind: str, frame: dict) -> None:
        """Lets go of what this frame shows the server has."""
        event_id = frame.get("event_id")
        match kind:
            case "input_taken":
                self.outbox.answer(INPUT, frame.get("id"))
            case "user_input" | "input_queued" | "input_waits" | "error":
                self.outbox.answer(INPUT, frame.get("pending_id") or event_id)
            case "ui_reply_ack":
                self.outbox.answer(REPLY, event_id)
            case "input_cancel_ack":
                self.outbox.answer(CANCEL, event_id)
            case "widget_ack":
                about = OF_WIDGETS.get(str(frame.get("kind")), "")
                self.outbox.answer(about, frame.get(CONFIRMS))
            case "activity":
                waiting = frame.get("waiting") or ()
                self.outbox.known({str(one.get("id")) for one in waiting})

    async def dispatch(self, frame: dict) -> None:
        kind = str(frame.get("type", ""))
        self._arrived(kind, frame)
        if kind == "user_input":
            known = self.outbox.shown(frame.get("pending_id"))
            frame.setdefault("content", known)
        if kind == INPUT_TAKEN:
            return
        if kind == "channel_message":
            self._channel_message(frame)
            return
        if kind == "input_waits":
            self.input_waits(frame.get("machine", ""))
            return
        if kind == "ui_reply_ack":
            self.answer_settled(frame)
            return
        if kind == "widget_ack":
            self._click_settled(frame)
            return
        if kind == "input_cancel_ack":
            if frame.get("status") == "already_sent":
                self.spawn(self._too_late(frame))
            return
        refused = str(frame.get("event_id") or "") if kind == "error" else ""
        if refused:
            self.on_refused(refused)
        if kind == "error" and (refused or not frame.get("source")):
            self.on_state("error", str(frame.get("content", "")))
            # it may be about a creature that is no longer here
            self.spawn(self.refresh_creatures())
            return
        name = str(frame.get("source", ""))
        creature = self._by_name(name)
        if name in self._early:
            self._early[name].append(frame)
        elif creature is not None:
            await self._show(creature, frame)
        elif name:
            self._early[name] = deque([frame])
            self.spawn(self._look_for(name))

    async def _show(self, creature: "RemoteCreature", frame: dict) -> None:
        kind = str(frame.get("type", ""))
        agent = creature.agent
        out = agent.output_router.default_output
        if out is None:
            return
        turn, branch = frame.get("turn_index"), frame.get("branch_id")
        if isinstance(turn, int) and isinstance(branch, int):
            agent._turn_index, agent._branch_id = turn, branch
            if kind != "user_input" and hasattr(out, "view"):
                out.view.adopt_turn(turn)
            if kind == "processing_start" and agent.begins(turn, branch):
                await out.on_rerun(turn)
        if kind in ("processing_start", "processing_end") or (
            frame.get("activity_type") == CHANGED_EVENT
        ):
            self.spawn(agent.load_memory())
        if _is_drawn(frame, agent.shown_up_to):
            return
        match kind:
            case "inline_ui_state":
                key = (frame.get("ui_turn"), frame.get("ui_branch"), frame.get("block"))
                agent.output_router.inline_ui.saved[key] = dict(
                    frame.get("state") or {}
                )
            case "text" if frame.get("restated"):
                await out.catch_up(str(frame.get("content", "")))
            case "text":
                await out.write_stream(str(frame.get("content", "")))
            case "processing_start":
                agent.processing = True
                await out.on_processing_start()
            case "processing_end":
                agent.processing = False
                await out.on_processing_end()
            case "idle" | "work" if agent.processing and not frame.get("processing"):
                agent.processing = False
                await out.on_processing_end()
            case "activity":
                if isinstance(frame.get("result"), list):
                    frame["result"] = await self.inline_parts(frame["result"])
                self._activity(creature, out, frame)
                running = frame.get("processing")
                if isinstance(running, bool) and running != agent.processing:
                    # a turn began or ended while the link came up
                    agent.processing = running
                    await (
                        out.on_processing_start()
                        if running
                        else out.on_processing_end()
                    )
            case "image":
                meta = dict(frame.get("meta") or {})
                if frame.get("detail"):
                    meta["detail"] = frame["detail"]
                url = await self.inline_media(str(frame.get("url", "")))
                out.on_assistant_image(url, **meta)
            case "user_input" if agent.processing and _waits_for_turn(frame):
                out.hold(str(frame["pending_id"]), frame.get("content", ""))
            case "user_input":
                payload = {
                    k: frame[k] for k in ("pending_id", "turn_index") if k in frame
                }
                await out.emit(
                    OutputEvent(
                        type="user_input",
                        content=frame.get("content", ""),
                        payload=payload,
                    )
                )
            case "service_outage":
                told = {"outage": frame.get("outage")}
                out.on_activity_with_metadata(kind, "", told)
            case "service_silence":
                told = {"silence": frame.get("silence") or []}
                out.on_activity_with_metadata(kind, "", told)
            case "output_waits":
                told = {"outputs": frame.get("outputs") or []}
                out.on_activity_with_metadata(kind, "", told)
            case "model_recovery" | "tool_args_progress":
                await out.emit(OutputEvent(type=kind, payload=dict(frame)))
            case "widget":
                await out.on_widget(
                    OutputEvent(
                        type="widget",
                        id=frame.get("event_id"),
                        payload=dict(frame.get("payload") or {}),
                        surface=frame.get("surface") or "chat",
                        interactive=bool(frame.get("interactive")),
                        update_target=frame.get("update_target"),
                        timeout_s=frame.get("timeout_s"),
                    )
                )
            case "widget_state":
                await out.on_widget(
                    OutputEvent(
                        type="widget_state",
                        update_target=frame.get("event_id"),
                        payload={"state": dict(frame.get("state") or {})},
                    )
                )
            case "widget_close":
                await out.on_widget(
                    OutputEvent(
                        type="widget_close",
                        update_target=frame.get("event_id"),
                        payload=dict(frame.get("payload") or {}),
                    )
                )
            case "ui_supersede":
                out.on_supersede(frame.get("event_id"))
            case "error":
                self.on_state("error", f"{creature.name}: {frame.get('content', '')}")

    def _activity(self, creature: "RemoteCreature", out: Any, frame: dict) -> None:
        kind = str(frame.get("activity_type", ""))
        name = str(frame.get("name", "") or "")
        info = str(frame.get("detail", "") or "")
        detail = f"[{name}] {info}" if name and name != "unknown" else info
        md = {k: v for k, v in frame.items() if k not in FRAME_KEYS}
        if kind == FILE_NOTE and (md.get("note") or {}).get("kind") == AWAY:
            # Its place is where the two parted, which only the whole history has.
            self.on_state("warning", file_note_line(md["note"]))
            self.read_again()
            return
        if kind == FILE_NOTE and (note := md.get("note")):
            md["note"] = with_its_machine(note, creature.home)
        if kind == PLACE_ACTIVITY and creature.agent.works_at is not None:
            creature.agent.works_at |= md.get("works_at") or {}
        out.on_activity_with_metadata(kind, detail, md)
        if kind == "session_info":
            agent = creature.agent
            agent.llm_name = str(md.get("llm_name") or agent.llm_name)
            usage = out.view.usage
            totals = md.get("token_usage") or {}
            if isinstance(totals, dict) and not (usage.tokens_in or usage.tokens_out):
                usage.start_from(totals)
            context = int(md.get("context_tokens", 0) or 0)
            if context:
                usage.last_prompt = context

    def _channel_message(self, frame: dict) -> None:
        name = str(frame.get("channel", ""))
        message = {
            "sender": frame.get("sender", ""),
            "sender_id": frame.get("sender_id"),
            "decided": frame.get("decided"),
            "content": frame.get("content", ""),
            "message_id": frame.get("message_id", ""),
            "timestamp": frame.get("timestamp"),
            "ts": frame.get("ts"),
            "quote": frame.get("quote"),
            "model": frame.get("model"),
        }
        # every new socket sends the channel history again: each message counts once
        mid = str(message["message_id"] or "")
        if mid:
            if mid in self._seen_messages:
                return
            self._seen_messages.add(mid)
        self.channel_history.setdefault(name, []).append(message)
        self._publish(
            EngineEvent(
                EventKind.CHANNEL_MESSAGE,
                graph_id=self.session_id,
                channel=name,
                payload=message,
            )
        )
