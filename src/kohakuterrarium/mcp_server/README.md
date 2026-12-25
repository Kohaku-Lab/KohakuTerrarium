# mcp_server

KT as an MCP server (`kt mcp-serve`): other programs use KT's tools in folders the user
names, and may hand tasks to creatures and sub-agents. What a creature uses of other MCP
servers is `mcp/`.

| Module | What it holds |
|--------|---------------|
| `service.py`, `management.py` | start, stop and state of the server process |
| `endpoint.py`, `origins.py` | the address it answers at, and which tools it offers |
| `registry.py`, `workspaces.py` | the folders it may work in, each with a runtime of its own |
| `config.py`, `setup.py`, `hosting/records.py` | the settings, a change of them reviewed before it holds, the files |
| `runtime.py` | the tools, run through KT's own dispatch |
| `delegation/`, `subagent_host.py` | tasks handed to creatures and sub-agents, and their history |
| `tunnel.py`, `patience.py` | a public address, and how long to wait for it |
| `legacy.py`, `migration.py` | records of older versions taken over |
