# terrarium/budding/

One living creature becomes two in the same graph. The second, its bud, has the conversation of the first up to
a finished step, its settings and its notes, and goes on by itself.

| File | What it holds |
| --- | --- |
| `asked.py` | `BudAsked`: how somebody wants a bud |
| `bud.py` | `bud()`: makes it; why a creature cannot become two, and why both must share a folder |
| `folder.py` | the bud's own copy of a Git project: made, and removed when nothing in it would be lost |
| `words.py` | what the models of the two are told |
| `decided.py` | the note for the original when the user said yes or no to the work of its bud |
| `descent.py` | whom a bud comes from, as kept in the session |
| `give_back.py` | `give_back()`: its last turn, the message to the original, its leaving |

Callers use `Terrarium.bud` and `Terrarium.give_back`. A bud that a creature asks for comes from
`tools/spawn/bud.py`.

## Rules

- The original is not interrupted. A bud begins at the last boundary of the original's session output
  (`session/output/boundary.py`), or behind a chosen turn.
- What the bud sends begins with the bytes of the original's last request: system prompt, tools and messages.
  Who it is comes in a slip at the end. The original gets a slip too, and each reads what the other was asked.
- The shared rows are written once. The bud's log begins with an event `budded` that names the original and how
  far its rows count (`session/store/inherited/`).
- The bud gets no jobs, mail, wake-ups, questions, Drives or output wires of the original. A plugin names the state that
  is not to be copied in `not_for_buds`.
- A bud of the user has the creator and the privilege of its original; one that a creature asks for is its child.
- The bud has the money limit of its original for itself and counts from zero. Its original does not count it; a creator
  above it does (`spawn/money.py`).
- A failure on the way leaves no creature, no worktree and no branch behind.

What a user sees of it is in `docs/en/guides/become-two.md`.
