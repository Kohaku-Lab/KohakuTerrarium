# View proposals: a creature proposes a change to the window that asked

Issue: Kohaku-Lab/KohakuTerrarium#626.

## Intent

The user types in the ordinary chat box, for example "show only errors
here". The creature proposes a change to a view the user has open. Only
the window that sent the message shows the proposal, next to the view it
would change: `Errors only: Off → On`, with Apply and Cancel. Nothing
changes until the user applies it, the creature is told what actually
happened, and the user can undo it.

The first cut supports one action: the Trace tab's "Errors only" filter.

## Goals

- A creature can learn which adjustable views the requesting window
  shows, and propose one absolute change to one of them.
- The window that sent the message is the only one that shows or applies
  the proposal. Other windows attached to the same creature show nothing.
- A proposal made against an outdated view is rejected, not applied.
- Costs nothing for a creature that does not enable the plugin, and
  nothing for a client that does not draw `kt.view`.

## Non-goals

- Session lifecycle actions, opening or moving tabs, layout changes.
- Arbitrary JavaScript, CSS, DOM access, screenshots, OS input.
- Controlling another window, or a window that sent no message.
- Persisting a proposal, or replaying one from history.
- A package SDK for registering views. The registry is internal for now.
- Saved (non-live) sessions: they have no creature to talk to.

## Anti-goals

- No new concept of client or window identity on the server. The output
  router keeps treating attached windows as equal peers.
- No change to the input frame, the output router, the session format,
  the multi-node relays, or the WebSocket `protocol` number.
- No prompt or schema bytes for creatures that did not opt in.

## Approaches considered

1. **The sending window claims the proposal (chosen).** The widget frame
   is broadcast like every widget. It names the ids of the user inputs
   that are part of the running turn. A chat store remembers the ids of
   the inputs it sent, so only the window that sent one of them acts on
   the frame. Needs one read-only probe on the agent and nothing else in
   the framework.
2. **The server addresses one connection.** A client id in `client_hello`,
   an id on each `StreamOutput`, `emit_widget(only=…)`, a sender check on
   inbound messages, and the same through the lab proxy and the cluster
   fan-out. Strongest guarantee, but it changes the router, the attach
   layer and the multi-node relays for one feature.
3. **Each input carries a view snapshot.** Changes the input path and
   stores view state with every message, used or not.

Approach 1 keeps the existing rule that windows of one creature are
peers: any window may already answer `ask_user`. The claim is made by the
client, not enforced by the server. A window that claims wrongly can only
change its own view and tell the creature so.

## Parts

Three independent changes, each inert without the others.

### 1. Framework: which inputs are in the running turn

`Agent.turn_input_ids -> tuple[str, ...]`: the pending ids of the fresh
user inputs in the running turn, oldest first, including inputs folded in
mid-turn; empty when no turn is running. Reruns (regenerate, edit) are
not fresh inputs and are left out.

The web client mints `event_id` for each input it sends; the backend
keeps it as the event's pending id. That id is the only thing a window
needs in order to recognise its own message.

### 2. Backend: plugin `ui.view` and tool `adjust_view`

`ui.view` is a catalog plugin, **off by default**. It contributes one
tool, `adjust_view`, visible only while an attached client reports the
renderer `kt.view` (`requires_renderers`), the same way `ui.apps`
contributes `show_app`.

Option: `timeout_s` (default 120, clamped to 5–600): how long a proposal
waits for the user.

`adjust_view` arguments, all optional:

| Argument | Type | Meaning |
|---|---|---|
| `view` | string | id of the view to change, from a listing |
| `action` | string | name of one of that view's actions |
| `args` | object | the action's arguments (absolute values) |
| `revision` | integer | the view's revision in the listing the proposal is based on |

With no `view`, the tool lists. With `view`, it proposes; `action` and
`revision` are then required.

Both forms open a `kt.view` widget (surface `chat`, `routing="drop"` so a
late message never wakes the creature), wait for one message, and close
the widget in every case, including cancellation and timeout.

- No fresh input in the turn (`turn_input_ids` is empty): the tool
  answers "unavailable" without opening anything.
- `RendererUnavailable`: same answer.
- Listing waits 5 s. Proposing waits `timeout_s`.

Tool results are short text. Data that came from the client is labelled
as such and bounded (at most 16 views, 16 actions per view, strings cut
at 200 characters); anything that does not have the expected shape is
reported as "unavailable".

### 3. Frontend: view registry, proposal bar, `kt.view`

**Widget hooks.** `registerWidgetRenderer` accepts three more options:

- `onOpen({widget, store, tab})`: called by the chat store when a widget
  with this renderer arrives on the live socket. Not called for history
  replay.
- `onClose({widget, store, tab})`: called when such a widget is closed.
- `hidden(widget)`: when true, `WidgetBlock` draws nothing for it.

The hooks are for renderers registered inside the app. A package's
`kind: widget` contribution does not get them: they would hand package
code the whole chat store.

**Ownership.** The chat store keeps the ids of the inputs it sent (in
memory, bounded) and answers `ownsInput(ids)`. A reload forgets them.

**View registry.** A view registers
`{id, kind, owner, title, state(), revision(), actions}` while it is
mounted, and unregisters on unmount. `owner` is the chat scope the view
belongs to; a view with no owner is never offered. An action is
`{title, args, describe(args) -> {from, to}, apply(args)}`.
`revision()` must already reflect a change when `apply` returns.

**Trace.** `TraceTab` registers `session.trace:<owner>` when it is
mounted inside an inspector for a live creature. State is
`{errors_only}`; the one action is `set_errors_only {value: boolean}`.
The revision moves whenever any of the Trace filters changes or the tab
binds to another session. Applying goes through the existing filter
model.

**Controller** (`onOpen` / `onClose` of `kt.view`): ignores a widget
whose `inputs` it does not own. Otherwise:

- `list`: replies with the views whose owner is the chat's scope.
- `propose`: checks the view, the action, the argument types and the
  revision, and replies at once when one fails. Otherwise it hands the
  proposal to the view, which shows the bar. One pending proposal per
  view; a newer one replaces the older (which is answered `cancelled`).
- While pending: the view's revision moving answers `stale`; the view
  unmounting answers `unavailable`; the widget closing withdraws the bar.

**Proposal bar** (drawn by the view, above its filters):
`Errors only: Off → On  [Apply] [Cancel]`. Apply re-checks the revision,
runs the action and answers with the state the view now has. After an
apply the bar offers `Undo` until the view's state changes again or the
user dismisses it. Undo is local: it restores the previous value and
sends nothing.

**Chat.** A `kt.view` widget draws nothing in the chat, in any window:
the bar on the view is the interface, and the tool-call block is the
chat's record of what was proposed and what came of it. The renderer is
registered by the dashboard only, so a host without views (the VS Code
chat) never announces it.

## Protocol

Widget `kt.view` version 1.

Listing — spec `{"op": "list", "inputs": [id, …]}`; the owning client
replies with message `views`:

```json
{"views": [{"id": "session.trace:alice", "kind": "session.trace",
  "title": "Trace", "revision": 7, "state": {"errors_only": false},
  "actions": [{"name": "set_errors_only", "title": "Errors only",
               "args": {"value": "boolean"}}]}]}
```

Proposal — spec
`{"op": "propose", "inputs": [id, …], "view": id, "action": name,
"args": {...}, "revision": n}`; the owning client replies with message
`result`: `{"outcome": …, "state": {...}, "revision": n, "detail": "…"}`.

| Outcome | Meaning | The view changed |
|---|---|---|
| `applied` | the user applied it; `state` is what the view shows now | yes |
| `unchanged` | the view already showed that | no |
| `cancelled` | the user declined, or a newer proposal replaced it | no |
| `stale` | the revision no longer matches; `state` and `revision` are current | no |
| `unavailable` | the view is not open in that window (any more) | no |
| `invalid` | unknown action or wrong argument type; `detail` says which | no |

No reply before the wait ends is reported to the model as "expired".

## Known limits

- Chat and Trace are different tabs. A Trace view is visible beside the
  chat only in a split layout, or after the user switches to the
  inspector; with no Trace view mounted the listing is empty.
- When inputs from two windows are folded into one turn, both windows own
  the proposal; the first answer wins.
- Regenerate and edit start a turn with no fresh input, so the tool
  answers "unavailable" there.
- A graph has one Trace view, which filters the agent its picker shows;
  that may not be the creature that made the proposal.
- A client that does not draw `kt.view` but is attached beside one that
  does shows the proposal's fallback line, and "Unsupported widget
  (kt.view)" for a listing. The listing's fallback is empty so that a
  terminal attached to the same creature prints nothing for it.
- Two proposals made in parallel each open a widget; the client answers
  the older one `cancelled`.
- A reply larger than the widget service's message cap is dropped there,
  so the tool reports that no window answered.
- The creature is not told about an Undo. Its next proposal carries an
  old revision and is answered `stale` with the current state.
- The proposal widget is recorded in the session like other widgets. It
  is hidden wherever it is replayed, because no window owns its inputs
  after a reload.

## Delivery

Three pull requests, in this order, each mergeable alone:

1. `feat/turn-input-ids`: the agent probe.
2. `feat/view-proposal` (on top of 1): plugin, tool, tool doc, plugin
   reference docs, this document.
3. `feat/view-proposal-ui`: widget hooks, view registry, Trace
   registration, proposal bar, renderer, guide docs.
