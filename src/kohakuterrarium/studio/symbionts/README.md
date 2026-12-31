# symbionts

A Symbiont is an agent outside KT (Claude Code, Codex, ...) that the user invited to
manage the whole KT of the account. User documentation: `docs/en/guides/symbionts.md`.

```
symbionts/
├── record.py     what is on disk, one folder each: symbiont.json, work, timeline
├── messages.py   an entry of the timeline as `kt-link` prints it
├── tools.py      the `kt_*` operations as it gets them
├── book.py       its list and its words to the user (the `Book` of `studio/manage/`)
├── given.py      pictures and files the user gives it: kept, named, brought to another computer
├── approvals.py  allow or deny what a creature asks the user for
├── questions.py  what it asks the user, and the copies of files it shows
├── symbiont.py   one of them: every request of `kt-link`, and the news it waits for
├── host.py       all of one engine
└── view.py       what HTTP clients are shown
```

- It comes and goes like a user. After `AWAY_AFTER` seconds without contact it is not
  shown and cannot be written to; the next request brings it back. Its timeline goes on
  meanwhile, so it reads what it missed.
- The timeline is the one ordered record: the user's words, its words, its questions and
  their answers, what it did, and what the sessions it follows did. `wait` returns what came after a number (the
  cursor), so nothing is delivered twice or lost over a restart.
- The key belongs to `api/link/`; the server keeps one `SymbiontHost` per account engine
  (`api/symbionts/keeper.py`).
