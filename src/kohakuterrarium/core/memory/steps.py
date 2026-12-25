"""Steps of a plan in a note whose work is over while nobody ticked them."""

import hashlib
import re
from collections.abc import Iterator
from dataclasses import dataclass

from kohakuterrarium.core.memory.model import SESSION, NoteChange
from kohakuterrarium.core.memory.store import Notes

# How many turns the work went on elsewhere before a step counts as left behind.
TURNS_ON = 3

_STEP_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+\[([ xX])\]\s+(\S.*)$", re.MULTILINE)
_WORD_RE = re.compile(r"[^\s`'\"()\[\]{}<>,;]+")
_FILE_RE = re.compile(r"/|\.[a-z]\w{0,7}$")


@dataclass(frozen=True, slots=True)
class Step:
    """One line of a plan with a box in front."""

    words: str
    done: bool


def steps_of(text: str) -> list[Step]:
    """The steps in the text of a note, in their order."""
    found = _STEP_RE.findall(text)
    return [Step(words.strip(), box != " ") for box, words in found]


def step_id(note: NoteChange, step: Step) -> str:
    """What marks that the creature was reminded of a step."""
    said = f"{note.where}:{note.name}:{step.words}"
    return f"step:{hashlib.sha256(said.encode('utf-8')).hexdigest()[:16]}"


def left_behind(notes: Notes, note: NoteChange) -> list[Step]:
    """The open steps of ``note`` whose work is over, and has been for some turns.

    Over is a step that names a file when the creature changed the file and then
    others, and one that names none when a later step was ticked.
    """
    turns = notes.turns()
    if turns is None:
        return []
    steps, found = steps_of(note.text or ""), []
    for index, step in enumerate(steps):
        if step.done:
            continue
        if next(_files_in(step.words), None) is not None:
            last = _last_work(notes, note, step)
        else:
            later = {one.words for one in steps[index + 1 :]}
            last = _ticked_after(notes, note, step, later)
        if last is not None and sum(turn > last for turn in turns) >= TURNS_ON:
            found.append(step)
    return found


def _files_in(words: str) -> Iterator[str]:
    """The words of a step that look like a file or a folder."""
    for word in _WORD_RE.findall(words):
        name = word.replace("\\", "/").lower().rstrip(".:!?")
        if _FILE_RE.search(name) and name.strip("./"):
            yield name.removeprefix("./").strip("/")


def _names(words: str, path: str) -> bool:
    """Whether a step speaks of the file at ``path``, or of a folder it is in."""
    place = f"/{path.replace(chr(92), '/').lower().strip('/')}/"
    return any(f"/{name}/" in place for name in _files_in(words))


def _open_since(notes: Notes, note: NoteChange, step: Step) -> list[NoteChange]:
    """The changes of the note since the step stands in it unticked, the oldest first."""
    if note.where != SESSION:
        return [note]
    since: list[NoteChange] = []
    for change in reversed(notes.history().get(note.name, [])):
        if step not in steps_of(change.text or ""):
            break
        since.insert(0, change)
    return since or [note]


def _last_work(notes: Notes, note: NoteChange, step: Step) -> int | None:
    """The turn of the last change of a file of ``step``, when others were changed since."""
    first = _open_since(notes, note, step)[0]
    since = first.at if first.where == SESSION else first.written or first.at
    changed = [one for one in notes.changed_files() if one.at >= since]
    of_step = [one for one in changed if _names(step.words, one.path)]
    if not of_step or changed[-1] in of_step:
        return None
    return of_step[-1].turn


def _ticked_after(
    notes: Notes, note: NoteChange, step: Step, later: set[str]
) -> int | None:
    """The turn in which the creature ticked one of the steps in ``later`` first."""
    before: set[str] = set()
    for index, change in enumerate(_open_since(notes, note, step)):
        ticked = {one.words for one in steps_of(change.text or "") if one.done} & later
        if index and ticked - before and change.pair is not None:
            return change.pair[0]
        before |= ticked
    return None
