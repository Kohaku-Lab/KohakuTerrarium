"""What a creature puts to the user with ``ask``: its card, its dialog and all of it."""

import re
from dataclasses import fields
from pathlib import Path
from typing import TYPE_CHECKING, Any

from kohakutui.ui import Card, Code, Component, Diff, Markdown, Picker, Prompt, Text

from kohakuterrarium.builtins.ktui.tool_bodies import image_cell, link_of, media_path
from kohakuterrarium.builtins.ktui.words import say
from kohakuterrarium.modules.output.questions.model import NO, YES, ran_lines

if TYPE_CHECKING:
    from kohakuterrarium.builtins.ktui.shell import KtuiShell
    from kohakuterrarium.builtins.ktui.view import CreatureView

# lets a prompt say what is typed in it, with a KohakuTUI that can
REPORTS_DRAFT = (
    {"report_draft": True} if "report_draft" in {f.name for f in fields(Prompt)} else {}
)
OWN_WORDS = "__own"
LATER = "__later"
SHOW_ALL = "__show_all"
_OPTION = "option:"
# more answers than keys 1 to 9 stand in a list instead
MOST_KEYS = 9
MAX_SHOWN = 200_000
_DIFFS = {".diff", ".patch"}
_IMAGES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp"}
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ANSWER = re.compile(
    r'\[answer to q_[0-9a-f]{6} "(?P<title>[^\n]*?)"(?: from (?P<by>[^\n\]]*))?\] '
)


def is_asked(payload: dict | None) -> bool:
    """Whether an interactive event is a question of ``ask``."""
    return bool((payload or {}).get("question_id"))


def brief(spec: dict[str, Any]) -> str:
    """The card at the input: everything but its title, with the options by number."""
    parts = [_BOLD.sub(r"\1", str(spec.get("text") or ""))]
    if shown := spec.get("show"):
        parts.append("\n".join(f"↗ {name_of(item)}" for item in shown))
    parts.append(
        "\n".join(
            f"{option['id']}  {option['label']}"
            + (f"  {option['description']}" if option.get("description") else "")
            for option in spec.get("options") or ()
        )
    )
    if spec.get("yes"):
        parts.append(say("Yes: {what}", what=spec["yes"]))
    if then := spec.get("then"):
        lines = "\n".join(f"  {entry['shown']}" for entry in then)
        parts.append(f"{say('After a yes, without asking again:')}\n{lines}")
    if spec.get("until"):
        parts.append(say("Until {when}", when=spec["until"]))
    parts += said_lines(spec)
    return "\n".join(part for part in parts if part)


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


def answers(spec: dict[str, Any], clipped: bool) -> list[tuple[str, str]]:
    """What one can answer, ``(id, label)``, the likely ones first."""
    found = [
        (f"{_OPTION}{one['id']}", str(one["label"]))
        for one in spec.get("options") or ()
    ]
    if spec.get("takes_yes"):
        found.append((YES, say("Yes")))
    found.append((OWN_WORDS, say("In my own words")))
    found.append((NO, say("No, or not now")))
    if clipped:
        found.append((SHOW_ALL, say("Show all of it")))
    return found


def only_words(spec: dict[str, Any]) -> bool:
    """Whether nothing but words can answer it."""
    return is_asked(spec) and not (spec.get("options") or spec.get("takes_yes"))


def dialog(spec: dict[str, Any], title: str, clipped: bool) -> Card | Picker:
    """The answers by key: 1 to 9, or a list when there are more."""
    offered = answers(spec, clipped)
    if len(offered) <= MOST_KEYS:
        actions = [
            {"id": one, "label": f"{number} {label}"}
            for number, (one, label) in enumerate(offered, 1)
        ]
        return Card(dock="input", title=title, actions=actions)
    items = [{"label": label, "value": one} for one, label in offered]
    return Picker(dock="input", items=items, title=title, esc=say("later"))


def words_dialog(title: str, spec: dict[str, Any], typed: str | None) -> Prompt:
    return Prompt(
        dock="input",
        question=title,
        placeholder=spec.get("placeholder") or None,
        multiline=True,
        value=typed or None,
        esc=say("later"),
        **REPORTS_DRAFT,
    )


def reply_of(chosen: str) -> tuple[str, dict[str, Any]]:
    """The action and the values of a pressed answer."""
    if chosen.startswith(_OPTION):
        return "submit", {"selected": chosen.removeprefix(_OPTION)}
    return chosen, {}


def said(spec: dict[str, Any], action_id: str, values: dict[str, Any]) -> str:
    """An answer as others read it."""
    if action_id in (YES, NO):
        word = say("yes") if action_id == YES else say("not now")
        return " · ".join(
            part for part in (word, str(values.get("text") or "")) if part
        )
    names = {str(one["id"]): str(one["label"]) for one in spec.get("options") or ()}
    picked = values.get("selected")
    picked = picked if isinstance(picked, list) else [picked] if picked else []
    parts = [names.get(str(one), str(one)) for one in picked]
    return " · ".join(part for part in (*parts, str(values.get("text") or "")) if part)


def shown_message(text: str) -> str:
    """A message that brings an answer, as the user reads their own answer."""
    found = _ANSWER.match(text)
    if found is None:
        return text
    by = f" ({found['by']})" if found["by"] else ""
    return f"{found['title']}{by}\n→ {text[found.end():]}"


async def whole(
    spec: dict[str, Any], view: "CreatureView", shell: "KtuiShell"
) -> list[Component]:
    """Everything the question says, with the files as they were when it was asked."""
    parts: list[Component] = []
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
        parts.append(Text(say("After a yes, without asking again:")))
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


async def _shown(
    item: dict[str, Any], view: "CreatureView", shell: "KtuiShell"
) -> Component:
    """A file with what it holds, a pearl or an address as a link."""
    name, url = name_of(item), str(item.get("url") or "")
    if item.get("kind") != "file" or not url:
        target = link_of(url, view.media) if url else None
        return Text(f"↗ {name}", link=target, tone="accent")
    ending = Path(name).suffix.lower()
    if ending in _IMAGES:
        entry = shell.entries.get(view.creature_id)
        fetch = getattr(getattr(entry, "creature", None), "inline_media", None)
        return image_cell(await fetch(url) if fetch else url, name, place=view.media)
    text = await _text(url, view, shell)
    if text is None:
        return Text(f"↗ {name}", link=link_of(url, view.media), tone="accent")
    if ending in _DIFFS:
        return Diff(text=text, path=name)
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
