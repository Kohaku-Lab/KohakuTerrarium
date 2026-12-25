---
title: Frontend
summary: Vue 3 dashboard layout, state stores, WebSocket plumbing, and how to contribute UI changes.
tags:
  - dev
  - frontend
---

# Frontend architecture

Developer reference for the Vue 3 web dashboard. Covers the component
tree, store design, WebSocket protocols, and how to add a view.

## Dev loop

Source lives in `src/kohakuterrarium-frontend/`. Built output lands in
`src/kohakuterrarium/web_dist/` (configured in `vite.config.js:48`),
where the FastAPI app in `api/app.py` and `serving/web.py` pick it up
as static files.

```bash
# Dev server (hot reload, points at the Python API via proxy)
npm run dev --prefix src/kohakuterrarium-frontend

# Production build (writes into src/kohakuterrarium/web_dist)
npm run build --prefix src/kohakuterrarium-frontend

# Lint / format
npm run lint   --prefix src/kohakuterrarium-frontend
npm run format --prefix src/kohakuterrarium-frontend

# Unit tests (vitest + jsdom)
npm run test   --prefix src/kohakuterrarium-frontend
```

When distributing KT, run `npm run build` so `web_dist/` is populated
before `pip install -e .` or packaging. The Python side ships the
built bundle as part of the installed package.

## Stack

- **Vue 3.5+** with `<script setup>` composition API
- **Pinia 3** for state management (options API stores for chat,
  composition API for canvas/palette)
- **Vite** (rolldown-vite) with UnoCSS, unplugin-auto-import,
  unplugin-vue-components
- **Element Plus 2.11** for dialogs, dropdowns, selects, tooltips
- **Monaco Editor** for code editing
- **Vditor** for rich markdown editing
- **xterm.js** for the terminal
- **highlight.js** for canvas code viewer

## Directory structure

```
src/kohakuterrarium-frontend/src/
├── main.js, App.vue           # start, router, the frame of the page
├── style.css, print.css, fonts.css  # theme variables, the printed page, fonts
├── features/                  # one folder per subject, with its components, stores and helpers
│   ├── session/               # a session: chat, graph, status, workspace, debug, settings, dock, side, touch
│   ├── chat/                  # transcript, messages, tool calls, composer, markdown, widgets, the chat store
│   ├── shell/                 # list on the left, tabs, phone shell, new session, palette, windows, updates
│   ├── graph/ drives/ canvas/ memory/ models/ editor/ catalog/ studio/ history/
│   ├── cluster/ lab/ accounts/ settings/ setup/ guests/ attention/
│   └── gems/ symbionts/
├── design/                    # controls and layout parts without a subject
├── platform/                  # API client, sockets, preferences, languages, theme, hosts, desktop bridge
├── ext/                       # the host of UI extensions and the SDK
└── public/chat/               # what the shared chat package offers to other apps
```

## Layout of a session

`features/session/SessionShellV2.vue` draws the six pages of a session. `features/session/model/registry.js` says which
component draws what, and each loads on first use:

- `TABS`: a whole page of the session.
- `WIDGETS`: a window of the dock, which lies over the chat; pinned, it stands in the side view.
- `SIDES`: a view beside the chat.

`provideSessionV2` gives every part the session's context (`features/session/model/sessionContext.js`): the instance, the
open page, and the functions that open a widget or a side view.

## One conversation, one column

Every place that shows a conversation draws it with `features/chat/column/ChatTranscript.vue`, and
`useConversation.js` beside it loads the messages, older pages and the details of a record. A repair of how messages are
drawn, loaded or scrolled is made there once.

| Part | For |
| --- | --- |
| `ChatColumn.vue` | the open session: transcript, questions, queue and the message box. The session page, the two-column chat, Workspace, a node of the graph, Studio's talk, the phone and VS Code use it |
| `SavedConversation.vue` | a session of the history, to read, on a desktop and on a phone. `features/history/viewer/saved/` finds its pictures, changes and pearls |
| `features/session/side/ConversationPeekSide.vue` | another conversation beside the chat |

`features/chat/transcript/` holds which rows are mounted, following the end, the place of the reader and paging. A place
that needs a row of its own form passes `draw(row, message, context)` instead of a switch. The message box of a session is
`features/session/chat/ChatComposer.vue`.

Of a conversation that goes on for hours the page holds the newest part (`chat/store/history/held.js`); what comes before
it is read again when somebody scrolls up. Nothing is let go of while a reader is above the end or has left the
conversation there. So `messagesByTab` is never the whole conversation: ask the server for that.

What a turn changed is one card, `features/session/chat/TurnChanges.vue`, on every surface: whole where there is room, one
line that opens to it with `folded` (a node, the side of Workspace), and with `show` on the phone, which has a page for one
change. The answer to a command that a person typed is a row of the log (`session/command_answers.py`), so a reloaded and a
saved conversation show it. It also goes to every window that has the conversation open, which knows by `answer_id` one it has
already; until the log is read the page shows its own copy (`chat/store/commandResults.js`).

When a tool fails with a sentence that KT itself wrote, `chat/tools/saidErrors.js` finds its text, and
the opened call has what the tool said below. The sentences and their texts are in `builtins/tool_words/` of the Python
package, which the terminals read as well. The test reads the tools: who changes a sentence there changes it in that folder.
What a program or a service says is never translated.

A row keeps its message object when the log takes the place of the live stream (`chat/store/continuedRows.js`), so what the
reader opened or marked in it stays. State of a row is therefore never kept under the id of its message.

Scrolling up a long conversation stays smooth because a row that did not change is not drawn again:

- `keptRows` gives Vue the same vnode for a row until its message, or something reactive that `draw` read, changes. So
  `draw` must not read the whole list; what a row needs from it goes through `perMessage` (`transcript/places.js`), which
  tells the row only when the answer for its message changes.
- What appears only under the pointer (`useLaterParts`) is drawn once the rows stand still, or at once under the pointer
  and the keyboard.
- What the list itself asks of every row at each drawing goes through `rowFacts`, which reads a message once until it
  changes.
- One batch of rows is mounted between two frames, a smaller one on a slow computer. While the reader scrolls up, rows
  far below leave as others come; once they rest, those far away on either side leave a few in each frame.
- An older page is replayed before it is shown (`readyOlderHistory`), in parts with frames between them. It counts only
  for the records and the branches it was made from: after a change, putting the page in replays it again.
- A row is contained (`.kt-conversation-row`), so rows that come above it only move it. A part of a row that covers the
  whole page has to be named in that rule.

## Where a file goes

A file belongs to the feature whose subject it is about. `design/` takes what has no subject, `platform/` what every
feature needs and that knows none of them. `platform` imports only `platform`; `design` imports `design` and
`platform`. A folder holds at most about 25 files; split it by subject before that.

## What a screen reader hears

`platform/announce/` says what happens without being asked; the rest is told by names. `tests/helpers/ears.py` reads the
browser's accessibility tree and names what could not be told: the page and phone journeys of `tests/e2e/` call it at
every stop and expect nothing.

- Every button, field, tab, picture and dialog has a name in the language of the page. Two of a kind in one place have
  two names: a button in a row says of which row it is (`aria-describedby`, or the name of the thing in its own).
- The name comes first, then what it is, how it stands and what is new: `rowWords` in `design/stateWords.js`.
- A colour, a dot or an icon that means something has words too. What only decorates is `aria-hidden`; an `ElIcon` is
  hidden by itself (`platform/announce/heardParts.js`).
- A tooltip that repeats the name is not read a second time; the same file sees to it.
- `say(text)` from `platform/announce/say.js` waits for its turn, `{ urgent: true }` interrupts: only questions,
  approvals and refusals do.
- A running reply is told in whole paragraphs, a long one in sentences, code and tables at once
  (`features/session/chat/spokenPieces.js`). While nothing comes, "still working" is said now and then, but not while
  the turn waits for the user.
- What asks is a group whose name is the question and what its answer waits for, so that whoever comes to its first button
  hears both.
- Readers say of a button only its name, so no control lies inside another. A row that is pressed as a whole has a
  `RowButton` (`design/`) over it as its first child; the other buttons of the row lie beside that.
- Where the arrow keys do something of their own, the place that takes the focus is a `toolbar` (the graph) inside an
  `application`: Orca passes the keys on inside one, and says nothing of an application that takes the focus itself.
- A page has one `main`. What opens over it takes the focus and gives it back.

## Sizes of text

A text takes its size from what it is, with a class of the scale (`uno.config.js`; the sizes themselves are the
`--kt-fs-*` tokens in `style.css`, where a phone or tablet has its own). A stylesheet uses the token.

| Class | Size | For |
| --- | --- | --- |
| `kt-text-emphasis` | 16 px | what one reads: messages, documents |
| `kt-text-body` | 14 px | what one picks or works with: names, rows, tabs, buttons, fields, menus |
| `kt-text-code` | 13.5 px | code, and names that are code |
| `kt-text-caption` | 13 px | the line under a name, values, hints |
| `kt-text-micro` | 12 px | counts, headings in capitals |
| `kt-text-title`, `-h2`, `-h1` | 18, 20, 24 px | titles |

`src/style.text-scale.test.js` fails for a size written by hand and lists the places that have sizes of their own.

## Width of a page

A tab may stand in a split pane, so a page asks for its own width and not for that of the window. The root of a page
has the class `kt-pane`; inside it `narrow:` (below 48 rem) and `tight:` (below 40 rem) hold when the pane is narrow,
and on a phone. A script asks `useNarrow(element, rem)` in `design/split/`; a side panel that folds by itself uses
`useSidePanel`. A dialog or menu of a page with `kt-pane` goes to `body`: older browsers place `position: fixed`
inside the pane.

## Lines of a page

Things stand on common lines by what is drawn, not by the invisible room of a button: the ink of an icon below the
first letter of a text. On a phone every page has one line at 16 px on each side. `scripts/page_lines/measure.py`
opens a page in Chromium, lists edges that are 2 to 12 px apart and middles of one row that differ, and draws them on
a picture; a hit is a place to look at, not always a fault.

The eye takes a round thing by its weight, not by its box. `--seen` measures it so: the ink blurred by 3 % of its
height, its edge where the weight reaches 20 %. At the sizes of our pages that comes to one rule each:

| Thing | Rule | Class |
| --- | --- | --- |
| circle or full round pill under or above square things | 1 px over the line | `round-left`, `round-right` |
| icon that points to the right, alone in its button | 1 px to the right | `points-right` |
| round corner inside a round corner | inner radius = outer radius - gap, while the gap is under half the outer radius | |
| box with a radius under a third of its height, text, icons in a column | on the line, by the ink | |

Words are never moved by their weight: "gypsy" would stand higher than "limiter".

```bash
python scripts/page_lines/measure.py http://127.0.0.1:8001 --size 390 --click "[data-test=rail-settings]" --out page-lines
```

## Names and paths without room

A name is cut with its beginning readable: `truncate` or `line-clamp-*`, also for a name written from right to left.
A line that joins several names with an arrow gets `dir="ltr"`. A path is cut with its end readable: use
`design/PathText.vue`. The whole text is the tooltip of whatever is cut (`design/dom/cutWords.js`).

## Keys, tokens and logins

A field for one is `design/text/SecretInput.vue`: it shows dots, and no browser offers to save it as the password of
KT. The type `password` is only for people who sign in to KT (`features/accounts/`); `npm run lint` refuses it elsewhere.

## Choosing one of several

The form says how long the list is. Both are in `design/choice/`, scroll sideways when they do not fit, and tell what
is chosen by `aria-pressed`.

| Form | For |
| --- | --- |
| `Segments` | one of a few fixed kinds: a filter by kind, the options of a model |
| `ChoiceRow`, or a button with the class `kt-choice` | an open list, or several at once: tags, creatures, folders |

A round pill (`chip-warm`, `gem-badge`) is a label that nobody presses.

## WebSocket protocols

### Chat (`/ws/sessions/{session_id}/creatures/{creature_id}/chat`)
Existing; managed by `features/chat/store/chat.js`. Streams text chunks, tool
start/done, token usage, session info, compaction events.

Upstream model recovery uses transient `type: "model_recovery"` frames with
`source`, `turn_index`, `branch_id`, `request_id`, `request_started_at`,
`sequence`, and `phase` (`"waiting"`, `"reconnecting"`, or `null`). The
`session_info.model_recovery` field carries the current snapshot on local and
remote attach. `features/chat/store/recovery.js` rejects stale request/sequence markers and
clears at turn end; the chat store gates display by the viewed branch. These
frames are excluded from the session transcript. They
describe the model connection, independently of the browser's `wsStatus`.

### Logs (`/ws/logs`)
Server process log tail. Messages: `{type: "meta"|"line"|"error", ...}`.
Lines parsed into `{source, ts, level, module, text}`; `source` is `server`
(administrators only) or `creatures`.

### Terminal (`/ws/sessions/{session_id}/creatures/{creature_id}/pty`)
PTY shell in the agent's working directory. Messages:
- Client → Server: `{type: "input", data: "..."}`, `{type: "resize", rows, cols}`
- Server → Client: `{type: "output", data: "..."}`, `{type: "error", data: "..."}`

### Files (`/ws/files/{agent_id}`)
File system watcher (watchfiles). Messages:
`{type: "ready"|"change"|"error", ...}`. Changes include path + action
(added/modified/deleted). Currently unreliable on Windows.

## Adding a view to a session

1. Create the component under `features/session/` (`dock/widgets/`, `side/`, or a folder for a page).
2. Name it in `WIDGETS`, `SIDES` or `TABS` of `features/session/model/registry.js`.
3. Add its button in `features/session/model/sessionModel.js` (`MORE_ITEMS`, `dockItems` or `SESSION_TABS`).
4. Add its texts (`widget.<id>.title`, `side.<id>.title` or `tab.<id>`) in `features/session/model/strings/`, in every
   language.

A view that belongs to a package is a [UI extension](../guides/ui-extensions.md) instead.

## Canvas publications

The canvas detector observes tool-result replacements as well as transcript
growth, so a background completion can update an older message while the
controller is idle. Jobs that made a picture retain their
`canvas_preview` metadata in live events and persisted history; a job that changed
a file has the lines in `change` (`utils/file/text/change.py`). For earlier records missing that metadata,
successful `canvas` image results supply the image and path directly.

Canvas dismissal records are browser-local and scoped by attach target. Tool
job IDs identify publications across live/replayed messages and relative versus
resolved path spellings. Message-derived images and text blocks still use
message IDs, so their dismissal across live-to-history rekeying is best effort.

## Adjustable views (`kt.view`)

A creature with the `ui.view` plugin can propose a change to a view the
user has open (issue #626). The pieces live in
`features/chat/widgets/view/`:

- `views.js` is the view registry, internal for now. A view registers
  `{id, kind, owner, title, state(), revision(), actions}`, and optionally
  `target()` (the creature it currently shows), while it is mounted and
  unregisters on unmount. `owner` is the chat scope the view belongs to; a
  live inspector provides it with `provideViewOwner`, and a view without
  one is never registered. Revisions come from `nextViewRevision()`, one
  increasing counter per window, so a remounted view never repeats an old
  revision. An action is `{title, args, describe(args) -> {from, to},
  apply(args) -> undoArgs | null}`; `revision()` must already reflect a
  change when `apply` returns.
- `viewController.js` is the `kt.view` renderer's `onOpen` / `onClose` /
  `onAck`. It answers only widgets whose `inputs` the chat store sent
  (`store.ownsInput(ids)`), and offers a view with a `target()` only to
  the chat tab of that creature (`store.creatureForTab(tab)` maps the
  `root` alias). Each owned widget has one lifecycle record (open, then
  replied once a send went out) until it closes, then a tombstone, so it
  gets at most one reply. A view keeps at most one pending proposal; a
  newer one cancels it first.
- Apply changes the view at once and replies `applied`. The change is
  confirmed by a `widget_ack` with status `accepted` for that reply
  (`dropped` / `unknown` / `rate_limited` acks never decide on their own,
  since a cluster can ack once per worker). A failed send, no `accepted`
  ack within `CONFIRM_GRACE_MS` (3 s), or the store disconnecting first
  rolls the change back, if the view still shows it, and the bar says so
  in one line. Undo is offered only for a confirmed change and goes away
  when the revision moves, on dismiss, or when a later proposal is
  applied. A store that gives its connection up withdraws its pending
  proposals without replying.
- `ViewProposalBar.vue` draws the pending proposal (Apply / Cancel), the
  confirmed change with its Undo, and the rollback line. The view places
  it above its controls.
- `register.js` registers the renderer. `main.js` calls it, so the
  dashboard announces `kt.view` and the shared chat package does not.
  The renderer is `hidden` in every window: the bar on the view is the UI
  and the tool-call block is the chat's record.

The Trace tab is the one view today (`features/history/viewer/trace/traceView.js`):
`session.trace:<owner>`, state `{errors_only, agent}`, target the agent
its picker shows, action `set_errors_only`. Its revision moves on every
Trace filter change (the picker included) or rebinding. Picker values are
session namespaces, which equal the creature names used as chat tabs;
attached-agent namespaces never match a tab, so they are never offered. A new view
follows the same shape: register in setup, unregister on unmount, apply
through the view's own state so the user and the creature change it the
same way.

## Theme

`platform/theme/theme.js` manages dark/light mode. Components use
`useThemeStore().dark` reactively. CSS uses `html.dark` class for dark
mode overrides. UnoCSS `dark:` prefix works throughout.

Studio applies `kt-conversation-host` to its `ChatTranscriptSection` instance
to supply the shared conversation palette. The shared transcript component
inherits its host's tokens; it does not establish another palette scope.

For global dark selectors in scoped Vue styles, keep the complete selector
inside `:global(...)`, for example
`:global(html.dark .kt-chat-composer__shell)`. Combining
`:global(.dark) :deep(...)` can compile to a bare `.dark` rule and lose the
target component selector.

Vditor and xterm.js have their own theme systems; both watch
`theme.dark` (`platform/theme/theme.js`) and call their respective theme-switch APIs.
