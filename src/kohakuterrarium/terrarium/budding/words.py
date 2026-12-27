"""What the model of a bud, and of its original, is told."""

from kohakuterrarium.terrarium.budding.folder import OwnFolder

SOURCE = "budding"

_BEGIN = """You are `{name}` now, a bud of `{of}`: the conversation up to here was `{of}`'s, \
and you go on from it on your own. `{of}` works on by itself and does not see what you do.
- What still ran, waited or was open above (jobs, sub-agents, timers, questions, Drives) \
stayed with `{of}`: nothing of it comes back to you, and none of it is yours to do unless \
you are asked."""
_ORIGINAL = """You became two: `{name}`, your bud, knows this conversation up to here and \
goes on from it on its own. You are `{of}` as before, and all that ran or was open stays \
yours.{where}"""
_BESIDE = " It works in the same folder: you both change the same files."
_APART = """ It works in a copy of its own, on the branch `{branch}`; its changes are not in \
your folder until they are merged."""
_OTHER_ASKED = """
- `{other}` was asked, and you were not:
{asked}
- That is `{other}`'s, and what you are asked is yours. What is wanted in two ways, as two \
versions to choose from, each of you does in one way: you yours, `{other}` the other."""
_TAKEN = """The user said yes to what your bud `{name}` handed in: "{title}". `{name}` brings \
it in itself{where}. This is only for you to know."""
_TAKEN_WHERE = ", from the branch `{branch}` into `{source}`: files there may change"
_TURNED_DOWN = """The user said no, or not now, to what your bud `{name}` handed in: \
"{title}".{where} This is only for you to know."""
_NOT_THERE = " It is not in your folder."
_SAME = "- `{of}` works in the same folder: you both change the same files."
_OWN = """- You work in a copy of your own, `{folder}`, on the branch `{branch}`. The paths \
above that begin with `{source}` are `{of}`'s: use the same file below `{root}`. Files that \
Git ignores, such as installed packages, are not in it.{carried}
- When your work is done, commit it and {hand_in}."""
_GONE = "Your copy of the project, `{root}`, was deleted while this session was closed."
_NEW_COPY = """You have a new one, made of `{source}` as it is now: you work in `{folder}`, \
on the branch `{branch}`, which begins at `{base}`. What you had changed is in it as far as \
it had been merged. Read a file again before you rely on what you know of it."""
_NO_COPY = """You work in `{folder}` now, not in a copy of your own: what you change there is \
changed for everybody who works there. The branch `{branch}` is no longer yours."""
_TO_USER = """hand it in with `ask`: show `git diff {base}`, and let `then` be \
`git -C "{source}" merge {branch}`"""
_TO_CREATURE = (
    """write `{to}` that it is on the branch `{branch}`, which it can merge"""
)
_CARRIED = """ {number} files that `{of}` had not committed are in your copy as they were, \
not committed either; if the merge says that local changes would be overwritten, they have \
to be committed over there first."""
_LEFT = " {number} new files were too large to be copied."

GIVE_BACK = """The user takes you back into `{of}`: this is your last turn, and afterwards \
you are gone. Write for `{of}`, which knows this conversation only up to where you began, \
what it should know from you: what you found out, what you did and where it is, what is \
still open. Your answer is given to it as it is, so write nothing else and call no tools."""
_FOLDER_STAYS = (
    "Its work is on the branch `{branch}`, in `{folder}`; merge it when it is wanted."
)


def beginning(
    name: str, of: str, own: OwnFolder | None, to: str = "", word: str = ""
) -> str:
    """The slip that tells a bud who it is.

    ``to`` is the creature that wanted it; the user did when it is empty. ``word`` is
    what the original was asked at the same time.
    """
    text = _BEGIN.format(name=name, of=of)
    other = _other_asked(of, word)
    if own is None:
        return f"{text}\n{_SAME.format(of=of)}{other}"
    carried = _CARRIED.format(number=own.carried, of=of) if own.carried else ""
    if own.left:
        carried += _LEFT.format(number=own.left)
    facts = {
        "folder": own.folder,
        "branch": own.branch,
        "source": own.source,
        "root": own.root,
        "base": own.commit[:12],
        "of": of,
        "to": to,
    }
    hand_in = (_TO_CREATURE if to else _TO_USER).format(**facts)
    told = _OWN.format(**facts, carried=carried, hand_in=hand_in)
    return f"{text}\n{told}{other}"


def became_two(name: str, of: str, own: OwnFolder | None, task: str = "") -> str:
    """The slip that tells ``of`` that ``name`` came out of it, and what that was asked."""
    where = _BESIDE if own is None else _APART.format(branch=own.branch)
    return _ORIGINAL.format(name=name, of=of, where=where) + _other_asked(name, task)


def copy_gone(old: OwnFolder, new: OwnFolder | None, folder: str) -> str:
    """The slip that tells a bud what became of its copy while the session was closed."""
    gone = _GONE.format(root=old.root)
    if new is None:
        return f"{gone} {_NO_COPY.format(folder=folder, branch=old.branch)}"
    facts = {**new.record(), "folder": folder, "base": new.commit[:12]}
    return f"{gone} {_NEW_COPY.format(**facts)}"


def _other_asked(other: str, asked: str) -> str:
    if not (asked := asked.strip()):
        return ""
    quoted = "\n".join(f"  > {line}" for line in asked.splitlines())
    return _OTHER_ASKED.format(other=other, asked=quoted)


def decided(name: str, title: str, own: OwnFolder | None, *, taken: bool) -> str:
    """The slip that tells the original what the user said to the work of its bud."""
    if not taken:
        where = "" if own is None else _NOT_THERE
        return _TURNED_DOWN.format(name=name, title=title, where=where)
    where = "" if own is None else _TAKEN_WHERE.format(**own.record())
    return _TAKEN.format(name=name, title=title, where=where)


def give_back(of: str) -> str:
    """What asks a bud for all that its original should know."""
    return GIVE_BACK.format(of=of)


def given_back(text: str, own: OwnFolder | None) -> str:
    """What the original gets from its bud, which is gone then."""
    if own is None:
        return text
    stays = _FOLDER_STAYS.format(branch=own.branch, folder=own.root)
    return f"{text}\n\n[{stays}]"


__all__ = [
    "SOURCE",
    "beginning",
    "copy_gone",
    "became_two",
    "decided",
    "give_back",
    "given_back",
]
