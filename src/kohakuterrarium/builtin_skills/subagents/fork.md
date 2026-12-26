---
name: fork
description: 'Run a side task on a snapshot of this conversation, read-only. Dispatch it to check, inspect or look something up in parallel while you continue.'
category: subagent
tags: [context, inspection, side-conversation]
---

# fork

A read-only helper that has a snapshot of the conversation so far.

## Task shape

Supply the side question and its scope. The conversation is background for it, not
a request to continue unfinished work.

## Returns

A direct answer with evidence and explicit uncertainty or missing context.

## Limits

- Only `read`, `glob`, `grep`, `tree`. No writes, shell, web, graph coordination,
  or recursive delegation.

## Reference

A run is reminded to finish every 12 model calls and every 40 tool calls; nothing
stops it.

### Configuration and provider isolation

`fork_enabled: false` disables context forks and rejects `/btw`. An explicit
`subagents:` entry named `fork` overrides the implicit preset when enabled.
The inherited-model provider must return a distinct instance from `fork()`;
providers unable to do so are rejected, never silently reused.

### Parent authorization policies

As for every sub-agent, only opted-in pre-tool authorization guards are
inherited live, not parent budget accounting, context hooks, or lifecycle
hooks. Builtin `sandbox` and
`permgate` opt in. New approvals granted in a run stay private to it. Custom
plugins use `inherit_fork_policy` and `fork_tool_policy()` for validation-only
guards; inherited guards cannot rewrite arguments. Parent policy identity or
option changes during async approval block the invocation for retry. This is a
known-tool authorization contract, not an OS sandbox or automatic containment
of arbitrary custom tool code.

### User-facing side conversations

`/btw QUESTION` starts a user-audience side run. Neither the question nor answer
becomes parent LLM input, and completion does not wake the parent controller.

- `/btw --continue QUESTION`: follow up after completion or stopping.
- `/btw --more`: after the money limit stopped it, allow more and take up the open question.
- `/btw --open`: show its transcript again, without the inherited parent prefix.
- `/btw --stop`: stop that side job only.

Each means the newest side conversation. `/btw` alone lists all of them with their
job IDs; an ID behind the option (`/btw --open JOB_ID`) names an older one.

With session persistence, follow-ups retain the same run and job ID, source
provenance, and saved inherited context. The visible transcript hides that prefix;
the saved context still contains it. A continuation uses the side transcript,
not a new parent snapshot. The existing `/fork` session-copy command is unrelated
and unchanged.
