# modules/subagent: a creature's helpers

A sub-agent is an agent inside a creature: one task, a conversation of its own, a few of
the creature's tools, one result. It speaks with its model through a `Controller` and runs
its tools with an `Executor`, the ones a creature uses, and what comes next is decided by
the same loop (`core/loop/README.md`), so both behave the same.

| File | Responsibility |
| ---- | -------------- |
| `config.py` | `SubAgentConfig`: what a sub-agent is |
| `project.py` | those a project keeps in `.kt/subagents`, read from their files |
| `manager.py` | `SubAgentManager`: starts, follows and stops the runs of one creature |
| `base.py` | `SubAgent`: one run, from the task to the result |
| `calls.py` | `ChildCalls`: the tool calls of an answer, from their start to their results |
| `executor.py` | `ChildExecutor`: runs the tools in the creature's place, with the sub-agent's plugins |
| `fork_policy.py` | what the creature's plugins say to a call of a sub-agent |
| `record.py` | `RunRecord`: the run in the session, while it goes on too |
| `result.py` | `SubAgentResult` |
| `side.py` | `/btw`: conversations of the user with a copy of the context |
| `live.py` | reading and writing to a running one, by job or name |
| `model_resolve.py`, `runtime_builders.py` | which model, plugins and compaction a config gives |

## The life of a sub-agent

| Step | What happens | When it is stopped or breaks here |
| ---- | ------------ | --------------------------------- |
| asked for | the creature's model calls it like a tool, `/btw` or code calls `spawn` | the call is answered with the reason |
| built (`_build`) | tools of the config that the creature has, model, plugins, budget; `fork` gets a copy of the conversation | everything built is given back, the call gets the error |
| started (`spawn`) | a job of the creature; from here a message reaches it | a stop is kept until the run begins, which then ends at once |
| recorded (`RunRecord`) | with the task, before the first request, and then a row for each thing that is said; what the user says to it before the send is answered | a run that KT was killed in reads as cancelled, with all that was said; a call without a result reads as cut off |
| asks its model (`ask_model`) | what waits in its queue goes into the conversation, then one request | an outage: it waits at the desk of the creature. What was said is kept |
| runs tools (`ChildCalls`) | each call starts while the answer is written; the results are put in together | open calls are stopped and answered; a tool that does not listen is waited for |
| compacts | before a request that does not fit, as a creature does; `compact.auto` also before that | the request goes out as it is |
| ends | an answer without calls while nothing waits in the queue; `max_turns`, a budget, `timeout`, a plugin, a stop | the result holds all it said so far, and why it ended |
| settles (`_settle`) | the creature's plugins see the result, the record is written, then the job is over | a step that fails is logged and keeps no other |
| given back (`_release`) | plugins, compaction, its own model connections | the same |

The creature gets the result as that of a tool: with its turn when it waited, otherwise as
a `tool_complete` event in its queue. Of a `/btw` it gets nothing; only what each
run of it costs is counted for the creature, under the name `btw`.

Stopped with `reason=""` the result says that the user did it (`cancelled`), otherwise who
did (`interrupted`). A stop that comes while the run settles changes nothing any more.

A sub-agent follows its creature: to another model (with the next request after an outage),
to another folder, and into another session when graphs merge or split. It keeps every tool
that its config lists, also one that is turned off for the creature. It cannot start
sub-agents.
