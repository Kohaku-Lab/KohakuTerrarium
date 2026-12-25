"""What a model takes beside text, as one word to choose in a terminal."""

# ``auto``: KT finds out from the server of the model or the list of models.
TAKES_CHOICES: dict[str, list[str] | None] = {
    "auto": None,
    "text": [],
    "image": ["image"],
    "image+audio": ["image", "audio"],
    "image+video": ["image", "video"],
    "image+audio+video": ["image", "audio", "video"],
    "audio": ["audio"],
}


def takes_word(takes: list[str] | None) -> str:
    """The word for ``takes``; one that is not among the choices is made the same way."""
    if takes is None:
        return "auto"
    return "+".join(takes) or "text"


def takes_words(takes: list[str] | None) -> list[str]:
    """The words to choose from, that for ``takes`` among them."""
    return list(dict.fromkeys([*TAKES_CHOICES, takes_word(takes)]))


def takes_of(word: str) -> list[str] | None:
    """What ``word`` stands for."""
    return TAKES_CHOICES[word] if word in TAKES_CHOICES else word.split("+")


__all__ = ["TAKES_CHOICES", "takes_of", "takes_word", "takes_words"]
