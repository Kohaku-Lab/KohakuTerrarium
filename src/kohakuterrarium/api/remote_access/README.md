# `api.remote_access`: use KT from other devices

A switch at the computer opens a second port, the **entrance**, and leads one address to
it: the home network, or a tunnel. A device is allowed once by QR code and number.
Closed by default. A restart opens only a fixed address (`Way.reopens`) that was open.

```
device --> address --> entrance (own port) --> gate --> the app object, called directly
```

| Part | What it does |
|---|---|
| `manager.py` | `RemoteAccess`: opens one way, checks it, watches it, closes tunnel first and entrance second, opens a lost fixed address again |
| `remembered.py` | the fixed address that was open, for the next start |
| `caller.py` | whether somebody at this computer asks |
| `entrance/gate.py` | every request: right address, paired device, own page; then the app |
| `entrance/listener.py` | the socket; when it stops, the way closes |
| `entrance/connections.py` | what a device has open, so removing it ends that |
| `pairing/` | code, number and answer (`desk.py`), stored devices (`devices.py`), the page an unpaired device gets, a small JSON body (`body.py`), a code as a picture (`qr.py`) |
| `pages/` | pages of other websites on KT's own port: which are foreign (`rule.py`), what they get (`gate.py`), their code (`desk.py`) and link (`link.py`), all of it together (`pages.py`) |
| `check/outside.py` | KT asks its own address unpaired; the gate signs its refusal |
| `ways/` | how an address leads to the entrance: `home.py`, `cloudflare/`, `ngrok.py`, listed in `all.py`; `tunneled.py` is what the tunnels share, `download.py` gets a way's program after the user agreed |
| `ways/setup/` | what a fixed address needs once: log in and choose a name, or paste a key |
| `serving/tunnel/` (outside this package) | the tunnel programs: fingerprints, start, end with KT |
| `routes.py` | `/api/remote-access`, for whoever runs this KT (`require_operator`), from anywhere |
| `control.py` | the same routes for `kt serve tunnel`, signed with a key file in the config folder, from this computer only |

## Rules the code keeps

- KT's own port is never given to a tunnel. A way receives a running `Listener`.
- The gate never looks at where a connection comes from: a tunnel program runs on this
  computer, so everybody looks local. KT sees a paired device as *not* local.
- A paired device reaches every route. Allowing a new device is the one thing its route keeps
  for the computer.
- Without a paired device every answer is 401 and the app is not called.
- When an address closes, the open pages hear it before the tunnel ends: 1001 when it opens
  again by itself, 4410 when somebody has to open it. From then on the gate answers 503.
- An address is shown as a QR code only after the outside check was refused by the gate.
  The check runs again after every new connection and every 30 minutes. If it gets in, the
  way is closed.
- A tunnel program ends when KT does, also when KT crashes: `serving/tunnel/owner.py` holds
  a pipe to KT and, on Windows, a job object. It gets a short list of environment names.
- A downloaded program is started only when its fingerprint is the one in `release.py`.
- A user's key or login is never returned by a route, put on a command line or logged.
  An existing DNS entry at Cloudflare is never replaced.
- The mark of a paired device is a key of the ASGI scope that only the gate sets. No header,
  cookie or query of a request to KT's own port is read as one.
- A page of another website gets nothing of a KT without a login but the two pairing steps and
  `/healthz`. Its code is shown at the KT first; without one, no request of a website leads to
  a question. The check stands just inside CORS, so the page can read why it was refused, and
  CORS itself allows no credentials.
- A page's key counts only from the origin it was given to, and only as `X-KT-Page-Key`; its
  socket tickets only from that page. Keys of pages and devices do not stand in for each other.
- Pages do not depend on an address being open: closing it leaves them connected.
- One server at a time has a fixed address open: a lock file per way in `remote-access/`.
- A device secret is stored as a hash and is removed from the request before KT sees it.

A newer cloudflared: change version, sizes and fingerprints in
`serving/tunnel/cloudflared/release.py` together. `gh api
repos/cloudflare/cloudflared/releases/latest` lists the fingerprints of the files; the
release notes list those of the macOS programs.

`tests/unit/api/remote_access/test_every_route.py` walks every HTTP route and socket of the
app, as an unpaired device (nothing answers) and as a paired one (everything does).
