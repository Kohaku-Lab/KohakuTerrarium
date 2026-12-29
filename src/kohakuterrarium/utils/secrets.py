"""Recognize keys and passwords in text that is about to be stored or shown."""

import re

MASKED = "masked"
MAYBE = "maybe"

_KEEP = 4
_CERTAIN = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)"
    r"|\bsk-[A-Za-z0-9_-]{20,}"
    r"|\bxai-[A-Za-z0-9]{40,}"
    r"|\bgh[pousr]_[A-Za-z0-9]{30,}"
    r"|\bgithub_pat_[A-Za-z0-9_]{40,}"
    r"|\bglpat-[A-Za-z0-9_-]{20,}"
    r"|\bhf_[A-Za-z0-9]{30,}"
    r"|\bAKIA[0-9A-Z]{16}\b"
    r"|\bAIza[0-9A-Za-z_-]{35}"
    r"|\bxox[abprs]-[A-Za-z0-9-]{20,}",
    re.DOTALL,
)
_POSSIBLE = re.compile(
    r"\b(?:password|passwd|secret|token|api[ _-]?key|access[ _-]?key)\b"
    r"[\"']?\s*(?:=|:|\bis\b)\s*[\"']?[^\s\"']{6,}"
    r"|(?:密碼|密码|金鑰|密钥|口令)\s*(?:是|為|为|=|:|：)\s*\S{4,}",
    re.IGNORECASE,
)

# What an address can stand in; it is looked at up to its last ``@``, so that the time
# grows with the length of a text and no faster.
_WORD = re.compile(r"[^\s\"<>]+")
_LOGIN = re.compile(
    r"(?<=[A-Za-z0-9+.-])://"
    r"(?P<login>[^\s/?#\"<>\\]*"
    # A password may hold characters that belong in no address; digits are a port.
    r"|[^\s/?#\"<>\\@:\[]+:(?!\d+(?:[^\w]|\Z))[^\s\"<>]*)@"
)
_TOKEN_IN_QUERY = re.compile(r"([?&][\w-]*token=)[^\s&#\"'<>]+", re.IGNORECASE)


def _without_login(match: re.Match[str]) -> str:
    scheme = match.string[max(0, match.start() - 3) : match.start()]
    # The user name of ssh says whom to ask and opens nothing by itself.
    if scheme.lower() == "ssh" and ":" not in match["login"]:
        return match.group()
    return "://"


def _hide_in_word(match: re.Match[str]) -> str:
    word = match.group()
    end = word.rfind("@") + 1
    if not end or "://" not in word:
        return word
    return _LOGIN.sub(_without_login, word[:end]) + word[end:]


def hide_logins(text: str) -> str:
    """``text`` whose addresses carry no user name, password or token any more."""
    if "://" in text and "@" in text:
        text = _WORD.sub(_hide_in_word, text)
    return _TOKEN_IN_QUERY.sub(r"\1****", text)


def _mask(match: re.Match[str]) -> str:
    text = match.group()
    if text.startswith("-----BEGIN"):
        return f"{text.splitlines()[0]} [masked]"
    return f"{text[:_KEEP]}...[masked]"


def mask_keys(text: str) -> str:
    """``text`` with everything masked that has the shape of a known kind of key."""
    return _CERTAIN.sub(_mask, text)


def mask_secrets(text: str) -> tuple[str, str]:
    """Return ``text`` with every certain key masked, and what was found.

    The second value is ``"masked"`` when a key was replaced, ``"maybe"`` when
    something only looks like a password and stays as it is, else ``""``.
    """
    masked = mask_keys(text)
    if masked != text:
        return masked, MASKED
    return text, find_secret(text)


def find_secret(text: str) -> str:
    """``"maybe"`` when ``text`` seems to hold a key or password, else ``""``."""
    return MAYBE if _CERTAIN.search(text) or _POSSIBLE.search(text) else ""


__all__ = ["MASKED", "MAYBE", "find_secret", "hide_logins", "mask_keys", "mask_secrets"]
