"""``kt_point``: frame one control of the page after the other for the user."""

import asyncio
import json
import re
from collections.abc import Mapping
from dataclasses import replace
from difflib import get_close_matches
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.llm.profiles.resolve import get_default_model
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.studio.lessons.lessons import Lesson, lessons, texts
from kohakuterrarium.studio.manage.caller import Outcome, Reach
from kohakuterrarium.studio.manage.know import guide
from kohakuterrarium.studio.manage.know.settings.entry import Entry, Here
from kohakuterrarium.studio.manage.know.settings.show import ENTRIES, visible
from kohakuterrarium.studio.manage.point.controls import (
    DONE,
    SETTING,
    Control,
    control_of,
    controls,
)
from kohakuterrarium.studio.manage.point.pages import Guide, Page, pages_of
from kohakuterrarium.studio.setup.readiness import usable_model
from kohakuterrarium.utils.platform.mobile_sandbox import is_mobile_profile

STEPS = 20
TEXT = 300
IN_VIEW = 60
WORDS = 80

_HOW = """\
kt_point(steps=[{"control": NAME, "text": ONE SENTENCE}, ...]) frames these one after the
other. The user does each step; the next one comes by itself, in another part of the page
too. Say in each text what to do there and why, in {language}, and call the
control what stands on it: the words in quotes behind its name. Name every control they have
to use, until what they want works and not only to the first save. A control that only opens
the next one is left out when that is open already, and shown when it is closed, also if you
did not name it.
A name that ends with ':' goes on with whose it is, such as key.edit:openrouter.
More for a step, seldom needed: "unless", a control or a list of them: when one is in view and
the control of the step is not, it is left out. "done", what ends it, when it is not what
stands behind the name: click, filled, gone (something was chosen and it went away), next (a button on the note)."""
_SHOW = (
    "## The user has KT open now\n\nWhen they want something here, or ask how to do it, "
    "and kt_set does not do it, only they can press it: do not describe it or offer to do "
    "it, show it before you answer. Call kt_point with steps, each a control of these and "
    "a text of yours in {language}, which calls the control what stands on it (the words "
    "in quotes behind its name), one for each thing they press or fill in, until what they want "
    "works and not only to the first save. It frames them one after the other in their "
    "page, across parts of it too. Then one sentence that it is there is enough; "
    "without the call nothing is marked, so do not say it is."
)
PART = "This part of the settings page"
_SHOWN = (
    "It is shown now in the page the user has open, which went to the right part by "
    "itself: they open nothing first. Tell them so in one sentence and do "
    "not repeat the steps; when they speak from ktui or a chat app, name them in a few "
    "words. kt_look(at='page') says how far they are."
)
_ENOUGH = " After {last}, new creatures start with {model}."
_GO_ON = (
    " But it ends at {last}, and KT has no model that works yet. Call kt_point again now, "
    "with all these steps and then {then}, so that they end with one."
)
_OFFER = (
    " It ends at {last}; new creatures go on starting with {model}. Say so in your "
    "sentence, and offer to show the rest too: {then}."
)
_BEHIND = (
    "It is shown in the page the user has open, which is behind something else now. Tell "
    "them to look there, or name the steps in a few words."
)
_NOT_OPEN = (
    "No open page of KT could show it. Give them this link, which opens KT and shows it: "
    "[words]({link}). In ktui, a terminal or a chat app a link does not open the page; "
    "there say the steps in words, with the names the page has."
)


_LESSONS = """\
KT has short lessons of its own, in the language of the page. When the user wants to know how
one of these works, and not only where a button is, begin it with kt_point(lesson=ID), without
steps. After it they can do this:"""
_LESSON_SHOWN = (
    "The lesson has begun in the page the user has open. They do it themselves there, step by "
    "step, with the words of KT; do not repeat them. One sentence that it is there is "
    "enough. kt_look(at='page') says how far they are."
)
_IN_KTUI = " In ktui the user types /lesson, which has lessons for its own pages: work, graph, palette."
_MISSING = {
    "model": (
        "It needs a model that works, and KT has none yet: show them first how to connect "
        "one, with the controls setup.way: ... of kt_look(at='page')."
    ),
    "session": "It needs a running session: begin one with them first.",
    "two": "It needs a session with two creatures: lesson graph shows how to add one.",
    "pearl": "It needs something a creature has made, and there is nothing yet.",
    "place": "The page on this device does not have that part of KT.",
}

_NOTHING_YET = "Nothing is marked yet: call kt_point again with all steps"

_LINKED = re.compile(r"/\?open=([\w/-]*\w)")
_BESIDE = (
    "Your link opens the place, but the user has KT open: kt_point frames the very control "
    "for them. There: {names}."
)
_BESIDE_MOST = 12


def _is_there(here: Here, control: Control) -> bool:
    """Whether the user has the part of the page that ``control`` is in."""
    about = [e for e in ENTRIES if _covers(e, control.place)]
    if not about:
        return True
    return any((here.runs_host or not e.host) and e.there(here) for e in about)


def _covers(entry: Entry, place: str) -> bool:
    """Whether ``place`` is the part of ``entry``, one of its cards, or a page around it."""
    section = entry.page.rpartition("/")[0]
    parts = (entry.page, *(f"{section}/{card}" for card in entry.cards))
    return any(
        part == place or part.startswith(f"{place}/") or place.startswith(f"{part}/")
        for part in parts
        if part
    )


def _steps(here: Here, given: Any) -> list[dict[str, Any]]:
    """The steps as the page takes them; the first mistake is raised."""
    if isinstance(given, str):
        try:
            given = json.loads(given)
        except ValueError as exc:
            raise InvalidRequestError(f"'steps' is no JSON: {exc}") from exc
    if isinstance(given, Mapping):
        # "steps.1.control=..." of a command line.
        given = [given[key] for key in sorted(given, key=lambda k: (len(k), k))]
    if not isinstance(given, list) or not 1 <= len(given) <= STEPS:
        raise InvalidRequestError(
            f"'steps' is a list of 1 to {STEPS} objects with control and text"
        )
    steps: list[dict[str, Any]] = []
    for number, step in enumerate(given, 1):
        if isinstance(step, Mapping):
            name = _with_colon(str(step.get("control") or ""))
            step = {**step, "control": _whose(name, steps)}
        steps.append(_step(here, number, step))
    return steps


def _with_colon(name: str) -> str:
    """``way.open.home`` as ``way.open:home``, when there is such a control."""
    if name in controls():
        return name
    fitting = [
        one for one in controls() if one.endswith(":") and name.startswith(one[:-1])
    ]
    one = max(fitting, key=len, default="")
    behind = name[len(one) :] if one and name[len(one) - 1 :][:1] == "." else ""
    return one + behind if behind else name


def _whose(name: str, before: list[dict[str, Any]]) -> str:
    """``key.save`` after a step at ``key.edit:openai`` as ``key.save:openai``."""
    known = controls().get(f"{name.rstrip(':')}:")
    if known is None or control_of(name) is not None or not known.behind.endswith(":"):
        return name
    opened = [s["control"] for s in before if s["control"].startswith(known.behind)]
    return known.name + opened[-1].removeprefix(known.behind) if opened else name


def _step(here: Here, number: int, given: Any) -> dict[str, Any]:
    if not isinstance(given, Mapping) or not str(given.get("text") or "").strip():
        raise InvalidRequestError(f"Step {number} needs a control and a text")
    text = str(given["text"]).strip()
    if len(text) > TEXT:
        raise InvalidRequestError(
            f"The text of step {number} is too long: one or two short sentences"
        )
    control = _named(here, number, given.get("control"))
    done = given.get("done") or control.done
    if done not in DONE:
        raise InvalidRequestError(f"'done' of step {number}: {', '.join(DONE)}")
    unless = given.get("unless") or []
    unless = [unless] if isinstance(unless, str) else list(unless)
    for name in unless:
        _named(here, number, name)
    step = {"control": str(given["control"]), "text": text, "done": done}
    if step["control"].startswith(SETTING):
        step["place"] = control.place
    return {**step, "unless": unless} if unless else step


def _missing(here: Here, steps: list[dict[str, Any]]) -> str:
    """What the last step leaves the user with, when it makes models usable."""
    last = steps[-1]["control"]
    provider = last.partition(":")[2]
    then = [name for name in control_of(last).then if _is_there(here, controls()[name])]
    if not then:
        return ""
    model = get_default_model(with_provider=provider)
    if provider and model.startswith(f"{provider}/"):
        return _ENOUGH.format(last=last, model=model)
    model = usable_model()
    more = _OFFER if model else _GO_ON
    return more.format(last=last, model=model, then=", ".join(then))


def _parts(here: Here) -> dict[str, Control]:
    """The parts of the settings page this user has, by the names steps give them."""
    whole = controls()[SETTING]
    return {
        SETTING + entry.id: replace(whole, name=SETTING + entry.id, place=entry.page)
        for entry in visible(here)
        if _is_part(entry) and entry.there(here)
    }


def _is_part(entry: Entry) -> bool:
    return entry.page.startswith("settings/")


def _named(here: Here, number: int, name: Any) -> Control:
    name = str(name or "")
    parts = _parts(here) if name.startswith(SETTING) else {}
    control = parts.get(name) if parts else control_of(name)
    if control is None and (whose := controls().get(f"{name.rstrip(':')}:")):
        raise InvalidRequestError(
            f"Step {number}: {whose.name} needs a name behind it, written "
            f"{whose.name}NAME. {whose.what}"
        )
    if control is None:
        known = [*parts, *(c.name for c in controls().values())]
        near = get_close_matches(name, known, 4, 0.4)
        hint = f" Near it: {', '.join(near)}." if near else ""
        raise InvalidRequestError(
            f"Step {number}: there is no control {name!r}.{hint} "
            "kt_look(at='page') lists them"
        )
    if not _is_there(here, control):
        raise InvalidRequestError(
            f"Step {number}: {name} is not in the page of this user; whoever runs this "
            "KT has it"
        )
    return control


async def point(service: Any, reach: Reach, args: dict[str, Any]) -> Outcome:
    """Show the user where to do something, in the page they have open."""
    here = Here(service, reach)
    if args.get("lesson"):
        return await _teach(here, str(args["lesson"]))
    try:
        steps = await asyncio.to_thread(_steps, here, args.get("steps"))
    except InvalidRequestError as exc:
        raise InvalidRequestError(f"{str(exc).rstrip('.')}. {_NOTHING_YET}") from exc
    pages = pages_of(as_engine(service))
    page = pages.front()
    shown = await pages.show(steps)
    if shown.shown:
        text = _SHOWN if page.visible else _BEHIND
        text += await asyncio.to_thread(_missing, here, steps)
    else:
        text = _NOT_OPEN.format(link=_link(shown))
    words = [step["text"] for step in steps]
    did = {"do": "point", "text": words[0], "steps": words, "shown": shown.shown}
    return Outcome(text, did=did)


async def _teach(here: Here, name: str) -> Outcome:
    """Begin one of KT's own lessons in the page the user has open."""
    lesson = lessons().get(name)
    if lesson is None or not await asyncio.to_thread(_has_lesson, here, lesson):
        known = [
            one.id
            for one in lessons().values()
            if await asyncio.to_thread(_has_lesson, here, one)
        ]
        raise InvalidRequestError(
            f"There is no lesson {name!r} for this user. There are: {', '.join(known)}"
        )
    pages = pages_of(as_engine(here.service))
    page = pages.front()
    said = texts("en")
    steps = [
        {"control": step["control"], "text": said[f"lesson.{name}.{step['say']}"]}
        for step in lesson.steps_on(page.layout if page else "")
    ]
    shown = await pages.show(steps, name)
    if shown.shown:
        text = _LESSON_SHOWN if page.visible else _BEHIND
    elif shown.missing:
        text = f"Not shown: {_MISSING.get(shown.missing, shown.missing)}"
    else:
        text = _NOT_OPEN.format(link=_link(shown)) + _IN_KTUI
    words = [step["text"] for step in steps]
    title = texts(page.language if page else "en")[f"lesson.{name}.title"]
    did = {"do": "point", "text": title, "steps": words}
    return Outcome(text, did={**did, "shown": shown.shown})


def _has_lesson(here: Here, lesson: Lesson) -> bool:
    if lesson.needs == "host" and not here.runs_host:
        return False
    if lesson.needs == "app" and not is_mobile_profile():
        return False
    # "channel.open:" is any one of them.
    first = lesson.steps[0]["control"]
    return _is_there(here, controls().get(first) or control_of(first))


async def _lessons_there(here: Here) -> list[str]:
    """The lessons this user has, for the answer to ``kt_look at='page'``."""
    lines = [
        f"- {one.id}: {one.after}"
        for one in lessons().values()
        if await asyncio.to_thread(_has_lesson, here, one)
    ]
    return ["", _LESSONS + _IN_KTUI, *lines]


def _link(guide: Guide) -> str:
    """The page of the first step, without its card, which settings would frame, too."""
    first = guide.steps[0]
    if guide.lesson:
        first = {**first, "place": lessons()[guide.lesson].place}
    place = (first.get("place") or control_of(first["control"]).place).split("/")
    return f"/?open={'/'.join(place[:2])}&point={guide.id}"


def has_page(service: Any) -> bool:
    """Whether the user has a page of KT open."""
    return service is not None and pages_of(as_engine(service)).front() is not None


def page_language(service: Any) -> str:
    """The language of the page the user has open; empty without one."""
    page = service and pages_of(as_engine(service)).front()
    return page.language if page else ""


async def ways_to_show(here: Here, entries: list[Entry]) -> str:
    """What can be framed of the settings ``entries``; empty when nothing can."""
    known = controls()
    near, parts = [], []
    for entry in entries:
        own = [
            control
            for control in known.values()
            if control.name != SETTING and _covers(entry, control.place)
        ]
        near += own
        if not own and _is_part(entry) and entry.there(here):
            parts.append(replace(known[SETTING], name=SETTING + entry.id, what=PART))
    after = [known[name] for control in near for name in control.then]
    there = [
        control
        for control in dict.fromkeys([*near, *after])
        if await asyncio.to_thread(_is_there, here, control)
    ]
    there += parts
    page = pages_of(as_engine(here.service)).front()
    if not there or page is None:
        return ""
    _, words = await page.look()
    lines = [_line(control, words) for control in there]
    return "\n".join([_in_language(_SHOW, page), *lines])


def _in_language(text: str, page: Page | None) -> str:
    """``text`` with the language the notes of a guide are written in."""
    shown = f" (their page is in {page.language})" if page and page.language else ""
    return text.replace("{language}", f"the language they write to you in{shown}")


def _line(control: Control, words: Mapping[str, str]) -> str:
    says = _quoted(words.get(control.name))
    return f"- {control.name} ({control.done}){says}: {control.what}"


def _quoted(words: str | None) -> str:
    plain = " ".join((words or "").replace('"', "'").split())[:WORDS]
    return f' "{plain}"' if plain else ""


_OTHERS = (
    "Controls of the other parts, by name. kt_look(at='page', search=WORDS) says what those "
    "are that fit."
)
_NONE_FIT = "No control fits {search!r}; all of them:"


async def look_at_page(service: Any, reach: Reach, search: str = "") -> str:
    """The page the user has open, and every control that can be shown.

    Those of the part they look at, or those that fit ``search``, are told in full.
    """
    here = Here(service, reach)
    pages = pages_of(as_engine(service))
    page = pages.front()
    how = _in_language(_HOW, page)
    in_view, words = await page.look() if page else (None, {})
    lines = [*_open_page(page, in_view, words), *_last(pages.last_guide()), "", how]
    lines += await _lessons_there(here)
    there = [
        control
        for control in controls().values()
        if await asyncio.to_thread(_is_there, here, control)
    ]
    if search:
        full = [one for one in there if _fits(one, words, guide.subjects(search))]
        if full:
            return "\n".join([*lines, *_by_place(full, words)])
        lines += ["", _NONE_FIT.format(search=search)]
        full = []
    else:
        full = [one for one in there if page and _is_near(page.place, one.place)]
    rest: dict[str, list[str]] = {}
    for control in there:
        if control not in full:
            rest.setdefault(control.place, []).append(control.name)
    lines += [*_by_place(full, words), "", _OTHERS]
    lines += [f"/?open={place}: {', '.join(names)}" for place, names in rest.items()]
    return "\n".join(lines)


def _by_place(shown: list[Control], words: Mapping[str, str]) -> list[str]:
    lines, place = [], ""
    for control in shown:
        if control.place != place:
            place = control.place
            lines += ["", f"/?open={place}"]
        lines.append(_line(control, words))
    return lines


def _fits(control: Control, words: Mapping[str, str], wanted: list[str]) -> bool:
    said = " ".join((control.name, control.place, control.what))
    said = f"{said} {words.get(control.name, '')}".lower()
    return any(word in said for word in wanted)


def _is_near(open_at: str, place: str) -> bool:
    """Whether ``place`` is the part of the page ``open_at``, or one inside or around it."""
    if not open_at:
        return False
    return f"{place}/".startswith(f"{open_at}/") or f"{open_at}/".startswith(
        f"{place}/"
    )


def beside_a_link(service: Any, text: str) -> str:
    """The controls that ``text`` only gives a link to, when a page could frame them."""
    if "/?open=" not in text or not has_page(service):
        return ""
    last = pages_of(as_engine(service)).last_guide()
    if last is not None and last.shown and not last.ended:
        return ""
    names = [
        control.name
        for place in dict.fromkeys(_LINKED.findall(text))
        for control in controls().values()
        if control.name != SETTING and f"{control.place}/".startswith(f"{place}/")
    ]
    if not names:
        return ""
    return _BESIDE.format(names=", ".join(names[:_BESIDE_MOST]))


def _open_page(
    page: Page | None, in_view: list[str] | None, words: Mapping[str, str]
) -> list[str]:
    if page is None:
        return ["The user has no page of KT open now."]
    device = "a phone" if page.layout == "phone" else "a computer"
    state = "looks at" if page.visible else "has open, behind something else,"
    lines = [
        f"The user {state} KT on {device}, in the language {page.language or '?'}, "
        f"at {page.place or 'its start'}.",
    ]
    if in_view is not None:
        names = [f"{n}{_quoted(words.get(n))}" for n in in_view if control_of(n)]
        listed = ", ".join(names[:IN_VIEW]) or "none of the controls"
        lines.append(f"In view there now: {listed}")
    return lines


def _last(guide: Guide | None) -> list[str]:
    if guide is None:
        return []
    many = len(guide.steps)
    match guide.ended:
        case "done":
            state = "The user went through all of it."
        case "closed":
            state = f"The user closed it at step {guide.at + 1} of {many}."
        case _ if not guide.shown:
            state = "It has not been opened."
        case _:
            step = guide.steps[guide.at]["text"]
            state = f"The user is at step {guide.at + 1} of {many}: {step}"
    return [f"The last guide you showed: {state}"]


__all__ = [
    "beside_a_link",
    "has_page",
    "look_at_page",
    "page_language",
    "point",
    "ways_to_show",
]
