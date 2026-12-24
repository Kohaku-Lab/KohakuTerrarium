"""What a request body may hold, where the form itself decides it."""

import pytest
from pydantic import ValidationError

from kohakuterrarium.api.schemas import CreatureAdd, ForkMutationPayload, MessageEdit

PARTS = [
    {
        "type": "image_url",
        "image_url": {"url": "data:image/png;base64,aaa", "vendor": "keep"},
        "meta": {"source_name": "a.png"},
    },
    {"type": "text", "text": "", "vendor": {"id": 2}},
    {
        "type": "file",
        "file": {"name": "note.txt", "content": "bytes", "is_inline": True},
    },
]


def test_an_edited_message_keeps_its_parts_in_order_and_what_kt_does_not_know():
    edit = MessageEdit(content=PARTS, request_id="request")
    assert edit.model_dump(exclude_unset=True)["content"] == PARTS


@pytest.mark.parametrize(
    "form, body",
    [
        (MessageEdit, {"content": [{"type": "vendor_part", "payload": {"id": 1}}]}),
        (CreatureAdd, {"name": "bob"}),
        (CreatureAdd, {"name": "bob", "config_path": "/p", "config_yaml": "a: 1"}),
        (ForkMutationPayload, {"kind": "bogus"}),
    ],
)
def test_a_body_that_means_nothing_is_refused(form, body):
    with pytest.raises(ValidationError):
        form(**body)
