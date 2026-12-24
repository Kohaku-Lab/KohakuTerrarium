"""Give the relative links of a Markdown page whole addresses on GitHub.

PyPI and the page of a release show a text without the repository around it. A
link to a file goes to the file at ``--ref``, a picture to its raw content, and a
link to a heading to that heading of the page on GitHub. Code blocks stay.

Usage::

    python scripts/whole_links.py README.md --github-repo Kohaku-Lab/KohakuTerrarium --ref v3.0.0
    python scripts/whole_links.py notes/en.md --github-repo ... --ref v3.0.0 --out text.md
"""

import argparse
import re
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parents[1]
WHOLE = re.compile(r"^(?:[a-z][a-z0-9+.-]*:|//)", re.IGNORECASE)
CODE = re.compile(r"(^```.*?^```[^\n]*$|`[^`\n]+`)", re.MULTILINE | re.DOTALL)
LINK = re.compile(r"(?P<before>(?P<picture>!?)\[[^\]]*\]\()(?P<to>[^)\s]+)")
ATTRIBUTE = re.compile(r'(?P<before>\b(?P<name>src|srcset|href)=")(?P<to>[^"]+)')


def whole(to: str, page: Path, root: Path, repo: str, ref: str, picture: bool) -> str:
    """The address on GitHub of ``to``, as ``page`` names it."""
    if WHOLE.match(to):
        return to
    path, _, heading = to.partition("#")
    file = (page.parent / path).resolve() if path else page.resolve()
    if not file.exists() or not file.is_relative_to(root):
        raise SystemExit(f"{page}: no such file in the repository: {to}")
    place = PurePosixPath(file.relative_to(root).as_posix())
    if picture:
        return f"https://raw.githubusercontent.com/{repo}/{ref}/{place}"
    return f"https://github.com/{repo}/blob/{ref}/{place}" + (
        f"#{heading}" if heading else ""
    )


def rewrite(page: Path, root: Path, repo: str, ref: str) -> str:
    """The text of ``page`` with whole addresses."""

    def link(match: re.Match) -> str:
        picture = bool(match["picture"])
        return match["before"] + whole(match["to"], page, root, repo, ref, picture)

    def attribute(match: re.Match) -> str:
        picture = match["name"] != "href"
        return match["before"] + whole(match["to"], page, root, repo, ref, picture)

    pieces = CODE.split(page.read_text(encoding="utf-8"))
    for at in range(0, len(pieces), 2):
        pieces[at] = ATTRIBUTE.sub(attribute, LINK.sub(link, pieces[at]))
    return "".join(pieces)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("page", type=Path)
    parser.add_argument("--github-repo", required=True, help="owner/name")
    parser.add_argument("--ref", required=True, help="tag or commit the links go to")
    parser.add_argument("--root", type=Path, default=ROOT, help="the checkout")
    parser.add_argument("--out", type=Path, help="default: the page itself")
    args = parser.parse_args()
    text = rewrite(args.page, args.root.resolve(), args.github_repo, args.ref)
    (args.out or args.page).write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
