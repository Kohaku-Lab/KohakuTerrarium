"""The drives on the Work page: one with its progress, and what can be done with it."""

import re
from typing import TYPE_CHECKING, Any

from kohakutui.ui import KV, Markdown, Node, Picker, Prompt, Text

from kohakuterrarium.builtins.cli_rich.dialogs.drive.format import (
    TERMINAL_STATUSES,
    enabled_actions,
    next_wake,
    project_view,
)
from kohakuterrarium.builtins.ktui.format import one_line
from kohakuterrarium.builtins.ktui.pages.work.detail import Detail, when
from kohakuterrarium.builtins.ktui.remote_drives import drive_service, finish, go_on
from kohakuterrarium.builtins.ktui.words import reason_of, say
from kohakuterrarium.terrarium.drive.goal import build_goal_spec
from kohakuterrarium.terrarium.drive.models import ActorRef, DriveStatus
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DrivePatch
from kohakuterrarium.terrarium.drive.standing import standing_word, stop_text
from kohakuterrarium.terrarium.drive.status_change import actor_text
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell

logger = get_logger(__name__)

SHOWN = 12
# What the pause key does, by what the drive accepts.
RUN_ACTIONS = ("pause", "resume", "restart")
USER = {"actor": ActorRef("user", "local"), "is_privileged": True}
TARGETS = {
    "pause": DriveStatus.PAUSED,
    "resume": DriveStatus.ACTIVE,
    "restart": DriveStatus.ACTIVE,
    "cancel": DriveStatus.CANCELLED,
}
# What is asked for by the budget that is used up.
MORE = {
    "turns": "How many more runs",
    "tool_calls": "How many more tool calls",
    "time": "How many more minutes",
}

# What became of a delivery to the creature, and what it was sent for.
STATES = {
    "pending": "not sent yet",
    "claimed": "on its way",
    "admitted": "delivered",
    "acknowledged": "received",
    "retry_wait": "is tried again",
    "dead_letter": "could not be delivered",
    "superseded": "a newer one replaced it",
}
REASONS = {
    "activated": "it begins",
    "ready": "it can go on",
    "retry": "a new try",
    "resume": "it goes on",
    "recovery": "sent again after a restart",
    "reassigned": "another creature has it now",
    "dependency_ready": "what it waited for is done",
    "manual_wake": "woken by hand",
}


class Goals:
    """The calls behind the drive keys; every one says how it went."""

    def __init__(self, shell: "KtuiShell"):
        self.shell = shell

    @property
    def available(self) -> bool:
        return getattr(self.shell.engine, "drives", None) is not None

    @property
    def service(self) -> Any:
        return drive_service(self.shell.engine)

    async def create(self, cid: str) -> None:
        """Asks for the objective of a drive for a creature."""
        shell = self.shell
        if not self.available:
            shell.app.notify(say("this session has no drive runtime"), "warning")
            return
        entry = shell.entries[cid]
        objective = await self._objective(
            say("New drive for {name}", name=entry.view.name)
        )
        if not objective:
            return
        remote = getattr(shell.engine, "remote_drives", None)
        if remote is not None:
            await remote.create_goal(objective, cid)
        else:
            actor, graph_id = USER["actor"], entry.creature.graph_id
            request = CreateDriveRequest(
                kind="goal",
                title=objective[:120],
                scope_type="graph",
                scope_id=graph_id or "",
                owner=actor,
                owner_scope="actor",
                created_by=actor,
                spec=build_goal_spec(objective),
                assignee_creature_id=cid,
            )
            await self.service.create_drive(
                request, graph_id=graph_id, actor=actor, operator=True
            )
        shell.app.notify(
            say("new drive: {objective}", objective=one_line(objective, 60)), "success"
        )

    async def _objective(self, title: str, value: str = "") -> str:
        field = {
            "name": "objective",
            "label": say("Objective"),
            "hint": say("what should be achieved"),
            "value": value,
        }
        values = await self.shell.forms.ask(title, [field])
        return str((values or {}).get("objective") or "").strip()

    async def menu(self, drive_id: str) -> None:
        """Everything that can be done with a drive, in a list."""
        view = await self.service.get_drive(drive_id, **USER)
        if view is None:
            return
        row = project_view(view)
        items = [
            {"label": say(a["label"]), "value": a["id"]} for a in enabled_actions(row)
        ]
        if (stopped := row["stopped"]) and "transition" in row["allowed_actions"]:
            onward = "give it more…" if stopped["limit"] else "let it go on"
            items = [
                {"label": say(onward), "value": "go_on"},
                {"label": say("it is done"), "value": "finish"},
                *(item for item in items if item["value"] not in ("resume", "wake")),
            ]
        if row["status"] not in TERMINAL_STATUSES:
            items.append({"label": say("edit the objective"), "value": "edit"})
            items.append({"label": say("assign to…"), "value": "assign"})
            if row.get("assignee_creature_id"):
                items.append({"label": say("unassign"), "value": "unassign"})
        deliveries = await self.service.list_drive_deliveries(drive_id, **USER)
        items += [
            {
                "label": say(
                    "replay the failed delivery · {why}", why=say(REASONS[d.reason])
                ),
                "detail": one_line(d.last_error or "", 60) or None,
                "value": f"replay:{d.delivery_id}",
            }
            for d in deliveries[-SHOWN:]
            if d.state == "dead_letter"
        ]
        if not items:
            self.shell.app.notify(say("nothing to do with this one any more"), "info")
            return
        title = one_line(str(row["title"]), 60)
        picked = await self.shell.panel(Picker(items=items, title=title))
        if picked:
            await self.act(drive_id, str(picked))

    async def act(self, drive_id: str, action: str) -> None:
        """``pause_resume``, ``edit`` or an id of :meth:`menu`."""
        shell = self.shell
        try:
            view = await self.service.get_drive(drive_id, **USER)
            if view is None:
                shell.app.notify(say("this drive no longer exists"), "warning")
                return
            done = await self._act(view, action)
        except Exception as exc:
            logger.warning("drive action failed", action=action, error=str(exc))
            shell.app.notify(
                say("drive: {why}", why=one_line(reason_of(exc), 300)), "error"
            )
            return
        if done:
            shell.app.notify(done, "success")

    async def _act(self, view: Any, action: str) -> str:
        """What to say about it; empty when the user gave it up."""
        record, service = view.record, self.service
        known = {**USER, "expected_revision": record.revision}
        if action == "pause_resume":
            can = {a["id"] for a in enabled_actions(project_view(view))}
            action = next((a for a in RUN_ACTIONS if a in can), "")
            if not action:
                raise ValueError(say("it can be neither paused nor resumed now"))
        match action:
            case "go_on":
                return await self._go_on(view)
            case "finish":
                await finish(service, record.drive_id)
                return say("drive: {status}", status=say("completed"))
            case "edit":
                return await self._edit(record, known)
            case "progress":
                note = await self.shell.panel(
                    Prompt(
                        question=say("Progress to record"),
                        placeholder=say("what happened"),
                    )
                )
                if not str(note or "").strip():
                    return ""
                await service.report_drive_progress(
                    record.drive_id, summary=str(note).strip(), evidence=None, **USER
                )
                return say("drive: progress recorded")
            case "assign":
                entries = self.shell.entries
                items = [
                    {"label": e.view.name, "value": cid} for cid, e in entries.items()
                ]
                cid = await self.shell.panel(
                    Picker(items=items, title=say("Assign it to"))
                )
                if not cid:
                    return ""
                creature = entries[str(cid)].creature
                await service.assign_drive(
                    record.drive_id, str(cid), creature.graph_id, **known
                )
                return say(
                    "drive: assigned to {name}", name=entries[str(cid)].view.name
                )
            case "unassign":
                await service.unassign_drive(record.drive_id, **known)
                return say("drive: unassigned")
            case "wake":
                await service.wake_drive(record.drive_id, **known)
                return say("drive: woken")
            case _ if action.startswith("replay:"):
                graph_id = record.scope_id or self.shell.focused.creature.graph_id
                await service.replay_drive_delivery(
                    action.removeprefix("replay:"), graph_id=graph_id, **USER
                )
                return say("drive: delivery sent again")
        await service.transition_drive(record.drive_id, TARGETS[action], **known)
        return say("drive: {status}", status=say(TARGETS[action].value))

    async def _go_on(self, view: Any) -> str:
        """Its next turn; a used-up budget first gets as much again as it had."""
        stopped, more = view.stopped or {}, None
        if limit := stopped.get("limit"):
            unit = 60 if stopped["reason"] == "time" else 1
            field = {
                "name": "more",
                "label": say(MORE[stopped["reason"]]),
                "value": f"{max(1, limit // unit):.0f}",
            }
            values = await self.shell.forms.ask(stop_text(stopped, say), [field])
            given = str((values or {}).get("more") or "").strip()
            if not given:
                return ""
            if not given.isdecimal() or not int(given):
                raise ValueError(say("a number is needed here"))
            more = int(given) * unit
        await go_on(self.service, view.record.drive_id, more)
        return say("drive: it goes on")

    async def _edit(self, record: Any, known: dict) -> str:
        spec = dict(record.spec or {})
        before = str(spec.get("objective") or record.title)
        objective = await self._objective(say("Edit the drive"), before)
        if not objective or objective == before:
            return ""
        patch = DrivePatch(title=objective[:120], spec={**spec, "objective": objective})
        await self.service.update_drive(record.drive_id, patch, **known)
        return say("drive: changed")


class GoalDetail(Detail):
    """A drive: what it is for, where it stands, its last notes and deliveries."""

    def __init__(self, shell: "KtuiShell", goals: Goals, row: dict):
        super().__init__(shell)
        self.goals, self.row = goals, row
        self._nodes: list[Node] = []
        self._drawn: Any = None
        self._read = shell.spawn(self._load())

    def close(self) -> None:
        self._read.cancel()

    def update(self, row: dict) -> None:
        """The drive as the list last read it; anything new is looked up again."""
        if row != self.row and self._read.done():
            self.row = row
            self._read = self.shell.spawn(self._load())

    def facts(self) -> str:
        wake = _wake(next_wake(self.row))
        cid = str(self.row.get("assignee_creature_id") or "")
        entry = self.shell.entries.get(cid)
        name = entry.view.name if entry else cid
        who = say("for {name}", name=name) if cid else say("for nobody yet")
        stopped = stop_text(self.row["stopped"], say)
        parts = [stopped or say(standing_word(self.row)), who]
        if wake:
            parts.append(say("next look {wake}", wake=wake))
        return " · ".join(parts)

    async def _load(self) -> None:
        drive_id, service = str(self.row["drive_id"]), self.goals.service
        try:
            view = await service.get_drive(drive_id, **USER)
            progress = await service.list_drive_progress(drive_id, **USER)
            deliveries = await service.list_drive_deliveries(drive_id, **USER)
            audit = await service.list_drive_audit(drive_id, **USER)
        except Exception as exc:
            self._draw([Text(say("drive not read: {why}", why=exc), tone="error")])
            return
        if view is None:
            self._draw([Text(say("this drive no longer exists"), tone="muted")])
            return
        names = {cid: e.view.name for cid, e in self.shell.entries.items()}
        self._draw(_body(view, progress, deliveries, _history(audit, names)))

    def _draw(self, parts: list) -> None:
        if parts == self._drawn:
            return
        self._drawn = parts
        with self.shell.app.batch():
            for node in self._nodes:
                node.remove()
            self._nodes = [self.doc.add(part) for part in parts]


def _wake(text: str) -> str:
    """``in 5m`` in the language of the user."""
    found = re.fullmatch(r"in (\d+)([smhd])", text)
    return say(f"in {{n}}{found[2]}", n=found[1]) if found else say(text)


def _history(audit: list, names: dict[str, str]) -> list[str]:
    """Every change of the status: when, from what to what, and by whom."""
    changes = [a for a in audit if a.after_status not in (None, a.before_status)]
    return [
        f"{when(a.created_at)}  "
        + (f"{say(a.before_status.value)} → " if a.before_status else "")
        + f"{say(a.after_status.value)} · {say(actor_text(a.actor.format(), names))}"
        for a in changes[-SHOWN:]
    ]


def _body(view: Any, progress: list, deliveries: list, history: list[str]) -> list:
    record = view.record
    spec = record.spec if isinstance(record.spec, dict) else {}
    parts: list[Any] = [Markdown(source=str(spec.get("objective") or record.title))]
    fields = [
        {"label": say(label), "value": "\n".join(spec[key])}
        for label, key in (
            (say("done when"), "success_criteria"),
            ("limits", "constraints"),
        )
        if spec.get(key)
    ]
    if record.status_reason:
        fields.append({"label": say("reason"), "value": str(record.status_reason)})
    if view.stopped and view.stopped["last"]:
        fields.append({"label": say("last result"), "value": view.stopped["last"]})
    if fields:
        parts.append(KV(fields=fields))
    notes = [f"{when(p.created_at)}  {p.summary}" for p in progress[-SHOWN:]]
    sent = [
        f"{when(d.created_at)}  {say(STATES[d.state])} · {say(REASONS[d.reason])}"
        + (f" · {say('attempt {attempt}', attempt=d.attempt)}" if d.attempt else "")
        + (f" · {one_line(d.last_error, 60)}" if d.last_error else "")
        for d in deliveries[-SHOWN:]
    ]
    for title, lines in (
        (say("Progress"), notes),
        (say("Status"), history),
        (say("Deliveries"), sent),
    ):
        if lines:
            parts.append(Text(say(title), bold=True))
            parts.append(Text("\n".join(reversed(lines))))
    return parts
