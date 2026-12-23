import asyncio

from kohakuterrarium.core.events import TriggerEvent, create_user_input_event
from kohakuterrarium.modules.input.base import BaseInputModule
from kohakuterrarium.modules.output.base import BaseOutputModule


class ShopChat(BaseInputModule):
    """Questions from the chat window of the shop."""

    def __init__(self) -> None:
        super().__init__()
        self.questions: asyncio.Queue[str] = asyncio.Queue()

    async def get_input(self) -> TriggerEvent | None:
        return create_user_input_event(await self.questions.get(), source="shop")


class ShopReply(BaseOutputModule):
    """Answers for the chat window of the shop."""

    def __init__(self) -> None:
        super().__init__()
        self.answers: list[str] = []

    async def write(self, content: str) -> None:
        self.answers.append(content)

    async def write_stream(self, chunk: str) -> None:
        self.answers.append(chunk)
