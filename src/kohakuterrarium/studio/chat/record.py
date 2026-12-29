"""What a door knows on disk: its links, its places, and what was heard."""

from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, TypeVar

from kohakuterrarium.utils.file.atomic import read_json_to_change, write_json

MINE, GROUP = "mine", "group"
KINDS = (MINE, GROUP)
# How long messages are collected before they are handed on, unless a place says it.
COLLECT_S = {MINE: 2.0, GROUP: 10.0}
T = TypeVar("T")


@dataclass
class Link:
    """One bot in one app; its token is in the key store under :attr:`token_name`."""

    id: str
    app: str
    account_id: str = ""
    name: str = ""
    owner_id: str = ""
    owner_name: str = ""
    invite_url: str = ""
    # Who sends this to the bot is its owner; empty once that is known.
    code: str = ""
    pair_url: str = ""
    # Who writes this to the bot in a place links it and is heard there; for an app
    # in which a person has another id in every place.
    place_code: str = ""
    # As :class:`ChatProblem` has them.
    problems: list[dict[str, Any]] = field(default_factory=list)
    # The language it was set up in.
    language: str = ""
    # The name of the app, as people know it.
    title: str = ""
    # The file with the picture that people see beside the name.
    portrait: str = ""

    @property
    def token_name(self) -> str:
        return f"chat:{self.app}:{self.id}"


# How many messages of a place are known after a restart.
RECENT = 200
# So much of what was said in a place is remembered, for reactions and answers to it.
SAID, SAID_CHARS = 100, 80
REACTIONS = 20


@dataclass
class Place:
    """A private chat or a channel, and how far both directions have come.

    ``mine`` carries the whole conversation; a ``group`` only what is sent there on
    purpose.
    """

    link: str
    id: str
    # The word it is called by, unique in a door.
    address: str = ""
    where: str = ""
    kind: str = GROUP
    # In a group everybody is heard, not only ``people`` (id: name).
    everybody: bool = False
    people: dict[str, str] = field(default_factory=dict)
    # The owner of the bot, in an app where they have another id in every place: who
    # linked this one with the code. Empty for a place linked before this was kept.
    owner_id: str = ""
    # Seconds; None is the usual time of its kind.
    collect_seconds: float | None = None
    # Whether people see that an answer is being written.
    shows_typing: bool = True
    # The last message that was dealt with.
    seen: str = ""
    # The last ones, for an app that may bring them again.
    recent: list[str] = field(default_factory=list)
    # The last entry of the outbox that was sent, and how many parts of the next one.
    sent: int = 0
    parts: int = 0
    # A part on its way: {"seq", "part", "after"}; set after a crash or a lost answer.
    sending: dict[str, Any] | None = None
    # Entries that go out as one message as they had to wait: {"until", "dated"}, the
    # last one, and the time before which a text gets its date.
    batch: dict[str, Any] | None = None
    # Since when something waits here that cannot be sent, and whether the creature
    # knows it; when what has arrived since had begun to wait.
    held_since: float = 0
    held_told: bool = False
    came_late: float = 0
    # The id the app has given it since.
    moved_to: str = ""
    # Emoji the creature is told it can write here, the ones used most first, and what
    # they were chosen from.
    names: list[str] = field(default_factory=list)
    names_state: str = ""
    # The last message of somebody who is heard, and when it came.
    heard: str = ""
    heard_at: float = 0
    # The last one that the creature has read.
    read: str = ""
    # The beginnings of the bot's last messages, by id.
    said: dict[str, str] = field(default_factory=dict)
    # The same of those who are heard.
    wrote: dict[str, str] = field(default_factory=dict)
    # Emoji people put on them, told with the next message.
    reactions: list[dict[str, str]] = field(default_factory=list)

    @property
    def key(self) -> str:
        return f"{self.link}/{self.id}"

    @property
    def target(self) -> str:
        """The id under which the app knows it now."""
        return self.moved_to or self.id

    def saw(self, message_id: str) -> None:
        """A message is dealt with."""
        self.seen = message_id
        if message_id not in self.recent:
            self.recent.append(message_id)
            del self.recent[:-RECENT]

    def has_said(self, message_id: str, text: str) -> None:
        """The bot's message has arrived."""
        _remember(self.said, message_id, text)

    def has_heard(self, message_id: str, text: str, *, at: float) -> None:
        """Somebody who is heard has written."""
        self.heard, self.heard_at = message_id, at
        _remember(self.wrote, message_id, _own_words(text))

    def has_read(self, message_id: str) -> None:
        """The creature has this message now; a corrected one keeps its id."""
        self.read = message_id.partition("~")[0]

    def message_with(self, words: str) -> str:
        """The id of the newest message that begins with these words, or has them.

        Those of others are looked at first; ``words`` may be an id as well.
        """
        if words in self.wrote or words in self.said:
            return words
        wanted = _plain(words)
        if not wanted:
            return ""
        for known in (self.wrote, self.said):
            holding = ""
            for message_id, text in reversed(known.items()):
                begins = _plain(text)
                cut = len(text) >= SAID_CHARS and wanted.startswith(begins)
                if begins.startswith(wanted) or cut:
                    return message_id
                if wanted in begins:
                    holding = holding or message_id
            if holding:
                return holding
        return ""

    def reacted(self, reaction: dict[str, str], *, taken_away: bool) -> None:
        """Keep a reaction until it is told; one that is taken away is forgotten."""
        self.reactions = [known for known in self.reactions if known != reaction]
        if not taken_away:
            self.reactions = [*self.reactions, reaction][-REACTIONS:]

    @property
    def collects(self) -> float:
        own = self.collect_seconds
        return COLLECT_S[self.kind] if own is None else own

    def hears(self, author_id: str) -> bool:
        return author_id in self.people or (self.everybody and self.kind == GROUP)


def _remember(known: dict[str, str], message_id: str, text: str) -> None:
    known.pop(message_id, None)
    known[message_id] = " ".join(text.split())[:SAID_CHARS]
    for old in list(known)[:-SAID]:
        del known[old]


def _own_words(text: str) -> str:
    """A message without the one it quotes above its own words."""
    lines = text.split("\n")
    while lines and lines[0].startswith("> "):
        lines.pop(0)
    return "\n".join(lines).strip() or text


def _plain(text: str) -> str:
    return " ".join(text.split()).strip("\"'“”「」….").casefold()


@dataclass
class Heard:
    """Messages of one place that become one turn, or one letter.

    ``messages`` hold ``id``, ``author``, ``text``, ``files``, ``symbols``,
    ``reactions``, ``at`` and ``to_bot``.
    """

    key: str
    place: str
    since: float
    last: float = 0.0
    messages: list[dict[str, Any]] = field(default_factory=list)
    # Given to the creature; ``begun`` when its session has it.
    handed: bool = False
    begun: bool = False
    tries: int = 0
    again_at: float = 0.0


@dataclass
class ChatRecord:
    """Everything of one door but the messages it sends (requires blocking)."""

    path: Path
    links: list[Link] = field(default_factory=list)
    places: list[Place] = field(default_factory=list)
    heard: list[Heard] = field(default_factory=list)
    # How far the conversation was read; kept for the one who reads it.
    position: dict[str, Any] = field(default_factory=dict)
    # Places that were told that the creature cannot answer at present.
    outage: list[str] = field(default_factory=list)

    @classmethod
    def load(cls, path: Path) -> "ChatRecord":
        """The saved record; raises ``OSError`` when its file cannot be opened."""
        saved = read_json_to_change(path)
        if not isinstance(saved, dict):
            return cls(path)
        return cls(
            path,
            links=_saved_links(saved.get("links")),
            places=_all(Place, saved.get("places")),
            heard=_all(Heard, saved.get("heard")),
            position=dict(saved.get("position") or {}),
            outage=[str(key) for key in saved.get("outage") or []],
        )

    def save(self) -> None:
        write_json(
            self.path,
            {
                "links": [asdict(link) for link in self.links],
                "places": [asdict(place) for place in self.places],
                "heard": [asdict(heard) for heard in self.heard],
                "position": self.position,
                "outage": self.outage,
            },
        )

    def link(self, link_id: str) -> Link | None:
        return next((link for link in self.links if link.id == link_id), None)

    def place(self, key: str) -> Place | None:
        return next((place for place in self.places if place.key == key), None)

    def owner_in(self, place: Place) -> str:
        """The id of the owner of the bot in ``place``; empty when it is not known."""
        link = self.link(place.link)
        # A link has such a code when the ids differ.
        if place.owner_id or link is None or link.place_code:
            return place.owner_id
        return link.owner_id

    def mine(self) -> list[Place]:
        return [place for place in self.places if place.kind == MINE]


def _saved_links(saved: Any) -> list[Link]:
    links = _all(Link, saved)
    for link in links:
        # Before problems had a key they were plain sentences.
        link.problems = [
            {"text": p, "key": "", "values": {}} if isinstance(p, str) else p
            for p in link.problems
        ]
    return links


def _all(kind: type[T], saved: Any) -> list[T]:
    """Entries of a file; fields this version does not know are left out."""
    known = {f.name for f in fields(kind)}
    rows = saved if isinstance(saved, list) else []
    return [kind(**{k: v for k, v in row.items() if k in known}) for row in rows]


__all__ = [
    "COLLECT_S",
    "GROUP",
    "KINDS",
    "MINE",
    "ChatRecord",
    "Heard",
    "Link",
    "Place",
]
