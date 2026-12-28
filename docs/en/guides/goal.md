---
title: Goals and work that goes on by itself
summary: "Give a creature a goal and it works turn after turn until it is reached: /goal, limits, who decides that it is done, stop and go on. Also /persistent, set times, and which of them when."
tags:
  - guides
  - goal
  - drive
---

# Goals and work that goes on by itself

Type this in the chat of any creature, and it goes on by itself, one turn after another, until it finds the goal
reached:

```text
/goal make every test in this folder pass
```

You can leave meanwhile. It waits for helpers it gave work to, stops at the limits you set, and says why when it
stops.

## Which one when

| You want | Use | Who decides when it goes on |
|---|---|---|
| A piece of work with an end: "until every test passes" | [`/goal`](#goal) | It goes on after each turn, until the goal is reached |
| Work without a clear end, with long waits: "watch this training run" | [`/persistent`](#persistent) | The creature sets its next wake itself |
| The same thing at set times, or when something happens: "every weekday at nine" | [Times that wake a creature](creatures.md#timed-checks) | The clock, or your phone |
| Something that looks after all your sessions and projects | [Gems](gems.md) | It wakes every day by itself |

## Where to set it

| To do | Web page, desktop app | ktui | Command line, files |
|---|---|---|---|
| Allow Drives with a goal on this KT, or not | Settings → **Behaviour** → **Advanced** → **Drives** → `goal` | | `kt config drive set registration:goal off` |
| Take `/goal` from a creature | `/plugin disable goal` in its chat | the same | `plugins:` in its config |
| Start a Drive | `/goal <objective>` in the chat, or **Drives** → **New Drive** | `/goal <objective>`, or `n` on the Work page (`alt+3`) | |
| Pause, change or end it | **Drives** | Work | `kt drive` |
| Let one that stopped go on, or call it done | Its card at the end of the chat, in **For you to decide** and on its own page | Work → **Needs you** | |

## `/goal`

`/goal` followed by a sentence starts it, in the page, the desktop app, ktui, `kt run` and a `Terrarium` of your
own; there is nothing to set up. What it makes is called a **Drive**: a record of the work with its goal, its
state and its history, which you see and change in the panel **Drives** of a session or on the Work page of ktui.

More can be said with it, in the line or in the form **New Drive**:

- **What shows that it is reached**, and what must not happen: in the form, or in the line as `criteria=a;b`, single words
  before the sentence.
- **Limits** in turns, tool calls and time, in the form. For money there is
  [`cost_budget`](../reference/builtin-plugins.md#budget), which counts the whole team.
- **Who decides that it is done**: the creature (the usual), you, or a check that asks for evidence; see
  [below](#who-decides-that-it-is-done).

**Stop** holds it until your next message, `/goal pause` until you resume it.

## `/persistent`

`/persistent on` switches a mode on for one creature: it keeps at its task until it says that it is finished,
and sets its own next wake, "in 40 minutes, look at the loss". At each wake it reads the time, how long it has been at
the task and what still runs, so it notices what hangs. It has no limit in time or turns.

<img class="when-light" src="../pictures/goal-persistent-light.webp#gh-light-mode-only" alt="A creature that is to keep an eye on a website looks, and sets the time of its next look itself" width="412">
<img class="when-dark" src="../pictures/goal-persistent-dark.webp#gh-dark-mode-only" alt="A creature that is to keep an eye on a website looks, and sets the time of its next look itself" width="412">

- While background work runs and it set no wake, it is woken every 30 minutes.
- When a turn ends with nothing left to wait for, it is asked once whether the task is finished.
- Stop pauses it until your next message.
- `/persistent` shows what is scheduled, `/persistent off` ends the mode.

The details are in the [plugin reference](../reference/builtin-plugins.md#persistent).

## When it gets nothing done

With `continue_when_ready` the next turn begins when the last one ends. A turn
got nothing done when it ran no tool besides the Drive tools and said less than
1000 characters. After two such turns in a row the Drive waits a minute before
the next one, then two, four and so on, at most an hour. The web page shows
when it goes on. It goes on at once when the creature gets any other turn, such
as your message or a timer, when you change or wake the Drive, and after the next turn
that does something the pause is over.

## When it waits for others

When the creature ends its turn while creatures it spawned, or its own background
jobs, still work, the Drive gives it no further turn. It goes on when one of them
writes to it, ends or fails, and at the latest when none of them works any more.
This holds for creatures on other machines too; one whose machine is away counts
as working. A server that runs in the background and only waits for connections is
not waited for. You can always give the Drive a turn yourself.

Meanwhile every list shows what it waits for in place of "active", with the sign of
something at work: "waits for scout and writer", "waits for a command", with more than three
"waits for scout, writer and 2 more". The status itself stays `active`.

## Limits

A limit counts the turns, tool calls and seconds of the turns the Drive itself started. When one is used up,
the Drive stops and asks you; it counts as done only when somebody completes it. Every page shows it as **stopped**, with
what is used up ("40 of 40 runs used") and the last line of what its last turn said. It waits
for you, also after a restart, until you give it more (the same amount again is filled in) or
call it done. A Drive that its creature blocked or reports as done waits for you the same way;
one you blocked yourself does not. One that only waits longer, because nothing got done, reads
**resting** with the time it goes on.

A money limit of its creature, or of one above it, stops a Drive too
([`cost_budget`](../reference/builtin-plugins.md#budget)). It gets no turn while that limit is
reached, says so ("The money limit of $5.00 is reached, $5.10 used"), and goes on by itself as
soon as more is allowed: with the button there, with the one in the chat, or in the settings of
the creature.

A program gives it more with `POST /api/sessions/{session_id}/drives/{drive_id}/go-on` and ends
it with `/finish` ([all routes](../reference/http-routes.md)).

## Stop, pause and go on

**Stop** pauses every Drive of that creature that goes on by itself (`paused`, with the reason
`user_interrupted`), whether the turn you stopped was one of the Drive, an answer to you, or the Drive was
resting.

The pause lasts until you are back. Your next message to that creature
(or an edit or regenerate) resumes the Drive and delivers it again after
that turn, so stopping one reply does not silently end the Drive. To keep
it stopped, pause it yourself with `/goal pause`: your next message does not
end an explicit pause. The start of each turn of a Drive is marked in the conversation.

A Drive that is paused, blocked, or cancelled can be made to run again by you, by
the creature it is assigned to, by a creature above that one in the team, and by
a privileged one, whoever stopped it. The Drive's row says who did it and when,
its history keeps every change, and you can pause it again at any time. When a
creature undoes a stop of yours, a card in its chat tells you, and the creature
is asked to say why.

After a restart of KT an active Drive goes on. The creature is told that the attempt before may have done
something already, and to look at the state of things before it repeats a step. A tool with effects outside,
such as a payment, should take the `delivery_id` of the turn as its own key against doing it twice: delivery is
[at least once](../concepts/multi-agent/drive.md#delivery-at-least-once-logically-deduplicated).

## Who decides that it is done

`policy=` in the line, or `completion_policy` of the Drive, decides who completes it:

- **`self_propose`** (default): the creature completes its own Drive when it judges the goal reached.
- **`user_confirm`**: you decide. When the creature proposes completion,
  the Drive waits: it gets no further turns, and the web page shows the
  proposal with **Approve** and **Reject**. Rejecting blocks the Drive until
  it is resumed. `/goal complete` completes it as well.
- **`verifier`**: the creature has to hand in evidence with it; without evidence it is rejected.

An active or a paused Drive can be completed; a paused one gets no further turn by it. Without an ID,
`/goal complete` selects the newest active or paused Drive on the focused creature.

## The commands

```text
/goal [set] [autonomy=manual] [policy=user_confirm] [criteria=a;b] <objective>
/goal show [id]
/goal list
/goal pause  [id]
/goal resume [id]
/goal cancel [id]
/goal complete [id]         # user-authoritative completion
/goal assign <id> <creature>
```

`/goal` acts in your name. A command without an id acts on the creature's most recent Drive
that the command fits; give an id to choose another. `/goal set` always
creates a new one, and so does a sentence without an action:
`/goal make every test pass`.

`/goal set` defaults to `autonomy=continue_when_ready`: the creature goes on
by itself until it finds the goal reached. With `autonomy=manual` it works one turn
now, and `/goal resume` wakes it for the next one.
`/goal list` shows every live Drive with a goal in the focused creature's graph and
its assignee, so a Drive assigned to another creature is still visible.
`/goal resume` makes a paused, waiting, or blocked Drive run again and gives
it a turn; on an active manual Drive it is simply the wake. With its id it
also starts a cancelled Drive again, with everything it had. Setting a new
Drive while others are still live reports those Drives; the per-creature
active-drive limit is enforced by the runtime, and the command tells you
to pause or cancel one when it is reached.

A Drive made on the page, in Python, over HTTP or by a creature with `drive_create(kind="goal")` is the same thing
as one made with `/goal`.

## The spec of a goal

`goal` is one kind of [Drive](../concepts/multi-agent/drive.md). In Python and over HTTP its `spec` is:

```python
spec = {
    "objective": "Ship the release",              # required
    "success_criteria": ["CI is green"],
    "constraints": ["No new dependencies"],
    "completion_policy": "self_propose",          # or "user_confirm", "verifier"
    "autonomy": "continue_when_ready",            # or "manual"
    "budgets": {
        "max_turns": 40,                          # each one a number or None
        "max_tool_calls": None,
        "max_walltime_s": None,
    },
}
```

Only `objective` is required; the rest defaults to `continue_when_ready`,
`self_propose` and no budgets. The autonomy is written into the spec when the
Drive is created, and a change of the spec that leaves it out keeps it. At each turn the creature reads the goal, that
it is still at it, and that it should report progress with evidence.

### Autonomy

- `continue_when_ready` (the default): the next turn begins after each one that ended.
- `manual`: one turn for each wake; then it waits for the next (`/goal resume`, **Resume** on the page, or
  a dependency that is ready).

An explicit `waiting` transition suspends Drive pursuit. By default, the periodic
scan wakes it only when configured `not_before` or `dependency_ids` conditions
are met. Without those conditions it stays waiting. When the awaited result
arrives, the assignee can use `drive_transition(status="active")` with the current
revision. This restores eligibility; delivery still follows the existing autonomy
and budget rules. A manual Drive that consumed its initial opportunity still
needs a wake such as `/goal resume` for another delivery.

`continue_when_ready` alone does not override `waiting`.
[`registrations.goal.unconditional_wake`](../reference/configuration.md#drive-settings-drive-settingsyaml)
lets Drives wake by themselves without such a condition.

## Who owns it

Who owns a Drive (and who may fully manage it) depends on the creation
path. Ownership is not assignment: the assignee pursues the work and may
make a stopped Drive run again; the owner controls the record.

| Creation path | Default owner | Default assignee | Who may fully manage it |
|---|---|---|---|
| Human `/goal set ...` | authenticated user | focused creature | user / admin; assignee may report + propose |
| Web / TUI Drive form | authenticated user | selected creature | user / admin; assignee may report + propose |
| Creature calls `drive_create(kind="goal")` | that creature | that creature | that creature / admin |
| Privileged `group_drive` create | graph or chosen actor | selected graph member | privileged graph authority / admin |
| Application Python / API | supplied service / user actor | explicit | owner / capability policy |

## Switching it off

Two switches are apart, and both are on:

| Switch | What it governs | Where it is switched |
|---|---|---|
| The kind `goal` | Whether this KT runs Drives with a goal at all | Settings → **Behaviour**, `kt config drive`, or [`drive-settings.yaml`](../reference/configuration.md#drive-settings-drive-settingsyaml); in Python `Terrarium(drive_registrations=[...])` |
| The plugin `goal` | Whether a creature has the command `/goal` | `/plugin disable goal` in its chat, or `enabled: false` under `plugins:` in its config. An `Agent` outside of a `Terrarium` starts without it. |

Without the kind, `/goal` and `drive_create(kind="goal")` say so, and Drives that are there can still be read. Without the
plugin, Drives go on and are reached through the panel, `kt drive` and the `drive_*` tools.

For everything on this KT, in the settings or in the file they write:

```yaml
# ~/.kohakuterrarium/drive-settings.yaml
registrations:
  generic:
    enabled: true
  goal:
    enabled: false
```

For one creature, in its config:

```yaml
plugins:
  - name: goal
    enabled: false
```

In Python, name the kinds an engine may run:

```python
from kohakuterrarium import Terrarium
from kohakuterrarium.terrarium.drive.registration.registration import GenericDriveRegistration

async with Terrarium(drive_registrations=[GenericDriveRegistration()]) as engine:
    creature = await engine.add_creature("@kt-biome/creatures/general")
```

## See also

- [Give a Drive back to its creature](drive-identity-recovery.md): what a Drive keeps
  and conservative repair of existing orphaned Drives.
- [Drive concept](../concepts/multi-agent/drive.md): what a Drive is, in every kind.
- [Drives in Python](programmatic-drive.md): Drives from Python, and the tools creatures have for them.
- In the code: `GoalDriveRegistration` in `kohakuterrarium.terrarium.drive.goal`, `GoalPlugin` in
  `kohakuterrarium.terrarium.drive.goal_plugin`.
- [Configuration reference](../reference/configuration.md#drive-settings-drive-settingsyaml):
  enabling the registration in `drive-settings.yaml`.
