"""Job-id → tool-name/label derivation shared across the runtime.

Tool job ids encode the tool name plus a short suffix (``bash_ff642767``).
The provider-safe tool name (``bash``) and the UI display label
(``bash[ff6427]``) both derive from that id, so replay (which must emit
provider-valid tool message names) and UI rendering share one source of
truth. Kept free of any KohakuTerrarium imports so low-level modules
(e.g. session.history) can use it without import cycles.
"""

import re
from functools import lru_cache

# The arguments that say what a call works on, the first one present counts.
SUBJECT_ARGS = ("command", "path", "file_path")

_JOB_LABEL = re.compile(r"([^\[\]\r\n]+)\[[0-9a-fA-F]{6}\]")


@lru_cache(maxsize=1024)
def canonical_tool_name(name: str) -> str:
    """Restore names from the hex-suffixed display labels emitted by KT."""
    match = _JOB_LABEL.fullmatch(name)
    return match[1] if match else name


def make_job_label(job_id: str) -> tuple[str, str]:
    """Extract ``(tool_name, label)`` from a job id.

    ``label`` is the human-facing display form ``tool_name[short_id]``
    (e.g. ``bash[ff6427]``); ``tool_name`` is the provider-safe name
    (``bash``).
    """
    tool_name = job_id.rsplit("_", 1)[0] if "_" in job_id else job_id
    short_id = job_id.rsplit("_", 1)[-1][:6] if "_" in job_id else ""
    label = f"{tool_name}[{short_id}]" if short_id else tool_name
    return tool_name, label


def call_subject(args: dict) -> str:
    """What a call works on, in one short line: its command or its file."""
    subject = next((args[key] for key in SUBJECT_ARGS if args.get(key)), "")
    line = " ".join(str(subject).split())
    return line if len(line) <= 60 else line[:59] + "…"


def delivery_labels(metadata: dict) -> list[str]:
    """Display labels of every job a ``background_result`` activity delivered."""
    labels = [str(label) for label in metadata.get("labels") or () if label]
    if labels:
        return labels
    label = str(metadata.get("label") or metadata.get("job_id") or "")
    return [part for part in label.split(", ") if part]


def delivery_summary(labels: list[str]) -> str:
    """One job as its label, several as ``read ×5 · bash ×1``, most frequent first."""
    if len(labels) <= 1:
        return labels[0] if labels else ""
    counts: dict[str, int] = {}
    for label in labels:
        name = canonical_tool_name(label)
        counts[name] = counts.get(name, 0) + 1
    ranked = sorted(counts.items(), key=lambda item: -item[1])
    return " · ".join(f"{name} ×{count}" for name, count in ranked)
