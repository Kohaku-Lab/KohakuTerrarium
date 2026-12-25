"""Sub-agent cells of a ``CreatureView``: a foreground sub-agent is a ◆ cell whose tool calls
nest under it (batched like the creature's own); a background one is a notice line. Mixed into
``CreatureView``, whose ``render`` dispatches ``subagent_start`` / ``subagent_tool`` /
``subagent_end`` here; the state (``_cells``, ``_children``, ``_sub_batch``, ``_closed``)
belongs to the view."""

from typing import Any

from kohakutui.ui import Cell, Markdown, Node, Text

from kohakuterrarium.builtins.command_words.turn_error import said_service_error
from kohakuterrarium.terminal.ktui.format import BATCH_TITLE, one_line
from kohakuterrarium.terminal.ktui.view.calls.call_ends import plain_end
from kohakuterrarium.terminal.ktui.view.state import Job
from kohakuterrarium.terminal.ktui.words import say


class SubagentCells:
    app: Any
    doc: Any
    collapse_tools: bool
    batch_size: int
    _cells: dict[str, Node]
    _children: dict[str, list]
    _sub_batch: dict[str, Node]
    _closed: set[str]

    def _subagent_start(
        self, job_id: str, name: str, task: str, background: bool
    ) -> None:
        self._assistant_end()
        self._status_label()
        if background:
            self._notice(
                say(
                    "◆ {name}  {task} · background sub-agent",
                    name=name,
                    task=one_line(task, 60),
                ),
                tone="agent",
            )
            return
        spec = Cell(
            role="tool",
            title=name,
            icon="◆",
            detail=one_line(task, self.room(name)) or None,
            status="running",
            tone="agent",
            collapsed=self.collapse_tools or None,
        )
        self._cells[job_id] = self.doc.add(spec)
        self._children[job_id] = []

    def _subagent_runs(
        self, job_id: str, name: str, task: str, background: bool, began: float | None
    ) -> None:
        """A sub-agent of the history that has not ended."""
        self._known_job(Job(job_id, name, "subagent", task, background), began)
        if job_id not in self.traces.items:
            self.traces.start(job_id, name, task, background)
        self._subagent_start(job_id, name, task, False)
        if background:
            self._promote(job_id, name)

    def _subagent_tool(
        self, job_id: str, activity: str, tool: str, detail: str, call: str = ""
    ) -> None:
        parent = self._cells.get(job_id)
        children = self._children.get(job_id)
        if parent is None or children is None:
            return
        if activity == "start":
            spec = Cell(
                role="tool",
                title=tool,
                detail=detail or None,
                status="running",
                tone="tool",
            )
            batch = self._sub_batch.get(job_id)
            if batch is None:
                batch = parent
                if self.batch_size > 0:
                    batch = parent.add(
                        Cell(role="tool", batch=self.batch_size, title=say(BATCH_TITLE))
                    )
                    self._sub_batch[job_id] = batch
            children.append(((call, tool), batch.add(spec)))
            return
        for i, (started, node) in enumerate(children):
            if started == (call, tool):
                status = "error" if activity == "error" else "ok"
                if status == "error":
                    detail = said_service_error(detail, tool)
                node.update(
                    status=status, summary=one_line(detail, self.room("  ")) or None
                )
                node.seal()
                del children[i]
                return

    def _subagent_end(
        self,
        job_id: str,
        name: str,
        result: str,
        error: str,
        stats: str,
        user: str = "",
    ) -> None:
        if job_id in self._closed:
            self._closed.discard(job_id)
            return
        cell = self._cells.pop(job_id, None)
        self._children.pop(job_id, None)
        self._sub_batch.pop(job_id, None)
        plain = plain_end(error, user)
        error = plain or error
        status = "error" if error else "ok"
        if plain:
            status = "interrupted"
        summary = one_line(error, self.room()) if error else stats
        held: list[Any] = []
        if error:
            held.append(Text(error, tone="muted" if plain else "danger"))
        elif result.strip():
            held.append(Markdown(source=result))
        if cell is None:
            job = self.job(job_id)
            task = job.detail if job is not None else ""
            spec = Cell(
                role="tool",
                icon="◆",
                title=name,
                detail=one_line(task, self.room(name)) or None,
                children=held,
                status=status,
                tone="agent",
                summary=summary,
                collapsed=self.collapse_tools or None,
            )
            self._seal_late(spec)
            return
        for part in held:
            cell.add(part)
        cell.update(status=status, summary=summary)
        cell.seal()


__all__ = ["SubagentCells"]
