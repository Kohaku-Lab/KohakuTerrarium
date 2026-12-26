"""Creature CRUD primitives (scaffold / save / delete / write_prompt).

Operates on a workspace's creature directory. ``LocalWorkspace`` delegates
filesystem mutation here and handles higher-level loading and response shaping.
"""

import hashlib
import json
import shutil
from pathlib import Path

from kohakuterrarium.errors import ConflictError
from kohakuterrarium.studio.catalog.packages.scan import package_ref
from kohakuterrarium.studio.editors.starters import starter_form
from kohakuterrarium.studio.editors.templates import (
    render_creature_config,
    render_string,
    render_system_prompt,
)
from kohakuterrarium.studio.editors.utils_paths import ensure_in_root, sanitize_name
from kohakuterrarium.studio.editors.yaml.creature import (
    load_creature_file,
    merge_yaml_text,
    save_creature_merged,
)
from kohakuterrarium.utils.file.atomic import remove_file, replace_file
from kohakuterrarium.utils.file.path import real_path


def scaffold_creature(
    creatures_dir: Path,
    name: str,
    base: str | None,
    *,
    starter: str | None = None,
    description: str = "",
    purpose: str = "",
    model: str = "",
) -> Path:
    """Create a creature directory with seed configuration and system prompt.

    ``starter`` picks a creature starter (its config and prompt seed); with a
    ``base`` the creature extends it instead, so only ``purpose`` seeds a
    prompt that is appended to the base's. ``model`` sets ``controller.llm``.
    Existing creature directories raise ``FileExistsError``.
    """
    name = sanitize_name(name)
    creature_dir = creatures_dir / name
    if creature_dir.exists():
        raise FileExistsError(name)
    files = render_creature(
        name,
        base,
        starter=starter,
        description=description,
        purpose=purpose,
        model=model,
    )
    for rel, text in files.items():
        target = creature_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")
    return creature_dir


def render_creature(
    name: str,
    base: str | None,
    *,
    starter: str | None = None,
    description: str = "",
    purpose: str = "",
    model: str = "",
) -> dict[str, str]:
    """The files (relative path → text) a new creature gets; nothing is written."""
    name = sanitize_name(name)
    form = {} if base and not starter else starter_form("creatures", starter)
    if form.get("prompt"):
        prompt = render_string(form["prompt"], name=name, purpose=purpose.strip())
    else:
        prompt = render_system_prompt(name, purpose.strip())
    patch = dict(form.get("config") or {})
    config = render_creature_config(
        name=name,
        base=base,
        description=description,
        model=model,
        tools=patch.pop("tools", None),
        subagents=patch.pop("subagents", None),
    )
    if patch:
        config = merge_yaml_text(config, patch)
    return {"config.yaml": config, "prompts/system.md": prompt}


def fork_creature(
    creatures_dir: Path, name: str, source: Path, *, lay_in: Path | None = None
) -> Path:
    """Copy the creature folder ``source`` into the workspace as ``name``.

    A relative ``base_config`` would break once moved, so it is rewritten to
    the reference (``@pkg/...``) or absolute path of what it pointed at, seen from
    ``lay_in`` when ``source`` is itself a copy of the creature there.
    """
    name = sanitize_name(name)
    creature_dir = creatures_dir / name
    if creature_dir.exists():
        raise FileExistsError(name)
    if not source.is_dir():
        raise FileNotFoundError(str(source))
    creatures_dir.mkdir(parents=True, exist_ok=True)
    shutil.copytree(
        source,
        creature_dir,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".generations"),
    )
    cfg_path = creature_dir / (
        "config.yaml" if (creature_dir / "config.yaml").exists() else "config.yml"
    )
    if not cfg_path.exists():
        shutil.rmtree(creature_dir)
        raise FileNotFoundError(f"{source} has no config.yaml")
    patch: dict = {"name": name}
    base = load_creature_file(cfg_path).get("base_config")
    if isinstance(base, str) and base and not base.startswith("@"):
        target = ((lay_in or source) / base).resolve()
        if not Path(base).is_absolute() and target.exists():
            patch["base_config"] = package_ref(target) or str(target)
    save_creature_merged(cfg_path, patch)
    return creature_dir


def state_of(config: bytes, prompts: dict[str, str]) -> str:
    """What tells these files of a creature from those with any other content."""
    said = json.dumps(prompts, sort_keys=True).encode()
    return hashlib.sha256(b"%d:%b%b" % (len(config), config, said)).hexdigest()


def save_creature(creatures_dir: Path, name: str, body: dict, now: str = "") -> Path:
    """Merge a creature config and write any supplied prompt files; one that is None goes.

    ``removed`` in ``body`` lists the settings that go, each as the keys that lead to it.
    Nothing is written when a prompt path leaves the creature directory. The creature
    directory is returned after persistence. ``seen`` is the :func:`state_of` the files
    that ``body`` was made from; raises :class:`ConflictError` when ``now`` is another.
    Without ``now`` there are no files yet.
    """
    if now and body.get("seen") and body["seen"] != now:
        raise ConflictError(f"The files of {name} were changed meanwhile")
    name = sanitize_name(name)
    creature_dir = creatures_dir / name
    prompts = {
        ensure_in_root(creature_dir, rel): content
        for rel, content in (body.get("prompts") or {}).items()
    }
    creature_dir.mkdir(parents=True, exist_ok=True)
    save_creature_merged(
        creature_dir / "config.yaml",
        body.get("config") or {},
        body.get("removed") or (),
    )
    for target, content in prompts.items():
        if content is None:
            _remove(target, real_path(creature_dir))
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    return creature_dir


def _remove(file: Path, creature_dir: Path) -> None:
    """Delete a file, and the folders of the creature that are empty then."""
    remove_file(file)
    for folder in file.parents:
        if folder == creature_dir or not folder.is_dir() or any(folder.iterdir()):
            return
        folder.rmdir()


def rename_creature(
    creatures_dir: Path, name: str, new_name: str, description: str = ""
) -> Path:
    """Give a creature another name: its folder and the ``name`` of its config.

    ``description`` is written too when there is one. Raises ``FileExistsError`` when
    another creature has the name.
    """
    creature_dir = creatures_dir / sanitize_name(name)
    target = creatures_dir / sanitize_name(new_name)
    if target != creature_dir:
        if target.exists() and not target.samefile(creature_dir):
            raise FileExistsError(f"There is a creature {new_name} already")
        replace_file(creature_dir, target)
    patch = {"name": new_name}
    if description:
        patch["description"] = description
    save_creature_merged(target / "config.yaml", patch)
    return target


def delete_creature(creatures_dir: Path, name: str) -> None:
    """Recursively delete a creature, raising ``FileNotFoundError`` if absent."""
    name = sanitize_name(name)
    creature_dir = creatures_dir / name
    if not creature_dir.exists():
        raise FileNotFoundError(name)
    shutil.rmtree(creature_dir)


def write_prompt(creatures_dir: Path, creature: str, rel: str, body: str) -> None:
    """Write one prompt file while enforcing creature-directory containment."""
    creature = sanitize_name(creature)
    creature_dir = creatures_dir / creature
    creature_dir.mkdir(parents=True, exist_ok=True)
    target = ensure_in_root(creature_dir, rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(body, encoding="utf-8")
