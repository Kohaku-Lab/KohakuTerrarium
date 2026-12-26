"""Read and message the sub-agents a manager is running."""

from typing import Any

from kohakuterrarium.modules.subagent.base import SubAgent


class LiveChildrenMixin:
    """Look up running children by job or name for a compatible host manager."""

    def get_live_subagent(self, job_id: str) -> SubAgent | None:
        """Return the sub-agent of a job, running or over, while it is tracked."""
        job = self._jobs.get(job_id)
        return job.subagent if job is not None else None

    def get_subagent_conversation(self, job_id: str) -> list[dict[str, Any]] | None:
        """Return conversation messages for a currently tracked task sub-agent."""
        subagent = self.get_live_subagent(job_id)
        if subagent is None:
            return None
        return subagent.conversation.to_messages(preserve_pending_tail=True)

    async def send_to_subagent(
        self, content: str, *, job_id: str | None = None, name: str | None = None
    ) -> bool:
        """Deliver a message to an exact job or the most recent live named child.

        The session has it when this returns.
        """
        if job_id:
            subagent = self.get_live_subagent(job_id)
        else:
            subagent = self.find_live(name) if name else None
        if subagent is None or not subagent.push_message(content):
            return False
        for job in self._jobs.values():
            if job.subagent is subagent:
                await job.record.keep()
        return True

    def find_live(self, name: str) -> SubAgent | None:
        """The newest running sub-agent called ``name``."""
        for job in reversed(self._jobs.values()):
            if job.name == name and job.subagent and job.subagent.is_running:
                return job.subagent
        return None
