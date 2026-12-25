"""The link that brings another KT's page here, with the code in it."""

from urllib.parse import quote, urlsplit

from kohakuterrarium.utils.network.host_api import is_loopback
from kohakuterrarium.utils.network.lan_address import lan_address


def web_origin(text: str) -> str | None:
    """The origin of an address somebody typed; None when it is none."""
    text = text.strip()
    if "://" not in text:
        text = f"https://{text}"
    try:
        parts = urlsplit(text)
        name, port = parts.hostname, parts.port
    except ValueError:
        return None
    if parts.scheme not in ("http", "https") or not name or parts.username is not None:
        return None
    if any(sign.isspace() or sign in "\"'<>\\" for sign in name):
        return None
    host = f"[{name}]" if ":" in name else name
    standard = {"http": 80, "https": 443}[parts.scheme]
    return f"{parts.scheme}://{host}" + ("" if port in (None, standard) else f":{port}")


def address_for(page: str, here: str, bound_host: str) -> tuple[str, bool]:
    """Where ``page`` reaches this KT, and whether only a browser on this computer can.

    ``here`` is the address its own page is open at. An ``https`` page may ask this
    computer without encryption, but no other one.
    """
    parts = urlsplit(here)
    if not is_loopback(parts.hostname or ""):
        return here, False
    lan = None if is_loopback(bound_host) else lan_address()
    if lan is None or page.startswith("https:"):
        return here, True
    return f"{parts.scheme}://{lan}:{parts.port or 80}", False


def connect_link(page: str, address: str, code: str) -> str:
    """The address of ``page`` that adds the KT at ``address`` with ``code``."""
    parts = urlsplit(address)
    link = f"ktconnect://{parts.netloc}?scheme={parts.scheme}&code={code}"
    return f"{page}/#connect={quote(link, safe='')}"


__all__ = ["address_for", "connect_link", "web_origin"]
