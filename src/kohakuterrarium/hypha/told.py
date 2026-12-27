"""What the model is told about the place it works at."""

from typing import Any

from kohakuterrarium.hypha.place import SSH
from kohakuterrarium.hypha.saved import not_open


def place_section(hands: Any) -> str:
    """One paragraph: on which computer the tools work, and what follows from that."""
    if hands.closed:
        return (
            f"Your files are on another computer, {hands.place.label}, and you have no "
            f"tools that work there now. {not_open(hands.place)}. Say so when it matters."
        )
    about = hands.about
    who = f", as the user `{about['user']}`" if about.get("user") else ""
    system = ""
    if about.get("system"):
        system = f": {about['system']}, {about.get('machine', '')}".rstrip(", ")
    kind = "a container" if hands.place.kind == "container" else "another computer"
    text = (
        f"Your tools work on {kind}, {hands.place.label}{system}{who}. Files, commands "
        "and addresses such as localhost are those of that computer. The user does not "
        "sit there: hand over a file with a tool that shows it."
    )
    if hands.place.kind == SSH:
        text += (
            " A page you serve on localhost there opens in the browser of whoever logs "
            "in with `ssh -L 8000:localhost:8000 LOGIN`."
        )
    if about.get("user") and not about.get("is_root"):
        text += (
            " `sudo` works where it asks for no password; for anything else, give the "
            "user the command to type."
        )
    if hands.about and hands.lead.link is None or not hands.about:
        text += (
            f" There is no line to {hands.place.label} at the moment. A call tries it "
            "again; if that fails, say so."
        )
    return text


__all__ = ["place_section"]
