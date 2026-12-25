"""What the plain terminal output writes."""

from kohakuterrarium.builtins.outputs import stdout
from kohakuterrarium.builtins.outputs.stdout import StdoutOutput
from kohakuterrarium.modules.output.event import OutputEvent


async def test_the_history_of_a_resumed_session_is_text(capsys):
    await StdoutOutput().on_resume(
        [
            {
                "type": "user_input",
                "content": [{"text": "hello from web", "type": "text"}],
            },
            {"type": "text", "content": "answer"},
            {"type": "user_input", "content": "plain"},
        ]
    )
    out = capsys.readouterr().out
    assert "you: hello from web" in out and "you: plain" in out and "answer" in out
    assert "'type'" not in out


async def test_a_side_answer_does_not_begin_the_running_one_again(capsys):
    output = StdoutOutput(prefix="Assistant: ")
    await output.write_stream("parent before")
    output.on_activity_with_metadata(
        "btw_result", "side answer", {"job_id": "side-1", "audience": "user"}
    )
    await output.write_stream("parent after")
    assert capsys.readouterr().out == (
        "Assistant: parent before\n[btw side-1 · side conversation]\n"
        "side answer\n[/btw]\nparent after"
    )
    output.on_activity_with_metadata("tool_start", "ignored", {})
    assert capsys.readouterr().out == ""


async def test_a_question_is_written_where_somebody_types(monkeypatch, capsys):
    options = [{"id": "1", "label": "Three tries"}, {"id": "2", "label": "In a file"}]
    asked = OutputEvent(
        type="card",
        interactive=True,
        payload={"question_id": "q_1", "title": "Which way?", "options": options},
    )
    output = StdoutOutput()
    for somebody in (True, False):
        monkeypatch.setattr(stdout, "is_terminal", lambda _stream: somebody)
        await output.emit(asked)
        shown = capsys.readouterr().out
        assert ("Which way?" in shown and "Three tries" in shown) is somebody
