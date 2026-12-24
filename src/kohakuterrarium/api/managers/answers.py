"""The answer of a user to a question of a Gems or of an agent outside KT."""

from typing import Any

from pydantic import BaseModel, Field


class AnswerBody(BaseModel):
    """What was pressed on a question, and what was typed or picked with it."""

    action: str
    values: dict[str, Any] = Field(default_factory=dict)
