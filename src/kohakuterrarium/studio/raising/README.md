# raising

What Studio does behind the page of one creature: a trial of it that follows its files,
and a creature of KT, the keeper, that builds and changes it.

```
raising/
├── sessions.py      Raising: the trial and the talk with the keeper of one creature
├── record.py        which sessions belong to which creature (raising.json of the account)
├── generations.py   its files as they were after each change: comparing and going back
├── compare.py       two generations as sessions side by side, given the same messages
├── needs.py         what it needs from its user: the ${VAR} in its config
├── from_session.py  a creature or a team made of a running session
├── ops.py           the node operations the API calls
├── facts/           what can be told of it: every trial with its cost (trials), what the
│                    loaded one reads each time and one call of a tool (trial), its skills
└── keeper/          desk (what its tools do), tools, offers (what a creature can be given),
                     ordered and within (what runs without a question),
                     creature/ (config and prompt of the keeper)
```

- The files of the creature are the only truth. `look` compares them with what the trial
  took last, so a change by the page, the keeper or an editor outside KT is treated alike.
- A changed trial is loaded again by `studio/node/sessions/changing/rereading.py`: the session, the
  ids and the conversation stay. It waits until the creature has answered.
- Files that cannot be loaded leave the last good trial running; `look` tells the fault.
- An input that arrives during the loading waits (`studio/node/sessions/changing/reloading.py`). A
  chat connection ends when its creature was replaced; the client connects again.
- After the loading the prompt is built anew and takes the place of the sent one.
- What the user tried stands in front of their next message to the keeper, once
  (`Raising.tried`, `keeper/keeping.py`).
- With "ask before changes" on, the keeper asks only for what leaves the folder of the
  creature and the one made for its trial; the trial, for what leaves the latter. A command
  leaves when it names another place or installs something (`keeper/within.py`). The gate
  asks `keeper/ordered.py` through `builtins/plugins/permgate/ordered.py`. In a folder the
  user picked, both ask.
- The timers and schedules of the trial wake nobody: its session has `clock_rests`
  (`core/trigger_manager.py`). `look` tells when each is due, and `wake` sends what one sends
  then.
- Every session here has the mark `started_by` with the kind `studio` in its metadata, for as long
  as its file exists. By it alone (`is_studios` of `persistence/session_index/only.py`) the lists,
  searches and counts of saved sessions leave it out unless they are asked for it with
  `Only(studio=True)`; the use of all of them is one line (`usage/spent.py`). A copy the user makes
  of one has no mark and is theirs.
- `work_in` of the keeper is what the folder button of the page does. The keeper asks which
  folder first (`ask` with `folder`); the tool itself asks nothing more.
- `try_creature` runs in the trial of the user and leaves it alone while it answers them.
  Its messages have the way `keeper` in the record, by which the page says who asked.
- A generation is kept in `.generations/` of the creature: when the keeper has answered,
  and what the user wrote into the files before the next request, comparison or going back.
  `before` of `look` is the one the keeper found. A file that did not change is stored once.
- `Generations.changed` tells what differs between any two generations, the present state
  among them; without the other one, between a generation and the one before it.
- The size of a part is counted on the loaded trial, a plugin only there. What a tool,
  sub-agent or trigger of the shelf would add is in `studio/catalog/sizes.py`; the hooks of
  a plugin are read from its source by `studio/catalog/plugin_steps.py`.
- A tool that the user tries runs in the executor of the trial, with its plugins, limits and
  folder. The gate asks as it does for the creature. Nothing of it enters the conversation.
- `trials_of` reads the saved files, in the process of the server. An ended trial of a
  creature that got another name later is found by the name it had.
- Going back makes a new generation, so nothing is lost; the keeper hears of it once.
- What is compared runs from a copy (`<studio>/compared/`) without its triggers, in a copy
  of the folder of the trial. A folder over 200 MB or 5000 files is not copied: both work
  in it, and `compared.copied` says so.
- The mark in the file of a compared session names its generation, which the list of
  sessions tells (`Generations.told`).
- `load_saved` loads the keeper or the trial of a given file as the page does, for an answer that
  comes from elsewhere.
- What the user gives for a `${VAR}` is kept by `core/config/secrets/given.py` in the key
  store. An idle trial is loaded again with it; its session files have a mark in its place.
- `marks` tells the list of creatures which of them work or wait for the user. It looks only
  at sessions that are loaded.
