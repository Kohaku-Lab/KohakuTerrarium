"""Inspect and explicitly repair local image references before starting a session."""

import hashlib
import json
import warnings
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Literal

from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.session.conversation.media import (
    MissingHistoryImage,
    inspect_history_images,
    replace_missing_images,
    unavailable_images,
)
from kohakuterrarium.session.output.checkpoint import verified_text_checkpoint
from kohakuterrarium.session.resume.count import RestoreCount
from kohakuterrarium.session.resume.open import open_store_with_migration
from kohakuterrarium.session.resume.resume import SavedConversation
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.utils.progress import ProgressSink

MissingImagesPolicy = Literal["ignore", "warn", "error"]


@dataclass(frozen=True)
class ResumeImageIssue:
    """An unavailable image reference in a resumed creature's history."""

    namespace: str
    image: MissingHistoryImage


@dataclass(frozen=True)
class ResumeImageReport:
    """Unavailable image references and an optional repair confirmation."""

    issues: tuple[ResumeImageIssue, ...]
    confirmation: str | None = None

    def summary(self) -> str:
        files = sum(issue.image.kind == "file" for issue in self.issues)
        repairable = sum(issue.image.repairable for issue in self.issues)
        total = len(self.issues)
        return (
            f"{total} unavailable historical image reference(s): {files} original "
            f"file(s), {total - files} session artifact(s); {repairable} replaceable."
        )

    def detail(self, *, max_examples: int = 5) -> dict:
        return {
            "code": "missing_resume_images",
            "message": self.summary(),
            "total": len(self.issues),
            "files": sum(issue.image.kind == "file" for issue in self.issues),
            "artifacts": sum(issue.image.kind == "artifact" for issue in self.issues),
            "repairable": sum(issue.image.repairable for issue in self.issues),
            "confirmation": self.confirmation,
            "examples": [
                {"namespace": issue.namespace, **asdict(issue.image)}
                for issue in self.issues[:max_examples]
            ],
        }


class MissingResumeImagesError(SessionNotResumableError):
    """Resume paused because historical local images are unavailable.

    ``detail`` is the report as plain data.
    """

    def __init__(self, report: ResumeImageReport) -> None:
        self.report = report
        self.detail = report.detail()
        super().__init__(report.summary())


class MissingResumeImagesWarning(UserWarning):
    """Unavailable image references were left unchanged during resume."""

    def __init__(self, report: ResumeImageReport) -> None:
        self.report = report
        super().__init__(report.summary())


@dataclass
class _HistoryRepair:
    namespace: str
    branch: dict
    compact_state: dict | None
    messages: list[dict]
    issues: list[MissingHistoryImage]
    watermark: int


def _namespaces(store: SessionStore) -> list[str]:
    meta = store.load_meta()
    manifest = meta.get("live_graph_manifest")
    if isinstance(manifest, dict):
        return [item["name"] for item in manifest["creatures"]]
    return list(meta.get("agents") or [])


def _inspect_store(
    store: SessionStore, progress: ProgressSink | None = None
) -> tuple[ResumeImageReport, list[_HistoryRepair], dict[str, SavedConversation]]:
    """Report unavailable images, how to repair them, and what was read for it."""
    issues = []
    plans = []
    read: dict[str, SavedConversation] = {}
    names = _namespaces(store)
    count = progress and RestoreCount(
        progress, {name: store.event_sequence(name) for name in names}
    )
    for namespace in names:
        if verified_text_checkpoint(store, namespace) is not None:
            continue
        saved = read[namespace] = SavedConversation(store, namespace, count)
        messages = saved.final_messages()
        if not unavailable_images(messages, session_path=store.path):
            continue
        # What may be replaced depends on turns a window leaves out.
        events, selected, prepared = saved.log, saved.selected, saved.prepared
        tip = max(selected, default=0)
        found = inspect_history_images(
            messages,
            events,
            selected,
            tip,
            session_path=store.path,
            include_completed_tip=True,
        )
        issues.extend(ResumeImageIssue(namespace, item) for item in found)
        if any(item.repairable for item in found):
            plans.append(
                _HistoryRepair(
                    namespace,
                    {
                        "turn_index": tip,
                        "branch_id": selected[tip],
                        "parent_branch_path": sorted(
                            (t, b) for t, b in selected.items() if 0 < t < tip
                        ),
                        "context_cutoff_event_id": (
                            prepared.get("context_cutoff_event_id", 0)
                            if prepared
                            else 0
                        ),
                    },
                    prepared.get("compact_state") if prepared else None,
                    messages,
                    found,
                    max(
                        (
                            event.get("event_id", 0)
                            for event in events
                            if type(event.get("event_id")) is int
                        ),
                        default=0,
                    ),
                )
            )
    token = None
    if plans:
        payload = json.dumps(
            [store.meta.get("conversation_id"), [asdict(plan) for plan in plans]],
            sort_keys=True,
        )
        token = hashlib.sha256(payload.encode()).hexdigest()[:24]
    return ResumeImageReport(tuple(issues), token), plans, read


def inspect_resume_images(path: str | Path) -> ResumeImageReport:
    """Inspect the saved live conversations without acquiring a writer."""
    store = SessionStore.open_readonly(resolve_resume_path(Path(path)))
    try:
        return _inspect_store(store)[0]
    finally:
        store.close()


def history_image_urls(path: str | Path) -> list[str]:
    """The pictures the saved live conversations name, each once."""
    store = SessionStore.open_readonly(resolve_resume_path(Path(path)))
    urls: dict[str, None] = {}
    try:
        for namespace in _namespaces(store):
            if verified_text_checkpoint(store, namespace) is not None:
                continue
            for message in SavedConversation(store, namespace).final_messages():
                urls.update(dict.fromkeys(_image_urls(message.get("content"))))
    finally:
        store.close()
    return list(urls)


def _image_urls(content: object) -> Iterator[str]:
    for part in content if isinstance(content, list) else ():
        if not isinstance(part, dict) or part.get("type") != "image_url":
            continue
        image = part.get("image_url")
        url = image.get("url") if isinstance(image, dict) else image
        if isinstance(url, str):
            yield url


def apply_resume_image_policy(
    source: SessionStore | str | Path,
    policy: MissingImagesPolicy,
    *,
    confirmation: str | None = None,
    progress: ProgressSink | None = None,
) -> dict[str, SavedConversation]:
    """Enforce resume policy, or persist a confirmed repair under the writer lock.

    Returns the conversations read from an open store on the way, by creature,
    for the resume that follows. ``progress`` hears how much of them is restored.
    """
    if policy not in ("ignore", "warn", "error"):
        raise ValueError("missing_images must be 'ignore', 'warn', or 'error'")
    if policy == "ignore" and confirmation is None:
        return {}
    if isinstance(source, SessionStore):
        return _apply_store_policy(source, policy, confirmation, progress)
    if confirmation is None:
        _handle_issues(inspect_resume_images(source), policy)
    else:
        store = open_store_with_migration(resolve_resume_path(source), writer_lock=True)
        try:
            _apply_store_policy(store, policy, confirmation)
        finally:
            store.close(update_status=False)
    return {}


def _apply_store_policy(
    store: SessionStore,
    policy: MissingImagesPolicy,
    confirmation: str | None,
    progress: ProgressSink | None = None,
) -> dict[str, SavedConversation]:
    report, plans, read = _inspect_store(store, progress)
    if not report.issues:
        return read
    if confirmation is None:
        _handle_issues(report, policy)
        return read
    if confirmation != report.confirmation or any(
        not issue.image.repairable for issue in report.issues
    ):
        raise MissingResumeImagesError(report)
    for plan in plans:
        store.save_branch_snapshot(
            plan.namespace,
            replace_missing_images(plan.messages, plan.issues),
            branch=plan.branch,
            watermark=plan.watermark,
            compact_state=plan.compact_state,
            preserve_other_paths=True,
        )
    store.flush()
    # The repair replaced what was read.
    return {}


def _handle_issues(report: ResumeImageReport, policy: MissingImagesPolicy) -> None:
    if report.issues:
        if policy == "error":
            raise MissingResumeImagesError(report)
        warnings.warn(MissingResumeImagesWarning(report), stacklevel=3)
