"""Build a deterministic, byte-bounded index of model-invocable skills."""

import re

from kohakuterrarium.skills.registry import Skill, SkillRegistry

DEFAULT_SKILL_INDEX_BUDGET_BYTES = 4096

_INDEX_HEADER = (
    "## Skills\n\n"
    "Call `skill` directly (`name`, optional `arguments`) and follow the "
    "returned instructions. It loads the full body; do not call `info` first.\n\n"
)
_LEGACY_HEADER = (
    "## Skills\n\nProcedural skills loaded for this session. Invoke explicitly with "
    "the `skill` tool (`name`, optional `arguments`) or read full docs "
    "via the `info` tool.\n\n"
)
_INDEX_BLOCK = re.compile(
    rf"^(?:{re.escape(_INDEX_HEADER)}|{re.escape(_LEGACY_HEADER)})"
    + r"- `[^\n]+(?:\n- `[^\n]+)*"
    + r"(?:\n\n\*\(\d+ more skill\(s\) omitted to stay within the [^\n]+\)\*)?"
    + r"(?:\n\nRun `info` for the full body before executing a skill\.)?\n?",
    re.MULTILINE,
)


def _without_index(prompt: str, block: re.Match[str]) -> str:
    head, tail = prompt[: block.start()], prompt[block.end() :]
    if head.endswith("\n\n"):
        return head[:-2] + tail
    return head + tail.removeprefix("\n\n")


def sync_skill_index(saved: str, current: str, *, generated_base: bool = False) -> str:
    """Reconcile the generated index without replacing saved prompt instructions."""
    old = _INDEX_BLOCK.search(saved)
    new = _INDEX_BLOCK.search(current)
    if old:
        if new:
            return saved[: old.start()] + new.group() + saved[old.end() :]
        return _without_index(saved, old)
    if new:
        if not generated_base:
            # Older snapshots lack prompt ownership metadata.
            base = _without_index(current, new)
            if saved != base and not saved.startswith(base + "\n\n"):
                return saved
        return saved + ("\n\n" if saved else "") + new.group()
    return saved


def build_skill_index(
    registry: SkillRegistry | None,
    *,
    budget_bytes: int = DEFAULT_SKILL_INDEX_BUDGET_BYTES,
) -> str:
    """List enabled model-invocable skills within the configured byte budget."""
    if registry is None or len(registry) == 0:
        return ""
    eligible = [s for s in registry.list_enabled() if not s.invocation_blocked]
    if not eligible:
        return ""
    eligible.sort(key=lambda s: s.name)

    lines: list[str] = [_INDEX_HEADER]
    used = len(_INDEX_HEADER)
    omitted = 0
    for skill in eligible:
        line = _format_entry(skill)
        # A non-empty registry must expose at least one discoverable skill.
        if used + len(line) > budget_bytes and (len(lines) > 1):
            omitted += 1
            continue
        lines.append(line)
        used += len(line)
    if omitted:
        overflow = (
            f"\n*({omitted} more skill(s) omitted to stay within the "
            f"{budget_bytes}-byte skill-index budget; call them with "
            "the `skill` tool directly.)*\n"
        )
        lines.append(overflow)
    return "".join(lines).rstrip() + "\n"


def _format_entry(skill: Skill) -> str:
    lines = (skill.description or "").splitlines()
    desc = lines[0].strip() if lines else ""
    suffix = f" — {desc}" if desc else ""
    return f"- `{skill.name}`{suffix}\n"
