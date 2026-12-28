# builtins/user_commands/

The slash commands. One command per file, registered with `@register_user_command(name)`
(`registry.py`). `/bud`, `/give-back`, `/drives`, `/spawn` and `/unsent` act on a whole graph and are in
`terrarium/commands/`.

| Command | Purpose |
| --- | --- |
| `/help` (`h`, `?`) | the commands there are |
| `/exit` (`quit`, `q`) | end the session |
| `/settings` (`config`) | keys, providers, models, MCP |
| `/status` (`info`) | the creature and its session |
| `/model [name]` (`llm`) | list models or switch; `/model pictures` for the model that draws (`model_pictures.py`), `/model key` for the key it uses first (`models/keys.py`) |
| `/module` (`modules`, `mod`), `/plugin` (`plugins`), `/tool_options` | options of modules, plugins on and off, options of provider tools |
| `/skill` (`skills`) | list skills, turn them on or off |
| `/memory` | show or change the creature's memory |
| `/workspace [path]` (`pwd`, `cwd`) | show or change the working folder |
| `/clear`, `/compact` | empty the context; summarize it now |
| `/regen` (`regenerate`, `retry`), `/edit` | answer again; change an earlier message and go on from there |
| `/branch` (`br`), `/fork` | switch between answers of a turn; copy the session into a new one |
| `/btw` | a question beside the conversation |
| `/channels`, `/jobs`, `/triggers` (`trigger`) | what the creature is on, what runs, what wakes it |
| `/start`, `/stop` | start a stopped creature, stop one |
| `/env` (`environment`), `/system_prompt` (`sysprompt`, `system-prompt`) | what the process and the prompt hold now |
| `/repair-images` | pictures of the history that are missing |

## Two layers

- **INPUT**: the input module answers, before anything reaches the creature: `/help`,
  `/exit`, `/settings`.
- **AGENT**: the agent answers, with its whole state: all others.

## Notes

- `get_builtin_user_command(name)` takes a name or an alias;
  `list_builtin_user_commands()` gives the names.
- A command says every sentence through `say = Say.to(context)`
  (`builtins/command_words/`): the English sentence is the key, and the five
  language files there hold its translations.
  `tests/unit/builtins/command_words/` fails for a sentence without them.
- A command returns a `UserCommandResult`: `output` is the text for a terminal, `data` a
  payload the web page draws.
- `/clear` leaves the history in the session; only the context is empty.
- A plugin that is off stays loaded and can be turned on without a restart.

## See also

- `../../modules/user_command/README.md`: protocol, layer enum, UI payloads
- `../../terminal/rich/completer.py`: slash-command tab completion
- `../../core/agent/history/messages.py`: how an answer is taken back and asked again
- `../../api/routes/catalog/commands.py`: the list over HTTP
