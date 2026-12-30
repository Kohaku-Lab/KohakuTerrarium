# machines

What runs at both ends of the line that `laboratory/` draws between machines.
`laboratory/` carries messages and knows nothing of creatures; this package does.

| Path | Description |
| --- | --- |
| `node/` | `HostNode`: engine, service and workers of one host, in this process or in one of its own (`apart/`). `directory.py` tells the host what that process runs, `stirring.py` knows when that may have changed: a request that is not named there as only reading counts as a change. |
| `answers/` | What a worker does when the host asks: `terrarium/` for the engine, `studio/` for everything around it. |
| `joined/` | This computer as a machine of hosts it was paired with: asking one with a code (`asking.py`), the folders and starts of the workers (`places.py`), the same step by step for a page (`joining.py`). |
| `by_ssh/` | Servers that are machines by the user's SSH alone. `servers.py` keeps them all, `holding.py` says which of several KTs does, `server.py` the line to one and its steps, `bringing.py` installs KT there from what `packed.py` makes of the KT here, `own_key.py` puts a key of the user at a server that wants a password, in their terminal, `line.py` and `flow.py` carry the laboratory inside the SSH line. `there/` runs at the server, sent as text by `hypha/`: standard library only. |
| `passing.py` | Which failures pass by themselves and which need somebody. |
| `identity_cache.py` | Keys and settings a worker has from its host, and for how long. |
| `profile_record.py` | One model preset as it is sent to a worker. |
