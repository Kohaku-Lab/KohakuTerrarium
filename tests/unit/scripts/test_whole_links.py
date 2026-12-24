"""PyPI and the page of a release show a text whose links must work without the repository."""

import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[3]
PAGES = [ROOT / "README.md", *(ROOT / ".github" / "release-notes").rglob("*.md")]
REPO = "https://github.com/o/r/blob/v3.0.0/"
RAW = "https://raw.githubusercontent.com/o/r/v3.0.0/"


@pytest.fixture
def rewrite(scripts_dir, tmp_path):
    """Run the script on a page and return what it wrote."""

    def _rewrite(page: Path, root: Path) -> subprocess.CompletedProcess:
        command = [sys.executable, str(scripts_dir / "whole_links.py"), str(page)]
        options = ["--github-repo", "o/r", "--ref", "v3.0.0", "--root", str(root)]
        return subprocess.run(
            [*command, *options, "--out", str(tmp_path / "out.md")],
            capture_output=True,
            text=True,
        )

    return _rewrite


@pytest.mark.parametrize(
    "written, shown",
    [
        ("[a](../docs/a.md)", f"[a]({REPO}docs/a.md)"),
        ("[a](../docs/a.md#top)", f"[a]({REPO}docs/a.md#top)"),
        ("[here](#top)", f"[here]({REPO}notes/en.md#top)"),
        ("![p](../docs/p.png)", f"![p]({RAW}docs/p.png)"),
        ('<img src="../docs/p.png">', f'<img src="{RAW}docs/p.png">'),
        ('<source srcset="../docs/p.png">', f'<source srcset="{RAW}docs/p.png">'),
        ('<a href="../docs/a.md">', f'<a href="{REPO}docs/a.md">'),
        ("[w](https://a.b/c) <mailto:a@b.c>", "[w](https://a.b/c) <mailto:a@b.c>"),
        ("```\n[a](b.md)\n```", "```\n[a](b.md)\n```"),
        ("`[a](b.md)`", "`[a](b.md)`"),
    ],
)
def test_a_relative_link_becomes_a_whole_one(rewrite, tmp_path, written, shown):
    root = tmp_path / "repo"
    (root / "docs").mkdir(parents=True)
    (root / "notes").mkdir()
    (root / "docs" / "a.md").touch()
    (root / "docs" / "p.png").touch()
    (root / "notes" / "en.md").write_text(written, encoding="utf-8")
    ran = rewrite(root / "notes" / "en.md", root)
    assert ran.returncode == 0, ran.stderr
    assert (tmp_path / "out.md").read_text(encoding="utf-8") == shown


def test_a_link_to_nothing_stops_the_release(rewrite, tmp_path):
    page = tmp_path / "en.md"
    page.write_text("[gone](gone.md)", encoding="utf-8")
    ran = rewrite(page, tmp_path)
    assert ran.returncode != 0 and "gone.md" in ran.stderr


@pytest.mark.parametrize("page", PAGES, ids=lambda page: page.parent.name + page.stem)
def test_every_published_page_links_to_files_that_exist(rewrite, page):
    ran = rewrite(page, ROOT)
    assert ran.returncode == 0, ran.stderr
