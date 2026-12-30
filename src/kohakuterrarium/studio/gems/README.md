# gems

A Gems is a creature that looks after the whole KT of one account and always wakes
again. User documentation: `docs/en/guides/gems.md`.

```
gems/
├── record/      what is on disk, one folder per Gems: gem.json (model, settings), results;
│                folder.py puts them together with the list, the diary and the news
├── rhythm/      times (every way to write a time), plan (next_wake, due), month (what a
│                month uses: the guess, and from what it used)
├── talk/        prompt (the system prompt section), wake_text (what a wake reads)
├── host/        host (all Gems of one engine), gem (one life: the loop and its wakes),
│                session, choice (its model), turn, desk (its tools' other side)
├── places/      the chat apps a Gems is reached through: reads its session for the door
│                of studio/chat, hears for it; asked.py knows who waits in a group,
│                rooms.py writes to the channels and creatures of its own session
├── book/        the book about the user, one for all Gems of an account: store.py writes the file,
│                told.py says it in words, hand.py is one Gems that reads and writes it
├── creature/    what a Gems is made of, unless its user chose another
├── worker/      the creature of a session it starts without naming one
├── skills/      what every Gems knows how to do, whatever creature it is made of
├── uses.py      what a Gems used, and what a month of each rhythm uses with a model
└── view.py      what HTTP clients are shown
```

- The tools and the prompt section reach the creature through the builtin plugin
  `gems`, which finds the `Desk` in the environment of the graph.
- What the tools do is in `studio/manage/`, which knows no Gems: its caller brings a
  `Book` (list, user, whom it follows). What any manager needs is there too: `record/`
  (list, numbered entries), `watch/` (which sessions did something, their news, questions
  nobody answered), `letters.py` (group_send to a manager by its name), and `rooms.py` with
  `calling.py` (the user calls a manager into a room).
- `rhythm/plan.py:next_wake` is a pure function of the record and the present time. It
  returns a time for every state, at the latest on the local day after the last wake.
- What happens on a device (`studio/happenings.py`) wakes a Gems when a rule of `GemSettings.wakes_on` or of an open
  entry means it. It waits in `GemState.happened` until a wake begins; the pause after a wake that takes times
  together (`used_until`) does not swallow it.
- One process lets a Gems live: `host.py` holds the lock of its folder. The API server
  keeps one `GemHost` per account engine (`api/gems/keeper.py`), which looks again every minute.
  A Gems of another process is refused by id and name, and its session is kept here too.
- State that must survive is saved before a wake begins (`open_wake`), so a cut wake is
  found at the next start and counts as a failed one.
- The live-session registry does not restore the session of a Gems (`keep` in
  `studio/sessions/live/tracking.py`). It and the sessions a Gems starts have the metadata
  `started_by`: a part that a change of the graph splits off keeps it, a fork does not.
- `keep` also names who keeps the session. The API marks its rows `kept_by`, and the
  page shows it in History only: elsewhere the row of the Gems stands for it.
- `view.py` lists under `questions` what the creature of a Gems asks and nobody answered yet; `user_answers` answers one.
  The result that rings for it has its id as `question` and counts as opened once it is over (`Desk.note_answers`).
- A card of `ask` rings like a result (`Desk.ask`) with its title and text. While nobody has
  answered it, a new version changes that result and does not ring (`Results.renew`).
- Two managers write to each other by letters (`studio/manage/letters.py:write`), never into
  the session of the other one: a letter waits for the end of a rest or of a wake, and `LivingGem` holds
  each further one of an exchange back twice as long (`GemState.letters_from`, `letters_to`).
- In its own session, where the user may have put creatures and channels, a Gems writes
  with `kt_send` too: `#name` or the name of a creature (`places/rooms.py`), under its own
  name and id, as `send_channel` and `group_send` do it. The gems plugin hides those, so
  `Creature.own_ways` has the words that its group section and what it reads there name
  instead. A turn that answered such a message in its own conversation (`answered` of
  `processing_complete`) is followed by one telling, as for a group.
- In a room of any other session it is no member. The user calls it there (`studio/manage/rooms.py`,
  sent by `calling.py`): a letter `by_user` with the last messages of the room, answered with
  `kt_send` like one from a group, with the same telling. It is the only news that wakes it out of a rest, and that
  wake (`LivingGem._answer_call`) tells nothing else and leaves the rest as it is. What became of a call is in
  `GemState.called_into` (`studio/manage/record/calls.py`), and the room shows it under the message.
- In a letter from a group `(your user)` stands beside the name of the owner of the bot. Only
  the id counts (`ChatRecord.owner_in`); what people write or are called can bring no such mark
  to the beginning of a line (`GemPlaces._line`). The rule for it is `talk/ways.py:USER_THERE`.
- What a Gems writes in its conversation is never sent to a group. A letter from there says
  beside the message how an answer gets there (`talk/ways.py:ANSWERS`). When a turn has read
  it, somebody spoke to the Gems in it, and nothing went to that place since, one more wake
  says so, once for a letter (`GemState.asked`); a turn the user stopped has none.
- `host/traces.py` tells whether the commands of a wake left a commit, a branch or a changed
  file; without that, and without a deed, the diary calls the wake `nothing`. A new note or
  time of an entry of the list is no deed; the look back at the week is never `nothing`, and
  neither is a wake for what became of a session, when it says something.
- A wake after an hour's pause begins with `Agent.shorten_old_results`: no provider has the
  conversation in its cache any more, and the tool results of earlier wakes are most of it.
  Results of `NOTES` stay whole, what was shortened stays as it is, and the wake says so.
  Of the texts of earlier wakes `wake_text.shorter` leaves out the list and what ran then.
- The loaded session has the choice of the model (`Agent.chosen_model`), wherever it was
  made; the card reads it there (`host/choice.py`). `model` in its record is what a new session
  starts with. A model saved while a turn runs or the session is not loaded waits
  (`GemState.model_waits`) for the end of the turn (`GemsPlugin.on_turn_end`) or the load.
- `host/session.py` makes the creature of the saved session anew from its present files
  (`take_files` of `studio/node/sessions/changing/remaking.py`) whenever it loads the session, and has it loaded
  again for that after an hour's pause (`follow_files`). `GemState.files_seen` is the state of the files
  it was last made of. What was picked in the session stays; files that cannot be used change nothing and the
  next wake says so.
- The creature and the session follow a new name (`GemState.called`). `record/names.py` gives the present name for
  a former one, for the lists that say who started a session.
- A time that comes more than `EARLY_S` late was missed. Within `EARLY_S` before the first one of a
  day it is that one: `GemState.early_at` notes it, and the slot does not come again. One that
  comes on time takes nothing along, however soon the first one of the next day follows.
- Every time that a Gems is told is by the clock of its user (`timezone`): what is told in
  `studio/manage` goes through `manage/clock.py:minute`.
- A wake at a time of its own (`OF_ITS_DAY`), or without news, is told what changed since the
  last such one (`GemState.looked_at`), so that it does not have to ask: what runs and
  which sessions have something new (`Manage.glance`), and what was committed and written in
  every project, on each machine (`Manage.changed`, `studio/manage/changed/`). What KT could
  not find out is told as not known, never left out, and told once it is known: the time stays
  where it was, and for a machine that did not answer in `GemState.silent`.
- At every wake it reads one line for each other Gems and Symbiont with something in hand: the
  open entries of its list and the sessions it began (`studio/manage/in_hand.py`).
- The prompt (`talk/prompt.py`) says two things, from which the rest follows: it is the
  personal assistant of its user, and KT with all it can reach from there is the home of both.
  How KT works for it stands in the topics `gems:life` and `gems:change`
  (`builtins/plugins/gems/specs.py`). When it speaks of itself in another way than before,
  `FORM` counts up, and a conversation from before goes on with the new prompt in the place of
  the old one.
- `own_ideas` decides whether the prompt names its corner (`GemFolder.changes`, or `.gems/<id>`
  in the folder of an account that is kept to one). The folders in which its user keeps their
  things are those of the computer, wherever they were moved (`utils/platform/own_folders.py`), or
  the folder of the account; they are looked up when its session is made ready.
- The book about the user (`gems/book.json`) is none of the `memory` notes of a session. Every
  change reads the file anew under a lock, so that two writers, also of two processes, lose nothing.
  A line keeps the last five texts it had. One that is taken out can be put back for seven days;
  then it leaves the file with all it said, at a start, a wake or the next change. The portrait and the names
  of the pages are a section of the system prompt with a source of its own
  (`Agent.prompt_sources`), so that a change is told as one slip with that heading alone. A wake
  tells what others wrote since the last one (`GemState.book_seen`), and at its own times the days
  that come; each such line has one reader, its writer if that one lives (`told.coming`).
- What it remembers of earlier things (`settings.remembers`) is the plugin `agentic_memory` of
  kt-biome; `host/earlier.py` switches it on with `identity` = the id of the Gems and the moment it
  was made. The API begins the installation for somebody who may install; a Gems takes the plugin
  up at its next wake or at `GemHost.tend`, whichever comes first.
- `host/screens.py` gives its creature the browser and the computer of its settings: the
  plugins `browser` and `computer` take them as `given`, before the settings for every creature. The
  prompt names only what can start here.
- `record/former.py` reads what an earlier KT wrote: a purpose that its setup had filled in is no
  word of the user.
- A wake is a turn of the session of the Gems: `wake` in the notice of that turn is `started` of
  its entry in the diary, by which the page joins the two (`features/gems/model/stream.js`).
- `figure` of `kt_work` is the act its picture shows until the next wake: `GemState.figure`,
  one of those of its look (`MadeLooks.acts`), which stand in its prompt. `view.py` also
  tells whether its quiet hours are on.
- `view.py` lists under `ringing` the unread results whose time has come. Each page shows
  them as notifications (`features/gems/stay`) and remembers which it has shown;
  `api/push` sends them to devices on which no page is open.
