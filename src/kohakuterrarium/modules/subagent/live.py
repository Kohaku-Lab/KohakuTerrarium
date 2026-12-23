"""Read and message the sub-agents a manager is running."""

from typing import Any

from kohakuterrarium.modules.subagent.base import SubAgent


class LiveChildrenMixin:
    """Look up running children by job or name for a compatible host manager."""

    def get_live_subagent(self, job_id: str) -> SubAgent | None:
        """Return the live task sub-agent for a job, if it remains tracked."""
        job = self._jobs.get(job_id)
        return getattr(job, "subagent", None) if job is not None else None

    def get_subagent_conversation(self, job_id: str) -> list[dict[str, Any]] | None:
        """Return conversation messages for a currently tracked task sub-agent."""
        subagent = self.get_live_subagent(job_id)
        if subagent is None:
            return None
        conversation = getattr(subagent, "conversation", None)
        if conversation is None:
            return None
        return conversation.to_messages()

    async def send_to_subagent(
        self, content: str, *, job_id: str | None = None, name: str | None = None
    ) -> bool:
        """Deliver a message to an exact job or the most recent live named child."""
        if job_id:
            subagent = self.get_live_subagent(job_id)
            if subagent is not None and getattr(subagent, "is_running", False):
                subagent.push_message(content)
                return True
            return False
        if name:
            subagent = self._live_task_by_name(name)
            if subagent is not None:
                subagent.push_message(content)
                return True
        return False

    def _live_task_by_name(self, name: str) -> SubAgent | None:
        """The most-recent live task sub-agent registered under ``name``."""
        for job in reversed(list(self._jobs.values())):
            subagent = getattr(job, "subagent", None)
            if subagent is None:
                continue
            if getattr(subagent.config, "name", None) != name:
                continue
            if getattr(subagent, "is_running", False):
                return subagent
        return None
