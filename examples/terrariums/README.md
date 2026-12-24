# Example terrariums

Run one with `kt run examples/terrariums/<name> --mode tui`. They run on your default
model and need the `kt-biome` package (`kt install @kt-biome`), except
`novel_terrarium`.

| Recipe | Pattern |
| --- | --- |
| `novel_terrarium` | brainstorm → planner → writer, a pipeline over channels; `run.py` starts it from Python |
| `code_review_team` | developer, reviewer, tester: a loop with a gate |
| `research_assistant` | a coordinator hands out searches and has the findings analysed |
| `pair_programming` | driver and navigator: every draft goes over a wire, the answer over a channel |
| `auto_research` | ideate → code → run → analyse, again and again, until you stop it |

They show how a recipe is built. For role prompts to copy, look at the teams of
`kt-biome`: `swe_team`, `deep_research` and `adaptive_team`.
