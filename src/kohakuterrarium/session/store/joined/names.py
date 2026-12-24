"""Present a creature recorded under several names as the one it started as."""

from collections.abc import Callable, Iterable
from typing import Any

from kohakuterrarium.session.store.events.path_codec import NODE_FORMAT_VERSION
from kohakuterrarium.session.store.events.seq_index import event_seq
from kohakuterrarium.session.store.joined.chains import (
    Chain,
    chain_from_record,
    find_chains,
    live_creatures,
)
from kohakuterrarium.session.vault.io import key_text, scan_keys
from kohakuterrarium.session.vault.joined import JoinedTable

JOINED_KEY = "joined_names"
MANIFEST_KEY = "live_graph_manifest"
_ATTACHED = ":attached:"
_FRAMEWORK = "terrarium"


class JoinedNames:
    """The chains of one session file, keyed by the name each history starts under."""

    def __init__(self, chains: dict[str, Chain]) -> None:
        self.chains = chains
        self._heads = {
            name: head
            for head, chain in chains.items()
            for name in chain.names
            if name != head
        }

    def __bool__(self) -> bool:
        return bool(self.chains)

    def head(self, name: str) -> str:
        """The record name ``name``'s history is read under."""
        return self._heads.get(name, name)

    def agents(self, names: Iterable[str]) -> list[str]:
        """``names`` with every later record name replaced by its first one."""
        return list(dict.fromkeys(self.head(name) for name in names))

    def later_names(self) -> dict[str, list[str]]:
        """Each head with the other names its history was recorded under."""
        return {
            head: [name for name in chain.names if name != head]
            for head, chain in self.chains.items()
        }

    def hidden_names(self) -> set[str]:
        """The names whose rows are only read under another name."""
        return set(self._heads)

    def manifest(self, raw: Any) -> Any:
        """A live-graph manifest that keeps a later name only as what is displayed."""
        creatures = raw.get("creatures") if isinstance(raw, dict) else None
        if not self._heads or not isinstance(creatures, (list, tuple)):
            return raw
        return {
            **raw,
            "creatures": [
                (
                    {
                        **item,
                        "name": self._heads[item["name"]],
                        "display_name": item.get("display_name") or item["name"],
                    }
                    if isinstance(item, dict) and item.get("name") in self._heads
                    else item
                )
                for item in creatures
            ],
        }

    def meta(self, meta: dict[str, Any]) -> dict[str, Any]:
        """Session metadata naming each creature by the head of its history."""
        if not self._heads:
            return meta
        out = {**meta, "agents": self.agents(meta.get("agents") or [])}
        if MANIFEST_KEY in out:
            out[MANIFEST_KEY] = self.manifest(out[MANIFEST_KEY])
        return out

    def events(self, table: Any) -> Any:
        """``table`` with every chain's event rows numbered on under its head."""
        stored: dict[str, str] = {}
        for head, chain in self.chains.items():
            rows = {
                name: dict(
                    sorted(
                        (seq, key_text(key))
                        for key in scan_keys(table, f"{name}:e")
                        if (seq := event_seq(key, name)) is not None
                    )
                )
                for name in {head, *chain.names}
            }
            place = -1
            for name, first, last in chain.segments:
                own = rows.get(name) or {}
                for seq in [seq for seq in own if first <= seq <= last]:
                    place = max(place + 1, seq if name == head else 0)
                    stored[f"{head}:e{place:06d}"] = own.pop(seq)
            # Rows written after the chain was recorded follow its last segment.
            for name in dict.fromkeys([head, *chain.names]):
                for seq, key in rows[name].items():
                    place = max(place + 1, seq if name == head else 0)
                    stored[f"{head}:e{place:06d}"] = key
        return JoinedTable(table, stored)

    def turn_rollups(self, table: Any) -> Any:
        """``table`` with every chain's per-turn rows under its head."""
        stored: dict[str, str] = {}
        for head, names in self.later_names().items():
            for name in names:
                for key in map(key_text, scan_keys(table, f"{name}:turn:")):
                    stored[head + key[len(name) :]] = key
        return JoinedTable(table, stored)

    def subagents(self, table: Any) -> Any:
        """``table`` with every chain's sub-agent runs numbered on under its head."""
        stored: dict[str, str] = {}
        for head, names in self.later_names().items():
            following: dict[str, int] = {}
            for name in [head, *names]:
                runs: dict[str, dict[int, list[tuple[str, str]]]] = {}
                for key in map(key_text, scan_keys(table, f"{name}:")):
                    parts = key[len(name) + 1 :].rsplit(":", 2)
                    if len(parts) == 3 and parts[1].isdigit():
                        by_run = runs.setdefault(parts[0], {})
                        by_run.setdefault(int(parts[1]), []).append((parts[2], key))
                for role, by_run in runs.items():
                    for run in sorted(by_run):
                        shown = run if name == head else following.get(role, 0)
                        following[role] = max(following.get(role, 0), shown + 1)
                        for part, key in by_run[run]:
                            stored[f"{head}:{role}:{shown}:{part}"] = key
        return JoinedTable(table, stored)


def has_messages(messages: Any) -> bool:
    """Whether a saved conversation holds more than its system prompt."""
    if isinstance(messages, dict):
        messages = messages.get("messages")
    return isinstance(messages, list) and any(
        isinstance(m, dict) and m.get("role") not in (None, "system") for m in messages
    )


def _namespaces(names: Iterable[str]) -> set[str]:
    return {name for name in names if _ATTACHED not in name and name != _FRAMEWORK}


def is_fork_of_2_x(meta: Callable[[str], Any]) -> bool:
    """Whether the file is a fork without saved conversations, as KT 2 made them."""
    lineage = meta("lineage")
    if not isinstance(lineage, dict) or not lineage.get("fork"):
        return False
    version = meta("format_version")
    return isinstance(version, int) and version < NODE_FORMAT_VERSION


def resolve_joined(
    meta: Callable[[str], Any],
    events: Any,
    namespaces: Iterable[str],
    has_messages: Callable[[str], bool],
) -> JoinedNames:
    """The joined names of a file: the recorded ones, else those its events show.

    ``meta`` reads one metadata key; ``namespaces`` are the event namespaces.
    """
    recorded = meta(JOINED_KEY)
    if isinstance(recorded, dict):
        chains = {head: chain_from_record(raw) for head, raw in recorded.items()}
        return JoinedNames({head: chain for head, chain in chains.items() if chain})
    live = live_creatures(meta(MANIFEST_KEY))
    names = _namespaces(namespaces)
    if not live or not names - set(live):
        return JoinedNames({})
    forked = is_fork_of_2_x(meta)
    chatted = {name for name in set(live) - names if forked or has_messages(name)}
    return JoinedNames(find_chains(events, names, live, chatted))
