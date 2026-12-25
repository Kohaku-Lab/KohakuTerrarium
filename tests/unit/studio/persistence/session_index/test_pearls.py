"""Unit tests for ``session_index.pearls``: the pearls of many sessions."""

import pytest

from kohakuterrarium.session.pearls.record import new_version
from kohakuterrarium.session.pearls.words import read_words
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.studio.persistence.session_index.pearls import (
    collect as pearls_mod,
)
from kohakuterrarium.studio.persistence.session_index.joined import JoinedIndex
from kohakuterrarium.studio.persistence.session_index.pearls.collect import (
    collect_pearls,
)
from kohakuterrarium.studio.persistence.session_index.pearls import texts as texts_mod
from kohakuterrarium.studio.persistence.session_index.pearls.mark import mark_of_pearls
from kohakuterrarium.studio.persistence.session_index.pearls.search import (
    search_pearls,
)
from kohakuterrarium.studio.persistence.session_index.reconcile import reconcile
from kohakuterrarium.studio.persistence.session_index.store import SessionIndex


@pytest.fixture
def shelf(tmp_path, monkeypatch):
    """A session folder with its index, and the names of the files that were read."""
    index = SessionIndex(tmp_path / ".kt-index.kvault")
    read = []
    real = pearls_mod.pearls_of_file

    def counted(path):
        read.append(path.stem)
        return real(path)

    monkeypatch.setattr(pearls_mod, "pearls_of_file", counted)
    texts = []

    def counted_text(folder, kind, artifact):
        texts.append(artifact)
        return read_words(folder, kind, artifact)

    monkeypatch.setattr(texts_mod, "read_words", counted_text)

    class Folder:
        reads = read
        text_reads = texts

        def keep(self, name, title, active, folder=tmp_path, sent=True, text=""):
            folder.mkdir(exist_ok=True)
            store = SessionStore(folder / f"{name}.kohakutr")
            if not store.load_meta().get("session_id"):
                store.init_meta(name, "agent", "", str(tmp_path), ["alice"])
            rel = f"pearls/docs/{title}.md"
            if sent:
                store.write_artifact(rel, (text or title).encode())
            version = new_version(
                f"p-{name}", "doc", title, rel, media_type="text/markdown"
            )
            store.append_event("alice", "pearl_version", version, turn_index=1)
            store.meta["last_active"] = active
            store.close(update_status=False)

        def titles(self, seconds=60.0):
            read.clear()
            reconcile(index, tmp_path)
            found = collect_pearls(JoinedIndex((index, None)), seconds=seconds)
            assert set(found.sessions) == {one["session"] for one in found.pearls}
            return [one["title"] for one in found.pearls], found.unread

        def search(self, words, seconds=60.0):
            read.clear()
            texts.clear()
            reconcile(index, tmp_path)
            found = search_pearls(
                JoinedIndex((index, None)),
                seconds=seconds,
                search=words,
                title_only=False,
                kind=None,
                project=None,
                limit=60,
                offset=0,
                user_id=None,
            )
            return [one["title"] for one in found["pearls"]], found["unread"]

        def remove(self, name):
            (tmp_path / f"{name}.kohakutr").unlink()

    folder = Folder()
    folder.index, folder.folder = index, tmp_path
    yield folder
    index.close()


def test_a_file_is_read_once_per_change_and_leaves_with_its_session(shelf):
    shelf.keep("a", "One", "2026-01-01")
    shelf.keep("b", "Two", "2026-01-02")
    assert shelf.titles() == (["Two", "One"], 0)
    assert shelf.reads == ["b", "a"]
    assert shelf.titles() == (["Two", "One"], 0)
    assert shelf.reads == []

    shelf.keep("a", "One again", "2026-01-03")
    assert shelf.titles() == (["One again", "Two"], 0)
    assert shelf.reads == ["a"]

    shelf.remove("a")
    assert shelf.titles() == (["Two"], 0)
    assert shelf.index.known_pearls("a.kohakutr") is None


def test_only_files_with_news_are_looked_at_for_the_mark(shelf):
    def mark(*written):
        return mark_of_pearls(shelf.index, written, 60.0)

    shelf.keep("a", "One", "2026-01-01")
    shelf.titles()
    first = mark()
    assert mark() == mark() == first

    # The copy of what another machine runs has no row that tells.
    shelf.keep("a", "One again", "2026-01-01")
    assert mark() == first
    second = mark("a.kohakutr")
    assert second != first
    assert mark() == second

    # A row that came before its file is looked at once more.
    shelf.keep("a", "Another", "2026-01-02")
    reconcile(shelf.index, shelf.folder)
    third = mark()
    shelf.keep("a", "Another still", "2026-01-02")
    assert mark() not in (second, third)
    shelf.remove("a")
    reconcile(shelf.index, shelf.folder)
    assert mark() not in (first, second, third)


def test_a_text_is_read_once_and_leaves_with_its_pearl(shelf):
    shelf.keep("a", "One", "2026-01-01", text="a wren")
    shelf.keep("b", "Two", "2026-01-02", text="a crow")
    assert shelf.search("wren") == (["One"], 0)
    assert (shelf.reads, len(shelf.text_reads)) == (["b", "a"], 2)
    assert shelf.search("crow") == (["Two"], 0)
    assert (shelf.reads, shelf.text_reads) == ([], [])

    shelf.keep("a", "One again", "2026-01-03", text="a robin")
    assert shelf.search("wren") == ([], 0)
    assert (shelf.reads, len(shelf.text_reads)) == (["a"], 1)
    kept = shelf.index.pearl_texts("a.kohakutr")["texts"]
    assert [text for text, _ in kept.values()] == ["a robin"]
    shelf.remove("a")
    assert shelf.search("robin") == ([], 0)
    assert shelf.index.pearl_texts("a.kohakutr") is None


def test_each_search_gets_further_until_every_text_is_read(shelf):
    for day, name in enumerate("abc", start=1):
        shelf.keep(name, name.upper(), f"2026-01-0{day}", text="a wren")
    left = [shelf.search("wren", seconds=0)[1]]
    while left[-1]:
        left.append(shelf.search("wren", seconds=0)[1])
        assert left[-1] < left[-2]
    assert shelf.search("wren") == (["C", "B", "A"], 0)


def test_sessions_of_other_machines_are_there_before_their_files_are(shelf, tmp_path):
    shelf.keep("here", "Here", "2026-01-01")
    shelf.keep("there", "There", "2026-01-02", tmp_path / "mirror", sent=False)
    assert shelf.titles() == (["There", "Here"], 0)


def test_asking_again_goes_on_with_what_did_not_fit(shelf):
    for day, name in enumerate("abc", start=1):
        shelf.keep(name, name.upper(), f"2026-01-0{day}")
    seen = [shelf.titles(seconds=0) for _ in range(4)]
    assert [unread for _, unread in seen] == [2, 1, 0, 0]
    assert [sorted(titles) for titles, _ in seen] == [
        ["C"],
        ["B", "C"],
        ["A", "B", "C"],
        ["A", "B", "C"],
    ]


def test_a_session_that_always_changes_does_not_hold_up_the_others(shelf):
    shelf.keep("live", "0", "2026-01-09")
    assert shelf.titles() == (["0"], 0)
    for day, name in enumerate("ab", start=1):
        shelf.keep(name, name.upper(), f"2026-01-0{day}")
    reads = []
    for turn in range(1, 4):
        shelf.keep("live", str(turn), "2026-01-09")
        shelf.titles(seconds=0)
        reads += shelf.reads
    assert reads == ["b", "a", "live"]


def test_an_unreadable_file_keeps_its_known_pearls_and_is_tried_again(
    shelf, monkeypatch
):
    shelf.keep("a", "One", "2026-01-01")
    assert shelf.titles() == (["One"], 0)
    shelf.keep("a", "Two", "2026-01-02")
    counted = pearls_mod.pearls_of_file

    def broken(path):
        shelf.reads.append(path.stem)
        raise OSError("busy")

    monkeypatch.setattr(pearls_mod, "pearls_of_file", broken)
    assert (shelf.titles(), shelf.reads) == ((["One"], 0), ["a"])
    assert (shelf.titles(), shelf.reads) == ((["One"], 0), [])
    monkeypatch.setattr(pearls_mod, "pearls_of_file", counted)
    monkeypatch.setattr(pearls_mod, "RETRY_SECONDS", 0)
    later = pearls_mod.time.time() + 601
    monkeypatch.setattr(pearls_mod.time, "time", lambda: later)
    assert shelf.titles() == (["Two"], 0)


def test_rows_kept_by_an_older_version_wait_until_their_file_is_read_again(shelf):
    shelf.keep("a", "One", "2026-01-01")
    shelf.keep("b", "Two", "2026-01-02")
    shelf.search("")
    for name in ("a", "b"):
        record = shelf.index.known_pearls(f"{name}.kohakutr")
        for pearl in record["pearls"]:
            del pearl["same_as"]
        record["stamp"][0] -= 1
        shelf.index.keep_pearls(f"{name}.kohakutr", record)

    assert shelf.search("", seconds=0) == (["Two"], 1)
    assert shelf.search("", seconds=0) == (["Two", "One"], 0)
