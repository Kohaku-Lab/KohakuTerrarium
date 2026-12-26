# core/loop

What an agent does next is decided by the core of the library `karyo`
(`karyo.creature.core.Core`). It holds the queue, the turn, the calls and the line of
messages, and it has no clock, no task and no input or output. `Loop` stands around one
core: it tells it what has happened and carries out what it wants. A creature and a
sub-agent have the same loop; what differs is the agent that it asks (`LoopAgent`).

| File | Responsibility |
| ---- | -------------- |
| `host.py` | `Loop`, `Request` (what comes of one request to the model), `Heard` and `Written` (what a turn takes in, and the messages of it), `LoopAgent` (what an agent has to be able to do) |
| `calls.py` | `ModelCall`: one call of the model, from its start until its end was told |

## What the core wants, and who does it

| Want | What the loop does | Who answers |
| ---- | ------------------ | ----------- |
| `ChooseEvents` | asks which of the waiting events a turn takes: to open one (`idle`), while calls run (`running`), once they have ended (`calls`), before the turn ends (`end`) | `before_choice`, then `choose_events` |
| `ComposeMessages` | asks for the messages of what was taken | `write_messages` |
| `AskModel` | begins a request; pieces, calls and the answer go to its `Request` | `ask_model` |
| `WaitForModel` | waits after a fault that passes | `wait_for_service` |
| `CallTool` | follows a call that has been started already to its end | `call_ended` |
| `CallInBackground` | the turn waits for this call no longer | `call_moved`, `told_running` |
| `Cancel` | stops a call, a request or the wait | `stop_call`, `stop_asking` |
| `WrapUpTurn` | does what belongs to the end of a turn | `end_turn` |
| `TurnBegan`, `TurnOver`, `EventSettled` | passes the news on at once | `turn_began`, `let_go_of_turn`, `event_settled` |

## Rules

1. **One task works for the turn at a time.** Choosing, composing, asking, waiting and
   ending follow each other, also when the work before them was cancelled and takes its
   time (`_behind`). Calls run beside it, each with a task that follows it.
2. **What has happened is told in one step** (`Loop.step`), and what follows from it is
   carried out in order, never inside each other.
3. **A call starts before the loop hears of it**, while the answer is being written. Its end is
   told when that answer is whole, so the model reads the answer first.
4. **The line of the core and the `Conversation` are one.** The conversation follows every
   step; who changes it (`rebuild`, a compaction, a branch) gives the core the new line, and
   the running turn goes on with it.
5. **Why no turn opens is said by name**: `hold(why)` and `let_go(why)` for a creature that is
   paused, not started or being restored; `keep_way_clear` while the history changes, when
   the running turn takes nothing either.
6. **After a stop that left work behind the conversation is sealed**, and the loop takes
   nothing in any more. A start begins with `renew()`.
