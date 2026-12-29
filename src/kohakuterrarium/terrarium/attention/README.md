# attention

Who reads a channel message at once, and who later. Every listener receives every
message as an event of its inbox; this package decides only when that event opens a turn.
The rule itself, its fields and what may stand in a config are in
`core/config/attention.py`; what a user sees of it is in
`docs/en/reference/configuration.md`, "When a channel message is read".

| Module | What it is |
|---|---|
| `asked.py` | whether a message is for one creature, which is to answer it |
| `named.py` | whom a text names with `@`, not in code or quotes, also under a former name |
| `hearers.py` | who listens to a channel, on this machine and on the others, and who is active there |
| `stamp.py` | writes `ChannelMessage.attention` when a message is sent |
| `rule.py` | the rule of one creature in one channel, and whether it reads a message at once |
| `watch.py` | puts the rule on the channel triggers of an engine and follows its changes |
| `outside.py` | who writes in a channel, or is called there, without being of the graph |
| `own_ways.py` | how a creature answers that has other tools for it than those of a group |
| `earlier.py` | what a new listener is given of the messages from before it came |
| `settings.py` | the default of the whole KT (`attention.json`) |

## The mark on a message

The sender's engine writes `{"named": ids, "now": ids}` once, so that all machines agree;
`"*"` stands for everyone. `named` are those called with `@` or answered, `now` those who
read it at once under the mode `addressed`: of a creature's message the only other listener,
not counting the root of a recipe, which listens to every channel to follow the team.
While a machine has not said yet who listens there and only one other is known, everyone
reads it at once.
For a creature that wakes at times of its own (`reads_later.is_resting` is set, as for a
Gems) `now: "*"` is no reason to wake, nor is what waits; while it rests only `named` is.
A message without the mark is read at once.

`"open": true` stands there while the text names or answers somebody unknown here, or nobody
is known to listen at all: another machine may have a listener that is not told of yet. The
machine that receives it then looks again for its own listeners; whom the sender's engine put
under `now` stays there unless somebody is named.

Machines tell each other their listeners with the message `listeners`
(`machines/answers/terrarium/listeners.py`); what one told before does not count any more
once it subscribes again, or once the graph here has ended. Whoever connects, parts or starts
a listener, by a tool too, goes on once the other machines know it (`tell_listeners`), so
that a message sent after that is marked by who listens then.

## Whom the user calls from outside

A Gems or a Symbiont that looks after the whole KT is no member of a graph. What it writes in
a channel has a `sender_id` of its own (`outside.py`), and a message of the user that names or
answers one has `"outside": {id: name}` in its mark. On both, `now` is empty: who is named
beside it reads at once, everyone else with whatever turn comes next, and no quiet time opens one for
it (`core/events.py:WITH_NEXT`). A listener whose mode is `everyone` reads it at once as well. The
server says whom the user calls (`studio/manage/calling.py`); a graph does not know the names.
A creature that names such a one is told in the result to use `group_send`.

## Who comes later

A creature that begins to listen gets the open messages of the channel: those of the last
200 that nobody answered with `reply_to`, that are no answer themselves and name nobody
else. One that names it, or answers it, is read at once; of the others the last 20 wait for
its next turn. With a first task on the way all wait for that. It gets nothing from before
its own last message there or before it left the channel. `will_join` notes what only the
one that wires it knows; the host sends a machine the messages of the others with it
(`multi_node/channels/earlier.py`).

## Who reads it too

Under a message that names nobody, each creature that reads it at once finds the names of
the others that do ("scout and writer read this now too"). One that reads alone, or later,
finds nothing (`also_read_by` in `stamp.py`, `channel_text.py`).

## Messages that crossed

A creature reads between two steps, so what it writes may not know what was said just
before. Under a message whose sender had not read the reader's last one in the channel
stands "(scout had not read your last message here when writing this.)". `stamp` notes
whose messages the sender had still to read (`unread`); what was written before the reader's
own last message is seen when it is read (`core/agent/turn/crossed.py`).

## Somebody waits for it

A creature whose creator still waits for its answer has nothing else to do between two
turns: what waits for it then is read at once (`reads_later.is_awaited`). When its last turn
was itself opened to read what waited, the usual time holds, so that two such creatures do
not answer each other for ever. What it writes on a channel without a name is for its
creator at once while it owes that one an answer; a message that names somebody else is
not, and does not count as a word to the creator. What *others* have yet to read does not keep the creator waiting
(`spawn/answer.py`).

## Reading later

The event carries `later` in its context and waits in the inbox of the agent like any
other. `agent.reads_later` (`core/agent/turn/later.py`) opens the turn for it when the
channel is quiet or enough wait. A running turn takes it at its next boundary, and any
other turn takes it along. It is kept in the session until it was read. What the members of
a stopped team have not read waits for another turn or for "read now", and is shown as read
later too.
