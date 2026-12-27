"""The first run in ktui, and ``/setup``.

A creature without a model gets a waiting question above the input: the ways to
connect one, what was found on this computer first. It opens by itself only at the
very first start, and not over something the user began to type. Messages sent
meanwhile wait in the session file and go out once a model answers.
"""

import asyncio
from pathlib import Path
from typing import TYPE_CHECKING, Any
from uuid import uuid4

from kohakutui.ui import Card, Picker

from kohakuterrarium.core.given.carried import carried
from kohakuterrarium.llm.deferred_provider import (
    NO_MODEL_CHOSEN,
    DeferredLLMProvider,
)
from kohakuterrarium.llm.demo.provider import DemoProvider
from kohakuterrarium.packages.resolve import resolve_package_path
from kohakuterrarium.studio.lessons.kept import choose_way, kept
from kohakuterrarium.studio.lessons.lessons import WAYS
from kohakuterrarium.studio.setup.connect.choice import described
from kohakuterrarium.studio.setup.flow import SetupFlow
from kohakuterrarium.studio.setup.offers import STARTER
from kohakuterrarium.studio.setup.programs import not_installed
from kohakuterrarium.studio.setup.start import practice_folder
from kohakuterrarium.studio.setup.texts import system_language, text
from kohakuterrarium.terminal.ktui.setup.lessons import Lessons
from kohakuterrarium.terminal.ktui.setup.steps import DEMO, Steps
from kohakuterrarium.terminal.ktui.start.sessions import session_dir
from kohakuterrarium.terrarium.creature.kept_inputs import (
    KeptInput,
    plain_content,
    run_detached,
)
from kohakuterrarium.utils.deferred import deferred_module

run = deferred_module("kohakuterrarium.studio.setup.tutorial.run")

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import Entry, KtuiShell

LATER = "later"
PICK = "pick"
LESSONS = "lessons"
AGENTS = "agents"
AWAY = "away"
# before the id of what is being installed or not connected yet
OPEN = "open:"
# a row under it stands apart from the group above
NO_HEADING = " "
_, GEM = WAYS
# how often the offer checks whether a model was set up another way
CHECK_SECONDS = 1.0


def missing_model(agent: Any) -> str:
    """Why this creature cannot answer yet, or an empty string."""
    llm = getattr(agent, "llm", None)
    if not isinstance(llm, DeferredLLMProvider):
        return ""
    # what follows the first sentence names commands, which setup replaces
    return llm.reason.partition(". ")[0].rstrip(".") or "-"


class Setup:
    """Setup in this shell: the offer, the list of sources and the held messages."""

    def __init__(self, shell: "KtuiShell") -> None:
        self._shell = shell
        self._flow = SetupFlow()
        self._offering = False
        self._question = ""
        # what the offer says of the ready-made creatures when they are here already
        self._starter_here = ""
        self._lessons = Lessons(shell, self._flow, self._leave_for, self.open)
        self._held: dict[str, tuple[Entry, str, Any]] = {}
        self._answered = False
        # the user wants a Gems first, not this creature
        self._to_gem = False

    @property
    def _lang(self) -> str:
        return system_language()

    @property
    def _remote(self) -> bool:
        return bool(getattr(self._shell.engine, "keeps_running", False))

    def missing(self) -> str:
        """Why the focused creature cannot answer yet, or an empty string."""
        # the model of a server's creature is the server's
        return "" if self._remote else missing_model(self._shell.focused.agent)

    # -- the first run --------------------------------------------------

    async def first_run(self) -> None:
        """Offer setup while the focused creature has no model."""
        if self._shell.draft:
            self._put(self._shell.draft)
            self._shell.draft = ""
        if await self._lessons.lead():
            return
        if not self.missing():
            await self._tell_offers()
            return
        self._offering = True
        try:
            items = await self._items()
            first = await asyncio.to_thread(self._flow.first_start)
            back, later = False, False
            if await self._must_choose_way():
                way = await self._choose_way(first)
                back, later, self._to_gem = True, not way, way == GEM
            while self.missing() and not later:
                free = not (self._shell.dialogs or self._shell.composing.has_draft)
                choice = await self._offer(items, opened=(first or back) and free)
                if choice == LATER:
                    break
                if choice:
                    async with self._shell.keys_held(self._text("view.title")):
                        done = await self._follow(items, choice)
                    if done:
                        break
                back, first = bool(choice), False
                items = await self._items()
        finally:
            self._offering = False
        if self._to_gem and not (self.missing() or self._shell.next_creature):
            self._shell.spawn(self._shell.gems.new())
        if not self._shell.next_creature:
            self._release_held()

    async def _tell_offers(self) -> None:
        """One line for each recommended package that is of use here and not installed."""
        if self._remote:
            return
        for offer in await self._flow.offers(self._lang):
            line = f"{self._offered(offer)} · /setup"
            self._shell.focused.view.render("notice", line, "muted", None)

    @staticmethod
    def _offered(offer: dict[str, Any]) -> str:
        """The title of an offer, with its package where it does not say that."""
        title, package = offer["title"], offer["package"]
        return title if package in title else f"{title} ({package})"

    async def _must_choose_way(self) -> bool:
        """Somebody new was not asked yet what they want first."""
        known = await asyncio.to_thread(kept, session_dir(), but=self._saved_name())
        return known.new and not known.way

    def _saved_name(self) -> str:
        store = getattr(self._shell.focused.agent, "session_store", None)
        return Path(getattr(store, "path", "") or "").name

    async def _choose_way(self, first: bool) -> str:
        """The first question: this creature, or a Gems; empty for neither now."""
        shell = self._shell
        question = (await self._flow.view(self._lang))["way"]
        items = [
            {
                "id": option["id"],
                "label": option["title"]["text"],
                "description": option["detail"]["text"],
            }
            for option in question["options"]
        ]
        self._question = f"ktui:{uuid4().hex[:8]}"
        free = not (shell.dialogs or shell.composing.has_draft)
        way = await shell.interactions.ask(
            question["title"]["text"],
            [*items, self._item(LATER)],
            question_id=self._question,
            opened=first and free,
        )
        if way not in WAYS:
            return ""
        await asyncio.to_thread(choose_way, way)
        return way

    async def open(self) -> None:
        """``/setup``: the list at once."""
        shell = self._shell
        if self._remote:
            shell.app.notify(self._text("ktui.remote"), "info")
            return
        if self._offering:
            shell.interactions.open(shell.interactions.find(self._question))
            return
        items, title = await self._items(), self._text("view.title")
        async with shell.keys_held(title):
            while True:
                rows = [{**item, "value": item["id"]} for item in items]
                for row in rows:
                    row["detail"] = row.pop("description")
                choice = await shell.panel(Picker(items=rows, title=title))
                if choice in (None, LATER) or await self._follow(items, str(choice)):
                    return
                items = await self._items()

    async def _offer(
        self, items: list[dict[str, Any]], *, opened: bool = False
    ) -> str | None:
        """The chosen id; None once a model was set up another way."""
        self._question = f"ktui:{uuid4().hex[:8]}"
        why = self.missing()
        chosen = not why.startswith(NO_MODEL_CHOSEN)
        title = self._text("ktui.notice" if chosen else "view.title", reason=why)
        back = await asyncio.to_thread(self._flow.way_back, self._lang)
        here = self._starter_here
        about = "\n".join(filter(None, (self._text("view.intro"), here, back)))
        asking = asyncio.create_task(
            self._shell.interactions.ask(
                title,
                items,
                about=about,
                question_id=self._question,
                opened=opened,
            )
        )
        try:
            while not asking.done() and self.missing():
                await asyncio.wait({asking}, timeout=CHECK_SECONDS)
            return asking.result() if asking.done() else None
        finally:
            asking.cancel()
            await asyncio.gather(asking, return_exceptions=True)

    async def _items(self) -> list[dict[str, Any]]:
        view = await self._flow.view(self._lang, here=Path.cwd(), search=True)
        asked = {row["id"] for row in view["installs"]}
        items = [
            {
                "id": source["id"],
                "label": source["title"]["text"],
                "description": described(source),
                "group": view["texts"][source["part"]]["text"],
                "source": source,
            }
            for source in (*view["found"], *view["other"])
            if source["kind"] != "program" or source["provider"] not in asked
        ]
        open_ = [self._open_item(row) for row in view["installs"]]
        items = [*open_, *items]
        if view["connected"]:
            group = view["texts"]["subscriptions"]["text"]
            last = max(n for n, item in enumerate(items) if item["group"] == group)
            items.insert(last + 1, {**self._item(AGENTS), "group": group})
        other = {"group": view["texts"]["other"]["text"]}
        if view["connected"]:
            items.append(self._item(PICK) | other)
        items.append(self._lessons_item(view) | other)
        starter, group = view["starter"], view["texts"]["recommended"]["text"]
        self._starter_here = ""
        if starter["state"] == "installed":
            self._starter_here = f"{STARTER} · {starter['state_text']}"
        elif STARTER not in asked:
            items.append(
                {
                    "id": STARTER,
                    "label": self._offered(starter),
                    "description": f"{starter['detail']} · {starter['state_text']}",
                    "group": group,
                }
            )
        if not self.missing() and (waiting := await self._flow.offers(self._lang)):
            items.append(
                {
                    "id": AWAY,
                    "label": self._text("offer.all_away"),
                    "description": ", ".join(offer["package"] for offer in waiting),
                    "group": group,
                }
            )
        return [*items, self._item(LATER) | {"group": NO_HEADING}]

    def _open_item(self, row: dict[str, Any]) -> dict[str, Any]:
        """Something that was asked for and is not connected yet."""
        problem = row["problem"]
        return {
            "id": f"{OPEN}{row['id']}",
            "label": row["text"],
            "description": problem["cause"]["text"] if problem else row["package"],
            "group": self._text("installs.title"),
            "row": row,
        }

    def _lessons_item(self, view: dict[str, Any]) -> dict[str, Any]:
        """The five lessons, as a demo while no model is connected."""
        name = "tutorial" if view["connected"] else "demo"
        texts = view["texts"]
        return {
            "id": LESSONS,
            "label": texts[f"{name}_title"]["text"],
            "description": texts[name]["text"],
        }

    def _item(self, name: str) -> dict[str, Any]:
        return {
            "id": name,
            "label": self._text(f"ktui.{name}"),
            "description": self._text(f"ktui.{name}_detail"),
        }

    # -- after a choice -------------------------------------------------

    async def _follow(self, items: list[dict[str, Any]], choice: str) -> bool:
        """Carry out a choice; False goes back to the list."""
        shell = self._shell
        if choice == PICK:
            await shell.settings.pick_model(shell.focused)
            return not self.missing()
        if choice == AGENTS:
            shell.spawn(shell.guests.open())
            return True
        if choice == LESSONS:
            return await self._start_lessons()
        if choice == STARTER:
            await self._take(choice)
            return False
        if choice == AWAY:
            for offer in await self._flow.offers(self._lang):
                await asyncio.to_thread(self._flow.put_away, offer["package"])
            return True
        picked = next(item for item in items if item["id"] == choice)
        steps = Steps(shell, self._flow, self._lang)
        if row := picked.get("row"):
            if row["id"] == STARTER:
                await self._take(STARTER)
                return False
            event = await steps.finish(row)
        else:
            event = await steps.connect(picked["source"])
        if event is None:
            return False
        if event is DEMO:
            return await self._start_lessons(demo=True)
        shell.app.notify(event["text"]["text"], "success")
        if self._to_gem:
            await self._use(event["model"])
            return not self.missing()
        await self._finish_others()
        if event["stays"] and not self.missing():
            return True
        await self._choose_approvals()
        if event["creature"]:
            if self._held or not self._flow.fresh():
                return await self._start(event["creature"])
            await self._choose_start()
            return bool(shell.next_creature)
        if event["model"]:
            await self._use(event["model"])
        if self.missing():
            return False
        if self._flow.fresh() and not self._held:
            await self._choose_start()
        return True

    async def _finish_others(self) -> None:
        """Go on with what else was asked for and is not connected; esc leaves it."""
        while rows := (await self._flow.view(self._lang))["installs"]:
            items = [{"label": row["text"], "value": row["id"]} for row in rows]
            items.append({"label": self._text("installs.enough"), "value": ""})
            title = self._text("installs.title")
            picked = await self._shell.panel(Picker(items=items, title=title))
            row = next((row for row in rows if row["id"] == picked), None)
            if row is None:
                return
            if row["id"] == STARTER:
                await self._take(STARTER)
            else:
                await Steps(self._shell, self._flow, self._lang).finish(row)

    async def _take(self, package: str) -> None:
        """Install a recommended package and say what came of it."""
        while True:
            fetching = asyncio.create_task(self._flow.take(package, self._lang))
            await self._show_fetching(package, fetching)
            taken = await fetching
            if not taken["problem"]:
                self._shell.app.notify(taken["offer"]["done"], "success")
                return
            steps = Steps(self._shell, self._flow, self._lang)
            if await steps.solve(taken["problem"]) != "retry":
                return

    async def _use(self, model: str) -> None:
        """Give the model to every creature here that has none, else to the focused one."""
        shell = self._shell
        entries = [e for e in shell.entries.values() if missing_model(e.agent)]
        for entry in entries or [shell.focused]:
            await shell.settings.use_model(entry, model, quiet=True)

    async def _pick(self, question: dict[str, Any]) -> str:
        """The id of the picked option, or an empty string."""
        picker = Picker(
            title=question["title"]["text"],
            placeholder=" ",
            items=[
                {
                    "label": option["title"]["text"],
                    "detail": option["detail"]["text"],
                    "value": option["id"],
                }
                for option in question["options"]
            ],
        )
        return str(await self._shell.panel(picker) or "")

    async def _choose_approvals(self) -> None:
        """Ask once whether creatures ask before changes; esc leaves what holds."""
        question = (await self._flow.view(self._lang))["approvals"]
        if question["answered"]:
            return
        self._flow.choose_approvals(await self._pick(question) or "later")

    async def _choose_start(self) -> None:
        """The first run asks how to begin, unless that was said when KT started.

        Ready-made goes on here when this is that creature already. The lessons are
        offered outside the practice session, to who has not had them.
        """
        view = await self._flow.view(self._lang)
        lessons = {
            "id": LESSONS,
            "title": view["texts"]["tutorial_title"],
            "detail": view["texts"]["tutorial"],
        }
        start = view["start"]
        offers = not (self._lessons.practising or view["lessons_over"])
        if offers:
            start = {**start, "options": [*start["options"], lessons]}
        creature = ""
        if begins := self._flow.chosen_start():
            creature = await self._prepare(begins, start)
        if creature and offers:
            self._shell.app.notify(self._text("ktui.lessons_later"), "info")
        while not creature:
            choice = await self._pick(start)
            if choice == LESSONS:
                await self._start_lessons()
            if choice in ("", LESSONS):
                return
            creature = await self._prepare(choice, start)
        first = view["texts"]["first_message"]["text"]
        if not self._runs(creature):
            await self._start(creature, first)
        elif not self._shell.composing.has_draft:
            self._put(first)

    def _put(self, draft: str) -> None:
        """A message into the input; the first question of a new user is only a suggestion."""
        composing = self._shell.composing
        first = self._text("view.first_message")
        (composing.suggest if draft == first else composing.set_text)(draft)

    async def _prepare(self, choice: str, start: dict[str, Any]) -> str:
        """The creature of a way to begin, fetched if need be; empty leads back."""
        while True:
            fetching = choice == "ready" and not start["available"]
            preparing = asyncio.create_task(self._flow.choose_start(choice))
            if fetching:
                await self._show_fetching(start["package"], preparing)
            try:
                return await preparing
            except Exception as error:
                if not fetching:
                    self._shell.app.notify(str(error), "error")
                    return ""
                failed = not_installed(start["package"], error).problem
            steps = Steps(self._shell, self._flow, self._lang)
            if await steps.solve(failed.view(self._lang)) != "retry":
                return ""

    async def _show_fetching(self, package: str, fetching: asyncio.Task) -> None:
        """Say that a package is on its way until it is there; esc only hides that."""
        title = text("cli.installing", self._lang, package=package)
        showing = asyncio.create_task(self._shell.panel(Card(title=title)))
        await asyncio.wait({fetching})
        showing.cancel()
        await asyncio.gather(showing, return_exceptions=True)

    def _runs(self, creature: str) -> bool:
        """Whether the focused creature was built from the reference ``creature``."""
        path = getattr(self._shell.focused.agent.config, "agent_path", None)
        return (
            bool(path)
            and Path(path).resolve() == resolve_package_path(creature).resolve()
        )

    async def _start_lessons(self, *, demo: bool = False) -> bool:
        """Close this session and open the practice session of the tutorial."""
        creature = await asyncio.to_thread(run.begin, self._lang, demo=demo)
        self._leave_for(str(creature), str(practice_folder()))
        return True

    def _leave_for(self, creature: str, folder: str = "", first: str = "") -> None:
        """Go on in a new session, with the held messages or ``first`` in its input."""
        shell = self._shell
        shell.next_creature, shell.next_folder = creature, folder
        held = "\n\n".join(said for _, said, _ in self._held.values())
        shell.draft = held or first
        for pending_id in list(self._held):
            self.forget(pending_id)
        shell.exit()

    async def _start(self, creature: str, first: str = "") -> bool:
        """Offer to go on in a new session with ``creature``."""
        name = creature.rstrip("/").rsplit("/", 1)[-1]
        card = Card(
            title=self._text("ktui.start_title"),
            body=self._text("ktui.start_detail", creature=name),
            actions=[
                {"id": "start", "label": self._text("ktui.start", creature=name)},
                {"id": "stay", "label": self._text("ktui.stay")},
            ],
        )
        if await self._shell.panel(card) != "start":
            return False
        self._leave_for(creature, first=first)
        return True

    # -- messages without a model ---------------------------------------

    def hold(self, entry: "Entry", said: str) -> bool:
        """Keep a message for a creature without a model while setup is offered."""
        if not (self._offering and missing_model(entry.agent)):
            return False
        pending_id = uuid4().hex
        content = self._shell.composing.content(said, entry)
        self._held[pending_id] = (entry, said, content)
        kept = KeptInput(entry.creature, pending_id)
        kept.entry = {"content": plain_content(content)}
        run_detached(kept.leave_unsent())
        beside = carried(content)
        files = len(beside.get("files", ()))
        entry.view.queue(pending_id, said, files, beside.get("quote"))
        self._shell.app.notify(self._text("ktui.held"), "info")
        return True

    def forget(self, pending_id: str) -> bool:
        """Take back a held message; False when it is not one."""
        held = self._held.pop(pending_id, None)
        if held is not None:
            run_detached(KeptInput(held[0].creature, pending_id).withdraw())
        return held is not None

    def _release_held(self) -> None:
        held, self._held = self._held, {}
        for pending_id, (asked, said, content) in held.items():
            entry = self._shell.entries.get(asked.creature.creature_id)
            if entry is not None:
                entry.view.unqueue(pending_id)
                self._shell.deliver(entry, said, content, pending_id=pending_id)

    # -- the first answer -----------------------------------------------

    def turn_finished(self, agent: Any) -> None:
        """Remember once that a creature answered."""
        if self._answered or self._remote or isinstance(agent.llm, DemoProvider):
            return
        if "".join(getattr(agent, "_last_turn_text", None) or []).strip():
            self._answered = True
            self._shell.spawn(asyncio.to_thread(self._flow.first_answer))

    def _text(self, key: str, **values: Any) -> str:
        return text(key, self._lang, **values)


__all__ = ["Setup", "missing_model"]
