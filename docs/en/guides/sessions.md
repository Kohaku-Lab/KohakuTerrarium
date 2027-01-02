---
title: Sessions and resume
summary: Why a creature stops and what to do then, going on with an old session, projects, finding, compacting, exporting and moving sessions.
tags:
  - guides
  - session
  - resume
  - history
  - stop
  - compaction
---

# Sessions

A session is one creature or one team with all it said, did and spent. It is one file, `.kohakutr`. You go on with it when you
like, search in it, branch off from any answer, and give it to somebody.

To look into one, turn by turn: [Inspector and saved sessions](inspector.md). What is in the file, and sessions from
Python and HTTP: [Session files for programs](session-files.md).

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Go on with an old session | **History** → the session → **Resume** | `/resume`, or the launcher (`kt`) | `kt resume`, `kt resume --last` |
| Find a session by what was said | **History**: a word in the search, a month, a creature, a project; or Ctrl+K | `/resume` | |
| Search inside one | **History** → **View** → [**Find**](inspector.md#find) | | `kt history search <session> <words>` |
| Keep one on top, or out of the way | The session's menu (`···` in **History**, a right click in the sidebar, a long press on a phone) → **Pin**, **Archive** | The launcher, or `/sessions` | |
| Go on from the middle in a new one | The branch button under an answer, in the chat or in **History** → **View** | `/fork` | |
| Compare two | **History** → **View** → [**Diff**](inspector.md#diff) | | |
| Give it to somebody, or keep it as a file | **History** → the session's menu (`···`) → **Export as a session file**, **a web page** or **Markdown** | `/export` | |
| Give a copy to another account of the same server | **History** → the session's menu (`···`) → **Give a copy to…**; see [Give somebody a copy](give-a-copy.md) | `/give` | `kt admin users give` |
| Open one that somebody gave you | **History** → **Open a session file** | | `kt resume <file>` |
| Delete it | **History** → the session's menu (`···`) → **Delete**, or a right click on its only creature beside the chat → **Delete this conversation** | The launcher, or `/sessions` | |
| Bring a deleted one back | **Restore** in the notice right after it, or **History** → **Recently deleted** | The launcher, or `/deleted` | |
| Delete several | **History** → **Select several**; on a phone it is in the sheet beside the search | | |
| Keep sessions in another folder | | | `KT_SESSION_DIR`, or `--session <file>` for one run |
| Do not save this one | | | `--no-session` |
| Choose who writes the one-line summaries | Settings → **Behaviour** → **Advanced** → **Session summaries** | | |

A branch is the team as it was at that moment. A creature you removed later is in it, with
its conversation, channels and wiring; one that joined later is not. Without an event,
`/fork` copies the team as it is now. It copies the whole team also when that is on several
machines, wherever you type it, and saves the new session on the computer that runs KT for
all of them. A session from an older KT may not know enough of
somebody who left: then the branch says who is missing.
A creature that [another program runs](external-creatures.md) goes on in a copy of that
program's conversation. Where the program cannot make one, the creature is given what was
said before as text, and the chat says so.

## When a creature stops

The end of its chat says which of these it is:

| What you see | Why | What to do |
|---|---|---|
| It finished its answer | The turn is over; a creature works on only while it has a task | Write to it, or give it a [Drive](goal.md) to stay at |
| A question with buttons | It [asks before a change](asking-before-changes.md), or has a question for you | Answer |
| "Trying again at ..." | The service of its model does not answer | [Nothing: it goes on by itself](models-and-keys.md#when-the-model-does-not-answer) |
| A red error | The model refused: a wrong key, no credit, a model that is not there | Repair it or choose another model, then send the message again |
| **Stopped** and a reason | A [limit](cost.md#stop-at-a-limit) was reached, or it repeated one call without getting further | Write to it: say what to do instead, or change the limit |
| **Continue** above the message box | KT ended while it worked | **Continue**, or write to it |
| The session is only in **History** | It was ended, or KT was closed | **Resume** |

A Gems or an outside agent that manages KT sees the same reasons when you ask it.

## When you close the window

A creature works in KT, not in the window. It goes on as long as the KT it runs in does:

| You close | What your creatures do |
|---|---|
| A tab in KT, the browser, the page on the phone | They go on. Open KT again, and you see what they did |
| The window of the installed desktop app | They stop with it and are saved. With Settings → **Desktop** → **Keep running in the tray** they go on, and also while a [Gems](gems.md) lives there |
| The window of `kt app` | They stop with it and are saved, unless a Gems lives there |
| The terminal with `kt web` | They stop and are saved |
| The terminal after `kt serve start` | They go on until `kt serve stop` |
| ktui or `kt run` | They stop and are saved. Those that run in a KT server go on there |
| VS Code | They go on |
| The lid: the computer sleeps | They stand still and go on when it wakes. **Keep the computer awake** in Settings → **Desktop** prevents that |

Sessions that ran come back when the same KT starts again, and a creature that was in the
middle of a turn goes on with it. When KT did not end in order (a crash, a power cut, its processes
ended by force), that turn is marked as cut off and goes on only when you press **Continue** or send a
message; it is in **For you to decide** until then. Whoever ends KT by force may have done it to stop
just that work, so KT asks first. An orderly stop or restart needs no question. Gems, goals
and timers go on by their own clock. One that you had paused or stopped stays so. Each is told once which of
its jobs ended with KT, and what others wrote to it that it had not read. Anything else you open from **History** → **Resume**.

## Resuming

**History** → **Resume**, on the page; its arrow chooses another machine. The session comes back with all its creatures, channels,
wires, models and notes. Commands that were running have ended with KT; what they changed outside stays as it is.

A session goes on with the config it has. When you edit the `config.yaml` or the prompt of a creature, or a `terrarium.yaml`,
sessions you start afterwards use it, saved ones do not. What you switch inside a session (model, plugins, tools) is kept with it.

### CLI resume

```bash
kt resume --last            # most recent session
kt resume                   # the most recent, those of this folder's project first; Enter takes number 1
kt resume "Shopping list"  # by title, or a part of it
kt resume graph_1a2b        # by file name, or a part of it
kt resume "retry timeout"   # by words that were said in it, when no name fits
kt resume ~/backup/run.kohakutr
```

A session that a [worker](laboratory.md) has goes on on that worker, through the KT that runs on
this computer; the list names its machine. `--here` goes on with it on this computer.

A session that a KT on this computer runs already is shown from there, as `kt attach` does.
With `--task`, or with lines on standard input, that KT does the work and the answers come back here.

It opens in ktui unless `--mode` says otherwise.

Flags the same as `kt run`: `--mode` (`cli`, `plain`, `tui`, `ktui`), `--llm`, `--log-level`, `--log-stderr`. `--pwd <dir>` works in another folder; when the old one is gone and there is no `--pwd`, `kt resume` asks for one. `--missing-images` says what happens with [pictures that are gone](#troubleshooting), and `--all-parts` uses all that [a session from elsewhere](#a-session-from-elsewhere) names.

## Going on from the middle

The branch button under an answer copies the session up to that answer into a new one and
opens it. The first session stays as it is. The new one has the files, turns and token
counts up to there. **View** → **Diff** compares the two, and **Session tree** beside it
shows what came from what. The new one starts on the machine of
the first. A team spread over several machines is copied as a whole: each part stays on its machine
and ends at the same moment. A creature that joined after that answer is not in the new session.
There is no button while one of its machines is away, or for the
session a Gems lives in.

To go on from an answer in the same session, with both creatures in one team, let the creature
[become two](become-two.md).

## Projects

A project is a working folder. The sidebar lists them under **Projects**, each with its
running and saved sessions, so the history of one repository is in one place. **History**
lists all sessions, the last used first; **Group by project** sorts them by project, and
its filter shows one project only.

- Every distinct session folder (`pwd`) is a project. Nothing is
  stored for it. A session in a subfolder of a known project folder belongs
  to that project; with nested projects the deepest one wins. The folder of an installed
  package is no project.
- **New session** offers the folder you worked in last on that machine.
- The `+` beside **Projects** (**Add folder**), rename, pin, or archive keeps it
  in `projects.json` in the config folder (per user,
  `users/<id>/projects.json`, when multi-user auth is on).
- **MCP servers** in the menu of a project are for
  [every session in it](mcp.md#for-whom-a-server-is). They are kept in the same file,
  for a project on another machine in that of the other machine.
- **Forget** removes only that record, with the MCP servers in it. The sessions stay, and
  a folder that still has sessions is still listed.
- Projects of one name show the folder above as well, such as **src** with *shop* or *blog* beside it.
- **Order:** pinned projects first, then those used last. Drag a project to put it where
  you want it; a new one then comes first. The sessions of a project are dragged the same way.
- **Move a session to another project** by dragging it there: its creatures work in that
  folder from then on. A running one moves when its turn has ended. A
  session on another machine moves between the projects of that machine while it is connected. Not
  possible for a team spread over several machines, with [external creatures](external-creatures.md),
  with creatures in different folders, or with a sandbox that locks the folder.
- Sessions with no folder (older sessions, terrariums whose creatures use
  different folders) are listed under **No project**.

A folder on a remote worker node is a different project from the same path
on this host. See [HTTP API: Projects](../reference/http.md#projects) for the
endpoints and the `project` filter of `GET /api/sessions`.

## Find a saved session

A row of the **History** page says the title or the name of the session first, below it the
summary and where that comes from (such as **from the first prompt**), then its creature,
its turns and its working folder. The small arrow on the row opens the latest exchange.

A session that another KT has open, such as `kt run` in a terminal, says so in its row.

Search, choose a project, a month or a creature, and sort by **Recently active**,
**Newest** or, for a search, **Best match** on that page. The search covers all saved
sessions, not only the ones on the screen: their titles, summaries, folders and creatures,
who gave you a copy, and what you and the creatures said in them. What tools returned is found by the search
inside a session. A row found by what was said shows that place, and **View** opens the
**Find** tab with the same words searched. There a click on a result opens the place in the conversation, and the
small button on it the turn in **Trace**.

The words are read once for each session. After an update KT does that by itself in the
background, slower while a creature works. A search that comes first shows what it has and
how many sessions are left.

**Pin** and **Archive** are in the menu of a session, and for several at once under **Select
several**. Pinned sessions stand first in their project and in **History**, the last used one
on top. Archived ones are gone from the sidebar and from the first page on a phone; in
**History** the box beside the search shows them, and a search finds them and says so. While a
archived session runs or asks you something it is in its place again. Both are kept on the
server for each user, so every browser, the phone and the terminal UI show the same.
The list of `kt resume` follows them too, and so does what a Gems sees. When a pinned session
is merged into another one, that one is pinned.

The conversations in which Studio [raises a creature](raising-creatures.md) are in none of these lists and
in no search; the same box in **History** shows them too.

## Compaction

A model holds only so much. When the context of a creature is 80 % full, KT writes a summary of the older part and puts it in
its place, while the creature works on. The last turns, your own words, exact values and the creature's
[notes](../concepts/modules/history-and-compaction.md#the-creatures-memory) stay. The session keeps every message, and the line in the chat
opens to the summary. `/compact` does it now and at least halves the context, also far below that limit.

| To do | Where |
|---|---|
| Begin at another share, or at a number of tokens | **Studio** → the creature → **More settings**, or `compact:` in its config |
| Have a cheaper model write all summaries | Settings → **Models** → **Model for compaction** |
| Summarize before a long pause gets expensive | [Compact while idle](#compact-while-idle) |

```yaml
compact:
  enabled: true
  threshold: 0.8              # compact when context hits 80% of window
  target: 0.5                 # aim for 50% after compaction
  keep_recent_turns: 5        # always preserve the last N turns verbatim
  compact_model: openai/gpt-6-luna  # cheaper model for the summarization pass
```

The creature's own model writes the summary in the cheaper of two ways, which KT works out each time:

- **In the conversation itself.** It is asked with one more message. The provider reads nearly all of the request from its cache, for a tenth of the price of input or less, and the model has every tool result in full.
- **From the text.** The older part goes out as a new request, with long tool results shortened. That costs less where tool results make up most of a conversation, and it is the way when the cache has run out.

A model you choose for all summaries reads the text. It counts from the next compaction on, in running creatures and on other machines too. A creature's own `compact_model` comes first; `inherit` there means the creature's own model. When the chosen model fails, the creature's own model writes the summary, and the line in the chat names both. Its window may be smaller than the creature's: the text is then summarized in parts.

### Compact while idle

A provider keeps a conversation in its cache only for a while: Claude for five minutes, or for an hour where KT asks for it; GPT-5.6 and later for 30 minutes, or for 12 hours with `prompt_cache_options: {ttl: 12h}` in the `extra_body` of the model, where writing costs twice as much (2.5 instead of 1.25 times the price of input). Whoever comes back later pays for all of it anew. **Compact while idle** summarizes a long conversation once, shortly before that (a minute for a cache of five minutes, up to four for a very long conversation in a cache of an hour, more where the model answers slowly), while the summary can still be read from the cache. It is off at first: a summary loses detail, and it costs money while nobody is there.

- **Where:** Settings → **Models** → **Compact while idle** on the page and the phone, the same entry on ktui's Settings page, `kt config compaction set when_idle <tokens|on|off>`, or `when_idle: 150000` under `compact:` of one creature (`0` = never for this one). You choose from how many tokens on; `on` is 100,000.
- **What it saves:** a conversation of 200,000 tokens with Claude Opus 5.6 (4 USD per million tokens of input, 5 when written to the cache, 0.20 read from it, 20 for output). Coming back to all of it costs 1.00 USD. The summary costs about 0.30 USD, of which 0.04 are for reading the conversation, and coming back to the 50,000 tokens that are left costs 0.25: 0.55 USD together. If you do not come back at all, the 0.30 USD are spent for nothing.
- **When it does nothing:** KT works out both ways with the prices it knows. It leaves the conversation alone when the summary would save less than a tenth, when it does not know a price, while anything runs or waits (a turn, a background job, a question to you, a model service that is away), when something is about to wake the creature before the cache is gone (a timer or schedule, a Drive that pauses or waits for a time, a wake planned in `/persistent` mode, a Gems), and when the computer slept until the cache was gone. It happens once in each idle time.
- **With which models:** only where the provider says how long its cache lasts: Claude at Anthropic (API key) and through OpenRouter, and GPT-5.6 and later with an API key at OpenAI or through OpenRouter. Claude Code too, with a `kt-claude-code` newer than 0.4.10: its answers say how long the cache lasts, an hour within the usage of a subscription and five minutes beyond it. What is saved there is usage of the plan. Anthropic does not publish how it weighs cached tokens, so KT compares list prices there as well. Not with a ChatGPT login, Gemini, DeepSeek or Grok, and not with older Claude models while they think, because these lose their cache with the next message anyway.
- **Who writes it:** the creature's own model, asked in the conversation itself, so that nearly all of it comes from the cache. A **Model for compaction** that you chose writes it instead. It has none of the conversation in its cache; KT counts it at its full price.

The line in the chat says that it happened while you were away, and opens to the summary. The session keeps every message, and editing or rerunning an older one goes back behind the summary as after every compaction.

## Copying or backing up sessions

The whole of KT with its projects, Gems and settings: [Back up and move](back-up-and-move.md).

**Export as a session file** in the menu of a session gives one file named after its title:
the `.kohakutr`, or a zip archive of it with its pictures and other files. It holds all of
the session, also what tools returned. Whoever gets it opens it with **Open a session
file** and can read it, search it and go on with it; what only the file brings is
[used once they say so](#a-session-from-elsewhere). A web page is only to be read, in any
browser. On a server with accounts, [**Give a copy to…**](give-a-copy.md)
does the same without a file.

```bash
# Backup
cp ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr* ~/backups/   # with its Drives (.drives)
cp -r ~/.kohakuterrarium/sessions/graph_1a2b3c4d5e6f_7a8b9c0d.artifacts ~/backups/   # if present

# Resume from a moved location
kt resume ~/backups/graph_1a2b3c4d5e6f_7a8b9c0d.kohakutr
```

To read one from a program: [`SessionReader`](session-files.md#reading-sessionreader).

### Keys and passwords in a session

KT takes the secrets in the **settings** of the creatures out of a session file, and nothing
else. Before you give a file away, or attach it to a bug report, read through the conversation:

| Taken out | Still in the file |
|---|---|
| A key or password in the settings of a creature, a login in an address there, and the values of `env` and `headers` of an MCP server | Everything in the conversation: a key you pasted, what a command printed or a tool read from a file, messages, pictures and Pearls |

In the place of what is taken out the file has the words `[kept out of this file]`. When the
session is opened again:

- a value that the config file of the creature gives is read from there, as it is now;
- any other value, such as one that a program or the page gave, is taken from the
  [key store](models-and-keys.md) of the computer it was saved on.

On a computer that has neither, the session opens all the same. The creature then works
without the value, and a line in the chat names it and says where to give it: the config
file, `kt config key set` with the name in that line, or the options of the plugin.

When a deleted session is gone for good, its values leave the key store too, unless another session
in a folder that KT lists still needs them. A copy that you keep elsewhere, such as a
backup, then lacks them and asks as described above.

A file saved by an earlier KT may still hold such values. Every view and every export of
KT leaves them out. The file itself is cleaned when KT opens the session to go on with
it; the untouched file of an older format, and a file you copy by hand before that, still
have them. What you or a creature wrote in the conversation is never changed.

### A session from elsewhere

A session file also says how its creatures are built: which programs to start, which code
to load, which addresses to connect to, and in which folder to work. In a session that
came from another computer or another person, KT uses of that only what is here already:

- everything that KT brings and that installed packages bring;
- MCP servers with the same command or address, and model providers with the same address
  and key, that your settings have, whatever they are called there;
- the models for a search by meaning that KT offers itself.

The rest is left out, also extra settings that a model would be asked with, and a search
model that only the file names. The session opens all the same, and a bar above the conversation
lists what is missing with its exact command, module or address. **Use all of it** loads
the session again with everything. That holds for this session from then on, also when it
is copied or backed up here. The creature knows what it goes without and tells you when a
task needs it. Until then the session works in a folder of its own, `work/` in the KT
folder, unless you choose one when you open it.

A session of an older KT may name its recipe only by path. When that is on another
computer of the network, KT does not read it there by itself, because Windows would sign
in with your name. The creatures open with their conversation, their last instructions
and the tools of a new creature; with **Use all of it** they are what the recipe says.

The same holds for what guards the creature, such as the sandbox and
[asking before changes](asking-before-changes.md). A file that switches one of them off,
gives it looser options or says that a tool is never asked about does not do so by itself:
until you press the button, they stand as for a new creature with that config on your
computer. The list says it in words, as **Switches the sandbox off**. Stricter options are
used at once, and what you change yourself in such a session is yours.

- ktui says it above the input: `/parts` shows the list and asks once.
- `kt resume` lists it and asks once. Without a terminal, or with `--task`, it goes on
  without those parts and says so; `--all-parts` uses them.
- In Python `Terrarium.resume(...)` warns with `LeftOutWarning`; `use_all_parts=True`
  uses them. `guard_defaults={"permgate": {"enabled": True}}` has the plugins that guard
  a creature start as you say; without it they are as in the config.

Your own sessions never ask. KT writes a seal for each such part that it ran, and for each guard that
you switched off or loosened, made with a
key in the KT folder (`own_sessions.json`), so a file cannot say of itself that it is
yours. The seals are good in a backup, and on a new computer when the whole KT folder
[moved there](back-up-and-move.md). On a server with accounts a seal is for one account: a
[copy that somebody gives you](give-a-copy.md) is a session from elsewhere for you.
What an earlier KT left in the session folder counts as yours too, and so does what it saved
in another folder, or after you went back to it for a while: KT finds that in its log files.
If you take only session files to a new computer, each asks once, also when you put them there before
KT ran for the first time. A session of a
[worker](laboratory.md) is yours too: the copy that the host keeps has a seal for all that the
worker knows, so it goes on elsewhere without a question, also while that worker is away.

## When you deleted a session

It can be brought back for 30 days: with **Restore** in the notice right after deleting, or later in
**History** → **Recently deleted** (on a phone in the sheet for sorting and filtering). There one, several
or all can be brought back or deleted for good. A session comes back as it was: its name, pin, archive mark,
project, Pearls, pictures and Drives, and with the sessions that were joined into it. When something else has
its name by then, it gets a number behind it. Only the visits of
[Claude Code, Codex and other agents](symbionts.md) end with the deletion: invite them anew.

Settings → **Files** → **Recently deleted** shows how much room they take, empties them, and has the number of
days. When less than 1 GB is free on the disk, the question before a deletion and the notice after it offer to
delete for good at once, and say what that frees. With 0 days a session is gone at once; the question before it then has a box for its pictures, videos and other files.

Until then the files are in the folder `Recently deleted` of the [session folder](#where-sessions-live), one
folder for each deletion with its time and title. If KT does not start, move what is in there back into the
session folder by hand. While they are there no list, search, `kt resume` or older KT shows them.

After the days, or with **Delete for good**, the copies on other machines go too: at once, or when the
machine is back. What is still there then:

- **What it changed in your folders.** Deleting a session touches none of it.
- **Pictures, videos and other files that another saved session may show.** Settings → **Files** lists what is left.
- **What you took out before**: a session you continued in a new one from the middle, an
  exported session file or page, or a [backup](back-up-and-move.md) of the KT folder.
- **What a plugin wrote down of it** in files of its own, until that plugin runs again. KT then
  tells a plugin that asks that you deleted the session, and it can
  [forget it](../reference/plugin-hooks.md#sessions-that-a-plugin-remembers). For that a file in the
  session folder keeps a fingerprint of the session's id, and nothing else of it.

A session that you only closed is not deleted. It is in **History**.

## When a session cannot be saved

A full disk, a file held by an antivirus or a sync program such as OneDrive, a read-only folder or a drive that is not there: KT names the file and the reason, on the page, in ktui and in the terminal. While the disk is full the page says so at the top, also when KT was started then: sessions, their history and Pearls can be read, and what has to be saved, such as a new session, says why it does not work. Saving goes on by itself as soon as there is room.

- **While a session runs**: a line in the chat says that it could not be saved. KT keeps what is said in memory, tries again by itself, and takes the line away once everything is in the file. When the session or KT is closed before that, the latest messages are written to KT's own folder, or to the one for temporary files, and go into the session when KT starts or opens it again. The terminal and `kt serve stop` name the session and the file. Only when neither folder has room are they lost.
- **A setting**: the old file stays as it is. Save again once the file can be written.
- **A new session**: it does not start when its file cannot be made. Free the folder, or choose another one with `KT_SESSION_DIR`.
- **The working folder is gone**: a line in the chat says so before the answer. The creature goes on; its commands fail until the folder is back or you choose another.
- **The computer slept**: the turn goes on after it wakes. A command whose time limit ran out meanwhile tells the creature that the computer slept.
- **`kt run --task`** prints these lines on stderr, beside the answer.

## A damaged session file

A session whose file is damaged stays in every list with its name, and says so. When
something of it can still be read, resuming it recovers that; the damaged file is kept
beside the new one. When nothing can, it cannot be opened. In **History** either one can
be downloaded as it is (**Download the file**) and deleted. When its newest changes are
still in a `-wal` file beside it, the download is a zip archive of both; keep the two
together. KohakuTerrarium removes no damaged session by itself.

## Older session formats

Opening a session of an older format to continue it writes a new file beside it,
`<name>.kohakutr-v4`, and continues there. The old file stays as it was, so the
two together need more disk space. This happens once. A session of thousands of turns takes
a minute or several: every page and the terminal show how far it is and since when. Keep
KohakuTerrarium open meanwhile; if it ends, the conversion starts over. Looking at an older session in **History**, searching in it and forking it change
nothing in its file. The search index of a session is a file of its own in
`.kt-search` beside the sessions. It can be deleted: the next search builds the part
for words again, and `kt history index` the vectors, with what the model costs. KohakuTerrarium 2.x
goes on in the old file, which holds the session as it was before; what is written there becomes a session
of its own once a newer version opens or lists it. 2.2 refuses a session that also
has a `.kohakutr.v3` file; move that file away first. Sessions made with the new
version are only for the new version.

Settings > Files shows what sessions take on the disk, and of it old files, search
indexes and media. It lists the old files and what they take, and deletes them when you
ask for it. 2.x can then no longer open these sessions, and KohakuTerrarium can no
longer repair a damaged session from its old file. Sessions whose old file was written
to since are not in the list.

## Where sessions live

```
~/.kohakuterrarium/sessions/<name>.kohakutr
```

`<name>` is made by KT, such as `graph_1a2b3c4d5e6f_7a8b9c0d`, and says nothing about the content:
sessions are found by their title. `kt run` and `kt resume` print the name when they end.
`KT_SESSION_DIR` changes the root for CLI, Studio, and the web API; an explicit
`--session <path>` wins for that run. Generated media is stored beside the
session file that owns the run — including a custom `session=` path or a
`Terrarium(session_dir=...)` run — not under a global `KT_SESSION_DIR` when
those differ. Predictable sibling paths: `generated_images/` for
provider-generated images and `generated_videos/` for videos. Generic binary
tool output remains under `tool_outputs/`. They go
and come back with a [deleted session](#when-you-deleted-a-session). They stay when
another saved session may show them: a fork, a
merged or split session, or one of the same team. The pearls of a session are
deleted with it; a fork keeps its own. What stayed on the
computer KT runs on is listed under Settings → **Files** with its size, and can be
deleted there: of one session at once, all of it after a question. Use `--no-session` to opt out of session persistence.

A `kt run` in which nothing happened leaves no session file. The file stays as soon
as there was a turn, a message in a channel, a Drive, a name, a change
to the graph, or a message that still waits. A file named with `--session <path>`
always stays, and so does one that cannot be read.

A message that was sent but never reached a turn stands above the input after a resume
as **not sent**. In the web page and ktui it is sent or taken back there. `--mode cli`
and `--mode tui` name it in one line at the start: `/unsent` lists such messages,
`/unsent send` sends them and `/unsent drop` discards them.

## Disabling persistence

Sometimes you want a throwaway run:

```bash
kt run @kt-biome/creatures/swe --no-session
```

No `.kohakutr` is created. This also disables compaction's ability to recover previous rounds from disk (it still compacts in memory).

## Troubleshooting

- **The chat says that the file was damaged.** Nothing is left to do: KT put the damaged file aside as
  `<name>.damaged-<n>` and goes on in a new one with everything that could still be read.
- **Resume reports unavailable historical images.** The app and terminal check
  local `file://` references and session artifact references before opening the
  conversation. Restore the files and retry to keep the images, or confirm
  replacement with text notes when all reported references can safely be replaced.
  Lab workers inspect their own filesystem. Terminal scripts can select
  `--missing-images=ignore|warn|error`; Python callers can pass the equivalent
  `missing_images=` to `Terrarium.resume`, `adopt_session`, or `Studio.resume`.
  Python defaults to `warn`: it leaves history unchanged. The next request sends a
  note for each missing image that the model has answered already, and fails for one
  it has not. `ignore`
  skips inspection; `error` raises `MissingResumeImagesError` before adopting the
  session. The exception carries a `report` with counts and individual references.
  `inspect_resume_images(path)` can also return the report without starting an agent.
  Both are available in `kohakuterrarium.session.resume.images`.
- **An image disappears after resume.** Run `/repair-images` on an idle creature
  with a persisted session, then confirm the preview with
  `/repair-images --apply <confirmation>` (or the web confirmation). This only
  replaces missing originals or session artifacts in identifiable, completed older
  turns. A changed context or file set requires a fresh preview. Repair saves the
  active branch's context; recorded events and sibling branches remain intact.
  Restore or reattach images from interrupted, unfinished, or unidentified turns
  rather than replacing them automatically.
- **Compaction runs forever / OOMs.** The summary is written by the creature's own heavy model. Choose a cheap **Model for compaction** in Settings → **Models**.
- **I edited a creature, and a resumed session does not show it.** A session goes on with the config it was started with. Start a new session to use the edited one.
- **`kt resume` can't find a session I just saw.** Sessions are found by their title or file name in `~/.kohakuterrarium/sessions/`. If you moved the file, pass the full path.
- **Generated images are missing after copying a session.** Copy the sibling `<session>.artifacts/` directory too, not just the `.kohakutr` file.
- **Large `.kohakutr` files.** The event log is append-only; long sessions grow. Archive old ones or split work across sessions. Compaction shrinks the live conversation but keeps the full event history for search.
- **Sub-agent output missing from resume.** Everything a sub-agent said and did is in the session as it happens. If KT was killed meanwhile, only the answer that was just being written is missing.

## See also

- [History search](history-search.md): FTS, semantic, and hybrid search over session history.
- [Configuration](configuration.md): compaction recipes and session flags.
- [Programmatic Usage](programmatic-usage.md): driving agents and engines from Python.
- [Reference / Python API](../reference/python.md#sessions): `SessionReader` / `SessionStore` signatures.
- [Concepts / history and compaction](../concepts/modules/history-and-compaction.md): how compaction works.
