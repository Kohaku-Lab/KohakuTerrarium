---
title: MCP server
summary: Register several workspaces on one unified MCP endpoint, connect external clients, manage tool jobs, and optionally enable delegation to local Creatures or subagents.
tags:
  - guides
  - mcp
  - deployment
---

# MCP server

The MCP server lets an external MCP client use KT capabilities in workspaces registered on this machine. The client can call file and command tools directly, or optionally delegate tasks to a local Creature or a one-shot subagent. When only direct tools are used, no Creature is created and no local model is started.

`kt mcp-serve` manages one **unified endpoint** per KT configuration environment: a background process, an authenticated Streamable HTTP endpoint, and an optional managed ngrok or Cloudflare tunnel. You register one or more workspaces on that endpoint, and clients choose the directory to operate on with `workspace_id`. This guide covers "letting external clients call KT". To let a Creature call other MCP servers, read [MCP client configuration](mcp.md).

> **Confirm the permission scope before exposing the server.** The default tools include file writes and command execution. A workspace is the default execution directory, **not a sandbox**. The full connection URL contains an access secret that grants access to **every registered workspace** on the endpoint, so keep it like a credential. See [Access and isolation boundaries](#access-and-isolation-boundaries).

To use this computer from ChatGPT on the web, follow [Connect ChatGPT](#connect-chatgpt). Other first-time users start at [First-time setup](#first-time-setup). If you are already connected, go straight to [Registering and managing workspaces](#registering-and-managing-workspaces), [Calling tools and managing jobs](#calling-tools-and-managing-jobs), [Custom direct tools and plugins](#custom-direct-tools-and-plugins), or [Delegating to a local Creature or subagent](#delegating-to-a-local-creature-or-subagent). If you are upgrading from the earlier "one endpoint per workspace" design, see [Migrating from legacy per-workspace endpoints](#migrating-from-legacy-per-workspace-endpoints). For connection or runtime problems, see [Troubleshooting](#troubleshooting).

## Where to set it

The web page has the same with a button and a sign-in for each agent: [Let an agent use this computer](use-from-outside.md#let-an-agent-use-this-computer). The other direction, a creature that calls tools of an MCP server, is on [MCP](mcp.md).

| To do | Web page, desktop app | ktui | Command line |
|---|---|---|---|
| Open a temporary address for this folder | | | `kt mcp-serve start`, `start --temporary` |
| Set it up, change the way in | | | `kt mcp-serve setup` |
| Start, stop, see its state | | | `kt mcp-serve start`, `stop`, `restart`, `status` |
| Get the connection URL, replace its secret | | | `kt mcp-serve url`, `rotate` |
| Add or remove a workspace | | | `kt mcp-serve workspace` |

## Connect ChatGPT

ChatGPT on the web reaches this computer through a public HTTPS address. Begin with a temporary one: it needs no account and no setup. For daily use, take a [fixed address](#for-daily-use-a-fixed-address), or [OpenAI's own tunnel](#without-a-public-address-openais-own-tunnel), which needs no public address. Other ways are under [Prerequisites and ingress modes](#prerequisites-and-ingress-modes).

### Try it out: a temporary address

In the folder ChatGPT is to work in:

```powershell
cd ./my-project
kt mcp-serve start
```

This opens a temporary address at Cloudflare, registers the folder as a workspace, waits until the address is connected, and prints the full URL to paste. The first time, KT downloads `cloudflared`, Cloudflare's program, from GitHub and checks its fingerprint. A `cloudflared` that is installed already is used as it is.

The URL looks like `https://four-random-words-here.trycloudflare.com/mcp/<secret>`. **Address and secret are new at every start**, also after `kt mcp-serve restart`, and when `cloudflared` has to start again by itself. Then replace the URL in ChatGPT; `kt mcp-serve url` shows the present one. Cloudflare does not promise that such an address keeps working.

Nothing of this is saved. With another way set up, open a temporary address beside it; the setup stays as it is:

```powershell
kt mcp-serve start --temporary
```

### In ChatGPT

1. Open [Plugins](https://chatgpt.com/plugins), select the plus button, then **Add custom MCP server**.
2. Enter a name. Under **Connection**, paste the whole URL from the command line as **Server URL**. For authentication choose **No authentication**: the secret is in the URL.
3. Read the warning, select **I understand and want to continue**, then **Create as a plugin**, and install the plugin.
4. In a conversation, type `@` in the prompt box, choose the plugin, and ask for example: "Call `workspaces`, then show me the `tree` of `my-project`."

OpenAI changes these menus from time to time; [their page](https://developers.openai.com/api/docs/guides/custom-mcp-server) describes the current ones. In a ChatGPT workspace of a company, its administrator decides whether you may add a server.

Anyone who has the URL can read and write files and run commands on this computer, also outside the registered folder, so keep it like a password. By default ChatGPT asks before it uses a tool that can change something. The connection works while the computer is on and the server runs: after a restart of the computer, run `kt mcp-serve start` again; with a fixed address the URL stays the same. If the page of KT has the same fixed address open, under [Use from outside](use-from-outside.md), see [One address, two programs](#one-address-two-programs).

### For daily use: a fixed address

These steps use ngrok, whose free plan gives every account one fixed address. With a domain of your own at Cloudflare, see [Cloudflare locally managed tunnel](#cloudflare-locally-managed-tunnel).

1. [Install ngrok](https://ngrok.com/download), create an account, and save [your authtoken](https://dashboard.ngrok.com/get-started/your-authtoken) on this computer:

   ```powershell
   ngrok config add-authtoken YOUR_AUTHTOKEN
   ```

2. Look up your fixed address under [Domains](https://dashboard.ngrok.com/domains). It looks like `your-name.ngrok-free.dev`.
3. Tell KT the way in. The mode is `ngrok`, and the origin is that address with `https://` in front and nothing behind it. KT starts ngrok itself, so do not run `ngrok http`:

   ```powershell
   kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-name.ngrok-free.dev
   ```

   If the answer is `ngrok executable not found`, add `--ngrok-bin` with the full path of the program.

4. In the folder ChatGPT is to work in, register it, start, and show the connection URL:

   ```powershell
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   kt mcp-serve url
   ```

   `start` is ready when it prints `reachable from outside: yes`; otherwise see [Troubleshooting](#troubleshooting). The URL looks like `https://your-name.ngrok-free.dev/mcp/<secret>`.

Then add it as described under [In ChatGPT](#in-chatgpt).

### Without a public address: OpenAI's own tunnel

OpenAI's [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels) lets ChatGPT reach this computer without a public address and without ngrok. Its program `tunnel-client` runs here and fetches the requests from OpenAI.

> **Not yet tried with a real OpenAI account.** The mode was tried with OpenAI's program and a stand-in for its service.

You need all of this on OpenAI's side before you begin:

- An OpenAI Platform organization (a personal account has one of its own) in which you may use tunnels: the rights **Read** and **Manage** to create one, **Read** and **Use** to run it.
- A tunnel, created under [Tunnels](https://platform.openai.com/settings/organization/tunnels) and associated with the ChatGPT workspace you use. Note its ID, `tunnel_…`.
- An [API key](https://platform.openai.com/settings/organization/api-keys) with the tunnel rights **Read** and **Use**.
- The right to add your own MCP server in ChatGPT.

Then:

1. Download [tunnel-client](https://github.com/openai/tunnel-client/releases/latest) for your system and unpack it. KT does not download it.
2. With a text editor, save the API key alone in a file, for example `openai.key`. KT keeps only the path of the file.
3. Set up the mode, register the folder ChatGPT is to work in, and start:

   ```powershell
   kt mcp-serve setup --non-interactive --mode openai --openai-tunnel-id tunnel_0123456789abcdef0123456789abcdef --openai-key-file ./openai.key --tunnel-client-bin ./tunnel-client
   cd ./my-project
   kt mcp-serve workspace add myproject .
   kt mcp-serve start
   ```

   `start` is ready when `tunnel-client` reaches both this server and OpenAI. Otherwise it says why, for example that OpenAI refused the key. When it says that `tunnel-client` did not answer, start the program once in a terminal: macOS may first ask whether it may run.
4. In ChatGPT, follow the steps under [In ChatGPT](#in-chatgpt) with one difference: under **Connection**, select **Tunnel** and choose your tunnel, or paste its ID. There is no URL to paste; `kt mcp-serve url` shows the ID again.

Whoever may use the tunnel in the organizations and workspaces it is associated with can use these tools, so associate it only with your own. OpenAI ends a request after 120 seconds and limits it to 10 MiB: have longer commands run in the background, see [Background execution, queries and waiting](#background-execution-queries-and-waiting).

## First-time setup

### Prerequisites and ingress modes

Install a KT version that provides `kt mcp-serve`, and choose an ingress mode. All but `cloudflare-quick` and `openai` need a stable public HTTPS entry point that you prepare:

| Mode | What you prepare | What KT manages |
| --- | --- | --- |
| `cloudflare-quick` | Nothing; to try it out. A [temporary address](#try-it-out-a-temporary-address), new at every start | Getting `cloudflared` after asking, starting, supervising and reaping it |
| `ngrok` | An installed and authenticated ngrok, an account, and a fixed HTTPS domain | Starting, supervising and reaping the ngrok tunnel process |
| `cloudflare-fixed`, also `cloudflare` | An installed cloudflared, a locally managed tunnel, its UUID and credentials file, and a fixed hostname routed to that tunnel | Generating a dedicated local ingress configuration and supervising cloudflared |
| `external` | A stable HTTPS entry point you maintain yourself, forwarding requests to a loopback port on this machine | Only the local MCP service; it never starts or stops the external tunnel |
| `openai` | OpenAI's `tunnel-client`, a tunnel and a key at OpenAI; for ChatGPT and other OpenAI products only. See [OpenAI's own tunnel](#without-a-public-address-openais-own-tunnel) | Starting, supervising and reaping `tunnel-client` |

The local port defaults to 8765. In `external` mode, forward the entry point to `http://127.0.0.1:8765`, adjusting the port if you choose another. An HTTPS reverse proxy is needed even if the host itself is publicly reachable: KT listens only on loopback and does not terminate TLS. For setting up the entry point, see [Reverse-proxy deployment](deployment-reverse-proxy.md).

The **public HTTPS origin** asked for by the wizard is the scheme, domain and optional port of the entry point, such as `https://your-domain.example`, without the MCP path. It is not the full connection URL you later paste into the client.

### Public readiness through a local proxy

In `external` mode KT has no tunnel program to ask, so it opens your public address itself. It does so directly and ignores proxy environment variables. If this computer reaches the public origin only through a proxy, name a trusted local HTTP proxy for the check:

```powershell
kt mcp-serve setup --non-interactive --probe-proxy http://127.0.0.1:7897
kt mcp-serve restart
```

Only `http` proxies on the literal loopback IPs `127.0.0.1` or `[::1]`, with a nonzero port and no credentials, are accepted. The proxy receives a CONNECT request for the public hostname, and TLS remains enabled; the MCP path contains a secret, so use only a trusted proxy and trusted TLS roots. This affects this check alone, not client traffic or tunnel connections, and the other modes do not use it. `--clear-probe-proxy` restores direct checks. Restart to apply a change. A passing check proves reachability from the configured probe path, not from every client network. Older KT versions cannot read a saved proxy setting: clear it and restart with this version before downgrading.

### Cloudflare locally managed tunnel

Install `cloudflared`, authenticate and create a locally managed tunnel following the [Cloudflare instructions](https://developers.cloudflare.com/tunnel/features/locally-managed-tunnels/create-local-tunnel/). Create its DNS route for the fixed hostname, and note the tunnel UUID and generated credentials file. KT does not create the tunnel or DNS records, and does not manage a remotely configured tunnel. A Quick Tunnel is the mode `cloudflare-quick`.

```powershell
kt mcp-serve setup --non-interactive --mode cloudflare-fixed --origin https://mcp.example.com --port 9876 --cloudflare-tunnel-id 01234567-89ab-cdef-0123-456789abcdef --cloudflare-credentials C:/path/to/credentials.json
kt mcp-serve start
```

Use `--cloudflared-bin` if the executable is not on PATH. KT writes its own ingress configuration for the configured hostname and `http://127.0.0.1:<port>`; it never edits your existing cloudflared YAML. After changing the KT port, run `kt mcp-serve restart` to regenerate the route for the new instance. Protect the tunnel credentials file and MCP URL as secrets. Access policies or firewalls must allow the MCP client. Use a dedicated tunnel for this endpoint: KT's connector returns 404 for other hostnames, so sharing the tunnel with other services or differently configured connectors can disrupt traffic routed to them. Multiple connectors for this tunnel must have consistent routing to the intended endpoint. Older KT versions cannot read a saved Cloudflare-mode endpoint; switch back to a supported mode before downgrading.

### Configure, register a workspace and start

These commands can be run from any directory; they manage the endpoint of the current KT configuration environment (see [Choosing a configuration environment](#choosing-a-configuration-environment)):

```powershell
kt mcp-serve setup
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve start
kt mcp-serve url
```

`setup` opens an interactive wizard that asks, in order, for the way in, which it lists by what each one needs, the public origin (not for a temporary address or OpenAI's tunnel), local port, optional MCP tool configuration file, and the selected tunnel's executable and configuration or credentials. If you only use the default tools at first, you can skip the tool configuration file. Before saving, the wizard shows a change summary and asks for confirmation; cancelling or ending input (EOF) leaves the existing configuration untouched.

**`setup` only saves endpoint configuration.** It does not register workspaces, start the service, install tunnel software, register an account, create a tunnel or DNS route, allocate a domain or test public connectivity. It checks local dependencies before saving; see [Command options and non-interactive use](#command-options-and-non-interactive-use) for when each check runs.

`workspace add` registers an existing directory under the name `myproject`; clients then use that name as `workspace_id`. You can register several workspaces; see [Registering and managing workspaces](#registering-and-managing-workspaces) for the rules. `start` registers the folder it runs in by itself, so inside a project you can leave this command out. The endpoint also starts with no registered workspaces, but clients then have nothing to operate on besides `workspaces`.

`start` launches the service from the saved configuration, or with a temporary address when nothing is saved, and waits until the tunnel is connected. Exit code 0 means that the server runs and that the tunnel program says it is connected; in `external` mode, that the server runs. A nonzero exit code does not necessarily mean the local process failed to start; see [Local readiness and public readiness](#local-readiness-and-public-readiness).

### Add to your client

Once the service is ready, the human-readable start output shows the full connection URL, and `kt mcp-serve url` shows it again. In an external client that supports Streamable HTTP, add an MCP server and paste this **full URL**, not just the public origin.

The full URL has the form `https://your-domain.example/mcp/<secret>`, where the secret is a random 43-character string generated the first time `setup` saves a configuration. A configuration environment has exactly one URL, covering every workspace registered on its endpoint.

Because the full URL contains the access secret, keep it out of version control, ordinary logs and public screenshots. Tool-call confirmations required by the client are still handled by the client; KT does not bypass them.

### Verify the first tool call

After connecting, have the client call `workspaces` and confirm the result contains your registered name and an `instance_id`; this loads no workspace. Then call `tree(workspace_id="myproject")` on the workspace root to verify one read-only tool operation. This loads that workspace's runtime but starts no local model and writes no files.

At this point, confirm four separate results: the endpoint configuration is saved, the workspace is registered, the server is publicly ready, and the client can actually call tools. A successful `setup` alone does not mean the later steps are done.

## Daily start, stop and status

### Start, stop and retrieve the URL

After configuration, daily use does not require running `setup` again:

```powershell
kt mcp-serve start
kt mcp-serve status
kt mcp-serve restart
kt mcp-serve url
kt mcp-serve stop
```

Repeated or concurrent `start` calls reuse the existing instance: they neither launch a duplicate nor apply [pending configuration](#active-and-pending-configuration) automatically. `stop` cancels owned jobs in every workspace, closes the local listener and reaps the managed tunnel process; it keeps the endpoint configuration and workspace registrations and never deletes cloud resources. Starting again reuses these settings but creates a new runtime instance; for job and session lifetimes, see [Calling tools and managing jobs](#calling-tools-and-managing-jobs).

`restart` checks the saved local configuration, then stops and starts under one lifecycle lock. It cancels running jobs and sessions, causes downtime, and does not roll back if startup fails. If already stopped, it starts the endpoint. A temporary run stays temporary and gets a new address. Its `--wait`, readiness and exit-code behavior match `start`; it launches with the Python environment running the command, and does not update installed software or restart external tunnels.

The supervisor is not a boot service. After a crash or a computer restart, run `start` again.

### Choosing a configuration environment

Endpoints are scoped by **KT configuration environment**, not by the current directory. The default environment is the directory named by the `KT_CONFIG_DIR` environment variable, or `~/.kohakuterrarium` when it is unset. Every subcommand accepts `--home-dir PATH` to select another environment, for example:

```powershell
kt mcp-serve status --home-dir ./another-kt-home
```

Each configuration environment has its own endpoint configuration, secret, workspace registry and background process, stored under `<environment>/mcp-serve/endpoint/`. When you need two separate endpoints (for example, different secrets for different clients), use two configuration environments with different local ports.

When the endpoint configuration is corrupt, `setup`, `start`, `status`, `url` and `rotate` refuse to continue; see [Leaked secret or corrupted endpoint record](#leaked-secret-or-corrupted-endpoint-record).

### Local readiness and public readiness

`start` returns as soon as the program of the tunnel says that it is connected; KT does not ask the address itself, because a network can keep this computer from an address that clients reach. If the program does not connect, `start` returns after about 15 seconds, and earlier if the program ends several times. It then says that the service runs on this computer but the tunnel is not connected yet; the service keeps running and keeps trying. Without `--wait` it never waits longer than 30 seconds, or 120 with a temporary address, whose name takes some seconds to become known. With `--wait`, 1–120 seconds, it waits that whole time for the connection, counted from when the server is up.

In `external` mode the way in is yours, and KT cannot see how it is. `start` opens the public address once: when this server answers there, `reachable from outside` is `yes`, otherwise `not known`. Both count as started; try the address with your MCP client. For example:

```powershell
kt mcp-serve start --wait 60
kt mcp-serve status --json
```

`start` returns 0 only when the state is `ready`. Exit code 1 can mean the local service is already running but the tunnel is not connected yet, or the management channel is unhealthy. In that case, inspect `state`, `local_ready`, `public_ready`, `tunnel_state` and `error`, rather than judging from the start command's exit code whether the process exists. Public readiness always describes the running instance, not configuration that has not taken effect yet.

Readiness-related fields in `status --json`:

| Field | Values and meaning |
| --- | --- |
| `state` | `starting`: starting up; `ready`: listening locally and the tunnel is connected, or in `external` mode listening locally; `offline`: running locally, but the tunnel is not connected; `degraded`: running, but the local management channel is unhealthy, see `management`; `failed`: startup or runtime error, see `error`; `stopped`: not running; `unresponsive`: the process still holds the instance lock, but its runtime status has not been updated for more than 30 seconds or cannot be read |
| `local_ready` / `public_ready` | Whether the local listener is ready / whether the program of the tunnel is connected. In `openai` mode the second one says whether `tunnel-client` reaches this server and OpenAI answers it. In `external` mode it is `true` when this server answers at the public address, otherwise `null`: not known |
| `tunnel_state` | In the managed modes, all but `external`: `starting`, `connecting`, `online`, `reconnecting` or `stopped`; always `external` in `external` mode |
| `public_checked_at` | Unix timestamp (seconds) of the latest look at `public_ready`. The words of `cloudflared` and `ngrok` are read all the time; the state of `tunnel-client` about every 10 seconds while it is connected, otherwise every 2 seconds or less; the address in `external` mode every 10 seconds |
| `public_origin` | The public address at present; `null` while a temporary one is not known yet, and in `openai` mode |
| `address_changed` | Only with a temporary address: whether it was replaced since the start |
| `address_shared` | Whether the page of the same KT folder has this address open too, see [One address, two programs](#one-address-two-programs) |
| `from_setup` | Whether the running instance was started with the saved setup; `false` for a temporary run beside it |
| `management` | State of the local management channel used by `workspace` commands while running; its `state` is `ready`, `busy`, `degraded`, `failed`, `stopping` or `stopped` |
| `error` | The most recent error message, never containing the secret |
| `home_dir` / `record_path` | The configuration environment / full path of the `connection.json` endpoint record |

The server gets a minute to come up, or as long as `--wait` says if that is longer. If it has not taken over the instance by then, the start command ends that process and reports an error.

### One address, two programs

The page of KT ([Use from outside](use-from-outside.md)) and `kt mcp-serve` can be set up with the same fixed address: your own domain at Cloudflare, an ngrok address or a tunnel at OpenAI. Both start all the same, and each says so as long as the other one is there: `start` and `status` here, and the page under **Settings → Phone and remote**. They look only at the same KT folder, and a change shows within a few seconds.

- **Cloudflare and OpenAI** can send each request to either of the two, so an agent may meet folders or a sign-in it does not expect, and the check of the address can fail now and then.
- **ngrok** leads the address to one of them. The other one is refused until the first one stops.

Stop the one you do not need: `kt mcp-serve stop`, or **Close** on the page. To use both at the same time, give each an address of its own.

## Registering and managing workspaces

### Register, list and remove

Workspaces can only be registered and removed locally through the CLI; clients cannot modify the registry remotely:

```powershell
kt mcp-serve workspace add myproject ./my-project
kt mcp-serve workspace list
kt mcp-serve workspace remove myproject
```

`workspace add NAME PATH` registers an existing directory. A relative path resolves against the directory the command runs in, and symlinks and Windows path case are resolved. Names must start with a letter or digit, may contain only letters, digits, `_`, `.` and `-`, are at most 64 characters, and must be unique within the configuration environment. Names are independent of directories: moving a directory does not update its registration, and the same directory can be registered under several names, each with its own runtime.

`kt mcp-serve start` also registers the folder it runs in, under the folder's name, and says so. It adds nothing when the folder is inside a registered workspace, is your home folder or is the top of a drive.

These three commands always print JSON; `--json` prints it on a single line.

### Workspace runtimes and states

Each registered workspace loads its own runtime on its first tool call and keeps it until the service stops or the workspace is removed. Clients see each workspace's `state` through `workspaces`:

| State | Meaning |
| --- | --- |
| `unloaded` | Not loaded yet; loads on the first tool call |
| `ready` | The runtime is loaded and serving calls |
| `unavailable` | The last load failed, for example because the directory was deleted; see `error`. The next call retries the load |
| `draining` | Being removed; new calls are rejected |

Workspace runtimes are independent: each has its own job list, file-read history and delegation sessions. In tool results, `instance_id` identifies that workspace runtime and `server_instance_id` identifies the endpoint instance as a whole.

### Management commands while running

While the service is stopped, `workspace` commands edit the registry directly. While it runs, `add`, `remove` and `list` are handed to the running instance through private local files and take effect immediately: a newly registered workspace appears in `workspaces` right away, and `list` shows live states. These commands are processed one at a time and are mutually exclusive with lifecycle commands such as `start` and `stop`.

When you `remove` a workspace from a running endpoint while it still has running calls, unfinished jobs or open delegation sessions, the command refuses and asks you to finish the jobs and close the sessions, or to use `--force`. `--force` cancels those calls, closes the runtime and then deletes the registration. After removal, every `job_id` and `session_id` of that workspace is invalid.

If a command reports its outcome as **unconfirmed** (`Workspace command outcome is unconfirmed`), it may or may not have been applied. Run `workspace list` to check the actual state before deciding whether to retry; never simply repeat it. If the management channel stays unhealthy, `status` shows `state` as `degraded` and the endpoint needs a stop and start; running tool calls and the HTTP service are unaffected.

## Calling tools and managing jobs

### Default tools and ordinary calls

The client first calls `workspaces` to get the registered names. Every tool except `workspaces` requires a `workspace_id` argument; a missing or unknown name returns an error asking the client to call `workspaces` first.

Without a tool configuration file, each workspace provides nine direct tools: `read`, `write`, `edit`, `multi_edit`, `glob`, `grep`, `tree`, `bash` and `python`, with the workspace directory as their default working directory.

A foreground call returns the KT Executor `job_id`, output, error, exit code and metadata, together with `workspace_id`, `instance_id` and `server_instance_id`. The `job_id` identifies one execution in that workspace; later queries, waits and cancellations use that ID with the same `workspace_id`, without rerunning the original operation.

Reading an image file returns MCP image content. Reading a PDF returns the text of each page; rendered page images are currently not returned as MCP image content.

### Background execution, queries and waiting

Passing `run_in_background: true` to `bash` / `python` immediately returns **the same KT job ID** while execution continues. These four job tools query and control those jobs:

| Tool | Behavior |
| --- | --- |
| `job_status` | Read one job; without `job_id`, list the jobs retained in that workspace and its `instance_id` |
| `job_wait` | Wait 0–60 seconds, default 10; return the current state on timeout |
| `job_cancel` | Request cancellation of an owned running direct-tool job; delegation cancellation follows the scope and waiting rules in [Supplementary input and cancellation](#supplementary-input-and-cancellation) |
| `job_promote` | Release a foreground call into the background, keeping its job ID without rerunning it |

Jobs are never promoted to the background merely because time has passed. A wait timing out, a waiting request disconnecting, or a waiting request being cancelled never cancels the owned job; use `job_cancel` explicitly to stop execution.

**Background completion does not automatically wake a ChatGPT conversation.** The client must query or wait for the result. Local delegation uses the same job tools, but delegation submissions are already asynchronous and never need `job_promote`.

### Cancellation, retries and retention

A job's outcome and the success of the MCP query are two different things. Reading or waiting for a retained record is a successful MCP call even when the job failed or was cancelled; `state`, `error` and `exit_code` describe the job outcome. Unknown jobs, invalid query arguments and foreground execution failures remain MCP errors.

For direct-tool jobs, `job_cancel` returning `cancelled: true` acknowledges a cancellation request, not completed execution or cleanup. While the tool or its cancellation cleanup is still running, `job_status` reports `state: running`; use `job_wait` to observe settlement. A tool that suppresses cancellation retains its actual success or error outcome. Delegation cancellation follows the separate scope and waiting rules below.

A `job_id` or `session_id` belongs only to the workspace runtime that created it. **Never retry an unknown or expired ID under another `workspace_id`**, and if the HTTP reply to a mutating operation is lost, do not resubmit immediately. Query with `job_status` under the same `workspace_id` first; for delegation, also check the session state, so that a lost reply is not mistaken for work that never ran.

Each workspace runtime retains at most 100 completed jobs; direct tool jobs and delegation jobs follow the same bounded retention. A normal server stop cancels owned jobs. A restart creates a new instance and removing a workspace closes its runtime; neither restores old jobs, and old IDs never match new jobs. The connection URL's identity is independent of this runtime state: an unchanged URL does not mean old jobs still exist.

## Custom direct tools and plugins

### Configuration files and path rules

Configuration comes in several distinct layers; do not treat them as the same kind of file:

| Configuration | Responsible for | How to specify |
| --- | --- | --- |
| Endpoint configuration | Secret, public origin, port, ingress mode and paths of external configuration files | Managed by `kt mcp-serve setup` |
| Workspace registry | Mapping of workspace names to directories | Managed by `kt mcp-serve workspace` |
| MCP tool configuration file | Direct tools, execution plugins and delegation target registration, applied to every workspace | `setup --config ./mcp.yaml` |
| Creature or subagent definition | A delegation target's own model, tools, plugins and runtime limits | `delegation.<alias>.config` in the MCP tool configuration |
| ngrok configuration file | ngrok's own settings | `setup --ngrok-config PATH` in managed mode |

The endpoint configuration is stored in `<environment>/mcp-serve/endpoint/connection.json` and the workspace registry in `workspaces.json` next to it; later starts reuse both. To customize direct tools, create a dedicated YAML or JSON file instead of passing an ordinary Creature configuration to `--config`.

**The MCP tool configuration file is global and must not contain a `workspace` field**; such a file is rejected. The tools, plugins and delegation targets it defines apply to every registered workspace. A relative execution-plugin `module` or delegation-target `config` resolves against **the directory containing the configuration file**; `@package/...` references use normal KT package resolution.

### Choosing tools and runtime options

Example `mcp.yaml`:

```yaml
name: KT tools
pwd_guard: warn
tools:
  - name: read
  - name: write
  - name: edit
  - name: multi_edit
  - name: glob
  - name: grep
  - name: tree
  - name: bash
    config:
      timeout: 60
      max_output: 262144
  - name: python
    config:
      timeout: 60
plugins: []
```

Save the configuration path, then restart the service to enable it:

```powershell
kt mcp-serve setup --config ./mcp.yaml
kt mcp-serve stop
kt mcp-serve start
```

Omitting `tools` enables the nine tools above. Tool names must be unique, and `type` must be `builtin` (the default). `max_output` and each tool's declared runtime options are supported: `timeout` applies to bash/Python and `env` applies to bash. Per-tool `working_dir` is rejected because each workspace's execution context supplies the directory.

The top level of the MCP tool configuration does not accept `workspace`, controller notification settings, LLM profiles, prompts, triggers, compact or AgentConfig inheritance; these fields are rejected explicitly rather than silently ignored. To have a local model perform tasks, use the delegation target configuration in the next section.

The workspace directory is the default execution location, **not a sandbox**. KT's existing read-before-write, stale-read checks, path guard and execution policies still apply. `pwd_guard` controls access to paths outside the workspace. The default `warn` allows them and says so in the result the first time a path is used; `block` always refuses; `off` performs no check.

### Execution plugins and their limits

Execution plugins for direct tools use the usual `name`, `type`, `module`, `class` and `options` entries, and support only execution-side capabilities: load/unload, dispatch, pre/post-execution hooks, runtime services and promotion to the background. Plugins are validated once when the endpoint starts, and a load failure aborts startup; each workspace then instantiates the plugins again when its runtime loads, and a failure at that point puts that workspace in the `unavailable` state. Plugins overriding LLM, Agent lifecycle, event, compact, prompt, visibility, command or termination hooks are rejected.

At runtime these plugins only have access to the working directory, name and instance ID; there is no host Agent, Controller, session persistence, model switching or subagent creation. Custom plugins must respect this contract; a plugin is trusted local code. These limits apply to the direct tool runtime and do not replace a delegation target's own plugin configuration.

## Delegating to a local Creature or subagent

This section is optional. If you only use direct tools, you need no model configuration or delegation targets.

> Delegation targets share the workspace files but use their own tool and plugin policies. The direct MCP tool allowlist does not restrict delegation; before enabling it, review the permissions and runtime limits in the target definitions. See [Access and isolation boundaries](#access-and-isolation-boundaries).

### Choosing a target type

| Type | Use it for | Conversation lifetime |
| --- | --- | --- |
| `creature` | Multi-turn continuation, or a Creature's tools, plugins and autonomous triggers | Continue with `session_id`; closed sessions cannot be continued |
| `subagent` | One-shot tasks without a parent Creature | Accepts supplementary input while running; cannot continue the same conversation after finishing; a new task creates a new subagent |

Targets are registered only from local configuration and are available in every workspace. Clients choose an alias, but cannot submit configuration paths or inline definitions, or override model and tool settings. Registering a target does not immediately create an instance or start a model.

### Registering targets and preparing models

First configure local model credentials and profiles with the ordinary KT commands, and prepare the target definitions. Creatures use the ordinary KT configuration format; the `coder` example below requires an installed `@kt-biome` package containing that definition.

Add a `delegation` field to the `mcp.yaml` above. Only the delegation part is shown; existing fields such as `tools` and `plugins` can stay:

```yaml
delegation:
  coder:
    kind: creature
    config: "@kt-biome/creatures/swe"
    description: "Implement and verify changes in the selected workspace"
  reviewer:
    kind: subagent
    config: ./reviewer.yaml
    description: "Review a concrete change and report findings"
```

Relative paths to target definitions resolve against the directory of the MCP tool configuration file. Definitions load when a delegation instance is created; a bad definition fails that job rather than silently dropping configured capabilities.

A standalone subagent's YAML/JSON file uses the ordinary subagent definition fields (see [Subagents](sub-agents.md)). Save the following as `reviewer.yaml` next to `mcp.yaml`; `llm: default` refers to a configured local KT model profile:

```yaml
name: reviewer
llm: default
system_prompt: "Review the requested change. Report concrete findings."
tools:
  - name: read
  - name: glob
  - name: grep
  - name: bash
    config:
      timeout: 60
can_modify: false
max_turns: 30
timeout: 600
plugins: []
```

A subagent's `tools` accepts tool names or ordinary tool configuration entries. Custom tools, package tools and plugins are written the same way as in ordinary KT configuration, and relative paths resolve against the definition file's directory. When `llm` is omitted, `model` can select the subagent's model; there is no parent model to inherit from. Runtime limits and sandbox policy belong in the target definition and its plugins.

If you have not saved the `mcp.yaml` path yet, run `kt mcp-serve setup --config ./mcp.yaml`. Then run `kt mcp-serve stop` and `kt mcp-serve start`, and refresh the client's tool list. Changing the target list requires a server restart; editing a referenced definition affects only newly created delegation instances, not existing ones.

### Submitting jobs and continuing sessions

Registering delegation targets adds six tools, which also require `workspace_id`:

| Tool | Use |
| --- | --- |
| `delegation_targets` | List target aliases and descriptions without starting a model |
| `delegate` | Submit `target` and `prompt`; optionally continue a Creature session with `session_id` |
| `delegation_send` | Add information to a running delegation job (by `job_id`) |
| `delegation_sessions` | List the sessions this server owns in that workspace, their busy state and current delegation job |
| `delegation_history` | Page through session activity or the current public conversation snapshot |
| `delegation_close` | Stop and close a session owned by this server, keeping readable history |

A delegation instance uses the selected workspace as its working directory, and its session belongs to that workspace's runtime, reachable only with the same `workspace_id`. A typical Creature delegation flow follows. These are MCP tool calls, not terminal commands:

1. Call `delegation_targets(workspace_id="myproject")` and choose a target alias.
2. Call `delegate(workspace_id="myproject", target="coder", prompt="Investigate the failing test")` and save the returned `job_id` and `session_id`. The former identifies this execution, the latter the conversation; submission returns before the model runs.
3. Use `job_status` / `job_wait` to get the result, or `delegation_history` to inspect activity. Waiting and retries follow the [job management rules](#calling-tools-and-managing-jobs) above; `job_promote` is not needed.
4. After the turn ends, continue with `delegate(workspace_id="myproject", target="coder", session_id=..., prompt="Apply the fix")`. Omitting `session_id` starts an independent conversation; call `delegation_close` when you no longer need the session.

Each Creature session accepts one active delegated turn at a time. A busy session rejects new work instead of queuing it. Autonomous triggered turns can also make a session busy, in which case there may be no MCP delegation job ID.

`delegation_sessions` reads the Creature's live state, including `idle`, `paused` and `stopped`, rather than inferring it from the target configuration. When a session is busy, use its history to see what it is doing.

### Supplementary input and cancellation

While a job runs, use `delegation_send` to add information to the active `job_id`. Supplementary input is not another queued delegation. For a Creature, it is buffered first and merged into the current turn after the results of the current batch of tool calls are written to the conversation, and before the next model call. Supplementary input is accepted only while the delegation job is still running; `accepted: false` in the result means it was not delivered, for example because the job has finished or is being cancelled. While handling supplementary input, KT may promote foreground tools to the background, after which the original delegated turn ends.

**The end of a Creature turn does not mean all of its background work has ended.** Autonomous activity belongs to the session history and is never reported as the result of an unrelated job. To stop execution, choose an operation according to the session state you want to keep:

| Operation | What stops | Can it be continued later? |
| --- | --- | --- |
| `job_cancel` on a running Creature delegation | Reuses KT stop: stops that Creature, its triggers and all KT-managed tools and subagents, including background work left by earlier turns; waits for cleanup and keeps history | Within the same server lifetime, continue explicitly with the original `session_id`; cancellation itself never restarts it |
| `job_cancel` on a running standalone subagent delegation | Stops only that subagent's own task scope and waits for its normal cancellation chain | One-shot subagents cannot be continued; later tasks create a new instance |
| `delegation_close` | Stops and closes the given session, keeping readable history | Closed sessions cannot be continued |
| Removing the workspace or stopping the MCP server | Cancels owned jobs and ends the lifetime of the affected sessions | Jobs and sessions are not restored automatically, and old MCP handles are no longer valid |

> Calling `job_cancel` on a **completed job** has no effect. To stop background work remaining in a Creature session, use `delegation_close`. Cancellation does not roll back file changes, and does not promise to reclaim arbitrary operating-system processes that escaped KT management.

After a Creature is cancelled, explicitly continuing the same server-owned session rebuilds its runtime from the persisted session files (see [History and session lifecycle](#history-and-session-lifecycle)). This is different from closing the session or restarting the server; do not confuse them.

### History and session lifecycle

`delegation_history(workspace_id=..., session_id=..., view="events")` shows activity; `view="conversation"` shows public messages and fully retained tool results. Both views paginate with `cursor` and `limit` (1–200), but retain and paginate differently:

| View | Limits to note |
| --- | --- |
| `events` | Keeps only the latest 2,000 events; reports eviction with `truncated` / `earliest_cursor` |
| `conversation` | Pages through a mutable snapshot; compaction or an in-progress turn may shift offsets |

Creature sessions are kept until explicitly closed, until their workspace is removed, or until the server stops; cancelling a run does not delete history needed to continue. The server does not connect to other KT processes, import arbitrary saved sessions, or automatically restore jobs or sessions after its own restart.

Creature persistence uses ordinary `.kohakutr` files under `<environment>/mcp-serve/sessions/<workspace runtime instance_id>/`. Retained files do not mean the original MCP handles are still usable: those handles are valid only for the lifetime of the current workspace runtime.

## Changing configuration and applying it

### Saving and restarting

Run `setup` again to change the endpoint configuration. When editing an existing configuration, unspecified fields keep their previous values; when creating one for the first time, unspecified optional fields use defaults. In the wizard, an empty answer keeps the displayed value, and `-` clears an optional file path. `--clear-config` and `--clear-ngrok-config` clear the respective custom file paths and restore defaults. Workspace registration is outside `setup`; see [Registering and managing workspaces](#registering-and-managing-workspaces).

**Saving configuration does not change the running instance.** New settings take effect only after stopping and starting the service again; repeating `start` just reuses the current instance and reports pending changes, without silently restarting it.

For example, to switch to a new public origin you have already prepared:

```powershell
kt mcp-serve setup --non-interactive --origin https://new-domain.example
kt mcp-serve status
kt mcp-serve url                 # running URL while the service runs; saved URL when stopped
kt mcp-serve url --configured    # explicitly get the URL the next start will use
kt mcp-serve stop
kt mcp-serve start
```

Changing the origin does not rotate the secret (use `rotate` for that; see [Leaked secret or corrupted endpoint record](#leaked-secret-or-corrupted-endpoint-record)), but after restarting you must update the connection URL in the client. Switching modes clears the previous mode's tunnel-specific settings; settings for another mode are rejected. The `openai` mode keeps no origin, so switching away from it needs `--origin` again. KT versions without these modes cannot read a saved `openai` or `cloudflare-quick` setup; switch to another mode before downgrading.

### Active and pending configuration

`status` shows `active`, `configured`, `pending_changes` and `restart_required`, without credentials. They show, respectively, the running configuration, the saved configuration, the difference between the two, and whether a restart is needed; `tools_revision` is a digest of the tool configuration's contents. Public readiness checks still describe the running instance.

At startup, the endpoint configuration and the tool configuration's contents are written together into a private `active.json` snapshot bound to the run identity. The current instance, all of its tunnel retries, and workspace runtimes loaded later all use this snapshot, never adopting pending configuration mid-run. After you edit the tool configuration file, the `tools_revision` difference appears in `pending_changes`; it takes effect after a restart.

**The snapshot does not include the contents of delegation target definitions, the ngrok configuration file, the Cloudflare credentials file, or the OpenAI key file.** Delegation target definitions are read when a delegation instance is created, so edits affect newly created instances; changes to a tunnel configuration or credentials file may affect the next tunnel retry. Status comparison does not detect those file contents.

### Concurrent edits

The wizard checks whether the configuration record changed after it was opened. If another terminal has saved new configuration, or `rotate` ran in the meantime, this save reports a conflict and asks you to reopen the wizard, without overwriting the other change. All validation precedes a single atomic save. A failed start keeps the new configuration and reports the error, without rolling back.

## Migrating from legacy per-workspace endpoints

Earlier versions kept a separate endpoint and secret per workspace, recorded in `~/.kohakuterrarium/mcp-serve/<workspace-key>/connection.json`. The new CLI neither reads nor automatically converts those records; import one explicitly with `migrate`:

```powershell
kt mcp-serve migrate --workspace ./my-project --name myproject
kt mcp-serve start
kt mcp-serve url
```

Requirements and effects:

- **The legacy service must already be stopped.** The new CLI cannot stop a process started by the old version, so stop it with the old version's `kt mcp-serve stop --workspace PATH` before upgrading. If the legacy service is still running, migration fails without changing anything. <!-- kt-docs: skip: a command of the old version -->
- **The target configuration environment must be empty**: no endpoint configuration and no registered workspaces. So only one legacy workspace can be migrated; register the others on the same endpoint with `workspace add`, and their old secrets are no longer used.
- The legacy record's origin, ingress mode, port and ngrok settings are kept. A legacy tool configuration is converted, without its `workspace` field, into `<environment>/mcp-serve/endpoint/migrated-tools.json`. The workspace is registered under the name given by `--name`.
- **Migration generates a new secret**, so the connection URL changes and must be updated in the client. The legacy record is only read; it is neither modified nor deleted.

If the legacy records are not in the default location, pass the old version's `mcp-serve` state directory with `--legacy-state-dir`.

## Troubleshooting

Supervisor and tunnel diagnostics are stored as `server.log` and `tunnel.log` under `<environment>/mcp-serve/endpoint/`. For connection problems, check `kt mcp-serve status --json` first, then the logs.

| Symptom | Checks and fixes |
| --- | --- |
| `start` returns nonzero, but the local service seems to be running | Inspect `state`, `local_ready`, `public_ready`, `tunnel_state` and `error`; distinguish "tunnel not connected yet", "management channel unhealthy" and "local startup failed". If the supervisor timed out before taking over, retry with a longer `--wait` |
| `start` succeeded, but the client cannot connect | The tunnel is connected, and the fault lies before it. Check that the client uses the full connection URL rather than the origin. In `cloudflare` mode, check that the DNS record of the hostname leads to this tunnel and that no access policy stops the client; in `external` mode, that the entry point forwards to the selected loopback port |
| Local port already in use | Find what holds it, or save another port with `setup --port`; adjust the forwarding target of an `external` entry point accordingly, then start the service. Multiple configuration environments need different ports |
| Error `Global MCP configuration must be an object without workspace` | The tool configuration file is now global; remove its `workspace` field and register the directory with `workspace add` |
| A tool call fails with `Unknown workspace` | The name is misspelled or not registered; call `workspaces` to see the registered names |
| A workspace shows `unavailable` in `workspaces` | Check its `error`: common causes are a deleted or moved directory or a plugin load failure. After fixing it, the next call reloads; if the directory moved, remove the old registration and `workspace add` it again |
| `workspace remove` fails with `Workspace is busy` | The workspace still has running calls, jobs or open sessions; finish or close them first, or use `--force` |
| Error `Workspace command outcome is unconfirmed` | The command may have been applied; run `workspace list` to confirm before deciding whether to retry, and never simply repeat it |
| Status shows `degraded`, or error `Management unavailable` | The local management channel is unhealthy; existing tool calls are unaffected, but the endpoint must be stopped and started before `workspace` commands work again |
| Configuration changes do not take effect | Check `pending_changes` and `restart_required`, then stop and start; repeating `start` does not restart. If you edited a delegation target definition or the ngrok configuration file, the status diff does not detect it |
| Added a delegation target, but the client cannot find the tools | Changing the target list requires a server restart and a refresh of the client's tool list |
| No reply after a background job finishes | Background completion does not wake the client conversation; call `job_status` or `job_wait` explicitly |
| Delegation returns busy, but there is no active MCP delegation job ID | The Creature may be running an autonomous triggered turn; check the live state in `delegation_sessions` and `delegation_history` |
| Status shows `unresponsive` | The runtime status has not been updated for more than 30 seconds, which does not necessarily mean tools have stopped; check the logs, and see [Process and tunnel recovery](#process-and-tunnel-recovery) for causes |
| Error `Invalid saved endpoint` | The endpoint record is corrupt; see [Leaked secret or corrupted endpoint record](#leaked-secret-or-corrupted-endpoint-record) |
| `rotate` fails with `MCP instance lock is busy` | The service is still running; run `stop` first. If it is already stopped, retry shortly |
| Old `job_id` / `session_id` unusable after a restart | A restart creates a new instance and does not restore old jobs or sessions; persisted files and a stable connection URL do not extend the validity of old MCP handles |

## Access and isolation boundaries

The full secret URL is a **bearer credential**, not OAuth or a ChatGPT account identity; anyone holding the URL can use the tools of every workspace registered on the endpoint. `setup` summaries, status and the JSON output of lifecycle commands hide the secret, but the human-readable ready output of `start` and `restart`, and the `url` command, display the full URL on purpose. Clients can only view registered workspaces; they cannot register or remove workspaces or change configuration remotely.

Isolation between workspaces is **runtime-state isolation, not permission isolation**. Each workspace has its own jobs, file-read history and delegation sessions, but they run in the same process under the same secret, and tools such as `bash` can reach paths outside the workspace anyway. Do not treat different workspaces as a security boundary; when you need genuinely separate access scopes, use different configuration environments (different secrets and processes) and consider operating-system-level isolation.

All authenticated clients of one workspace share its read history, jobs, and access to its delegation sessions and history. Do not treat different clients or conversations as permission boundaries.

A delegation instance uses the selected workspace as its working directory. Different conversations share the files in that directory; no worktree or filesystem isolation is created. MCP adds no extra path restriction; delegation targets' tools, plugins and autonomous triggers follow the target configuration and are **not constrained by the direct MCP tool allowlist or its policies**. Runtime limits and sandbox policies belong in the target definitions and their plugins.

An HTTPS tunnel terminates TLS at its provider; do not assume the provider cannot see plaintext.

### Leaked secret or corrupted endpoint record

If the secret has leaked, or you want to replace it routinely, stop the service and generate a new secret with `rotate`:

```powershell
kt mcp-serve stop
kt mcp-serve rotate
kt mcp-serve start
kt mcp-serve url
```

`rotate` replaces the endpoint secret of the current configuration environment, so it applies to every workspace on that endpoint at once; the origin, ingress mode, port, configuration file paths and workspace registrations stay unchanged, and other configuration environments are unaffected. It runs only while the service is stopped and never stops the service for you: if the instance is still running, it fails with `MCP instance lock is busy` and changes nothing. There is no confirmation prompt, and the service remains stopped afterwards. Rotation requires only a valid saved endpoint record; dependencies such as ngrok or the tool configuration do not need to be available.

Neither the normal nor the `--json` output of `rotate` contains the secret or the connection URL; use `url` to get the new URL and update every client. After the next start, the old URL no longer authenticates. Run the commands above one at a time and confirm that `stop` and `rotate` succeed before continuing. With a non-default configuration environment, pass the same `--home-dir` to each command.

`setup` still never replaces the secret. If a `setup` wizard was already open before the rotation, saving it reports a configuration conflict; run `setup` again.

When the endpoint record is corrupt, `rotate`, `setup` and the other lifecycle commands fail with `Invalid saved endpoint; restore it explicitly`. In that case, regenerate the endpoint as follows:

1. Run `kt mcp-serve stop`. You must stop the service before moving the record. This command still stops a running instance but may report an error at the end, which you can ignore.
2. Move `<environment>/mcp-serve/endpoint/connection.json` out of its directory as a backup. Leave `workspaces.json` next to it in place; workspace registrations are kept.
3. Run `kt mcp-serve setup` again. This counts as a first-time setup: provide the origin, mode, port, `--config` and other settings again. Saving generates a new secret.
4. Run `kt mcp-serve start`, and replace the old URL with the new one in the client.

If you have an intact backup, you can instead overwrite `connection.json` with it after stopping the service, which keeps the original secret and URL. If the secret in the backup may have leaked, run `rotate` immediately after restoring. If the workspace registry itself is corrupt, commands fail with `Invalid workspace registry`; move `workspaces.json` aside the same way and register the workspaces again with `workspace add`.

## Advanced reference

### Command options and non-interactive use

Configuration options belong to **`setup`**, not `start`:

| Command | Main options |
| --- | --- |
| `setup` | `--mode`, `--origin`, `--port`, `--config`, `--ngrok-bin`, `--ngrok-config`, `--cloudflared-bin`, `--cloudflare-tunnel-id`, `--cloudflare-credentials`, `--tunnel-client-bin`, `--openai-tunnel-id`, `--openai-key-file`, `--probe-proxy`, `--clear-probe-proxy`, `--clear-config`, `--clear-ngrok-config`, `--non-interactive` |
| `start` / `restart` | `--wait`, which only controls the startup wait; `start` also `--temporary`. Configuration options are not accepted |
| `url` | `--configured`, to get the URL the next start will use. In `openai` mode it names the tunnel to choose instead |
| `rotate` | No dedicated options; replaces the secret while the service is stopped, keeping other settings |
| `workspace add NAME PATH` / `workspace list` / `workspace remove NAME` | `remove` accepts `--force` |
| `migrate` | `--workspace PATH` and `--name NAME` (both required), `--legacy-state-dir PATH` |
| All subcommands | `--home-dir PATH`, selecting the configuration environment; defaults to `KT_CONFIG_DIR` or `~/.kohakuterrarium` |
| All subcommands except `url` | `--json`, JSON output without the MCP secret |

Without saved configuration, `start` uses a temporary address. Scripts can choose an ingress mode explicitly; the following two lines are alternatives, not steps to run in sequence:

```powershell
kt mcp-serve setup --non-interactive --mode ngrok --origin https://your-fixed-domain.example
kt mcp-serve setup --non-interactive --mode external --origin https://your-domain.example
```

Non-TTY input, `--non-interactive` or `--json` disables all `setup` prompts; missing required options produce a nonzero exit code. In interactive mode, command-line options prefill the wizard.

Exit codes:

| Exit code | When |
| --- | --- |
| 0 | The command succeeded; for `start` and `restart`, the state is `ready`: the server runs and the tunnel is connected, or in `external` mode the server runs. An interactive `setup` answered "no" at the confirmation prompt also returns 0 |
| 1 | `start` or `restart` ended before reaching `ready` (the local service may already be running); a configuration, dependency, lock or process error, such as no saved configuration, another lifecycle command still running, `stop` failing to stop the instance within 20 seconds, `rotate` run on a running endpoint, or a `workspace` command refused or left unconfirmed; an interactive `setup` interrupted by Ctrl+C or EOF |
| 2 | Invalid command-line arguments |

With `--json`, a failing command prints `{"error": "..."}`.

Before saving, the origin and local dependencies are validated: the tool configuration is parsed, the selected managed executable must be found, an explicitly specified ngrok configuration file must be readable, Cloudflare credentials must match the tunnel UUID, and the OpenAI key file must hold one key as plain text. ngrok validates its configuration file contents when it starts; the local port is checked at startup.

### Process and tunnel recovery

The background supervisor holds an operating-system file lock per configuration environment; a stale PID alone never establishes ownership. Stop requests and `workspace` management commands carry the current run identity in private local files, not through a remote management endpoint; an old request cannot act on a newer instance. Management command outcomes are acknowledged locally, and an unconfirmed command is never replayed automatically.

A public outage never triggers a random-domain fallback or creates a new tool instance. Only a temporary address is replaced by another one when its `cloudflared` ends; jobs and sessions go on. When a managed tunnel exits, it is retried with bounded 1–30 second backoff; a still-running tunnel handles its own network reconnects. The supervisor periodically rechecks the public instance identity without downloading job contents.

The ngrok child does not inherit HTTP proxy environment variables; cloudflared keeps them but does not inherit conflicting tunnel token or credentials environment variables; `tunnel-client` keeps proxies for the way to OpenAI, but no keys, targets or listeners from the environment. The system proxy is not changed. An ownership pipe lets the tunnel guardian reap its child if the supervisor exits unexpectedly.

On Windows, readers briefly holding a file can delay atomic updates of the status file. Such diagnostic write failures do not stop tool execution; when the runtime status has not been updated for more than 30 seconds it is shown as `unresponsive`, and a still-held ownership lock prevents a duplicate launch.

### Delegation runtime and team collaboration scope

Creatures use KT headless I/O while keeping named outputs and triggers. Terrarium recipes are not delegation targets: correlating, completing and cancelling team tasks requires a separate collaboration protocol; hosting Creatures in a Terrarium internally does not provide those team-level semantics.

### Embedding the ASGI app

`api.mcp_tools.create_app(config, secret=..., port=..., public_origin=...)` returns an ASGI app in one of two modes:

- **Registered workspace mode**: pass a global tool configuration without `workspace` (`GlobalToolsConfig`) and `registry=WorkspaceRegistry(...)`, optionally with `base_dir`. It behaves like `kt mcp-serve`: it provides the `workspaces` tool, and the other tools require `workspace_id`.
- **Fixed workspace mode**: pass an `MCPToolsConfig` bound to a `workspace`, without `registry` or `base_dir`. It serves that single directory, provides no `workspaces` tool, and its tools do not accept `workspace_id`.

Run its lifespan and **disable host access logs**. All requests, including discovery, require the exact secret path, or the path `/mcp` with the secret in the header `KT-MCP-Secret`. The SDK sees a redacted path and enforces allowed Host/Origin values. Do not mount an unguarded copy, and do not publish the Studio management API alongside it.

## See also

- [MCP client configuration](mcp.md): connect external MCP tools to a Creature.
- [Creature configuration](creatures.md): define targets for local delegation.
- [Subagents](sub-agents.md): subagent capabilities and configuration.
- [Reverse-proxy deployment](deployment-reverse-proxy.md): maintain an external HTTPS entry point.
