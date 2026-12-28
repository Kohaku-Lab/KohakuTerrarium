---
title: "Deployment: Docker"
summary: Three Docker compose patterns for running KohakuTerrarium. AIO, host + same-box workers, and distributed host / worker.
tags:
  - guides
  - deployment
  - docker
---

# Docker deployment

KohakuTerrarium ships three first-party Docker images on GHCR:

| Image | Purpose | Ports |
|---|---|---|
| `ghcr.io/kohaku-lab/kohakuterrarium` | **AIO**: lab-host + embedded worker in one container | `8001` (HTTP), `8100` (Lab WS) |
| `ghcr.io/kohaku-lab/kohakuterrarium-host` | lab-host only (Studio + Web UI) | `8001`, `8100` |
| `ghcr.io/kohaku-lab/kohakuterrarium-client` | worker only (connects out to a host) | (outbound only) |

All three are signed via cosign keyless using the release workflow's OIDC
identity. Verify with:

```bash
cosign verify ghcr.io/kohaku-lab/kohakuterrarium:latest \
  --certificate-identity-regexp 'https://github.com/Kohaku-Lab/KohakuTerrarium/.github/workflows/release.yml@.*' \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

The compose files referenced below ship under `examples/deployment/`
in the source tree; copy the one closest to your shape and edit.

## Shape 1: AIO (single container)

The smallest possible deployment. One container; host + one worker
share the same Python interpreter. Everything persists on a single
volume.

```yaml
# examples/deployment/compose-all.yml
services:
  kt:
    image: ghcr.io/kohaku-lab/kohakuterrarium:${KT_VERSION:-latest}
    ports:
      - "127.0.0.1:8001:8001"   # Studio web UI + API
      - "8100:8100"   # Lab; optional, only needed for external workers
    environment:
      # If omitted, the entrypoint generates one and logs it to stderr.
      KT_HOST_TOKEN: "${KT_HOST_TOKEN:-}"
    volumes:
      - kt-data:/home/kt/.kohakuterrarium

volumes:
  kt-data: {}
```

Start it:

```bash
docker compose -f examples/deployment/compose-all.yml up -d
docker compose -f examples/deployment/compose-all.yml logs -f kt
```

The log begins with the token:

```
[aio] Lab token: 8a3f7c…
[aio] Token also written to: /home/kt/.kohakuterrarium/host-token
[aio] To add external workers, run kohaku/client with:
[aio]   KT_HOST_URL=ws://<this-host>:8100 KT_HOST_TOKEN=8a3f7c…
```

Visit `http://localhost:8001`; the Studio UI shows one connected
worker named `local-1`.

Only this computer can open the page. `"8001:8001"` instead of `"127.0.0.1:8001:8001"` opens
it on every network of this computer; set a [login](authentication.md) first.

### When to use AIO

- Single-machine dev / staging, with no cluster planning needed.
- A self-contained appliance you can ship as one container.
- Demos: one `docker run` is everything.

### Limits

- You cannot scale beyond what one container's CPU / memory allows.
- The embedded worker shares the host container's filesystem and
  credential store; there is no per-worker isolation.

## Shape 2: host + N workers on the same box

When you want isolated worker processes (per-worker LLM credentials,
per-worker compute) but you do not need them on separate machines.
Use Docker secrets so the shared token is never in `docker inspect`.

```yaml
# examples/deployment/compose-host-clients.yml (abridged)
services:
  host:
    image: ghcr.io/kohaku-lab/kohakuterrarium-host:${KT_VERSION:-latest}
    ports: ["127.0.0.1:8001:8001"]
    secrets: [kt_host_token]
    environment:
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
    volumes:
      - kt-host-data:/home/kt/.kohakuterrarium
    healthcheck:
      test: ["CMD", "wget", "-q", "-O-", "http://127.0.0.1:8001/readyz"]
      interval: 10s
      timeout: 3s
      retries: 5

  worker-a:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    depends_on:
      host: { condition: service_healthy }
    secrets: [kt_host_token]
    environment:
      KT_HOST_URL: ws://host:8100
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
      KT_CLIENT_NAME: worker-a
    volumes:
      - kt-worker-a-data:/home/kt/.kohakuterrarium

  worker-b:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    depends_on:
      host: { condition: service_healthy }
    secrets: [kt_host_token]
    environment:
      KT_HOST_URL: ws://host:8100
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
      KT_CLIENT_NAME: worker-b
    volumes:
      - kt-worker-b-data:/home/kt/.kohakuterrarium

secrets:
  kt_host_token:
    file: ./secrets/kt_host_token
```

Generate the token once, then start the stack:

```bash
cd examples/deployment
mkdir -p secrets
openssl rand -hex 24 > secrets/kt_host_token
chmod 600 secrets/kt_host_token
docker compose -f compose-host-clients.yml up -d
```

The `secrets` folder lies beside the compose file. In the containers KT runs as the user with
the id 1000, which has to be able to read these files: when you are another user, for example
root on a server, run `sudo chown -R 1000 secrets`.

### Why two workers can talk

Both workers point `KT_HOST_URL` at the **service name** `host`,
which Docker's embedded DNS resolves inside the compose network.
No port publishing is required on the host service for the workers
themselves; only the Studio UI publishes port `8001`.

### Scaling

Add `worker-c` / `worker-d` blocks with their own `KT_CLIENT_NAME`s
and named volumes. Each worker has its own
`~/.kohakuterrarium/` so LLM profiles and API keys can differ per
worker.

## Shape 3: distributed: host on edge VPS, workers on home boxes

Run the host on a small VPS that has a stable public address; run
workers on whatever boxes have GPUs / API quota. The Lab WebSocket
is the only link the workers need.

### Host side (edge VPS)

```yaml
# examples/deployment/compose-distributed-host.yml
services:
  host:
    image: ghcr.io/kohaku-lab/kohakuterrarium-host:${KT_VERSION:-latest}
    ports:
      - "127.0.0.1:8001:8001"  # bind to loopback; nginx fronts it
      - "127.0.0.1:8100:8100"
    environment:
      KT_HOST_TOKEN_FILE: /run/secrets/kt_host_token
    secrets: [kt_host_token]
    volumes:
      - kt-host-data:/home/kt/.kohakuterrarium
secrets:
  kt_host_token:
    file: ./secrets/kt_host_token
volumes:
  kt-host-data: {}
```

Put nginx (or Cloudflare Tunnel) in front of port `8001` / `8100`
for TLS. The
[reverse-proxy guide](deployment-reverse-proxy.md) covers the nginx
config in full.

### Worker side (home box)

```yaml
# examples/deployment/compose-distributed-client.yml
services:
  worker:
    image: ghcr.io/kohaku-lab/kohakuterrarium-client:${KT_VERSION:-latest}
    environment:
      KT_HOST_URL: wss://kt-host.example.com/lab
      KT_HOST_TOKEN: "${KT_HOST_TOKEN}"  # paste the host's token
      KT_CLIENT_NAME: home-gpu-1
    volumes:
      - kt-worker-home-data:/home/kt/.kohakuterrarium
volumes:
  kt-worker-home-data: {}
```

Use `wss://` (TLS-WebSocket) across the public internet. A `ws://` address
works too, but others on the way can then read the token, the conversations
and the model logins: the shared token authenticates the worker, it does not
encrypt the channel.

## Health probes

The host image and the AIO image expose `/healthz` and `/readyz` on the
HTTP port; the worker image has no HTTP port. Use them for:

- Docker `HEALTHCHECK` (already wired in these two images).
- Kubernetes liveness / readiness probes.
- Reverse-proxy upstream health checks (so nginx withdraws traffic
  during a rolling restart).

`/healthz` is "process is up." `/readyz` is "lab transport is bound
and accepting clients"; use it for load-balancer rotation.

## Persistent state

Each container expects a writable
`/home/kt/.kohakuterrarium` volume. That directory holds:

- LLM profiles + API keys (`api_keys.yaml`, `llm_profiles.yaml`)
- MCP server registrations (`mcp_servers.yaml`)
- Codex OAuth tokens (`codex-auth.json`)
- Session stores (`sessions/*.kohakutr`)
- The host's generated token (`host-token`)

Treat the volume as you would any production database directory:
back it up, encrypt at rest if your threat model requires it, and
do not share it between hosts.

## Upgrading

In production set `KT_VERSION` to a version, such as `KT_VERSION=3.0.0`, instead of
taking `latest`. Read the release notes for breaking changes, change the version, then:

```bash
docker compose pull
docker compose up -d
```

Compose recreates each service one at a time; with the readiness
healthcheck wired, the host fully boots before workers reconnect.

## Locking down the API: `[auth]` config

Any compose shape becomes a multi-user / locked-down host by adding
the four-layer auth config via Docker secrets.  Worked example:

```yaml
# compose.yml
services:
  kohakuterrarium:
    image: ghcr.io/kohaku-lab/kohakuterrarium:${KT_VERSION:-latest}
    environment:
      KT_AUTH_HOST_TOKEN_FILE: /run/secrets/host_token
      KT_AUTH_ADMIN_TOKEN_FILE: /run/secrets/admin_token
      KT_AUTH_MULTI_USER: "required"
      KT_AUTH_REGISTRATION: "invite_only"
      KT_AUTH_LOOPBACK_BYPASS: "0"   # proxy in front; loopback ≠ trust
    secrets:
      - host_token
      - admin_token
    volumes:
      - kt-config:/home/kt/.kohakuterrarium
    ports:
      - "127.0.0.1:8001:8001"        # bind to localhost; Caddy in front
    restart: unless-stopped

secrets:
  host_token:  { file: ./secrets/host_token }
  admin_token: { file: ./secrets/admin_token }

volumes:
  kt-config:
```

Generate the secret files on the host before bringing the stack up:

```bash
mkdir -p secrets
openssl rand -hex 32 > secrets/host_token
openssl rand -hex 32 > secrets/admin_token
chmod 600 secrets/*
sudo chown -R 1000 secrets     # KT runs as this user in the container
```

KT has to be able to read these files; otherwise the tokens count as not set, and the log says so.

Then open the page: it asks for the host token and lets you create the first administrator.
The command line does the same:

```bash
docker compose exec kohakuterrarium kt admin users add operator --role admin
```

The embedded worker of the AIO image waits until there is an administrator and then
belongs to them.

See [Authentication](authentication.md) for the full four-layer
model, all CLI verbs (``kt admin set-host-token`` /
``set-admin-token`` / ``invitations create`` / etc.), and how the
frontend's connection state machine discovers what's enabled.

## Troubleshooting

- **A worker is missing** from `/api/nodes` → check the worker
  container logs for `This worker lacks:`
  (the host address, the token or the name) or `connection refused` (wrong `KT_HOST_URL`).
- **Host logs show repeated `rejecting client: auth failed`** → worker tokens diverge
  from the host's. Re-generate, re-distribute the file secret.
- **`/healthz` returns 200 but `/readyz` returns 503** → host is
  still booting the Lab transport. Wait or check the host logs.
- **Browser sees 401 on every request** → ``host_token`` is set and
  this browser has not sent it yet.  Enter it when the page asks; a
  program sends it as ``Authorization: Bearer <token>``.

## See also

- [Authentication](authentication.md): the four-layer auth model
  + ``kt admin`` operator surface.
- [systemd deployment](deployment-systemd.md): same shapes, no
  containers.
- [Reverse-proxy deployment](deployment-reverse-proxy.md): TLS
  termination for the distributed shape.
- [Several computers](laboratory.md): what the lab-host / lab-client roles
  actually are, conceptually.
