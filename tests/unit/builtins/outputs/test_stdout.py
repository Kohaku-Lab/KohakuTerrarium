"""What the plain terminal output writes."""

from kohakuterrarium.builtins.outputs.stdout import StdoutOutput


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
    assert "You: hello from web" in out and "You: plain" in out and "answer" in out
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
