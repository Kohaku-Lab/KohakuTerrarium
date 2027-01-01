# `api.auth`: authentication / authorization at the API server layer

Four optional, independent gates that stack at the API server boundary:

| Layer | Gate | Where it lives |
|---|---|---|
| L1 | Host selection | frontend-only (`VITE_KT_BUNDLED` build flag) |
| L2 | Host token (bearer / WS sub-protocol) | `gates/host_token.py` + `gates/subprotocol.py` |
| L3 | Admin token (`X-Admin-Token`) | `dependencies.verify_admin_token` |
| L4 | User accounts (sqlite + bcrypt) | `db.py` / `accounts/users.py` / `accounts/sessions.py` / `accounts/tokens.py` / `routes.py`; `gates/login_gate.py` |

In `required` mode `login_gate.UserLoginMiddleware` closes every `/api/*` and
`/ws/*` path to anonymous callers, in standalone and lab-host mode alike. A route
that must work before login is added to `PUBLIC_PATHS` there and to the table in
`tests/unit/api/auth/gates/test_login_gate.py`. Each account has a node of its own in every
mode (`nodes/scopes.py`), and workers of its own: `nodes/worker_tokens.py` finds the account of
the token a worker shows, and of a paired machine by whoever allowed it.

`accounts/first_admin.py` says who the first administrator is and what is theirs. While accounts
are on and there is none, the console, the log and the login page name the command, and
`POST /api/auth/first-admin` makes one for somebody at the computer or with the admin or
host token. The sessions, Gems and Symbionts from before there were accounts stay in the
shared folders and belong to the first active administrator: `api/restore/boot.py` writes
in the list of what runs which node brings a session back (only in `required` mode; in
`optional` the sessions stay with callers without a login), `api/managers/keeper.py` and
`api/link/door.py` do the same for the others. With accounts off, all is as before.
`carry_over.py` copies the projects, marks, preferences and the records of Studio to where they
are used when that changes (at the start of the server, at a switch, when the administrator is made),
and notes in `users/carried_over.json` who has them and what went along.

`gates/login_tries.py` makes the next login with a name wait after five wrong passwords in a
row, longer each time up to a minute. It counts by name, whether the account exists or
not, in memory; the 401 and the 429 of `POST /login` carry `wait_seconds`.

`accounts_mark.py` says what an account can see of accounts, for the kind `accounts` of `/ws/changes`.

`logins.py` knows where an account is logged in: browsers (rows of `accounts/sessions.py`), programs
(a login of the kind `api`, which has a token and a cookie session of its own) and the API
tokens the user made. A new password ends the other browsers with their sockets and leaves
programs and tokens, which the answer lists; `login_routes.py` has the routes.
`unsaved_logins.py` keeps a login in memory while the disk is full: every question about
sessions and tokens looks there first, `accounts/changes.py` saves it once there is room, and
the audit counts what is left. `db.py` then gives a connection that only reads. `contact` in
`config.py` is the one line that says whom to ask, public and written by an administrator
(`contact_routes.py`). `host_paths.py` gives each account a Studio project of its own; the
one of the first administrator is the project of the server. How a copy of a session or a
Pearl goes to another person: `api/given/receiver.py` finds the folders of a user name and tells
that person, and `studio/persistence/giving/` and `studio/sessions/pearls/giving.py` write
the copy there.

`gates/public_requests.py` refuses requests from the internet while neither a host token nor
required accounts are set (`refuse_public_without_login`). `gates/entrance_mark.py` names the
paired device of a request that came through the entrance of `api/remote_access`; such a
request has passed a stronger check than L2 and the launch cookie, and still meets L4.
`gates/caller.py` says whether somebody at this computer asks. `gates/known_device.py` tells
one device from another, to give each its own look back (`studio/identity/ui_prefs/`); it opens
nothing.

`config_read.py` keeps the `[auth]` table beside `config.toml` (`auth-kept.json`) whenever it was read
or written as a whole; a file that cannot be read counts as what was kept. Without that,
`AuthConfig.only_here` is set: `gates/only_here.py` answers this computer alone and looks at the
file again, once a second at most, when somebody else asks.

`gates/launch_token.py` keeps the server of the desktop app to its window. What comes under another
name than this computer's or through a proxy goes to `gates/let_in_names.py`: without L2 or L4 it
gets in only under a name the user let in (`app_names`), whatever `refuse_public_without_login`
says. The name is that of `Host`; `X-Forwarded-Host` counts only beside a `Host` of this computer,
where no page of a browser can set it unasked. A `Host` with the port of the app itself is refused
and never offered: a website that gives its name the address 127.0.0.1 asks so, and no proxy does.
What is open under a name ends when it is taken away.

The three paths of `kt-link` (`gates/link_paths.py`) pass every gate: an invitation or a key is
checked where it is used. `gates/program_pass.py` lets other programs of the user in, such as the
VS Code extension: a request signed with the key file, for this port and once, gets a pass that
ends with the server. It stands in for the launch cookie alone; L2 to L4 are checked after it. The extension's side is `extensions/vscode/src/host/connect/app.cjs`.

`gates/page_folder.py` lets the page of a file, which runs in a closed frame without a login, load what lies
beside it. Whoever opens the page asks for a key to its folder (`POST /api/files/page-folder`); the key stands in
the address of each file. A request with it becomes a `GET /api/files/raw` with the login headers of
whoever asked, before every other gate, so that each of them judges it anew: a logout, a removed device or
another host token ends the key. The entrance finds the paired device by it. A key reads one folder and
below, also not through a link that leads out, and single files elsewhere that the page names itself, which its
maker adds (`POST /api/files/page-folder/{key}`). It ends when the view of the page closes, which sends an empty
`POST /api/files/beside/{key}/`; one that was left behind ends after a day without use. A film or a sound that is
shown by itself plays with such a key too.

`gates/socket_ticket.py` logs in the WebSockets of a page on another address, for all
layers at once: a single-use ticket carries the rights of the request that got it.
A check that needs the admin token uses `dependencies.holds_admin_token`, which
knows tickets, and does not read the header itself.

## Architectural invariant

**Auth is a horizontal concern at the API server layer.  It does not
leak into Studio, the engine, the terrarium runtime, the session
store, or any module below `src/kohakuterrarium/api/`.**

A request that reaches a handler may carry `request.state.user` (an
authenticated User dataclass), but the handler hands that user's
identity off to `Scopes.get_or_create(user.id)` and then operates
on the service of the returned node exactly as the standalone code path
operates on its single one.  The engine itself never sees
the user.

An account that was deleted or is not active gets no node: `Scopes` reads that
when it is about to make one, under the lock that also stops one, so a caller that
read the accounts earlier cannot bring its creatures back.

This isolation has two payoffs:

1. **Single-tenant code stays single-tenant.**  No `user_id` parameters
   ever appear on engine / Studio / session-store methods.  The
   framework is a single-user library; the auth layer multiplexes it
   on the HTTP boundary.
2. **The CLI / TUI / `kt run` paths are auth-agnostic.**  They construct
   a `Terrarium` directly and use it.  Only the FastAPI server pulls
   in `api.auth`.

A unit-test guard enforces no `from kohakuterrarium.api.auth.*` imports
outside `src/kohakuterrarium/api/`: see
`tests/unit/api/auth/test_auth_module_isolation.py`, whose allowlist
names the files of `kt admin` and why each may; any future cross-boundary
importer must be added to the allowlist with a written reason.
