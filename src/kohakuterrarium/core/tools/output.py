"""Safe normalization of arbitrary tool output before storage or context.

Text is byte-budgeted, multimodal content has a safe plain-text rendering, and
inline binary data is materialized to session artifacts or explicitly elided.
"""

import base64
import hashlib
import re
import time
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any
from urllib.parse import quote

from kohakuterrarium.core.constants import TOOL_OUTPUT_PREVIEW_CHARS
from kohakuterrarium.core.given.shelf import called, inline_bytes, keep_file
from kohakuterrarium.core.incoming.pointing import is_pointing, pointing_text
from kohakuterrarium.core.tools.output_size import beginning, ending, output_size
from kohakuterrarium.core.tools.whole_output import keep_whole, shown_file
from kohakuterrarium.llm.message import (
    ContentPart,
    FilePart,
    ImagePart,
    TextPart,
    content_part_from_dict,
    normalize_content_parts,
    changed,
)
from kohakuterrarium.utils.file.atomic import remove_file
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.wording.carried import clean_text
from kohakuterrarium.modules.tool.base import DEFAULT_MAX_OUTPUT, BaseTool
from kohakuterrarium.modules.tool.media_policy import (
    METADATA_KEY as MEDIA_POLICY_KEY,
    MediaPolicy,
    resolve_media_policy,
)

logger = get_logger(__name__)

# Tools that write their whole output to a file, which is kept when it is cut.
RECORDED_TOOLS = ("bash", "python")

# In the metadata of a result that was cut where the tool ran: how, as ``_cut_facts``.
CUT_THERE = "cut_there"

_CUT_NOTE = re.compile(
    r"\n\.\.\. \[output truncated: (\d+) of \d+ bytes left out here\. "
    r"(?:All of it is in (.+?): search it with grep)?"
)

# The fields of a file part that hold its content.
_HELD = ("content", "data_base64", "encoding", "is_inline")

_DATA_URL_RE = re.compile(
    r"^data:(?P<mime>image/(?P<ext>[\w.+-]+));base64,(?P<b64>.*)$",
    re.DOTALL,
)


@dataclass(slots=True)
class OutputStats:
    """Summarize the safe text rendering of normalized output."""

    text: str = ""
    lines: int = 0
    bytes: int = 0
    preview: str = ""


@dataclass(slots=True)
class NormalizedToolOutput:
    """Bundle normalized output with its text statistics and metadata."""

    output: str | list[ContentPart]
    stats: OutputStats
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def text(self) -> str:
        return self.stats.text


def merge_tool_metadata(
    result_metadata: dict[str, Any], normalized_metadata: dict[str, Any]
) -> dict[str, Any]:
    """Merge normalized artifacts and media policy into the session-facing envelope.

    ``session_metadata`` is the bounded bag every surface receives with a tool
    result, so the presentation half of the media policy travels there.
    """
    metadata = dict(result_metadata)
    metadata.update(normalized_metadata)
    media = metadata.pop(MEDIA_POLICY_KEY, None)
    if isinstance(media, dict):
        session_metadata = dict(metadata.get("session_metadata") or {})
        session_metadata["media"] = dict(media)
        metadata["session_metadata"] = session_metadata
    artifacts = normalized_metadata.get("artifacts")
    if not isinstance(artifacts, list) or not artifacts:
        return metadata

    session_metadata = dict(metadata.get("session_metadata") or {})
    prior = session_metadata.get("artifacts")
    session_metadata["artifacts"] = (
        prior if isinstance(prior, list) else []
    ) + artifacts
    metadata["session_metadata"] = session_metadata
    return metadata


def discard_raw_output_file(metadata: dict[str, Any]) -> None:
    """Remove a complete raw-output file without changing the tool result."""
    raw_output_path = metadata.pop("raw_output_path", None)
    if not raw_output_path:
        return
    try:
        remove_file(Path(str(raw_output_path)))
    except OSError as e:
        logger.warning(
            "Failed to remove complete raw tool output file",
            file_path=str(raw_output_path),
            error=str(e),
        )


def cut_error(error: str, tool: Any) -> str:
    """The error of a call as text that UTF-8 can hold, cut like its output."""
    name = getattr(tool, "tool_name", "")
    return truncate_text_utf8(
        clean_text(str(error)), most_output(tool), tool_name=name
    )[0]


def _with_text_items(output: Any) -> Any:
    """A list a tool gave back, with everything that is no content part as text."""
    if not isinstance(output, list):
        return output
    return [part if _is_part(part) else TextPart(text=str(part)) for part in output]


def _is_part(value: Any) -> bool:
    if isinstance(value, dict):
        return content_part_from_dict(value) is not None
    return isinstance(value, (TextPart, ImagePart, FilePart))


def with_note(output: Any, note: str) -> Any:
    """Tool output of text or content parts with ``note`` in front of it."""
    if isinstance(output, str):
        return f"{note}\n\n{output}" if output else note
    if isinstance(output, list):
        return [TextPart(text=note), *output]
    return output


def noted(normalized: "NormalizedToolOutput", note: str) -> "NormalizedToolOutput":
    """A finished output with ``note`` in front of it."""
    output = with_note(normalized.output, note)
    return replace(normalized, output=output, stats=output_stats(output))


def normalize_tool_result(
    tool: Any,
    result: Any,
    *,
    job_id: str | None = None,
    artifact_store: Any = None,
    image_name: str = "",
) -> tuple["NormalizedToolOutput", dict[str, Any]]:
    """Normalize a finished ``ToolResult`` into output plus its metadata envelope.

    The tool's ``media_policy`` (overridable per result) and the private
    ``_image_artifact_subdir`` hint are consumed here; neither reaches the
    stored metadata. ``image_name`` names the files of its images.
    """
    result_metadata = dict(result.metadata) if isinstance(result.metadata, dict) else {}
    image_subdir = result_metadata.pop("_image_artifact_subdir", "tool_outputs")
    media_policy = resolve_media_policy(tool, result_metadata)
    result_metadata.pop(MEDIA_POLICY_KEY, None)
    # What another computer has cut already is whole here.
    cut_there = result_metadata.pop(CUT_THERE, None)
    normalized = normalize_tool_output(
        result.output,
        max_output=0 if cut_there else most_output(tool),
        job_id=job_id,
        tool_name=tool.tool_name,
        artifact_store=artifact_store,
        image_subdir=image_subdir,
        image_name=image_name,
        saved_to=result_metadata.get("raw_output_path"),
        media_policy=media_policy,
    )
    normalized.metadata.update(cut_there or {})
    metadata = merge_tool_metadata(result_metadata, normalized.metadata)
    if tool.tool_name in RECORDED_TOOLS and not normalized.metadata.get("truncated"):
        discard_raw_output_file(metadata)
    return normalized, metadata


def most_output(tool: Any) -> int:
    """How much output of ``tool`` its caller gets; 0 for all of it."""
    if isinstance(tool, BaseTool):
        return tool.output_limit
    return DEFAULT_MAX_OUTPUT.fitted()


def truncate_text_utf8(
    text: str,
    max_output: int,
    *,
    tool_name: str = "",
    saved_to: str | None = None,
) -> tuple[str, dict[str, Any]]:
    """``text`` cut to ``max_output``, and what is known about the cut.

    Of a command mostly the end is kept: that is where errors stand. The whole text is
    in the file ``saved_to``, or in a new one, which the note in the text names.
    """
    size = len(text.encode("utf-8", "replace"))
    if max_output <= 0 or output_size(text, max_output) <= max_output:
        return text, {"truncated": False, "original_text_bytes": size}
    saved_to = saved_to or keep_whole(text, tool_name)
    last = max_output * 3 // 4 if tool_name in RECORDED_TOOLS else 0
    first = beginning(text, max_output - last, max_output)
    rest = ending(text[len(first) :], last, max_output) if last else ""
    omitted = size - len((first + rest).encode("utf-8", "replace"))
    note = _truncation_note(omitted, size, first.count("\n") + 1, saved_to)
    return (
        first + note + (f"\n...\n{rest}" if rest else ""),
        _cut_facts(size, max_output, omitted, saved_to),
    )


def _cut_facts(
    size: int, max_output: int, omitted: int, saved_to: str
) -> dict[str, Any]:
    facts = {
        "truncated": True,
        "original_text_bytes": size,
        "max_output_bytes": int(max_output),
        "omitted_text_bytes": omitted,
    }
    return {**facts, "raw_output_path": saved_to} if saved_to else facts


def _truncation_note(omitted: int, size: int, line: int, saved_to: str) -> str:
    """How much is left out behind ``line``, and how to see it."""
    how = "Ask for less at once to see the rest."
    if saved_to:
        how = (
            f"All of it is in {shown_file(saved_to)}: search it with grep, or read it "
            f"from offset={line} on."
        )
    return f"\n... [output truncated: {omitted} of {size} bytes left out here. {how}]"


@dataclass(frozen=True, slots=True)
class CutNoted:
    """What the note in a cut output says: the bytes left out, and the file with all of it."""

    left_out: int
    path: str = ""


def cut_noted(text: str) -> CutNoted | None:
    """What :func:`_truncation_note` wrote into ``text``, or ``None`` for a whole output."""
    found = _CUT_NOTE.search(text)
    return CutNoted(int(found[1]), found[2] or "") if found else None


def output_stats(
    content: str | list[ContentPart],
    *,
    preview_chars: int = TOOL_OUTPUT_PREVIEW_CHARS,
) -> OutputStats:
    """Return safe text rendering, line count, byte count, and preview."""
    text = render_content_text(content)
    return OutputStats(
        text=text,
        lines=text.count("\n") + 1 if text else 0,
        bytes=len(text.encode("utf-8")) if text else 0,
        preview=text[:preview_chars] if text else "",
    )


def render_content_text(content: Any) -> str:
    """Render content as plain text without exposing inline binary data."""
    normalized = normalize_content_parts(content)
    if normalized is None:
        return ""
    if isinstance(normalized, str):
        return normalized

    lines: list[str] = []
    for part in normalized:
        if isinstance(part, TextPart):
            if part.text:
                lines.append(part.text)
        elif isinstance(part, ImagePart):
            lines.append(_render_image_placeholder(part))
        elif isinstance(part, FilePart):
            lines.append(_render_file_placeholder(part))
    return "\n".join(line for line in lines if line)


def normalize_tool_output(
    output: Any,
    *,
    max_output: int,
    job_id: str = "",
    tool_name: str = "",
    artifact_store: Any = None,
    image_subdir: str = "tool_outputs",
    image_name: str = "",
    preview_chars: int = TOOL_OUTPUT_PREVIEW_CHARS,
    saved_to: str | None = None,
    media_policy: MediaPolicy | None = None,
) -> NormalizedToolOutput:
    """Normalize and byte-limit a tool result before storage or injection.

    Under the default media policy inline images become session artifacts when
    possible and safe placeholders otherwise, preventing raw base64 from
    entering model context. ``inline_fallback=True`` retains inline images when
    persistence is unavailable. A policy with ``persist=False`` leaves inline media
    untouched and writes nothing. ``file://`` and served URLs always pass
    through unchanged.
    """
    policy = media_policy or MediaPolicy()
    metadata: dict[str, Any] = {}
    normalized = normalize_content_parts(_with_text_items(output))
    if normalized is None:
        normalized = ""

    if isinstance(normalized, str):
        truncated, trunc_meta = truncate_text_utf8(
            normalized, max_output, tool_name=tool_name, saved_to=saved_to
        )
        metadata.update(trunc_meta)
        stats = output_stats(truncated, preview_chars=preview_chars)
        return NormalizedToolOutput(output=truncated, stats=stats, metadata=metadata)

    parts: list[ContentPart] = []
    materialized = 0
    elided = 0
    has_media = False
    artifacts: list[dict[str, str]] = []
    for idx, part in enumerate(normalized):
        if isinstance(part, ImagePart) and not policy.persist:
            has_media = True
            parts.append(part)
        elif isinstance(part, ImagePart):
            has_media = True
            replacement = materialize_image_part(
                part,
                artifact_store,
                subdir=image_subdir,
                stem_hint=image_name
                or _artifact_stem(tool_name, job_id, idx, part.source_name),
                elide_without_store=not policy.inline_fallback,
            )
            if isinstance(replacement, ImagePart) and replacement.url != part.url:
                materialized += 1
                relative_path = getattr(replacement, "artifact_relpath", "")
                if relative_path:
                    artifacts.append(
                        {
                            "kind": "image",
                            "relative_path": relative_path,
                            "url": replacement.url,
                        }
                    )
            elif isinstance(replacement, TextPart):
                elided += 1
            parts.append(replacement)
        elif isinstance(part, FilePart):
            is_media = _is_media_file_part(part)
            has_media = has_media or is_media
            if is_media and policy.persist and part.data_base64 is not None:
                part = materialize_file_part(part, artifact_store)
            parts.append(part)
        else:
            parts.append(part)

    parts, trunc_meta = _truncate_text_parts(
        parts, max_output, tool_name=tool_name, saved_to=saved_to
    )
    metadata.update(trunc_meta)
    if materialized:
        metadata["data_urls_materialized"] = materialized
        metadata["artifacts"] = artifacts
    if elided:
        metadata["data_urls_elided"] = elided
    if has_media:
        metadata[MEDIA_POLICY_KEY] = policy.to_dict()
    stats = output_stats(parts, preview_chars=preview_chars)
    return NormalizedToolOutput(output=parts, stats=stats, metadata=metadata)


def materialize_image_part(
    part: ImagePart,
    artifact_store: Any,
    *,
    subdir: str,
    stem_hint: str | None = None,
    elide_without_store: bool = False,
) -> ImagePart | TextPart:
    """Persist an inline image or return a safe non-binary replacement.

    Ordinary URLs pass through unchanged. Without storage, callers may retain the
    original part or request a placeholder through ``elide_without_store``.
    """
    match = _DATA_URL_RE.match(part.url or "")
    if not match:
        return part

    ext = match.group("ext").split(";", 1)[0].lower()
    b64 = match.group("b64")
    if artifact_store is None:
        if elide_without_store:
            return TextPart(text=_data_url_placeholder(part, ext, len(b64)))
        return part

    try:
        raw = base64.b64decode(b64, validate=False)
    except Exception as e:
        logger.warning("Failed to decode image data URL", error=str(e))
        if elide_without_store:
            return TextPart(text=_data_url_placeholder(part, ext, len(b64)))
        return part

    safe_stem = safe_name(
        stem_hint or part.source_name or f"img_{int(time.time() * 1000)}"
    )
    safe_ext = re.sub(r"[^\w]", "", ext) or "png"
    digest = hashlib.sha256(raw).hexdigest()
    filename = f"{subdir}/{digest}/{safe_stem}.{safe_ext}"
    try:
        disk_path = artifact_store.write_artifact(filename, raw)
    except Exception as e:
        logger.warning(
            "Failed to persist image artifact",
            error=str(e),
        )
        if elide_without_store:
            return TextPart(text=_data_url_placeholder(part, ext, len(b64)))
        return part

    served = artifact_served_url(artifact_store, filename, disk_path)

    logger.info(
        "Image artifact persisted",
        artifact_path=str(disk_path),
        artifact_url=served,
    )
    return changed(part, url=served, artifact_relpath=filename)


def materialize_file_part(part: FilePart, artifact_store: Any) -> FilePart:
    """An inline file as a file of the session; the same part without a session."""
    try:
        raw = inline_bytes(part) if artifact_store is not None else None
        if raw is None:
            return part
        name, path = keep_file(raw, called(part), artifact_store)
    except (AttributeError, OSError, ValueError) as exc:
        logger.warning("Failed to persist a file", error=str(exc))
        return part
    said = part.to_dict()
    file = {key: said["file"][key] for key in said["file"] if key not in _HELD}
    file |= {"path": artifact_served_url(artifact_store, name, path), "size": len(raw)}
    return content_part_from_dict({**said, "file": file})


def artifact_served_url(
    artifact_store: Any, relative_path: str, disk_path: str | Path
) -> str:
    """Build a stable URL from the exact on-disk artifact namespace."""
    path = Path(disk_path)
    namespace = ""
    for parent in path.parents:
        if parent.name.endswith(".artifacts"):
            namespace = parent.name.removesuffix(".artifacts")
            break
    if not namespace:
        store_path = getattr(artifact_store, "path", None)
        if store_path:
            namespace = Path(store_path).stem
    if not namespace:
        namespace = str(getattr(artifact_store, "session_id", "") or "")
    if namespace:
        return (
            f"/api/sessions/{quote(namespace, safe='')}/artifacts/"
            f"{quote(relative_path, safe='/')}"
        )
    return path.as_uri() if path.is_absolute() else str(path)


def _truncate_text_parts(
    parts: list[ContentPart],
    max_output: int,
    *,
    tool_name: str = "",
    saved_to: str | None = None,
) -> tuple[list[ContentPart], dict[str, Any]]:
    """The parts with their text cut to ``max_output`` together; media stay."""
    text = "\n".join(part.text for part in parts if isinstance(part, TextPart))
    size = len(text.encode("utf-8", "replace"))
    if max_output <= 0 or output_size(text, max_output) <= max_output:
        return parts, {"truncated": False, "original_text_bytes": size}

    left = max_output
    kept: list[str] = []
    out: list[ContentPart] = []
    for part in parts:
        if not isinstance(part, TextPart):
            out.append(part)
            continue
        if left <= 0:
            continue
        piece = beginning(part.text, left, max_output)
        left -= output_size(piece, max_output)
        if piece != part.text:
            left = 0
        if piece:
            kept.append(piece)
            out.append(part if piece == part.text else TextPart(text=piece))

    saved_to = saved_to or keep_whole(text, tool_name)
    shown = "\n".join(kept)
    omitted = size - len(shown.encode("utf-8", "replace"))
    note = _truncation_note(omitted, size, shown.count("\n") + 1, saved_to)
    out.append(TextPart(text=note))
    return out, _cut_facts(size, max_output, omitted, saved_to)


def _render_image_placeholder(part: ImagePart) -> str:
    match = _DATA_URL_RE.match(part.url or "")
    if match:
        return _data_url_placeholder(part, match.group("ext"), len(match.group("b64")))
    desc = part.get_description()
    url = part.url or ""
    if url:
        if len(url) > 500:
            url = url[:500] + "..."
        return f"{desc} {url}"
    return desc


def _is_media_file_part(part: FilePart) -> bool:
    """Return whether a file part is playable media rather than a document."""
    mime = getattr(part, "mime", None) or ""
    return mime.startswith("video/") or mime.startswith("audio/")


def _render_file_placeholder(part: FilePart) -> str:
    if is_pointing(part):
        return pointing_text(part.content)
    label = part.name or part.path or "file"
    if part.content:
        return f"[file: {label}]\n{part.content}"
    if part.data_base64:
        return f"[file: {label}; base64 content elided ({len(part.data_base64)} chars)]"
    return f"[file: {label}]"


def _data_url_placeholder(part: ImagePart, ext: str, b64_len: int) -> str:
    desc = part.get_description()
    name = f" {part.source_name}" if part.source_name else ""
    return f"{desc}{name} data:image/{ext};base64 elided ({b64_len} chars)"


def _artifact_stem(
    tool_name: str, job_id: str, idx: int, source_name: str | None
) -> str:
    pieces = [p for p in (tool_name, job_id, str(idx), source_name or "image") if p]
    return "_".join(pieces) or f"tool_image_{int(time.time() * 1000)}"


def safe_name(value: str) -> str:
    """``value`` as the name of a file, without its suffix."""
    return re.sub(r"[^\w.-]", "_", value.strip()) or "artifact"
