"""Changes the user makes by hand in one part of a creature.

Only files of the creature and of its workspace are written. What the config says of a
part is written with the config.
"""

import asyncio
from pathlib import Path
from typing import Any

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.skill_docs import parse_frontmatter
from kohakuterrarium.studio.editors.codegen.init import get_codegen
from kohakuterrarium.studio.editors.modules_crud import rendered_source
from kohakuterrarium.studio.editors.workspace.manifest import write_codegen_sidecars
from kohakuterrarium.studio.editors.yaml.creature import merge_yaml_text
from kohakuterrarium.studio.raising.facts.skills import skills_of
from kohakuterrarium.studio.raising.part.entry import Code, Part
from kohakuterrarium.studio.raising.part.reading import (
    part_of,
    prompt_file,
    read_part,
    skill_file,
)
from kohakuterrarium.studio.raising.sessions import Raising
from kohakuterrarium.utils.file.atomic import write_user_file

FENCE = "---"


async def write_part(
    raising: Raising, kind: str, name: str, change: dict[str, Any], creature: str = ""
) -> dict[str, Any]:
    """Write ``change`` and answer with the part as it is then.

    ``{source}`` is the whole code. ``{form}`` has fields of the form of its module that
    are written into the code. ``{prompt}`` is the prompt file of a sub-agent. A skill
    has ``{description}`` and ``{body}``.
    """
    works_in = await raising.works_in()

    def write() -> None:
        part = part_of(raising, kind, name, creature)
        try:
            if kind == "skill":
                _write_skill(part, change, works_in)
            elif "prompt" in change:
                _write_prompt(part, change["prompt"])
            else:
                _write_code(part, change)
        except ValueError as exc:
            raise InvalidRequestError(str(exc)) from exc

    await asyncio.to_thread(write)
    return await read_part(raising, kind, name, creature)


def _write_code(part: Part, change: dict[str, Any]) -> None:
    code = _changeable(part, part.code)
    if "source" in change:
        _write(code.path, change["source"])
        return
    form = change.get("form") or {}
    data = {"mode": "simple", "form": form}
    text = rendered_source(part.lists, part.name, data, code.text(), code.class_name)
    _write(code.path, text)
    write_codegen_sidecars(get_codegen(part.lists), form, code.path)


def _write_prompt(part: Part, text: str) -> None:
    options = getattr(part.entry, "options", {})
    file = prompt_file(part, _Prompt(options.get("prompt_file") or ""))
    _write(_changeable(part, file).path, text)


class _Prompt:
    """What :func:`prompt_file` asks of a sub-agent, as its entry says it."""

    system_prompt = ""

    def __init__(self, prompt_file: str) -> None:
        self.prompt_file = prompt_file


def _write_skill(part: Part, change: dict[str, Any], works_in: Path) -> None:
    listed = skills_of(part.config, part.folder, works_in)
    found = next((one for one in listed if one["name"] == part.name), None)
    file = _changeable(part, skill_file(part, found) if found else None)
    text = file.text()
    head, body = _split(text)
    if "description" in change and change["description"] != found["description"]:
        said = {"description": change["description"]}
        if "when_to_use" in parse_frontmatter(text)[0]:
            # The description that is shown has both in it.
            said["when_to_use"] = ""
        head = merge_yaml_text(head, said)
    if "body" in change and change["body"] != found["body"]:
        body = change["body"].strip() + "\n"
    top = f"{FENCE}\n{head.strip()}\n{FENCE}\n\n" if head.strip() else ""
    _write(file.path, top + body.lstrip("\n"))


def _split(text: str) -> tuple[str, str]:
    """The lines of the frontmatter without its fences, and what comes after it."""
    lines = text.lstrip("\ufeff").splitlines(keepends=True)
    if lines and lines[0].strip() == FENCE:
        for at, line in enumerate(lines[1:], 1):
            if line.strip() == FENCE:
                return "".join(lines[1:at]), "".join(lines[at + 1 :])
    return "", "".join(lines)


def _changeable(part: Part, file: Code | None) -> Code:
    if file is None:
        raise InvalidRequestError(
            f"The code of {part.name!r} is not in this workspace; a copy of it can be "
            "changed"
        )
    return file


def _write(path: Path, text: str) -> None:
    """Write the text with the line ends the file has."""
    crlf = path.is_file() and b"\r\n" in path.read_bytes()
    text = text.replace("\r\n", "\n")
    write_user_file(path, (text.replace("\n", "\r\n") if crlf else text).encode())


__all__ = ["write_part"]
