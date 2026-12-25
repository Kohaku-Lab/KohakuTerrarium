"""The trace of a start: one file for each process, and only when it is asked for."""

import importlib
import json
import os
import sys

import pytest

NAME = "kohakuterrarium.utils.process.startup_trace"


@pytest.fixture
def traced(monkeypatch, tmp_path):
    """Load the trace as a new process does; give it and a reader of its records."""
    path = tmp_path / "nested" / "startup.jsonl"

    def start(**environment):
        for name in ("TRACE", "RUN_ID", "ORIGIN_NS"):
            monkeypatch.delenv(f"KT_STARTUP_{name}", raising=False)
        for name, value in environment.items():
            monkeypatch.setenv(f"KT_STARTUP_{name}", value)
        monkeypatch.delitem(sys.modules, NAME, raising=False)
        return importlib.import_module(NAME)

    def records():
        shard = path.with_name(f"startup.{os.getpid()}.jsonl")
        return [json.loads(line) for line in shard.read_text().splitlines()]

    return start, path, records


def test_nothing_is_written_unasked(traced):
    start, path, _ = traced
    start().mark("parser_ready", surface="cli")
    assert not path.parent.exists()


def test_records_belong_to_a_run_and_a_process(traced):
    start, path, records = traced
    trace = start(TRACE=str(path), RUN_ID="run", ORIGIN_NS="1000000000")
    trace.mark("parser_ready", surface="cli", command="version")
    trace.mark("dispatch_selected", surface="cli")
    first, second = records()
    assert (first["event"], first["surface"], first["command"]) == (
        *("parser_ready", "cli"),
        "version",
    )
    assert second["event"] == "dispatch_selected"
    for record in (first, second):
        assert (record["run_id"], record["pid"]) == ("run", os.getpid())
        assert record["ppid"] == os.getppid() and record["startup_ms"] > 0
    for clock in ("elapsed_ms", "monotonic_ns", "wall_ns"):
        assert first[clock] <= second[clock]
    assert not path.exists()


def test_a_run_without_a_name_gets_one_for_its_children(traced):
    start, path, records = traced
    # what cannot be written as it is does not stop the start
    trace = start(TRACE=str(path), ORIGIN_NS="9" * 40)
    trace.mark("process_enter", metadata=object())
    [record] = records()
    assert record["run_id"] and os.environ["KT_STARTUP_RUN_ID"] == record["run_id"]
    assert record["metadata"].startswith("<object object at")
