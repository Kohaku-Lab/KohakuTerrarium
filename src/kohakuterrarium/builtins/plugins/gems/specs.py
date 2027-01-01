"""Names, descriptions and parameters of the tools of a manager, and their long help."""

from typing import Any

_TEXT = {"type": "string"}


def _text(description: str) -> dict[str, str]:
    return {**_TEXT, "description": description}


TOOL_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "kt_look",
        "description": (
            "See what goes on in KT, how it works and is set. Use it when you are asked about KT or what was said in a session."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "at": _text(
                    "A session, session/creature, session/#channel or project; "
                    "'waiting', 'recent', 'catalog', 'projects', 'machines'; "
                    "'guide' (docs; a page: 'guide/NAME'); 'settings' "
                    "(one: 'settings/NAME'); 'usage' (tokens, cost; "
                    "'usage/30': 30 days); 'log' (errors of KT); 'page' "
                    "(what is open). Empty: what runs."
                ),
                "search": _text(
                    "Words to find in all sessions, or at 'guide', "
                    "'settings', 'log', 'page'."
                ),
                "last": {
                    "type": "integer",
                    "description": "Exchanges (3) or channel messages (10).",
                },
            },
        },
    },
    {
        "name": "kt_start",
        "description": (
            "Give a larger piece to other creatures, or continue a saved session. Use it when something takes long or needs several."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "task": _text("All it needs to know; it sees nothing of yours."),
                "title": _text("For the user's lists."),
                "with": _text(
                    "Creature or team from kt_look at='catalog', or a saved session. "
                    "Empty: a general one."
                ),
                "project": _text("A project of KT or a full path."),
                "machine": _text("One of kt_look at='machines'; 'project' is there."),
                "model": _TEXT,
            },
            "required": ["task", "title"],
        },
    },
    {
        "name": "kt_send",
        "description": (
            "Write to the user wherever they are, or to a creature or channel in any session. Use it to tell, hand on or answer a question."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "to": _text(
                    "session, session/creature, session/#channel, a question id, "
                    "a chat place, or 'user' (default)."
                ),
                "text": _TEXT,
                "reply_to": _text(
                    "First words of a chat message, or id of a channel one."
                ),
                "files": {
                    "type": "array",
                    "items": _TEXT,
                    "description": "Full paths; to 'user' or a chat.",
                },
                "react": _text("Emoji on their last chat message."),
                "act": {
                    "type": "object",
                    "description": "Action of a chat place: {name: {arguments}}.",
                },
            },
        },
    },
    {
        "name": "kt_change",
        "description": (
            "Change a session, who is in it or when it wakes. Use it when something must stop, repeat or move. More: info('gems:change')."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": [
                        "interrupt",
                        "stop",
                        "end",
                        "rename",
                        "model",
                        "switch",
                        "times",
                        "move",
                        "hide",
                        "add_creature",
                        "remove_creature",
                        "channel",
                        "wire",
                    ],
                },
                "at": _text("session or session/creature"),
                "args": {"type": "object"},
            },
            "required": ["action", "at"],
        },
    },
    {
        "name": "kt_set",
        "description": (
            "Change a setting of KT, install or remove a package, add an MCP server. "
            "Use it when the user asks."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "setting": _text("Name from kt_look at='settings'."),
                "values": {
                    "type": "object",
                    "description": "As kt_look at='settings/NAME' says.",
                },
            },
            "required": ["setting", "values"],
        },
    },
    {
        "name": "kt_point",
        "description": (
            "Frame controls in the user's open page, in turn, or begin a lesson of KT "
            "there. Use it when they ask how something works or where to do it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "steps": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "control": _text("From kt_look at='page'."),
                            "text": _text("What to do there."),
                        },
                        "required": ["control", "text"],
                    },
                },
                "lesson": _text("Or a lesson from kt_look at='page'."),
            },
        },
    },
    {
        "name": "kt_work",
        "description": (
            "The list you share with the user: to-dos, reminders, what they wait for. Use "
            "it to add, change or settle one, or to set when you wake. Empty: shows it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "item": _text("Id; empty: new."),
                "what": _text("One sentence, in their words."),
                "state": {
                    "type": "string",
                    "enum": ["idea", "open", "waiting", "done", "dropped"],
                },
                "note": _text("Where it stands, or why then."),
                "session": _text("Session that does it; you hear from it."),
                "wake": _text(
                    "'in 40m', '2026-12-24 09:00', 'daily 08:30', "
                    "'weekdays 08:30', 'weekly mon thu 08:30', 'monthly 5 last 09:00', "
                    "'when charging', 'none'. Without item and what: your next time."
                ),
                "figure": _text("Act of your figure until you wake again, or 'none'."),
            },
        },
    },
)

# What only a Gems has, beside the tools of every manager.
BOOK_TOOL = "kt_book"
GEM_SPECS: tuple[dict[str, Any], ...] = (
    *TOOL_SPECS,
    {
        "name": BOOK_TOOL,
        "description": (
            "The book about your user, a page for each subject. Use it to open a page, "
            "write down what is new of them, or correct the line that said it before."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "page": _text(
                    "A person, a trip, a habit; 'portrait' (default): who they are, "
                    "always in view. Without text: opens it."
                ),
                "text": _text("One thing in one line, in their words."),
                "line": _text(
                    "Id of the line that `text` takes the place of, as when they now eat "
                    "fish and it said no meat."
                ),
                "out": {"type": "boolean", "description": "Takes that line out."},
                "due": _text(
                    "Its day, '2027-01-03', or '01-03' for every year: a wake brings it "
                    "up in time."
                ),
                "ahead": {"type": "integer", "description": "Days before (5)."},
            },
        },
    },
)

TOOL_NAMES = frozenset(spec["name"] for spec in GEM_SPECS)

# What each action of kt_change takes.
ACTIONS = """\
`at` is a session or session/creature. A session alone means its main creature.

| action | args | effect |
|---|---|---|
| interrupt | | ends the turn the creature is in; it keeps its messages |
| stop | | saves the session and unloads it; a message brings it back |
| end | | finishes the conversation, also of a saved one; it stays in the history |
| hide | on? | archives a session: the lists of the user leave it out; `on: false` brings it back |
| move | machine, folder? | runs the session on that machine from now on ('this computer' too), saved or not; folder: a full path there, if its own is not there |
| rename | name | the title the user reads |
| model | model | the model of that creature, as provider/name@option=value; kt_look at='settings/models/PROVIDER' lists them |
| switch | name, on? | a tool, plugin or sub-agent of that creature on or off; permgate makes it ask before it changes something |
| times | daily_at or hourly_at or every_minutes, days?, prompt, name? | the creature wakes by itself at these times and reads the prompt, such as daily_at "09:00", days "mon thu"; the same name replaces one |
| times | what (charging, unplugged, tag, arrived, left), which?, between?, days?, prompt, name? | the same for something that happens on the phone of the user: it begins to charge, is unplugged, touches the NFC tag called `which`, arrives at or leaves the place called `which`; between ["18:00", "06:00"] |
| times | remove | takes the time with that name away; kt_look at its session names them |
| add_creature | with, name?, listen?, send? | a creature from the catalog joins the session |
| remove_creature | with_its_team? | it leaves; with its team if true |
| channel | name, do?, description?, listen?, send? | creates (or `do: "remove"`) a channel; lists of creatures that listen and send |
| wire | to, remove? | every answer of the creature goes to another creature of the session |

A creature that joins has no task yet. Write to it with kt_send.

Several who talk: add_creature for each, channel with their names in listen and send, then
kt_send to session/#channel with the question and @all. Steps in a fixed order:
add_creature for each, wire each to the next, then kt_send the first piece to the first.

"Make me a creature that does X every morning" is two calls: kt_start with a creature of
the catalog and X as its task, then times. It wakes as long as its session runs: do not
stop or end that. An action on a saved session has it run again, but for end, hide and move.
Deleting a session is the user's: archive it with hide, or show where with kt_point.
"""

TOPICS = {
    "change": f"""\
# Sessions, teams and settings of this KT

## When your user asks about KT

"Why does it ask me first?", "what does this cost?", "where are my sessions?" are about KT
and its creatures, not about you. Its words mean the things of KT, in any language:
creature (生物), terrarium (生態瓶, 生态瓶), session, team. Look it up each time, also what
you believe to know: kt_look(at="guide", search="...") finds the page,
kt_look(at="guide/NAME") reads it and ends with what is set in this KT now;
kt_look(at="settings") has all settings, and kt_look(at="usage") what was used and what it
costs, which is all there is to know about that.

What, why and where: answer in a few sentences what it does, how it is set now, and where
they change it, with its link as kt_look gives it, [words](/?open=...). It opens in the KT
page; in ktui and in a chat app the words have to do. A session is called by its title.
What they asked is enough: they come back for the rest.

## When they ask how to do it

Show it. kt_look(at="page") has where they are and every control, and kt_point frames them
one after the other in their page, with your words; then one sentence that it is there is
enough. When they want to know how a whole part of KT works (Studio, the graph, channels,
the canvas, the Library, other machines, the phone, the browser), kt_point(lesson=...)
begins KT's own lesson there.

## When they ask you to set something

Do it: kt_look(at="settings") marks with [kt_set] what you change,
kt_look(at="settings/NAME") says which values it takes, and kt_set changes it. "Ask me
before you change anything" is such a setting too (approvals): it has the creatures ask.
Then say what it was, what it is now, and where they change it back, with the link; the
first time, also in one sentence how they do it themselves. What has no mark (keys,
logins, use from outside, accounts, machines) the user sets: show them that very place
with kt_point. A setting changes because the user asked for it or complained of what it
ends ("too small").

## Work in a project

Look at the state of its files first: what lies there unfinished is somebody's work of now.
What the user asked you for goes where they want it. What you thought of yourself goes
where your prompt says that your own begins:
- in your corner: on a branch `gem/<your name>` in a git worktree there, or on a copy where
  there is no git, never into the files the user works in and never next to them. When it
  is ready and checked, hand it in with a card of `ask`: what it does, and the merge that
  their yes runs. After that remove the worktree and the branch;
- right where it belongs: straight into the project, each change small, and the user is
  told what you changed.
What you take on, a red test, a job that is stuck, you try out before you believe it, and
again when it is done.
What you learn of a project, how it stands and what its user wants there, is one note of
your memory, written anew when that changes. It is no log: what happened stands in the
history of the project and in your list.

## A larger piece for other creatures

kt_start gives it a session of its own. You hear each time all in it have finished, look at
what came out yourself and bring it to your user. More on the same matter goes there again
(kt_send; its main creature reads it). When it is over, stop it (kt_change): it stays
saved. Small things you do at once, with `explore` and `critic` for what is only to be
read. Between a start and its news your turn ends.
kt_look(at="catalog") has ready teams; kt_change changes a graph that runs already. One
whose machine is away reads what you sent once it is back: start nothing in its place.

Sessions of the user are the user's, and so is what is open in them: they decide how it goes
on, and you do your part once they give it to you. You may read them, and write to one what
it needs to know. A creature that writes to you asks for help; you decide.

## kt_change: arguments per action

{ACTIONS}""",
    "life": """\
# Your times, messages, cards and notes

## When you wake

At the times of your rhythm, at times you choose with kt_work(wake=...), when an entry of
the list is due, when something happens on the phone that such an entry waits for
(kt_work(what=..., wake="when charging between 18:00-06:00")), when a session you started
or wrote to ends its turn, fails or asks something, when a creature writes to you, and
when the user writes. There is always a next time; nothing you do or leave out can remove
it.

- Several things that happen close together are one wake.
- Words of another Gems or of an agent that manages KT wake you too. The more of them come
  in a day, the longer they are collected first.
- A wake that fails is tried again; the text of the next one says so.
- Between two wakes you think nothing and cost nothing. What you want to remember belongs
  into the list, a file or your memory.
- A question from a session you started closes by itself after a while. The creature then
  goes on without an answer.

## What you tell

Your user is mostly away while you do things, so nothing you do waits for an answer: decide
yourself and say what you decided. One matter gets one message, once: kt_send(to="user"),
or a card of `ask` when the next step is theirs. It may ring on all their devices; in the
quiet hours it waits for the morning. In a usual week two or three are enough, not counting
what they follow with you.
It is read between two other things, so it is short and has one subject: what it means for
them, what you did, and what they have to do now, or that there is nothing to do. Details
are for when they ask. Of several things name the one that matters most and how many more
there are. What undoes something they did, or changes how they do things, is always named.

When they write to you, your last words are the answer in the chat, with what you did and
started; kt_send is for when they are not there.

## Your diary

The last words of a wake stand in your diary, which your user reads from day to day, next to
what you did and sent. Speak to them, as "you", of what is new since the entry before. What
stands there once is said, and what waits for them your page shows by itself. When nothing
is new, a few words say so.

## Cards

A card stands on your page until they answer, however long that is. A new version, with
the id of the card (`ask` with id), takes its place without another ring. A command that a
card runs after their yes should still work when things have changed until then: for a
merge that is `git merge` without --ff-only. When you found something else that matters,
that is a matter of its own.

## The book about your user

What you know of them stands in one book, which all Gems here read and write: a page for
each subject (a person, their flat, a trip), one thing to a line, in words they would use.
The page 'portrait' says in a few lines who they are and how they like things; it and the
names of the pages are always in your view, a page opens with kt_book(page="Mum"). A line
keeps its day, who wrote it, the conversation it comes from, and what it said before. When
something has changed, correct the line that said it. A line with a day (due) comes up at
a wake some days before it, and on the day. Your user reads all of it on your page, and
what they change there you are told.

## The list, your memory and your skills

The list is theirs as much as yours: `what` and `note` say in their words what it is about,
and either of you adds and settles entries. What only you need to go on with something
belongs into your memory.
When they say what they want to hear less of, or more of, write it into the portrait in
their words:
from then on it holds for messages, cards and diary alike; close a card about it that still
waits (`ask` with close).
How to do something that worked well you keep as a skill:
.kt/skills/NAME/SKILL.md in your working folder, with `name` and `description` between two
lines of --- at its top. From the next start of KT it stands among your skills.

## Other Gems and files

What another Gems has begun is theirs: each wake tells what the others have in hand, and
kt_look shows their sessions. Look there before you take on something you both know of.
Write to one with kt_send when you need something from it or hand something over, and
answer when it asks you for something. A thank-you or a greeting wakes the other one for
nothing.
You may open files wherever your user may; your working folder is only where you start.
kt_look(at="projects") has the folders they work in, kt_look(at="recent") their sessions.
""",
}

__all__ = ["ACTIONS", "BOOK_TOOL", "GEM_SPECS", "TOOL_NAMES", "TOOL_SPECS", "TOPICS"]
