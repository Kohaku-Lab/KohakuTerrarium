# `api.remote_access`: use KT from outside

A switch at the computer opens a second port, the **entrance**, and leads an address to it: the
home network, or a tunnel. Three **audiences** come in there, each opened and closed by itself:
the user's own devices, allowed once by QR code and number, get all of KT; agents such as
ChatGPT, allowed once by a number or let in by a key, get tools and nothing of KT; machines of
another network, allowed once by code and number, get a line of the laboratory and nothing else.
Closed by default. An audience can use several ways side by side, each opened and closed by itself.
A restart opens every way that was opened and not closed since (`Way.reopens`): the home network
and the fixed addresses.

```
device  --> address --> entrance (own port) --> machines' door --> agents' door --> gate --> the app object
agent   --> address --> entrance (own port) --> machines' door --> agents' door --> sign-in, or the tools
machine --> address --> entrance (own port) --> machines' door --> pairing, or its line
```

| Part | What it does |
|---|---|
| `manager.py` | `RemoteAccess`: brings an audience in through an opening and takes it out; two audiences with the same way share one |
| `opening.py` | one address: opened, watched, closed (tunnel first, entrance second), and a lost fixed one opened again |
| `shared_address.py` | whether the page has a fixed address open, for `kt mcp-serve`, which can have the same one |
| `audience.py` | what an audience does when its address opens and closes, and the ways it uses; `Devices` is the one of phones |
| `agents/` | the other audience: `agents.py` (all of it together), `door.py` (in front of the gate), `desk.py` (who waits), `store.py` (who was allowed), `routes.py` |
| `machines/` | the third audience: `machines.py` (all of it together), `door.py` (in front of the agents' door), `line.py` (a socket as a connection of the laboratory); who was allowed is in `api/machines/paired/` |
| `agents/signin/` | KT as an OAuth server: the steps (`provider.py`, `app.py`), which programs there are (`clients.py`), the page with the number |
| `agents/tools/` | what agents use: the tools of `kt mcp-serve` in this server (`workshop.py`), the shared list of folders, a screen, KT as a manager |
| `remembered.py` | the ways that were opened and not closed, for the next start; `way`, the last one, is what 3.0.0 reads |
| `entrance/gate.py` | every request: right address, paired device, own page; then the app |
| `entrance/listener.py` | the socket; when it stops, the way closes |
| `entrance/connections.py` | what a device has open, so removing it ends that |
| `pairing/` | code, number and answer (`desk.py`), the desks of the accounts and the tickets for another address (`desks.py`), stored devices with their owner (`devices.py`), the page an unpaired device gets, a small JSON body (`body.py`), a code as a picture (`qr.py`) |
| `pages/` | pages of other websites on KT's own port: which are foreign (`rule.py`), what they get (`gate.py`), their code (`desk.py`) and link (`link.py`), all of it together (`pages.py`) |
| `ways/` | how an address leads to the entrance: `home.py`, `cloudflare/`, `ngrok.py`, listed in `all.py`; `tunneled.py` is what the tunnels share, `download.py` gets a way's program after the user agreed |
| `ways/setup/` | what a fixed address needs once: log in and choose a name, or paste a key |
| `hosting/tunnel/` (outside this package) | the tunnel programs: fingerprints, start, end with KT |
| `routes.py` | `/api/remote-access`, for whoever runs this KT (`require_operator`), from anywhere |
| `own_phones.py` | `/api/remote-access/mine`, for an account that does not run this KT: its own phones and nothing else |
| `control.py` | the same routes for `kt serve tunnel`, signed with a key file in the config folder, from this computer only |

## Rules the code keeps

- KT's own port is never given to a tunnel. A way receives a running `Listener`.
- The gate never looks at where a connection comes from: a tunnel program runs on this
  computer, so everybody looks local. KT sees a paired device as *not* local.
- Every address has its own listener, gate, address check and secret of a device. Who waits, a
  ticket and a sign-in are worth nothing at another address (`at` in `pairing/desk.py`).
- A paired device takes another open address along: `POST /self/elsewhere` gives a ticket for that
  address, good once and for five minutes, and `/pair/elsewhere` there turns it into a secret of its
  own (`Device.elsewhere`). It stays one device, and removing it ends all of them.
- An address proves that it is the computer before the Android app uses its login there:
  `/pair/proof` answers a number of the app with an HMAC over number and address
  (`Address.proof`), by the hash of the login the device has there or of its ticket.
- A status names every address in `openings`; `way`, `state` and `address` beside it speak of one,
  an open one first, for the pages of 3.0.0. A close without a way closes all of that audience.
- A paired device reaches every route. Allowing a new device is the one thing its route keeps
  for the computer.
- Without a paired device every answer is 401 and the app is not called, but for the three paths
  of `kt-link` (`auth/gates/link_paths.py`), where KT looks at the invitation or key of an agent
  itself; such a request ends with the address it came to. Only the answer at `/healthz`, which says nothing but that, can be read by a page of
  another address.
- When an address closes, the open pages hear it before the tunnel ends: 1001 when it opens
  again by itself, 4410 when somebody has to open it. From then on the gate answers 503.
- KT never asks its own address whether it works: a proxy, a name service or a router can keep
  this computer from an address that every phone reaches. Who knows decides (`Line.is_connected`):
  the home network's address is open while the entrance listens, a tunnel's while its program says
  that it is connected, and a request that comes in through the address proves it. Without a
  connection the state is "waiting", with no code, until it is back; paired devices and the
  pairing of a new one are never held up by it.
- The first QR code of a temporary address waits until the servers of its new name know it
  (`hosting/tunnel/names.py`), because whoever asks too early is told "no such name" for a minute.
  After 40 seconds it comes in any case. The names of the other ways exist already.
- That a stranger gets nowhere is proven by the tests (`test_every_route.py`,
  `tests/helpers/network/stranger.py`), never tried at the user.
- A tunnel program ends when KT does, also when KT crashes: `hosting/tunnel/owner.py` holds
  a pipe to KT and, on Windows, a job object. It gets a short list of environment names.
- A downloaded program is started only when its fingerprint is the one in `release.py`.
- A user's key or login is never returned by a route, put on a command line or logged.
  An existing DNS entry at Cloudflare is never replaced.
- The mark of a paired device is a key of the ASGI scope that only the gate sets. No header,
  cookie or query of a request to KT's own port is read as one.
- A page of another website gets nothing of a KT without a login but the two pairing steps,
  `/healthz` and what `kt-link` calls. Its code is shown at the KT first; without one, no request of a website leads to
  a question. The check stands just inside CORS, so the page can read why it was refused, and
  CORS itself allows no credentials.
- A page's key counts only from the origin it was given to, and only as `X-KT-Page-Key`; its
  socket tickets only from that page. Keys of pages and devices do not stand in for each other.
- Pages do not depend on an address being open: closing it leaves them connected.
- One server at a time has a fixed address open: a lock file per way in `remote-access/`.
  `kt mcp-serve` is not held back by it: each side looks at the other's lock and address
  every few seconds and names the other one while both are there (`stop_other` of a way).
- The home network has such a lock too: a start leaves its port to the server that has it. Opened
  by hand, it opens beside that one on another port.
- A device secret is stored as a hash and is removed from the request before KT sees it.
- Nothing but removing a device ends its pairing. A new secret for an address it can use already
  leaves the one before good until the new one is used (`Device.earlier`): the answer with the new
  one may be lost or overtaken. While the list cannot be read or makes no sense, the last one
  holds (`SharedList`); a damaged file is kept beside it before it is written over.
- Each page brings the cookie of the device again. Safari keeps a cookie for seven days only when
  it came with a request of the page that another IP address answered than the page itself, as
  happens behind Cloudflare; one that came with the page has its full time.
- Cookies do not know ports. At an address without TLS a device gets its cookie under two names:
  `kt_device_<id>`, so that two KTs of one computer leave each other in, and `kt_device`, the only
  one that an Android app or a KT of an earlier version reads.
- A device that was allowed may bring its ticket again until it came in once, and gets another
  secret each time (`PairingRequest.device_id`): the answer may be lost.
- The home network has one port for good, `port` in `home.json`, which each start tries first and
  waits three seconds for. While another program keeps it, the entrance is at `spare`, which stays
  the same too, and only until the next start.
- Before the address is known, a request is answered with 503: a page that hears 401 takes its
  device for a stranger.
- The agents' door answers its own few paths (`agents/paths.py`) and only while agents are an
  audience of that address; everything else is the gate's. A token or key of an agent opens no
  route of KT. While an address is open for agents only, a paired device is a stranger there.
- The machines' door answers three paths (`laboratory/pairing/address.py`) and only while machines
  are an audience of that address. It refuses requests with an `Origin`, which only a browser sends,
  and the pass code of the laboratory. While an address is open for machines only, a paired device
  is a stranger there, and `/hand/` and the pairing page are not there.
- A machine is known by the public half of its key; the host signs first (`laboratory/README.md`,
  "Paired machines"). A removed one loses its line at once, on every server of the folder
  within three seconds.
- Who may let a device, page or agent in (`rules.py`, `may_answer`): somebody at the computer, a
  paired device or page, whoever has the host token, or an administrator who signed in, each only if they may use the switch.
  Everybody else with an account lets in phones of their own (`own_phones.py`,
  `/api/remote-access/mine`): the code and the question are theirs, so the phone is, and it
  is removed with the account. A device is no proof of an account; it logs in besides.
- An agent is allowed once, for one address. A stranger can make a question appear in
  the list; it comes forward by itself only while the user expects an agent. No more than ten
  wait, and the bodies of their requests are short.
- The question names the site the browser goes back to, which nobody can make up, beside the name
  the program gave itself. A program with an identity at an https address (a Client ID Metadata
  Document) is read from the internet only, never from the user's network.
- Access tokens last an hour and are stored as hashes. A refresh token stays good until the
  tokens made from it are used, so a lost answer shuts nobody out. A key is stored as it is,
  because the page shows its address again.
- An agent starts with files and commands. A screen and managing KT are switched on for each one
  at the page; the tools check that at every call.
- The tools live while agents are an audience, also while a lost address is opened again.
- OpenAI's tunnel (`ways/openai.py`) has no public address and serves agents only. Its one agent
  gets its row when the user presses Open, and proves itself by a header; removing it closes
  the way.
- The desktop app answers through a proxy of the user under each name that was let in with one click
  (`set_public`, `api/auth/gates/let_in_names.py`); `let_in` holds what is open under it.
- Behind Cloudflare Access only `/agents/*` and `/.well-known/*` have to be public, and `/api/link/*`
  for `kt-link`.

A newer cloudflared: change version, sizes and fingerprints in
`hosting/tunnel/cloudflared/release.py` together. `gh api
repos/cloudflare/cloudflared/releases/latest` lists the fingerprints of the files; the
release notes list those of the macOS programs.

`tests/unit/api/remote_access/test_every_route.py` walks every HTTP route and socket of the
app, as an unpaired device (nothing answers) and as a paired one (everything does).
