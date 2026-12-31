"""Which answers end in a tool call that came as plain text."""

import pytest

from kohakuterrarium.core.recovery.lost_call import ends_in_lost_call

JSON = '{"name": "read", "arguments": {"path": "a.txt"}}'


@pytest.mark.parametrize(
    "text",
    [
        "<#</｜DSML｜ parameter>\n</｜DSML｜ invoke>",
        '<｜DSML｜function_calls>\n<｜DSML｜invoke name="bash">\n'
        '<｜DSML｜parameter name="command" string="true">ls -la /tmp',
        "<｜tool▁calls▁begin｜><｜tool▁call▁begin｜>function<｜tool▁sep｜>read\n```json\n"
        '{"path": "a"}\n```<｜tool▁call▁end｜><｜tool▁calls▁end｜>',
        f"<tool_call>\n{JSON}\n</tool_call>",
        f"Let me read it.<tool_call>{JSON}</tool_call>",
        f"I read it now.\n\n<tool_call>\n{JSON}",
        "<tool_call>\n<function=bash>\n<parameter=command>\nls\n</parameter>\n</function>",
        "<tool_call>read\n<arg_key>path</arg_key>\n<arg_value>a.txt</arg_value>",
        "<|tool_calls_section_begin|><|tool_call_begin|>functions.read:0"
        '<|tool_call_argument_begin|>{"path": "a.txt"}<|tool_call_end|>',
        '<minimax:tool_call>\n<invoke name="read">\n<parameter name="path">a</parameter>'
        "\n</invoke>\n</minimax:tool_call>",
        '<invoke name="write">\n<parameter name="content"># T\n```sh\nls\n```\nEnd',
        '[TOOL_CALLS]read{"path": "a.txt"}',
        "Next step.\n</tool_call>",
    ],
)
def test_a_call_in_the_marks_of_a_model_is_lost(text):
    assert ends_in_lost_call(text)


@pytest.mark.parametrize(
    "text",
    [
        "",
        "All done.",
        "Use `<tool_call>` before the JSON and `</tool_call>`",
        f"A call looks like this:\n```\n<tool_call>\n{JSON}\n</tool_call>\n```",
        f"A call looks like this:\n~~~xml\n<tool_call>\n{JSON}\n</tool_call>",
        f"> <tool_call>{JSON}</tool_call>",
        f"    <tool_call>\n    {JSON}\n    </tool_call>",
        "The model writes ｜DSML｜ before each tag.",
        "Qwen closes a call with </tool_call>",
        "<tool_call> is the tag that opens a call, and Qwen writes it.",
        "It begins with\n<tool_call>\nand then the JSON follows.",
        f"<tool_call>\n{JSON}\n</tool_call>\nThis is what the server gets.",
        "The marks <｜DSML｜invoke> and </｜DSML｜invoke> come from DeepSeek.",
        '<config>\n<parameter name="a">1</parameter>\n</config>',
        "<function>\n<parameter>x</parameter>\n</function>",
        "Compare a < b and List<function>",
    ],
)
def test_an_answer_that_shows_or_names_marks_is_whole(text):
    assert not ends_in_lost_call(text)
