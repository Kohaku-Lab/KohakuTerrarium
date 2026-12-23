"""Options of ``kt drive``."""

from typing import Any


def add_drive_subparser(subparsers: Any) -> None:
    """Wire ``kt drive <subcommand>`` onto the top-level parser."""
    parser = subparsers.add_parser(
        "drive", help="Inspect + administer Drive records in a saved session"
    )
    parser.add_argument(
        "--session",
        required=True,
        help="Session name/prefix or .kohakutr path to operate on",
    )
    parser.add_argument("--json", action="store_true", help="Emit the service DTO JSON")
    sub = parser.add_subparsers(dest="drive_command")

    p_list = sub.add_parser("list", help="List Drive records in the session")
    p_list.add_argument("--status", default=None, help="Filter, e.g. active,blocked")
    p_list.add_argument("--kind", default=None, help="Filter by kind")
    p_list.add_argument("--mine", action="store_true", help="Only caller-owned drives")
    p_list.add_argument(
        "--graph", default=None, help="Restrict to one graph id (default: all graphs)"
    )

    p_show = sub.add_parser("show", help="Show one Drive record")
    p_show.add_argument("drive_id")

    p_create = sub.add_parser("create", help="Create a Drive record")
    p_create.add_argument("--kind", required=True)
    p_create.add_argument("--title", required=True)
    p_create.add_argument("--scope", default="graph", choices=["graph", "creature"])
    p_create.add_argument(
        "--creature", default=None, help="Creature id (required for --scope creature)"
    )
    p_create.add_argument(
        "--graph", default=None, help="Target graph id (required if session has many)"
    )
    p_create.add_argument("--priority", type=int, default=0)
    p_create.add_argument("--spec-json", default=None, dest="spec_json")

    p_assign = sub.add_parser("assign", help="Assign a Drive to a creature")
    p_assign.add_argument("drive_id")
    p_assign.add_argument("creature")
    p_assign.add_argument("--revision", type=int, default=None)

    p_trans = sub.add_parser("transition", help="Transition a Drive to a status")
    p_trans.add_argument("drive_id")
    p_trans.add_argument("status")
    p_trans.add_argument("--revision", type=int, default=None)
    p_trans.add_argument("--reason", default=None)

    p_del = sub.add_parser("deliveries", help="List a Drive's delivery history")
    p_del.add_argument("drive_id")

    p_replay = sub.add_parser("replay", help="Replay a dead-letter delivery")
    p_replay.add_argument("delivery_id")
