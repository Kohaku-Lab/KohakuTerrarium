"""A Gem in a real engine: scripted minds, a clock the test moves, a server's life."""

import asyncio
import json
import os
import time
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.llm.profiles.resolve import (
    profile_to_identifier,
    resolve_controller_llm,
)
from kohakuterrarium.studio.gems.host.host import GemHost
from kohakuterrarium.studio.gems.talk.reasons import TALKED
from kohakuterrarium.studio.manage.caller import Reach
from kohakuterrarium.studio.manage.hosts import OF_ROOMS
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.live.restore import restore_live_sessions
from kohakuterrarium.terrarium import LocalTerrariumService, Terrarium
from kohakuterrarium.testing.clock import FakeClock
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from kohakuterrarium.testing.llm_seam import install_llm_seam, patch_factories
from tests.helpers.system.links import link_folder

MONDAY = datetime(2027, 1, 4, tzinfo=timezone.utc).timestamp()
HOUR, DAY = 3600, 86400
# Nobody has moved for so many real seconds.
QUIET_S = 0.03
# What only a Gem reads in its system prompt.
IN_ITS_PROMPT = "the personal assistant of your user"
# What every model call of the test reports.
CALL_USAGE = {"prompt_tokens": 1000, "completion_tokens": 10, "total_tokens": 1010}
CREATURE = """\
name: {name}
system_prompt: You are {name}.
tool_format: bracket
pwd_guard: "off"
input: {{type: none}}
output: {{type: stdout}}
tools:
  - {{name: ask, type: builtin}}
  - {{name: write, type: builtin}}
  - {{name: read, type: builtin}}
  - {{name: search_history, type: builtin}}
subagents:
  - {{name: explore, type: builtin}}
plugins:
  - {{name: permgate}}
"""


def call(tool: str, body: str = "", /, **args: str) -> str:
    """A call of a tool in the bracket format."""
    lines = [f"@@{key}={value}" for key, value in args.items()]
    return "\n".join([f"[/{tool}]", *lines, *([body] if body else []), f"[{tool}/]"])


class NoCredit(RuntimeError):
    """The account of a model is empty, as a provider's library tells it."""

    status_code = 402


class Minds:
    """What all models of the test say; ``gem`` is the queue of the Gem's answers."""

    def __init__(self) -> None:
        self.gem: list = []
        # Answers instead of the queue, by the system prompt and what was said last.
        self.each: Callable[[str, str], str] | None = None
        self.read: list[str] = []
        # All that the Gem's model was given with its newest call.
        self.given = ""
        self.prompts: list[str] = []
        # What the service counts for each call.
        self.usage = dict(CALL_USAGE)
        # Every call of the Gem's model is refused.
        self.down = False
        # Nobody answers at its service: a fault that passes.
        self.silent = False
        # So many calls of the Gem's model are refused from now on.
        self.fails = 0
        # Awaited after each piece of an answer that somebody has taken.
        self.after_piece: Callable[[], Awaitable[Any]] | None = None
        # Whether a call waits for ``hold``.
        self.held = False
        self.hold: asyncio.Event | None = None
        # Makes every call of another model than the Gem's wait.
        self.others_hold: asyncio.Event | None = None

    def release(self) -> None:
        """Let everybody think on whom ``hold`` stopped."""
        self.hold.set()
        self.hold = None

    def answer(self, messages: list[dict]) -> str:
        system, last = str(messages[0]["content"]), _last_user(messages)
        if IN_ITS_PROMPT not in system:
            return self._worker(last)
        self.prompts.append(system)
        self.read.append(last)
        self.given = "\n".join(str(message["content"]) for message in messages)
        failing = self.fails > 0
        self.fails -= self.fails > 0
        if self.down or failing:
            raise NoCredit("the model refuses")
        if self.silent:
            raise ConnectionError("the model is not reachable")
        if self.each is not None:
            return self.each(system, last)
        said = self.gem.pop(0) if self.gem else "Nothing to do."
        return said(last) if callable(said) else said

    @staticmethod
    def _worker(last: str) -> str:
        told = ("[direct from", "call the gem", "shout for the gem")
        if not any(words in last for words in told):
            return "I went on." if "Question timed out" in last else "All done."
        if "ask first" in last:
            return call("ask", title="Blue or red?", wait=True)
        if "change the file" in last:
            file = Path(os.environ["KT_CONFIG_DIR"]) / "colour.txt"
            return call("write", "blue", path=str(file))
        if "hand in the fix" in last:
            return call("ask", title="Take the fix?", yes="It goes to the shop.")
        if "hand it in" in last:
            return call("ask", title="Take it in?")
        if "shout for the gem" in last:
            return call("send_channel", "@Ruby come here", channel="team")
        if "call the gem" in last:
            return call("group_send", to="Ruby", message="please help me")
        return "Work finished: 42."


class Mind(ScriptedLLM):
    def __init__(self, minds: Minds) -> None:
        super().__init__()
        self._minds = minds

    def _find_entry(self, messages: list[dict]) -> ScriptEntry:
        return ScriptEntry(self._minds.answer(messages), usage=dict(self._minds.usage))

    async def chat(self, messages, **kwargs):
        hold = self._minds.hold
        if hold is not None and IN_ITS_PROMPT in str(messages[0]):
            self._minds.held = True
            await hold.wait()
            self._minds.held = False
        if self._minds.others_hold and IN_ITS_PROMPT not in str(messages[0]):
            await self._minds.others_hold.wait()
        if "take your time" in _last_user(messages):
            await asyncio.Event().wait()
        async for chunk in super().chat(messages, **kwargs):
            yield chunk
            if self._minds.after_piece is not None:
                await self._minds.after_piece()


# What the first KT with Gems wrote of one, and of a link and a place in a chat app.
_FIRST_GEM = "id name creature model purpose looks_after settings state".split()
_FIRST_SETTINGS = (
    "rhythm slots timezone steady_minutes own_ideas worker quiet_from quiet_to "
    "unanswered_minutes collect_seconds calm_wakes_per_hour longest_collect_seconds "
    "merge_minutes retry_minutes longest_turn_hours unopened_results keep_done_days "
    "quote_chars"
).split()
_FIRST_STATE = (
    "created session_path creature_id last_wake last_end used_until chosen_at "
    "chosen_for rest_until failures unfinished error open_wake news_seen news_tried "
    "news_handed follows"
).split()
_FIRST_LINK = (
    "id app account_id name owner_id owner_name invite_url code pair_url language"
).split()
_FIRST_PLACE = (
    "link id address where kind everybody people collect_seconds shows_typing seen "
    "recent sent parts sending moved_to"
).split()


def as_first_written(folder: Path) -> None:
    """Rewrite the files of a Gems that is not running as the first KT with Gems did."""

    def only(names: list[str], saved: dict) -> dict:
        return {name: saved[name] for name in names}

    gem = json.loads((folder / "gem.json").read_text("utf-8"))
    older = only(_FIRST_GEM, gem) | {
        "color": "#c0392b",
        "settings": only(_FIRST_SETTINGS, gem["settings"]),
        "state": only(_FIRST_STATE, gem["state"]),
    }
    (folder / "gem.json").write_text(json.dumps(older), "utf-8")
    door = folder / "chat" / "door.json"
    saved = json.loads(door.read_text("utf-8"))
    problem = {"problems": ["Turn on the message content."]}
    saved["links"] = [only(_FIRST_LINK, one) | problem for one in saved["links"]]
    saved["places"] = [only(_FIRST_PLACE, one) for one in saved["places"]]
    door.write_text(json.dumps(saved), "utf-8")


def _last_user(messages: list[dict]) -> str:
    content = next(m["content"] for m in reversed(messages) if m["role"] == "user")
    if isinstance(content, str):
        return content
    return " ".join(part.get("text", "") for part in content)


def _of_talk(entry: dict) -> bool:
    return entry["reasons"] == [TALKED]


class Life:
    """A server's engine with its Gems, and the clock they live by."""

    def __init__(self, folder: Path, clock: FakeClock) -> None:
        self.folder = folder
        # What its account may reach besides the sessions.
        self.reach: dict = {}
        self.clock = clock

    async def begin(self) -> None:
        sessions = self.folder / "sessions"
        sessions.mkdir(exist_ok=True)
        self.engine = Terrarium(session_dir=str(sessions), pwd=str(self.folder))
        await self.engine.__aenter__()
        self.service = LocalTerrariumService(self.engine)
        self.restored = await restore_live_sessions(lambda _dir: self.service)
        self.host = GemHost(
            self.service, Reach(session_dir=sessions, **self.reach), self.clock
        )
        await self.host.start()

    async def end(self) -> None:
        await self.host.stop()
        await self.engine.shutdown()

    @property
    def ruby(self):
        return self.host.get("ruby")

    async def settled(self) -> None:
        """Wait until nobody thinks, all is written and every Gem waits for a time."""
        begun = quiet_since = time.perf_counter()
        while time.perf_counter() < begun + 120:
            written = self._written()
            await asyncio.sleep(0.005)
            states = {
                c.creature_id: self._state(c) for c in self.engine.list_creatures()
            }
            busy = "running" in states.values() or any(
                gem.is_busy() and not self._asks(gem, states)
                for gem in self.host.living()
            )
            # One that was asked to wake waits no more, also before it has begun.
            loops = {f"gem_{gem.gem.id}" for gem in self.host.living()}
            calm = loops <= self.clock.waiting
            if not calm or busy or not all(future.done() for future in written):
                quiet_since = time.perf_counter()
            elif time.perf_counter() >= quiet_since + QUIET_S:
                return
        raise AssertionError(f"it does not settle: {states}")

    def _written(self) -> list[Future]:
        """One for every session file; done when all queued before it is written."""
        stores = list(self.engine._session_stores.values())
        return [s.submit(lambda: None) for s in stores if not s._closed]

    @staticmethod
    def _state(creature: Any) -> str | None:
        """What its turn does; "waiting" too while its model does not answer, and
        "running" as soon as something is there that opens one."""
        turn, agent = creature.turn_status() or {}, creature.agent
        if turn.get("outage"):
            return "waiting"
        goes_on = getattr(agent, "_consumer_resume", None)
        if goes_on is not None and goes_on.is_set() and agent._event_inbox:
            return "running"
        return turn.get("state")

    @staticmethod
    def _asks(gem: Any, states: dict[str, str]) -> bool:
        """Whether the turn of that Gem waits for an answer."""
        creature = gem.session.creature
        return creature is not None and states.get(creature.creature_id) == "waiting"

    async def pass_time(self, seconds: float) -> None:
        await self.clock.advance(seconds, self.settled)

    def wakes(self, since: float = 0) -> list[dict]:
        """The entries of its diary that are of a wake, oldest first."""
        entries = self.ruby.folder.diary.page(500)[::-1]
        return [e for e in entries if e["started"] >= since and not _of_talk(e)]

    def talks(self) -> list[dict]:
        """The entries of its diary for what it did in a conversation."""
        return [e for e in self.ruby.folder.diary.page(500)[::-1] if _of_talk(e)]

    async def creature(self, name: str, title: str = "") -> Any:
        """A session of the user with one creature of that config."""
        session = await lifecycle.start_creature(
            self.service, config_path=str(self.folder / name), name=title or name
        )
        (creature,) = self.members(session.session_id)
        return creature

    async def ask(self, name: str, /, **args: Any) -> Any:
        """What a server asks of the Gems for the rooms of all sessions."""
        return await OF_ROOMS[name](self.host, **args)

    def file_of(self, creature: Any) -> str:
        """The name of a creature's session, running or saved."""
        path = Path(self.engine._session_stores[creature.graph_id].path)
        return normalize_session_stem(path)

    def members(self, session_id: str) -> list[Any]:
        return [c for c in self.engine.list_creatures() if c.graph_id == session_id]


def with_sizes(minds: Minds, monkeypatch: Any) -> None:
    """Have every model work with the context of the preset that is asked for."""

    def build(asked: Any = None, named: str | None = None, **_: Any) -> Mind:
        name = asked if isinstance(asked, str) else named
        config = asked if isinstance(asked, AgentConfig) else None
        name = name or (config.llm_profile if config is not None else "")
        mind, profile = Mind(minds), resolve_controller_llm({}, llm=name or None)
        if profile is not None:
            mind._llm_identifier = profile_to_identifier(profile)
            mind._profile_max_context = profile.max_context
            mind._profile_context_window = profile.context_window
        return mind

    patch_factories(monkeypatch.setattr, build)


def new_life(folder: Path, monkeypatch: Any, start: float) -> tuple[Life, Minds]:
    """A server that has not begun, with the creatures ``jewel`` and ``helper``."""
    minds = Minds()
    install_llm_seam(monkeypatch, lambda: Mind(minds))
    for name in ("jewel", "helper"):
        (folder / name).mkdir()
        text = CREATURE.format(name=name)
        (folder / name / "config.yaml").write_text(text, encoding="utf-8")
    # KT knows the folder by its other name, as that of an Android app has one.
    other = folder.with_name(f"{folder.name}-by-link")
    link_folder(other, folder)
    return Life(other, FakeClock(start)), minds
