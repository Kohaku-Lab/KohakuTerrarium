# modules/output/

Where the output of an agent goes. `OutputRouter` takes what the parser finds in the stream
and typed events, and hands both to the output modules of the creature: text to every one,
`[/output_name]...[output_name/]` to the one of that name, typed events to all.

| Path | What it holds |
| --- | --- |
| `base.py` | `OutputModule` (`write`, `write_stream`, `flush`) and `BaseOutputModule` |
| `event.py` | the typed events of the output bus and the answers of clients |
| `router/` | `router` (`OutputRouter`), `state` (`CompletedOutput`), `delivery` (an output from outside KT that fails is named once and holds up nobody), `parsing`, `multi` (several outputs at once), `interactive` (questions and approvals), `turn` (whether the creature is in a turn), `widgets` |
| `questions/` | what `ask` puts to the user: its versions, answers, and those still open |
| `widgets/` | widgets a tool or plugin shows, and their older form |
