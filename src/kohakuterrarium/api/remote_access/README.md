# `api.remote_access`: use KT from other devices

A switch at the computer opens a second port, the **entrance**, and leads one address to
it: the home network, or a tunnel. A device is allowed once by QR code and number.
Closed by default, and never opened by a restart.

```
device --> address --> entrance (own port) --> gate --> the app object, called directly
```

| Part | What it does |
|---|---|
| `manager.py` | `RemoteAccess`: opens one way, checks it, watches it, closes tunnel first and entrance second |
| `entrance/gate.py` | every request: right address, paired device, own page, not reserved; then the app |
| `entrance/reserved.py` | the one table of what only the computer may do |
| `entrance/listener.py` | the socket; when it stops, the way closes |
| `entrance/connections.py` | what a device has open, so removing it ends that |
| `pairing/` | code, number and answer (`desk.py`), stored devices (`devices.py`), the page an unpaired device gets |
| `check/outside.py` | KT asks its own address unpaired; the gate signs its refusal |
| `ways/` | how an address leads to the entrance: `home.py`, `cloudflare/`, `ngrok.py`, listed in `all.py`; `tunneled.py` is what the tunnels share, `download.py` gets a way's program after the user agreed |
| `ways/setup/` | what a fixed address needs once: log in and choose a name, or paste a key |
| `serving/tunnel/` (outside this package) | the tunnel programs: fingerprints, start, end with KT |
| `routes.py` | `/api/remote-access`, answered at the computer only |
| `control.py` | the same routes for `kt serve tunnel`, signed with a key file in the config folder |

## Rules the code keeps

- KT's own port is never given to a tunnel. A way receives a running `Listener`.
- The gate never looks at where a connection comes from: a tunnel program runs on this
  computer, so everybody looks local. KT sees a paired device as *not* local.
- Without a paired device every answer is 401 and the app is not called.
- An address is shown as a QR code only after the outside check was refused by the gate.
  The check runs again after every new connection and every 30 minutes. If it gets in, the
  way is closed.
- A tunnel program ends when KT does, also when KT crashes: `serving/tunnel/owner.py` holds
  a pipe to KT and, on Windows, a job object. It gets a short list of environment names.
- A downloaded program is started only when its fingerprint is the one in `release.py`.
- A user's key or login is never returned by a route, put on a command line or logged.
  An existing DNS entry at Cloudflare is never replaced.
- A device secret is stored as a hash and is removed from the request before KT sees it.

A newer cloudflared: change version, sizes and fingerprints in
`serving/tunnel/cloudflared/release.py` together. `gh api
repos/cloudflare/cloudflared/releases/latest` lists the fingerprints of the files; the
release notes list those of the macOS programs.

`tests/unit/api/remote_access/test_every_route.py` walks every HTTP route and socket of the
app. A new route that changes something must be named there as usual or be in `reserved.py`.

The table guards the page and the API. It does not limit a terminal, which is allowed.
