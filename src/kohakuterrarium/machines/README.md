# machines

What runs at both ends of the line that `laboratory/` draws between machines.
`laboratory/` carries messages and knows nothing of creatures; this package does.

| Path | Description |
| --- | --- |
| `node/` | `HostNode`: engine, service and workers of one host, in this process or in one of its own (`apart/`). `directory.py` tells the host what that process runs, `stirring.py` knows when that may have changed: a request that is not named there as only reading counts as a change. |
| `answers/` | What a worker does when the host asks: `terrarium/` for the engine, `studio/` for everything around it. |
| `passing.py` | Which failures pass by themselves and which need somebody. |
| `identity_cache.py` | Keys and settings a worker has from its host, and for how long. |
| `profile_record.py` | One model preset as it is sent to a worker. |
