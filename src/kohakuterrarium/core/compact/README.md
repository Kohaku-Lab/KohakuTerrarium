# core/compact: compaction of a conversation

| Path | Responsibility |
| ---- | -------------- |
| `config.py` | `CompactConfig`: the limits of one creature or sub-agent, read from its `compact:` block |
| `manager.py` | `CompactManager`: when a compaction begins, and the one that runs |
| `aim.py` | `Aim`: how far one compaction goes down, who writes its summary and what made KT begin it |
| `round.py` | `CompactRound`: one compaction, from the messages it covers to its one end |
| `window.py` | how large the next request is and how much of it is history; the request made anew after one was refused for its length |
| `splice.py` | where a conversation is cut, and the summary in place of what is before the cut |
| `writing.py`, `text.py` | the model that writes the summary, and what it reads |
| `from_cache.py`, `worth.py` | the summary asked for behind the conversation as it was sent, which the provider reads from its cache; what each way costs |
| `carry.py`, `words.py` | exact values and the user's own words that a summary left out |
| `arguments.py` | the messages that stay, made shorter |
| `branch.py` | which recorded events a summary stands for, and the checkpoint of the branch |
| `shown.py` | why one happened and an end that changed nothing, in words |
| `idle/` | the one while the creature is idle: `watch.py` waits for the moment before the provider's cache runs out and decides whether a summary pays |

## The life of a compaction

`_begin` is the only way in, and a manager has one compaction at a time. The
callers only decide when. A creature and a sub-agent have a manager each, of the same kind.

| Who asks | When | Waits for the end |
| -------- | ---- | ----------------- |
| `compact_if_due` | after an answer and at the end of a turn, once the request has reached `starts_at` | no |
| `ensure_fits` | before a request that is larger than the window | yes, the request goes out after it |
| `rescue_overflow` | the provider refused a request for its length | yes, the request is made anew from the conversation |
| `/compact` (`trigger_compact`) | the user wants it | no |
| `IdleCompaction` (`compact_for`) | once in an idle time, shortly before the provider's cache runs out, when it is cheaper than coming back to the whole | its own task does |

`IdleCompaction` also leaves a creature alone that something wakes before the cache runs out:
a trigger says so by `next_at`, everything else by an entry in `wakes`, a function that
returns the next time in seconds since 1970, or `None`. The drives of the engine, the plugin
`persistent` and a Gems have one each.

The first two pause after one that came to nothing (`rest`): `cooldown_seconds`, twice as
long with each further one, ten minutes at most. The others never pause.

| Step of `CompactRound` | What happens | When it is stopped or breaks here |
| ---------------------- | ------------ | --------------------------------- |
| begins | the cut is chosen, `compact_start` is told | `compact_skipped`, the conversation is untouched |
| plugins | `on_compact_start` may refuse it | the same |
| captured (`_capture`) | the messages before the cut, and which events they are | the same; a session replaced meanwhile is read anew |
| written (`_summarize`) | the summary, from the cache or from the text, whichever costs less, while the turn goes on and adds messages behind the cut | the same; a model that fails is also told as an error, or in the row alone while idle |
| put in place (`_put_in_place`) | the messages must still be the captured ones; without a pause the summary takes their place and `compact_complete` is told | an edit meanwhile: `compact_skipped`. After the change nothing calls it failed any more |
| stored (`persist_compacted`) | the checkpoint of the branch, behind all events that were queued before | the log has all it takes to do without it |

What the user said last stays: in front of the cut it is put back behind the summary. A call
whose result is still to come stays announced. An edit or a rerun stops a compaction before
its change and waits for one that is making it (`cancel_compaction`). When the log has a
start and no end, KT was killed in between: the conversation is as before the start, and
the history page says that nothing is being compacted (`compacting`).
