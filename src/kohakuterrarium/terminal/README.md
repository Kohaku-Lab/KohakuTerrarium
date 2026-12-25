# terminal

The user interfaces in a terminal, and what starts them. They sit beside `api/`:
above the engine and Studio, below `cli/`.

| Path | Description |
| --- | --- |
| `rich/` | The inline interface, the default of `kt run`; see `rich/README.md`. |
| `ktui/` | KohakuTUI, the full-screen interface; see `ktui/README.md`. |
| `textual/` | The older full-screen interface (`--mode tui`); see `textual/README.md`. |
| `select/` | Choosing a session, a creature or a model from a list, for all three. |
| `launch/` | Starts one of them on an engine and ends it. |
