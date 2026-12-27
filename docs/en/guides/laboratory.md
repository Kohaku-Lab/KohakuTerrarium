---
title: Laboratory (multi-node)
summary: Run KohakuTerrarium across two or more machines. Covers `kt host` + `kt lab-client`, per-worker credentials, programmatic usage, multi-node terrariums, and resume.
tags:
  - guides
  - laboratory
  - multi-node
  - serving
---

# Laboratory (multi-node)

The Laboratory layer lets one **host** process coordinate creatures
running on remote **worker** machines. This guide is the practical
how-to. For the design rationale see
[Concepts → Laboratory](../concepts/laboratory.md).

To open this KT in the browser of another computer, with the creatures staying here, see
[Use from outside](use-from-outside.md).

> Only commands and files elsewhere, and nothing to install there? See
> [Working on a server or in a container](work-elsewhere.md).

## Where to set it

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Let other machines join | Settings → **Machines** → **Let other machines join** | `/machines` | `kt serve start --mode lab-host` on the first machine |
| Join a machine | Settings → **Machines** → **Copy command** | `/machines` → **add a machine** gives the line for it | `kt lab-client` on the second machine |
| Start a creature on it | **New session** → **Run on** | | |
| Add one there to a session | **Add to session** → **Creature** | Graph page → `a` | |
| Give it its own keys | Settings → **Providers** → **Manage on** | | `kt login` on that machine, with its `KT_CONFIG_DIR` |
| [Disconnect it](#disconnect-a-machine) | Settings → **Machines** → the machine's menu | `/machines` → **change one** | Ctrl+C on that machine |
| Connect it again | Settings → **Machines** → its row → **Connect again** | `/machines` → **change one** | Enter in the terminal of the worker, or `kt service join` there |
| Block it | Settings → **Machines** → the machine's menu | | |
| Let a blocked machine join again | Settings → **Machines** → its row → **Unblock** | | |

**Run on** and **Manage on** appear while another machine is connected.

## When to use it

Let other machines join when:

- You want to run creatures on a different machine than the one
  serving the UI (a GPU box, a sandbox VM, a cloud node).
- You want a machine to use a login of its **own** (another Codex or
  ChatGPT subscription, say). A worker without one borrows
  [the logins of the host](#per-worker-provider-credentials).
- You want a creature's filesystem actions (workspace files,
  subprocess shells, MCP servers) to land on a different host than
  the dashboard.

For everything else (single-user, single-machine), stay on
`kt serve` / `kt web` / `kt app`; they're simpler.

> **Tried with two real computers:** a Windows PC as host and a MacBook in one home network,
> connected through SSH, with scripted answers of the model. Not tried yet: a laptop that is closed
> and opened again, another Wi-Fi, the question of the Windows firewall, a real Linux computer as
> the other one, a real model, and many hours.

## Let machines join, from the page

Settings → **Machines** → **Let other machines join** opens an address where other
computers join this KT. It is off until you switch it on, works at once without a
restart, and touches no running session.

| Choice | Where KT listens |
|---|---|
| **In my home network** (recommended) | At the address of this computer in its network, which KT finds by itself. The connection is [not encrypted](#encryption-between-the-machines). |
| **Only on this computer** | At `127.0.0.1`: for another KT on this computer, or behind your own proxy or tunnel. |

**More** holds the port (8100), an address of your own and a new pass code. The own
address may be:

- an IP address of this computer, when it has several: KT listens there,
- a name of this computer: KT listens where it would without it, and the command names it,
- the `ws://` or `wss://` address of your proxy or tunnel: only the command names it.

**Add a machine** → **Copy command** gives one line for the terminal of the other
computer, with address and pass code in it. KT must be installed there; **Name and start…** shows the
line that installs it. The machine is named after that computer; the same window sets
another name, takes another account, or makes a command that also
[starts it when you log in](#start-a-worker-when-you-log-in).

- **Switching it off** disconnects the machines. Their creatures go on there, and the
  page says beforehand how many there are. The machines show as away until you switch
  it on again and they come back by themselves.
- **After a restart** of KT it is open again if it was on.
- **When the address of this computer changes** KT opens at the new one and the page
  shows it. A machine that joined at the old address needs the command once more: the
  page says so beside it, and so does the terminal there. The name of this computer as own address, or a fixed address in the router, avoids that.
- **When it cannot open**, because another program has the port or there is no network,
  the page says so in one sentence, and KT tries again by itself.
- **Nothing happens on the other computer?** The firewall of this one may block the port.
  Windows asks on the first use; allow it for private networks.
- **WSL and Docker on this computer** have a `127.0.0.1` of their own, so the command for
  that address does not work there. With Docker Desktop, keep **Only on this computer**
  and put `host.docker.internal` in as own address. For WSL, choose
  **In my home network**, and let the firewall of Windows pass the port; only in WSL's
  `mirrored` network mode is `127.0.0.1` the one of Windows.
- **A second KT on this computer** joins at the address the page shows, not at
  `127.0.0.1`, while **In my home network** is chosen. `kt client` names the right
  address when it finds nothing at `127.0.0.1`.

With user accounts only an administrator sees the switch and may change it. Settings →
**Security check** lists an address that is open in your network, with a button that closes it.

A KT started with `--mode lab-host` is open as its flags say until it starts without
them, and the page shows no switch.

## Boot the host from the command line

```bash
# Foreground (recommended while you're setting up)
kt serve start --mode lab-host \
               --foreground \
               --lab-bind 0.0.0.0:8100 \
               --lab-token "$(openssl rand -hex 24)" \
               --home-dir ~/.kohakuterrarium-host

# Daemon (production, exits the terminal)
kt serve start --mode lab-host \
               --lab-bind 0.0.0.0:8100 \
               --lab-token <shared-secret> \
               --home-dir /var/lib/kohakuterrarium/host
```

Flags:

- `--mode lab-host`: accept worker connections in addition to the
  normal web stack. Creatures run on the host as they do without this
  mode, unless you choose a worker for them.
- `--lab-bind host:port`: the WebSocket endpoint workers connect
  to. Use a bind address reachable from your workers; for
  production put it behind nginx / Cloudflare with TLS termination.
  Default: `127.0.0.1:8100`, which only this computer reaches.
- `--lab-token`: shared secret. Every worker presents this in its
  Hello handshake; mismatched tokens are rejected. Without it the
  host makes one, keeps it in `<KT_CONFIG_DIR>/host-token` and shows
  the command that joins a worker with it. With user accounts each account
  has workers of its own, see
  [Workers of an account](authentication.md#layer-4-user-accounts).
- `--home-dir`: re-homes `KT_CONFIG_DIR`. API keys, OAuth tokens,
  LLM profiles, MCP servers, sessions all live under here. Defaults
  to `~/.kohakuterrarium` when omitted.

The web UI still serves on `--host:--port` (default `127.0.0.1:8001`)
exactly as in standalone mode; `--lab-bind` is a *second* listener for
worker connections.

`kt host` is the short form for a server that workers reach at once: it stays in the
foreground, with the workers' port at `0.0.0.0:8100`. The web page is at `127.0.0.1:8001`,
for this computer only; `--host 0.0.0.0` opens it to others. The flags of `kt serve start`,
and address, port, token and config folder of `kt host`, can also stand in environment
variables or in `host.yaml`: see
[Settings of a server without flags](../reference/cli.md#settings-of-a-server-without-flags).

## Connect a worker

On another machine (or another shell on the same machine):

```bash
kt lab-client \
  --host  wss://your-host.example/lab        \
  --token <same-shared-secret>               \
  --name  worker-gpu-1                       \
  --home-dir ~/.kohakuterrarium-workers/gpu1
```

A phone with the KT app joins from its settings, see
[The Android app](use-from-outside.md#the-android-app).

Flags:

- `--host`: `ws://<host>:<lab port>` to reach the host directly; that
  port itself has no TLS. Behind Cloudflare or an nginx proxy that
  adds TLS, use the public `wss://` endpoint; the Lab protocol
  traverses WebSocket-aware proxies unchanged.
- `--token`: must match the host's `--lab-token`.
- `--name`: the node id the host knows this worker by. Must be
  unique among connected workers. Without it, the name of that computer.
- `--home-dir`: **per-worker** config home. Give each worker its
  own directory so their `api_keys.yaml`, Codex OAuth tokens, and
  session files don't collide. This is the only sound way to use
  Codex from a worker.
- `--session-dir`: optional override; defaults to
  `<home-dir>/sessions`.
- `--heartbeat-interval`: seconds between two signs of life, by default 5.
- `--log-level`: what the worker writes to its log, by default `INFO`.

`kt client` is the same command. Address, token, name and the rest can also come from
environment variables or `client.yaml`: see
[Settings of a server without flags](../reference/cli.md#settings-of-a-server-without-flags).

When the worker connects, it appears under Settings → **Machines** and in
every **Run on** list.

A worker refused on its first attempt stops with the reason. One that
has been connected keeps trying after every loss, also while the host
refuses it, at most ten seconds apart: after a changed token it logs the refusal, and joins again
as soon as its token is accepted. To give it another token, restart it.

The host and its workers may run different KohakuTerrarium versions. Only the
laboratory version counts, a number of its own: a worker's may be the same as
the host's or lower. A worker with a higher one is refused and says "the host
is older than this machine: update KohakuTerrarium on the host". So when you
update, update the host first. On the host, Settings > **Machines** names a
machine that could not join for this reason. `GET /api/lab/status` gives `lab_version` and
`kt_version` of the host and of each connected worker.

The machines may have different clocks. The host measures how far the clock of each worker is from its
own; the lists of sessions, and the time at which a silent service is asked again, go by the time of the
host. When it is a minute or more off, Settings >
**Machines** says so at that machine, and `clock_ahead` in `GET /api/lab/status` gives the seconds. The
records inside a session keep the time of the machine that wrote them.

A worker that still runs KohakuTerrarium 2 connects and its sessions can be
read, but its creatures do not answer until KohakuTerrarium is updated there.

## Start a worker when you log in

On Windows, macOS and Linux a worker can come back by itself whenever you log in to its
computer. It is off until you switch it on, in one of three ways:

- Settings → **Machines**: a switch for each connected machine.
- Settings → **Machines** → **Add a machine** → **Name and start…**: tick **Join again
  whenever you log in to that computer**, and the command you copy does it.
- On the worker's computer:

```bash
kt service install --client --name gpu1 --host-url ws://192.168.1.10:8100 --host-token <token>
kt service status --client
kt service uninstall --client --name gpu1
```

`install` starts the worker at once, in the background. `uninstall` ends it and
keeps its folder. The switch in Settings changes only what happens at the next
login; the worker runs on.

- It needs a login: after a restart the worker is away until you log in, and it ends
  when you log out. It needs no administrator rights.
- On Linux it can do without a login: `sudo loginctl enable-linger <user>` lets it run
  on after a logout, over ssh too, and starts it with the computer. `install` prints
  the command.
- Address, token and name are kept in `client.yaml` of the worker's folder. The token
  is neither in the entry of the system nor in the command line of the running worker. On macOS and Linux only you
  can read the file; on Windows it has the access rights of its folder.
- The folder is `~/.kohakuterrarium`, and `~/.kohakuterrarium-workers/<name>` for
  another worker on the same computer. With `--home-dir` it is the folder with the
  worker's name below that one.
- It writes to `at-login/worker.log` in its folder. When it fails or the host
  refuses it, it is started again after 5 seconds, then after twice as long each
  time, up to 10 minutes.
- After an update of KohakuTerrarium it starts the new version. When the Python it
  was installed with is gone, `status` and Settings say so; install it again.
- When you rotate the pairing token, connected workers that start at login get the
  new one. For others, run `install` again with it. A token you gave the host
  yourself applies again when the host restarts, so it is not passed on.

Windows keeps the entry in the `Run` key of your user, where the list of startup
apps shows it as **KohakuTerrarium worker** (as **pythonw** where KT was
installed with pip into a Python outside of a virtual environment) and can
switch it off; macOS keeps it in
`~/Library/LaunchAgents`. Switching it off under Login Items of macOS works too, but
`status` and Settings still show it as on. Linux keeps it as a systemd unit of your
user in `~/.config/systemd/user`; `systemctl --user disable` switches it off. That needs
a login of your own, at the screen or over ssh, not through `su`, and does not exist in
a container.

On Linux the same command with `sudo` installs a
[unit of the whole computer](deployment-systemd.md) instead. That one starts with the
computer and has a folder of its own below `/var/lib`.

## Disconnect a machine

**Disconnect** parts from a machine until somebody wants it back. It stays off when either
side starts again.

- **On that computer** its creatures go on with their work. The terminal of the worker says
  that it was disconnected, and by which host.
- **Here** the machine shows as disconnected and its creatures as away. What you send them
  waits, and so do their questions.
- **To have it back** press **Connect again** here: the worker asks every few seconds
  whether it may come. Or join again on that computer, with Enter in the terminal of the
  worker or, when it runs in the background, with `kt service join`. On a phone, switch
  **This phone works for the computer** off and on. The pass code stays
  the same.
- **Take off this list**, in the menu of a machine that is away, hides it until it connects.
  Its sessions stay. One that was disconnected can then only be connected on that computer.
- **Block** is the harder one: the machine cannot join, whatever is done there, until you
  unblock it.
- A worker that still runs KohakuTerrarium 2 does not know this: it connects again by itself
  after a moment. The menu says so.

## Encryption between the machines

The port of the host has no encryption of its own. Over `ws://` between two
computers, others on the network between can read what is sent: the token, the
conversations and the model logins the host lends. Such a connection works; the
host and the worker write a warning to their logs, Settings lists the machine
among the things that are open, and its row in `GET /api/lab/status` says
`private: false`.

It makes no difference on one computer, inside a VPN or through an SSH tunnel.
Otherwise put TLS in front of the host, as in
[Reverse-proxy deployment](deployment-reverse-proxy.md), and give the workers
the `wss://` address. A VPN looks like any other network to KohakuTerrarium, so
the warning stays there.

## Per-worker provider credentials

`Settings → Providers` has a **Manage on:** dropdown that picks the
node whose credential store you're editing.

- **This computer**: keys + Codex tokens land on the host (the lab-host
  process's `--home-dir`).
- **A worker name**: keys + Codex login route to that worker via
  Lab APP; the worker writes to its OWN `--home-dir`. For
  [Codex](#codex-on-a-worker) the page shows an address and a code of the worker.

The local-first lookup means a creature on `worker-gpu-1` looks up
its OpenAI key in:

1. `worker-gpu-1`'s `<--home-dir>/api_keys.yaml`
2. `OPENAI_API_KEY` env on the worker
3. The host's identity store (via the Lab APP `studio.identity`
   namespace), only if (1) and (2) miss.

The host lends a login while it starts a creature, applies a recipe,
resumes a session or switches a model on that worker: the logins of the models
named there, those of sub-agents and of compaction included. If the host cannot
read the config of a creature, because it lies on the worker, it lends the logins
the worker asks for, at most eight. The logins of the default model
and of the model for compaction serve every creature: a worker that has started one
gets them, also when the model is chosen later. A creature without a model of its own
uses the default model of the worker, and that of the host if the worker has none.

A worker gets a login it was lent again at any time, so a sub-agent with a model
of its own can start hours later. A key you remove or change on the host is
replaced on the worker after its next use, 30 seconds or more after it was lent.

A Codex login is lent as an access token without the refresh token;
the worker asks the host for a new one when it runs out. After the
worker restarts, start a creature or choose its model again to lend it
again. To keep a worker independent of the host, log Codex in on the
worker.

A worker can ask the host only for what running a creature takes, and
other workers only for channel messages. A creature of a worker can have the
host start a child on another worker, but not on the host itself.

## Spawn a creature on a worker

### From the page

In **New session**, **Run on** shows
the host and the connected workers. The host is selected at first. If the
selected worker disconnects, choose a site again before
starting. Pick a worker, choose the creature and its working folder, click **Start**. **Browse…** shows the
folders of that worker, from its home folder on.
Creature choices reload from the selected worker's installed
packages and local configuration roots (`KT_CREATURES_DIRS`, `./creatures`, and
`./agents` on that worker). What this KT has and the worker lacks follows, and says what a
start brings there: a package of this KT is installed in the version it has here, a
creature from a folder is sent. Switching workers clears the previous choice.
If that fails, the window says why and shows no choices.

The same list is available through `GET /api/configs/creatures?on_node=<worker>`.
Without `on_node` it is the list of the host. In the list for a worker `from_here` marks
what comes from this KT, and `installs` names the package a start installs. The page posts:

```http
POST /api/sessions/active/creature
{
  "config_path": "/abs/path/to/creature.yaml",
  "on_node": "worker-gpu-1"
}
```

Without `on_node`, or with `_host`, the creature runs on the host.

`config_path` can also be a package reference such as
`@kt-biome/creatures/general`. The selected worker resolves it using its own
installed packages; the host does not need the same package or directory layout. A
package that only this KT has is installed on the worker first, also for a team, if the
account may install packages. `POST /api/registry/bring` with `name` and `on_node` does
only that. In the Library the machine list chooses where packages are shown,
installed, updated and removed. On the worker itself it is `kt install @kt-biome`, with
the same `KT_CONFIG_DIR` as the worker's `--home-dir` when a custom home is configured.
Other filesystem paths must be absolute paths on the worker. When the model of a creature
needs a package that its machine lacks, the chat names it and has a button that installs
it there.

**Add creature** in a running session has **Run on** too. A creature on another machine
than the session starts there in the folder you choose and joins the session by a channel,
one of the session or a new one, `team`.

A session on another machine is worked on like one of this computer, in the page, on the phone and in ktui:
rename, pin, search or export it, move it to another project of that machine, or go on from its middle in a
new session, which starts there too. A team over several machines has one name on all of them and stands under the project of its part on this computer. A project in which
another part works says so and opens the team. A team cannot be moved to another project or continued from its middle.

### From the HTTP API

Every session/topology endpoint accepts `on_node` for new spawns
and routes per-creature ops by the home registry once spawned.

```bash
# Spawn a recipe-defined creature on worker-gpu-1
curl -X POST http://localhost:8001/api/sessions/active/creature \
     -H 'Content-Type: application/json' \
     -d '{"config_path": "/home/user/creatures/researcher",
          "on_node": "worker-gpu-1"}'
```

### Programmatically

There are TWO different programmatic surfaces; pick the one that
matches what you're building:

#### A) You're INSIDE the running `kt serve start --mode lab-host`

For example: a custom HTTP route, a plugin, or a background task
spawned from the same process. Use FastAPI's dependency injection
to receive the active service:

```python
from fastapi import Depends, APIRouter

from kohakuterrarium.api.deps import get_service
from kohakuterrarium.terrarium.service.service import TerrariumService

router = APIRouter()

@router.post("/my/spawn")
async def my_spawn(service: TerrariumService = Depends(get_service)):
    info = await service.add_creature(
        "/home/user/creatures/researcher",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    return {"creature_id": info.creature_id}
```

The injected `service` is the `MultiNodeTerrariumService` of the account
that sends the request, or the only one on a server without accounts. It is
the same class in every mode; `connected_nodes()` is empty while no worker is
connected. **You cannot just call `get_service()` at module load**; it's a
dependency provider and needs a request.

#### B) You're EMBEDDING a lab-host inside your own Python program

If you're writing a daemon / Python entry point and want to drive a
multi-node cluster directly (no FastAPI), build the node of the host
and the address its workers connect to, the same way the server does:

<!-- kt-docs: not run: needs a connected worker -->
```python
import asyncio

from kohakuterrarium.api.node import make_node
from kohakuterrarium.laboratory._internal.door import Door
from kohakuterrarium.laboratory._internal.transport.ws import WebSocketTransport
from kohakuterrarium.utils.config_dir import config_dir

TOKEN = "shared-secret"


async def main():
    # 1. The node of this computer: its engine, the service your app uses,
    #    what its workers ask it for, and the copies of their sessions.
    node = make_node(config_dir() / "sessions")
    service = node.service

    # 2. Where workers connect. Of a token the function gives the host it
    #    belongs to; a server with accounts has one node for each.
    async def host_of(token: str):
        return await node.open() if token == TOKEN else None

    door = Door(WebSocketTransport(), host_of)
    await door.open("0.0.0.0", 8100)

    # 3. Wait for at least one worker to connect.
    while not list(service.connected_nodes()):
        await asyncio.sleep(0.5)
    print("connected nodes:", list(service.connected_nodes()))

    # 4. Spawn on a worker. Without ``on_node`` the creature runs here.
    info = await service.add_creature(
        "/abs/path/to/creature/on/worker/disk",
        on_node="worker-gpu-1",
        is_privileged=True,
    )
    print(info.creature_id, info.graph_id, service.home_of(info.creature_id))

    # 5. Drive chat over the Protocol.
    async for token in service.chat(info.creature_id, "hello"):
        print(token, end="", flush=True)

    await door.close()
    await node.stop()


asyncio.run(main())
```

Two ways to make the path resolvable on the worker:

1. **Shared filesystem**: host and worker mount the same network
   share; no deployment needed.
2. **`studio.deploy`**: push the creature folder via Lab. The host
   walks the local folder, hashes every file, streams the bytes
   to the worker's `config://recipe/` scope, and returns the
   worker-side absolute path:

<!-- kt-docs: not run: needs a connected worker -->
```python
from pathlib import Path
from kohakuterrarium.studio.deploy import deploy_creature_to_node

target_path = await deploy_creature_to_node(
    node.laboratory,     # the node from step 1
    "worker-gpu-1",
    Path("/home/user/creatures/researcher"),
)
info = await service.add_creature(target_path, on_node="worker-gpu-1")
```

What the creature builds on goes along: the folders that `base_config` leads to, and
the files its configs name, wherever they are on this computer. Installed packages
(`@package/...`) do not: the worker needs them itself. A file over 512 KB cannot be
sent; the error names it.

Send the folder again after a change: the files then go into a folder of their
own, so creatures that run keep theirs. Always use the path you get back.

For inline `AgentConfig` (no folder on disk anywhere), pass the
config object directly; it crosses the wire as a packed dict:

<!-- kt-docs: not run: needs a connected worker -->
```python
from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig

cfg = AgentConfig(
    name="ephemeral",
    system_prompt="You are a tiny SWE agent.",
    input=InputConfig(type="cli"),
    output=OutputConfig(type="stdout"),
    llm_profile="openai/gpt-6-luna",
)
info = await service.add_creature(cfg, on_node="worker-gpu-1")
```

## Multi-node terrariums

A *terrarium* (multi-creature graph) can span workers via cross-node
channels. Recipe files don't (yet) include per-creature node
targeting. Studio's **Run on** selector (or `apply_recipe(...,
on_node="worker-1")`) deploys the complete recipe to one connected
worker, which also owns its session persistence. Its creatures and the files it names
go along, also those beside its folder (`base_config: ../moss`). The same recipe can run
on several workers: a creature id is in use on one worker at a time, so the
second team gets numbered ids (`coder_2`). To split one
terrarium across multiple workers, build the topology imperatively:

<!-- kt-docs: not run: needs a connected worker -->
```python
# Spawn alpha on worker-1, bravo on worker-2
alpha_cfg = AgentConfig(name="alpha", system_prompt="You write.")
bravo_cfg = AgentConfig(name="bravo", system_prompt="You review.")
alpha = await service.add_creature(alpha_cfg, on_node="worker-1")
bravo = await service.add_creature(bravo_cfg, on_node="worker-2")

# Connect across nodes: auto-creates the channel on both sides,
# wires send + listen, cross-subscribes via the broadcast adapter,
# records the cluster link.
result = await service.connect(alpha.creature_id, bravo.creature_id)
print(result.channel, result.delta_kind)  # "alpha_to_bravo", "cross_node"
```

After `connect`, `alpha` and `bravo` form a **cluster**. From every
read API (listing, history viewer, runtime graph snapshot, chat WS)
the cluster looks like one logical session with two creatures,
even though each worker still owns its own engine graph + session
file.

## Resume

Single-creature on a worker (resume the same session on the same
worker, or move it to a different one):

```http
POST /api/sessions/{sid}/resume
{"on_node": "worker-1"}
```

Cluster (a graph that spans multiple workers): pass the full member
list so every worker re-adopts its own piece, then the host
re-issues `service.connect` to repopulate `_cluster_links`:

```http
POST /api/sessions/{primary_sid}/resume
{
  "on_node": "worker-1",
  "members": [
    {"sid": "graph_abc", "on_node": "worker-1"},
    {"sid": "graph_def", "on_node": "worker-2"}
  ]
}
```

When you omit `members` the route reads them from the saved session. The host keeps
the team in the file of every member while it runs, so a power cut loses nobody.
Omit `on_node` too, and each member resumes on its own machine.

Members whose machine is not connected do not hold up the others: these resume
together, the answer names the missing creatures in `absent`, and each joins by
itself when its machine is back. A member whose session you deleted is left out.
A session you bring to another machine than its own comes back without its team.

A session that runs already, here or on a worker, is not resumed again: the answer
is the running session, with `"already_running": true` and its machine in
`on_node`, whatever machine or folder the request names. Members of a team that
still run stay as they are, and the others join them.

> A machine you name yourself must be connected. If it is offline you get
> `404 not a connected lab node`; reconnect it and retry, or name another one.

What actually happens on the wire (see the [concept doc](../concepts/laboratory.md)
for the full mechanism): the host opens each member's mirror file,
checkpoints in-memory writes, streams the bytes to the target
worker's `config://resume/` scope, then calls the worker's
`terrarium.session.resume` adapter; the worker rebuilds the engine
graph and reattaches the session store. Subsequent events flow
back to the host mirror as normal.

## Files and pictures

The page asks the host only; the host fetches a file from the machine that has it,
over the connection the worker opened. No port has to be opened on a worker.

- When a team works in several folders, on one machine or more, the Workspace tab names
  the shown one over the files; a click on it leads to the others. A file that a creature
  touched is opened on the machine of that creature.
- Pictures and other files a session keeps (`<session>.artifacts/`) are copied to
  the host with the session's record. They stay visible while the worker is away.
  One that had not been copied yet says that its machine is not connected, and
  appears once the machine is back.
- A picture that a message names by its path is read on the machine of its
  conversation, never from the host's disk. While that machine is away it says so.
- When a session goes on on another machine, its pictures are there before its
  creatures start. Files over 8 MB follow once it runs.
- A picture in a channel message goes along to creatures on other machines, made
  smaller above 2 MB.
- Other files stay where they are until you open or download them. Downloads have
  no size limit, videos can jump, and an interrupted download can go on as long as
  the file has not changed.
- Files go in small pieces, fewer at a time on a slow line, so that chat text keeps
  arriving meanwhile. When the connection ends, the transfer ends with an error, and
  an unfinished upload leaves no file.
- With accounts, an account's folder limits hold on every machine.

## Settings that hold on every machine

Whether creatures ask before changes, **Allow everything, never ask again** included, and how
many creatures others may start are settings of the whole KT. The host has them, and every
worker follows a change within a second or two; while it is away it keeps what it heard last. The
same settings on the worker's own computer count only for a KohakuTerrarium that runs there by itself.
**Allow everything** pressed on a question of a creature on a worker holds everywhere. What
you [choose for one creature](asking-before-changes.md#one-creature) holds for that one, on
whichever machine it runs. A host or a worker with an
older KohakuTerrarium leaves the worker with the settings of its own computer.

## When a worker is away

A worker that loses its connection keeps running its creatures and joins
again by itself. Until then the host remembers what it runs:

- Its creatures, their ids and its sessions stay its own. Another worker
  that names one of them is ignored, and new creatures get other ids.
- A team that spans it is a team again as soon as it is back. When its process
  was started again, or the host too, the host resumes there what the running team misses.
- What was recorded meanwhile is sent to the host's mirror.
- `group_status` still lists its creatures, as they were known last and with
  the time it left. The other group tools change nothing that needs it, and say
  so, except for the next point.
- Its creatures and channels can be removed, and its creatures stopped, by you or by a
  creature, which can also pause and kill them. For the team that counts at once; the
  worker does it when it is back, also after a restart of the host. A creature that
  you made privileged meanwhile is left alone when another creature had asked for it,
  and one whose session was resumed since is not stopped. Starting takes back a stop
  that waits for the machine, and resuming a pause; otherwise both need the machine.
- Its sessions can be stopped or ended as a whole. What a session has on other machines
  stops at once; the part on this one does when it is back, also after a restart of the
  host. Until then the session shows `stops once it is back` or `ends once it is back`;
  **Keep it running**, starting one of its creatures or resuming it on another machine
  takes that back.
- In a team that goes on without it, and in the graph, its creatures stay visible in
  grey with `away since` and what waits for them. Stop, start and remove are there as
  for any other creature. The graph does not show which outputs they are wired to.
- That team keeps its id, its name and its place in the lists, also when the machine of
  its first part is the one that is away. Its chat, its channels and the graph show the
  rest of it, and it can be renamed and stopped as before. `going_on` in
  `GET /api/lab/status` has the ids of such teams. A new name, notes and what you mark as
  a decision in a channel meanwhile reach the machine when it is back.
- The channels of the team go on, also when the team was started on the machine that is
  away: the others read and write there, and you can add, change and remove channels.
- Creatures that you parted from each other stay parted when their machine or the host is
  back.
- The chat of such a creature, in the browser and in ktui, shows what the host's mirror
  has of it, with the time up to which that reaches. What the mirror does not have
  shows once the worker is back.
- Its [pearls](canvas.md) and the memory notes of the session can be read from the mirror
  too, also after a reload. A text you change is kept in your browser and saved once the
  worker is back. Notes can be changed only then; drives, plugins and notes for later
  sessions are on the worker alone.
- The conversation of a sub-agent can be read from the mirror as well. It is sent once,
  when the sub-agent has ended, after everything else, so over a slow line it can take
  a while; what had not arrived shows once the worker is back. A worker with an older
  KohakuTerrarium sends none.
- Channel messages, `group_send` messages and wired outputs for its creatures
  wait on the sender's machine and arrive in order, each once, when it is back.
  They wait as long as it takes, on disk, so that they also outlive a restart of
  the sender's machine; a direct message or a wired output then goes on once the
  sender's session is resumed. What a creature says on a channel right after a
  restart, before the other machines listen again, waits in the same way. The
  sender is told when the receiver was removed or no longer listens. `group_status` shows a creature how many of its messages
  wait, and for whom.
- The list of saved sessions marks what ran there as `machine away`. Once the
  worker is back they are running again, also when its process was started again
  meanwhile. Until each one runs, the page says that it is being resumed, and `returning`
  in `GET /api/lab/status` names it. A creature whose turn was cut off then waits for
  **Continue**, with what it had answered so far. If the
  host was started again too, such a creature goes on by itself like those of the
  host, unless the worker had crashed or lost its power: then it waits for
  **Continue** all the same. One you had stopped stays stopped. `kt serve start --no-resume` turns both off.
- A session that does not come back says why: on the first page, in History, and for a
  creature of a team also on the graph and in its chat (`did not come back`). After a
  failure that may pass, such as a lost connection or a file that is still open, it is
  tried again after 5 and 15 seconds and 1, 3 and 10 minutes, and the page says when. A
  missing folder or a damaged file waits for you, as does what failed every time. `Retry`
  brings it back at once; a turn that was cut off goes on or waits for **Continue** as
  above. `Dismiss` leaves it as
  it is; you can still resume it from History. What you write to such a creature
  meanwhile waits for it.

A worker can also hang, or its network can go silent without closing the
connection. After about one and a half heartbeats without a sign of life
(7.5 seconds), reading its creatures ends with "machine 'worker-1' does not
answer". Anything the worker sends counts as a sign of life, so a large answer
over a slow line is waited for.

A worker that only answers late holds up nobody else. The lists, the graph, the channels
and the chat of a team open at once with what it said last, and what is new follows when
its answer is there. When it has said nothing for 20 seconds, `last known` stands at its
name. Only what needs that very worker waits for it.

What you send to a creature or channel on a worker that hangs or is away is not
lost. A note says that the message waits, and it arrives once, in order, when the
worker answers again or is back, also when you have closed the page. While the
worker is away the chat shows its creatures as `away`, and your message above
the text box, where you can take it back. An answer you gave to a question before the
worker was known to be away waits in the same way and counts before what you wrote after it. A question
that is still open can be answered at once, in the browser and in a terminal: the host keeps the answer, the
question says that it waits, and you can take it back until the worker is there. Such a question also stays in
**For you to decide** and in every number and notification, with the name of the machine that is away. When the session goes on on another
worker, the message arrives there. It waits at the host for as long as it takes,
also over a restart of the host, and the chat shows since when. It is sent with
the rights your account has when it goes out, and it is gone when you delete the session. On a worker with an older
KohakuTerrarium, what had not arrived when it hung is lost.

You need not wait for it: resume its session on another connected worker.
The session belongs to that worker, or to the host, from then on. When the first one
comes back, it stops its copy and says so in its log. What it did alone becomes a branch
of the same conversation, also when its process was ended meanwhile, and also when the
session is stopped by then:

- If the worker was in the middle of an answer, a line under your question says so (`bay was
  answering this when it went out of reach.`) until an answer is there or something else is
  said. **Answer again here** in the browser, or `/regen` in a terminal, does not wait for it.
- When the conversation went on elsewhere, that branch stays the shown one. A line at the
  place where the two parted says what happened (`bay went on by itself from 14:02 to
  14:40: 6 messages.`) and leads to the other branch and back: **Show them** and **Back**
  in the browser, the `/branch` command it names in a terminal.
- `kt resume` in a terminal of the host lists the sessions of the workers too, each with its
  machine, and resumes one on its worker. While that worker is away it says so. `kt resume
  NAME --here` goes on with it on the host instead, and a line says on which worker it was
  running.
- When nothing was said since, the conversation simply goes on with what the worker did,
  with the same line before it.
- Every absence gets its own line and branch, each creature its own. A worker that has a
  part of a team brings back the conversations of its creatures only.
- Pictures and pearls come along, and the conversations its sub-agents had follow a little
  later. The files the creature changed stay in the folder on that worker, and a note at
  the end of the branch tells the creature so. Its drives and its memory from that time
  stay in the file on that worker.

If the session was joined with another or divided meanwhile, there is no one conversation
to add a branch to. Then it becomes a saved session with the name of the worker
(`Meeting notes (worker-1)`), as it does from a worker with an older KohakuTerrarium. For
a session that you deleted, nothing is kept.

A restart of the host changes little. It keeps in its session folder which sessions
ran on which machine and when each machine was last there, so a worker that is away
then is shown as before: its creatures in their teams, away since the same time. After
a host that ended without warning, that time is up to five minutes early. Each worker
that connects is asked which sessions it runs and which channels they share with other
machines. A session of the host itself joins its team again when it is resumed. The
saved session still says which worker it belongs to, so of two running copies the
other one stops, and what it did alone becomes a branch in the same way.

## Common workflows

### Move a creature off your laptop

```bash
# Your dev box keeps the dashboard, code editor, terminal.
kt serve start --mode lab-host --foreground \
               --lab-bind 0.0.0.0:8100 --lab-token T

# A bigger remote box runs the actual agent.
ssh gpu-box "kt lab-client --host ws://laptop.tailnet:8100 \
                           --token T --name gpu-box \
                           --home-dir ~/.kohakuterrarium-gpu"

# In the page: New session, Run on, gpu-box.
```

### Codex on a worker

To give a worker a Codex login of its own, log in on the worker:

1. Settings → **Providers** → set **Manage on** to your worker.
2. Click **Log in** next to **Codex**. It shows an address and a code of the worker; enter
   the code on any device.
3. The login lands in
   `<worker --home-dir>/codex-auth.json`.
4. Spawn any creature on that worker with a Codex-backed model;
   it picks up the local token via the local-first IdentityCache.

### Two laptops, shared session

Both laptops connect to a third box running `kt serve start --mode
lab-host`. Either laptop's dashboard sees the same session list,
the same creatures, and chats with them through the host's mirror
of the worker's session file. (The session file lives on whichever
worker hosts the creature; the mirror is on the host.)

### Distributed debugging

Each worker has its own filesystem, terminal,
and process group. A creature on `worker-test` can run `pytest`
without touching the dev box. The host's PTY panel transparently
proxies stdin/stdout/stderr.

## Verify the wiring

```bash
# On the host
curl http://localhost:8001/api/lab/status          # the workers that are connected, and those away
curl http://localhost:8001/api/runtime/graph \
  | jq '.graphs[].creatures[] | {name, home_node}' # each creature and its machine
```

If a worker is connected but its creatures
aren't visible: check the worker's stderr; most boot-time
adapter errors are logged at WARNING level on the worker side and
won't appear in the host's logs.

## Troubleshooting

| Symptom | Likely cause |
|---------|--------------|
| A creature runs on the host instead of a worker | The request named no `on_node`. Pick the worker under **Run on**. A recipe runs wholly on the machine you pick; it is not split across machines automatically. |
| Worker connects then immediately disconnects | Token mismatch. The host's log has a line `rejecting client: auth failed`. |
| `worker 'X' resume failed: Session has no config_path or config_snapshot in metadata` | The saved file does not say which creature it belongs to. Start the creature again. |
| `The host has no valid Codex login to lend to this machine` | The worker has no Codex login of its own, and the one of the host is missing or has expired. Log in on the host (`kt login codex`), then choose the model again; or [log in on the worker](#codex-on-a-worker). |
| `Codex subscription login expired. Run: kt login codex` | The worker's own login ended. [Log in on the worker](#codex-on-a-worker) again. |
| `worker 'X' is not a connected lab node` (resume) | Worker disconnected. Reconnect via `kt lab-client …` and retry. |
| Path-form `add_creature("./creature/")` fails on a remote spawn | The worker can't see that path. Either share the filesystem or `studio.deploy.deploy_creature_to_node(...)` first. |

## Reference

- CLI: see [`kt serve start`](../reference/cli.md) and
  `kt lab-client --help`.
- HTTP API: every existing `/api/sessions/...` endpoint accepts
  `on_node` (POST body field for spawns, `?node=` query for
  identity routes). See [HTTP API reference](../reference/http.md).
- Python: `kohakuterrarium.terrarium.MultiNodeTerrariumService`
  (this computer and its workers), `RemoteTerrariumService` (per-worker handle),
  `kohakuterrarium.laboratory._internal.client.ClientConnector` (the worker's
  client object; drive your own embedded worker).
- Concepts: [Laboratory](../concepts/laboratory.md): wire format,
  session sync, resume semantics, identity model.
