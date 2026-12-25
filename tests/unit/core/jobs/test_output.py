"""Unit tests for :mod:`kohakuterrarium.core.jobs.output`."""

import pytest

import kohakuterrarium.core.jobs.output as output_module
from kohakuterrarium.core.jobs.job import (
    JobResult,
    JobState,
    JobStatus,
    JobStore,
    JobType,
)
from kohakuterrarium.core.jobs.output import job_output
from kohakuterrarium.utils.process import command_output


@pytest.fixture
def store():
    made = JobStore()
    made.register(JobStatus("j", JobType.TOOL, "bash", state=JobState.RUNNING))
    return made


@pytest.fixture
def written(store, tmp_path):
    """The job's file, as its command would write it."""
    path = tmp_path / "out.log"
    path.write_bytes(b"")
    store.get_status("j").output_file = path

    def write(data: bytes) -> None:
        with path.open("ab") as file:
            file.write(data)

    write.path = path
    return write


def test_an_unknown_job_has_no_output(store):
    assert job_output(store, "other") is None


def test_a_reader_gets_every_byte_once(store, written):
    written(b"one\n")
    first = job_output(store, "j")
    assert (first["text"], first["live"], first["running"]) == ("one\n", True, True)
    written(b"two\nthr")
    second = job_output(store, "j", first["cursor"])
    assert (second["text"], second["start"]) == ("two\nthr", first["cursor"])
    assert job_output(store, "j", second["cursor"])["text"] == ""


def test_a_character_written_in_two_parts_is_not_broken(store, written):
    whole = "琥珀".encode()
    written(whole[:4])
    first = job_output(store, "j")
    assert first["text"] == "琥"
    written(whole[4:])
    assert job_output(store, "j", first["cursor"])["text"] == "珀"


@pytest.mark.parametrize("console", ["", "cp437", "cp950"])
@pytest.mark.parametrize("before", ["", "one\n", "Größe "])
def test_half_a_character_at_the_very_end_is_shown_when_the_job_is_over(
    store, written, monkeypatch, console, before
):
    """In a console of any language; one that has every byte would read all as its own."""
    monkeypatch.setattr(command_output, "_CONSOLE", console)
    written(before.encode() + "琥珀".encode()[:4])
    store.update_status("j", state=JobState.DONE)
    assert job_output(store, "j")["text"] == f"{before}琥\ufffd"


@pytest.mark.parametrize("console, line", [("cp437", "Größe é"), ("cp950", "琥珀")])
def test_a_program_that_writes_as_its_console_is_read_so(
    store, written, monkeypatch, console, line
):
    monkeypatch.setattr(command_output, "_CONSOLE", console)
    written(f"{line}\n".encode(console) + line.encode())
    store.update_status("j", state=JobState.DONE)
    assert job_output(store, "j")["text"] == f"{line}\n{line}"


def test_only_the_last_lines_are_read(store, written, monkeypatch):
    monkeypatch.setattr(output_module, "LINES", 3)
    written(b"".join(b"line %d\n" % n for n in range(10)))
    assert job_output(store, "j")["text"] == "line 7\nline 8\nline 9\n"
    behind = job_output(store, "j", 0)
    assert behind["text"] == "line 7\nline 8\nline 9\n"
    assert behind["start"] > 0


def test_a_long_file_is_read_from_a_whole_line_near_its_end(
    store, written, monkeypatch
):
    monkeypatch.setattr(output_module, "READ_BYTES", 10)
    written(b"aaaaaaaa\nbbbb\ncc")
    assert job_output(store, "j")["text"] == "bbbb\ncc"
    # a cursor inside the part that is read loses nothing
    assert job_output(store, "j", 10)["text"] == "bbb\ncc"


def test_a_job_without_a_file_shows_its_result_when_it_ends(store):
    waiting = job_output(store, "j")
    assert (waiting["text"], waiting["live"], waiting["running"]) == ("", False, True)
    store.update_status("j", state=JobState.DONE)
    store.store_result(JobResult("j", output="結果"))
    done = job_output(store, "j", waiting["cursor"])
    assert (done["text"], done["running"], done["state"]) == ("結果", False, "done")
    assert job_output(store, "j", done["cursor"])["text"] == ""


def test_a_file_that_is_gone_leaves_the_result(store, written):
    written(b"raw")
    written.path.unlink()
    store.update_status("j", state=JobState.ERROR, error="failed")
    store.store_result(JobResult("j", output="kept", error="failed"))
    gone = job_output(store, "j")
    assert (gone["text"], gone["live"], gone["error"]) == ("kept", False, "failed")


@pytest.mark.parametrize("ended", [JobState.CANCELLED, JobState.DONE])
def test_what_a_stopped_job_wrote_goes_when_the_job_does(tmp_path, ended):
    store = JobStore(max_completed=1)
    paths = [tmp_path / name for name in "ab"]
    for path in paths:
        path.write_text("so far")
        store.register(JobStatus(path.name, JobType.TOOL, "bash", output_file=path))
        store.update_status(path.name, state=ended)
        store.store_result(JobResult(path.name))
    # the older one left the store; a finished job's file belongs to its result
    finished = ended is JobState.DONE
    assert [path.exists() for path in paths] == [finished, True]
    if not finished:
        assert job_output(store, "b")["text"] == "so far"
    store.discard_outputs()
    assert paths[1].exists() is finished
    if not finished:
        assert job_output(store, "b")["text"] == "", "gone, and no error"
