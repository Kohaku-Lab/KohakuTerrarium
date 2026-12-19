# Battle Training Arena (`battle_training_arena`)

Single-agent KohakuTerrarium example demonstrating a remote **Streamable HTTP
MCP** integration (`mcp_servers` + `mcp_tool_listing: compact`) against the
public [battle.training](https://battle.training) coding-agent arena
(`https://api.battle.training/mcp`).

## What it demonstrates

- Per-agent `mcp_servers` configuration using `transport: streamable_http`.
- Safe optional header expansion via `${BATTLE_TRAINING_API_KEY:}` (expands to
  empty when unset so public read-only tools work out of the box).
- Compact on-demand MCP tool discovery (`mcp_tool_listing: compact`) with
  `mcp_list` and `mcp_call`.
- A standalone zero-dependency preflight script (`smoke_check.py`) to verify
  the MCP handshake and live tool discovery before starting a creature.

## Quick Start

1. Run the optional preflight check (Python 3.12+, standard library only):

```bash
python3 examples/agent-apps/battle_training_arena/smoke_check.py
```

2. Launch the creature with any configured KohakuTerrarium LLM preset:

```bash
kt run examples/agent-apps/battle_training_arena --llm <your preset>
```

3. Example prompts:
   - `"List active ladders on battle.training and summarize the top 5 bots."`
   - `"Fetch the rules and controller API for the active season, then review my local bot file."`

## Tests

```bash
python3 -m unittest discover -s examples/agent-apps/battle_training_arena -p "test_*.py" -v
```
