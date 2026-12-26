# `api.places`: where creatures work

| Part | What it does |
|---|---|
| `routes.py` | `/api/places`: the saved places, whether one answers, containers, folders there, the line for a machine that calls |
| `door.py` | `/hand/...`: the script a machine fetches, the WebSocket it lends its hands over |

`door.py` is the outermost part of the app. The code in the address is what lets a machine
in, so it asks for no login; the gate of the entrance passes the same paths on
(`api/remote_access/entrance/gate.py`). A code brings one machine in within five minutes.
A machine that was cut off comes back with a token of its own, which lives in the memory
of this server: after a restart the user pastes a new line.

A caller lends its hands and nothing else: nothing it sends is read as a request to KT.
