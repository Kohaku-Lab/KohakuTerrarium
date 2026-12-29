"""What a creature puts to the user with ``ask``: its card, its dialog and all of it."""

import re
from collections.abc import Collection, Sequence
from dataclasses import dataclass, fields
from itertools import chain
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Code, Component, Diff, Markdown, Picker, Prompt, Text

from kohakuterrarium.modules.output.questions.calls import SHELL
from kohakuterrarium.modules.output.questions.model import NO, YES, ran_lines
from kohakuterrarium.skills.user_slash import typed_line
from kohakuterrarium.studio.sessions.questions import since_asked_in
from kohakuterrarium.terminal.ktui.asked.answer import told
from kohakuterrarium.terminal.ktui.asked.lines import (
    is_patch,
    files_of,
    lines_of,
    new_in_patch,
)
from kohakuterrarium.terminal.ktui.format import one_line
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import (
    image_cell,
    link_of,
    media_path,
)
from kohakuterrarium.terminal.ktui.words import many, say
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.signs import signs_shown

if TYPE_CHECKING:
    from kohakuterrarium.terminal.ktui.shell.shell import KtuiShell
    from kohakuterrarium.terminal.ktui.view.view import CreatureView

logger = get_logger(__name__)

# lets a prompt say what is typed in it, with a KohakuTUI that can
REPORTS_DRAFT = (
    {"report_draft": True} if "report_draft" in {f.name for f in fields(Prompt)} else {}
)
OWN_WORDS = "__own"
LATER = "__later"
SHOW_ALL = "__show_all"
REMARK = "__remark"
REMARKS = "__remarks"
LEAVE_OUT = "__leave_out"
REPLACED = "replaced by a newer version"
_OPTION = "option:"
# more answers than keys 1 to 9 stand in a list instead
MOST_KEYS = 9
MAX_SHOWN = 200_000
_IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
_NO_TEXT = {".pdf", ".zip", ".mp3", ".wav", ".ogg", ".mp4", ".webm", ".mov", ".docx"}
_MARKS = re.compile(r"\*\*(.+?)\*\*|`([^`\n]+)`")
_ANSWER = re.compile(
    r'\[answer to q_[0-9a-f]{6} "(?P<title>[^\n]*?)"(?: from (?P<by>[^\n\]]*))?\] '
)


@dataclass
class Former:
    """The version of a question before the one that is open, and what the user said to it."""

    spec: dict[str, Any]
    said: str = ""


def is_asked(payload: dict | None) -> bool:
    """Whether an interactive event is a question of ``ask``."""
    return bool((payload or {}).get("question_id"))


def left_out(place: str) -> dict[str, Any]:
    """The remark that a yes shall not take what is shown at ``place``."""
    return {"place": place, "text": say("Leave this out"), "out": True}


def remark_lines(
    remarks: Sequence[dict[str, Any]], marked: Collection[str] = ()
) -> list[str]:
    """What the user said to parts of it so far; the parts in ``marked`` show themselves
    that they are left out."""
    return [
        (
            f"✗ {signs_shown(one['place'])}"
            if one.get("out")
            else f"✎ {signs_shown(words_of(one))}"
        )
        for one in remarks
        if one["place"] not in marked or not one.get("out")
    ]


def brief(spec: dict[str, Any], remarks: Sequence[dict[str, Any]] = ()) -> str:
    """The card at the input: everything but its title, with the options by number and
    the ``remarks`` that go with the answer."""
    parts = [_MARKS.sub(lambda m: m[1] or m[2], str(spec.get("text") or ""))]
    out = {one["place"] for one in remarks if one.get("out")}
    names = [name_of(item) for item in spec.get("show") or ()]
    if shown := spec.get("show"):
        parts.append(
            "\n".join(
                f"{'✗' if name in out else '↗'} {signs_shown(name)}{_size(item)}"
                for name, item in zip(names, shown)
            )
        )
    parts += remark_lines(remarks, names)
    parts.append(
        "\n".join(
            f"{option['id']}  {option['label']}"
            + (f"  {option['description']}" if option.get("description") else "")
            for option in spec.get("options") or ()
        )
    )
    if spec.get("yes"):
        parts.append(say("Yes: {what}", what=spec["yes"]))
    if then := [
        one["shown"] for one in spec.get("then") or () if not _folds(spec, one)
    ]:
        between = " " if len(then) == 1 else "\n  "
        parts.append(between.join([_after_a_yes(spec), *then]))
    if spec.get("until"):
        parts.append(say("Until {when}", when=spec["until"]))
    parts += said_lines(spec)
    return "\n".join(part for part in parts if part)


def _folds(spec: dict[str, Any], call: dict[str, Any]) -> bool:
    """Whether the sentence of the yes stands for this call of a tool at the input."""
    return bool(spec.get("yes")) and call.get("tool", SHELL) != SHELL


def _after_a_yes(spec: dict[str, Any]) -> str:
    """What stands above the commands of ``then``."""
    if spec.get("outside"):
        return say("After a yes, in its own program:")
    return say("After a yes, without asking again:")


def said_lines(spec: dict[str, Any], start: int = 0) -> list[str]:
    """What managers said to it, from the remark at ``start`` on."""
    return [
        say("{who} says: {text}", who=one["by"], text=one["text"])
        for one in (spec.get("said") or ())[start:]
    ]


def name_of(item: dict[str, Any]) -> str:
    match item.get("kind"):
        case "pearl":
            return f"{item['title']}  ({say('Pearl')})"
        case "link":
            return str(item["url"])
    return str(item.get("name") or item.get("path") or "")


def _size(item: dict[str, Any]) -> str:
    """How many files a shown patch changes."""
    count = item.get("files") or 0
    return f"  {many(count, '{n} file', '{n} files')}" if count else ""


def _has_parts(spec: dict[str, Any]) -> bool:
    """Whether a yes can take one thing of it and leave another."""
    parts = sum(one.get("files") or 1 for one in spec.get("show") or ())
    return bool(spec.get("takes_yes")) and parts > 1


def answers(
    spec: dict[str, Any], clipped: bool, remarks: int = 0
) -> list[tuple[str, str]]:
    """What one can answer, ``(id, label)``. ``remarks``: how many are kept, which go with
    any answer; the first one moves no other answer to another key."""
    found = [
        (f"{_OPTION}{one['id']}", str(one["label"]))
        for one in spec.get("options") or ()
    ]
    if spec.get("takes_yes"):
        with_them = many(
            remarks, "Yes, with the {n} remark", "Yes, with the {n} remarks"
        )
        found.append((YES, with_them if remarks else say("Yes")))
    found.append((OWN_WORDS, say("In my own words")))
    found.append((NO, say("No, or not now")))
    if _has_parts(spec):
        found.append((LEAVE_OUT, say("Leave a part out")))
    if any(map(_is_text, _all_shown(spec))):
        found.append((REMARK, say("Comment on a line")))
    if clipped or any(_folds(spec, one) for one in spec.get("then") or ()):
        found.append((SHOW_ALL, say("Show all of it")))
    if remarks:
        label = many(remarks, "Send the {n} remark", "Send the {n} remarks")
        found.append((REMARKS, label))
    return found


def words_with(spec: dict[str, Any], chosen: str) -> dict[str, Any] | None:
    """The option ``chosen`` when it asks for words beside it."""
    picked = chosen.removeprefix(_OPTION) if chosen.startswith(_OPTION) else None
    options = spec.get("options") or ()
    return next(
        (o for o in options if str(o["id"]) == picked and o.get("remark")), None
    )


def only_words(spec: dict[str, Any]) -> bool:
    """Whether nothing but words can answer it."""
    return is_asked(spec) and not (spec.get("options") or spec.get("takes_yes"))


def dialog(
    spec: dict[str, Any], title: str, clipped: bool, remarks: int = 0
) -> Card | Picker:
    """The answers by key: 1 to 9, or a list when there are more. Enter sends the
    ``remarks`` there are, and not a yes."""
    offered = answers(spec, clipped, remarks)
    first = REMARKS if remarks else None
    if len(offered) <= MOST_KEYS:
        actions = [
            {"id": one, "label": f"{number} {label}"}
            for number, (one, label) in enumerate(offered, 1)
        ]
        words = {"words": True, "esc": say("later")}
        return Card(dock="input", title=title, actions=actions, default=first, **words)
    items = [
        {"label": label, "value": one, "current": one == first}
        for one, label in offered
    ]
    return Picker(dock="input", items=items, title=title, esc=say("later"))


def words_dialog(title: str, spec: dict[str, Any], typed: str | None) -> Prompt:
    return Prompt(
        dock="input",
        question=title,
        placeholder=spec.get("placeholder")
        or (say("The path of a folder") if spec.get("folder") else None),
        multiline=True,
        value=typed or None,
        esc=say("later"),
        **REPORTS_DRAFT,
    )


def reply_of(chosen: str) -> tuple[str, dict[str, Any]]:
    """The action and the values of a pressed answer."""
    if chosen.startswith(_OPTION):
        return "submit", {"selected": chosen.removeprefix(_OPTION)}
    if chosen == REMARKS:
        return "submit", {}
    return chosen, {}


def said(spec: dict[str, Any], action_id: str, values: dict[str, Any]) -> str:
    """An answer as others read it."""
    remarks = [words_of(one) for one in values.get("remarks") or ()]
    text = str(values.get("text") or "")
    if action_id in (YES, NO):
        word = say("yes") if action_id == YES else say("not now")
        return " · ".join(part for part in (word, text, *remarks) if part)
    names = {str(one["id"]): str(one["label"]) for one in spec.get("options") or ()}
    picked = values.get("selected")
    picked = picked if isinstance(picked, list) else [picked] if picked else []
    parts = [names.get(str(one), str(one)) for one in picked]
    return " · ".join(part for part in (*parts, text, *remarks) if part)


def words_of(remark: dict[str, str]) -> str:
    return f"{remark['place']}: {remark['text']}"


def unsent(values: dict[str, Any]) -> str:
    """What the user typed for an answer, to be copied when it did not arrive."""
    typed = [str(values.get("text") or ""), *map(words_of, values.get("remarks") or ())]
    return "\n".join(part for part in typed if part.strip())


def shown_message(text: str) -> str:
    """A message as its user wrote it: an answer to a question, or the line of a skill."""
    found = _ANSWER.match(text)
    if found is None:
        return typed_line(text)
    by = f" ({found['by']})" if found["by"] else ""
    return f"{found['title']}{by}\n→ {told(text[found.end():])}"


async def since_asked(
    version: str, view: "CreatureView", shell: "KtuiShell"
) -> Component | None:
    """What became of the work that a proposal hands in, when there is something to tell."""
    entry = shell.entries.get(view.creature_id)
    ask = getattr(getattr(entry, "creature", None), "questions_since", None)
    store = getattr(getattr(entry, "agent", None), "session_store", None)
    try:
        if ask is not None:
            found = await ask()
        elif store is not None:
            found = await since_asked_in(store)
        else:
            return None
    except Exception as exc:  # noqa: BLE001 - the question is shown without it
        logger.debug("What became of a proposal is not known", error=str(exc))
        return None
    match found.get(version) or {}:
        case {"in": branch}:
            return Text(
                f"✓ {say('Already in {branch}', branch=branch)}", tone="success"
            )
        case {"gone": name}:
            return Text(f"· {say('{name} is gone', name=name)}", tone="attention")
    return None


async def whole(
    spec: dict[str, Any],
    view: "CreatureView",
    shell: "KtuiShell",
    former: Former | None = None,
) -> list[Component]:
    """Everything the question says, with the files as they were when it was asked, and
    what is new in them since the ``former`` version."""
    parts: list[Component] = []
    if former is not None:
        number = former.spec.get("number")
        if former.said:
            said = say("You said to version {n}: {text}", n=number, text=former.said)
            parts.append(Text(said, tone="accent"))
        parts += await _news(spec, former, view, shell)
    if spec.get("text"):
        parts.append(Markdown(source=spec["text"]))
    for option in spec.get("options") or ():
        parts.append(
            Text(
                spans=[
                    {"text": f"{option['id']}  ", "tone": "accent"},
                    {"text": option["label"], "bold": True},
                    {"text": f"  {option.get('description') or ''}", "tone": "muted"},
                ],
                hang=3,
            )
        )
        parts += [await _shown(one, view, shell) for one in option.get("show") or ()]
    parts += [await _shown(one, view, shell) for one in spec.get("show") or ()]
    if spec.get("yes"):
        parts.append(Text(say("Yes: {what}", what=spec["yes"])))
    if then := spec.get("then"):
        parts.append(Text(_after_a_yes(spec)))
        done = spec.get("done") or ()
        parts += [
            Code(value=("✓ " if index in done else "") + entry["shown"])
            for index, entry in enumerate(then)
        ]
    if spec.get("ran"):
        parts.append(Text(say("It ran:"), tone="muted"))
        parts.append(Code(value="\n".join(ran_lines(spec, say("failed")))))
    if spec.get("undo"):
        parts.append(Text(say("To undo: {how}", how=spec["undo"]), tone="muted"))
    if spec.get("until"):
        parts.append(Text(say("Until {when}", when=spec["until"]), tone="attention"))
    return parts


async def _news(
    spec: dict[str, Any], former: Former, view: "CreatureView", shell: "KtuiShell"
) -> list[Component]:
    """What changed in the files that the version before showed too."""
    known = {name_of(one): one for one in _all_shown(former.spec)}
    parts: list[Component] = []
    for item in _all_shown(spec):
        name = name_of(item)
        old = known.get(name)
        if not _is_text(item) or old is None or old.get("url") == item.get("url"):
            continue
        texts = [await _text(str(one.get("url")), view, shell) for one in (old, item)]
        if None in texts or texts[0] == texts[1]:
            continue
        if is_patch(name):
            change = new_in_patch(*texts)
            shown = Diff(text=change, path=signs_shown(name)) if change else None
        else:
            shown = Diff(old=texts[0], new=texts[1], path=signs_shown(name))
        if shown is not None:
            number = former.spec.get("number")
            parts += [Text(say("New since version {n}:", n=number), bold=True), shown]
    return parts + ([Text(say("All of it:"), bold=True)] if parts else [])


async def places(
    spec: dict[str, Any], view: "CreatureView", shell: "KtuiShell"
) -> list[dict[str, Any]]:
    """The lines of its files as rows of a list; the value of a row is its place."""
    rows = []
    for item in filter(_is_text, _all_shown(spec)):
        name = name_of(item)
        text = await _text(str(item["url"]), view, shell) or ""
        rows += [
            {
                "label": f"{line.number:>4}  {one_line(line.text, 160)}",
                "value": line.place(name),
                "group": signs_shown(line.file or name),
            }
            for line in lines_of(name, text)
        ]
    return rows


async def parts(
    spec: dict[str, Any], view: "CreatureView", shell: "KtuiShell"
) -> list[dict[str, Any]]:
    """What can be left out, as rows of a list: each shown thing, of a patch its files."""
    rows = []
    for item in spec.get("show") or ():
        name = name_of(item)
        patch = is_patch(name) and _is_text(item)
        text = await _text(str(item["url"]), view, shell) if patch else None
        places = [f"{name} {file}" for file in files_of(text or "")] or [name]
        rows += [{"label": signs_shown(place), "value": place} for place in places]
    return rows


def _all_shown(spec: dict[str, Any]) -> list[dict[str, Any]]:
    """What the question shows, its options included."""
    of_options = (one.get("show") or () for one in spec.get("options") or ())
    return [*(spec.get("show") or ()), *chain.from_iterable(of_options)]


def _is_text(item: dict[str, Any]) -> bool:
    """Whether it is a file with lines, as far as its name says."""
    ending = Path(name_of(item)).suffix.lower()
    known = item.get("kind") == "file" and item.get("url")
    return bool(known) and ending not in _IMAGES | _NO_TEXT


async def _shown(
    item: dict[str, Any], view: "CreatureView", shell: "KtuiShell"
) -> Component:
    """A file with what it holds, a pearl or an address as a link."""
    name, url = name_of(item), str(item.get("url") or "")
    if item.get("kind") != "file" or not url:
        target = link_of(url, view.media) if url else None
        return Text(f"↗ {signs_shown(name)}", link=target, tone="accent")
    ending = Path(name).suffix.lower()
    if ending in _IMAGES:
        entry = shell.entries.get(view.creature_id)
        fetch = getattr(getattr(entry, "creature", None), "inline_media", None)
        return image_cell(await fetch(url) if fetch else url, name, place=view.media)
    text = await _text(url, view, shell)
    if text is None:
        link = link_of(url, view.media) or None
        return Text(f"↗ {signs_shown(name)}", link=link, tone="accent")
    if is_patch(name):
        return Diff(text=text, path=signs_shown(name))
    if ending == ".md":
        return Markdown(source=text)
    return Code(value=text, lang=ending.lstrip(".") or None)


async def _text(url: str, view: "CreatureView", shell: "KtuiShell") -> str | None:
    """The text of a file of the session; None for one that is large or no text."""
    entry = shell.entries.get(view.creature_id)
    fetch = getattr(getattr(entry, "creature", None), "read_media", None)
    if fetch is not None:
        data = await fetch(url)
    else:
        path = media_path(url, view.media)
        small = path is not None and path.stat().st_size <= MAX_SHOWN
        data = path.read_bytes() if small else None
    if data is None or len(data) > MAX_SHOWN or b"\0" in data:
        return None
    return data.decode("utf-8", "replace")
