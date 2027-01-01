"""Stand-ins for the engine, creatures and agents of a session that runs in a KT server, so
the shell drives a remote session as it drives a local one (``remote.py`` carries the
connection). Each stand-in has what ktui reads and calls; actions become the server's REST
routes or chat-socket frames: messages, replies, commands, interrupt / stop / background,
model and folder, modules, re-runs and versions of past messages, channels and graph edits,
drives (``remote_drives.py``).
"""

import asyncio
import time
from collections.abc import Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any
from urllib.parse import quote, urlsplit
from uuid import uuid4

from kohakuterrarium.terminal.ktui.remote.absence import (
    Absence,
    absence_in,
    absence_of,
    place_of,
)
from kohakuterrarium.terminal.ktui.remote.adding import RemoteAdding
from kohakuterrarium.terminal.ktui.remote.drives import RemoteDrives
from kohakuterrarium.terminal.ktui.remote.errors import RemoteError
from kohakuterrarium.terminal.ktui.remote.files import RemoteFiles
from kohakuterrarium.terminal.ktui.remote.history import RemoteHistory
from kohakuterrarium.terminal.ktui.remote.outbox import INPUT, Letter
from kohakuterrarium.terminal.ktui.remote.parts import (
    RemoteChannel,
    RemoteInlineStates,
    RemoteModules,
    RemoteTriggers,
    RemoteWidgets,
)
from kohakuterrarium.terminal.ktui.remote.shell import RemoteShellLine
from kohakuterrarium.terminal.ktui.splits import Moved
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    MediaPlace,
    of_this_computer,
)
from kohakuterrarium.terminal.ktui.history.turns import versions_at
from kohakuterrarium.terminal.ktui.words import say
from kohakuterrarium.llm.profiles.access import normalize_capabilities
from kohakuterrarium.builtins.user_commands.model import KEY
from kohakuterrarium.builtins.user_commands.model_pictures import WORD as PICTURES
from kohakuterrarium.modules.user_command.base import ui_notify
from kohakuterrarium.session.machines.holder import HOST_NODE
from kohakuterrarium.skills.registry import Skill, SkillRegistry
from kohakuterrarium.terrarium.graph.topology import Attendance
from kohakuterrarium.utils.network.host_api import is_loopback
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.network.address import named
from kohakuterrarium.utils.wording.language import system_language

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.remote.session import RemoteSession

# What ``/model`` does besides switching the model.
_OF_MODEL = (KEY, PICTURES)

logger = get_logger(__name__)

NOT_HERE = "not available while attached to a server (use the web UI)"


class NotAttachedLocally(RuntimeError):
    """An action only a local engine can do."""

    def __init__(self) -> None:
        super().__init__(say(NOT_HERE))


@dataclass
class RemoteGraph:
    """The shape ktui reads from a graph: channels, members and their edges."""

    graph_id: str
    creature_ids: list[str] = field(default_factory=list)
    channels: dict[str, Any] = field(default_factory=dict)
    listen_edges: dict[str, set[str]] = field(default_factory=dict)
    send_edges: dict[str, set[str]] = field(default_factory=dict)
    parent_links: dict[str, str] = field(default_factory=dict)


@dataclass
class CommandResult:
    output: str = ""
    error: str | None = None
    data: Any = None
    consumed: bool = True
    success: bool = True
    # Under which the server tells all who watch of it.
    answer_id: str = ""


class RemoteRouter:
    """The agent's output router: ktui's output sits in ``default_output``; replies to
    questions and approvals go back over the chat socket."""

    def __init__(self, agent: "RemoteAgent"):
        self.agent = agent
        self._output: Any = None
        self.inline_ui = RemoteInlineStates(agent)
        self.widgets = RemoteWidgets(agent)

    @property
    def default_output(self) -> Any:
        return self._output

    @default_output.setter
    def default_output(self, output: Any) -> None:
        # as KT's router does: the output answers questions through this router
        self._output = output
        if output is not None:
            object.__setattr__(output, "_router", self)

    @property
    def machine(self) -> str:
        """The machine that what it asks about is done on; empty for the server's own."""
        return self.agent.session.home_of(self.agent.creature_id)

    @property
    def away_at(self) -> str:
        """The machine of the creature while that is away: it gets an answer later."""
        away = self.agent.absence
        return away.machine if away is not None else ""

    def submit_reply_with_status(self, reply: Any) -> tuple[bool, str]:
        text = (reply.values or {}).get("text")
        if text:
            self.agent.session.typed_answers[reply.event_id] = str(text)
        frame = {
            "type": "ui_reply",
            "event_id": reply.event_id,
            "action_id": reply.action_id,
            "values": dict(reply.values or {}),
            "target": self.agent.config.name,
            # by this the server knows an answer that comes a second time
            "ts": time.time(),
        }
        if (away := self.agent.absence) is not None:
            # the socket reaches only who is there; the server keeps this one
            later = self.agent.answer_later(frame, str(text or ""), away)
            self.agent.session.spawn(later)
            return True, "waits"
        self.agent.session.send_frame(frame, str(text or ""))
        return True, "sent"


class RemoteOutage:
    """The buttons on a wait for a model's service, in the server."""

    def __init__(self, agent: "RemoteAgent"):
        self._agent = agent

    def try_now(self) -> None:
        self._tell(stop=False)

    def stop_trying(self) -> None:
        self._tell(stop=True)

    def _tell(self, stop: bool) -> None:
        session = self._agent.session
        session.spawn(session.post(self._agent._path("outage"), {"stop": stop}))


class RemoteWorkspace:
    def __init__(self, agent: "RemoteAgent"):
        self.agent = agent

    def get(self) -> str:
        return self.agent.pwd

    def set(self, path: str) -> str:
        agent = self.agent
        agent.session.spawn(agent.set_working_dir(path))
        return path

    async def switch(self, path: str) -> str:
        """:meth:`set`, waiting for the server's answer; raises when it refuses."""
        await self.agent.set_working_dir(path)
        return self.agent.pwd or path


def in_turn(info: dict) -> bool:
    """Whether a creature of the server's list is in a turn; nobody knows that of one whose
    machine is away. Its ``turn`` also counts as running while only a job does."""
    state = (info.get("turn") or {}).get("state")
    works = info.get("is_processing", True)
    return absence_in(info) is None and works and state in ("running", "waiting")


def _config_notes(info: dict) -> list[str]:
    """What the config of a creature says in vain; an older server names nothing."""
    return [str(note.get("text", "")) for note in info.get("config_notes") or []]


class RemoteAgent:
    def __init__(self, session: "RemoteSession", info: dict):
        self.session = session
        self.creature_id = str(info.get("creature_id") or info.get("agent_id") or "")
        self.config = SimpleNamespace(
            name=str(info.get("name", "")), model=str(info.get("model", ""))
        )
        self.llm_name = str(info.get("llm_name", "") or "")
        self.access: dict[str, Any] = _access(info)
        self.config_notes = _config_notes(info)
        self.standing = list(info.get("standing") or [])
        self.pwd = str(info.get("pwd", "") or "")
        # the place its tools work at, as ``Hands.to_dict`` has it
        self.works_at: dict[str, Any] | None = info.get("works_at")
        self._running = bool(info.get("running", True))
        self.processing = in_turn(info)
        self.output_router = RemoteRouter(self)
        self.workspace = RemoteWorkspace(self)
        self.outage = RemoteOutage(self)
        self.files = RemoteFiles(self)
        self.executor = SimpleNamespace(_working_dir=self.pwd)
        # the history last read from the server, for message actions and versions
        self.session_store = RemoteHistory()
        # what was said up to this frame was drawn from it
        self.shown_up_to = 0
        # the version chosen per turn, as last read from the server with the history
        self._branch_view: dict[int, int] = {}
        self.input = SimpleNamespace(_user_commands={})
        self.plugins = None
        self.trigger_manager = RemoteTriggers()
        # read from the server with the creature list: its env, prompt
        self.remote_env: dict[str, str] | None = None
        self.system_prompt = ""
        # its memory as last read, the newest note first
        self.remote_memory: dict[str, Any] = {"notes": [], "kept": None, "team": False}
        # the turn the server is on (from its frames), for <ui> block state
        self._turn_index: int | None = None
        self._branch_id: int | None = None
        # the turn and version that began last
        self._begun: tuple[int, int] | None = None
        # commands and re-runs from here that go on
        self._from_here = 0
        self._commands: dict[str, Any] = {}
        self.skills = SkillRegistry()

    def update(self, info: dict) -> None:
        self.config.name = str(info.get("name") or self.config.name)
        self.config.model = str(info.get("model", "") or self.config.model)
        self.llm_name = str(info.get("llm_name", "") or self.llm_name)
        self.access = _access(info)
        self.config_notes = _config_notes(info)
        self.standing = list(info.get("standing") or [])
        self.pwd = str(info.get("pwd", "") or self.pwd)
        self.works_at = info.get("works_at")
        self.executor._working_dir = self.pwd
        self._running = bool(info.get("running", self._running))

    def _path(self, tail: str) -> str:
        return f"/api/sessions/{named(self.session.session_id)}/creatures/{named(self.creature_id)}/{tail}"

    @property
    def in_turn(self) -> bool:
        """Whether a turn runs on the server."""
        return self.processing

    @property
    def absence(self) -> Absence | None:
        """Set while its machine is away."""
        return absence_of(self.session.creatures.get(self.creature_id))

    def llm_identifier(self) -> str:
        return self.llm_name or self.config.model

    @property
    def on_the_way(self) -> set[str]:
        """The messages from here that the server is not known to have."""
        return self.session.outbox.messages

    @contextmanager
    def _asked_here(self) -> Iterator[None]:
        """A turn that is answered again while this lasts was asked for here."""
        self._from_here += 1
        try:
            yield
        finally:
            self._from_here -= 1

    def begins(self, turn: int, branch: int) -> bool:
        """Notes that this version of a turn begins; whether another client has a turn
        answered again that was answered before."""
        begun, self._begun = self._begun, (turn, branch)
        if self._from_here or begun == (turn, branch):
            return False
        # Turns that came and went in a gap are known from the history only.
        last = max(begun[0] if begun else 0, self.session_store.last_turn)
        return turn <= last and branch not in versions_at(self, turn)[0]

    # -- talking --------------------------------------------------------

    async def inject_input(
        self, content: Any, source: str = "cli", pending_id: str | None = None
    ) -> None:
        """Sends a message; returns once the server has it."""
        if isinstance(content, list):
            # attachments travel as content-part dicts
            content = [p.to_dict() if hasattr(p, "to_dict") else p for p in content]
        typed = content if isinstance(content, str) else _text_in(content)
        frame = {
            "type": "input",
            "content": content,
            "target": self.config.name,
            "by": "ktui",
        }
        if pending_id:
            frame["event_id"] = pending_id
        if (away := self.absence) is None:
            bring = RemoteFiles.needed(content)
            letter = self.session.send_frame(frame, typed, ready=not bring)
            if bring:
                self.session.spawn(self._bring(letter))
            await letter.answered.wait()
            return
        # the socket reaches only who is there; the server keeps this one
        body = {"content": content, "event_id": pending_id or uuid4().hex, "by": "ktui"}
        self.session.spawn(self._send_later(body, typed, away))

    def shell_line(self, line: str) -> RemoteShellLine:
        """A ``!`` command, to run where the creature is."""
        return RemoteShellLine(self, line)

    async def _bring(self, letter: Letter) -> None:
        """Has the files of a message where the creature is, then lets it go."""
        try:
            sent = letter.frame["content"]
            content = await self.files.brought(sent)
        except (OSError, RemoteError):
            self._not_sent(letter.frame.get("event_id"))
            raise
        letter.frame["content"] = content
        letter.shown = of_this_computer(sent, content)
        self.session.outbox.release(letter)

    def _not_sent(self, pending_id: Any) -> None:
        self.session.outbox.answer(INPUT, pending_id)
        self.session.on_refused(str(pending_id or ""))

    async def _send_later(
        self, body: dict[str, Any], typed: str, away: Absence
    ) -> None:
        try:
            body["content"] = await self.files.brought(body["content"])
            sent = await self.session.post_surely(self._path("input"), body, typed)
        except (OSError, RemoteError):
            self._not_sent(body["event_id"])
            raise
        if sent.get("waiting"):
            self.session.input_waits(away.machine, away.why if away.failed else "")

    async def answer_later(
        self, frame: dict[str, Any], typed: str, away: Absence
    ) -> None:
        """Gives the server an answer for the machine that is away."""
        session, body = self.session, {"answers": [frame]}
        settled = {"event_id": frame["event_id"]}
        try:
            sent = await session.post_surely(self._path("input/answers"), body, typed)
        except RemoteError:
            session.answer_settled({**settled, "status": "unknown"})
            raise
        session.answer_settled(settled)
        if sent.get("waiting"):
            session.answer_waits(away.machine, away.why if away.failed else "")

    def interrupt(self, *, send_now: bool | str = False) -> None:
        self.session.spawn(self._stop({"send_now": send_now} if send_now else None))

    async def _stop(self, body: dict | None) -> None:
        with self.session.line.doing(say("the stop is on its way")):
            await self.session.post(self._path("interrupt"), body)

    def cancel_pending(self, pending_id: str) -> bool:
        outbox = self.session.outbox
        if outbox.take_back(pending_id):
            return True
        # the server may have it or not; it does not get it again
        outbox.answer(INPUT, pending_id)
        if self.absence is not None:
            path = self._path(f"input/{pending_id}")
            self.session.spawn(self.session.delete(path))
            return True
        self.session.send_frame(
            {
                "type": "input_cancel",
                "event_id": pending_id,
                "target": self.config.name,
            }
        )
        return True

    def _cancel_job(self, job_id: str, name: str = "") -> None:
        self.session.spawn(self.session.post(self._path(f"tasks/{job_id}/stop")))

    def _promote_handle(self, job_id: str) -> bool:
        self.session.spawn(self.session.post(self._path(f"promote/{job_id}")))
        return True

    async def allow_more(self) -> bool:
        """Have it go on beyond the limit that ended its turn."""
        done = await self.session.post(self._path("go-on"), {"more": True})
        return bool((done or {}).get("going"))

    async def set_working_dir(self, path: str) -> None:
        body = await self.session.put(self._path("working-dir"), {"path": path})
        if body:
            self.pwd = str(body.get("pwd") or path)
            self.executor._working_dir = self.pwd

    # -- re-runs ------------------------------------------------------------

    def _branch_body(self, turn_index: int | None, branch_view: dict | None) -> dict:
        body: dict[str, Any] = {}
        if turn_index is not None:
            body["turn_index"] = turn_index
        if branch_view:
            body["branch_view"] = {str(k): v for k, v in branch_view.items()}
        return body

    async def regenerate_last_response(
        self,
        turn_index: int | None = None,
        branch_view: dict | None = None,
        *,
        on_busy: str = "reject",
    ) -> None:
        body = self._branch_body(turn_index, branch_view)
        body["on_busy"] = on_busy
        path = self._path("regenerate")
        with self._asked_here():
            _raise_failed(await self.session.post(path, body, timeout=None))

    async def edit_and_rerun(
        self,
        msg_idx: int,
        content: Any,
        turn_index: int | None = None,
        branch_view: dict | None = None,
        *,
        on_busy: str = "reject",
    ) -> None:
        body = {
            "content": content,
            "on_busy": on_busy,
            **self._branch_body(turn_index, branch_view),
        }
        path = self._path(f"messages/{msg_idx}/edit")
        with self._asked_here():
            _raise_failed(await self.session.post(path, body, timeout=None))

    async def reached(self) -> bool:
        """Whether the server answers now."""
        return await self.session.reached()

    async def refresh_events(self) -> None:
        """What came to the history (after a re-run or a version switch)."""
        await self._read_history(anew=False)

    async def read_back(self, turns: int) -> None:
        """Reads the history further back, until ``turns`` turns of it are held."""
        await self._read_history(turns=turns)

    async def _read_history(self, **how: Any) -> None:
        for creature in list(self.session.creatures.values()):
            if creature.agent is self:
                await self.session.history(creature, **how)

    async def export(self, fmt: str) -> str:
        return await self.session.export(self.config.name, fmt)

    async def session_tree(self) -> dict[str, Any]:
        """What the session has beside its creatures, as the viewer shows it."""
        return await self.session.viewed("tree")

    async def session_events(self, name: str, cursor: int | None) -> dict[str, Any]:
        """A page of the events recorded for ``name``, those after ``cursor``."""
        after = {} if cursor is None else {"cursor": cursor}
        return await self.session.viewed("events", agent=name, limit=1000, **after)

    def get_system_prompt(self) -> str:
        if not self.system_prompt:
            raise NotAttachedLocally()
        return self.system_prompt

    async def load_state(self) -> None:
        """The server's view of this creature: env, triggers, system prompt."""
        session = self.session
        env, triggers, prompt, _ = await asyncio.gather(
            session.get(self._path("env")),
            session.get(self._path("triggers")),
            session.get(self._path("system-prompt")),
            self.load_memory(),
            return_exceptions=True,
        )
        if isinstance(env, dict):
            self.remote_env = dict(env.get("env") or {})
        if isinstance(triggers, list):
            self.trigger_manager.load(triggers)
        if isinstance(prompt, dict):
            self.system_prompt = str(prompt.get("text") or "")

    async def load_memory(self) -> None:
        try:
            body = await self.session.get(self._path("memory"))
        except RemoteError as exc:
            logger.debug("memory not read", creature=self.config.name, error=str(exc))
            return
        self._take_memory(body or {})

    def _take_memory(self, body: dict[str, Any]) -> None:
        self.remote_memory = {
            "notes": list(body.get("notes") or []),
            "gone": list(body.get("gone") or []),
            "kept": body.get("kept"),
            "team": bool(body.get("team")),
        }

    async def change_note(self, change: dict[str, Any]) -> dict[str, Any]:
        """Save, move or delete a note; ``conflict`` has the newer one that stopped it."""
        body = await self.session.put(self._path("memory"), change)
        self._take_memory(body or {})
        return body or {}

    async def earlier_texts(self, name: str, where: str) -> list[dict[str, Any]]:
        """What a note said before, the newest text first."""
        path = self._path("memory/earlier")
        body = await self.session.get(path, name=name, where=where)
        return (body or {}).get("texts") or []

    # -- commands -------------------------------------------------------

    async def load_commands(self) -> None:
        body = await self.session.get(self._path("command-inventory"))
        commands = (body or {}).get("commands") or []
        self._commands = {
            str(c.get("name")): SimpleNamespace(
                description=str(c.get("description", "") or ""),
                aliases=list(c.get("aliases") or []),
                needs_engine=False,
            )
            for c in commands
            if c.get("name")
        }
        self.skills = SkillRegistry()
        for one in (body or {}).get("skills") or []:
            about = Skill(str(one["name"]), str(one.get("description") or ""), "")
            about.enabled = bool(one.get("enabled"))
            about.user_invocable = one.get("user_invocable") is not False
            self.skills.add(about)

    def _is_skill(self, name: str) -> bool:
        """Whether ``/name`` is a skill and no command, which would go before it."""
        taken = {alias for c in self._commands.values() for alias in c.aliases}
        skill = self.skills.get(name)
        return bool(skill and skill.enabled) and name not in {*self._commands, *taken}

    def list_user_commands(self) -> dict[str, Any]:
        return dict(self._commands)

    async def type_command(self, text: str) -> CommandResult | None:
        """Run a line typed into the conversation, whose answer stays in the session."""
        return await self._try_slash_command_text(text, typed=True)

    async def _try_slash_command_text(
        self, text: str, typed: bool = False
    ) -> CommandResult | None:
        name, _, args = text.strip().lstrip("/").partition(" ")
        if not name:
            return None
        words = args.split()
        if name in ("model", "llm") and words and words[0] not in _OF_MODEL:
            return await self._switch_model(args.strip())
        if self._is_skill(name):
            # the server puts the instructions in place of the line
            return CommandResult(output=text.strip(), consumed=False)
        asked = {
            "command": name,
            "args": args.strip(),
            "language": system_language(),
            "typed": text.strip() if typed else "",
        }
        try:
            with self._asked_here():
                body = await self.session.post(self._path("command"), asked)
        except Exception as exc:
            return CommandResult(error=str(exc), success=False)
        body = body or {}
        # a command may have changed the model or the folder
        await self.session.refresh_creatures()
        if name in ("branch", "br") and args.strip() and not body.get("error"):
            await self.refresh_events()
        return CommandResult(
            output=str(body.get("output") or ""),
            error=body.get("error") or None,
            data=body.get("data"),
            success=bool(body.get("success", True)),
            answer_id=str(body.get("answer_id") or ""),
        )

    async def _switch_model(self, selector: str) -> CommandResult:
        """Through the server's own route: it hands a preset on to the machine the creature
        runs on, which a command there would not find."""
        try:
            body = await self.session.post(self._path("model"), {"model": selector})
        except Exception as exc:
            return CommandResult(
                error=str(getattr(exc, "detail", "") or exc), success=False
            )
        self.llm_name = str((body or {}).get("model") or selector)
        await self.session.refresh_creatures()
        return CommandResult(
            output=say("Switched to: {name}", name=self.llm_name),
            data=ui_notify(
                say("Model switched to {name}", name=self.llm_name), level="success"
            ),
        )


class RemoteCreature:
    def __init__(self, session: "RemoteSession", info: dict):
        self.creature_id = str(info.get("creature_id") or info.get("agent_id") or "")
        self._named(info)
        self._session = session
        # the machine it runs on
        self.home = str(info.get("home_node") or HOST_NODE)
        self.agent = RemoteAgent(session, info)
        self._wiring(info)

    def update(self, info: dict) -> None:
        self._named(info)
        self.agent.update(info)
        self._wiring(info)

    def _named(self, info: dict) -> None:
        self.name = str(info.get("name", ""))
        # what it was called before; its frames under way may still say so
        self.former_names = tuple(info.get("former_names") or ())

    @property
    def config_notes(self) -> list[str]:
        return self.agent.config_notes

    @property
    def graph_id(self) -> str:
        """The attached session, whose graph spans every machine of the team."""
        return self._session.session_id

    async def read_media(self, url: str) -> bytes | None:
        return await self._session.read_media(url)

    async def inline_media(self, url: str) -> str:
        return await self._session.inline_media(url)

    async def questions_since(self) -> dict[str, dict[str, str]]:
        """What became of the work that the open proposals of the session hand in."""
        path = f"/api/sessions/{named(self._session.session_id)}/questions/since"
        return (await self._session.get(path))["since"]

    def media_place(self) -> MediaPlace:
        """Where the pictures of this creature are, seen from this computer."""
        server = self._session.base_url
        here = is_loopback(urlsplit(server).hostname or "")
        return MediaPlace(
            server=server,
            conversation=self.home_graph,
            speaker=self.creature_id,
            elsewhere=not here or self.home != HOST_NODE,
            works_at=partial(place_of, self.agent),
        )

    def _wiring(self, info: dict) -> None:
        # the graph that its own machine has it in
        self.home_graph = str(info.get("graph_id") or self._session.session_id)
        self.listen_channels = list(info.get("listen_channels") or [])
        self.send_channels = list(info.get("send_channels") or [])
        self.is_privileged = bool(info.get("is_privileged"))
        self.look = str(info.get("look") or "")
        # whose chat is shown first
        self.is_root = bool(info.get("is_root"))
        self.parent_creature_id = info.get("parent_creature_id")
        # the creature it came out of as its second, while that is here
        self.bud_of = info.get("bud_of")
        # last contact and whether it waits, for one whose agent runs outside KT
        self.guest = info.get("guest")
        self.capabilities = normalize_capabilities(info.get("capabilities"))
        # set while its machine is away
        self.absence = absence_in(info)
        # how many may live below it; None from a server that does not say
        self.growth = info.get("spawn")

    @property
    def hearing(self) -> tuple:
        """Of an agent outside KT: whether it hears a message now, and what it has not read."""
        facts = self.guest or {}
        return tuple(
            facts.get(k) for k in ("waiting", "works", "deaf_since", "unheard")
        )

    def left(self, away: Absence | None) -> None:
        """Its session does not run in the server now: it is ``away``, or stopped."""
        self.absence = away
        self.agent.processing = False
        self.agent._running = away is not None


class RemoteEngine:
    """What the shell asks of an engine, for a session in a server."""

    # drives go through the server's routes (remote_drives.py); not None: they are there
    drives = "remote"
    # leaving ktui detaches: the session goes on in the server
    keeps_running = True

    def __init__(self, session: "RemoteSession"):
        self.session = session
        self._copies: list[dict[str, str]] = []

    @property
    def moved(self) -> dict[str, Moved]:
        return self.session.moved

    @property
    def remote_drives(self) -> RemoteDrives:
        return RemoteDrives(self.session)

    async def remote_job_output(
        self, cid: str, job_id: str, after: int | None
    ) -> dict | None:
        """``TerrariumService.job_output`` through the server's route."""
        session = self.session
        path = f"/api/sessions/{named(session.session_id)}/creatures/{named(cid)}/jobs/{named(job_id)}/output"
        query = {} if after is None else {"after": after}
        try:
            return await session.get(path, **query)
        except RemoteError as exc:
            if exc.status == 404:
                return None
            raise

    @property
    def remote_service(self) -> "RemoteModules":
        return RemoteModules(self.session)

    def list_creatures(self) -> list[RemoteCreature]:
        return list(self.session.creatures.values())

    def get_creature(self, cid: str) -> RemoteCreature:
        return self.session.creatures[cid]

    def get_graph(self, graph_id: str) -> RemoteGraph:
        session = self.session
        if graph_id != session.session_id:
            raise KeyError(graph_id)
        graph = RemoteGraph(graph_id, list(session.creatures))
        graph.channels = {
            c["name"]: SimpleNamespace(
                name=c["name"],
                description=c.get("description", ""),
                direct=bool(c.get("direct", False)),
                creator=c.get("creator"),
                closed=bool(c.get("closed", False)),
                former=tuple(c.get("former_names") or ()),
                attendance=[Attendance(**line) for line in c.get("attendance") or []],
                attention=c.get("attention"),
            )
            for c in session.channels
        }
        for cid, creature in session.creatures.items():
            graph.listen_edges[cid] = set(creature.listen_channels)
            graph.send_edges[cid] = set(creature.send_channels)
            if creature.parent_creature_id:
                graph.parent_links[cid] = creature.parent_creature_id
        return graph

    def channel(self, graph_id: str, name: str) -> RemoteChannel:
        history = self.session.channel_history.get(name)
        if history is None:
            raise KeyError(name)
        return RemoteChannel(self.session, name, history)

    async def channel_history_page(
        self, graph_id: str, name: str, *, limit: int, before: str | None = None
    ) -> dict:
        """What the session recorded of a channel: its end, or what is before a cursor."""
        target = quote(f"ch:{name}", safe=":")
        cursor = {"before": before} if before else {}
        path = f"/api/sessions/{named(graph_id)}/creatures/{target}/history"
        return await self.session.get(path, limit=limit, **cursor) or {}

    def subscribe(self, event_filter: Any = None) -> Any:
        return self.session.events(event_filter)

    async def stop(self, cid: str) -> list[dict[str, str]]:
        """Stop a creature; returns it when it stops once its machine is back."""
        body = await self.session.post(
            f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/stop"
        )
        await self.session.refresh_creatures()
        return (body or {}).get("waiting") or []

    async def start(self, cid: str) -> None:
        await self.session.post(
            f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/start"
        )
        await self.session.refresh_creatures()

    @property
    def adding(self) -> RemoteAdding:
        return RemoteAdding(self.session)

    async def remove_creature(
        self, cid: str, *, subtree: bool = False, **_: Any
    ) -> list[dict[str, str]]:
        """Remove a creature; returns those that go when their machine is back."""
        path = f"/api/sessions/active/{named(self.session.session_id)}/creatures/{named(cid)}"
        body = await self.session.delete(f"{path}?subtree=true" if subtree else path)
        await self.session.refresh_creatures()
        self._copies = (body or {}).get("copies") or []
        return (body or {}).get("waiting") or []

    def copies_left(self, _creature_ids: Iterable[str]) -> list[dict[str, str]]:
        """The copies of projects that stay of the creatures that were just removed."""
        return self._copies

    async def bud_before(self, cid: str) -> dict[str, Any]:
        """What to know before a creature becomes two; an older server cannot do it."""
        session = self.session
        try:
            return await session.get(
                f"/api/sessions/{named(session.session_id)}/creatures/{named(cid)}/bud"
            )
        except RemoteError as exc:
            if exc.status in (404, 405):
                return {"cannot": "older"}
            raise

    async def bud(self, cid: str, **asked: Any) -> dict[str, Any]:
        """Let a creature become two, which copies its project first."""
        path = (
            f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/bud"
        )
        made = await self.session.post(path, asked, timeout=None)
        await self.session.refresh_creatures()
        return made

    async def give_back(self, cid: str) -> dict[str, str]:
        path = f"/api/sessions/{named(self.session.session_id)}/creatures/{named(cid)}/give-back"
        return await self.session.post(path)

    async def set_look(self, cid: str, look: str) -> None:
        """Another picture for a creature."""
        await self.session.post(
            f"/api/sessions/active/{named(self.session.session_id)}/creatures/{named(cid)}/look",
            {"look": look},
        )
        await self.session.refresh_creatures()

    async def set_spawn_budget(self, cid: str, **limits: int | float | str) -> None:
        await self.session.put(
            f"/api/sessions/active/{named(self.session.session_id)}/creatures/{named(cid)}/spawn",
            limits,
        )
        await self.session.refresh_creatures()

    async def add_channel(
        self, graph_id: str, name: str, description: str = ""
    ) -> None:
        await self.session.post(
            f"/api/sessions/topology/{named(self.session.session_id)}/channels",
            {"name": name, "description": description},
        )
        await self.session.refresh_creatures()

    async def update_channel(self, graph_id: str, name: str, **changes: Any) -> None:
        """``description``, ``closed`` and ``attention``, those that are given."""
        await self.session.patch(
            f"/api/sessions/topology/{named(self.session.session_id)}/channels/{named(name)}",
            changes,
        )
        await self.session.refresh_creatures()

    async def remove_channel(self, graph_id: str, name: str) -> None:
        await self.session.delete(
            f"/api/sessions/topology/{named(self.session.session_id)}/channels/{named(name)}"
        )
        await self.session.refresh_creatures()

    async def wire_creature(
        self,
        graph_id: str,
        cid: str,
        channel: str,
        direction: str,
        *,
        enabled: bool = True,
        join: bool = False,
    ) -> None:
        """``TerrariumService.wire_creature`` through the server's route."""
        body = {"channel": channel, "direction": direction}
        if join:
            there = self.moved.get(cid)
            own = there.session_id if there else self.session.session_id
            path = f"/api/sessions/topology/{named(graph_id)}/merge/{named(own)}"
            await self.session.post(path, params={**body, "creature": cid})
        else:
            here = f"/api/sessions/topology/{named(self.session.session_id)}"
            call = self.session.post if enabled else self.session.delete
            await call(f"{here}/creatures/{named(cid)}/wire", body)
        await self.session.refresh_creatures()


def _text_in(content: list[dict]) -> str:
    """The words of a message with attachments."""
    return "\n".join(str(p["text"]) for p in content if p.get("type") == "text")


def _access(info: dict) -> dict[str, Any]:
    """The fields of a creature's status that say which models it may use."""
    return {key: info.get(key) for key in ("creature_class", "locked_backend")}


def _raise_failed(body: Any) -> None:
    """A re-run the server answered but could not finish fails here as it would locally."""
    error = body.get("execution_error") if isinstance(body, dict) else None
    if error:
        raise RuntimeError(str(error))
