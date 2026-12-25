# compose/

Agent composition algebra. Pythonic operators (`>>`, `&`, `|`, `*`) over
engine-backed creatures and plain callables so pipelines read like code
instead of YAML. Zero framework coupling beyond `terrarium/`; everything
else is pure async combinators.

## Files

| File          | Responsibility |
| ------------- | -------------- |
| `__init__.py` | Public API re-exports |
| `core.py`     | `BaseRunnable` (operators and named combinators) + every combinator in one file to avoid circular imports; whether a value came from the caller |
| `agent.py`    | `CreatureStep` and its three kinds: `AgentRunnable` (`agent()`), `AgentFactory` (`factory()`), `ResidentStep` (`step()`); what a creature reads of a value |
| `form.py`     | `AnswerForm`: the form asked of an answer, and reading it with pydantic |
| `record.py`   | `Trace`, `StepRecord`, `StepEvent`, `FlowEnded`: the record of a run, at its end or live |

## Dependency direction

Imported by: user code only (examples, notebooks, application scripts).
Nothing inside the framework imports `compose/`.

Imports: `terrarium` (`Terrarium`, `Creature`), `core/config/types`,
`core/turn`, `llm/cost`, `utils`, `errors` and pydantic.

## Key entry points

- `agent(spec, *, engine=, pwd=, llm=)`: async constructor; returns a
  started `AgentRunnable`. `spec` is an `AgentConfig`, a path, or an
  `@pkg/creatures/<name>` reference; `llm` follows the
  `Terrarium.add_creature` grammar (profile name / `LLMProfile` /
  provider instance). Pass `engine=` to share one engine across agents.
- `factory(spec, *, engine=, pwd=, llm=)`: sync; returns a lazy
  `AgentFactory` (fresh agent per call); same keywords.
- `step(creature)`: sync; a creature that already lives in an engine. Never
  closed by the pipeline.
- `BaseRunnable`: base class for custom combinators; provides operator overloads
- `pure(fn)` / `Pure(fn)`: wrap any sync/async callable as a `Runnable`
- `BaseRunnable.retry(n, backoff=…)`: retry with exponential backoff
- `BaseRunnable.iterate(initial)`: async-for loop that feeds output back as input

## Operators

| Op                   | Combinator         | Semantics                                                                                          |
| -------------------- | ------------------ | --------------------------------------------------------------------------------------------------- |
| `a >> b`             | `Sequence`         | Run `a`, pipe output to `b`. Auto-wraps callables with `Pure`. Dict syntax builds a `Router`.       |
| `a & b`              | `Product`          | Run concurrently, return tuple. First failure cancels the surviving siblings before propagating.    |
| `a \| b`             | `Fallback`         | Try `a`; on `Exception`, run `b` with the original input. If `b` also fails, `a`'s exception chains as `__cause__`. |
| `a * N`              | `Retry`            | Retry `a` up to `N` times on exception (immediate; use `.retry(N, backoff=…)` for delays).          |
| `p.map(fn)`          | (none) | Post-process output.                                                                                |
| `p.contramap(fn)`    | (none) | Pre-process input.                                                                                  |
| `p.fails_when(pred)` | `FailsWhen`        | Treat matching outputs as failure (triggers `\|` fallback).                                         |
| `p.each(limit=)`     | `Each`             | Run once for every item of a list, in order, `limit` at a time. |
| `p.until(done, limit=)` | `Until`         | Feed the output back in until `done(output)`; `NotDoneError` after `limit` rounds. |
| `first(a, b)`        | `First`            | First result wins; the others are cancelled and awaited. |
| `p.within(seconds)`  | `Within`           | `TurnTimeoutError` after `seconds`, not counting waits for a person. |
| `c.returns(kind)`    | (none) | The creature's answer as a type; what does not fit is asked for again. |
| `await p.trace(x)`   | (none) | `Trace`: the value or the failure, and every step. |
| `p.stream(x)`        | (none) | `StepEvent`s while it runs, then `FlowEnded(trace)`. |
| `await p(x)`         | (none) | Run the pipeline.                                                                                   |
| `p.iterate(x)`       | `PipelineIterator` | Async iterate (supports `.feed(override)`).                                                         |

## Notes

- All combinators inherit from `BaseRunnable`, so nested structures get the
  same operators for free.
- `Sequence._flat` and `Product._flat` collapse adjacent same-kind
  combinators so `a >> b >> c` is a single 3-step Sequence, not nested.
- `AgentRunnable` reuses one creature across calls, so conversation
  history accumulates. Use `async with await agent(...)` for cleanup.
- `AgentFactory` spins up a fresh creature per invocation: no carry-over,
  no cleanup needed.
- Without `engine=`, each constructor owns a private `Terrarium` and
  shuts it down on close; with `engine=`, close only removes the
  creature; the caller's engine is never shut down.

- `FlowStoppedError` (a person stopped a creature) passes through `|`, `*` and
  `first`.
- A value is a slash command only when the caller handed it in; `Sequence`,
  `Until` and `PipelineIterator` mark what they pass on.
- A question and its corrections hold a lock on their creature, so that
  concurrent steps on one creature do not mix.

## See also

- `../terrarium/creature/host.py`: `Creature.run`, the turn every agent step drives
- `docs/en/concepts/python-native/`: philosophy + examples of the algebra
- `examples/code/`: runnable pipeline demos
