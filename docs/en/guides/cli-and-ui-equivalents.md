---
title: The same in the page, ktui and kt
summary: "For each thing to do: where it is in the page, in the terminal interface, and as a command."
tags:
  - guides
  - cli
  - ktui
  - desktop
  - reference
---

# The same in the page, ktui and kt

Whatever you know from one of them, find it here in the others. **Page** is the web page and the desktop app, **ktui**
the [terminal interface](ktui.md) that `kt` opens, and the last column a command for a terminal or a script. An empty
field means that this way does not have it. In ktui, `ctrl+k` and a word finds every command and setting; what only the
page has is marked `↗` there and opens it.

## Sessions

| To do | Page | ktui | `kt` |
|---|---|---|---|
| Start a creature or a team | **New session** | the launcher; `/new` in a session | `kt run <creature>`, `kt ui <creature>` |
| Go on with a saved one | **History** → **Resume** | the launcher, `/resume` | `kt resume`, `kt resume --last` |
| Join one that runs in a server | open it | the launcher | `kt attach` |
| Rename, pin, archive, delete, bring back a deleted one | the `···` of a session | `→` in the launcher, `/sessions`, `/rename`, `/deleted` | |
| Search what was said | the search of **History**, `Ctrl+K`; **View** → **Find** in one | the launcher, `/resume` | `kt history search <session> <words>` |
| Prepare a session for search by meaning | **History** → **View** → **Find** → **Build embeddings** | | `kt history index <session>` |
| Rebuild its full-text index | | | `kt history rebuild <session>` |
| Go on from an earlier point | the branch button under an answer | `ctrl+↑` to it; `/fork` | |
| Save it as a file | `···` → **Export** | `/export` | |
| Give a copy to another account | **Give a copy to…** | `/give` | `kt admin users give` |
| Give it one task and end | | | `kt run --task`, `kt resume <session> --task` |

## In a session

| To do | Page | ktui | `kt` |
|---|---|---|---|
| Change the model | the name of the model at the message box | `/model` | `--llm` |
| Answer a question or a request | the card in the chat, **For you to decide** | `F2`, `alt+j` for the next | |
| Stop | **Stop** | `esc` twice | `ctrl+c` |
| Let a creature ask before changes, or go ahead | beside the model | `b` on the Graph page | |
| Turn a tool or plugin on or off | the session's **Settings** → **Tools & Plugins** | the Settings page (`alt+5`), `/plugin`, `/module` | |
| Add creatures and channels, connect them | the **Graph** | the Graph page (`alt+2`) | `--add`, `--channel` |
| Have a creature become two | its menu → **Become two…** | `d` on the Graph page, `/bud` | |
| See what runs, and stop one thing | the chat, **Status** | the Work page (`alt+3`) | |
| Work toward a goal | `/goal`, **Drives** | `/goal`, the Work page | `kt drive` for a saved session |
| Work on a server or in a container | **Where it works** | `/at` | `kt run --at <place>` |
| See logs, events, the system prompt, tool calls | **Debug** | the Debug page (`alt+4`) | `kt serve logs` |
| Terminal, files, Git changes, screens, canvas | beside the chat | `!` runs a command; `/pearls` reads what was made | |

## Creatures, agents and packages

| To do | Page | ktui | `kt` |
|---|---|---|---|
| Raise or change a creature of your own | **Studio** | `/studio` | |
| Set up and talk to a Gems | **Gems** in the sidebar | `/gems` | `kt gems` |
| Connect Claude Code, Codex, agy or another agent | **+** in the list of agents → **Claude Code, Codex, agy …** | `/invite`, `i` on the Graph page | `kt link add`, `kt link invite`, `kt link list`, `kt link remove` |
| Find and install a package | **Library** → **Browse**, **Install from source** | `/setup` installs the recommended ones | `kt marketplace search`, `kt install` |
| See what is installed | **Library** → **Installed** | Settings → **Packages** | `kt list`, `kt info` |
| Update, uninstall | **Library** → **Installed** | | `kt update`, `kt uninstall` |
| Change the files of a package | **Library** → **Installed** → **Edit files** | | `kt edit` |
| See the tools, plugins and models that packages bring | **Library** → **Modules** | `ctrl+k` | `kt extension list`, `kt extension info` |
| Choose marketplaces | **Library** → **Marketplace sources** | | `kt marketplace list`, `add`, `remove`, `reset`, `refresh` |
| Begin a package, check one | **Studio** makes one of what you built | | `kt extension new`, `kt validate` |

## Models, keys and settings

| To do | Page | ktui | `kt` |
|---|---|---|---|
| Connect the first model | the first page, or Settings → **Providers** | `/setup` | `kt setup` |
| Sign in to a subscription | Settings → **Providers** | `/login <provider>` | `kt login <provider>` |
| Add, change or delete a provider or a key | Settings → **Providers** | `ctrl+k` → **Providers** | `kt config provider`, `kt config key` |
| Add a model, choose the default | Settings → **Models** | `ctrl+k` → **Default model** | `kt model list`, `kt model default <name>`, `kt config llm` |
| The models for compaction and pictures | Settings → **Models** | `ctrl+k` → **Model for compaction**, **Default model for pictures** | `kt config compaction`, `kt config pictures` |
| The model that writes down what you say | Settings → **Models**, **Voice** | | `kt config voice` |
| How long KT asks a silent service again | Settings → **Providers** | `ctrl+k` → **Wait and ask again** | `kt config provider outage` |
| MCP servers | Settings → **MCP Servers** | `ctrl+k` → **MCP servers** | `kt config mcp`, `kt mcp list`, `kt mcp logout` |
| Ask before changes, in the whole KT | Settings → **Behaviour** | `ctrl+k` → **Ask before changes** | `kt setup --approvals ask` or `free` |
| How many creatures a creature may add | Settings → **Behaviour** | `ctrl+k` → **Spawned creatures** | `kt config spawn` |
| When messages of a channel are read | Settings → **Behaviour** | `ctrl+k` → **Channel messages**; `e` on the Graph page | `kt config attention` |
| Which kinds of Drives there are | Settings → **Behaviour** → **Advanced** → **Drives** | | `kt config drive` |
| A process of their own for creatures | Settings → **Behaviour** → **Advanced** → **Where creatures run** | `ctrl+k` → **Creatures in a process of their own** | `kt config node` |
| Log files, download sources | Settings → **Files**, **Version and updates** | `ctrl+k` → **Log files**, **Download sources** | `kt config logs`, `kt config downloads` |
| Theme, language | Settings → **Appearance** | `/theme`; `ctrl+k` → **Appearance** | |
| See and edit the settings files | Settings → **Files** | | `kt config show`, `path`, `edit` |
| Say where a folder went after a move | | | `kt config moved` |

## Cost, space and health

| To do | Page | ktui | `kt` |
|---|---|---|---|
| What this session cost | the session's **Settings** → **Cost** | Settings (`alt+5`) → **Cost** | |
| What all sessions cost, and what is left of a subscription | **Lab** → **Open stats**; Settings → **Providers** | `/usage` | `kt usage` |
| What lies on the disk | Settings → **Files** | `/space` | |
| Update KT, go back a version | Settings → **Version and updates** | | `kt self-update`, `--rollback` |
| Check model, network and packages | | | `kt doctor` |
| See what is open to others | Settings → **Security check** | | `kt doctor` |
| Remove KT | the list of apps of your system | | `kt self-uninstall` |

## Server, devices and people

| To do | Page | ktui | `kt` |
|---|---|---|---|
| Start, stop and restart the server | Settings → **Version and updates** restarts it | | `kt serve start`, `stop`, `restart`, `status` |
| Start it at login | Settings → **Startup** | | `kt serve at-login on` |
| Open the page or the app | | `ctrl+k`, an entry with `↗` | `kt web`, `kt app`, `kt open` |
| Use it from the phone | Settings → **Phone and remote** | | `kt serve tunnel` |
| Let ChatGPT or another agent work here | Settings → **Phone and remote** → **Agents** | | `kt mcp-serve` |
| Join other computers | Settings → **Machines** | `/machines` | `kt host`, `kt client`, `kt service` |
| Accounts and invitations | **Admin** → **Accounts**, **Invitations** | | `kt admin users`, `kt admin invitations` |
| Host token and admin token | **Admin** → **Security** | | `kt admin set-host-token`, `set-admin-token` |
| Move saved sessions to an account | | | `kt admin migrate` |
| `kt` on the PATH | Settings → **Desktop** → **Terminal command** | | `kt shims` |

Some things exist in one place for a reason: a script needs no page, so `--task` is only a command; watching a
screen and drawing on a canvas need a page; and removing KT, or moving sessions while KT stands still, is done from a terminal.

## See also

- [The terminal interface](ktui.md): every page and key.
- [Settings](settings.md): the page Settings, part by part.
- [`kt`](../reference/cli.md): every command with its options.
