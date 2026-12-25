"""Parser-event routing for :class:`OutputRouter`.

Text goes to every output, a named block to its own; calls are the creature's to run.
"""

from kohakuterrarium.modules.output.router.state import CompletedOutput
from kohakuterrarium.parsing import (
    AssistantImageEvent,
    OutputCallEvent,
    ParseEvent,
    TextEvent,
)
from kohakuterrarium.utils.logging import get_logger
from kohakuterrarium.utils.loop_steps import in_steps

logger = get_logger(__name__)


class OutputRouterParseEventMixin:
    """Parser-event routing for :class:`OutputRouter`."""

    async def route(self, event: ParseEvent) -> None:
        """Route a parse event to the appropriate handler."""
        match event:
            case TextEvent(text=text):
                await self._handle_text(text)

            case OutputCallEvent():
                await self._handle_output(event)

            case AssistantImageEvent():
                self._handle_assistant_image(event)

    def _handle_assistant_image(self, event: AssistantImageEvent) -> None:
        """Fan out an assistant image to each output that supports it."""
        for target in (self.default_output, *self._secondary_outputs):
            if getattr(target, "on_assistant_image", None) is not None:
                self.show(
                    target,
                    "on_assistant_image",
                    event.url,
                    detail=event.detail,
                    source_type=event.source_type,
                    source_name=event.source_name,
                    revised_prompt=event.revised_prompt,
                )

    async def _handle_text(self, text: str) -> None:
        """Stream text to every output, the default one last."""
        for output in (*self._secondary_outputs, self.default_output):
            await self.give(output, "write_stream", text)

    async def _handle_output(self, event: OutputCallEvent) -> None:
        """Route a named output block and record its completion status."""
        target = event.target
        content = event.content

        if target in self.named_outputs:
            output_module = self.named_outputs[target]
            try:
                await in_steps(
                    self.part_of(output_module), output_module.write, content
                )
                self._completed_outputs.append(
                    CompletedOutput(target=target, content=content, success=True)
                )
                logger.debug(
                    "Output sent to target", target=target, content_len=len(content)
                )
            except Exception as e:
                self._completed_outputs.append(
                    CompletedOutput(
                        target=target, content=content, success=False, error=str(e)
                    )
                )
                self.output_failed(output_module, "write", e)
        else:
            logger.warning(
                "Unknown output target, sending to default",
                target=target,
                available=list(self.named_outputs.keys()),
            )
            said = f"[output_{target}] {content}"
            await self.give(self.default_output, "write", said)
            self._completed_outputs.append(
                CompletedOutput(
                    target=f"{target}(default)", content=content, success=True
                )
            )
