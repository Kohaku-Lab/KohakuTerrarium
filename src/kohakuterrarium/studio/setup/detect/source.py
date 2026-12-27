"""One way to get a model, as detection reports it."""

from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urlsplit

from kohakuterrarium.llm.profiles import companies as providers
from kohakuterrarium.llm.profiles.backends import SUBSCRIPTION_PROVIDERS
from kohakuterrarium.studio.setup.connect.request import APIS
from kohakuterrarium.studio.setup.texts import language, message, text

PROGRAM_READY = ("detail", "unknown")
# This device cannot have the program; the KT of a computer has it.
ELSEWHERE = "elsewhere"
SUBSCRIPTIONS = ("codex", "program", "grok")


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
    # The program as KT itself installs it here, None where the user does that.
    kept: dict[str, Any] | None = None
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

    @property
    def part(self) -> str:
        """Under which heading it stands while it is not found: ``subscriptions`` or
        ``other``."""
        return "subscriptions" if self.kind in SUBSCRIPTIONS else "other"

    def view(self, lang: str) -> dict[str, Any]:
        """Everything a screen needs to offer this source, in ``lang``."""
        lang = language(lang)
        name = providers.info(self.provider).name_in(lang) if self.provider else ""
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
        there = self.detail == ELSEWHERE
        detail = f"source.{ELSEWHERE if there else f'{self.kind}.{self.detail}'}"
        if self.kept is not None:
            detail = f"source.kept.{self.detail}"
        if self.kind == "program" and self.installs and self.detail == "detail":
            detail = f"source.{'program' if self.kept is None else 'kept'}.unfinished"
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
            "detail": message(detail, lang, **values),
            "elsewhere": there,
            "command": "" if there else self.command,
        }
        if there:
            shown["how"] = text("source.how.elsewhere", lang, **values)
            shown["button"] = text("source.button.elsewhere", lang, **values)
        if self.kind == "program":
            note = "installs" if self.installs else "installed"
            shown["installs"] = self.installs
            shown["usable"] = self.detail in PROGRAM_READY
            shown["terms"] = text("source.program.terms", lang, **values)
            shown["note"] = text(f"source.program.{note}", lang, **values)
            shown["here"] = self.detail != "absent"
            shown["page"] = self.page
            shown["kept"] = self.kept
            if not there:
                button = "button" if self.installs else "button_ready"
                shown["button"] = text(f"source.program.{button}", lang, **values)
            if not (there or shown["usable"]):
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
                {
                    "id": known.id,
                    "name": known.name_in(lang),
                    "url": known.key_page,
                    "pages": [
                        {"url": url, "site": text(f"site.{at}", lang) if at else ""}
                        for url, at in known.key_pages
                    ],
                    "note": text("site.both", lang) if len(known.key_pages) > 1 else "",
                    "plan": known.id in SUBSCRIPTION_PROVIDERS,
                }
                for known in map(providers.info, providers.KEY_PROVIDERS)
            ]
        return shown


__all__ = ["ELSEWHERE", "PROGRAM_READY", "Source"]
