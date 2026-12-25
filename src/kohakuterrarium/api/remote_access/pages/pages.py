"""The websites whose pages may use this KT, and the last one that was refused."""

import time
from collections.abc import Callable
from typing import Any

from starlette.datastructures import Headers
from starlette.types import Scope

from kohakuterrarium.api.auth.gates.public_requests import PublicRequests
from kohakuterrarium.api.auth.gates.socket_ticket import ticket_of
from kohakuterrarium.api.remote_access.entrance.connections import Connections
from kohakuterrarium.api.remote_access.pages.desk import PageDesk
from kohakuterrarium.api.remote_access.pages.link import (
    address_for,
    connect_link,
    web_origin,
)
from kohakuterrarium.api.remote_access.pairing.desk import shown
from kohakuterrarium.api.remote_access.pairing.devices import Device, DeviceStore
from kohakuterrarium.api.remote_access.pairing.qr import qr_path
from kohakuterrarium.api.remote_access.ways.base import WayError

PAGE_KEY_HEADER = "x-kt-page-key"
# Sets the place of a page apart from the places of devices, which are addresses too.
_PLACE = "page:"
_MAX_NAME = 253
# Pages that show the refusals are told about the same website, and about any, this often.
_SAME_SECONDS = 60
_ANY_SECONDS = 1


def website_of(device: Device) -> str | None:
    """The website of a paired page; None for a device."""
    return device.place[len(_PLACE) :] if device.place.startswith(_PLACE) else None


class ForeignPages:
    """Pages of other websites: who is allowed, who waits, who was refused.

    A page is allowed for one website and one browser: the browser holds the key.
    """

    def __init__(
        self,
        devices: DeviceStore,
        public: PublicRequests,
        changed: Callable[[], None],
    ) -> None:
        self.desk = PageDesk(changed)
        self.devices = devices
        self.connections = Connections(changed, devices.ids)
        # The desktop app answers its own window only, so no pairing helps there.
        self.reachable = True
        self._public = public
        self._changed = changed
        self._refused: dict[str, Any] | None = None
        self._told_at = 0.0
        self._link: dict[str, Any] = {}

    @property
    def checked(self) -> bool:
        """Whether foreign pages need a pairing: only while this KT has no login."""
        return self._public.refuses()

    def new_code(self, website: str, here: str, bound_host: str) -> None:
        """Show a code for one more page; with its address also a link and QR code."""
        if not self.reachable:
            raise WayError("desktop_only")
        if not self.checked:
            raise WayError("not_needed")
        page = web_origin(website) if website.strip() else ""
        own = web_origin(here) if here else None
        if page is None:
            raise WayError("page_invalid")
        code = self.desk.new_code()
        self._link = {}
        if page and own:
            address, only_here = address_for(page, own, bound_host)
            link = connect_link(page, address, code)
            self._link = {"link": link, "qr": qr_path(link), "only_here": only_here}

    def allow(self, name: str, website: str) -> str:
        """Allow a page; returns the key its browser keeps. Blocks."""
        return self.devices.add(name, _PLACE + website)[1]

    def find(self, scope: Scope, website: str) -> Device | None:
        """The paired page that sent a request: by its key, or by a socket's ticket."""
        ticket = ticket_of(scope)
        if scope["type"] == "websocket" and ticket is not None and ticket.page:
            known = (d for d in self.devices.all() if d.id == ticket.page.id)
            return next((d for d in known if website_of(d) == website), None)
        key = Headers(scope=scope).get(PAGE_KEY_HEADER, "")
        return self.devices.find(key, _PLACE + website) if key else None

    def note_refused(self, website: str) -> None:
        """Count a refused request of the website that was refused last."""
        name, now = website[:_MAX_NAME], time.time()
        wait = _SAME_SECONDS
        if self._refused is None or self._refused["name"] != name:
            self._refused = {"name": name, "count": 0}
            wait = _ANY_SECONDS
        self._refused = {**self._refused, "count": self._refused["count"] + 1}
        self._refused["at"] = now
        if now - self._told_at >= wait:
            self._told_at = now
            self._changed()

    def status(self) -> dict[str, Any]:
        """What the page at the computer shows."""
        offered = self.checked and self.reachable
        code = self.desk.code if offered else None
        nothing = {"link": None, "qr": None, "only_here": False}
        return {
            "offered": offered,
            "refused": self._refused if offered else None,
            "code": (
                {
                    "text": shown(code),
                    "seconds_left": self.desk.seconds_left(),
                    **nothing,
                    **self._link,
                }
                if code
                else None
            ),
        }


__all__ = ["PAGE_KEY_HEADER", "ForeignPages", "website_of"]
