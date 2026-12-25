# api/ws/

WebSocket handlers that stream events to clients. The frames are described in
the [HTTP API reference](../../../../docs/en/reference/http.md#websocket-endpoints).

## Files

| File               | Route                                                       | Responsibility                                                                                                |
| ------------------ | ----------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------- |
| `io.py`            | `/ws/sessions/{session_id}/creatures/{creature_id}/chat`    | Chat: input, answers and every activity of the creature's graph                                               |
| `pty.py`           | `/ws/sessions/{session_id}/creatures/{creature_id}/pty`     | Terminal in the creature's working directory, on the machine it runs on                                       |
| `program_sign_in.py` | `/ws/programs/{program}/sign-in` | The login of a program on the phone, in the program's own terminal |
| `observer.py`      | `/ws/sessions/{session_id}/observer`                        | Only the channel messages of a session                                                                        |
| `trace.py`         | `/ws/sessions/{session_name}/events`                        | The events of a running session as they are saved                                                             |
| `search_build.py`  | `/ws/sessions/{session_name}/search/build`                  | Builds the search index of a saved session and reports progress                                               |
| `runtime_graph.py` | `/ws/runtime/graph`                                         | A snapshot of all running graphs, then their changes                                                          |
| `changes.py`       | `/ws/changes`                                               | Says which of the lists a page shows changed; the page then asks the normal route. Carries stamps, no content |
| `sources.py`       | (used by `changes.py`)                                      | What the lists are made of, and a mark of each that is another once it has changed                            |
| `page.py`          | `/ws/page`                                                  | An open page: its managers see where the user is and point at controls (`studio/manage/point/pages.py`)       |
| `screen.py` | `/ws/sessions/{sid}/creatures/{cid}/screen`, `/ws/settings/browser/sign-in` | The screen a creature works at; the browser the user signs in with |
| `files.py`         | `/ws/files/{agent_id}`                                      | File changes in the creature's working directory                                                              |
| `logs.py`          | `/ws/logs`                                                  | The log of this server process                                                                                |
| `daemon_logs.py`   | `/ws/daemon/logs`                                           | The log of the background server, as `kt serve logs --follow`                                                 |

`/ws/app/update` is in `routes/app/update.py` and `/ws/extensions/owner` in
`ext/owner_routes.py`, beside their HTTP routes.

## Dependency direction

Imported by `api/app.py` only. A handler admits the connection
(`api/auth/gates/subprotocol.py`), gets the caller's service (`api/deps.py`) and hands
over to `studio/attach/` or to the service.

## Notes

- Frames are JSON objects with a `type`; `daemon_logs.py` sends plain
  `{"line"}` objects.
- A turn goes on when its client disconnects.
- `changes.py` reads its lists on a beat, and before it when `SessionNews`
  (`studio/node/sessions/news.py`) tells that sessions or turns changed. A list that
  shows where a turn stands says so with `turns` in `KINDS`; it needs no poll of its own.
  One the user can change says so with `set`: it is read once a request that is not only
  reading is done (`api/asked.py`). Its beat is then `SELDOM`, unless it is cheap and files
  change it too: a page at rest pays for every reading.
- `of` in `KINDS` names the sources of a list. A beat makes one mark of each source, for all
  lists together, and reads a list only when a mark of its own is another; all of them every
  `SELDOM` beats. So a list with `of` must name everything it shows, also what no file tells
  (whether a folder is there); one without `of` is read on every beat. `RUNS` is a number that
  the node process counts up (`machines/node/stirring.py`); while other machines are
  connected, or a request is worked on, nobody can tell and every beat reads.
- A finding is the stamp and the marks it stands for, one value (`Found`). What gives a list
  something it knew before, because another window has just read it or a process does not
  answer in time, calls `found_at` (`utils/timing/found_at.py`): such a finding has no
  marks, and the next beat reads again.
- What gives something in place of a file it could not read calls `refused` there
  (`open_to_read` and `read_all` do it by themselves). Its list is read again on the next
  beats, and after half a minute ever more seldom while the file stays as it is, so that one
  that is never readable costs nothing at rest.
- A new list that pages show gets a kind there, read by the function its route uses. The
  stamp must be the same for the same content, also after a restart of the server: a page
  that comes back reads only the lists with another stamp.
- What the page does with these sockets, and in a gap:
  `../../../kohakuterrarium-frontend/src/platform/ws/README.md`.

## See also

- `../../studio/attach/`: what happens behind chat, traces and logs
- `../routes/README.md`: REST counterparts for non-streaming operations
- `docs/en/guides/serving.md`: running the server
