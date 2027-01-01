# terminal/ktui/

KohakuTerrarium's terminal front end on [kohakutui](https://github.com/KohakuBlueleaf/KohakuTUI): one shell for
every creature of a running engine, rendered inline (scrollback), hybrid or full screen. `kt` opens it, `kt ui <creature>` starts a
creature in it, `kt resume` goes on with a session.

## Files

| File | Description |
| --- | --- |
| `shell/shell.py` | `KtuiShell`: the app, composer (its border names the conversation, the model and the context), active-items row; input, queue, `@name`, focus |
| `shell/dialogs.py` | `answer_of()`: the answer to a dialog, or to the last of those that follow it in its place |
| `shell/commands.py` | Slash commands: ktui's own and the focused creature's, and running one |
| `stickers.py` | `/sticker`: choose one by its words, download the pack first when there is none |
| `board.py` | `Board`: the list behind ctrl+b, `/agents` and inline the active-items row (creatures, sub-agents, jobs, approvals) and the live sub-agent trace |
| `settings/everywhere.py` | `Everywhere`: takes what the user had set for all screens, the language too (`kt_set` of a Gems or an outside agent), and reads the Settings page again when a setting changed |
| `settings/settings.py` | `Settings`: what is set now (display, models, creatures, providers with their keys, MCP, KT itself) and setting it; inline, `/config`, `/model` and `/theme` as lists |
| `settings/kept.py` | `Kept`: what holds for the whole KT (asking first, spawn limits, summaries, pictures, process, log files), read and saved where the session runs |
| `settings/converter.py` | `ConverterOffer`: `alt+g` and a row of the Settings, downloading what opens sounds and videos on the machine where the creature runs |
| `view/calls/trace.py` | `Traces`: every sub-agent's task, tool calls and result, recorded focused or not; the trace view |
| `view/calls/runs.py` | `ToolRuns`: consecutive tool calls grouped into batch cells; tool output in scroll boxes |
| `view/calls/edited.py` | `Edited`: the files the calls of a run changed, for its folded line |
| `models/picker.py` | `ModelPicker`: the presets at once, then each provider's own list as it arrives; saves a listed model and gives its selector |
| `models/book.py` | `ModelBook`: presets and providers' lists per creature, for the Settings page and ctrl+k; uses a listed model |
| `models/lists.py` | Reads the providers' lists side by side, each given out as it arrives |
| `models/called.py` | What a model is called on the screen with its options, whole or in the room there is |
| `models/items.py` | Picker items from KT presets, answers back to selectors |
| `models/offers.py` | Picker items from a provider's list (`catalog_rows`), and what choosing one saves |
| `models/pictures.py` | `Draws`: the model that draws for a creature or for all, and how many of the last pictures go along |
| `models/sources.py` | Where the lists come from and a choice is saved: this machine, or the server of the session |
| `output.py` | `KtuiOutput`: a creature's default output; maps every KT output event to the view or the shell; reports the `kt.ui` renderer (not `kt.app`); `on_widget` takes kt.ui widgets and turns the legacy kinds back into their events |
| `view/view.py` | `CreatureView`: one creature's document (a kohakutui document of its own), drawn focused or not; only the focused creature uses the live region |
| `frame/chrome.py` | `Chrome`: what full screen draws around the conversation: the page tabs on top, the rail, the third column and the live row; which page is shown and the way back |
| `frame/rail.py` | `Rail`: creatures, channels and what runs, beside the chat, or as a row of tabs above the input |
| `frame/live_row.py` | `LiveRow`: the row above the input that says what happens now |
| `frame/data.py` | What the pages and the palette list, read from the shell: jobs, sub-agents, the graph, drives (read in the background) |
| `frame/left.py` | `LeftRunning`: what ended commands of the session left running, read in the background, and ending one |
| `frame/side.py` | `Side`: the third column of a wide terminal: the running work with its last calls |
| `pages/sections.py` | `Sections`: titled lists of facts |
| `pages/pages.py` | `Pages`: Graph, Work, Debug and Settings, each a document shown where the chat is |
| `pages/frame.py` | `ListDetail`: a page's list beside what it is on; below 100 columns one of them at a time |
| `frame/areas.py` | Where everything stands in full screen: a layout for each page by the columns of the terminal; the only place that knows the limits |
| `frame/around.py` | What stands around the conversation (page tabs, frame of the input, chat tabs, key line) and the order in which it gives way in a short terminal |
| `frame/look.py` | Where the theme's layers are used, and the colour a figure is laid on there; violet behind something means it has the keys |
| `pages/graph/` | The Graph page (`graph`): who is on which channel (`team`) as a matrix (`picture`) and in words (`facts`), its changes and their undo (`edits`), what is asked before a creature is added, its machine included (`adding`), how far a creature's team may grow (`growth`), letting a creature become two and taking the second one back (`budding`) |
| `pages/work/` | The Work page (`work`): its list (`items`), what is shown of an entry (`detail`, `output`, `goals`, `memory`) |
| `pages/debug/` | The Debug page (`debug`): logs (and an attached local server's log), events, prompt and trace as lists of records (`records`), the one the list is on in full beside it; `beside` finds and reads the agents that plugins ran beside a creature |
| `pages/settings/` | The Settings page (`settings`): its sections (`sections`, `facts`), their rows (`rows`), plugins and tools with their options (`modules`, `options`) and MCP servers (`servers`), local or in a server, and its timed checks (`times`), described by `builtins/module_words/` |
| `words/` | What ktui says in the six languages of the web page: `say(sentence)` with the English sentence as key, `many` for one or several, one table of sentences per part of the screen (`joining/` those of machines that join; `engine` holds kohakutui's own, given to it by `words_of_the_engine.py`; `older/` those of `cli_rich` and `tui`); a sentence also in `command_words` is taken from there |
| `settings/forms.py` | `Forms`: several fields at once (a page in full screen, one prompt at a time inline); a value that is not taken stays, with the reason under it |
| `settings/edit.py` | Providers (also what happens while one does not answer), models and MCP servers: add, edit, delete |
| `view/signs.py` | The marks of a creature that waits for the user, is idle or stopped |
| `guests.py` | `Guests`: `/invite`, the one entry for Claude Code, Codex, agy and others: as a creature of the team (`setup/as_creature.py`), or coming in from their own window (Symbionts), into any open session or managing the whole KT: who is here, where and what each did last, writing to one, taking one out, the line that lets one join; a session that runs in ktui itself goes on in the KT server for it |
| `given.py` | `/give`: a copy of the attached session for another account of the server, and the word that somebody gave the user one |
| `asked/` | A question as ktui shows it (`card`: dialog, answers, remarks, the next version; `lines`: the lines a remark can be about) and `managers`: what every Gems and Symbiont asks the user, read from the server into the same queue as the questions of creatures; `elsewhere`: what waits in the other sessions of that server, those in which Studio makes a creature included, going on there and the way back; `from_here`: such a question answered without going there |
| `settings/sign_in.py` | `/login`, provider keys and the Codex sign-in card (esc cancels it) |
| `settings/keys.py` | `ProviderKeyList`: the keys of a provider: add, name, order, change, remove, and the switch to go on with the next one |
| `start/sessions.py` | The saved sessions, those of other machines included (`/resume`, the launcher), `/rename`, `/export` |
| `said_search.py` | `SaidSearch`: what was said in the listed sessions, looked for while the user types; `/resume` and the launcher |
| `palette/` | ctrl+k and `/`: what is listed (`sources`), places of the web page (`elsewhere`), other words for the same (`also`), what words find (`rank`), a row (`entry`), the list on screen (`palette`) |
| `shell/prompt_history.py` | `PromptHistory`: what was typed, per creature, across runs (`history/` in the config directory) |
| `channels.py` | `ChannelView`: one channel as a conversation: its messages by day, who came and went, the line over what is new; answering a message, marking it as a decision |
| `room/` | What a channel is to the user: `rooms` (new messages and decisions, as the session has them, here or in a server), `finding` (`/find`), `lines` (what stands between the messages), `called` (Gems and Symbionts named from outside the team) |
| `history/gone.py` | `Gone`: the creatures that left the session: what each used, kept as it leaves or read from the record, and its conversation in a box over the input |
| `messages.py` | Message actions: copy, answer, edit, retry, branch versions; loading older turns |
| `shell/attach.py` | `ComposerHelper`: `@` completion, file and image attachments, the external editor |
| `shell/input.py` | `ShellInput`: submitting, queueing, which `!` command runs last |
| `shell/user_command.py` | `UserCommand`: a `!` command, here or where the session is: runs until it ends or is stopped, is a job of the creature meanwhile, keeps the newest part of its output |
| `view/commands.py` | `CommandCells`: the cells of `!` commands; inline, one that still runs is closed when something follows it |
| `plain.py` | `Plain`: terminal output without escape sequences |
| `keys/` | `table.py` every key and what the last line says of it, as commands for KohakuTUI; `state.py` what is open, typed and waiting, `stack.py` the way back, `arming.py` esc and ctrl+c, `driver.py` the shell's side of them |
| `shell/node_row.py` | `NodeRow`: what `OwnNode` says, over the input |
| `shell/attention.py` | `Attention` (the terminal title with what waits, the bell of a question, a notification while the window is away) |
| `view/calls/tool_bodies.py` | File edits as diffs, images in tool results, files a creature gave with a way to open each |
| `splits.py` | `Splits`: one notice for creatures that go on in a session of their own; `@name` leads there from an attached session |
| `remote/session.py` | `RemoteSession`: a session in a KT server over REST and the chat socket; frames into `KtuiOutput`; reconnect |
| `remote/adding.py` | Adding a creature to a session in a server: what its machines offer, and starting it on one of them |
| `remote/drives.py` | Drives of a session in a server through its drive routes, shaped like the local drive service; `drive_service` picks one |
| `remote/files.py` | The files on the server's computer: `@` completion there, and attached files brought there |
| `remote/frames.py` | `FrameDispatch`: the chat socket's frames as output calls |
| `remote/line.py` | `Line`: whether the server answers, and the row above the input that says what ktui waits for |
| `remote/news.py` | The server's change feed: the members of a session in a server are read again as soon as they change |
| `remote/own_node.py` | `OwnNode`: that the process in which the server runs its creatures hangs, starts again or is stopped, and starting it again |
| `remote/history.py` | The history of a creature in a server as it is held here: its last turns, what came since, and further back when older turns are asked for |
| `remote/outbox.py` | `Outbox`: frames in their order, and what the user said kept until the server has it |
| `remote/shell.py` | `RemoteShellLine`: a `!` command that runs on the machine of a creature in a server |
| `remote/parts.py` | Smaller stand-ins: triggers, widget and `<ui>` state, a channel, modules |
| `remote/proxies.py` | Stand-ins for the engine, creatures, agents and router of a remote session |
| `remote/server_login.py` | `sign_in`: asks for the host token or the account of a server that wants one, and says that it is kept |
| `remote/servers.py` | Finding the KT servers of this machine and what each says of its machines, their running sessions (to stop, rename or delete one) and the log file of `kt serve`; the sign-ins kept on this computer |
| `remote/app_pass.py` | `AppPass`: the way into the server of the desktop app, signed with the key file of this user |
| `start/launcher.py` | The launcher of `kt`: the sessions of this folder's project first, then running (attach, stop), recent and hidden ones and what can be started |
| `start/saved_actions.py` | What can be done with one saved session (resume, rename, pin, archive, delete), for the launcher and `/sessions` |
| `start/deleted.py` | The sessions deleted lately: bring one back or delete it for good, for the launcher, `/deleted` and `/space` |
| `around/` | The whole KT beside this session, over its REST API: `gems/`, `pearls`, `made` (`/studio`), `saved` (`/sessions`), `usage`, `space`, `machines`, `looks` (`/look`, the picture on the Graph page); `kt` asks, `reading` shows a longer text, `moving` lets the session go on in the KT server |
| `around/at/` | `/at`: where the creature on screen works; the list, a new place, connecting again |
| `around/outside.py` | The REST calls about agents outside KT |
| `setup/` | First run and `/setup`: `setup.py` offers what was found while no model is connected, holds messages typed meanwhile, asks somebody new what they want first (this creature or a Gems), asks about approvals and how to begin, and fetches the ready-made creatures; `steps.py` is the dialogs of one source, `attempt.py` its progress card |
| `pages/teaching.py` | `Teaching`: the short lessons of Work, Graph and `ctrl+k`, one sentence above the input per step; opens each once for somebody new, `/lesson` shows them again. What was seen is kept in `studio/lessons` |
| `updates.py` | A newer release, said once at start (launcher-managed installs) |
| `logs/logtail.py` | `LogTail`: while ktui runs, `print`, stderr, Python warnings and log records (KT's from INFO, other packages' from WARNING) go to the Logs tab and `/logs` instead of over the UI |
| `view/inbound.py` | `InboundCells`: messages of other creatures, those taken together as one cell that opens, and what still waits (live region) |
| `view/notices.py` | `NoticeCells`: notices, errors, cards, the older-turns mark, pictures / videos / sounds, compaction and progress rows |
| `notices.py` | `tell_about`: a notice above the input that takes the place of the last one about the same (the connection, an edit) |
| `view/transcript.py` | `Transcript`: a conversation's document; knows what scrollback lacks and keeps its recent part when it is shown inline |
| `view/times.py` | `TimeLines`: the time before a message after a pause, and how long a turn took |
| `view/subagents.py` | `SubagentCells`: foreground sub-agents as ◆ cells with their tool calls nested (mixed into the view) |
| `ui/reply.py` | `ReplyStream`: a streamed reply cut into Markdown and `<ui>` blocks (`kt_ui.markup.split_message`); lines that may open a block are held back until decided |
| `ui/block.py` | `BlockView`: one `<ui>` block or tool widget: state, `let` values, redraws, live → frozen, where state is saved (inline state or the widget service) |
| `ui/components.py` | The terminal form of every kt.ui component, put together from the modules below |
| `ui/mount.py` | `Box`, what handlers add to; `mount` draws a spec node with its handler, `mount_children` a container's; inputs, badges and the like stand together without blank rows |
| `ui/layout.py` | Stacks, grids, cards, sections, tabs, accordions, `each` |
| `ui/content.py` | Text, figures, steps, lists, callouts, code, pictures, comparisons |
| `ui/table.py` | Tables the reader sorts and filters, and trees |
| `ui/controls.py` | Inputs (`Field`), buttons and forms: `message` is said as the user, a tool widget's `send` posts a widget message |
| `ui/quiz.py`, `ui/timer.py` | One question answered once; a countdown or a stopwatch |
| `ui/links.py` | Links, copy, icons, and `open in browser` for what only a browser draws (offered when a KT server runs the session) |
| `ui/notation/` | Mermaid flowcharts as lines and LaTeX as one line of Unicode; what they do not fully understand is shown as its source |
| `ui/charts.py` | Charts: line kinds as `Chart`, bar / stacked / radar / pie / gauge as `Bars`, heatmap as a shaded grid |
| `ui/values.py` | Prop values evaluated in a block's scope (templates, lists, numbers) |
| `ui/tool_widgets.py` | `ToolWidgets`: kt.ui widgets tools open (`widget` / `widget_state` / `widget_close`), drawn in the live region, frozen into the transcript on close |
| `asked/interactions.py` | `Interactions`: approvals and questions from all creatures: the notice above the input, F2 / alt+j, replies; `ask` for ktui's own questions |
| `view/calls/change.py` | A change of a file as lines (goes, comes, stays), for its approval and on the Work page |
| `questions.py` | The words of a question to the user and of its answers, for every terminal |
| `asked/fitting.py` | `Fitting`: how what is asked fits the terminal: the lines of its notice, the title of its dialog and what stands in the line around it, and that as many answers as can be are in sight |
| `asked/pending.py` | `Pending`: one waiting approval or question, its notice text and the dialog that answers it (declining first) |
| `view/state.py` | The plain state beside a creature's document: jobs, messages |
| `history/beside.py` | What was asked with `/btw`: its lines, and which one a money limit holds |
| `history/spent.py` | Tokens and money of a conversation and its sub-agents, and the words for them |
| `view/drawn.py` | What a transcript shows, set against the recorded history: after a lost connection or a change of members only what is new is drawn, all of it when another branch is shown |
| `history/turns.py` | Which turns of a history are drawn: the last ones, those up to a message, or those before the ones shown; read through the session's index, so a long session opens at once |
| `history/replay.py` | Draws them through the view: a resumed session, a redraw, older turns above those shown |
| `view/older.py` | The place above the turns shown, where older ones are drawn a little at a time |
| `input.py` | `KtuiInput`: placeholder input so nothing else reads the terminal |
| `settings/remembered.py` | `KtuiConfig`: renderer, theme (`auto` follows the terminal's background), language (`auto` follows the computer), verbosity, links and the panel sizes remembered in `ktui.json` |
| `format.py` | Short display strings: tool arguments, results, durations, token counts |

The engine launcher is `terminal/launch/ktui.py`; `kt attach` is `terminal/launch/ktui_remote.py`; `kt ui` is `cli/entry/ui.py`.

## Behaviour

- **Threads**: kohakutui renders in Rust; its events are consumed with `App.aevents()` on
  KT's asyncio loop, so outputs, input and dialogs share one loop and need no locks.
- **Busy input**: Enter while the agent works queues the message with a `pending_id`
  (shown greyed until KT claims it, ctrl+x cancels the newest); ctrl+enter or ctrl+s (for
  terminals that send ctrl+enter as a plain enter) interrupts first and sends that message
  alone, what was queued before goes on waiting. ctrl+s in an empty input does the same with
  the newest queued one.
- **Several creatures**: every creature draws into its own document; the focused one is
  shown, the others count unread. `@name msg` sends one message, `/focus name`, the board, a
  tab or the rail switches; inline, the switched-to document's recent lines not yet in
  scrollback are written under a `── name ──` divider. Creatures that join the focus creature's graph
  while ktui runs are attached; ones removed from the engine are let go.
- **Full screen** (ctrl+t, or `renderer: fullscreen`): page tabs across the top (Chat, Graph,
  Work, Debug, Settings; alt+1…5); a page takes all of the screen below them. Beside the chat the
  terminal's width alone decides what there is, so a turn that starts or ends moves nothing:
  - below 100 columns the chat alone, with the other conversations as a row of tabs above the
    input (when there is more than one);
  - from 100 the rail on the left: creatures (● idle, ⚙ working, ! waits for you) and the graph's
    channels, each with its unread count, then what runs. Choosing a conversation shows it (a
    channel's sends as `human`), choosing work opens it on the Work page;
  - from 160 a third column too: what runs, each with its last calls; it says so when nothing does.
    While it is open the rail and the live row leave that to it: the rail has only the newest
    work of the creature on screen.

  The row above the input says what happens now and stays, empty, while nothing does. alt+r folds
  the rail (or hides the tabs), alt+s the third column; without room for that one alt+s opens the
  Work page. A click on a column's title folds it, on its strip opens it; drag a divider to resize.
  Widths and folds are remembered. alt+↑↓ step through the conversations, F6 moves the keys between
  the chat, the tabs, the columns and the input (a click on the input or esc gives it the keys back).
- **Short and narrow terminals** (every mode): what stands around the conversation takes at most a third
  of the rows. Over that it goes in this order: the page tabs, the frame of the input box (it stays while it
  says what a message answers), the chat tabs, the key line; the row of what happens now and a line to
  write in stay. Once something had to go, an open question stands once: in full screen in its notice, with the
  dialog below without a title; inline, where both share the rows, in the dialog alone. The answers stand
  side by side when there are too few rows for one in each and all of them are whole that way, else in the rows
  around the chosen one; below 100 columns each goes on in the next row instead of being cut (`Picker(compare=)`). A
  resize changes only that: the draft, the chosen answer and what is typed stay.
- **What an open question is about** (the command, the file) is in every frame: KohakuTUI draws a new size or mode
  before ktui hears of it, so the dialog carries it (`about`) and names the node that shows it (`about_node`: the
  lines of the notice, or those on the Work page). While that node does not begin in sight, it stands in the line
  around the dialog. The notice and the dialog change in one `app.batch()`.
- **Work** (alt+3): a list of what waits for an answer, what runs, the drives, what is finished
  (sub-agents, and calls that ran in the background or a second and longer), pictures and sounds of
  the conversations. The creatures' notes stand between the drives and what is finished: enter or e
  on a note edits it, enter also deletes it. It opens on the first that needs you, else the first that runs;
  ↑↓ move and the entry is shown beside the list: a question with everything it says, a call's
  command and output, a sub-agent's trace, a drive's progress. Output follows its newest line
  until you scroll up. A command whose output is not readable while it runs (in a sandbox, for
  one) says "output appears when it ends". Below 100 columns the list and the entry take turns:
  enter goes in, esc comes out. A job, sub-agent or drive chosen beside the chat, in the board or
  the palette opens here, and esc returns to where it was chosen.
- **Debug** (alt+4): four views on one row, ←→ between them: the log (attached to a server on this
  machine, its log file above it), what the session recorded for a creature, the parts of its
  system prompt, its tool calls only. The record the list is on is beside it in full, enter shows
  an event as JSON. A call and its result are one record, and records that say little alone
  (plugin timings, pieces of a streamed reply, turn starts) are one row with their number. On the
  newest record the list follows what comes; anywhere else it stays. The newest 1000 events are
  read, once a second while they are shown; a session in a server reads them when the page opens
  or `w` changes the creature. `w` also chooses an agent that a plugin ran beside one; what that
  one did since is read every five seconds.
- **Settings** (alt+5, `/config`): every setting with its current value on the left, in three
  groups: this session (model, plugins, tools, folder, triggers), your KT (default model, asking
  before changes, spawned creatures, API keys, providers, your models, MCP servers, look), read only (environment, cost, packages).
  enter or tab goes to the rows of a section: space switches a plugin or tool, ←→ change a
  choice, enter opens a module's options as typed fields, uses a model, or asks for a key.
  Everything applies at once. An option takes only what its type allows; the others are one JSON
  field. `w` changes whose settings are shown, `/` finds a row in any section. `/model`,
  `/plugin` and `/theme` without a name open their section. Keys are masked, and variables whose
  names look secret are left out.
- **Scrollback**: inline, the conversation is the terminal's scrollback. Going inline (ctrl+t,
  `/renderer`, another creature) writes only the last `CATCH_UP_CELLS` cells scrollback lacks,
  under an "older turns not shown" mark: `/older` draws them, `/export` saves them all. Leaving
  from full screen writes nothing but the session's title and the command that resumes it (in
  a server: that attaches again). ctrl+o from inline is kohakutui's own and writes everything.
- **Active row** (inline, ↓ from the input): one segment per kind (sub-agents, jobs,
  queued, waiting); ←/→ choose, enter opens the board on that section (an approval directly).
- **Approvals and questions** (from a creature, or ktui's own first-run offer) never take the
  keys; only the very first start of KT opens the offer by itself, over an empty input. A
  notice above the input says what is asked and how much of it is not shown; typing, pastes
  and key repeat go on in the input. F2, or ↓ and enter on the active row, opens it as
  a list at the input with the declining answer highlighted: enter declines, ↓ enter takes
  the first other answer, typed text chooses nothing, esc or "Later" keeps it waiting with
  the draft untouched. After an answer the oldest one that waits opens by itself, unless a
  message is begun in the input; its title says "2 of 3" and it takes no key before it was on
  screen for 0.3 seconds. One that arrives within 2 seconds of an answer opens in the same way
  if nothing was pressed since. When one goes away unanswered the keys return to the input; the
  next one is only announced, and an F2 within half a second of the notice changing by itself is
  not taken for it. alt+j announces another one.
- **Docked dialogs**: pickers, the board, traces and approvals open where the input box
  is, in every mode; esc gives the input back. Pickers have focus areas (sections, list,
  options): ←/→ move the focus, ↑↓ act on it. Multi-select questions tick with space and
  answer every ticked id (one id for single choice, as the web does).
- **Inline UI**: ktui reports the `kt.ui` renderer, so the `ui.declarative` plugin teaches
  the model `<ui>` blocks. A block streams in place ("building UI…" until it closes) and is
  drawn with kohakutui widgets in a light frame: violet with a key hint while something in it
  takes keys, plain otherwise, "answered" after a quiz. A block without a title that is only
  figures (a callout, a chart, steps) stands in the text without a frame. A component that is
  wrong is left out with the reason; the rest is drawn. Its frame says how to use it: tab goes
  into the newest one (a tool's open widget first), ctrl+↑ picks the message of an older one
  and enter goes into it (full screen). Inside, the key line names the keys of the control that
  has them: tab and ↑↓ move on, ←/→ change values, enter presses, or goes on from a text field
  to the next control (in a quiz ←/→ only move, enter or space answers). esc leaves the block
  and does nothing else; a button or form that says something gives the keys back to the input.
  A form is said once, then reads "sent". The state is saved for the reply's turn and branch.
  Inline, more text after it, the next turn or esc freezes it with its final values; full
  screen freezes nothing until you go back inline.
  A frozen block stays frozen (scrollback is append-only), see the KohakuTUI plan, D26.
- **Tool widgets**: a kt.ui widget a tool opens is drawn the same way in the live region;
  its state goes to the widget service and a `send` button posts a named widget message,
  so it never starts a turn. Tool updates redraw it; closing freezes it into the transcript.
  Links (markdown in replies, `<link>`, bare URLs) are kohakutui hyperlinks: ctrl+click
  inline, a plain click in full screen opens them.
- **Tool calls**: three or more in a row fold into one "N tool calls" line like the web's tool
  batch (whitespace between calls does not break a run); `verbosity: high` turns it off. The
  line names the file that changed most with its lines and counts the others, or else the tools.
  "ctrl+o expand" stands at the newest folded line only (inline at the first one of each turn).
  Opened output is a scroll box: the last 12 lines, the wheel scrolls it in full screen.
- **Sub-agents**: the board lists running and the last 20 finished; enter opens the trace,
  which follows a running one (`s` stops it, `e` lists or groups its calls).
- **Key line**: the last line lists the keys that work now, from the same table that binds
  them; when they do not fit, the first ones stay. On a page the first list or choice has the
  keys at once.
- **ctrl+k** lists everything to go to, in the input box's place: what waits for an answer
  (oldest first; choosing it opens it and answers nothing), creatures, what runs, channels,
  commands, models, plugins, settings, pages. Every typed word has to be in an entry; names
  come before descriptions. tab puts a command into the input box. The draft stays as it was,
  and esc gives the keys back to the control that had them. A form or dialog that was open
  closes unanswered.
- **/** in an empty input lists the commands under the input box, which keeps what is typed.
  enter runs the one the list is on; one that needs a name or a path is filled in first.
  `/resume` lists the saved sessions the same way, the pinned ones first, and finds them by
  words said in them; the ones put away are there only when they are found, and those in
  which Studio raises creatures never.
- **esc** is one step back: the palette, a dialog, a page or a detail beside the chat (to the
  page it was opened from), an edit, the draft. Only when nothing of that is left does it stop the
  creature (or the `!` command, when that began last), and only pressed twice: the first press shows `esc again stops <name>` for two
  seconds, and any other key ends that (one that only moves the cursor in the input box is not
  seen). A cleared draft comes back with ↑, in
  this run only. Inline, esc with nothing to do also lets the live `<ui>` blocks go to
  scrollback.
- **ctrl+c** clears the draft, else stops the same at once, else closes the dialog that is
  open; with nothing of that a second one leaves. Three within a second each leave whatever is open, as KohakuTUI would end the
  process then. A channel has no creature to stop.
- **Selecting text** (full screen): a drag selects and copies on release; shift+drag is the
  terminal's own selection (option+drag in iTerm2). A double-click takes a word or a path, a triple-click a
  line, ctrl+c copies the selection once more and ends it, esc ends it, and a click acts when it
  is released.

## Keys

`keys/table.py` holds this table; binding, the key line and `?` read it too.

| Key | Does |
| --- | --- |
| **Everywhere** | |
| `tab` | next area, control or field; from the input: into the newest block |
| `↑↓` | pick; in the input: what was sent before |
| `←→` | change a choice |
| `alt+↑↓` | the chat above, the chat below (ctrl+pgup, ctrl+pgdn) |
| `↓` | from the input: sub-agents, jobs, approvals (inline) |
| `ctrl+b` | creatures, sub-agents, jobs and approvals |
| `ctrl+t` | full screen on, off |
| `ctrl+o` | open every folded call |
| `esc` | one step back; it also clears the draft (↑ returns it) |
| `esc esc` | stop what you see: the creature, the team of a channel, or your ! command that runs last |
| `ctrl+k` | go to anything: a creature, channel, command, model, setting |
| `ctrl+c` | clear the draft, else stop at once; twice when idle: leave |
| `ctrl+d` | leave (in an empty input) |
| `F1` | these keys (? in an empty input, /keys) |
| `alt+n` | when all creatures of the server do not answer: restart them |
| `alt+t` | while the service of a model does not answer: ask it now |
| `alt+x` | while the service of a model does not answer: stop trying |
| `alt+m` | when a money limit ended the turn: go on with more |
| `alt+g` | download what opens every kind of sound and video, where the creature runs |
| `alt+l` | end the short lesson above the input |
| **Writing** | |
| `enter` | send; while a turn runs: queue |
| `ctrl+s` | send now, ahead of the running turn (ctrl+enter); in an empty input the last queued message |
| `shift+enter` | new line (alt+enter, or \ then enter) |
| `ctrl+x` | cancel the last queued message; one that was not sent goes back into the input |
| `/` | commands (in an empty input) |
| `@` | name a file (the creature is told where it is) or a creature |
| `!` | run a shell command in the creature's folder |
| `ctrl+r` | search what was sent before |
| `ctrl+g` | write the message in $EDITOR |
| `alt+v` | attach the picture on the clipboard (a file: /attach) |
| **Approvals and questions** | |
| `F2` | open what waits above the input |
| `alt+j` | show the next one waiting |
| **Full screen** | |
| `alt+1 … 5` | Chat, Graph, Work, Debug, Settings |
| `ctrl+↑` | pick a message, then its keys are on the last row; enter uses its block |
| `ctrl+f` | find in the conversation |
| `pgup pgdn` | scroll what is shown |
| `ctrl+home end` | top, bottom of the conversation |
| `alt+r` | the list of chats, shown or not |
| `alt+s` | what runs: beside the chat from 160 columns, else Work |
| `F6` | next area |
| `alt+←→` | width of the panel with the keys |
| `drag` | select and copy text (shift+drag: the terminal's way) |
| **On the Graph page** | |
| `s` | the creature sends to the channel, or no longer |
| `l` | the creature listens to the channel, or no longer |
| `m` | the creature's model |
| `t` | stop the creature, or start it again |
| `x` | remove the creature or the channel whose name is selected |
| `e` | change the channel, when a creature reads it, or how many it may spawn |
| `b` | whether the creature asks before it changes something |
| `a` | add a creature |
| `n` | a new channel |
| `u` | undo the last change to a channel or to who sends or listens |
| `i` | connect Claude Code, Codex, agy …; who is here |
| `p` | another picture for the creature |
| `d` | let the creature become two, with the same past |
| `g` | have the second one tell the first what it learned, and leave |
| `↑ ↓ ← →` | over the creatures, the channels and where they cross |
| **On the Work page** | |
| `s` | stop the call or the sub-agent |
| `w` | stop what the call waits for |
| `b` | let the call run in the background |
| `p` | pause or resume the drive |
| `e` | edit the drive or the note |
| `o` | open the creature's conversation |
| `n` | a new drive |
| `↑ ↓` | the entry above, below; it is shown beside the list |
| **On the Debug page** | |
| `←→` | logs, events, the system prompt, tool calls |
| `w` | the records of another creature, or of an agent that a plugin ran beside one |
| `/` | find in what is listed |
| `↑ ↓` | the record above, below; on the newest one, new records are followed |
| **On the Settings page** | |
| `space` | switch on, off |
| `w` | another creature's settings |
| `/` | find a setting |
| `tab` | between the list and the rows beside it |
| `↑ ↓ ← →` | pick (pgup, pgdn: ten rows); change a choice at once |

## Dependencies

- `kohakutui` (App, components, themes)
- `kohakuterrarium.modules.output` / `modules.input` (module contracts, `OutputEvent`, `UIReply`)
- `kohakuterrarium.terminal.launch.commands` (trusted context for `needs_engine` commands)
- `kohakuterrarium.session.history.replay` (live-branch selection for resume)
- `kohakuterrarium.llm.profiles` (presets, API keys, default model) and
  `studio.identity.mcp.servers` (MCP list) for `/model` and `/config`
- `kohakuterrarium.studio.identity.llm` (providers, their model lists, saving a preset) and
  `llm.profiles.access` (which models a creature may use) for `/model`
