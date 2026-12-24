"""The conversation of a resumed session, written above the prompt."""

from types import SimpleNamespace

from kohakuterrarium.builtins.cli_rich.commit import ScrollbackCommitter, SessionReplay


def test_what_was_said_and_how_a_turn_failed_is_written_as_text(capsys):
    app = SimpleNamespace(app=None, _terminal_width=lambda: 80)
    app.committer = ScrollbackCommitter(app)
    SessionReplay(app).replay(
        [
            {
                "type": "user_input",
                "content": [{"text": "hello from web", "type": "text"}],
            },
            {"type": "text", "content": "trying"},
            {
                "type": "processing_error",
                "error_type": "Stopped",
                "error": "refused [b]10[/red] times",
            },
            {"type": "processing_end"},
            {"type": "user_input", "content": "plain text"},
        ]
    )
    out = capsys.readouterr().out
    order = [
        "hello from web",
        "trying",
        "Stopped:",
        "refused [b]10[/red] times",
        "plain text",
    ]
    assert [out.index(text) for text in order] == sorted(map(out.index, order))
    assert "'type'" not in out
