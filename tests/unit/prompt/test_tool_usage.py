"""What a tool's document says beside its schema."""

from kohakuterrarium.prompt.tool_usage import below_heading, beside_schema

DOC = """# probe

## Arguments

| Arg | Type | Req | Description |
| --- | --- | --- | --- |
| path | string | yes | Which file |
| deep | boolean | no | Below it too |

## Behavior

- It reads.
"""


def test_an_argument_is_explained_once_and_none_is_lost():
    bare = {"type": "string"}
    told = {"type": "string", "description": "Which file"}
    said = beside_schema(DOC, {"properties": {"path": told, "deep": bare}})
    assert "Below it too" in said and "Which file" not in said
    said = beside_schema(DOC, {"properties": {"path": told, "deep": told}})
    assert "Arguments" not in said and "| ---" not in said and "- It reads." in said


def test_code_in_a_document_keeps_its_hashes():
    said = below_heading("# probe\n\n```sh\n# a comment\n```\n")
    assert said == "### probe\n\n```sh\n# a comment\n```\n"
