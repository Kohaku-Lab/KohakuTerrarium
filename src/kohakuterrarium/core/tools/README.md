# core/tools/ (One tool call, from the model to its end)

A call of a creature, a sub-agent, an agent outside KT or the MCP server goes the same way.

| Step | Where | What a tool author has to know |
| --- | --- | --- |
| read | `parsing/`, `native_calls` | The formats `native`, `bracket` and `xml` give the same name and arguments. |
| settled | `settle` | Arguments arrive in the types of your schema: `"5"` is 5, `null` is left out. What is not plain never reaches you. |
| decided | `gate`, `dispatch`, the plugins | Asking the user, sandbox and budget are plugins. A refused call does not reach `_execute`. |
| started | `jobs/executor` | At once, beside other calls. Set `is_concurrency_safe = False` when it changes something the others see. |
| goes on | `jobs/backgroundify` | Any call may move to the background, by the user or a new message, and by the model with `supports_background = True`. Your code does not notice. |
| ended | `jobs/ending` | `Ending` says once how it went. The model, the pages and terminals, the session and the plugins read that. |

What `_execute(args, context)` gives back:

- `ToolResult(output=...)`: text, or a list of text, picture and file parts. It worked.
- `ToolResult(error=..., output=...)`: it failed. `error` says why in one sentence that helps
  the model to go on; `output` is what there is all the same. Everybody sees both.
- `exit_code` other than 0 is a failure, also without an `error`.
- An exception is an error with its text. Let `CancelledError` pass: it is the user's stop.
- Output above the limit (`output_limit`) is cut and saved to a file that the model may read.
- `metadata`: `change` (lines changed in a file), `canvas_preview` (of a call that worked), and `session_metadata`
  (a dict for your own renderer, kept in the session). The model sees none of them.

Whoever needs the end of a call takes `ending_of(job_id, result)`; it also reads a saved
event. `told()` is the text for the model, `activity()` the one for pages and the session.
A sub-agent ends the same way, and after a resume the model finds it as a call like any other
(`session/history/subagent_calls.py`).
