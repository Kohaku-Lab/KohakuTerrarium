---
title: "Deployment: systemd"
summary: Install KohakuTerrarium as a systemd service via the bundled `kt service install` command.
tags:
  - guides
  - deployment
  - systemd
  - linux
---

# systemd deployment

For Linux hosts where Docker is overkill, KohakuTerrarium ships
ready-to-install systemd units. The `kt service` subcommand renders
unit files from packaged templates, installs them into
`/etc/systemd/system/`, optionally enables them, and reloads
systemd.

## Prerequisites

- Linux (any distro using systemd ≥ 240: Ubuntu 20.04+, Debian 11+,
  Fedora 36+, RHEL 9+ all work).
- A Python install (only Python 3.12 and newer is tested) with the `kohakuterrarium` package and
  the `kt` / `kt-aio` console scripts on `PATH`. Install the wheel
  system-wide or into a venv on `PATH`:

  ```bash
  sudo pip install --break-system-packages kohakuterrarium
  # OR
  python3 -m venv /opt/kohakuterrarium
  /opt/kohakuterrarium/bin/pip install kohakuterrarium
  sudo ln -s /opt/kohakuterrarium/bin/kt /usr/local/bin/kt
  sudo ln -s /opt/kohakuterrarium/bin/kt-aio /usr/local/bin/kt-aio
  ```

- Root, for the install / uninstall paths (they write to
  `/etc/systemd/system/` and `/etc/kohakuterrarium/`).

A worker that should run under your own user needs none of this: without `sudo`,
`kt service install --client` makes one that
[starts when you log in](laboratory.md#start-a-worker-when-you-log-in).

KohakuTerrarium may also lie in your own home, as after the one-line install. `sudo`
does not find it there, so give the full path: `sudo ~/.local/bin/kt service install …`.
Other users cannot read your home, so such a service runs as you instead of as a user of
its own.

## Three shapes, mirroring the Docker guide

The same three deployment shapes apply: AIO, host + workers, or
distributed. Pick one.

### Shape 1: AIO

One service running `kt-aio`, equivalent to the AIO Docker image:

```bash
sudo kt service install --all \
  --home-dir /var/lib/kohakuterrarium \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-all.service
sudo systemctl status kohakuterrarium-all.service
```

The installer writes:

- `/etc/systemd/system/kohakuterrarium-all.service`: the unit
- `/etc/kohakuterrarium/all.env`: `KT_HOST_TOKEN`

The second one is owned by root with mode `0600`: the token is only there, neither in
the unit nor in a process argument. The all-in-one service also writes its token to its
log and to `host-token` in its folder.

Curl the health endpoint to confirm:

```bash
curl http://localhost:8001/healthz
```

Only this computer can open the page. To open it to others, set a
[login](authentication.md), then put `KT_HTTP_HOST=0.0.0.0` into
`/etc/kohakuterrarium/all.env` (Shape 2: `host.env`) and restart the service. Behind a
reverse proxy on the same machine you do not need it. The port for workers, `8100`, is
open to other machines and asks for the token.

### Shape 2: host + N workers on the same box

Install the host unit once, then install one client instance per
worker. The client unit is an instance template (`@.service`): one
template, many instances.

```bash
# 1. Install the host unit.
sudo kt service install --host \
  --home-dir /var/lib/kohakuterrarium/host \
  --host-token "$(openssl rand -hex 24)"
sudo systemctl enable --now kohakuterrarium-host.service

# 2. Note the token the installer used (also in /etc/kohakuterrarium/host.env).
HOST_TOKEN=$(sudo grep KT_HOST_TOKEN /etc/kohakuterrarium/host.env | cut -d= -f2-)

# 3. Install two worker instances.
sudo kt service install --client \
  --home-dir /var/lib/kohakuterrarium/workers \
  --host-url ws://127.0.0.1:8100 \
  --host-token "$HOST_TOKEN" \
  --name worker-a
sudo systemctl enable --now kohakuterrarium-client@worker-a.service

sudo kt service install --client \
  --home-dir /var/lib/kohakuterrarium/workers \
  --host-url ws://127.0.0.1:8100 \
  --host-token "$HOST_TOKEN" \
  --name worker-b
sudo systemctl enable --now kohakuterrarium-client@worker-b.service
```

The installer writes:

- `/etc/systemd/system/kohakuterrarium-host.service`
- `/etc/systemd/system/kohakuterrarium-client@.service` (template)
- `/etc/kohakuterrarium/host.env`
- `/etc/kohakuterrarium/client.env`: shared (URL + token)

`client.env` carries `KT_HOST_URL` + `KT_HOST_TOKEN`. For `--client`,
`--home-dir` is the parent folder: each worker's home is the folder
below it with the worker's name. To override a variable for one worker,
create `/etc/kohakuterrarium/client.<name>.env` yourself; the unit reads
it when it exists.

### Shape 3: distributed (host on edge VPS, workers elsewhere)

Same commands as Shape 2, on different boxes. On the host VPS,
install only the `--host` unit. On each worker box, install only
the `--client` instance with `--host-url wss://your-host/lab` and
the shared token.

Front the host's port `8001` (and `8100` if exposing the Lab WS
directly) with nginx; see the
[reverse-proxy guide](deployment-reverse-proxy.md).

## Hardening: what the templates already do

The shipped unit templates apply systemd best-practice hardening
out of the box:

```ini
[Service]
Type=simple
DynamicUser=yes
StateDirectory=kohakuterrarium-host
ProtectSystem=strict
ProtectHome=read-only
PrivateTmp=yes
ProtectKernelTunables=yes
ProtectKernelModules=yes
ProtectControlGroups=yes
RestrictRealtime=yes
LockPersonality=yes
MemoryDenyWriteExecute=yes
NoNewPrivileges=yes
SystemCallArchitectures=native
```

`DynamicUser=yes` allocates a transient UID at start; `StateDirectory`
becomes the user's writable home (`/var/lib/kohakuterrarium-host`).
A folder given with `--home-dir` works below `/var/lib` in the same way; a folder
elsewhere is handed to that UID at each start and may be written to as well.
Combined with `ProtectSystem=strict`, the service has no filesystem
write access beyond its own state directory; even if compromised,
it cannot tamper with the rest of the system.

If you need to deviate (e.g., add `ReadWritePaths=` for a
shared dataset directory), use `sudo systemctl edit
kohakuterrarium-host.service`; never modify the file the installer
wrote, since the next `kt service install --host` would overwrite
your changes.

## Customising rendered units

With `--no-install` the installer writes the unit and its env file to
the current directory and touches nothing else:

```bash
kt service install --host --no-install \
  --home-dir /var/lib/kohakuterrarium \
  --host-token TOKEN
cat ./kohakuterrarium-host.service
```

Use this to review what the installer would write, copy the file
into your own configuration-management repo, and apply it via
Ansible / Chef / Salt instead of running the installer on each box.

## New settings

`kt service install` again with another token or address writes the new settings. A
service that runs keeps the old ones until you restart it; the command for that is
printed. The token, the folder, addresses and ports you do not give again stay as they were, and so
does what you added to the files in `/etc/kohakuterrarium/`. The exception is the `--host 0.0.0.0` of a
unit from 2.2: it was the default there, so it is not taken over, and the installer says so.
All workers of one computer share `client.env`:

```bash
sudo systemctl restart 'kohakuterrarium-client@*.service'
```

## Status + logs

```bash
sudo kt service status --host
sudo journalctl -u kohakuterrarium-host.service -f --output cat
```

The last line of `kt service status` says who can open the page.

The `--output cat` flag drops systemd's per-line metadata so the
KohakuTerrarium logs render as-is. The
[token-masking filter](../reference/cli.md) redacts any
`?token=...` query strings and JSON `"token"` keys before they hit
the journal, so `journalctl` is safe to share when troubleshooting.

## Uninstall

```bash
sudo kt service uninstall --client --name worker-b
sudo kt service uninstall --client --name worker-a
sudo kt service uninstall --host
```

Each one stops the service, removes its unit and its file in
`/etc/kohakuterrarium/`, and asks whether to remove its folder with the
session history too. What the workers share, the `@.service` template and
`client.env`, goes with the last of them.

## Troubleshooting

- **`sudo: kt: command not found`** → `kt` is not on root's `PATH`. Give its
  full path (`which kt`), or symlink it into `/usr/local/bin/` as shown above.
- **Unit fails with `status=203/EXEC`** → the service may not read `kt` or its
  Python, for example because one of them lies below `/root`. Install both
  where every user can read them.
- **`/healthz` 200 but `/readyz` 503 for >30s** → the Lab transport
  did not bind. Check `journalctl -u kohakuterrarium-host -e` for
  `address already in use`; port `8100` may be taken.
- **Worker instance won't connect** → check the per-instance settings:
  `sudo cat /etc/kohakuterrarium/client.env`, and `client.<name>.env` when
  you made one. The token and URL must match the host's; after a change
  restart the worker.

## Locking down the API: `[auth]` via systemd credentials

Any host unit becomes a locked-down host by installing the
auth-secrets drop-in shipped under `packaging/systemd/`:

```bash
sudo mkdir -p /etc/systemd/system/kohakuterrarium-host.service.d
sudo curl -fsSL -o /etc/systemd/system/kohakuterrarium-host.service.d/auth.conf \
    https://raw.githubusercontent.com/Kohaku-Lab/KohakuTerrarium/main/packaging/systemd/auth-secrets.example.conf

# Provision credential files (root-owned, mode 0400).
sudo mkdir -p /etc/kohakuterrarium/credentials
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/host_token
openssl rand -hex 32 | \
    sudo install -m 0400 /dev/stdin /etc/kohakuterrarium/credentials/admin_token

sudo systemctl daemon-reload
sudo systemctl restart kohakuterrarium-host
```

Then open the page: it asks for the host token and lets you create the first administrator.
The command line does the same, with the folder that `--home-dir` named:

```bash
sudo kt admin users add operator --role admin --home-dir /var/lib/kohakuterrarium/host
```

The drop-in uses systemd's ``LoadCredential=`` directive: secrets
are read into the unit's runtime credential directory (``%d/...``)
and exposed via ``KT_AUTH_*_FILE`` env vars.  They never appear in
``/proc/<pid>/environ``.

See [Authentication](authentication.md) for the full four-layer
model + every ``kt admin`` verb.

## See also

- [Authentication](authentication.md): the four-layer auth model
  + ``kt admin`` operator surface.
- [Docker deployment](deployment-docker.md): the containerised
  equivalent of these three shapes.
- [Reverse-proxy deployment](deployment-reverse-proxy.md): TLS
  termination in front of `8001` / `8100`.
- [Several computers](laboratory.md): what the lab-host / lab-client roles
  do once the units are running.
