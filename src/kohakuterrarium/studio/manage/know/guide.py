"""``kt_look`` at 'guide': the documentation of this version of KT."""

import re
from collections.abc import Collection, Container, Iterable
from dataclasses import dataclass
from functools import lru_cache
from math import log
from pathlib import Path

import kohakuterrarium
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.identity.ui_prefs import language_of
from kohakuterrarium.utils.file.look import state_of
from kohakuterrarium.utils.page_links import page_address

ENGLISH = "en"
PARTS = {
    "guides": "How to do and set things",
    "concepts": "How KT works",
    "reference": "Exact fields, commands and signatures",
    "tutorials": "First steps, one after the other",
}
# The heading of the table that says where a thing is set, by language.
WHERE = {
    "en": "Where to set it",
    "zh-TW": "在哪裡設定",
    "zh-CN": "在哪里设置",
}
PAGE_CHARS = 16000
FOUND = 8
SNIPPET = 160
# So much of the section that fits best comes with a search.
SECTION_CHARS = 1800
# A picture stands on lines of its own, once for each theme.
_PICTURE = re.compile(r"^<img .*\n?", re.MULTILINE)
# Where a row of a table is cut; a pipe inside a cell is written as \\|.
_CELL = re.compile(r"(?<!\\)\|")
_HEADING = re.compile(r"^(#{1,4})\s+(.+?)\s*$")
_FIELD = re.compile(r"^(title|summary):[ \t]*(.+?)[ \t]*$", re.MULTILINE)
_TAGS = re.compile(r"^tags:[ \t]*\n((?:[ \t]*-[^\n]*\n?)+)", re.MULTILINE)
_TERM = re.compile(r"[a-z0-9][a-z0-9_.+-]*|[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+")
_LOG_IN = re.compile(r"\blog(?:s|ged|ging)?\s+(in|out)\b")
# Words of a question that say nothing about its subject.
_ASKING = frozenset(
    "an and any are at be can did do doe for from have how in is it kt long many me much my "
    "of or other own same some that the there this thi to use using want what when where "
    "which why with you your".split()
)


@dataclass(frozen=True)
class Page:
    """One page; ``path`` is ``guides/packages``, the same in every language."""

    path: str
    title: str
    summary: str
    text: str
    tags: str = ""

    @property
    def name(self) -> str:
        """The shortest word for it: a guide is called by its file name alone."""
        return self.path.removeprefix("guides/")


@dataclass(frozen=True)
class Section:
    """What stands under one heading of a page."""

    page: Page
    heading: str
    text: str


def docs_root() -> Path | None:
    """The folder with a sub-folder per language: of the checkout, or of the build."""
    package = Path(kohakuterrarium.__file__).resolve().parent
    checkout = package.parents[1] / "docs"
    for root in (checkout, package / "bundled_docs"):
        if (root / ENGLISH / "guides").is_dir():
            return root
    return None


def language_of_user(user_id: int | None) -> str:
    """The language the user reads KT in, as far as the documentation has it."""
    chosen = language_of(user_id)
    return chosen if chosen in WHERE else ENGLISH


def pages(language: str) -> dict[str, Page]:
    """Every page in ``language``, and in English what has no translation. Blocks."""
    root = docs_root()
    if root is None:
        raise NotFoundError("This installation of KT came without its documentation")
    found = _read(root, ENGLISH, _changed(root, ENGLISH))
    if language != ENGLISH:
        found = found | _read(root, language, _changed(root, language))
    return found


def contents(language: str, part: str = "") -> str:
    """The guides by title and summary, and the other parts; or all of one part."""
    known = pages(language)
    lines = [
        "Read one with at='guide/NAME', search with at='guide' and search='words'."
    ]
    for each, about in PARTS.items():
        if part and part != each:
            continue
        inside = [page for page in known.values() if page.path.startswith(each + "/")]
        lines.append(f"\n{each}: {about}")
        if part or each == "guides":
            lines += [f"- {p.name}: {p.title}. {p.summary}" for p in inside]
        else:
            lines.append(", ".join(p.name for p in inside))
            lines.append(f"(with summaries: at='guide/{each}')")
    return "\n".join(lines)


def read(language: str, name: str) -> str:
    """One page, or one section of it for ``page#heading``."""
    if name.strip("/") in PARTS:
        return contents(language, name.strip("/"))
    name, _, heading = name.partition("#")
    page = find(language, name)
    sections = sections_of(page)
    if heading:
        return _of_heading(*_in_translation(page, sections, heading))
    if len(page.text) <= PAGE_CHARS:
        return page.text
    shown, rest = "", list(sections)
    while rest and (not shown or len(shown) + len(rest[0].text) <= PAGE_CHARS):
        shown += rest.pop(0).text + "\n"
    more = "\n".join(f"- {section.heading}" for section in rest)
    return (
        f"{shown.rstrip()}\n\n(The page goes on. Read on with "
        f"at='guide/{page.name}#HEADING':\n{more})"
    )


def link_to(name: str) -> str:
    """A link that opens a page for the user."""
    return f"[words]({page_address(f'guide/{name}')})"


def find(language: str, name: str) -> Page:
    """The page of a name, a path or a link between pages."""
    known = pages(language)
    path = name.strip().strip("/").removesuffix(".md")
    while path.startswith(("../", "./")):
        path = path.split("/", 1)[1]
    for part in ("", *(f"{part}/" for part in PARTS)):
        if part + path in known:
            return known[part + path]
    for page in known.values():
        if page.path.endswith("/" + path):
            return page
    raise NotFoundError(
        f"No page is called {name!r}. at='guide' lists them, with search='words' "
        "it finds them"
    )


def where_to_set(language: str, name: str, *, page_only: bool = False) -> str:
    """The table of a guide that says where its things are set.

    ``page_only`` leaves out what is not in the page, and the ways of ktui and commands.
    """
    page = find(language, name)
    for section in sections_of(page):
        if section.heading in WHERE.values():
            rows = [row for row in section.text.splitlines() if row.startswith("|")]
            return "\n".join(_of_page(rows) if page_only else rows)
    return ""


def _of_page(rows: list[str]) -> list[str]:
    cells = [_CELL.split(row)[1:3] for row in rows]
    return [f"|{'|'.join(two)}|" for two in cells if len(two) == 2 and two[1].strip()]


def search(language: str, words: str, *, page_only: bool = False) -> tuple[str, str]:
    """The sections that fit best, each under the name it is read by, and the best page.

    The text of the first comes along, unless it is the table of where to set things.
    ``page_only`` leaves of a row of that table what is for the page.
    """
    terms = subjects(words)
    best: dict[str, tuple[float, Section]] = {}
    for each in dict.fromkeys((language, ENGLISH)):
        for score, section in _ranked(each, terms):
            path = section.page.path
            if path not in best or score > best[path][0]:
                best[path] = (score, section)
    found = sorted(best.values(), key=lambda one: -one[0])[:FOUND]
    if not found:
        return "No page has these words. at='guide' lists all of them.", ""
    lines = [f"Read one with at='guide/NAME'; {link_to('NAME')} opens it for the user."]
    for _, section in found:
        page = section.page
        name = page.name + (f"#{section.heading}" if section.heading else "")
        lines.append(f"- {name}: {page.title}. {_snippet(section, terms, page_only)}")
    first = found[0][1]
    if first.heading and first.heading not in WHERE.values():
        name = f"{first.page.name}#{first.heading}"
        text = read(language, name)
        if len(text) > SECTION_CHARS:
            text = f"{text[:SECTION_CHARS]}... (at='guide/{name}' has all of it)"
        lines += [
            "",
            f"What fits best, from guide/{first.page.name}:",
            "",
            text.rstrip(),
        ]
    return "\n".join(lines), first.page.name


def sections_of(page: Page) -> list[Section]:
    """A page cut at its headings; a heading inside a code block is none."""
    sections, heading, lines, in_code = [], "", [], False
    for line in page.text.splitlines():
        if line.lstrip().startswith("```"):
            in_code = not in_code
        match = None if in_code else _HEADING.match(line)
        if match and len(match[1]) > 1:
            sections.append(Section(page, heading, "\n".join(lines)))
            heading, lines = _plain(match[2]), []
        lines.append(line)
    sections.append(Section(page, heading, "\n".join(lines)))
    return [section for section in sections if section.text.strip()]


def _of_heading(page: Page, sections: list[Section], heading: str) -> str:
    wanted = _slug(heading)
    for fits in (lambda s: s == wanted, lambda s: wanted in s):
        for at, section in enumerate(sections):
            if section.heading and fits(_slug(section.heading)):
                return "\n".join(s.text for s in _with_lower(sections, at))[:PAGE_CHARS]
    there = ", ".join(s.heading for s in sections if s.heading)
    raise NotFoundError(f"{page.name} has no heading {heading!r}; it has: {there}")


def _in_translation(
    page: Page, sections: list[Section], heading: str
) -> tuple[Page, list[Section], str]:
    """Where a heading of the English page stands in ``page``; else in the English one."""
    wanted = _slug(heading)
    english = pages(ENGLISH).get(page.path, page)
    theirs = sections_of(english)
    at = next((n for n, s in enumerate(theirs) if _slug(s.heading) == wanted), None)
    if at is None or any(wanted in _slug(section.heading) for section in sections):
        return page, sections, heading
    if len(theirs) == len(sections):
        return page, sections, sections[at].heading
    return english, theirs, heading


def _with_lower(sections: list[Section], at: int) -> list[Section]:
    level = _level(sections[at])
    taken = [sections[at]]
    for section in sections[at + 1 :]:
        if _level(section) <= level:
            break
        taken.append(section)
    return taken


def _level(section: Section) -> int:
    match = _HEADING.match(section.text.splitlines()[0])
    return len(match[1]) if match else 1


def _changed(root: Path, language: str) -> int:
    """Something that differs once a page was written, added or removed."""
    files = (f for part in PARTS for f in (root / language / part).rglob("*.md"))
    return hash(frozenset((file, state_of(file.stat())) for file in files))


@lru_cache(maxsize=4)
def _read(root: Path, language: str, changed: int) -> dict[str, Page]:
    found = {}
    for part in PARTS:
        for file in sorted((root / language / part).rglob("*.md")):
            path = file.relative_to(root / language).with_suffix("").as_posix()
            found[path] = _page(path, file.read_text(encoding="utf-8"))
    return found


def _page(path: str, text: str) -> Page:
    about: dict[str, str] = {}
    tags = ""
    if text.startswith("---\n") and "\n---" in text[4:]:
        head, _, text = text[4:].partition("\n---")
        about = {key: value.strip("\"'") for key, value in _FIELD.findall(head)}
        if listed := _TAGS.search(head + "\n"):
            tags = " ".join(line.strip(" \t-") for line in listed[1].splitlines())
    text = _PICTURE.sub("", text).strip()
    first = _HEADING.match(text.splitlines()[0]) if text else None
    title = about.get("title") or (first[2] if first else path)
    return Page(path, title, about.get("summary", ""), text, tags)


@lru_cache(maxsize=4)
def _indexed(root: Path, language: str, changed: int) -> list[tuple]:
    """Every section: the words of its page's title and tags, the weight of all others."""
    found = []
    for page in _read(root, language, changed).values():
        if page.path.endswith("README"):
            continue
        about = _terms(f"{page.title} {page.name} {page.tags}"), _terms(page.summary)
        for section in sections_of(page):
            weights: dict[str, float] = {}
            for terms, weight in (
                (about[1], 2.0),
                (_terms(section.heading), 4.0),
            ):
                for term in set(terms):
                    weights[term] = weights.get(term, 0) + weight
            body = _terms(section.text)
            for term in set(body):
                often = min(body.count(term), 4) / 4
                weights[term] = weights.get(term, 0) + 1 + often
            found.append((section, set(about[0]), weights))
    return found


def _ranked(language: str, terms: list[str]) -> list[tuple[float, Section]]:
    root = docs_root()
    if root is None:
        raise NotFoundError("This installation of KT came without its documentation")
    indexed = _indexed(root, language, _changed(root, language))
    wanted = set(terms)
    rare = _rarity(wanted, [weights for _, _, weights in indexed])
    titles = {section.page.path: title for section, title, _ in indexed}
    telling = _rarity(wanted, titles.values())
    ranked = []
    for section, title, weights in indexed:
        hit = [term for term in wanted if term in weights or term in title]
        if hit:
            score = sum(rare[term] * weights.get(term, 0) for term in hit)
            score += sum(4 * telling[term] for term in hit if term in title)
            if section.page.path.startswith("guides/"):
                score *= 1.3
            if not section.heading or section.heading in WHERE.values():
                score *= 1.5
            ranked.append((score * len(hit) / len(wanted), section))
    return ranked


def subjects(question: str) -> list[str]:
    """The words of a question that say what it is about."""
    terms = _terms(question)
    return [term for term in terms if term not in _ASKING] or terms


def _rarity(terms: Iterable[str], places: Collection[Container[str]]) -> dict:
    """How much each term tells: more, the fewer places have it."""
    return {
        term: max(log(len(places) / (1 + sum(term in p for p in places))), 0.4)
        for term in terms
    }


def _terms(text: str) -> list[str]:
    """Words, with a plural counted as its singular, and pairs of CJK characters.

    To log in is a login and has nothing to do with a log.
    """
    terms = []
    for word in _TERM.findall(_LOG_IN.sub(r"log\1", text.lower())):
        if word[0] > "\u3000":
            pairs = [word[i : i + 2] for i in range(len(word) - 1)]
            terms += pairs or [word]
        elif len(word) > 1:
            word = word.strip(".-+_")
            plural = len(word) > 3 and word.endswith("s") and not word.endswith("ss")
            terms.append(word[:-1] if plural else word)
    return terms


def _snippet(section: Section, terms: list[str], page_only: bool) -> str:
    wanted = set(terms)
    lines = [
        line
        for line in section.text.splitlines()
        if line.strip() and not line.startswith(("#", "```", "|--", "| --"))
    ]
    best = max(lines, key=lambda one: len(wanted & set(_terms(one))), default="")
    if page_only and section.heading in WHERE.values():
        best = "".join(_of_page([best])) or best
    line = " ".join(best.split())
    return line if len(line) <= SNIPPET else line[: SNIPPET - 1] + "…"


def _plain(heading: str) -> str:
    return re.sub(r"[`*]|\{#[^}]*\}", "", heading).strip()


def _slug(heading: str) -> str:
    return re.sub(r"[^\w\u3040-\uffff]+", "-", heading.lower()).strip("-")


__all__ = [
    "PARTS",
    "WHERE",
    "contents",
    "docs_root",
    "find",
    "language_of_user",
    "link_to",
    "pages",
    "read",
    "search",
    "subjects",
    "sections_of",
    "where_to_set",
]
