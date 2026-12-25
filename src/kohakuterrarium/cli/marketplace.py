"""CLI ``kt marketplace`` subcommands — manage sources, search, info.

Sits between argparse (the parser is built in :mod:`cli.__init__`)
and :mod:`kohakuterrarium.packages.marketplace.marketplace` (the data layer).
Each function takes the parsed ``args`` Namespace and returns a CLI
exit code; all transport-specific formatting (column alignment,
JSON output, error rendering) lives here.

``kt install @<name>`` uses the marketplace via
:func:`packages.install.install_package_spec` — no separate verb
needed for that.
"""

import json
import sys
import time

from kohakuterrarium.cli.words import reason, say
from kohakuterrarium.cli.words.layout import facts, table
from kohakuterrarium.packages.marketplace import marketplace
from kohakuterrarium.packages.marketplace.types import (
    MarketplaceError,
    MarketplaceSource,
    MarketplaceUnavailableError,
)
from kohakuterrarium.utils.secrets import hide_logins


def _render_table(rows: list[dict[str, str]], cols: list[str]) -> None:
    """Plain-text aligned-column table.  ``cols`` is the column order."""
    lines = ([row.get(col, "") for col in cols] for row in rows)
    print("\n".join(table(map(say, cols), lines)))


def list_sources_cli(args) -> int:  # noqa: ARG001 — kept for dispatcher signature
    """``kt marketplace list`` — show configured sources, in lookup order."""
    sources = marketplace.list_sources()
    if not sources:
        print(say("There is no source."))
        return 0
    default = marketplace.DEFAULT_SOURCE_URL
    for i, src in enumerate(sources, 1):
        tag = f"  ({say('default')})" if src.url == default else ""
        print(f"{i}. [{src.alias}] {hide_logins(src.url)}{tag}")
    return 0


def add_source_cli(args) -> int:
    """``kt marketplace add <url> [--alias <name>]``."""
    try:
        added = marketplace.add_source(args.url, alias=args.alias)
    except ValueError as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 1
    sources = marketplace.list_sources()
    shown = f"[{added.alias}] {hide_logins(added.url)}"
    print(say("Added: {source}", source=shown))
    print(say("Sources now: {count}", count=len(sources)))
    return 0


def remove_source_cli(args) -> int:
    """``kt marketplace remove <url-or-alias>``."""
    if marketplace.remove_source(args.target):
        print(say("Removed: {source}", source=hide_logins(args.target)))
        return 0
    unknown = "There is no source {name}. All of them: {command}"
    named = {"name": hide_logins(args.target), "command": "kt marketplace list"}
    print(say(unknown, **named), file=sys.stderr)
    return 1


def reset_sources_cli(args) -> int:  # noqa: ARG001
    """``kt marketplace reset`` — restore the built-in default list."""
    marketplace.reset_sources()
    only = "Only the source that KT comes with is left: TerrariumMarket."
    print(say(only))
    return 0


def refresh_cli(args) -> int:  # noqa: ARG001
    """``kt marketplace refresh`` — bust cache + re-fetch."""
    try:
        entries = marketplace.fetch_marketplace_sync(force=True)
    except MarketplaceUnavailableError as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 1
    silent = marketplace.unanswered_sources()
    for source, why in silent:
        _tell_silent(source, why)
    if len(silent) < len(marketplace.list_sources()):
        print(say("Refreshed. Packages in all sources: {count}", count=len(entries)))
    else:
        print(
            say(
                "No source answered. Packages in stored lists: {count}",
                count=len(entries),
            )
        )
    return 0


def _tell_silent(source: MarketplaceSource, why: str) -> None:
    """Say that ``source`` did not answer and how old the list is that stands in."""
    at = marketplace.stored_at(source)
    if at is None:
        said = say(
            "{source} did not answer, and no list of it is stored.", source=source.alias
        )
    else:
        said = say(
            "{source} did not answer. Its stored list of {time} is used.",
            source=source.alias,
            time=time.strftime("%Y-%m-%d %H:%M", time.localtime(at)),
        )
    print(f"{said} ({why})", file=sys.stderr)


def search_cli(args) -> int:
    """``kt marketplace search [query] [--tag] [--author] [--json]``."""
    try:
        results = marketplace.search_sync(
            args.query or "", tag=args.tag, author=args.author
        )
    except MarketplaceUnavailableError as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 1

    if args.json:
        print(
            json.dumps(
                [_entry_to_dict(e) for e in results], indent=2, ensure_ascii=False
            )
        )
        return 0

    if not results:
        print(say("Nothing matches."))
        return 0

    rows = []
    for entry in results:
        latest = entry.versions[0].tag if entry.versions else "?"
        tags = ", ".join(entry.tags[:3])
        if len(entry.tags) > 3:
            tags += "…"
        rows.append(
            {
                "name": entry.name,
                "version": latest,
                "tags": tags,
                "author": entry.author,
                "description": _truncate(entry.description, 60),
            }
        )
    _render_table(rows, ["name", "version", "tags", "author", "description"])
    print()
    first = results[0].name
    print(say("Install one with: {command}", command=f"kt install @{first}"))
    return 0


def info_cli(args) -> int:
    """``kt marketplace info @<name>`` — detail view for one entry."""
    spec = args.spec if args.spec.startswith("@") else f"@{args.spec}"
    try:
        entry, version = marketplace.resolve_sync(spec)
    except MarketplaceError as exc:
        print(say("Error: {error}", error=reason(exc)), file=sys.stderr)
        return 1

    # Preserve an explicit source alias so the install hint cannot resolve to a
    # same-named package from the default source.
    src_alias, _, _ = marketplace.parse_spec(spec)
    install_spec = f"@{src_alias}/{entry.name}" if src_alias else f"@{entry.name}"

    print(f"{entry.name}")
    print("-" * (len(entry.name) + 2))
    constraint = version.framework or entry.framework
    dated = "{version}, of {date}"
    rows = (
        ("description", entry.description),
        ("author", entry.author),
        ("license", entry.license),
        ("made for KT", entry.framework),
        ("website", entry.homepage or hide_logins(entry.repo)),
        ("source", f"[{entry.source_alias}] {hide_logins(entry.source_url)}"),
        ("tags", ", ".join(entry.tags)),
        (
            "would be installed",
            say(dated, version=version.tag, date=version.released),
        ),
        ("note", marketplace.untried_note(entry.name, version.tag, constraint)),
        ("what is new", version.notes),
    )
    print("\n".join(facts((say(name), value) for name, value in rows)))
    print()
    print(f"  {say('versions')}:")
    for v in entry.versions:
        flag = f"  [{say('withdrawn')}]" if v.yanked else ""
        print(f"    {v.tag:<14}{v.released}{flag}")
    print()
    print(say("Install it: {command}", command=f"kt install {install_spec}"))
    return 0


def _truncate(s: str, n: int) -> str:
    """Truncate text to a display width with an ellipsis."""
    if len(s) <= n:
        return s
    return s[: n - 1].rstrip() + "…"


def _entry_to_dict(entry: marketplace.MarketplaceEntry) -> dict[str, object]:
    """Convert a marketplace entry to its JSON output shape."""
    return {
        "name": entry.name,
        "repo": hide_logins(entry.repo),
        "description": entry.description,
        "tags": list(entry.tags),
        "author": entry.author,
        "license": entry.license,
        "framework": entry.framework,
        "homepage": entry.homepage,
        "source_alias": entry.source_alias,
        "source_url": entry.source_url,
        "versions": [
            {
                "tag": v.tag,
                "released": v.released,
                "framework": v.framework,
                "notes": v.notes,
                "notes_url": v.notes_url,
                "yanked": v.yanked,
            }
            for v in entry.versions
        ],
    }


def marketplace_cli(args) -> int:
    """Dispatch ``kt marketplace <subcommand>`` based on ``args.marketplace_command``."""
    sub = getattr(args, "marketplace_command", None)
    match sub:
        case "list" | None:
            return list_sources_cli(args)
        case "add":
            return add_source_cli(args)
        case "remove":
            return remove_source_cli(args)
        case "reset":
            return reset_sources_cli(args)
        case "refresh":
            return refresh_cli(args)
        case "search":
            return search_cli(args)
        case "info":
            return info_cli(args)
        case _:
            print(say("There is no command '{name}' here.", name=sub), file=sys.stderr)
            return 2
