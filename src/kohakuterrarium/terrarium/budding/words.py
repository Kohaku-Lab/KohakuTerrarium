"""What the model of a bud, and of its original, is told."""

from kohakuterrarium.terrarium.budding.folder import OwnFolder

SOURCE = "budding"

_BEGIN = """You are `{name}` now, a bud of `{of}`: the conversation up to here was `{of}`'s, \
and you go on from it on your own. `{of}` works on by itself and does not see what you do.
- What still ran, waited or was open above (jobs, sub-agents, timers, questions, Drives) \
stayed with `{of}`: nothing of it comes back to you, and none of it is yours to do unless \
you are asked."""
_SAME = "- `{of}` works in the same folder: you both change the same files."
_OWN = """- You work in a copy of your own, `{folder}`, on the branch `{branch}`. The paths \
above that begin with `{source}` are `{of}`'s: use the same file below `{root}`. Files that \
Git ignores, such as installed packages, are not in it.{carried}
- When your work is done, commit it and {hand_in}."""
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


def beginning(name: str, of: str, own: OwnFolder | None, to: str = "") -> str:
    """The slip that tells a bud who it is.

    ``to`` is the creature that wanted it; the user did when it is empty.
    """
    text = _BEGIN.format(name=name, of=of)
    if own is None:
        return f"{text}\n{_SAME.format(of=of)}"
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
    return f"{text}\n{told}"


def give_back(of: str) -> str:
    """What asks a bud for all that its original should know."""
    return GIVE_BACK.format(of=of)


def given_back(text: str, own: OwnFolder | None) -> str:
    """What the original gets from its bud, which is gone then."""
    if own is None:
        return text
    stays = _FOLDER_STAYS.format(branch=own.branch, folder=own.root)
    return f"{text}\n\n[{stays}]"


__all__ = ["SOURCE", "beginning", "give_back", "given_back"]
