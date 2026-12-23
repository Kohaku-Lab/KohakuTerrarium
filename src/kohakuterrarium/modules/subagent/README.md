# modules/subagent/

Sub-agent lifecycle management. Sub-agents are nested agents with their own
controller, conversation, and limited tool access. They run as background jobs
and return results to the parent controller (or stream output externally).
A running sub-agent takes messages between its turns.

`SubAgentConfig` accepts `interactive`, `context_mode`, `output_to` and
`output_module` and does not store them; `interactive: true`, `output_to` and
`output_module` log a warning.

## Files

| File             | Description                                                                     |
| ---------------- | ------------------------------------------------------------------------------- |
| `__init__.py`    | Re-exports all sub-agent classes and enums                                      |
| `config.py`      | `SubAgentConfig`, `SubAgentInfo`                                               |
| `base.py`        | `SubAgent` (single-run execution), `SubAgentJob`, `SubAgentResult`              |
| `live.py`        | `LiveChildrenMixin`: read and message running sub-agents by job or name         |
| `manager.py`     | `SubAgentManager`: spawn, track, wait for, and stop sub-agents                  |

## Dependencies

- `kohakuterrarium.core.controller.controller` (Controller)
- `kohakuterrarium.core.conversation.conversation` (Conversation)
- `kohakuterrarium.core.events` (TriggerEvent)
- `kohakuterrarium.core.jobs.executor` (Executor)
- `kohakuterrarium.core.jobs.job` (JobStore, JobResult, JobStatus)
- `kohakuterrarium.core.registry` (Registry)
- `kohakuterrarium.llm.base` (LLMProvider)
- `kohakuterrarium.llm.tools.build` (build_tool_schemas)
- `kohakuterrarium.utils.logging`
