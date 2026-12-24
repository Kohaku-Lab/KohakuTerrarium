"""The text commands: what they take from their line, and answers a turn seldom gets."""

import asyncio
from types import SimpleNamespace

import pytest

from kohakuterrarium.commands.base import parse_command_args
from kohakuterrarium.commands.read import InfoCommand, ReadCommand, WaitCommand
from kohakuterrarium.core.jobs.job import (
    JobResult,
    JobState,
    JobStatus,
    JobStore,
    JobType,
)
from kohakuterrarium.modules.tool.base import ToolInfo
from kohakuterrarium.skills import Skill, SkillRegistry


@pytest.mark.parametrize(
    "line, parsed",
    [
        ("", ("", {})),
        ("job --lines 50 --offset 10", ("job", {"lines": "50", "offset": "10"})),
        ("--all --lines 2", ("", {"all": "true", "lines": "2"})),
        ("job -n 5 -v", ("job", {"n": "5", "v": "true"})),
        ("first second --lines 2", ("first", {"lines": "2"})),
    ],
)
def test_a_line_is_one_name_and_options(line, parsed):
    assert parse_command_args(line) == parsed


def _change(store, state, **result):
    """Bring the job ``j`` into ``state``, with a result when one is given."""
    store.register(JobStatus("j", JobType.TOOL, "tool", state))
    if result:
        store.store_result(JobResult("j", **result))


@pytest.fixture
def jobs():
    """What a command sees of a store with the running job ``j``."""
    store = JobStore()
    _change(store, JobState.RUNNING)
    return SimpleNamespace(job_store=store, get_job_result=store.get_result)


ENDS = [
    (JobState.DONE, {"output": "at last"}, "## j - DONE\nat last"),
    (JobState.DONE, {}, "## j - DONE (no output)"),
    (JobState.ERROR, {"output": "", "error": "broke"}, "## j - ERROR\nbroke"),
]


class TestWait:
    @pytest.mark.parametrize("before", [True, False], ids=["ended", "ends meanwhile"])
    @pytest.mark.parametrize("state, result, answer", ENDS, ids=["done", "no", "error"])
    async def test_it_answers_how_the_job_ended(
        self, jobs, monkeypatch, before, state, result, answer
    ):
        async def ends(seconds):
            _change(jobs.job_store, state, **result)

        monkeypatch.setattr(asyncio, "sleep", ends)
        if before:
            await ends(0)
        said = await WaitCommand().execute("j", context=jobs)
        assert (said.content, said.error) == (answer, None)

    async def test_it_does_not_wait_longer_than_asked(self, jobs, monkeypatch):
        waited = []

        async def nap(seconds):
            waited.append(seconds)

        monkeypatch.setattr(asyncio, "sleep", nap)
        said = await WaitCommand().execute("j --timeout 5", context=jobs)
        assert "TIMEOUT" in said.content and sum(waited) == 5

    async def test_a_cancelled_wait_says_so(self, jobs):
        waiting = asyncio.create_task(WaitCommand().execute("j", context=jobs))
        await asyncio.sleep(0)
        waiting.cancel()
        assert (await waiting).content == "## j - CANCELLED"


async def test_a_failed_job_shows_what_it_had_printed(jobs):
    _change(jobs.job_store, JobState.ERROR, output="partial", error="disk full")
    said = await ReadCommand().execute("j", context=jobs)
    assert "Error: disk full" in said.content and "partial" in said.content


async def test_a_result_that_cannot_be_asked_for_is_read_from_the_store(jobs):
    def broken(job_id):
        raise RuntimeError("no answer")

    _change(jobs.job_store, JobState.DONE, output="kept")
    jobs.get_job_result = broken
    assert "kept" in (await ReadCommand().execute("j", context=jobs)).content


class _Documented:
    def get_full_documentation(self):
        return "OF THE TOOL"


@pytest.mark.parametrize(
    "tool, written, answer",
    [
        (_Documented(), "REGISTERED", "OF THE TOOL"),
        (None, "REGISTERED", "REGISTERED"),
        (None, "", "# moss\n\nGrows."),
    ],
    ids=["the tool itself", "its registration", "its description"],
)
async def test_the_fullest_document_of_a_tool_is_shown(tool, written, answer):
    info = ToolInfo("moss", "Grows.", documentation=written)
    context = SimpleNamespace(
        get_tool_info=lambda name: info, get_tool=lambda name: tool
    )
    assert (await InfoCommand().execute("moss", context=context)).content == answer


async def test_a_sub_agent_is_described_by_the_file_of_the_creature_first(tmp_path):
    context = SimpleNamespace(
        agent_path=str(tmp_path), get_subagent_info=lambda name: "REGISTERED"
    )
    assert (await InfoCommand().execute("fern", context=context)).content == (
        "REGISTERED"
    )
    folder = tmp_path / "prompts" / "subagents"
    folder.mkdir(parents=True)
    (folder / "fern.md").write_text(
        "---\nname: fern\ntags: [green, wet]\n---\nOF THE CREATURE", encoding="utf-8"
    )
    assert (await InfoCommand().execute("fern", context=context)).content == (
        "Tags: green, wet\n\nOF THE CREATURE"
    )


@pytest.mark.parametrize(
    "place",
    [
        lambda skills: {"skills_registry": skills},
        lambda skills: {"agent": SimpleNamespace(skills=skills)},
        lambda skills: {"controller": SimpleNamespace(skills_registry=skills)},
        lambda skills: {
            "controller": SimpleNamespace(_agent=SimpleNamespace(skills=skills))
        },
        lambda skills: {"session": SimpleNamespace(extra={"skills_registry": skills})},
    ],
    ids=["context", "agent", "controller", "agent of the controller", "session"],
)
async def test_a_skill_is_found_wherever_the_caller_keeps_its_skills(place):
    skills = SkillRegistry()
    context = SimpleNamespace(**place(skills))
    missing = await InfoCommand().execute("deploy", context=context)
    assert missing.error == "Not found: deploy"
    skills.add(Skill(name="deploy", description="", body="STEP 1", origin="user"))
    said = await InfoCommand().execute("deploy", context=context)
    assert said.content == "--- Skill: deploy ---\nOrigin: user\n\nSTEP 1"
