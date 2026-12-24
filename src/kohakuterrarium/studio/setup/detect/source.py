"""One way to get a model, as detection reports it."""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.llm.profiles import companies as providers
from kohakuterrarium.studio.setup.connect.request import APIS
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
    installs: bool = False
    # Where the program is installed from, and the command that signs in to it.
    page: str = ""
    command: str = ""
    values: dict[str, Any] = field(default_factory=dict)

    @property
    def id(self) -> str:
        """Unique among the sources of one view."""
        if self.kind == "server":
            return f"server:{self.port}"
        if self.provider in ("", self.kind):
            return self.kind
        return f"{self.kind}:{self.provider}"

    @property
    def port(self) -> int | None:
        """The port of a server that was found."""
        return urlsplit(self.base_url).port

    def view(self, lang: str) -> dict[str, Any]:
        """Everything a screen needs to offer this source, in ``lang``."""
        name = providers.info(self.provider).name if self.provider else ""
        title = f"source.{self.kind}.title"
        if self.kind == "server" and not self.provider:
            title = "source.server.unnamed"
            name = text(title, lang, port=self.port)
        values = {
            "provider": name,
            "name": name,
            "path": self.path,
            "variable": self.variable,
            "package": self.package,
            "count": len(self.models),
            "port": self.port,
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
            "title": message(title, lang, **values),
            "detail": message(f"source.{self.kind}.{self.detail}", lang, **values),
        }
        if self.kind == "program":
            button = "button" if self.installs else "button_ready"
            shown["button"] = text(f"source.program.{button}", lang, **values)
            shown["installs"] = self.installs
            shown["usable"] = self.detail in PROGRAM_READY
            shown["terms"] = text("source.program.terms", lang, **values)
            shown |= {
                "here": self.detail != "absent",
                "page": self.page,
                "command": self.command,
            }
            if not shown["usable"]:
                how = f"source.program.how.{self.detail}"
                shown["how"] = text(how, lang, **values, page=self.page)
        if self.kind == "address":
            shown["apis"] = {
                "title": text("api.title", lang),
                "options": [
                    {"id": api, "title": text(f"api.{api or 'auto'}", lang)}
                    for api in ("", *APIS)
                ],
            }
        if self.kind == "key":
            shown["pages"] = [
                {"id": known.id, "name": known.name, "url": known.key_page}
                for known in map(providers.info, providers.KEY_PROVIDERS)
            ]
        return shown


__all__ = ["PROGRAM_READY", "Source"]
