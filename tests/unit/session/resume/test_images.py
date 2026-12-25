"""Resume image reporting, policy, and branch-local snapshot repair."""

import warnings

import pytest

from kohakuterrarium.session.conversation.continuation import persist_branch_view
from kohakuterrarium.session.resume.async_flow import resume_agent_async
from kohakuterrarium.session.resume.images import (
    MissingResumeImagesError,
    MissingResumeImagesWarning,
    apply_resume_image_policy,
    inspect_resume_images,
)
from kohakuterrarium.session.resume.resume import SavedConversation
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.testing.llm import ScriptedLLM


def image_part(url):
    return {"type": "image_url", "image_url": {"url": url}}


def write_turn(store, content, turn=1, *, complete=True):
    store.append_event(
        "alice",
        "user_message",
        {"content": content},
        turn_index=turn,
        branch_id=1,
        parent_branch_path=[(previous, 1) for previous in range(1, turn)],
    )
    store.append_event("alice", "processing_start", {}, turn_index=turn, branch_id=1)
    if complete:
        store.append_event("alice", "processing_end", {}, turn_index=turn, branch_id=1)


@pytest.fixture
def saved(tmp_path):
    path = tmp_path / "photos.kohakutr"
    original = tmp_path / "gone.png"
    urls = [original.as_uri(), "/api/sessions/photos/artifacts/tool_outputs/gone.png"]
    store = SessionStore(path)
    try:
        store.init_meta("photos", "agent", "", str(tmp_path), ["alice"])
        write_turn(store, [image_part(url) for url in urls])
    finally:
        store.close(update_status=False)
    return path, original


def told(warned):
    """The reports of missing images among all warnings of the time."""
    return [
        w.message.report for w in warned if w.category is MissingResumeImagesWarning
    ]


def test_preview_and_policies_do_not_replace_history(saved):
    path, _ = saved
    report = inspect_resume_images(path)
    assert report.detail()["files"] == 1
    assert report.detail()["artifacts"] == 1
    assert report.detail()["repairable"] == 2
    assert report.confirmation
    with pytest.raises(MissingResumeImagesError) as rejected:
        apply_resume_image_policy(path, "error")
    assert rejected.value.report == report
    with pytest.warns(MissingResumeImagesWarning) as warned:
        apply_resume_image_policy(path, "warn")
    assert told(warned) == [report]
    with warnings.catch_warnings(record=True) as caught:
        apply_resume_image_policy(path, "ignore")
    assert told(caught) == []
    assert inspect_resume_images(path) == report


def test_confirm_rechecks_and_saves_only_replacements(saved):
    path, original = saved
    old_report = inspect_resume_images(path)
    original.write_bytes(b"restored")
    with pytest.raises(MissingResumeImagesError) as stale:
        apply_resume_image_policy(path, "error", confirmation=old_report.confirmation)
    assert stale.value.report.detail()["artifacts"] == 1
    assert stale.value.report.confirmation != old_report.confirmation
    apply_resume_image_policy(
        path, "error", confirmation=stale.value.report.confirmation
    )
    assert not inspect_resume_images(path).issues
    store = SessionStore.open_readonly(path)
    try:
        messages = store.load_conversation("alice")
        assert messages[0]["content"][0] == image_part(original.as_uri())
        assert "Historical image unavailable" in messages[0]["content"][1]["text"]
        assert store.get_events("alice")[0]["content"][1]["type"] == "image_url"
    finally:
        store.close()


def test_repair_checkpoint_write_preserves_its_descendant(saved):
    path, _ = saved
    descendant = [{"role": "assistant", "content": "Only in the descendant snapshot"}]
    store = SessionStore(path)
    try:
        write_turn(store, "later", 2)
        store.save_branch_snapshot(
            "alice",
            descendant,
            branch={"turn_index": 2, "branch_id": 1, "parent_branch_path": [(1, 1)]},
            watermark=store.max_event_id("alice"),
        )
        store.save_branch_snapshot(
            "alice",
            [{"role": "assistant", "content": "Repaired ancestor"}],
            branch={"turn_index": 1, "branch_id": 1, "parent_branch_path": []},
            watermark=store.max_event_id("alice"),
            preserve_other_paths=True,
        )
    finally:
        store.close(update_status=False)
    store = SessionStore.open_readonly(path)
    try:
        assert (
            store.load_branch_snapshot("alice", {1: 1, 2: 1})["messages"] == descendant
        )
        assert store.load_branch_snapshot("alice", {1: 1})["messages"] == [
            {"role": "assistant", "content": "Repaired ancestor"}
        ]
    finally:
        store.close()


def test_restored_files_make_confirmation_a_noop(saved):
    path, original = saved
    report = inspect_resume_images(path)
    original.write_bytes(b"restored")
    artifact = path.with_suffix(".artifacts") / "tool_outputs" / "gone.png"
    artifact.parent.mkdir(parents=True)
    artifact.write_bytes(b"restored")
    apply_resume_image_policy(path, "error", confirmation=report.confirmation)
    assert not inspect_resume_images(path).issues
    store = SessionStore.open_readonly(path)
    try:
        assert store.load_conversation("alice") is None
    finally:
        store.close()


def test_unfinished_turn_is_reported_but_protected(saved, tmp_path):
    path, _ = saved
    store = SessionStore(path)
    try:
        write_turn(
            store, [image_part((tmp_path / "pending.png").as_uri())], 2, complete=False
        )
    finally:
        store.close(update_status=False)
    report = inspect_resume_images(path)
    assert report.detail()["total"] == 3
    assert report.detail()["repairable"] == 2
    assert not report.issues[-1].image.repairable
    with pytest.raises(MissingResumeImagesError):
        apply_resume_image_policy(path, "error", confirmation=report.confirmation)
    assert inspect_resume_images(path) == report


@pytest.fixture
def resumable(saved, tmp_path):
    """The saved session with a creature to rebuild, a second turn and one image."""
    path, original = saved
    config = tmp_path / "creature"
    config.mkdir()
    (config / "config.yaml").write_text(
        "name: alice\nsystem_prompt: test\ninput: {type: none}\n"
        "output: {type: stdout}\n"
    )
    (path.with_suffix(".artifacts") / "tool_outputs").mkdir(parents=True)
    (path.with_suffix(".artifacts") / "tool_outputs" / "gone.png").write_bytes(b"there")
    store = SessionStore(path)
    try:
        store.meta["config_path"] = str(config)
        write_turn(store, "later", 2)
    finally:
        store.close(update_status=False)
    return path, original


def count_log_reads(monkeypatch):
    reads = []
    whole = SessionStore.get_events

    def counted(self, agent, since_event_id=None):
        reads.append(agent)
        return whole(self, agent, since_event_id)

    monkeypatch.setattr(SessionStore, "get_events", counted)
    return reads


async def resumed_parts(path, **kwargs):
    """The image turn's parts, as the resumed creature has them."""
    agent, store = await resume_agent_async(path, llm=ScriptedLLM(["x"]), **kwargs)
    try:
        messages = agent.controller.conversation.to_messages()
        assert [m["content"] for m in messages if m["role"] == "user"][1:] == ["later"]
        return next(m["content"] for m in messages if m["role"] == "user")
    finally:
        store.close(update_status=False)


@pytest.mark.parametrize("policy", ["ignore", "warn", "error"])
async def test_resume_reads_the_log_once(resumable, monkeypatch, policy):
    path, original = resumable
    original.write_bytes(b"there")
    reads = count_log_reads(monkeypatch)
    with warnings.catch_warnings():
        warnings.simplefilter("error", MissingResumeImagesWarning)
        parts = await resumed_parts(path, missing_images=policy)
    assert [part["type"] for part in parts] == ["image_url", "image_url"]
    assert reads == ["alice"]


async def test_a_missing_image_is_reported_by_the_one_read(resumable, monkeypatch):
    path, original = resumable
    expected = inspect_resume_images(path)
    assert [issue.image.url for issue in expected.issues] == [original.as_uri()]
    reads = count_log_reads(monkeypatch)
    with pytest.warns(MissingResumeImagesWarning) as warned:
        parts = await resumed_parts(path)
    assert told(warned) == [expected]
    assert parts[0] == image_part(original.as_uri())
    assert reads == ["alice"]
    reads.clear()
    with pytest.raises(MissingResumeImagesError) as refused:
        await resumed_parts(path, missing_images="error")
    assert refused.value.report == expected
    assert reads == ["alice"]


async def test_a_confirmed_repair_reaches_the_resumed_conversation(resumable):
    path, _ = resumable
    parts = await resumed_parts(
        path,
        missing_images="error",
        image_repair_confirmation=inspect_resume_images(path).confirmation,
    )
    assert "Historical image unavailable" in parts[0]["text"]
    assert parts[1]["type"] == "image_url"


@pytest.mark.parametrize("change", ["event", "view"])
def test_a_reading_is_dropped_once_the_store_moved_on(saved, change):
    store = SessionStore(saved[0])
    try:
        reading = SavedConversation(store, "alice")
        assert len(reading.final_messages()) == 1
        assert reading.is_current()
        if change == "event":
            write_turn(store, "later", 2)
        else:
            persist_branch_view(store, "alice", {1: 1})
        assert not reading.is_current()
    finally:
        store.close(update_status=False)
