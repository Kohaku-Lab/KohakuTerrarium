---
title: What waits for the user
summary: The one state that every sign of an open question reads, when each sign appears and when it goes.
tags:
  - dev
  - attention
---

# What waits for the user

A creature asks before a call, asks a question with the tool `ask`, or has a Drive that stopped and
needs a decision, or had its turn cut off by a restart of KT that does not go on by itself. Many places show that. All of them read one state, so an answer given in one place
clears the others.

## The state

1. **The creature holds it.** `WidgetService.open_asks()` has the ids of what it stands still for,
   `QuestionDesk.listed` every open question, also of a creature that goes on. A question ends there: by an
   answer from anywhere, when it is withdrawn or replaced, when its time is over, when "never ask again" lets
   it through, or with its creature.
2. **The engine tells of it.** `Creature._turn_changed` compares the ids of all that is open, and each
   change is a `CREATURE_TURN` event. `SessionNews` (`studio/node/sessions/news.py`) hears it from the
   server's own process, the node process and every worker, and hears of a machine that goes or comes back.
3. **The server has one list of it.** `GET /api/sessions/open` gives `waiting`, `asks`, `questions`,
   `stopped_drives` and `cut_off` for each session, and `to_decide`, their number. What agents outside KT ask in no session is in
   `GET /api/symbionts`. A question has the same id everywhere.
4. **`/ws/changes` says that it changed** (`open_sessions`, `symbionts`), at most twice a second. What no engine
   event tells (a question of a Symbiont, one declined in a session that sleeps) is said with `tell_asked(service)`.
   An answer that is held for a machine that is away, or taken back, is told as the kind `held` too: an open chat
   then reads what is held.

`to_decide` is counted in one place, `studio/persistence/listed/waiting.py`. The list of `kt` and `/resume` show the number of
the servers of this computer, and what the files say of a session that no server lists (`to_decide_in_files`).

A client reads the list when it is told, and only without the line on a beat of its own.

## The places

On the page all of them read `useWaiting()` (`features/waiting/useWaiting.js`): the server's list, with the
questions of the chats that this page follows in the place of their rows. An answer given here counts at once.

Rail, pill, title and icon count what is **elsewhere**: a question that holds up the session on the screen is asked
there, so they leave it out while the user is at the window. A session is on the screen in its tab, or in a
page that shows its conversation and says so with `useShowsSession` (`features/waiting/shownBeside.js`), as Studio does with the
keeper, the trial and the two sides of a comparison. A row of such a session leads to the creature's page in Studio.

What Studio keeps goes by the creature it is about, not by the keeper: the server puts the name into the row as
`called` (`{"keeper": "tea-friend"}`) and `title` (`call_by_creature`, `api/routes/persistence/lists/kept.py`), and until the creature has a
name that is the first line of the wish. `who` and `creature` stay what the session itself calls it; every place shows
`shownWho(item)`, a notification `Item.called`.

Two sides of a comparison have the same name, so their rows have `generation` too (`{"id", "at", "by", "why", "now"}`),
and every place says which one asks, as the comparison does: *Now · why* or *13:25 · why* (`generationText`, `Item.side`,
`generation_line` in ktui). ktui asks a question from Studio where the user is and sends the answer to its session; a
sleeping keeper or trial is loaded for it by `raising.load_saved`, with all that Studio gives it. A stopped Drive is decided in its session.

| Place | Reads | Appears | Goes |
|---|---|---|---|
| Card in the chat | the chat socket: `widget`, `widget_close` | when it is asked; after a reload from the recorded events | stays, and says how it ended |
| Dock above the input, strip of creatures, folder of a phone's message box | `useWaiting` | with the question; when the card is not on the screen | with the question |
| Rail, pill, Home, History, tabs, lists on a phone | `useWaiting` | in every session, also one that sleeps | with the question |
| Graph (cards, groups, the button in the head) and Lab | `useWaiting`, over `features/graph/store/live.js` | while a creature stands still for it | with the question |
| Title and icon of the page, tray, status bar of VS Code | `useWaiting().count` | for what is not on the screen before the user | with the question |
| Notification of the page | `useWaiting`, over `features/waiting/notices.js` | once for each question, when the user is not at the page, also for one that came with the history after a lost connection | with the question, or when it is opened |
| Web push (KT closed) | the same list, `api/push/watch.py` | when no page of that device is in front | a message takes it away 2 seconds after the question is over |
| Notification of the Android app | the same list, `api/push/`: a message with `ask`, the options and where the answer goes | as web push; from the KT on the phone by a call, `api/push/in_app.py` | the same; an answer given on it goes to `POST /api/sessions/saved/{name}/questions/{id}/answer`, which wakes a session that sleeps. The first answer counts, `over` tells the second |
| Widget of the Android app | `GET /api/push/now` | with each notification, and every half hour | with the next look |
| ktui: card and queue | the chat socket, or the engine itself with `kt run` | when it is asked | with the question; the line says how it ended |
| ktui: other sessions, title | the same list, `terminal/ktui/asked/` | in an attached ktui; what a Gems keeps for itself is left to its own list | with the question |
| `kt gems` | `gems/view.py::questions`, at the call | while the question of a Gems is open | with the question |
| Result of a Gems with a question in it: its ring, Discord, Telegram | `Results`, each with the id of its question | when it may ring | counts as opened once the question is over; one that did not ring yet is not sent. A message in a chat app stays, as every message does |
| An agent outside KT (`kt-link`, `kt mcp-serve`) | `open_questions_of` in the engine, at the call | when it looks, or waits for news | a late answer is told that the question is over |
| Studio, the two sides of a trial | the engine of the trial, every 2 seconds while it is seen | while the creature stands still | with the question |

## A press counts for what was seen

When an answer is given, its card leaves and the next one can lie at the same place. So the keys of a question take a
press only once they have lain where they are for `SETTLE_MS` (450 ms, `state/waiting/useSettledTap.js`): more than a double
press takes, less than the time between two presses that are meant. The time begins when the keys come, when something
pushes them as far as a key is high, and when another question leaves; the person's own scrolling does not begin it, and an answer by itself does
not either. Until then they look pale, and a key that is held down answers once. Every card, sheet and row with such keys
uses `useSettledTap(el)`: `el` is the ref of the keys, `guard(fn)` the answer, `ready` the look.

## Limits of the state

- **A hidden page** keeps the line only when it shows something outside itself (title, icon, tray, notifications),
  and then only for the two lists above (`hearHidden` in `platform/ws/serverChanges/feed.js`). The server reads them for it at news,
  and every 32 seconds without. A phone puts a hidden page to sleep; web push stands in for it.
- **A machine that is away** has no engine to ask, so its questions are read from the copy of its session
  (`studio/attach/asked_away.py`) and named with `away_at`, the machine. They are listed, counted and notified like
  the rest, and every place says that the machine hears the answer when it is back. The host holds the answer
  (`studio/attach/held_inputs.py`); from then on the question waits for nobody, and is there again when the answer is
  taken back. What is to be stopped, or goes on on another machine, asks nothing.
- **A stopped session** keeps its open question, and the answer brings the session back. A creature that is removed takes
  its question with it.
- **An account whose node process sleeps or starts** (`OwnDirectory.is_current` is false) is listed by what the files of
  its sessions say (`api/routes/persistence/lists/without_process.py`), so one declined meanwhile is not listed again.
- **After a restart of KT** an open question of `ask` is there again from the session. A permission belongs to the
  call that was cut off, and goes with it.
- **"Never ask again"** given in one process is taken up by the node process within a second
  (`studio/node/process.py`), and by every worker (`studio/sessions/cluster/host_settings.py`).

- **A turn that a restart cut off** (a crash, an update, a node process that ended) waits only when KT does not go on
  with it by itself. It does after an end that KT was told of, never after a crash (`left_in_order` in `studio/sessions/live/run_classes.py`).
  The turn of a Drive waits only once it is known that the Drive does not give the work again. `cut_off` has one entry for each restart, `{id, creatures, at, crashed, unexpected}`: a team is one row, and `id` names
  the restart, so it is the same in every session. `crashed` says that only the node process ended while its server went
  on; the server notes that in the live list at that moment (`crashed` in `studio/sessions/live/after_start.py`), and every
  place then says "the creatures' process ended" and not "KT restarted". `unexpected` says that all of KT ended without being
  told to, and the words are "KT ended unexpectedly". A notification goes by the id: one for one restart, with the number
  of sessions. `POST /api/sessions/{session_id}/go-on` has all of them go on, who was spawned before who waits for it.
  It is over with that, with the next message, and when the creature is stopped. The run record in the file keeps it
  (`cut_by` in `session/run_state.py`), so a session that sleeps still has it; `studio/persistence/listed/waiting.py` says which count.
  A session that is closed by hand has none until it is opened again, by the user or because KT loads it anew ("Use all"
  of a session from elsewhere); then it waits as before, under the same `id`. One that was not open when KT ended has
  none, nor have those that Studio and Gems keep.

## A new place

Read `useWaiting()` on the page, or the list of open sessions elsewhere. Do not count from the state of a turn, and do not
start a timer. Whatever asks the user outside an engine calls `tell_asked` when that begins and ends.
