"""Options of ``kt history`` with its short forms, and of ``kt usage``."""

import argparse
from typing import Any

from kohakuterrarium.session.search.block_types import BLOCK_TYPES

_PROVIDERS = ("auto", "model2vec", "sentence-transformer", "api")


def _search_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("session", help="Session name/prefix or path")
    parser.add_argument("query", help="Search query")
    parser.add_argument(
        "--mode",
        choices=["fts", "semantic", "hybrid", "auto"],
        default="auto",
        help="Search mode (default: auto)",
    )
    parser.add_argument("--agent", default=None, help="Filter by creature name")
    parser.add_argument(
        "--type",
        action="append",
        choices=BLOCK_TYPES,
        default=None,
        help="Only events of this type (repeatable)",
    )
    parser.add_argument("--tool", default=None, help="Only events of this tool")
    parser.add_argument("-k", type=int, default=10, help="Max results (default: 10)")
    parser.set_defaults(history_action="search")


def _index_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("session", help="Session name/prefix or path")
    parser.add_argument(
        "--provider",
        choices=_PROVIDERS,
        default="auto",
        help="Embedding provider (default: auto, that is model2vec on this computer)",
    )
    parser.add_argument(
        "--model", default=None, help="Model name (default: provider-dependent)"
    )
    parser.add_argument(
        "--dimensions", type=int, default=None, help="Embedding dimensions (Matryoshka)"
    )
    parser.set_defaults(history_action="index")


def _rebuild_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("session", help="Session path or name/prefix")
    parser.add_argument(
        "--vectors",
        choices=["auto", "drop", "rebuild"],
        default="auto",
        help="Vector treatment: prompt when needed, drop old vectors, or re-embed",
    )
    parser.add_argument(
        "--provider",
        choices=_PROVIDERS,
        default=None,
        help="Vector rebuild provider (default: saved provider)",
    )
    parser.add_argument("--model", default=None)
    parser.add_argument("--dimensions", type=int, default=None)
    parser.add_argument(
        "--dry-run", action="store_true", help="Inspect the plan without changes"
    )
    parser.set_defaults(history_action="rebuild")


def add_usage(subparsers: Any) -> None:
    """Add ``kt usage``."""
    usage = subparsers.add_parser(
        "usage", help="What your sessions used and cost in the last days"
    )
    usage.add_argument(
        "days",
        nargs="?",
        default="",
        help="How many days, today included (default: 7)",
    )


def add_history_subparsers(subparsers: Any) -> None:
    """Add ``kt history``, its short forms and its former name."""
    history = subparsers.add_parser(
        "history", help="Search a session's history and maintain its index"
    )
    actions = history.add_subparsers(dest="history_command", required=True)
    search_help = "Search a session's history"
    index_help = "Index a session with embeddings (offline)"
    _search_arguments(actions.add_parser("search", help=search_help))
    _index_arguments(actions.add_parser("index", help=index_help))
    rebuild = actions.add_parser(
        "rebuild", help="Build a session's search index again and compact the file"
    )
    _rebuild_arguments(rebuild)

    _search_arguments(subparsers.add_parser("search", help=search_help))
    _index_arguments(subparsers.add_parser("embedding", help=index_help))
    # Without a help text the former name is accepted but not listed.
    former = subparsers.add_parser("memory").add_subparsers(
        dest="history_command", required=True
    )
    _rebuild_arguments(former.add_parser("rebuild"))
