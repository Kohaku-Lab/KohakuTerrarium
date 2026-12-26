# modules/trigger/

Trigger module protocol and implementations. Triggers produce `TriggerEvent`
objects without user input, enabling autonomous agent behavior. Each trigger
runs as an async task that waits for its condition and fires events into the
controller's event queue.

## Files

| File          | Description                                                                          |
| ------------- | ------------------------------------------------------------------------------------ |
| `__init__.py` | Re-exports protocol, base class, and all trigger implementations                     |
| `base.py`     | `TriggerModule` protocol (`start`, `stop`, `wait_for_trigger`) and `BaseTrigger` ABC |
| `timer.py`    | `TimerTrigger`: fire at fixed intervals with optional immediate first fire           |
| `scheduler.py` | `SchedulerTrigger`: fire at clock times: every N minutes, hourly, daily; with `days` only on some days |
| `happening.py` | `HappeningTrigger`: fire when a device tells KT that something has happened; its rule is one of `utils/timing/happenings.py` |
| `when.py`     | `read_wake`: the time and the days of a schedule, or a happening, from a config or a tool call, or a sentence about what is wrong; `read_typed`: as a user types it |
| `times.py`    | The times and happenings an agent wakes by, as rows, set and taken away while it runs               |
| `context.py`  | `ContextUpdateTrigger`: fire when external context changes (with debounce)           |
| `channel.py`  | `ChannelTrigger`: fire when a named channel receives a message                       |

Both timers wait in short steps on `utils/timing/clock.py`: a time that was slept through comes
once when the computer wakes, and a schedule follows a clock or time zone that is changed.
The end of a running interval is kept in the session, so that a timer goes on with the rest of it
after a restart (`go_on`); one that is overdue fires once, `OVERDUE_SECONDS` after the start.

`event_at(at)` is what a trigger with a clock sends at that time, and a happening if it came then. In a session whose metadata
has `clock_rests` such a trigger wakes nobody (`core/trigger_manager.py`); `fire` sends its
event when somebody asks for it.

## Dependencies

- `kohakuterrarium.core.events` (TriggerEvent, EventType)
- `kohakuterrarium.core.channel` (AgentChannel, ChannelRegistry, ChannelSubscription)
- `kohakuterrarium.core.session` (get_channel_registry)
- `kohakuterrarium.utils.logging`
