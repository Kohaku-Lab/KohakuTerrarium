"""The page the browser shows at the end of a sign-in."""

import base64
import hashlib
from html import escape
from pathlib import Path
from string import Template

from kohakuterrarium.llm.sign_in.failure import SignInFailed
from kohakuterrarium.llm.sign_in.words import language, text

_TEMPLATE = Template(
    (Path(__file__).parent / "page.html").read_text(encoding="utf-8").strip()
)
# The address carries the code of the sign-in: keep it out of the history.
_SCRIPT = 'history.replaceState(null,"",location.pathname)'
_SCRIPT_HASH = base64.b64encode(hashlib.sha256(_SCRIPT.encode()).digest()).decode()
_MARKS = {
    "done": "M5 13l4.5 4.5L19 7.5",
    "failed": "M6.5 6.5l11 11M17.5 6.5l-11 11",
    "stale": "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18M12 7.5V12l3 2",
}
_FONTS = {
    "zh-CN": '"PingFang SC","Noto Sans SC","Microsoft YaHei"',
    "ja": '"Hiragino Sans","Noto Sans JP","Yu Gothic UI","Meiryo"',
    "ko": '"Apple SD Gothic Neo","Noto Sans KR","Malgun Gothic"',
}
_OTHER_FONTS = '"PingFang TC","Noto Sans TC","Microsoft JhengHei"'

HEADERS = {
    "Content-Type": "text/html; charset=utf-8",
    "Cache-Control": "no-store",
    "Referrer-Policy": "no-referrer",
    "Content-Security-Policy": "default-src 'none'; style-src 'unsafe-inline'; "
    f"script-src 'sha256-{_SCRIPT_HASH}'; base-uri 'none'; frame-ancestors 'none'",
}


def done(service: str, accepted: str) -> str:
    """The page after a login was received and saved.

    ``accepted`` is the browser's ``Accept-Language``.
    """
    return _page("done", service, language(accepted))


def failed(service: str, accepted: str, error: Exception) -> str:
    """The page after ``error`` ended the sign-in."""
    lang = language(accepted)
    known = isinstance(error, SignInFailed)
    kind = error.kind if known else "other"
    cause = (
        f'<p class="cause">{escape(text(f"cause.{kind}", lang, service=service))}</p>'
    )
    if known and error.detail:
        cause += f"\n<code>{escape(error.detail)}</code>"
    return _page("failed", service, lang, cause)


def stale(service: str, accepted: str) -> str:
    """The page for an answer that belongs to another sign-in."""
    return _page("stale", service, language(accepted))


def _page(state: str, service: str, lang: str, cause: str = "") -> str:
    return _TEMPLATE.substitute(
        lang=lang,
        state=state,
        fonts=_FONTS.get(lang, _OTHER_FONTS),
        mark=_MARKS[state],
        title=escape(text(f"{state}.title", lang, service=service)),
        cause=cause,
        hint=escape(text(f"{state}.hint", lang, service=service)),
        close=escape(text("close", lang)),
        script=_SCRIPT,
    )


__all__ = ["HEADERS", "done", "failed", "stale"]
