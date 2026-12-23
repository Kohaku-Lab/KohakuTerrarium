"""Bound Codex request images without changing persistent conversation history."""

import json
import re
from pathlib import Path
from typing import Any

from kohakuterrarium.utils.config_dir import config_path
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

CODEX_HOST = "chatgpt.com"
CODEX_BASE_URL = f"https://{CODEX_HOST}/backend-api/codex"
CODEX_MAX_IMAGES = 50
_LIMIT_ERROR = re.compile(
    r"Exceeded maximum number of images\s*\((\d+)\)\s*allowed in the request",
    re.IGNORECASE,
)


def valid_image_count(value: Any) -> bool:
    return type(value) is int and 1 <= value <= 9_007_199_254_740_991


def image_count_path() -> Path:
    return config_path() / "image-context.json"


def global_image_count() -> int:
    try:
        count = json.loads(image_count_path().read_bytes())["count"]
        return count if valid_image_count(count) else CODEX_MAX_IMAGES
    except (OSError, ValueError, KeyError, TypeError):
        return CODEX_MAX_IMAGES


def save_image_count(count: int | None) -> None:
    """Store how many pictures a request may carry; None brings the default back."""
    if count is not None and not valid_image_count(count):
        raise ValueError(f"count must be a whole number from 1, not {count!r}")
    path = image_count_path()
    if count is None:
        path.unlink(missing_ok=True)
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"count": count}), encoding="utf-8")


def reported_image_limit(
    error: BaseException, current_limit: int | None = None
) -> int | None:
    """Extract a lower image limit from an explicit, unstarted server rejection."""
    if (
        getattr(error, "status_code", None) != 400
        or getattr(error, "mid_stream", False)
        or getattr(error, "transport", False)
    ):
        return None
    match = _LIMIT_ERROR.search(str(error))
    if match is None:
        return None
    try:
        limit = int(match[1])
    except ValueError:
        return None
    if limit <= 0 or (current_limit is not None and limit >= current_limit):
        return None
    return limit


def _is_image(part: Any) -> bool:
    if not isinstance(part, dict) or part.get("type") != "image_url":
        return False
    image = part.get("image_url")
    url = image.get("url") if isinstance(image, dict) else image
    return isinstance(url, str) and bool(url)


def limit_codex_images(
    messages: list[dict[str, Any]], max_images: int | None = CODEX_MAX_IMAGES
) -> list[dict[str, Any]]:
    """Keep the newest image references and mark omitted images as unseen."""
    if max_images is None:
        return messages
    counts = [
        (
            sum(_is_image(part) for part in message["content"])
            if message.get("role") in {"user", "tool"}
            and isinstance(message.get("content"), list)
            else 0
        )
        for message in messages
    ]
    total = sum(counts)
    remaining = total - max_images
    if remaining <= 0:
        return messages
    projected = []
    for message, count in zip(messages, counts):
        omitted = min(remaining, count)
        if not omitted:
            projected.append(message)
            continue
        remaining -= omitted
        to_drop = omitted
        parts = []
        for part in message["content"]:
            if to_drop and _is_image(part):
                if to_drop == omitted:
                    parts.append(
                        {
                            "type": "text",
                            "text": (
                                f"[{omitted} image(s) omitted from this request; "
                                f"only the newest {max_images} images are included. "
                                "The omitted images were not seen in this request. "
                                "Read them again in smaller batches if needed.]"
                            ),
                        }
                    )
                to_drop -= 1
            else:
                parts.append(part)
        projected.append({**message, "content": parts})
    logger.info(
        "Codex request image limit applied",
        image_parts=total,
        kept_images=max_images,
        omitted_images=total - max_images,
    )
    return projected
