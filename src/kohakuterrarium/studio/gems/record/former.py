"""What the file of a Gem from an earlier KT says, as this one understands it."""

from typing import Any

# The purpose that the setup used to fill in, in each language: no word of the user.
FILLED_IN = frozenset(
    {
        "Look after this KT. Find what could be better, and do it.",
        "顧好這個 KT，找出能變好的地方，然後去做。",
        "顧好這個 KT，找出可以更好的地方，動手做。",
        "照看好这个 KT，找出能变好的地方，然后去做。",
        "この KT を見守り、よくできるところを見つけて、実行してください。",
        "이 KT를 돌보고, 더 나아질 수 있는 점을 찾아 실행해 주세요.",
        "Kümmere dich um dieses KT. Finde, was besser sein könnte, und tu es.",
    }
)
# For who had chosen that its own ideas go straight into their files.
STRAIGHT = "What you think of yourself, you may do straight away."


def purpose_of(saved: dict[str, Any]) -> str:
    """The purpose in the words of the user, with what a setting of then said."""
    purpose, settings = str(saved.get("purpose") or ""), saved.get("settings")
    said = "" if purpose.strip() in FILLED_IN else purpose
    if isinstance(settings, dict) and settings.get("own_ideas") == "in_place":
        return f"{said}\n{STRAIGHT}".strip()
    return said


__all__ = ["purpose_of"]
