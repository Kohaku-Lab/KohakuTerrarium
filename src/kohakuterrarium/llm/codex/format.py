"""Codex Responses API message-shape helpers."""

import json as _json
from typing import Any

from kohakuterrarium.llm.base import added_schemas
from kohakuterrarium.llm.media.artifacts import (
    resolve_artifact_url as _resolve_artifact_url,
)
from kohakuterrarium.llm.media.artifacts import resolve_message_image_urls
from kohakuterrarium.llm.media.played import SOUND, kind_of, sound_url
from kohakuterrarium.llm.media.reference import last_answer
from kohakuterrarium.llm.responses.messages import MESSAGE_PHASES, part_messages
from kohakuterrarium.llm.responses.sealed import SEALED_REASONING, with_sealed
from kohakuterrarium.llm.responses.tools import added_tools_item
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def to_responses_input(
    messages: list[dict[str, Any]],
    *,
    model: str = "",
    replay_reasoning: bool | None = None,
    phases: bool = False,
    sealed: bool = False,
) -> list[dict[str, Any]]:
    """Convert messages with an optional plaintext-reasoning capability override.

    A system message becomes a developer item at its place. With ``phases`` an
    assistant message is sent as the messages it came in, each with its phase; with
    ``sealed`` the reasoning that the service handed over sealed goes along.
    """
    if replay_reasoning is None:
        replay_reasoning = model.lower().startswith(("deepseek-", "deepseek/"))
    elif not isinstance(replay_reasoning, bool):
        raise ValueError("responses_reasoning_replay must be a boolean or null")
    items: list[dict[str, Any]] = []
    answer = last_answer(messages)
    for at, msg in enumerate(messages):
        role = msg.get("role")
        if role in ("user", "tool"):
            # Resolve only input roles without changing the stored messages.
            msg = resolve_message_image_urls([msg], answered=at < answer)[0]
        content = msg.get("content", "")
        if role == "system":
            if item := _developer_item(content):
                items.append(item)
        elif role == "user":
            item = _user_item(content)
            if item:
                items.append(item)
            if tools := added_schemas(msg):
                items.append(added_tools_item(tools))
        elif role == "assistant":
            reasoning = msg.get("reasoning_content")
            plain = replay_reasoning and isinstance(reasoning, str) and reasoning
            if plain:
                items.append(
                    {
                        "type": "reasoning",
                        "summary": [],
                        "content": [{"type": "reasoning_text", "text": reasoning}],
                    }
                )
            marks = msg.get(MESSAGE_PHASES) if phases else None
            layout = msg.get(SEALED_REASONING) if sealed and not plain else None
            items.extend(
                with_sealed(
                    _said_items(content, marks),
                    _call_items(msg.get("tool_calls", [])),
                    layout,
                )
            )
        elif role == "tool":
            items.append(_tool_item(content, msg.get("tool_call_id", "")))
    return items


def extract_instructions(
    messages: list[dict[str, Any]],
) -> tuple[str, list[dict[str, Any]]]:
    """Split ``messages`` into Responses ``instructions`` and the other messages.

    Every non-blank ``system`` message is kept, in order, joined with a blank
    line, so a later system message does not replace the primary prompt.
    """
    parts: list[str] = []
    rest: list[dict[str, Any]] = []
    for msg in messages:
        if msg.get("role") != "system":
            rest.append(msg)
            continue
        text = _content_text(msg.get("content"))
        if text.strip():
            parts.append(text)
    return "\n\n".join(parts), rest


def fix_tool_call_pairing(api_input: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Place matching outputs after the function calls of each answer."""
    output_by_id: dict[str, dict[str, Any]] = {}
    for item in api_input:
        if item.get("type") == "function_call_output":
            output_by_id[item["call_id"]] = item

    result: list[dict[str, Any]] = []
    pending_outputs: list[dict[str, Any]] = []
    used_ids: set[str] = set()
    open_ids: set[str] = set()
    for item, answers in zip(api_input, _next_outputs(api_input)):
        # What an answer still says after a call stands before the outputs.
        if item.get("type") != "function_call" and answers not in open_ids:
            open_ids.clear()
            result.extend(pending_outputs)
            pending_outputs.clear()
        if item.get("type") == "function_call_output":
            continue
        result.append(item)
        if item.get("type") != "function_call":
            continue
        call_id = item["call_id"]
        if call_id in output_by_id:
            pending_outputs.append(output_by_id[call_id])
        else:
            pending_outputs.append(_missing_output_item(item))
            logger.warning("Added missing function_call_output", call_id=call_id)
        used_ids.add(call_id)
        open_ids.add(call_id)
    result.extend(pending_outputs)

    orphan_ids = set(output_by_id) - used_ids
    if orphan_ids:
        logger.warning(
            "Dropped orphan function_call_outputs", orphan_count=len(orphan_ids)
        )
    return result


def _next_outputs(api_input: list[dict[str, Any]]) -> list[str | None]:
    """For each item the call that the next output answers, if no input comes before."""
    following: list[str | None] = []
    call_id = None
    for item in reversed(api_input):
        if item.get("role") not in (None, "assistant"):
            call_id = None
        following.append(call_id)
        if item.get("type") == "function_call_output":
            call_id = item["call_id"]
    return following[::-1]


def maybe_capture_stream_rate_limit(
    event: Any, parse_rate_limit_event, usage_snapshot_cls, set_cached
) -> None:
    """Cache a rate-limit event when it appears on the SDK's generic surface."""
    try:
        payload: Any = (
            getattr(event, "data", None)
            or getattr(event, "event", None)
            or getattr(event, "raw", None)
        )
        if payload is None:
            return
        if hasattr(payload, "model_dump"):
            payload_dict: Any = payload.model_dump()
        elif isinstance(payload, dict):
            payload_dict = payload
        else:
            return
        if not isinstance(payload_dict, dict):
            return
        if payload_dict.get("type") != "codex.rate_limits":
            return
        snap = parse_rate_limit_event(_json.dumps(payload_dict))
        if snap is not None and snap.has_data():
            set_cached(usage_snapshot_cls(snapshots=[snap]))
    except Exception as exc:  # pragma: no cover - telemetry must not break streaming
        logger.warning(
            "Codex rate-limit event capture failed",
            error=str(exc),
            exc_info=True,
        )


def _developer_item(content: Any) -> dict[str, Any] | None:
    text = _content_text(content)
    if not text.strip():
        return None
    return {"role": "developer", "content": [{"type": "input_text", "text": text}]}


def _user_item(content: Any) -> dict[str, Any] | None:
    if isinstance(content, str):
        return {"role": "user", "content": [{"type": "input_text", "text": content}]}
    if not isinstance(content, list):
        return None
    input_content: list[dict[str, Any]] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        ptype = part.get("type")
        if ptype == "text":
            input_content.append({"type": "input_text", "text": part.get("text", "")})
        elif ptype == "image_url":
            url = _image_url_value(part.get("image_url"))
            if not url:
                continue
            input_content.append(
                {"type": "input_image", "image_url": _resolve_artifact_url(url)}
            )
        elif kind_of(part) == SOUND:
            input_content.append(_sound_item(part))
    return {"role": "user", "content": input_content} if input_content else None


def _sound_item(part: dict[str, Any]) -> dict[str, Any]:
    return {"type": "input_audio", "audio_url": sound_url(part)}


def _said_items(content: Any, marks: Any) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    text = _content_text(content, assistant=True)
    for phase, said in part_messages(text, marks) if text else []:
        item = {"role": "assistant", "content": [{"type": "output_text", "text": said}]}
        items.append({**item, "phase": phase} if phase else item)
    return items


def _call_items(tool_calls: list[dict[str, Any]]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for tc in tool_calls:
        func = tc.get("function", {})
        items.append(
            {
                "type": "function_call",
                "call_id": tc.get("id", ""),
                "name": func.get("name", ""),
                "arguments": func.get("arguments", "{}"),
            }
        )
    return items


def _tool_item(content: Any, call_id: str) -> dict[str, Any]:
    """Build a tool output, with parts only when a picture or a sound is in it."""
    parts = _tool_output_parts(content)
    if parts is not None:
        return {
            "type": "function_call_output",
            "call_id": call_id,
            "output": parts,
        }
    return {
        "type": "function_call_output",
        "call_id": call_id,
        "output": _content_text(content),
    }


def _tool_output_parts(content: Any) -> list[dict[str, Any]] | None:
    """Convert tool results with pictures or sounds to Responses input parts."""
    if not isinstance(content, list):
        return None
    if not any(
        isinstance(p, dict) and (p.get("type") == "image_url" or kind_of(p) == SOUND)
        for p in content
    ):
        return None
    parts: list[dict[str, Any]] = []
    for part in content:
        if not isinstance(part, dict):
            continue
        ptype = part.get("type")
        if ptype == "text":
            text = part.get("text", "")
            if text:
                parts.append({"type": "input_text", "text": text})
        elif ptype == "image_url":
            url = _image_url_value(part.get("image_url"))
            if not url:
                continue
            parts.append(
                {"type": "input_image", "image_url": _resolve_artifact_url(url)}
            )
        elif kind_of(part) == SOUND:
            parts.append(_sound_item(part))
    return parts or None


def _image_url_value(image_url: Any) -> str:
    """Extract a URL from either supported ``image_url`` representation."""
    if isinstance(image_url, str):
        return image_url
    if isinstance(image_url, dict):
        return image_url.get("url", "") or ""
    return ""


def _content_text(content: Any, *, assistant: bool = False) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    text_parts = []
    image_count = 0
    for part in content:
        if not isinstance(part, dict):
            continue
        if part.get("type") == "text":
            text_parts.append(part.get("text", ""))
        elif part.get("type") == "image_url":
            image_count += 1
    text = "\n".join(text_parts)
    if image_count and not text:
        label = "assistant" if assistant else "tool"
        text = f"[{label} multimodal content: {image_count} image(s)]"
    return text


def _missing_output_item(item: dict[str, Any]) -> dict[str, Any]:
    return {
        "type": "function_call_output",
        "call_id": item["call_id"],
        "output": f"[{item.get('name', '')}] Result unavailable (removed by context compaction).",
    }
