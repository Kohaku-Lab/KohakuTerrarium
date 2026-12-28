# api/push/

Notifications for a phone or browser on which no page of KT is open (Web Push). Before somebody switched a
device on, no push service hears of this KT, and all that runs is a look at `devices.json` every 30 seconds.

| Module | What it is |
|---|---|
| `push.py` | `Push`, one per server at `app.state.push`: keys, devices, open pages, one watch per account |
| `routes.py` | `/api/push`: the public key, switch a device on or off, try it |
| `watch.py` | `AccountWatch`: follows the sessions of an account, tells its devices, takes back what is over |
| `items.py` | What can be told: a question that waits, a turn that a person asked for and that has ended, a result of a Gems, a copy that another account gave |
| `at_a_glance.py` | `GET /api/push/now`: the same items in short, for the widget of a phone |
| `in_app.py` | A device without a push service: the Android app this KT runs in (`app:`), handed over in the process |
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
- **A copy that somebody gave** (`api/given/inbox.py`) is told after 5 seconds and is over once the account has seen it.
  It needs no node of the account: it is also read while that sleeps, starts or never ran.
- **A turn that goes on** (`works`) is told after 20 seconds, only to a device that asked for it and is not in KT, and
  again each time KT is left. Its message has the `tag` of the end of that turn, which takes its place.
- A device that `answers` (the Android app) gets the options of a question too and where its answer goes: the route
  `.../questions/{question}/answer`, which knows the one that came first. An approval, work that is handed in and a
  stopped Drive have none: they are decided in KT.
- A device whose page is in front is told nothing: the page does that. While somebody has the session before them on
  another device, a question is held back and an ended turn is no news.
- That a device was told something is written down as soon as the push service has accepted it. A KT that ends before
  that has the next one tell it, perhaps once more; a message with the same `id` takes the place of the one before,
  without a sound (`tag` and `silent` in a browser, `setOnlyAlertOnce` in the Android app).
- When it is over, each device that was told gets a message that takes the notification away. Safari ends a
  subscription after messages that show nothing, so there a quiet "Already done" takes its place until KT is opened.
- Before each message the proof of the device is asked again: a login that ended, a removed pairing or another host
  token ends it. So does a push service that no longer knows it (404, 410).
- A browser that gets another subscription names its old id with the new one (`was`); the old one ends with that, and
  one that was switched off stays off.
- While the node process of an account sleeps, only the files of its sessions are read, and only as long as something
  that was told still stands. That does not wake it. While the process starts, nothing is read: what is known of its
  sessions is then what the process before it said.
- Pages say where the user is only once they are asked, so a page without this loads nothing for it.
- An endpoint is asked only at an address of the internet (`api/internet_only.py`).

`public/notices-sw.js` receives, and renews the subscription when the browser changes it (`pushsubscriptionchange`), with
what the page left it in the cache `/kt-push-renewal`; `src/features/attention/push/` in the frontend subscribes.

## What is old

What was there when the watch of an account began is no news: a turn that had ended by then, and a question that waited at
the first look. While the node process is not up, that look is into the session files; what comes with the start of the
process is told.

## Several servers of one KT

They share the devices and the key: each looks after every device whose page would get in at that server, also one
that another server switched on, and forgets only devices it let in itself.

Each thing is looked after by one server, which tells it and takes it back: the one its session runs in; for a session
that only lies in its file, the one that already looked after it. In `told/<account>-<session folder>/` each server
writes one file and holds a lock beside it while it runs.

- A server leaves alone what is in the file of another that runs. What nobody has and only a session file says, it
  tells after 5 seconds, so that the server of that session comes first.
- A session that begins to run here brings what the other one told of it, so that it is not told again.
- The file of a server that ended goes to the first one that finds its lock free.
- An ended turn that is read on a page of one server is over for the others too.
- A tap opens the server that switched the device on (`PushDevice.server`). It knows a session of another one only by its
  file: an ended turn opens in History, a question where it can be answered once the session runs in no other server.
- Where the user is, a server knows only of its own pages.
