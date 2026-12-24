"""The agents outside KT that have a place in the session, seated or away."""

from collections.abc import Iterable, Mapping
from typing import Any

GUESTS = "guests"


class GuestRecordsMixin:
    """Per guest id ``{"name", "privileged"}``, in the metadata, until it is gone for good."""

    def guests_noted(self) -> dict[str, dict[str, Any]]:
        return guests_in(self.meta)

    def note_guests(self, guests: Mapping[str, dict[str, Any]]) -> None:
        """Add ``guests`` to those that have a place."""
        known = self.guests_noted()
        self._keep_guests(known, {**known, **guests})

    def forget_guest(self, guest_id: str) -> None:
        """One was taken out or gave its place back."""
        known = self.guests_noted()
        self._keep_guests(known, {k: v for k, v in known.items() if k != guest_id})

    def _keep_guests(self, before: dict[str, Any], now: dict[str, Any]) -> None:
        if now != before:
            self.meta[GUESTS] = now
            self.tell_choice()


def guests_in(meta: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """The guests that the metadata of a session names."""
    kept = meta.get(GUESTS)
    return dict(kept) if isinstance(kept, dict) else {}


def places_of(guests: Iterable[Any]) -> dict[str, dict[str, Any]]:
    """The rows of seated guests, given as creatures."""
    return {
        one.creature_id: {"name": one.name, "privileged": one.is_privileged}
        for one in guests
    }


__all__ = ["GUESTS", "GuestRecordsMixin", "guests_in", "places_of"]
