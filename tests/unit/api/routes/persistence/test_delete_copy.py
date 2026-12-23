"""Deleting the saved copy of a session that a worker ran."""

from types import SimpleNamespace

from kohakuterrarium.api.routes.persistence.saved import _release_copy
from kohakuterrarium.session.sync import SessionMirrorWriter


def _service(tmp_path, *running):
    node = SimpleNamespace(
        register_app_extension=lambda *_args: None,
        unregister_app_extension=lambda *_args: None,
    )
    return SimpleNamespace(
        mirror=SessionMirrorWriter(node, tmp_path),
        _remotes={"w1": object()},
        _creature_name_cache={one: {(one, "w1", f"c-{one}")} for one in running},
    )


def test_the_copy_is_closed_only_when_no_worker_runs_the_session(tmp_path):
    service = _service(tmp_path, "runs")
    try:
        ended = service.mirror.store_for("ended")
        runs = service.mirror.store_for("runs")
        for one in ("ended", "runs", "unknown"):
            _release_copy(service, one)
        (tmp_path / "ended.kohakutr").unlink()
        assert ended is not service.mirror.store_for("ended")
        assert runs is service.mirror.store_for("runs")
        _release_copy(SimpleNamespace(), "ended")
    finally:
        service.mirror.close()
