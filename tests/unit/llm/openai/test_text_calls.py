"""Calls that a model writes into its text, in the ways that open models write them."""

import json

import pytest

from kohakuterrarium.llm.openai.text_calls import TextCalls

READ = {
    "name": "read",
    "parameters": {
        "properties": {"path": {"type": "string"}, "limit": {"type": "integer"}}
    },
}
ONE = '{"name": "read", "arguments": {"path": "a.py"}}'
A = {"path": "a.py"}


@pytest.mark.parametrize("size", [1, 7, 1_000])
@pytest.mark.parametrize(
    ("text", "bare", "shown", "calls"),
    [
        (f"Now.\n<tool_call>\n{ONE}\n</tool_call>", False, "Now.\n", [A]),
        (f"<tool_call>{ONE}</tool_call>\n" * 2, False, "\n\n", [A, A]),
        (f"<tool_call>\n{ONE}", False, "", [A]),
        (f"<tool_call>\n{ONE[:-1]}", False, "", [A]),
        (
            "<tool_call>\n<function=read>\n<parameter=path>\na.py\n</parameter>\n"
            "<parameter=limit>\n5\n</parameter>\n</function>\n</tool_call>",
            False,
            "",
            [{"path": "a.py", "limit": 5}],
        ),
        (ONE.replace("arguments", "parameters"), True, "", [A]),
        (f"```json\n{ONE}\n```", True, "", [A]),
        # Text that only looks like one stays text.
        (ONE, False, ONE, []),
        ('{"name": "Bob", "age": 3}', True, '{"name": "Bob", "age": 3}', []),
        ("```python\nprint(1)\n```", True, "```python\nprint(1)\n```", []),
        ("a <b> and <tool_", False, "a <b> and <tool_", []),
        ("<tool_call>?</tool_call>", True, "<tool_call>?</tool_call>", []),
    ],
)
def test_calls_are_taken_out_of_the_text(text, bare, shown, calls, size):
    reader = TextCalls([{"type": "function", "function": READ}], bare=bare)
    pieces = [text[at : at + size] for at in range(0, len(text), size)]
    said = "".join([*map(reader.feed, pieces), reader.rest()])
    assert said == shown
    assert [json.loads(call["arguments"]) for call in reader.calls] == calls
    assert len({call["id"] for call in reader.calls}) == len(calls)
