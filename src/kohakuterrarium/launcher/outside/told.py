"""What stood in the way to an address: nobody there, a proxy, a certificate, a filter."""

import re
from collections.abc import Iterator
from dataclasses import dataclass
from urllib.parse import urlsplit

from kohakuterrarium.launcher.outside.trust import unusable_file

UNREACHED = "unreached"
UNTRUSTED = "untrusted"
PROXY = "proxy"
PROXY_SIGN_IN = "proxy_sign_in"
NOT_ALLOWED = "not_allowed"

TITLES = {
    UNREACHED: "{service} cannot be reached",
    UNTRUSTED: "This computer does not trust the certificate of {service}",
    PROXY: "The proxy {service} does not let KT through",
    PROXY_SIGN_IN: "The proxy {service} wants a name and a password",
    NOT_ALLOWED: "This network does not let KT to {service}",
}

_SIGN_IN = (
    "proxy authentication",
    # Of a SOCKS proxy.
    *("no acceptable methods", "no authentication method was acceptable"),
    *("authentication methods were rejected", "socks5 authentication failed"),
    "username and password authentication failure",
    *("invalid username/password", "rejected by the socks5 server"),
)
_CERTIFICATE = (
    "certificate verify failed",
    "certificate_verify_failed",
    "certificate problem",
    # Of git on Windows, by either of its libraries.
    *("openssl verify result", "sec_e_untrusted_root", "cert_e_untrustedroot"),
    "certificate verification failed",
    # Of git on Linux, whose library is GnuTLS.
    *("certificate signer not trusted", "server verification failed"),
    "self-signed certificate",
    "self signed certificate",
    "unable to get local issuer",
    "invalid peer certificate",
    "unknownissuer",
    "sslcertverificationerror",
)
# Somebody was reached, and the connection ended later.
_LATER = ("readtimeout", "readerror", "writeerror", "remoteprotocolerror")
_REASON_LIMIT = 300
_OBJECT = re.compile(r"<[\w.]+ object at 0x\w+>:? *")


def says_status(said: str, code: int) -> bool:
    """Whether ``said`` names the HTTP status ``code``; a port, a path, a commit or a
    time may have the same digits."""
    before, behind = r"(?<![\w.:/\\-])(?<!line )", r"(?![\w/\\-]|\.\d| ?m?s\b| bytes)"
    return re.search(f"{before}{code}{behind}", said) is not None


def shown(proxy: str) -> str:
    """Host and port of ``proxy``, without the sign-in."""
    return proxy.rpartition("://")[2].rpartition("@")[2].strip("/")


@dataclass(frozen=True)
class Way:
    """Why ``host`` was not reached; ``proxy`` is the one on the way, without sign-in."""

    kind: str
    host: str
    proxy: str = ""
    said: str = ""

    @property
    def service(self) -> str:
        """Whose fault it is."""
        return self.proxy if self.kind in (PROXY, PROXY_SIGN_IN) else self.host

    @property
    def stays(self) -> bool:
        """Whether trying again meets the same."""
        if self.kind == PROXY:
            return says_status(self.said, 403)
        return self.kind in (UNTRUSTED, PROXY_SIGN_IN, NOT_ALLOWED)

    def plain(self) -> str:
        """One line, in the form of ``Refusal.plain`` in ``utils/refusal.py``."""
        title = TITLES[self.kind].format(service=self.service)
        return f"{title}. The reason: {self.said}" if self.said else f"{title}."


def causes(error: BaseException | None) -> Iterator[BaseException]:
    """``error`` and everything behind it, also what ``urllib`` calls its reason."""
    seen: list[BaseException] = []
    waiting = [error]
    while waiting:
        one = waiting.pop(0)
        if not isinstance(one, BaseException) or one in seen:
            continue
        seen.append(one)
        yield one
        waiting += [getattr(one, "reason", None), one.__cause__ or one.__context__]
        waiting += one.args


def way_of(error: BaseException | None) -> Way | None:
    """What a client of KT already found out about ``error``."""
    marks = (getattr(one, "way", None) for one in causes(error))
    return next((mark for mark in marks if isinstance(mark, Way)), None)


def why(error: BaseException | str, url: str, proxy: str = "") -> Way:
    """What the words of a failed connection to ``url`` mean.

    ``error`` may be what a program wrote.
    """
    host, through = urlsplit(url).hostname or url, shown(proxy)
    if isinstance(error, BaseException):
        if known := way_of(error):
            return known
        chain = list(causes(error))
        # The last one of the system says it best.
        inner = [one for one in chain if isinstance(one, OSError)]
        told = (str(one).strip() for one in (*reversed(inner), *chain))
        reason = next(filter(None, told), "")
        if "Timeout" in type(error).__name__:
            reason = "no answer in time"
        reason = reason or type(error).__name__
        words = " ".join(f"{type(one).__name__} {one}" for one in chain)
    else:
        words = error
        reason = next(iter(error.strip().splitlines()[-1:]), "").strip()
    words, reason = words.lower(), _OBJECT.sub("", reason)
    if len(reason) > _REASON_LIMIT:
        reason = f"…{reason[-_REASON_LIMIT:]}"
    signs_in = says_status(words, 407) or any(mark in words for mark in _SIGN_IN)
    if through and signs_in:
        return Way(PROXY_SIGN_IN, host, through)
    if any(mark in words for mark in _CERTIFICATE):
        return Way(UNTRUSTED, host, through, unusable_file() or reason)
    if through and not any(kind in words for kind in _LATER):
        return Way(PROXY, host, through, f"{host}: {reason}")
    return Way(UNREACHED, host, "", reason)


__all__ = [
    "NOT_ALLOWED",
    "PROXY",
    "PROXY_SIGN_IN",
    "TITLES",
    "UNREACHED",
    "UNTRUSTED",
    "Way",
    "causes",
    "says_status",
    "way_of",
    "why",
]
