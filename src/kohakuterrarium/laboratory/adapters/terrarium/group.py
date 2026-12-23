"""The group tools of a graph on several machines, between a worker and the host."""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.channel import generate_message_id
from kohakuterrarium.core.events import create_error_event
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
from kohakuterrarium.laboratory._internal.protocol import HOST_NODE_ID
from kohakuterrarium.laboratory.delivery.held import Delivery, HeldMessages
from kohakuterrarium.laboratory.protocols import LabNode
from kohakuterrarium.modules.tool.base import ToolResult
from kohakuterrarium.terrarium.tools.across import DrivesElsewhere, SentDirect
from kohakuterrarium.utils.limits import limits_of
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium
    from kohakuterrarium.terrarium.multi_node.group.host import GroupHost

logger = get_logger(__name__)

NAMESPACE = "terrarium.group"
_PARTS = "parts"
_SEND = "send"
_ACT = "act"
_DRIVES = "drives"
_MACHINES = "machines"
_RESERVE = "reserve"
_RELEASE = "release"
_SPAWN = "spawn"
_NOT_THERE = "not_there"

REQUEST_SECONDS = 15.0
# A change may stop a creature on another machine and wait for a change before it.
CHANGE_SECONDS = 120.0
# A start may send a folder over, load a model and wait for a change before it.
SPAWN_SECONDS = 240.0
_QUOTED_CHARS = 200
_UNSURE = (
    "the host stopped answering, so it is not known whether this was done; "
    "group_status shows it once the host is back"
)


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
                case "machines" | "reserve" | "release" | "spawn":
                    return await self._spawning(msg.sender_node, msg.type, body)
        except PermissionError as exc:
            return error_body(_NOT_THERE, str(exc))
        return error_body("unknown_type", f"unknown group request {msg.type!r}")

    async def _spawning(
        self, machine: str, type_: str, body: dict[str, Any]
    ) -> dict[str, Any]:
        spawns = self._group.spawns
        match type_:
            case "machines":
                return {"machines": await spawns.machines(body["principal"])}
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
        return await spawns.spawn(
            machine,
            creature_id=body["creature_id"],
            to=body["to"],
            order=body["order"],
            principal=body["principal"],
        )


@dataclass(eq=False)
class _Direct:
    """A message on its way; ``machine`` is the one it waits for."""

    caller_id: str
    to: str
    content: Any
    message_id: str
    machine: str = ""
    target_id: str = ""
    refusal: str = ""


class TerrariumGroupAdapter:
    """Asks on a worker; a message for a machine that is away waits here."""

    def __init__(self, engine: "Terrarium", lab_node: LabNode) -> None:
        self._engine = engine
        self._node = lab_node
        self._held = HeldMessages(self._deliver, self._give_up)
        engine._group_link = self

    def detach(self) -> None:
        self._held.close()
        if getattr(self._engine, "_group_link", None) is self:
            self._engine._group_link = None

    @property
    def machine(self) -> str:
        return str(getattr(self._node, "client_id", "") or "")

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

    async def send(self, caller: Any, to: str, message: Any) -> SentDirect:
        direct = _Direct(caller.creature_id, to, message, generate_message_id())
        key = (caller.creature_id, to)
        outcome = await self._held.send(key, direct)
        if outcome is Delivery.LOST:
            return SentDirect(to, refusal=direct.refusal or "message not delivered")
        if outcome is Delivery.HELD:
            waiting = [one.machine for one, _left in self._held.waiting(key)]
            machine = next(filter(None, waiting), "the host")
            return SentDirect(to, direct.message_id, held_for=machine)
        return SentDirect(direct.target_id, direct.message_id)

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
        if not self._node.link:
            return None
        body = {"creature_id": caller.creature_id, "tool": tool, "args": args}
        return await self._carry_out(type_, body, CHANGE_SECONDS)

    async def machines(self, caller: Any) -> list[str]:
        body = {"principal": _principal(caller)}
        answer = await self._look_up(_MACHINES, body) or {}
        return answer.get("machines", [])

    async def reserve(
        self, caller: Any, name: str, channels: list[str]
    ) -> dict[str, Any] | None:
        body = {"creature_id": caller.creature_id, "name": name, "channels": channels}
        answer = await self._look_up(_RESERVE, body) or {}
        return answer if "ticket" in answer or "refused" in answer else None

    async def release(self, ticket: str) -> None:
        await self._look_up(_RELEASE, {"ticket": ticket})

    async def spawn(
        self, caller: Any, to: str, order: dict[str, Any]
    ) -> dict[str, Any] | None:
        if not self._node.link:
            return None
        body = {
            "creature_id": caller.creature_id,
            "to": to,
            "order": order,
            "principal": _principal(caller),
        }
        answer = await self._carry_out(_SPAWN, body, SPAWN_SECONDS)
        if answer is None or not isinstance(answer.get("error"), dict):
            return answer
        return {"refused": answer["error"]["message"]}

    async def _look_up(self, type_: str, body: dict[str, Any]) -> dict[str, Any] | None:
        """An answer of the host; None when it gives none, whatever the reason."""
        if not self._node.link:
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
        """Try once. A creature that is not found is waited for once it was away."""
        body = {
            "creature_id": direct.caller_id,
            "to": direct.to,
            "message": direct.content,
            "message_id": direct.message_id,
        }
        try:
            answer = await self._ask(_SEND, body)
        except (
            RequestFailedError,
            RequestRefusedError,
            ServiceNotAvailableError,
        ) as exc:
            direct.refusal = str(exc)
            return Delivery.LOST
        except Exception:  # noqa: BLE001 - no answer: the host is away
            direct.machine = direct.machine or "the host"
            return Delivery.HELD
        if answer.get("to"):
            direct.target_id = answer["to"]
            return Delivery.ARRIVED
        if answer.get("away"):
            direct.machine = answer["away"]
            return Delivery.HELD
        missing = "unknown" in answer or error_kind(answer) == _NOT_THERE
        if missing and direct.machine:
            return Delivery.HELD
        error = answer.get("error") or {}
        direct.refusal = (
            answer.get("refused") or answer.get("unknown") or error.get("message", "")
        )
        return Delivery.LOST

    def _give_up(self, _key: Any, direct: _Direct) -> None:
        """Tell the sender of a held message that it did not arrive."""
        logger.warning(
            "direct message given up", to=direct.to, message_id=direct.message_id
        )
        sender = self._engine._creatures.get(direct.caller_id)
        if sender is None or not sender.is_running:
            return
        reason = direct.refusal or f"{direct.machine} stayed away too long"
        text = (
            f"Your message {direct.message_id} to {direct.to!r} was not delivered: "
            f"{reason}. The message was: {str(direct.content)[:_QUOTED_CHARS]}"
        )
        sender.agent.post_event(create_error_event("message_not_delivered", text))


def _principal(caller: Any) -> str | None:
    """The account whose limits a creature has; None for one without limits."""
    limits = limits_of(caller)
    return limits.principal if limits is not None else None


__all__ = ["NAMESPACE", "TerrariumGroupAdapter", "TerrariumGroupHostAdapter"]
