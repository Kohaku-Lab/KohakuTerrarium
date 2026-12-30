# raising

What Studio does behind the page of one creature or one team: a trial that follows the
files, and a creature of KT, the keeper, that builds and changes them.

```
raising/
├── sessions/        Raising: the trial and the talk with the keeper. place (memory and
│                    finding a session), loading (opening, following the files, ending),
│                    keeping (generations, comparing, what was tried), looking (what the
│                    page draws), growing (who is in it), raising (its name, the marks)
├── faces.py         the picture of a creature in Studio, for its sessions
├── record.py        which sessions belong to which creature (raising.json of the account)
├── files.py         one creature as files: reading, starting, naming; files_of chooses
├── team/            the same for a team: files, generations, and recipe (changing it)
├── generations.py   its files as they were after each change: comparing and going back
├── compare.py       two generations, or one with and without a plugin, as sessions side by
│                    side, given the same messages
├── needs.py         what it needs from its user: the ${VAR} in its config
├── from_session.py  a creature or a team made of a running session
├── ops.py           the node operations the API calls
├── facts/           what can be told of it: every trial with its cost (trials), what the
│                    loaded one reads each time, what a tool of it takes and one call of it
│                    (trial), why a tool of it cannot be loaded (left_out), its skills, and
│                    what a team is for, who is in it and how they talk (team)
├── part/            one tool, sub-agent, plugin or skill of it: where it is from, what it
│                    says of itself and who has it (entry, reading), changing it (writing)
└── keeper/          desk (what its tools do), tools, offers (what a creature can be given),
                     ordered and within (what runs without a question),
                     creature/ (config and prompt of the keeper)
```

- A team is raised like a creature: its folder is `terrariums/<name>` instead of
  `creatures/<name>`, and all its members are in the trial. What concerns one of them has
  its name (`creature` or `member`); without it the first privileged one is meant.
- A creature becomes a team with `add_creature` and one again with `back_to_one`, or when
  the last of the others is taken out. The trial, the keeper and the folder of the trial go
  along (`Records.become`), the ids and conversations too. Whoever leaves keeps its files.
- The keeper has `add_creature` and `remove_creature` only where the page shows teams: it
  says so with `grows` when it opens a conversation.
- `Raised.id` is what the marks of the sessions call a creature (`WHOSE`). A session belongs
  to that one whatever its folder is called later, and not to another one that gets its name.
- One folder may have two names, as that of an Android app has: a session that was loaded
  again names its file by where links lead to, the record by how it was made. Sessions are
  told apart with `same_session` (`Placed.members`), folders with `Records.known_as`.
- A session is loaded and ended in its turn (`one_resume`, `one_end`): what somebody else is
  loading is joined, and gives way to an end.
- The files of the creature are the only truth. `look` compares them with what the trial
  took last, so a change by the page, the keeper or an editor outside KT is treated alike.
- A changed trial is loaded again by `studio/node/sessions/changing/rereading.py`: the session, the
  ids and the conversation stay. It waits until the creature has answered, in a team until
  all have.
- In a team only the members whose files, or whose part of the recipe, changed are read anew
  and get a new prompt (`TeamGenerations.states`). A file beside the recipe counts for all.
  `terrarium/recipe/again.py` makes the saved graph what the recipe says now: a creature
  that a member spawned stays with it, and goes with it.
- Files that cannot be loaded leave the last good trial running; `look` tells the fault.
- An input that arrives during the loading waits (`studio/node/sessions/changing/reloading.py`). A
  chat connection ends when its creature was replaced; the client connects again.
- After the loading the prompt is built anew and takes the place of the sent one.
- `show` tells the keeper which part the user has open on the page; it stands in front of
  their next message when it is another one than before.
- Every creature has one picture from the start (`Raised.looks`): the one its config states,
  else one that is kept with its folder. The list of Studio (`raising.looks`), its trials and
  every session started from the folder wear it (`faces.py`, `Terrarium.look_kept`), on
  another machine too. One the user picks, in Studio or in a session (`Terrarium.keep_look`),
  goes into its config and is worn by all that run. Where the user may only read, and in an
  installed package, only the record has it. There is one record for each session folder, so
  an account has its own. A member of a team has the one of its own folder. Where one creature is there
  twice the second has another, and one picked for a member stands in the recipe. A new name
  and a copy keep the picture, and what goes into a package states it in its config. The
  keeper has its own (`KEEPER_LOOK`).
- The keeper is told which language the user writes, and what the page calls a creature in
  it (`keeper/keeping.py`).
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
- A generation of a team holds the recipe and the files of every member in the workspace.
  Going back takes all of them, or one member alone; who joined later leaves, with files.
  `TeamGenerations.of_member` tells and takes back what changed in one member as if it were
  raised by itself. `fresh` of `look` says that nothing changed since a team grew.
- A renamed creature keeps its place in every recipe of the workspace (`team/recipe.follow`).
- The size of a part is counted on the loaded trial, a plugin only there. What a tool,
  sub-agent or trigger of the shelf would add is in `studio/catalog/sizes.py`; the hooks of
  a plugin are read from its source by `studio/catalog/plugin_steps.py`.
- A tool that the user tries runs in the executor of the trial, with its plugins, limits and
  folder. The gate asks as it does for the creature. Nothing of it enters the conversation.
- A part is read from its files. One that the config does not name (given by a plugin, the
  framework or the settings of the user) is looked for in the trial, which is opened for it.
  `write_part` changes only code of the workspace and keeps the line ends of the file.
- `trials_of` reads the saved files, in the process of the server.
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
