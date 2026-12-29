"""Names, descriptions and parameters of the tools of a manager, and their long help."""

from typing import Any

_TEXT = {"type": "string"}


def _text(description: str) -> dict[str, str]:
    return {**_TEXT, "description": description}


TOOL_SPECS: tuple[dict[str, Any], ...] = (
    {
        "name": "kt_look",
        "description": (
            "See what goes on in KT, how it works and is set. Use it before you "
            "answer about work or KT, start work or change a session."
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
            "Start a session of one creature or a team with a task, or continue a saved "
            "one. Use it when work should run on its own."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "task": _text("All it needs to know; it sees nothing of yours."),
                "title": _text("For the user's lists."),
                "with": _text(
                    "Creature or team from kt_look at='catalog', or a saved session. "
                    "Empty: one with files and commands."
                ),
                "project": _text("Project or full path."),
                "machine": _text("One of kt_look at='machines'; 'project' is there."),
                "model": _TEXT,
            },
            "required": ["task", "title"],
        },
    },
    {
        "name": "kt_send",
        "description": (
            "Write to a creature or channel in any session, or to the user. Use it to "
            "hand on, correct, answer a waiting question or report a result."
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
            "Change a session, its graph or when creatures wake. Use it when work "
            "must stop, repeat, move or grow. More: info('gems:change')."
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
            "Keep the list the user sees and choose when you wake. Use it when you take "
            "on, change or finish something, or set your next time. Empty: shows it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "item": _text("Id; empty: new."),
                "what": _text("One sentence."),
                "state": {
                    "type": "string",
                    "enum": ["idea", "open", "waiting", "done", "dropped"],
                },
                "note": _text("Where it stands, what came out, or why then."),
                "session": _text("Session working on it; you hear from it."),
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

TOOL_NAMES = frozenset(spec["name"] for spec in TOOL_SPECS)

TOPICS = {
    "change": """\
# kt_change: arguments per action

`at` is a session or session/creature. A session alone means its main creature.

| action | args | effect |
|---|---|---|
| interrupt | | ends the turn the creature is in; it keeps its messages |
| stop | | saves the session and unloads it; a message brings it back |
| end | | finishes the conversation, also of a saved one; it stays in the history |
| hide | on? | puts a session away: the lists of the user leave it out; `on: false` brings it back |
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
Deleting a session for good is the user's: hide it, or show where with kt_point.
""",
    "life": """\
# How your life runs

You wake at the times of your rhythm, at times you choose with kt_work(wake=...), when
an entry of your list is due, when something happens on the phone that such an entry waits
for (kt_work(what=..., wake="when charging between 18:00-06:00")), when a session you started or wrote to ends its turn,
fails or asks something, when a creature writes to you, and when the user writes.
There is always a next time; nothing you do or leave out can remove it.

- Several things that happen close together are one wake.
- Words of another Gems or of an agent that manages KT wake you too. The more of them come
  in a day, the longer they are collected first.
- A wake that fails is tried again; the text of the next one says so.
- Between two wakes you think nothing and cost nothing. What you want to remember
  belongs into your list, a file or your memory.
- A question from a session you started closes by itself after a while. The creature
  then goes on without an answer.
- What you tell the user with kt_send(to='user') may ring on the user's devices, but
  not in the quiet hours.
""",
}

__all__ = ["TOOL_NAMES", "TOOL_SPECS", "TOPICS"]
