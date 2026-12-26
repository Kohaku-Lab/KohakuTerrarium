---
title: Drives and /goal
summary: Give a creature a Drive, a piece of work it keeps at over many turns until its goal is reached. The /goal command, who may change a Drive, when it counts as completed, budgets, and what happens after a stop or a crash.
tags:
  - guides
  - goal
  - drive
---

# Drives and /goal

A Drive is something a creature keeps working on over many turns until its goal is
reached. Type this in the chat of any creature:

```text
/goal make every test in this folder pass
```

It goes on by itself, one turn after another, until it finds the goal reached
([who decides that](#completion-is-authoritative-per-policy)). **Stop** holds it
until your next message, `/goal pause` until you resume it.

`/goal` needs no setup: it is on in the page, the desktop app, ktui, `kt run` and
a `Terrarium` of your own. It is a composition on top of the generic
[Drive](../concepts/multi-agent/drive.md) runtime: `GoalPlugin`
(`kohakuterrarium.terrarium.drive.goal_plugin`) adds the command, and
`GoalDriveRegistration` (`kohakuterrarium.terrarium.drive.goal`) the kind of Drive
called `goal`. Everything `/goal` does is also reachable through the Drive tools
and APIs in the [programmatic guide](programmatic-drive.md).

## Where to set it

| To do | Web page, desktop app | ktui | Command line, files |
|---|---|---|---|
| Allow Drives with a goal on this KT, or not | Settings → **Behaviour** → **Advanced** → **Drives** → `goal` | | `kt config drive set registration:goal off` |
| Take `/goal` from a creature | `/plugin disable goal` in its chat | the same | `plugins:` in its config |
| Start a Drive | `/goal <objective>` in the chat, or **Drives** → **New Drive** | `/goal <objective>`, or `n` on the Work page (`alt+3`) | |
| Pause, change or end it | **Drives** | Work | `kt drive` |
| Let one that stopped go on, or call it done | Its card at the end of the chat, in **For you to decide** and on its own page | Work → **Needs you** | |

## Two independent toggles

A Drive with a goal rests on **two separate switches**, both on. Turning one off leaves the other as it is.

| Toggle | What it is | Where it is switched |
|---|---|---|
| The `goal` **registration** | The deterministic `kind="goal"` policy: schema, autonomy-aware readiness, projection, terminal verifier. | [Drive settings](../reference/configuration.md#drive-settings-drive-settingsyaml); in Python, `Terrarium(drive_registrations=[...])` without it. |
| `GoalPlugin` | The built-in plugin that contributes the `/goal` command. | `/plugin disable goal` in the chat, or `enabled: false` in a creature's `plugins:`. A bare `Agent` outside a `Terrarium` starts without it. |

- **Kind disabled** → `drive_create(kind="goal")` and `/goal
  set` fail closed with a clear message; any Drive records already in the
  store stay inspectable.
- **Plugin disabled** → `/goal` disappears from every command inventory;
  Drives created earlier keep running under the (still-enabled)
  registration, manageable through the generic Drive surfaces.

This separation is deliberate: the runtime-executable policy (the
registration) is an operator/Settings decision, while `/goal` UX is a
per-creature plugin decision. One is *what kinds the node may run*; the
other is *whether this creature offers the slash command*.

## Switching it off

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

## The `/goal` command set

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

`/goal` always acts as the **authenticated user** actor — never as the
plugin's or the creature's identity — and resolves the
`TerrariumService` plus the focused creature from trusted command
context. It never accepts an actor string from the command text, and it
stores no state of its own: every `show` / `list` reads live Drive
state. A command without an id acts on the creature's most recent Drive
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

The command is only UI. It calls the same `TerrariumService` methods
that Python, HTTP, the web panel, and the generic Drive tools call, so a
Drive created through `/goal` is identical to one created any other way.

## GoalSpec

`goal` is a Drive kind, not a redefinition of Drive. Its `spec` is:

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
Drive is created, and a change of the spec that leaves it out keeps it. The Drive
core never parses the objective or judges the criteria — that is the
creature's job. The projection the creature receives each turn tells it
that this is a *continuing commitment, not a request to invent a new
objective*, to report material progress with evidence, and to *propose*
completion with evidence rather than assert it.

### Autonomy drives continuation (there is no GoalRunner)

- `continue_when_ready` (the default) — after each settled turn the registration's
  readiness re-arms, so the generic Drive dispatcher emits the next
  ordinary Drive event. Continuation is the dispatcher reacting to
  readiness, **not** a special agent loop.
- `manual` — the Drive is worked once per wake and then waits; an
  authorized actor must wake it again (`/goal resume`, "Resume" in an app, or
  a dependency becoming ready).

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

A Drive that is paused, blocked, or cancelled can be made to run again by you, by
the creature it is assigned to, by a creature above that one in the team, and by
a privileged one, whoever stopped it. The Drive's row says who did it and when,
its history keeps every change, and you can pause it again at any time. When a
creature undoes a stop of yours, a card in its chat tells you, and the creature
is asked to say why.

## Ownership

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

Because a user-owned Drive is assigned to *another* actor (the creature),
`/goal set` and `/goal assign` are graph-authority operations. The local
operator console supplies an explicit, audited operator elevation for
those two verbs; every other verb (`show` / `list` / `pause` / `resume`
/ `cancel` / `complete`) runs as the plain user owner and needs no
elevation.

## Completion is authoritative, per policy

`/goal complete` (and any completion) goes through a **proposal**, and
the `goal` registration's `completion_policy` decides what finalizes it:

- **`self_propose`** — an authorized proposal is accepted directly. The
  creature can complete its own Drive when it judges the objective met.
- **`user_confirm`** — you decide. When the creature proposes completion,
  the Drive waits: it gets no further turns, and the web page shows the
  proposal with **Approve** and **Reject**. Rejecting blocks the Drive until
  it is resumed. `/goal complete` completes it as well.
- **`verifier`** — the proposal must carry non-empty evidence; an
  evidence-less completion is rejected.

Terrarium never decides whether the objective was truly achieved. It
only applies a transition that an authorized, policy-satisfying proposal
earned.

An active or paused Drive can be completed through the same proposal path.
Completing a paused Drive does not reactivate it or schedule another turn;
the completion policy and authorization checks still apply. Without an ID,
`/goal complete` selects the newest active or paused Drive on the focused creature.

## A Drive that gets nothing done waits longer

With `continue_when_ready` the next turn begins when the last one ends. A turn
got nothing done when it ran no tool besides the Drive tools and said less than
1000 characters. After two such turns in a row the Drive waits a minute before
the next one, then two, four and so on, at most an hour. The web page shows
when it goes on. It goes on at once when the creature gets any other turn, such
as your message or a timer, when you change or wake the Drive, and after the next turn
that does something the pause is over.

## A Drive waits for the work its creature gave away

When the creature ends its turn while creatures it spawned, or its own background
jobs, still work, the Drive gives it no further turn. It goes on when one of them
writes to it, ends or fails, and at the latest when none of them works any more.
This holds for creatures on other machines too; one whose machine is away counts
as working. A server that runs in the background and only waits for connections is
not waited for. You can always give the Drive a turn yourself.

Meanwhile every list shows what it waits for in place of "active", with the sign of
something at work: "waits for scout and writer", "waits for a command", with more than three
"waits for scout, writer and 2 more". The status itself stays `active`.

## Budgets pause, they never complete

A Drive's `budgets` bound how far `continue_when_ready` autonomy runs
before it must stop and check in. Turns, tool calls and seconds are those of the
turns the Drive itself started. When a budget is exhausted:

- readiness stops re-arming, with an observable reason like
  `turn budget exhausted (3/3)`;
- the creature is guided to **propose a pause or block**;
- the Drive is **never** marked `completed` because a budget ran out.

Budget exhaustion is a "stop and ask", not a success. This is a hard
rule across the whole Drive runtime.

The status stays `active`, but no page calls such a Drive active: it reads **stopped**, with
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

## Interrupting pauses the Drive

Stop means stop. When the user interrupts a turn that a Drive delivery
started, the runtime acknowledges that delivery with reason
`user_interrupted` and moves the Drive to `paused` with the same status
reason. A `continue_when_ready` Drive therefore does **not** re-arm on
the next readiness scan, and a delivery that was still queued behind the
interrupted turn is settled the same way instead of being retried. When you
stop a turn that no Drive started, such as the answer to a message of yours, or
press Stop while a Drive rests, every Drive of that creature that goes on by
itself is paused the same way: after a stop the creature starts no turn for a Drive.

The pause lasts until you are back. Your next message to that creature
(or an edit or regenerate) resumes the Drive and delivers it again after
that turn, so stopping one reply does not silently end the Drive. To keep
it stopped, pause it yourself with `/goal pause`: your next message does not
end an explicit pause. `/goal resume` (or a
wake through the generic Drive surfaces) also resumes it. Every surface marks the start of a
drive-triggered turn in the transcript with the Drive id and delivery
reason, so a turn the creature did not start from user input is never
silent.

## Recovery is honest

A Drive is durable, so a creature can be interrupted mid-pursuit (a stop,
a crash). On restart, after the
[restoration barrier](../concepts/multi-agent/drive.md#the-restoration-barrier),
the still-active Drive comes back as a recovery event whose guidance is
explicit:

> A previous attempt may have executed side effects. Inspect current state and
> reconcile before repeating actions. Use the delivery ID as an idempotency key
> where supported.

The framework never tells the creature to blindly replay, and it never
softens this warning. If a step of a Drive has external effects that must not
double-apply, the tool doing them should use its own idempotency key —
the delivery context exposes `delivery_id` for that. Delivery is
[at least once, not exactly once](../concepts/multi-agent/drive.md#delivery-at-least-once-logically-deduplicated).

## Without GoalPlugin

Because `/goal` is only a convenience, a user who has enabled the `goal`
registration but not the plugin can still:

- create a `goal` (or `generic`) Drive through Python / API / CLI / web;
- ask the creature to call `drive_create(kind="goal")` itself;
- have the creature manage its own caller-owned Drive through the generic
  `drive_*` tools;
- inspect and manage authorized Drives through the generic Drive surfaces.

`/goal` is optional syntax and UX layered on top — not the capability
boundary.

## See also

- [Drive identity recovery](drive-identity-recovery.md): session-stop guarantees
  and conservative repair of existing orphaned Drives.
- [Drive concept](../concepts/multi-agent/drive.md): the runtime `/goal`
  composes over.
- [Programmatic Drive](programmatic-drive.md): the generic tools and
  service APIs `/goal` calls under the hood.
- The built-in implementation: `GoalDriveRegistration` + the GoalSpec
  helpers in `kohakuterrarium.terrarium.drive.goal`; `GoalPlugin` + the
  `/goal` command in `kohakuterrarium.terrarium.drive.goal_plugin`.
- [Configuration reference](../reference/configuration.md#drive-settings-drive-settingsyaml):
  enabling the registration in `drive-settings.yaml`.
