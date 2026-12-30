# platform/ws/

How a page stays in touch with its server. Every socket is opened by `openSocket` (`wsUrl.js`), which knows the
host and the login; everything else is one of these:

| Socket                           | Opened by                                        | Closed by                        | While the page is hidden | After a gap                              |
| -------------------------------- | ------------------------------------------------ | -------------------------------- | ------------------------ | ---------------------------------------- |
| `/ws/changes`                    | the first list that is shown (`serverChanges/`)  | the last one                     | what waits, if shown     | asks only for lists with another stamp   |
| chat of a creature               | its chat store                                   | its last view                    | stays                    | reads the history, then sends what waits |
| `/ws/runtime/graph`              | the first graph (`features/graph/store/live.js`) | the last one                     | closed                   | begins with a snapshot                   |
| `/ws/page`                       | a Gem, a Symbiont or a guide (`pointing/`)       | when there is none               | stays                    | tells again where the user is            |
| `/ws/extensions/owner`           | the first extension that listens                 | the last one                     | stays                    | each extension reads its state           |
| `/ws/logs`, session events       | the open view                                    | the view                         | stays                    | logs come whole, events go on            |
| screen, terminal, builds, update | what the user opened                             | the view, or the end of the work | stays                    | its view says so                         |

- **Lists** never have a timer of their own. `createChangePoller(kind, read, beat)` reads once, then when the server
  says that `kind` changed, and every 5 minutes. Only without the feed it asks on its beat, after a minute every
  15 seconds. `useServerChanged` is the same for a form that reads its values itself, and leaves alone what the user is
  typing. What a view shows of one creature has kinds of its own (`modulesKind`, `triggersKind`, `memoryKind` in
  `poller.js`). A view that reads from the server and follows nothing is a fault; a new list needs a kind in
  `api/ws/changes.py`. On opening, a list is read at once and once more when the server begins to watch it, for what
  changed between the two. The conversation of an open sub-agent is asked for every 1.5 s while it runs, and comes only
  when it is another one (`api/unchanged.py`); a lesson and texts that wait for a machine have a beat of their own.
- **What a module keeps** of the server's tables beyond the component that asked (model lists of the providers, saved
  models, prices, the marketplace) remembers the `tablesAge` (`serverChanges/tables.js`) it was read at. That is another
  number once settings or packages changed, or another run of the server answers. The old rows stay until the new ones
  are there, and only what is shown is asked for at once.
- **When to try again** is decided in `comeBack.js` for every socket: each wait is twice as long as the one before, and
  it ends at once when the server answers or the user signed in.
- **A socket that is to stay** is a `lastingSocket` (after 1 s, at most 30 s; at once when the page is looked at), and
  takes another socket for another host or login. The chat holds its socket itself (after 0.5 s, at most 10 s): it also
  waits for the machine of its session, goes another way when the team changes, and knows which messages went over which
  socket. `socketWatch.js` finds out that it is dead.
- **`serverSilent.js`** is the one place that says whether the server answers. Who loses a socket doubts it
  (`doubtServer`); when it answers, `linkChecks` lets every socket try or prove itself.
  One that answers but does not let this page in any more, because KT was started again, counts as silent, and
  `pageShutOut` says so.
- **The server was restarted, or is another version**: the feed tells it by the `run` in the server's answer, and every
  list is read again whatever its stamp; after a short break of the line to the same run only those that changed are.
  The feed fires `SERVER_BACK`, and `pageVersion` looks whether
  the page is still the one that is served.
- **Hidden pages** ask for nothing, but for what they show outside themselves: what waits for the user, which the feed
  tells them on (`hearHidden`; without it `features/waiting/notices.js` looks every 30 s, and on a phone the feed is
  closed), and results of Gems (`features/gems/stay/notices.js`, every minute).

The feed also carries where the user is (`tellHere`, read by `features/attention/push/usePush.js`): whether this page is
in front, and the sessions it shows. `api/push/` sends no notification to a device whose page is in front.

Two windows are two pages: each has its own sockets, and both hear of a change from the server. ktui goes the same way
(`terminal/ktui/remote/session.py`): the chat socket, the feed with its session and what waits for the user, and its own beat only without the feed.
