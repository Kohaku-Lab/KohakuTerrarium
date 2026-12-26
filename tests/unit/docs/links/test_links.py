"""Every link in the documentation leads to a file and a heading that exist."""

import posixpath
import re
from urllib.parse import unquote

import pytest

from tests.unit.cli.documented.reading import ROOT, exempted
from tests.unit.docs.links.reading import (
    Link,
    Page,
    documents,
    page_of,
    read,
    repository,
    slug,
)

MARKER = "docs-link: skip"

_HERE = "https://github.com/Kohaku-Lab/KohakuTerrarium"
_RAW = "https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium"
_FULL = re.compile(rf"(?:{_HERE}/(?:blob|tree)|{_RAW})/main(?:/([^#?]*))?(?:#(.*))?")
_SCHEME = re.compile(r"[a-z][a-z0-9+.-]*:|//", re.IGNORECASE)
_SITE = re.compile(r"docs/(?:en|zh-CN|zh-TW)/")


def _problem(source: str, page: Page, link: Link) -> str | None:
    """What is wrong with ``link`` in the file ``source``, read as ``page``."""
    site = _SITE.match(source)
    if link.target.startswith("#"):
        anchor = unquote(link.target[1:])
        known = page.headings if site else page.anchors
        return None if anchor in known else f"no heading #{anchor}"
    if full := _FULL.fullmatch(link.target):
        target, anchor = unquote(full[1] or "."), unquote(full[2] or "")
    elif _SCHEME.match(link.target):
        return None
    else:
        path, _, anchor = unquote(link.target).partition("#")
        path = path.partition("?")[0]
        folder = "" if path.startswith("/") else posixpath.dirname(source)
        target = posixpath.join(folder, path.lstrip("/"))
    target = posixpath.normpath(target)
    if target not in repository():
        return "no such file"
    if site and not full and not link.image:
        routed = target.startswith(site[0]) and target.endswith(".md")
        if not routed or link.target.startswith("/"):
            return f"not a page of this language: write {_HERE}/blob/main/{target}"
    if anchor and target.endswith(".md"):
        other = page_of(target)
        # The site's builder counts headings only; GitHub takes an HTML id too.
        known = other.headings if site and not full else other.anchors
        if anchor not in known:
            return f"{target} has no heading #{anchor}"
    return None


def _problems(source: str, text: str, page: Page) -> list[str]:
    markers = exempted(ROOT / source, text, MARKER)
    used = set()
    found = []
    for link in page.links:
        if not (reason := _problem(source, page, link)):
            continue
        covering = {at for at, lines in markers if link.line in lines}
        used |= covering
        if not covering:
            found.append(f"{source}:{link.line}: {link.target}\n    {reason}")
    for at, _ in markers:
        if at not in used:
            found.append(f"{source}:{at}: skip marker exempts no wrong link")
    return found


def test_documentation_links_lead_somewhere():
    found = []
    seen = 0
    for source in documents():
        page = page_of(source)
        seen += len(page.links)
        text = (ROOT / source).read_text(encoding="utf-8")
        found += _problems(source, text, page)
    assert seen > 2500
    assert not found, "\n" + "\n".join(found)


def _check(text: str, source: str = "docs/zh-TW/guides/page.md") -> list[str]:
    found = _problems(source, text, read(text))
    return [line.splitlines()[-1].strip() for line in found]


@pytest.mark.parametrize(
    "target",
    [
        "sessions.md",
        "../README.md",
        "../../zh-TW/guides/sessions.md",
        f"{_HERE}/blob/main/examples/code/batch_grading.py",
        f"{_HERE}/tree/main/examples/code/",
        f"{_HERE}/blob/main/docs/en/guides/plugins.md#pinned-context",
        f"{_HERE}/releases",
        "https://example.com/nothing.md#here",
        "mailto:someone@example.com",
        "#a-heading",
        "../concepts/glossary.md#graph--圖",
        "../concepts/glossary.md#graph--%E5%9C%96",
    ],
)
def test_accepts(target):
    assert _check(f"# A heading\n\nSee [this]({target}).") == []


@pytest.mark.parametrize(
    ("target", "reason"),
    [
        ("nothing.md", "no such file"),
        ("Sessions.md", "no such file"),
        ("../../ROADMAP.md", "no such file"),
        (f"{_HERE}/blob/main/nothing.md", "no such file"),
        (f"{_RAW}/main/images/nothing.webp", "no such file"),
        ("#nothing", "no heading #nothing"),
        ("#A-heading", "no heading #A-heading"),
        ("../concepts/glossary.md#graph", "glossary.md has no heading #graph"),
        ("../../../ROADMAP.md", f"write {_HERE}/blob/main/ROADMAP.md"),
        ("../../en/guides/plugins.md", "not a page of this language"),
        ("../../../examples/code/", "not a page of this language"),
        ("../concepts/impl-notes/", "not a page of this language"),
        ("/docs/zh-TW/guides/sessions.md", "not a page of this language"),
    ],
)
def test_refuses(target, reason):
    (found,) = _check(f"# A heading\n\nSee [this]({target}).")
    assert reason in found


def test_in_the_site_an_html_id_is_no_heading():
    text = '<a id="old"></a>\n\n## New\n\n[a](#old) [b](#new)'
    assert _check(text) == ["no heading #old"]
    assert _check(text, "examples/plugins/README.md") == []


def test_outside_the_site_a_relative_link_may_name_any_file():
    text = "[a](../../docs/en/README.md) [b](../code/) [c](/ROADMAP.md)"
    assert _check(text, "examples/plugins/README.md") == []


def test_reads_every_form_of_link_and_no_code():
    text = """---
title: "[x](front-matter.md)"
---

Two lines, [a](a.md), [b][ref]
and [a](a.md). `[x](code.md)`

| cell |
|---|
| [c](c.md) |

<p><a href="d.md">d</a></p>

![e](e.png) and <img src="f.png">

<picture><source srcset="g.webp"></picture>

```markdown
[x](block.md)
```

[ref]: b.md
"""
    assert read(text).links == [
        Link(5, "a.md", False),
        Link(5, "b.md", False),
        Link(6, "a.md", False),
        Link(10, "c.md", False),
        Link(12, "d.md", False),
        Link(14, "e.png", True),
        Link(14, "f.png", True),
        Link(16, "g.webp", False),
    ]


@pytest.mark.parametrize(
    ("heading", "anchor"),
    [
        ("Auto-split / auto-merge", "auto-split--auto-merge"),
        ("LLM profiles (`~/.kt/llm_profiles.yaml`)", "llm-profiles-ktllm_profilesyaml"),
        ("Graph / 圖", "graph--圖"),
        ("可安裝的 trigger（以 `type` 形式）", "可安裝的-trigger以-type-形式"),
    ],
)
def test_anchor_of_a_heading(heading, anchor):
    assert read(f"## {heading}\n").anchors == {anchor}


def test_repeated_headings_are_numbered():
    text = '## Same\n\n### Same\n\n## Same\n\n<a id="mine"></a>\n'
    assert read(text).anchors == {"same", "same-1", "same-2", "mine"}
    assert slug("Same") == "same"


class TestSkipMarker:
    BAD = "[a](nothing.md)"

    def test_exempts_its_own_line_only(self):
        text = f"{self.BAD} <!-- docs-link: skip: planned page -->\n{self.BAD}\n"
        assert len(_check(text)) == 1

    def test_alone_exempts_the_next_line_only(self):
        text = f"<!-- docs-link: skip: planned page -->\n{self.BAD}\n{self.BAD}\n"
        assert len(_check(text)) == 1

    def test_is_refused_where_nothing_needs_it(self):
        assert _check("[a](sessions.md) <!-- docs-link: skip -->") == [
            "docs/zh-TW/guides/page.md:1: skip marker exempts no wrong link"
        ]
