"""The group tools of a graph on several machines, between the machines and the host."""

import asyncio
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.errors import ConflictError, KTError
from kohakuterrarium.laboratory._internal.app.app import (
    AppMessage,
    error_body,
    error_kind,
)
from kohakuterrarium.laboratory._internal.client import (
    RequestFailedError,
    RequestRefusedError,
    RequestTimeoutError,
    ServiceNotAvailableError,
)
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID, too_old
from kohakuterrarium.laboratory.bundle import in_requests
from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.delivery.shelf import MessageShelf
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.machines.answers.telling import absent_sender, tell_sender
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.multi_node.channels.subscribing import GROUP_NAMESPACE
from kohakuterrarium.terrarium.service.node.link import pack_error, unpack_error
from kohakuterrarium.terrarium.service.node.unanswered import (
    AWAY,
    kind_of,
    not_answered,
)
from kohakuterrarium.terrarium.tools.across import (
    HOST_SILENT,
    DrivesElsewhere,
    SentDirect,
)
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.llm.presets.usable import UsableModel
    from kohakuterrarium.terrarium.engine.engine import Terrarium
    from kohakuterrarium.terrarium.multi_node.group.host import GroupHost

model_of = deferred("kohakuterrarium.llm.presets.usable:UsableModel.from_dict")
logger = get_logger(__name__)

NAMESPACE = GROUP_NAMESPACE
_PARTS = "parts"
_SEND = "send"
_ACT = "act"
_DRIVES = "drives"
_MACHINES = "machines"
_MODELS = "models"
_RESERVE = "reserve"
_RELEASE = "release"
_FILES = "files"
_SPAWN = "spawn"
_CALL_OFF = "call_off"
_MONEY = "money"
_ALLOW_MORE = "allow_more"
_NOT_THERE = "not_there"

REQUEST_SECONDS = 15.0
# A change may stop a creature on another machine and wait for a change before it.
CHANGE_SECONDS = 120.0
# The host asks for the graph, then the machine with the limit.
ALLOW_SECONDS = 20.0
# A start may send a folder over, load a model and wait for a change before it.
SPAWN_SECONDS = 240.0
_UNSURE = (
    "the host stopped answering, so it is not known whether this was done; "
    "group_status shows it once the host is back"
)
_HOST_AWAY = "the host cannot be asked now"


class TerrariumGroupHostAdapter:
    """Answers on the host; the asking machine is the one its connection names."""

    def __init__(self, group: "GroupHost", lab_node: LabNode) -> None:
        self._group = group
        self._node = lab_node
        lab_node.register_app_extension(NAMESPACE, self._dispatch)

    def detach(self) -> None:
        self._node.unregister_app_extension(NAMESPACE)

    async def _dispatch(self, msg: AppMessage) -> dict[str, Any]:
        body = msg.body or {}
        try:
            match msg.type:
                case "parts":
                    creature_id = body["creature_id"]
                    parts = await self._group.parts(msg.sender_node, creature_id)
                    return {"parts": parts[1:]}
                case "send":
                    return await self._group.send(
                        msg.sender_node,
                        creature_id=body["creature_id"],
                        to=body["to"],
                        message=body["message"],
                        message_id=body["message_id"],
                    )
                case "act" | "drives":
                    run = self._group.act if msg.type == _ACT else self._group.drives
                    return await run(
                        msg.sender_node,
                        creature_id=body["creature_id"],
                        tool=body["tool"],
                        args=body["args"],
                    )
                case "money":
                    done = await self._group.money(msg.sender_node, **body)
                    return {"done": done}
                case "allow_more":
                    return await self._allow_more(msg.sender_node, body)
                case "is_awaited":
                    return {"awaited": self._group.is_awaited(msg.sender_node, **body)}
                case (
                    "machines"
                    | "models"
                    | "reserve"
                    | "release"
                    | "files"
                    | "spawn"
                    | "call_off"
                ):
                    return await self._spawning(msg.sender_node, msg.type, body)
        except PermissionError as exc:
            return error_body(_NOT_THERE, str(exc))
        return error_body("unknown_type", f"unknown group request {msg.type!r}")

    async def _allow_more(self, machine: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            return {"allowed": await self._group.allow_more(machine, **body)}
        except KTError as exc:
            return {"failed": pack_error(exc)}

    async def _spawning(
        self, machine: str, type_: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        spawns = self._group.spawns
        match type_:
            case "machines":
                return {"machines": await spawns.machines()}
            case "models":
                told = await spawns.models(machine)
                return {
                    "models": {
                        name: (
                            one if isinstance(one, str) else [m.to_dict() for m in one]
                        )
                        for name, one in told.items()
                    }
                }
            case "reserve":
                return await spawns.reserve(
                    machine,
                    creature_id=body["creature_id"],
                    name=body["name"],
                    channels=body["channels"],
                )
            case "release":
                spawns.release(machine, body["ticket"])
                return {}
            case "call_off":
                await spawns.call_off(machine, body["order_id"])
                return {}
            case "files":
                return await spawns.take_files(
                    machine,
                    creature_id=body["creature_id"],
                    to=body["to"],
                    folder=body["folder"],
                    files=body["files"],
                )
        return await spawns.spawn(
            machine,
            creature_id=body["creature_id"],
            to=body["to"],
            order=body["order"],
            order_id=body.get("order_id", ""),
        )


@dataclass(eq=False)
class _Direct:
    """A message on its way; ``machine`` is the one it waits for, once known.

    ``team_comes``: it waits until the team is whole again.
    """

    caller_id: str
    graph_id: str
    to: str
    content: Any
    message_id: str
    waited: bool = False
    machine: str = ""
    target_id: str = ""
    refusal: str = ""
    team_comes: bool = False


def _packed(_key: Any, direct: _Direct) -> dict[str, Any]:
    return asdict(direct)


def _unpacked(data: Mapping[str, Any], _number: int) -> tuple[Any, _Direct]:
    direct = _Direct(**{**data, "waited": True})
    return (direct.caller_id, direct.to), direct


class TerrariumGroupAdapter:
    """Asks for the creatures of one machine, a worker or the host itself.

    A message for a machine that is away waits here.
    """

    def __init__(self, engine: "Terrarium", lab_node: LabNode) -> None:
        self._engine = engine
        self._node = lab_node
        self._held = HeldMessages(
            self._deliver, self._give_up, pack=_packed, unpack=_unpacked
        )
        # What tells the host that a start is called off.
        self._telling: set[asyncio.Task[Any]] = set()
        engine._group_link = self

    def detach(self) -> None:
        self._held.close()
        if getattr(self._engine, "_group_link", None) is self:
            self._engine._group_link = None

    @property
    def machine(self) -> str:
        return getattr(self._node, "client_id", None) or HOST_NODE_ID

    def _has_host(self) -> bool:
        """Whether this is the host, or a worker that is connected to it."""
        return self.machine == HOST_NODE_ID or bool(self._node.link)

    @property
    def reaches_managers(self) -> bool:
        """Whether the host may know a manager that this machine does not."""
        return self.machine != HOST_NODE_ID and self._has_host()

    async def parts(self, creature_id: str) -> list[dict[str, Any]] | None:
        try:
            answer = await self._ask(_PARTS, {"creature_id": creature_id})
        except Exception as exc:  # noqa: BLE001 - whatever failed, nothing is known
            logger.info("the host did not describe the group", reason=str(exc))
            return None
        if "parts" not in answer:
            logger.warning("the host refused the group", reason=str(answer))
            return None
        return answer["parts"]

    async def money(self, creature_id: str, to: str, word: str, value: Any) -> bool:
        body = {"creature_id": creature_id, "to": to, "word": word, "value": value}
        try:
            answer = await self._ask(_MONEY, body)
        except RequestRefusedError:
            # A host with an older KT.
            return True
        except Exception as exc:  # noqa: BLE001 - it is sent again
            logger.info("money of a team not told", reason=str(exc))
            return False
        return answer.get("done", True)

    async def allow_more(self, creature_id: str, to: str) -> bool:
        """Raise the limit of ``to`` on another machine, which holds a creature here.

        Whether it was raised; an error says why the other machine did not do it.
        """
        if not self._has_host():
            raise not_answered(AWAY, HOST_NODE_ID)
        body = {"creature_id": creature_id, "to": to}
        try:
            answer = await self._ask(_ALLOW_MORE, body, ALLOW_SECONDS)
        except (RequestRefusedError, ServiceNotAvailableError) as exc:
            raise ConflictError(too_old(HOST_NODE_ID)) from exc
        except RequestTimeoutError as exc:
            if not (kind := kind_of(exc)):
                raise
            raise not_answered(kind, HOST_NODE_ID) from exc
        if "failed" in answer:
            raise unpack_error(answer["failed"])
        if "error" in answer:
            raise ConflictError(answer["error"]["message"])
        return answer["allowed"]

    async def send(self, caller: Any, to: str, message: Any) -> SentDirect:
        caller_id, message_id = caller.creature_id, generate_message_id()
        direct = _Direct(caller_id, caller.graph_id, to, message, message_id)
        key = (caller_id, to)
        outcome = await self._held.send(key, direct)
        if outcome is Delivery.LOST:
            return SentDirect(to, refusal=direct.refusal or "message not delivered")
        if outcome is Delivery.HELD:
            machine = self._awaited(key)
            return SentDirect(
                to, direct.message_id, held_for=machine, team_comes=not machine
            )
        return SentDirect(direct.target_id, direct.message_id)

    def keep_on(self, shelf: MessageShelf) -> None:
        """Keep messages that wait on disk, and go on with those of before."""
        self._held.keep_on(shelf.line("direct"))

    def try_now(self) -> None:
        """Try again at once what waits: a machine may be back."""
        self._held.try_now()
        self._engine.money.try_now()

    def waiting_of(self, creature_id: str) -> list[str]:
        """Where the messages of a creature wait to go, one entry for each."""
        return [
            f"{one.to} on {machine}" if machine else f"{one.to}, who is coming back"
            for key, one in self._held.everything()
            if one.caller_id == creature_id
            for machine in (self._awaited(key),)
        ]

    def _awaited(self, key: Any) -> str:
        """The machine that the messages of a queue wait for; empty while their team is
        just coming back."""
        waiting = self._held.waiting(key)
        if waiting and waiting[0].team_comes:
            return ""
        return next(filter(None, (one.machine for one in waiting)), "the host")

    async def act(
        self, caller: Any, tool: str, args: dict[str, Any]
    ) -> ToolResult | None:
        answer = await self._change(_ACT, caller, tool, args)
        if answer is None:
            return None
        failed = answer.get("error")
        return ToolResult(
            output=answer.get("output") or "",
            error=failed["message"] if isinstance(failed, dict) else failed,
            exit_code=None if failed else 0,
        )

    async def drives(
        self, caller: Any, tool: str, args: dict[str, Any]
    ) -> DrivesElsewhere | None:
        answer = await self._change(_DRIVES, caller, tool, args)
        if answer is None:
            return None
        if "answers" not in answer:
            return DrivesElsewhere([], [], [answer["error"]["message"]])
        answers = answer["answers"]
        return DrivesElsewhere(
            results=[
                ToolResult(
                    output=one.get("output") or "",
                    error=one.get("error"),
                    exit_code=None if one.get("error") else 0,
                    metadata=one.get("metadata") or {},
                )
                for one in answers
            ],
            cards=[card for one in answers for card in one.get("cards") or ()],
            missing=answer["missing"],
        )

    async def _change(
        self, type_: str, caller: Any, tool: str, args: dict[str, Any]
    ) -> dict[str, Any] | None:
        """The host's answer; None only when nothing can have been changed."""
        if not self._has_host():
            return None
        body = {"creature_id": caller.creature_id, "tool": tool, "args": args}
        return await self._carry_out(type_, body, CHANGE_SECONDS)

    async def machines(self, caller: Any) -> list[str]:
        answer = await self._look_up(_MACHINES, {}) or {}
        return answer.get("machines", [])

    async def models(self, caller: Any) -> "dict[str, list[UsableModel] | str]":
        if not self._has_host():
            return {"other machines": _HOST_AWAY}
        try:
            answer = await self._ask(_MODELS, {})
        except (RequestRefusedError, ServiceNotAvailableError):
            return {"other machines": too_old(HOST_NODE_ID)}
        except Exception as exc:  # noqa: BLE001 - those of this machine are told
            logger.info("models of other machines not told", reason=str(exc))
            return {"other machines": _HOST_AWAY}
        return {
            name: one if isinstance(one, str) else [*map(model_of, one)]
            for name, one in answer["models"].items()
        }

    async def reserve(
        self, caller: Any, name: str, channels: list[str]
    ) -> dict[str, Any] | None:
        body = {"creature_id": caller.creature_id, "name": name, "channels": channels}
        answer = await self._look_up(_RESERVE, body) or {}
        return answer if "ticket" in answer or "refused" in answer else None

    async def release(self, ticket: str) -> None:
        await self._look_up(_RELEASE, {"ticket": ticket})

    async def send_folder(
        self, caller: Any, to: str, folder: str, files: dict[str, Any]
    ) -> str:
        for group in in_requests(files):
            body = {"creature_id": caller.creature_id, "to": to, "folder": folder}
            answer = await self._carry_out(
                _FILES, {**body, "files": group}, SPAWN_SECONDS
            )
            if answer is None:
                return HOST_SILENT
            if "error" in answer:
                return answer["error"]["message"]
            if "refused" in answer:
                return answer["refused"]
        return ""

    async def spawn(
        self, caller: Any, to: str, order: dict[str, Any]
    ) -> dict[str, Any] | None:
        if not self._has_host():
            return None
        order_id = uuid.uuid4().hex
        body = {"creature_id": caller.creature_id, "to": to, "order": order}
        body["order_id"] = order_id
        try:
            answer = await self._carry_out(_SPAWN, body, SPAWN_SECONDS)
        except asyncio.CancelledError:
            telling = asyncio.create_task(
                self._look_up(_CALL_OFF, {"order_id": order_id})
            )
            self._telling.add(telling)
            telling.add_done_callback(self._telling.discard)
            raise
        if answer is None or not isinstance(answer.get("error"), dict):
            return answer
        return {"refused": answer["error"]["message"]}

    async def _look_up(self, type_: str, body: dict[str, Any]) -> dict[str, Any] | None:
        """An answer of the host; None when it gives none, whatever the reason."""
        if not self._has_host():
            return None
        try:
            return await self._ask(type_, body)
        except Exception as exc:  # noqa: BLE001 - this machine goes on by itself
            logger.info("no answer from the host", asked=type_, reason=str(exc))
            return None

    async def _carry_out(
        self, type_: str, body: dict[str, Any], seconds: float
    ) -> dict[str, Any] | None:
        """Have the host change something; None when nothing can have been changed."""
        try:
            return await self._ask(type_, body, seconds)
        except (RequestRefusedError, ServiceNotAvailableError) as exc:
            logger.info("the host does not run group tools now", reason=str(exc))
            return None
        except RequestFailedError as exc:
            return error_body("failed", f"the host failed: {exc}")
        except RequestTimeoutError as exc:
            logger.warning("no answer from the host", asked=type_, reason=str(exc))
            return error_body("no_answer", _UNSURE)

    async def _ask(
        self, type_: str, body: dict[str, Any], seconds: float = REQUEST_SECONDS
    ) -> dict[str, Any]:
        return await self._node.request(
            to_node=HOST_NODE_ID,
            namespace=NAMESPACE,
            type=type_,
            body=body,
            timeout=seconds,
        )

    async def _deliver(self, _key: Any, direct: _Direct) -> Delivery:
        """Try once. One that waited goes on waiting while its sender's session does
        not run and while the creature it is for may come back.
        """
        caller = self._engine._creatures.get(direct.caller_id)
        if caller is not None:
            direct.graph_id = caller.graph_id
        elif direct.waited:
            return absent_sender(self._engine, direct.graph_id)
        body = {
            "creature_id": direct.caller_id,
            "to": direct.to,
            "message": direct.content,
            "message_id": direct.message_id,
        }
        try:
            answer = await self._ask(_SEND, body)
        except ServiceNotAvailableError as exc:
            # A host that stops serves its other parts for a moment longer.
            if direct.waited:
                return Delivery.HELD
            direct.refusal = str(exc)
            return Delivery.LOST
        except (RequestFailedError, RequestRefusedError) as exc:
            direct.refusal = str(exc)
            return Delivery.LOST
        except Exception:  # noqa: BLE001 - no answer: the host is away
            direct.waited, direct.team_comes = True, False
            return Delivery.HELD
        if answer.get("to"):
            direct.target_id = answer["to"]
            return Delivery.ARRIVED
        if answer.get("away"):
            direct.waited, direct.machine = True, answer["away"]
            direct.team_comes = False
            return Delivery.HELD
        # Not all of the team is there again, or the host does not know the sender yet.
        comes = answer.get("coming") or error_kind(answer) == _NOT_THERE
        if comes or (answer.get("may_return") and direct.waited):
            direct.waited = True
            missed = ", ".join(answer.get("missed") or ())
            direct.machine = missed or direct.machine
            direct.team_comes = not direct.machine
            return Delivery.HELD
        error = answer.get("error") or {}
        direct.refusal = (
            answer.get("refused") or answer.get("unknown") or error.get("message", "")
        )
        return Delivery.LOST

    async def _give_up(self, _key: Any, direct: _Direct) -> bool:
        """Tell the sender of a held message that it did not arrive."""
        logger.warning(
            "direct message given up", to=direct.to, message_id=direct.message_id
        )
        text = (
            f"Your message {direct.message_id} to {direct.to!r} was not delivered: "
            f"{direct.refusal}."
        )
        return await tell_sender(
            self._engine, direct.caller_id, direct.graph_id, text, direct.content
        )


__all__ = ["NAMESPACE", "TerrariumGroupAdapter", "TerrariumGroupHostAdapter"]
