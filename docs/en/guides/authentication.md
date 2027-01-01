---
title: Authentication
summary: "A login for a KT that others can reach: one token for everybody, or accounts with sessions, settings and rights of their own."
tags:
  - guides
  - deployment
  - authentication
---

# Authentication

On your own computer KT needs no login. As soon as others can reach it, give it one: a single token for
everybody who may use it, or accounts, where each person has sessions, settings, folders and rights of their own.

| You want | Set |
|---|---|
| KT on a computer of yours, used from your phone or laptop | nothing here: [pair the device](use-from-outside.md) |
| One server for you alone, in a network or behind a proxy | a **host token** |
| A server that several people share | **accounts**: Settings → **Account** → **Several people use this KT** ([more](#switching-accounts-on-in-the-page)) |
| Some may chat and not change keys, models and packages | accounts, or an **admin token** beside the host token |

Everything is off by default, and each can be turned on alone.

## Where to set it

| To do | Web page, desktop app | Command line, files |
|---|---|---|
| Set or replace the host token | **Admin** → **Security** | `kt admin set-host-token`, `kt admin rotate-host-token` |
| Set or replace the admin token | **Admin** → **Security** | `kt admin set-admin-token` |
| Switch accounts on or off | **Settings** → **Account** | `multi_user` in `config.toml`, `KT_AUTH_MULTI_USER` |
| Add an account, choose what it may do | **Admin** → **Accounts** | `kt admin users add`, `trust`, `limit` |
| Set a new password for somebody who forgot theirs | **Admin** → **Accounts** → **New password** | `kt admin users reset-password` |
| Let people make their own account | **Admin** → **Invitations** | `kt admin invitations create` |
| Connect the app to another server | The server name in the sidebar → **Add a server** | |

**Admin** is there for administrators when accounts are on. ktui sets none of this.

What the page changes holds at once. A change in `config.toml` or of a `KT_AUTH_*` variable holds from
the next start of the server. A broken `config.toml` changes nothing about who may come in: **Settings** →
**Security check** names the line to correct.

## The four layers

| Layer | Gate | Use when |
|---|---|---|
| **L1** Host selection | Frontend-only: which backend the app talks to | Always (built into bundled apps) |
| **L2** Host token | "Is this client allowed to reach the host at all?" | LAN / internet-exposed host |
| **L3** Admin token | "Is this caller allowed to mutate host config?" | You want family members to use the host without giving them config rights |
| **L4** User accounts | "Whose sessions / UI prefs is this request scoped to?" | Multi-user shared host |

The layers compose.  A multi-user family server with locked-down config
turns L2 + L3 + L4 on; a single-user LAN host turns just L2 on; the
default desktop turns nothing on.

<a id="architectural-invariant"></a>

## Where the login applies

Auth lives entirely at the API server boundary (``api/auth/``).  The
engine, Studio, terrarium runtime, and session store have **zero**
knowledge of users, tokens, or hosts.  When L4 is enabled, per-user
isolation is enforced by routing each authenticated request to the node
of its account: a ``Terrarium`` engine, its workers and its session folder.
The engine itself stays single-tenant.  A node is never stopped because it is
idle, nor while it has creatures or workers: past ten nodes the server stops
only the least recently used one that has neither, and otherwise keeps
every node.

This means the CLI (``kt run``, ``kt list``, ``kt resume``) and the
embedded TUI work unchanged in every auth mode; only the FastAPI
server multiplexes.

## Configuration

Everything goes in ``<config_dir>/config.toml`` under ``[auth]``:

```toml
[auth]
host_token = ""                   # off if empty
admin_token = ""                  # off if empty
multi_user = "off"                # off | optional | required
registration = "admin_only"       # open | invite_only | admin_only
loopback_bypass = true            # 127.0.0.1 skips L2 only
session_expire_hours = 2160       # a login unused for 90 days ends
session_idle_minutes = 0          # 0 = no idle expiry
bcrypt_rounds = 12                # password hash cost factor
contact = ""                      # whom to ask, shown on the login page
refuse_public_without_login = true  # see "Requests from the internet"
```

Environment-variable overrides (highest precedence):

| Env var | Meaning |
|---|---|
| ``KT_AUTH_HOST_TOKEN`` | L2 token (inline) |
| ``KT_AUTH_HOST_TOKEN_FILE`` | L2 token from file (Docker / systemd secrets) |
| ``KT_AUTH_ADMIN_TOKEN`` | L3 token (inline) |
| ``KT_AUTH_ADMIN_TOKEN_FILE`` | L3 token from file |
| ``KT_AUTH_MULTI_USER`` | ``off`` / ``optional`` / ``required`` |
| ``KT_AUTH_REGISTRATION`` | ``open`` / ``invite_only`` / ``admin_only`` |
| ``KT_AUTH_LOOPBACK_BYPASS`` | ``0`` / ``1`` |
| ``KT_AUTH_REFUSE_PUBLIC_WITHOUT_LOGIN`` | ``0`` / ``1`` |
| ``KT_AUTH_SESSION_EXPIRE_HOURS`` | Hours a login may stay unused |
| ``KT_AUTH_SESSION_IDLE_MINUTES`` | Minutes without use after which a login ends; ``0`` = never |
| ``KT_AUTH_BCRYPT_ROUNDS`` | Cost factor of password hashes |
| ``KT_AUTH_DB`` | Path of the account database instead of ``<config_dir>/auth.db`` |

The ``*_FILE`` variants exist so secrets land via Docker
``secrets:`` mounts or systemd ``LoadCredential=`` directives, so they
never appear in ``/proc/<pid>/environ``.

## Requests from the internet

Without a login, KT answers everybody who can reach it. A tunnel program on the same machine
makes that everybody on the internet. Only a login protects a KT that others can reach. As a
safety net for one that has none, KT refuses (403) a request that carries the marks of
a tunnel or public proxy, such as a public host name, unless one of these is set:

- a host token
- user accounts with ``multi_user = "required"``

The home network, a VPN address and names such as ``my-pc`` or ``my-pc.local`` are not
affected. The desktop app is stricter: without a login it answers its own window, and at the
addresses you let in one by one; it refuses every other name, a Tailscale name too. The command
[`kt-link`](symbionts.md) of an agent is refused nowhere, because it brings an invitation or a key.
To reach KT from a phone, use [Use from outside](use-from-outside.md) instead of a
tunnel of your own.

If something else checks the visitors, for example Cloudflare Access, a login at your reverse
proxy, or an IP allow list, press **I protect it myself** in **Settings → Phone and remote** at
the computer, or run `kt serve tunnel allow-public`. Both write this setting:

```toml
[auth]
refuse_public_without_login = false
```

Websites open in a browser that know the address are then let in too. The desktop app does not
look at this setting. There the button lets in the one address that was refused, and
**Remove** beside it takes the address away; the command takes the address,
`kt serve tunnel allow-public my-pc.tail1234.ts.net`. It is kept as `app_names`:

```toml
[auth]
app_names = ["my-pc.tail1234.ts.net"]
```

Your proxy has to pass on the `Host`, or send it as `X-Forwarded-Host`, and to listen at another
port than the app does.

### Pages of other websites

The browser on your computer reaches KT too, whatever website it shows. So under the same
condition KT also refuses (403, `page_not_allowed`) requests and WebSockets of a page whose
address (the `Origin` header) is a public name or address and is not the address the request
went to, and of a page without an address (`Origin: null`). It answers requests without an
`Origin` (programs), and pages at `localhost`, a home or VPN address, or a name such as
``my-pc.local``.

The page of another KT is let in with a code, see
[Pages of another KohakuTerrarium](use-from-outside.md#pages-of-another-kohakuterrarium). It
then sends its key in the ``X-KT-Page-Key`` header; KT stores only a hash of it. The key works
for that website only.

A reverse proxy that passes requests on with another ``Host`` than the one in the browser makes
KT's own page look like another website. Let it keep the ``Host``, or, when it checks the
visitors, use **I protect it myself**.

### The host token behind a tunnel

``loopback_bypass`` does not apply to requests from the internet either: through a tunnel on
the same machine, the host token is always asked for.

## Discovering what a host has enabled

```
GET /api/auth/capabilities                   (no auth required)
```

The frontend hits this BEFORE any other API call to know what to
prompt for.  The response carries no secrets, only the enabled
flags + mode metadata:

```json
{
  "schema": 1,
  "auth": {
    "host_token":  { "enabled": true,  "loopback_bypass": true },
    "admin_token": { "enabled": true },
    "multi_user":  { "enabled": true,  "mode": "required",
                      "registration": "invite_only" }
  }
}
```

## Layer 2: host token

A single shared secret gates every ``/api/*`` and ``/ws/*`` request.

```bash
# Generate + store a new host_token.
kt admin set-host-token
# rotates an existing one (same effect; alias):
kt admin rotate-host-token
```

The token lands in ``<config_dir>/config.toml``.  Clients present it as:

- HTTP: ``Authorization: Bearer <token>``
- WebSocket: ``Sec-WebSocket-Protocol: kt-token.<token>`` (preferred,
  doesn't leak into proxy logs) **or** ``?token=<token>`` query
  string (curl-friendly fallback).

**Sockets of a page on another address.** A browser cannot send login headers
with a WebSocket, and cookies do not reach another address. The web UI therefore
asks for a ticket with an ordinary, logged-in request,
``POST /api/auth/socket-ticket`` with ``{"path": "/ws/..."}``, and opens the
socket with ``?kt_ticket=<ticket>``. A ticket works once, only for that path, for
30 seconds, and gives the socket the rights of the request: host token, user
account and admin token. It does not appear in the server's log.

**Entering the token in the browser.**  A page whose server wants its token asks
for it at once, tests it and keeps it in the browser's storage. Tokens of this
server and of other ones are changed under "Servers", which opens from the bottom
of the sidebar, or from the settings on a phone.

``GET /api/auth/host`` tells a caller that sends the host token the server's name
and version, who is logged in, and whether the admin token it sent is right. It
also sets a cookie for the pictures and downloads of the page, which a browser
loads without headers. The cookie is derived from the token, is not readable by
scripts, reads (``GET`` and ``HEAD``) but changes nothing, and stops working when
the token changes.

**Loopback bypass.**  Requests from ``127.0.0.1`` / ``::1`` skip L2
by default (``loopback_bypass = true``).  This keeps the desktop app
friction-free: your app doesn't need to know the token to talk to
its own bundled host.  "This computer is never asked" includes every page
open in a browser on it, those of other websites too; Settings → Security check says so.
The switch is ``loopback_bypass`` in ``<config_dir>/config.toml`` (or
``KT_AUTH_LOOPBACK_BYPASS=0``).  Set it to ``false`` to have this computer asked
as well, and always for a production deployment behind a reverse proxy:

```toml
[auth]
host_token = "..."
loopback_bypass = false
```

**CORS preflight.**  ``OPTIONS`` requests pass through L2 unconditionally
so cross-origin browsers can complete preflight before sending the
real (authenticated) request.

## Layer 3: admin token

A second shared secret gates **config-mutating routes only**:
adding LLM keys, registering MCP servers, installing packages,
editing models / profiles.  Read access and chat use are not gated.

```bash
kt admin set-admin-token
```

Clients present it as ``X-Admin-Token: <token>`` on the relevant
routes.  A 401 from L3 carries ``X-Auth-Required: admin`` so the
frontend can distinguish "need admin pswd" from "need login."

This is the **family server** pattern: anyone with the host token can
chat / read configs; only the operator with the admin token can
change LLM profiles or install packages.  With user accounts (layer 4) an
account with the admin role needs no admin token.

## Layer 4: user accounts

Per-user accounts with isolated sessions, UI prefs, and API tokens.

```toml
[auth]
multi_user = "required"           # require login on every /api/*
registration = "invite_only"
```

With ``required``, every ``/api/*`` request and every ``/ws/*`` connection needs a
login, in every mode of the server. Without one the answer is 401 with
``X-Auth-Required: user``. The exceptions are ``/api/auth/capabilities``,
``login``, ``logout`` and ``register``, and a package's signed UI files. A request
with the admin token needs no login for most host-wide routes, but still needs one to
list, chat with or control sessions. Workers
join with the lab token, not with an account. With ``optional``, anonymous callers
may use the host too.

**Host-wide changes are for operators.** With accounts on (``required`` or
``optional``), a user without the admin role is refused:

- Settings behind the admin token (LLM keys and profiles, MCP servers, packages):
  the admin role or the admin token.
- Disconnecting, blocking or deploying to workers, rotating the pairing token,
  changing or running app updates, and switching skills on or off: the admin role
  or the admin token.

Three registration modes:

| Mode | Self-registration | New users come from |
|---|---|---|
| ``open`` | yes | ``POST /api/auth/register`` (anyone) |
| ``invite_only`` | yes, with token | An administrator creates a one-time link in the admin page, or a token via ``kt admin invitations create`` |
| ``admin_only`` | no | Admin runs ``kt admin users add <username>`` |

The settings that all users share (keys, models, packages, MCP servers,
updates) are shown only to those who may change them.

**Authentication shapes:**

- **Web (same-origin)**: ``POST /api/auth/login`` sets an
  ``HttpOnly`` + ``SameSite=Lax`` cookie.  The browser sends it on
  every subsequent request.
- **Bundled apps / CLI / cross-origin web**: ``POST /api/auth/tokens``
  generates a long-lived API token (shown ONCE at creation).  Clients
  present it as ``Authorization: Bearer <token>``.

**Wrong passwords.**  Five wrong passwords in a row for a name are free. After that
each further try for that name waits 5 seconds longer than the one before, at most a
minute, and the page counts the seconds down. Nothing is locked: after the wait the right
password goes in at once and the count starts anew. A try during the wait is answered with
429 and ``Retry-After``. KT keeps the count in memory only. People who are logged in
are not affected.

**Per-user data layout:**

```
<config_dir>/
├── auth.db
├── api_keys.yaml          # SHARED; admin-managed
├── llm_profiles.yaml      # SHARED; admin-managed
├── mcp_servers.yaml       # SHARED; admin-managed
└── users/
    └── <user_id>/
        ├── ui_prefs.json
        ├── ui_prefs_devices.json
        ├── projects.json
        ├── gems/
        ├── work/          # the user's own folder
        ├── project/       # the user's own Studio project
        ├── given.json     # what others gave this user
        └── sessions/
            └── <session-name>.kohakutr
```

LLM keys, profiles, and MCP servers are **shared** (admin manages
them once).  Other accounts see which MCP servers there are, without their
arguments, environment and headers.  Sessions and UI prefs are **per-user**.

**Work folder.** Every account has a folder of its own, ``users/<user_id>/work``,
made on first use. New sessions on this server start there unless another folder
is chosen, and it comes first in the folder picker. In the session's Files list
people can create, upload, download, rename and delete files. Without accounts
new sessions start in the server's working directory.

**Studio project.** Each account has a Studio project of its own, ``users/<user_id>/project``,
and the other accounts do not see what is in it. The
first administrator has the local project of the server instead. The others open that one too,
under **The server's project** in Studio; its creatures can be used by everybody, and trusted
accounts can change them. A creature or module of an installed package is used by
everybody, which its editor says, with a button that copies it: **Make a copy of my own**
copies it into one's own project. For the first administrator the button is **Make a copy to
change**, because everybody sees that copy. A creature that changes a file of a package with its tools is told
that the file belongs to the package.

**Give a copy.** **Give a copy to…** in the menu of a session under **History**, or on a Pearl, gives
it to another person of this server. The copy is theirs, works in their own folder, and nothing stays
open between the two. Everybody with an account sees the names of the others there. What comes along
and what stays: [Give somebody a copy](give-a-copy.md). The same with the API:
``POST /api/sessions/<name>/give`` with ``{"to": "name"}``; ``left``, ``pictures`` and ``away`` in
the answer say what did not come along.

**Session names.** A session name in a request means the user's own session.
Operators can also open sessions of the shared session folder by name, after
their own. The list of saved sessions shows operators all of these. A user of a lab
host sees and opens the shared sessions they started, and no session another account
started. An older session that names no account opens by its full name. A merged
session belongs to everyone who started a part of it.
New sessions of a user are saved in the user's own folder in every mode.

**Workers of an account.** On a host that takes workers
(Settings → **Machines**, or ``kt serve start --mode lab-host``), a worker belongs to one account, and only
that account sees it, its creatures and its sessions. The token the worker shows
decides: the main one (``--lab-token``) belongs to the first active
administrator. An administrator copies the command for the machine of another account
under **Name and start…** in Settings → **Machines**, or makes its token with
``POST /api/lab/pairing-tokens/rotate?account=<user_id>``; it is kept in
``users/<user_id>/worker-token``. A new token does not disconnect workers that
are connected. ``?account=<user_id>`` also works on ``GET /api/lab/status`` and
``/api/lab/clients/…``, so that an administrator can see, disconnect and block
the workers of every account.

**Paths in requests.** With accounts on, a user without the admin role or the
admin token cannot name a path in ``<config_dir>``, the session folder or the
account database: reading, writing, listing, watching, moving and starting a
creature there are refused (403 ``host_path_refused``). Allowed are the user's
own ``users/<user_id>/``, the local project, the default work folder, and reading
installed packages. The rest of the host's file system stays open to trusted
accounts.

**Trusted and limited accounts.** The administrator decides what an account may do
when creating it, or in the invitation, and can change it later in the account list:

| | Trusted (default) | Limited |
|---|---|---|
| Folders | all of them | its own work folder, its own Studio project and the folders you name |
| Commands, terminal, code of its own | yes | no |
| The log of the own creatures, environment variables | yes | no |
| The log of the server, which tells what everybody does | administrators only | no |
| [Computer use](computer-use.md#accounts), the [shared browser](browser.md#multi-user-hosts) and its logins | administrators only | no |

A trusted account can in effect read everything on the host, because its creatures
run commands as the server's system account. Accounts that existed before this
choice are trusted. Accounts from open registration are trusted too. An
administrator can do everything. All trusted accounts share one list of [servers and containers to
work at](work-elsewhere.md#with-user-accounts), and the SSH login of that system account. **Admin → Security** lists who reaches what.

Name folders one per line, or with ``--folder``. ``laptop: /home/me/code`` is a
folder on the connected machine ``laptop``.

```bash
kt admin users add guest --limited --folder /srv/team
kt admin users limit guest --folder /srv/team --folder "laptop: /home/me/code"
kt admin users trust guest
kt admin invitations create --limited
```

What a limited account's creatures are without:

- the ``bash`` and ``python`` tools, MCP servers that are started as a program, and
  models that run as a program of their own;
- tools, plugins, triggers and commands from the creature's own folder;
- the same parts of an installed package, unless their class says
  ``runs_code = False``;
- environment variables, ``api_key_env`` and ``base_url`` in configs of their own
  folder. They use the models set up on the server.

Everything else of the creature works, and file tools stay in the open folders.
Other requests for a folder that is not open get 403 ``folder_not_open``; the
terminal, logs and environment variables get 403 ``limited_account``.

A change of the folders holds at once. When an account becomes limited, its
running creatures stop and its sessions stay saved. When it becomes trusted, all
folders open at once and commands work in sessions opened after that. Any
change of an account also ends its open connections, terminals included, and the page
connects again with the new rights. Changes made with ``kt admin`` reach a running
server within a few seconds.

While an account is not active, nobody can sign in to it and its creatures do not
run. Everything saved stays, and the sessions that ran come back when it is active
again.

## Switching accounts on in the page

**Settings** → **Account** → **Several people use this KT** asks for a name and a password and makes the
first administrator. From then on everybody who opens KT logs in (`multi_user = "required"`). What runs
stops for a moment and goes on by itself, connected machines join again, and no restart is needed. The
administrator then makes the other accounts under **Admin** → **Accounts**, or invites people, and chooses there
what each account may do. For the machine of another account, Settings → **Machines** gives an administrator
the command with the pass code of that account.

**Turn accounts off** in the same place takes the login away again: whoever opens KT sees and changes
everything. What was there before the accounts is there again. Sessions made with an account stay saved in
`users/<user_id>/sessions` and show again once accounts are on.

When there were accounts before, what is there now goes to the oldest administrator. Log in with an
administrator's name and password, or take a new name for one more administrator.

Whoever may change the server sees this: everybody while there are neither accounts nor an admin token,
else administrators and holders of the admin token. When KT was started with `KT_AUTH_MULTI_USER`, that
decides, and the page only says so.

## Bootstrap recipe

For a fresh family server from the command line:

```bash
# 1. Generate auth secrets.
kt admin set-host-token
kt admin set-admin-token

# 2. Edit <config_dir>/config.toml to set multi_user + registration:
#    [auth]
#    multi_user = "required"
#    registration = "invite_only"

# 3. Create the first administrator (it asks for a password; the page can do it too).
kt admin users add operator --role admin

# 4. Generate invitations for family members.
kt admin invitations create --role user --expires-in-hours 168

# 5. Start the server.
kt serve start --host 0.0.0.0
```

Send each family member a link, ``<address of KT>/#invite=<token>``: it opens
the page where they choose a name and a password. An invitation created in the
admin page is shown as that link.

The page lets somebody at the computer of the server, or with the host or admin token, create the
first administrator. Behind a proxy of your own that does not say it is one (no `X-Forwarded-For`
or similar header), every visitor looks like somebody at that computer: create the first
administrator before you open the proxy to others, or set a host token and `loopback_bypass = false`.

`kt admin` also lists, disables and deletes accounts, makes administrators and revokes
invitations: see [`kt admin`](../reference/cli.md#kt-admin). It works in `~/.kohakuterrarium`.
For a server started with a folder of its own
(`--home-dir` or `KT_CONFIG_DIR`), name the same folder:

```bash
kt admin users add operator --role admin --home-dir /srv/kt
```

A server without an administrator prints the complete command in its console.

## When somebody forgets the password or leaves

An administrator gives a **New password** under **Admin** → **Accounts**. The browsers of that person
have to log in again; their creatures go on, and API tokens stay. They change it under **Settings** →
**Account**.

Changing one's own password there ends the logins of all other browsers at once. **Where you are
logged in** on the same page lists every browser, phone and program with the time it was last
used, and ends them one by one. API tokens and programs keep getting in with a new password;
KT says how many there are, and they are ended there too.

**Admin** → **Security** → **Whom to ask** takes one line in your own words, such as a name and a
phone number. It stands on the login page and wherever KT says that an administrator is needed.
Everybody who can open the page can read it. In the configuration it is ``contact``.

Logging out removes from the browser what was typed there and not sent, also changes to files and
Pearls that were not saved, so that nobody who uses the browser next finds it. Other open tabs of the
same KT load again and show the login. A login that ran out removes nothing.

While the disk is full, people can still log in. Such a login is kept in memory until KT stops and is
saved as soon as there is room; **Settings** → **Security check** tells the administrators how many
there are.

An account that is switched off stops at once, creatures and Gems with it, and comes back whole. A
deleted one does not come back, but its sessions and files stay in ``users/<user_id>/``, closed to
everybody but administrators. **Settings** → **Files** shows administrators what every person uses on
the disk, with the folders of deleted accounts; delete such a folder yourself when nobody needs it.

## Migrating an existing single-user host to multi-user

When accounts are required, the first administrator has what was there before: sessions, Gems,
symbionts, workers, projects, pinned and archived sessions, the settings of the page, and the creatures in
Studio with their conversations. The files of sessions stay where they are. When you switch accounts off
again, everybody has all of it again, as the administrator left it.

To give the sessions, projects, preferences of the page and conversations in Studio to another account, move them:

```bash
kt admin migrate --from-shared-state --to-user NAME --dry-run   # says what it would move
kt admin migrate --from-shared-state --to-user NAME
```

Stop KT first: a session that is open is not moved, and the command says which. Sessions that were
running, Gems and symbionts come back in the new place when KT starts again.

## Cryptography

| Use | Primitive |
|---|---|
| Password hashing | bcrypt (cost factor configurable; default 12) |
| API token hashing | SHA3-512 (one-way, fast lookup) |
| Session ID generation | ``secrets.token_urlsafe(32)`` (256 bits) |
| Token / admin compare | ``secrets.compare_digest`` (constant-time) |

API tokens and invitations are generated CSPRNG and stored hashed,
so a DB leak cannot be replayed.

## Threat model

**Settings → Security check** lists what a host leaves open at the moment, such as a server
others reach without a login or open registration, with a button for each.
`kt doctor` prints the same list, for a server that requires accounts only what the machine itself
leaves open.

| Threat | Defended by |
|---|---|
| LAN neighbour scanning a port and calling the API | L2 |
| Roommate using the shared host to swap your LLM profile | L3 or L4 |
| Two family members' chat histories cross-contaminating | L4 |
| Token in URL leaking via referer / proxy logs | WS sub-protocol auth |

What auth does **not** defend against:

- A user with shell access to ``<config_dir>/``: they can read
  ``auth.db`` (bcrypt hashes; offline crack is the standard cost)
  AND every user's session files.  Auth is an API boundary, not an
  OS boundary.
- A trusted user whose creature has a shell or file tools without a sandbox, or who
  opens a creature's terminal: these run as the server's system account and read
  the same files, other users' folders included.
- Side-channel attacks (timing, traffic analysis): out of scope.

## TLS

The framework does NOT terminate TLS itself.  Operators put
a reverse proxy (Caddy / nginx / Traefik) in front for HTTPS.  See
[Reverse-proxy deployment](deployment-reverse-proxy.md).

## See also

- [Docker deployment](deployment-docker.md): ``[auth]`` config via
  ``secrets:`` mounts
- [systemd deployment](deployment-systemd.md): ``[auth]`` config
  via ``LoadCredential=`` directives
- [Reverse-proxy deployment](deployment-reverse-proxy.md): TLS
  termination + CORS allowlist for hosted static frontends
