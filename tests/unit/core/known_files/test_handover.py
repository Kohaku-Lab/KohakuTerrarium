"""Unit tests for :mod:`kohakuterrarium.core.known_files`."""

import os
from types import SimpleNamespace

import pytest

from kohakuterrarium.core.known_files.handover import message_note, task_note
from kohakuterrarium.core.known_files.record import KnownFiles
from kohakuterrarium.llm.message import create_message

FILES = ("src/deep/bar.py", "src/other/bar.py", "my docs/设计 稿.md", "lib/Makefile")
DEEP = "src/deep/bar.py"
TREE = "src/\n├── deep/\n│   └── bar.py\n└── gone/\n    └── bar.py"


@pytest.fixture
def folder(tmp_path):
    for name in FILES:
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("x", encoding="utf-8")
    return tmp_path


def _known(folder, *texts):
    messages = [create_message("user", text) for text in texts]
    return KnownFiles(lambda: messages, lambda: folder)


@pytest.mark.parametrize(
    "seen, task, expected",
    [
        (DEEP, "Fix bar.py.", f"bar.py = {DEEP}"),
        (DEEP, "Fix deep/bar.py:12", f"deep/bar.py = {DEEP}"),
        (DEEP, "修改bar.py的函数", f"bar.py = {DEEP}"),
        (f"{DEEP}:3: import x", "bar.py", f"bar.py = {DEEP}"),
        (".../ = src/\n.../deep/bar.py", "bar.py", f"bar.py = {DEEP}"),
        (TREE, "bar.py", f"bar.py = {DEEP}"),
        (
            f"{DEEP}\nsrc/other/bar.py",
            "bar.py",
            f"bar.py = src/other/bar.py or {DEEP}",
        ),
        ("my docs/设计 稿.md", "改设计 稿.md", "设计 稿.md = my docs/设计 稿.md"),
        ("lib/Makefile", "the Makefile target", "Makefile = lib/Makefile"),
        # Right as written, another file, no file, or nothing known.
        (DEEP, f"Fix {DEEP}", ""),
        ("my docs/设计 稿.md", "改 my docs/设计 稿.md 里", ""),
        (DEEP, "write lib/bar.py", ""),
        (DEEP, "foobar.py, bar.pyc and https://x.y/bar.py", ""),
        ("src/gone/bar.py", "bar.py", ""),
        ("hello", "bar.py", ""),
    ],
)
def test_task_note_names_only_what_is_known_and_unclear(folder, seen, task, expected):
    note = task_note(task, _known(folder, seen))
    assert note == (f"[Known files with these names: {expected}]" if expected else "")


@pytest.mark.skipif(os.name != "nt", reason="names ignore case on Windows")
def test_windows_spellings(folder):
    known = _known(folder, f"{folder}\\src\\deep\\bar.py:3: x")
    assert (
        task_note("BAR.py", known) == f"[Known files with these names: BAR.py = {DEEP}]"
    )
    assert f"deep\\bar.py = {DEEP}" in task_note("see `deep\\bar.py`", known)


def test_message_to_another_machine_says_whose_files_they_are(folder):
    known = _known(folder, DEEP)
    source = SimpleNamespace(name="ann", agent=SimpleNamespace(known_files=known))
    path = (folder / DEEP).as_posix()
    for written in ("bar.py", DEEP):
        assert message_note(source, f"fix {written}", machine="gpu") == (
            "[ann is on another machine, gpu. Files there: " f"{written} = {path}]"
        )
    assert path in message_note(source, f"fix {path}", machine="gpu")
    assert message_note(source, "hello there", machine="gpu") == ""


def test_messages_that_are_gone_stay_known_and_the_record_stays_bounded(folder):
    messages = [create_message("user", f"{DEEP}\nsrc/other/bar.py")]
    known = KnownFiles(lambda: messages, lambda: folder)
    known.read()
    messages[:] = [create_message("user", " ".join(f"a/{n}.py" for n in range(3990)))]
    assert len(known.with_name("bar.py")) == 2
    messages[:] = [create_message("user", " ".join(f"b/{n}.py" for n in range(5000)))]
    assert known.with_name("bar.py") == []
    assert len(known.names()) == 4000
