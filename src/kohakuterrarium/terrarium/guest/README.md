# guest

A guest (in the UI: Symbiont) is an agent that runs outside KT, in its own
program, and visits one graph through `kt-link`. In the graph it is a creature:
it has a name, uses channels, sends and gets direct messages and holds the group
tools of a normal or a privileged creature. Its seat is
`external/guest.py::GuestCreature`, a creature without a reasoning loop.

It behaves like a user, not like a saved member:

- It is in `GraphTopology.guests`: it is left out of the manifest and the topology
  snapshot, its channels connect nobody, and removing it never splits a graph.
- Nothing is held for it. Messages are session records; a returning guest reads
  them again from the point it knows (`record.py`).
- It leaves when it says so, when it is removed, or after `LEAVES_AFTER` seconds
  without contact, without an open question and with every word of the user read. Its next
  request seats it again under the same id.
- The session file names its guests until they are gone for good (`session/store/records/guests.py`):
  the door finds a merged session by that, and `seat_who_asks` seats those with an open
  question again when the session is resumed.

| File | Content |
|---|---|
| `seat.py` | take a seat, leave, leave after silence, listen to new channels |
| `record.py` | what a guest can read: every channel and its direct messages, by cursor or time |
| `given.py` | the pictures and files of its messages: their place, and their bytes for a guest on another computer |
| `talk.py` | send to a creature, a channel or the user; ask and get the answer back; put a question to the user |
| `requests.py` | the verbs of one guest request (`GUEST_VERBS`) |

`terrarium/service/guests.py` carries a request to the machine the graph lives on.
Keys, invitations and accounts belong to `api/link/`; nothing here knows them.
