# utils/

Shared utilities and helpers used across the framework. Provides a custom
colored logger based on the `logging` module (format:
`[HH:MM:SS] [module.name] [LEVEL] message`) and small helpers for
tasks and blocking calls.

## Files

| File             | Description                                                                                                                       |
| ---------------- | --------------------------------------------------------------------------------------------------------------------------------- |
| `__init__.py`    | Re-exports logging and async utility functions                                                                                    |
| `logging.py` | `get_logger`, `set_level`: structured logging with colors in the terminal; tokens and logins of addresses never reach a line |
| `log_files.py`  | How long log files are kept, and the daily removal of older ones in the background                                                |
| `kt_logger.py`   | `KTLogger`: `Logger` subclass whose level methods take structured fields as keyword arguments                                     |
| `async_utils.py` | `let_loop_run`, `cancel_tasks`, `start_in_daemon_thread`; `Bound`: several context variables set for one stretch of code after another, as each step of a stream needs it |
| `loop_steps.py` | `part`, `in_steps`, `run_step`: which tool, hook or other part from outside KT has the event loop now, and for how long |
| `secrets.py` | `mask_secrets`, `find_secret`, `hide_logins`: keys, passwords and the login of an address in text that is stored or shown |
| `wording/carried.py` | `clean_text`, `clean_values`: text that UTF-8 can hold; `says_yes`: a yes or no that a model wrote as text; `fault_text`: what an exception says |
| `browser_page.py` | `shown_in_browser`: opens a page in the person's browser, whose own messages stay out of the terminal |
| `stdin_line.py` | `next_line`: one line of stdin; a read that nobody waits for any more never holds the process, and its line goes to the next caller |
| `switches.py` | `Switch`, `unread`: every environment variable of KT that takes a word, a yes or no or a number, how it is read, and which values nobody knows |
| `timing/clock.py` | `Clock`: waits for a time of day, and notices a computer that slept or a clock that was changed; its double is `testing/clock.py` |
| `timing/happenings.py` | `Happening`, and the rules that say which of them count: `fits`, `read_rule`, in words `rule_in` and `say` |
| `timing/together.py` | `until_next`: parts that look at something every so often wake the process at the same moments |
| `timing/found_at.py` | `found_at`, `reading`: an answer that was found before it was asked for says so (`refused`: one that lacks a file), and who notes "nothing changed since" beside it hears that |
| `days.py` | `read_days`, `falls_on`: weekdays and days of the month as a schedule names them; one that a month lacks is its last day |
| `wording/language.py` | `LANGUAGES`, `closest`, `system_language`: which of the web page's languages a person reads; `prefer` sets another one for the whole process |
| `wording/answered.py` | `quote_of`, `part_of_quote`, `split_answered`, `answered_line`, `told_answered`: the earlier message of a chat that a message answers, as it is sent, shown and told to the model |
| `wording/plain.py` | `plain_text`: what a text written in Markdown says, for places that draw plain text |
| `wording/signs.py` | `signs_shown`: a path or a command with each sign that nobody sees as `[U+202E]` |
| `wording/sentences.py` | `speaker`: says the sentences of a table in the language of the user |
| `install/` | This KT as something installed: how it got here and its commands (`kind`), what is wrong with its libraries (`health`), whether a checkout asks for others since it was installed (`checkout`), what a command says then (`trouble`) |
| `platform/over_open.py` | `rename_over_open`: a rename over a file that another program has open, on Windows |
| `platform/system_program.py` | `system_program`: a program of Windows itself by its whole path, whatever lies in the folder where KT was started |
| `platform/webp.py` | `has_webp`: whether Pillow reads and writes WebP here; on Android it does neither |
| `media_types.py` | `media_type`: the media type of a file by its name, the same on every machine; the only module that uses `mimetypes` |
| `deleted.py` | Where a file lies that Studio deleted and that can still come back: `studio_shelf` of an account, `lies_at` for the sessions that ran with it |
| `former/` | Where a module or name of an older KohakuTerrarium is now: the one table `places.json`, asked only for a part that is not found; what is there works under its former path, with one line in the log, and a message about what is gone names what took its place |
| `file/ignore.py` | Per-search directory-scoped `.gitignore` rules, ancestor inheritance and excluded-parent caching |
| `file/walk.py` | File/directory iteration that enters each real folder once, `Watch` that ends it early, and glob filtering, for the search tools |
| `file/text/toml.py` | `tomllib`, also on Python 3.10, which has none of its own |
| `tool_names.py` | `RENAMED_TOOLS`, `IMPLIED_ARGUMENTS`, `current_tool_name(s)`, `whole_tool_names`: former names of renamed and merged tools |
| `steps/words.py`, `steps/conditions.py` | The words of `browser_act` and `computer_do` in one table, each read by the other, and conditions read as they are meant |
| `steps/typed.py` | The arguments of those two without the text they type, for every line that tells of a call |
| `gitview/` | What changed in a working tree since its last commit, read without running anything the repository names (see `gitview/README.md`) |
| `file/hold.py` | `FileHold`: keeps an open SQLite file with a write-ahead log locked for its readers, whatever else this process closes (Linux only) |
| `network/lan_address.py`, `network/cards/` | `lan_address`: where other devices of the network reach this computer; a VPN or a proxy that takes the way to the internet does not change it. `cards/` lists the network cards of Windows, Linux and macOS and chooses the real one |
| `network/json_text.py` | `json_text`: JSON as a browser reads it too; NaN and the infinities are `null` |
| `network/listening.py` | `keep_listening`: a server on Windows outlives a client that breaks off while it connects; Python up to 3.13 closes the listener. Everything of KT that listens calls it first |
| `network/staying.py` | `stay`: the local address of a sign-in that ended answers for a while longer, so that its page can be loaded again; `end_stays` before the next one, which may need the port |
| `platform/disk_room.py` | `is_full`, `has_no_room`, `connect_still`: whether a disk has room, and reading a database without any |
| `file/outlast.py` | `force_commits_to_disk`, `force_to_disk`: wait until the drive has what was written, so that a power cut does not take it |
| `file/share.py` | `on_share`, `journal_mode`, `can_lock`, `on_this_computer`: databases on a network share go without a write-ahead log, and what can be made again is kept on this computer; `beside_program`: whether a file is on the drive the program runs from |
| `file/atomic.py` | `write_atomic`, `write_json`, `write_user_text`: a file is replaced as a whole. Windows refuses whoever opens it just then, so what KT replaces is read with `read_all`, `read_json` or `open_to_read`, which wait |
| `file/private.py` | `write_private_text`, `read_private_text`, `restrict_to_owner`, `ensure_private_file`: secret files only their owner can read (POSIX); `SECRET_PLACES`: everything in the config folder that holds secrets |
| `file/parsed.py` | `ParsedFile`: the content of a small settings file, parsed again only once it changed; `parse_known`, `read_known_to_change`: a small settings file in which a value that means nothing costs only itself; the log names it |
| `process/identity.py` | Whether a recorded process id still names the process it was recorded for (`identity`, `match`): ids are reused |
| `process/after_end.py` | Linux and macOS. `end_with_us`: a command ends when this process does, however that ends, until `may_go_on`; a small shell beside it sees to that. `leaving_nothing`: the same for a program that a library starts, such as an MCP server, and nothing it started outlives it |
| `process/mark.py` | Linux and macOS. `with_mark`: a mark in the environment of a program, by which `marked` finds all it started, also in sessions of their own, and `end_marked` ends them |
| `process/running.py` | `running`: every program that runs, with its name and the one that started it; `above`: those above one |
| `process/left.py` | `left_in`: what a command that ended left running, on every system, and `end` for all of it. `LeftEarlier`: the same from the `Traces` that a KT which has ended wrote down; only processes proven to be the same |
| `process/in_app/` | Android. A process of its own for Python code in the app, which has no Python program to start: `outside` asks the Java part of the app for one, gives it the code and ends it, and keeps the next one ready for five minutes; `inside` is what runs in it, and needs nothing of KT |
| `process/job.py` | Windows. `join_own_job`: what this process starts, and what that leaves behind, ends with it. `resume_in_job`: a command in a job of its own, which ends all of it; a program that asks to leave its job (`CREATE_BREAKAWAY_FROM_JOB`) may, and is still ended, but behind Git's shell it is refused when KT computes without a pause in the moment it asks. With `ends_with_us` the job ends with KT, however that ends, for as long as the command runs; what it left behind goes on |
| `outside/` | The way to the internet of `launcher/outside/` for the libraries of KT: httpx (`clients`, `transports`), websockets (`sockets`), dulwich (`dulwich_way`), git, pip and uv (`running`), the index of pip and uv, the user's or the one that is good here (`index`), and the `Refusal` for an address that was not reached (`refused`). Every connection that leaves this computer is made with one of them |
| `fetching/` | Programs of others that KT fetches: `files` (downloads that go on after a break, also by another way of `launcher/outside/ways/`, checked by SHA-256), `wheels` (Python packages beside KT), `once.SetUp` (one set-up at a time, with its stage and its fault) |
| `process/claim.py` | Who has something, told in a file that several computers share: a count that goes on, no lock and no clock |
| `file/guard.py`, `file/lock.py`, `file/path.py` | Read-before-write guard, file locks, filesystem path coercion |

## Dependencies

Logging and async helpers use Python stdlib. Ignore matching uses `pathspec`
to compile patterns to Python regular expressions; runtime traversal does not
invoke Git.

## Search ignore rules

`GitIgnoreFilter` keeps a per-search cache of each directory's rules and parent
exclusion decisions. Scope starts at the nearest ancestor containing `.git`
(file or directory), or the caller's search root outside a repository. This
preserves ancestor rules when a recursive glob narrows traversal to a prefix.
Only `.gitignore` is read: global excludes, `.git/info/exclude`, Git's index and
Git configuration are not consulted. Case handling preserves the previous
`fnmatch` convention: insensitive on Windows, sensitive on POSIX.

Pattern compilation uses `pathspec`'s `GitIgnoreSpecPattern`. Matching applies
last-match precedence to the entry itself; ancestor matches are handled by
cached parent decisions. This avoids directory re-inclusions overriding a
separate exclusion of a child, and preserves pruning of excluded parents.
Trailing `/**/` is expanded to `/**/*/` before compilation so the pattern
matches descendant directories without excluding the prefix directory itself.
The unit suite compares these combinations with `git check-ignore --no-index`.

The cache lasts for one invocation, including unreadable or absent ignore
files. The next search sees edits to rules. Invalid patterns are skipped
without discarding valid lines. Hidden-entry and fixed-directory exclusions
are independent and retain their existing behavior; `gitignore=false` only
turns off `.gitignore` processing. Shallow glob candidates retain `Path.glob`
semantics and receive the same ignore predicate before result limits apply.
