# attention

Who reads a channel message at once, and who later. Every listener receives every
message as an event of its inbox; this package decides only when that event opens a turn.
The rule itself, its fields and what may stand in a config are in
`core/config/attention.py`; what a user sees of it is in
`docs/en/reference/configuration.md`, "When a channel message is read".

| Module | What it is |
|---|---|
| `named.py` | whom a text names with `@`, not in code or quotes, also under a former name |
| `hearers.py` | who listens to a channel, on this machine and on the others, and who is active there |
| `stamp.py` | writes `ChannelMessage.attention` when a message is sent |
| `rule.py` | the rule of one creature in one channel, and whether it reads a message at once |
| `watch.py` | puts the rule on the channel triggers of an engine and follows its changes |
| `earlier.py` | what a new listener is given of the messages from before it came |
| `settings.py` | the default of the whole KT (`attention.json`) |

## The mark on a message

The sender's engine writes `{"named": ids, "now": ids}` once, so that all machines agree;
`"*"` stands for everyone. `named` are those called with `@` or answered, `now` those who
read it at once under the mode `addressed`: of a creature's message the only other listener,
not counting the root of a recipe, which listens to every channel to follow the team.
For a creature that wakes at times of its own (`reads_later.is_resting` is set, as for a
Gems) `now: "*"` is no reason to wake, nor is what waits; while it rests only `named` is.
A message without the mark is read at once.

`"open": true` stands there while another machine has not said yet who listens on it, and
the text names or answers somebody unknown here. The machine that receives it then looks
again for its own listeners. Machines tell each other their listeners with the message
`listeners` (`laboratory/adapters/terrarium/listeners.py`).

## Who comes later

A creature that begins to listen gets the open messages of the channel: those of the last
200 that nobody answered with `reply_to`, that are no answer themselves and name nobody
else. One that names it, or answers it, is read at once; of the others the last 20 wait for
its next turn. With a first task on the way all wait for that. It gets nothing from before
its own last message there or before it left the channel. `will_join` notes what only the
one that wires it knows; the host sends a machine the messages of the others with it
(`multi_node/earlier.py`).

## Reading later

The event carries `later` in its context and waits in the inbox of the agent like any
other. `agent.reads_later` (`core/agent/turn/later.py`) opens the turn for it when the
channel is quiet or enough wait. A running turn takes it at its next boundary, and any
other turn takes it along. It is kept in the session until it was read.
