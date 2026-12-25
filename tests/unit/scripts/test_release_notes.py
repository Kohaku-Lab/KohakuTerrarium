"""``release_notes.py``: which commits a release lists, and how."""

import subprocess

import pytest

from tests.helpers.scripts import load_script

SCRIPT = load_script("scripts/release_notes.py")
SINCE_LAST = {"fix: default `@vars`", "fix: on a branch", "chore: main", "fix: last"}


@pytest.fixture(scope="module")
def repo(tmp_path_factory):
    """Two releases with a release candidate and a merged branch between them."""
    path = tmp_path_factory.mktemp("repo")
    lines = []

    def commit(mark, subject, *parents):
        lines.append("commit refs/heads/main")
        lines.append(f"mark :{mark}")
        lines.append(f"committer CI <ci@example.test> {1_700_000_000 + mark} +0000")
        lines.append(f"data {len(subject)}\n{subject}")
        words = ("from", "merge")
        lines.extend(f"{word} :{parent}" for word, parent in zip(words, parents))

    commit(1, "feat: first")
    commit(2, "feat: shipped", 1)
    commit(3, "fix: default @vars", 2)
    commit(4, "fix: on a branch", 3)
    commit(5, "chore: main", 3)
    commit(6, "Merge pull request #1", 5, 4)
    commit(7, "fix: last", 6)
    for tag, mark in {"v2.1.0": 2, "v2.2.0rc1": 3, "v2.1.1": 7}.items():
        lines.append(f"reset refs/tags/{tag}\nfrom :{mark}\n")
    subprocess.run(["git", "init", "-b", "main"], cwd=path, check=True)
    history = "\n".join(lines).encode()
    subprocess.run(["git", "fast-import"], cwd=path, input=history, check=True)
    return path


@pytest.fixture
def notes(run, repo, capsys):
    def _notes(*args) -> str:
        assert run("release_notes", "--repo-path", repo, *args) == 0
        return capsys.readouterr().out

    return _notes


@pytest.mark.parametrize(
    ("args", "subjects", "since"),
    [
        ([], SINCE_LAST, "v2.1.0"),
        (["--until", "v2.2.0rc1"], {"fix: default `@vars`"}, "v2.1.0"),
        (["--until", "v2.1.0"], {"feat: first", "feat: shipped"}, None),
        (["--since", ""], {"feat: first", "feat: shipped", *SINCE_LAST}, None),
        (["--since", "v2.2.0rc1"], SINCE_LAST - {"fix: default `@vars`"}, "v2.2.0rc1"),
        (["--since", "0" * 40], SINCE_LAST, "v2.1.0"),
        (["--since", "v2.1.1"], set(), "v2.1.1"),
        (["--include-merges"], {"Merge pull request #1", *SINCE_LAST}, "v2.1.0"),
    ],
    ids=[
        *("release", "candidate", "first-release", "everything", "given"),
        *("given-is-gone", "nothing-new", "merges"),
    ],
)
def test_the_notes_list_the_commits_since_the_last_release(
    notes, args, subjects, since
):
    text = notes(*args, "--github-repo", "o/r")
    listed = [line for line in text.splitlines() if line.startswith("- `")]
    assert {line.split("` ", 1)[1] for line in listed} == subjects
    assert len(listed) == len(subjects)
    assert (f"o/r/compare/{since}..." in text) is (since is not None)
    assert ("/compare/" in text) is (since is not None)


def test_a_long_list_is_cut_and_says_so(notes):
    text = notes("--intro", "Nightly build.", "--max-commits", "2")
    assert text.startswith("Nightly build.")
    assert text.count("- `") == 2 and "truncated" in text


def test_a_written_text_takes_the_place_of_the_list(notes, tmp_path):
    text = tmp_path / "en.md"
    code = "\n```\na\nb\n```\n"
    written = "# What is new\n\nMuch, on\ntwo lines.\n\n- one\n  more\n- two\n"
    text.write_text(written + code, encoding="utf-8")
    said = notes("--text", str(text), "--github-repo", "o/r")
    # The page of a release shows every line break.
    shown = "# What is new\n\nMuch, on two lines.\n\n- one more\n- two\n"
    assert said.startswith(shown + code)
    assert "fix: last" not in said and "/compare/v2.1.0...HEAD" in said


@pytest.mark.parametrize(
    ("subject", "shown"),
    [
        ("feat(llm): fix default @vars", "feat(llm): fix default `@vars`"),
        ("use name@group=option selectors", None),
        ("contact foo@example.com", None),
    ],
)
def test_no_commit_mentions_an_account_on_github(subject, shown):
    assert SCRIPT.neutralize_mentions(subject) == (shown or subject)
