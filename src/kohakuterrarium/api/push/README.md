# api/push/

Notifications for a phone or browser on which no page of KT is open (Web Push). Nothing runs, and no
push service hears of this KT, before somebody switched a device on.

| Module | What it is |
|---|---|
| `push.py` | `Push`, one per server at `app.state.push`: keys, devices, open pages, one watch per account |
| `routes.py` | `/api/push`: the public key, switch a device on or off, try it |
| `watch.py` | `AccountWatch`: follows the sessions of an account, tells its devices, takes back what is over |
| `items.py` | What can be told: a question that waits, a turn that a person asked for and that has ended, a result of a Gems |
| `pages.py` | Where the user is: each open page says over `/ws/changes` whether it is in front, and what it shows |
| `notices.py` | The messages, in the words of the device |
| `proofs.py` | What let a device in, and whether it still would |
| `devices.py`, `keys.py`, `told.py` | The files in `<config>/push/`: devices, the key pair, what was told |
| `sender.py`, `crypt.py` | One request to a push service; the standards for it (RFC 8030, 8188, 8291, 8292) |

What waits is read from the list of open sessions, the one the pages show, so an id is the same
everywhere. It is read at news of a session and every 30 seconds, and with it the unopened results of the Gems.

- **A question** is told at once, **an ended turn** after 2 seconds of rest, and not when its user stopped it.
- **A result of a Gems** is told when its time to ring has come (`ringing` in `studio/gems/view.py`), and is over once
  it was opened. One notification stands for all unopened ones of a Gems.
- A device whose page is in front is told nothing: the page does that. While somebody has the session before them on
  another device, a question is held back and an ended turn is no news.
- When it is over, each device that was told gets a message that takes the notification away. Safari ends a
  subscription after messages that show nothing, so there a quiet "Already done" takes its place until KT is opened.
- Before each message the proof of the device is asked again: a login that ended, a removed pairing or another host
  token ends it. So does a push service that no longer knows it (404, 410).
- A browser that gets another subscription names its old id with the new one (`was`); the old one ends with that, and
  one that was switched off stays off.
- Pages say where the user is only once they are asked, so a page without this loads nothing for it.
- An endpoint is asked only at an address of the internet (`api/internet_only.py`).

`public/notices-sw.js` receives, and renews the subscription when the browser changes it (`pushsubscriptionchange`), with
what the page left it in the cache `/kt-push-renewal`; `src/features/attention/push/` in the frontend subscribes.
