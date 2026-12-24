# raising

What Studio does behind the page of one creature: a trial of it that follows its files,
and a creature of KT, the keeper, that builds and changes it.

```
raising/
├── sessions.py      Raising: the trial and the talk with the keeper of one creature
├── record.py        which sessions belong to which creature (raising.json of the account)
├── before.py        the files as the keeper found them: what it changed, and taking it back
├── from_session.py  a creature or a team made of a running session
├── ops.py           the node operations the API calls
└── keeper/          desk (what its tools do), tools, offers (what a creature can be given),
                     creature/ (config and prompt of the keeper)
```

- The files of the creature are the only truth. `look` compares them with what the trial
  took last, so a change by the page, the keeper or an editor outside KT is treated alike.
- A changed trial is loaded again by `studio/node/sessions/changing/rereading.py`: the session, the
  ids and the conversation stay. It waits until the creature has answered.
- Files that cannot be loaded leave the last good trial running; `look` tells the fault.
- An input that arrives during the loading waits (`studio/node/sessions/changing/reloading.py`). A
  chat connection ends when its creature was replaced; the client connects again.
- After the loading the model is told once that its prompt is another one now, because its
  earlier answers in the conversation followed the old one.
- The keeper asks before changes as every creature does. `try_creature` runs in the trial
  of the user and leaves it alone while it answers them.
