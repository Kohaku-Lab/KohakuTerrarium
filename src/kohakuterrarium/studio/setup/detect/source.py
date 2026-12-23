"""One way to get a model, as detection reports it."""

from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.studio.setup import providers
from kohakuterrarium.studio.setup.texts import message, text

PROGRAM_READY = ("detail", "unknown")


@dataclass(frozen=True)
class Source:
    """A login, a key, a server or a program that was found or can be used."""

    kind: str
    provider: str = ""
    path: str = ""
    variable: str = ""
    base_url: str = ""
    package: str = ""
    detail: str = "detail"
    models: tuple[str, ...] = ()
    needs_consent: bool = False
    values: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        """Unique among the sources of one view."""
        return ":".join(part for part in (self.kind, self.provider) if part)

    def view(self, lang: str) -> dict[str, Any]:
        """Everything a screen needs to offer this source, in ``lang``."""
        name = providers.info(self.provider).name if self.provider else ""
        values = {
            "provider": name,
            "name": name,
            "path": self.path,
            "variable": self.variable,
            "package": self.package,
            "count": len(self.models),
            **self.values,
        }
        shown = {
            "id": self.id,
            "kind": self.kind,
            "provider": self.provider,
            "provider_name": name,
            "path": self.path,
            "base_url": self.base_url,
            "package": self.package,
            "models": list(self.models),
            "needs_consent": self.needs_consent,
            "title": message(f"source.{self.kind}.title", lang, **values),
            "detail": message(f"source.{self.kind}.{self.detail}", lang, **values),
        }
        if self.kind == "program":
            button = "button" if self.needs_consent else "button_ready"
            shown["button"] = text(f"source.program.{button}", lang, **values)
            shown["usable"] = self.detail in PROGRAM_READY
            shown["terms"] = text("source.program.terms", lang, **values)
        elif self.needs_consent:
            shown["consent"] = {
                "question": text("consent.question", lang, path=self.path),
                "detail": text("consent.detail", lang, provider=name),
                "yes": text("consent.yes", lang),
                "no": text("consent.no", lang),
            }
        return shown


__all__ = ["PROGRAM_READY", "Source"]
