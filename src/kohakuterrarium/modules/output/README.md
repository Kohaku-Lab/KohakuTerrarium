# modules/output/

Output module protocol, base class, and routing. Output modules deliver what an
agent says to destinations (terminal, TTS, TUI, API). The `OutputRouter` sends
text to every output, a named block to its own output, and typed events to all.

## Files

| File          | Description                                                                                                     |
| ------------- | --------------------------------------------------------------------------------------------------------------- |
| `__init__.py` | Re-exports protocol, base class, and routers                                                                    |
| `base.py`     | `OutputModule` protocol (`write`, `write_stream`, `flush`) and `BaseOutputModule` ABC                           |
| `router.py`   | `OutputRouter`, `MultiOutputRouter`, `CompletedOutput` record                                                    |

## Dependencies

- `kohakuterrarium.parsing` (ParseEvent types: TextEvent, OutputCallEvent, AssistantImageEvent)
- `kohakuterrarium.utils.logging`
