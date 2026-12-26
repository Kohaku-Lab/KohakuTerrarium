# Example terrariums

Run one with `kt ui examples/terrariums/<name>`. They run on your default
model and need the `kt-biome` package (`kt install @kt-biome`), except
`novel_terrarium`.

| Recipe | Pattern |
| --- | --- |
| `living_graph` | one creature spawns a team for each job, connects it and lets it go |
| `another_machine` | one creature starts another on a second computer |
| `hand_in` | writer and checker hand their work to you; it goes out after your yes |
| `novel_terrarium` | brainstorm → planner → writer, a pipeline over channels; `run.py` starts it from Python |
| `code_review_team` | developer, reviewer, tester: a loop with a gate |
| `research_assistant` | a coordinator hands out searches and has the findings analysed |
| `pair_programming` | driver and navigator: every draft goes over a wire, the answer over a channel |
| `auto_research` | ideate → code → run → analyse, again and again, until you stop it |

They show how a recipe is built. For role prompts to copy, look at the teams of
`kt-biome`: `swe_team`, `deep_research` and `adaptive_team`.
