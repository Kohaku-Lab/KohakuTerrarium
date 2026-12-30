# terrarium/budding/

One living creature becomes two in the same graph. The second, its bud, has the conversation of the first up to
a finished step, its settings and its notes, and goes on by itself.

| File | What it holds |
| --- | --- |
| `asked.py` | `BudAsked`: how somebody wants a bud |
| `bud.py` | `bud()`: makes it; why a creature cannot become two, and why both must share a folder |
| `folder.py` | the bud's own copy of a Git project: made, and removed when nothing in it would be lost |
| `lost.py` | `is_safe()`: whether anything would be lost with a copy |
| `git.py` | runs Git in a working tree, and says what is in it (`State`) |
| `again.py` | a new copy for a bud whose session comes back after its copy was deleted |
| `leaving.py` | `CopiesOfBuds` of an engine: tidies the copy of a creature that leaves, and knows which stay |
| `copies.py` | all copies below `buds/`: which saved session works in which, the sweep, and those of a deleted session |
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

## The life of a copy

- `tidy()` is the only thing that removes one. It asks Git what the copy has that its birth had not; an error of Git
  is a no. What stood there at its birth is in `kt-bud.json` in the folder that Git has for the worktree, and in the
  session (`Descent.own`).
- It goes when its creature leaves for good and nobody else works in it: no creature of the engine
  (`Creature` folders), none of a saved session (the graph manifests, `worked_in`). `Terrarium.remove_creature` sees
  to that; an undone add or resume (`split=False`, or without a session) does not.
- It stays with a session that is closed. Making it again would take 3.5 s for a project of 13,000 files for each
  bud, and the files that were not committed are only loose objects, which `git gc` deletes after two weeks.
- A removal first moves the copy to the folder `.going` of `buds/`, which fails as a whole while a program on Windows uses it, then
  has Git forget it, then deletes the files. `clear_going()` finishes one that was cut off, an hour later.
- `State` is taken in a copy of the index without the marks by which Git passes over a file (`assume-unchanged`,
  `skip-worktree`) and for the whole project, also in a sparse checkout. What Git shows nowhere, `lost.py` looks for
  itself: another `.git` inside, files in the folder of a submodule, files behind a filter of the user, staged content,
  commits left by a checkout, an operation half done. Between the look and the removal no file may have changed.
- What the bud gave up itself (reset, amend, a changed file mode with `core.fileMode=false`) does not count. A stash is
  in the repository of the project and stays there.
- `kt self-uninstall --purge` tidies every copy and leaves those that hold work (`cli/uninstall/buds.py`).
- When the folder of KT is gone, Git still has `kt-bud.json` of its copies: `make_own` has it forget those that lay
  below the same place, unless `is_spent()` finds commits or staged content that nothing else has.
- `git worktree prune` is never run: it would drop other worktrees of the user whose disk is not there.

What a user sees of it is in `docs/en/guides/become-two.md`.
