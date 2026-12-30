# `api.machines`: whether other machines may join

The switch on the page Settings → Machines. It opens and closes the laboratory's `Door` while
the server runs; sessions of this computer are not touched.

| Part | What it does |
|---|---|
| `choice.py` | `Choice`: on or off, the place, the port, an address of the user; kept in `machines.json` of the config folder |
| `joining.py` | `Joining`: makes the door what the choice says, looks every half minute whether the address is still this computer's, and tries again what did not open |
| `former_address.py` | `FormerAddress`: where machines joined before the address changed, kept in `machines_address.json`; the page says it beside those that left by then |
| `workers.py` | whether there is a machine to speak of: one may join, or one is away |
| `hosts.py` | `Hosts`: the laboratory of the account that a token or a paired machine belongs to |
| `home_door.py` | where machines of the home network come in with the pass code; the name of a paired one is not given to them |
| `paired/` | machines with a key of their own: `store.py` keeps the public keys in `remote-access/machines.json`, and for each name of a removed machine the key that gets it back, `paired.py` lets one in that proves its key and ends what a removed one has open, and tells whether its computer also knows the pass code (`HostEngine.knows_code`). They come in at the entrance of `api/remote_access/machines/` |
| `by_ssh/` | servers reached with the user's SSH (`machines/by_ssh/`): `desk.py` pairs them without a number to compare and gives their lines to the entrance for paired machines, `routes.py` is `/api/lab/ssh`, for administrators |
| `routes.py` | `/api/lab/joining`: the state for whoever runs KT, the change and the pass code for administrators. `/api/lab/joined`: this computer as a machine of other hosts (`machines/joined/`) |

`Joining` writes `lab_mode`, `lab_bind`, `lab_token` and `lab_door` of the app state, which the
rest of the server reads. A server started with `--mode lab-host` keeps what its flags say:
`Joining.given` is true, and a change is answered with 409 `given_at_start`.

Every change raises `Joining.version`; pages hear it as the change `joining` of `/ws/changes`.
