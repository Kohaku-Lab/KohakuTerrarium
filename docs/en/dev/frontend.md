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
`src/kohakuterrarium/web_dist/` (configured in `vite.config.js`),
where the FastAPI app in `api/app.py` and `serving/web.py` pick it up
as static files.

```bash
# Dev server (hot reload, points at the Python API via proxy; `-- --host 0.0.0.0` at the end
# lets a phone on your network open it, and the API with it)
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

The graph page and the diagrams of Mermaid lay out with ELK. The build gives both the same one
(`platform/elk/inWorker.js`), which works in a worker, so its file is there once.

## Stack

- **Vue 3.5+** with `<script setup>` composition API
- **Pinia 3** for state management (options API stores for chat,
  composition API for canvas/palette)
- **Vite** with UnoCSS, unplugin-auto-import,
  unplugin-vue-components
- **Element Plus 2.11** for dialogs, dropdowns, selects, tooltips
- **Monaco Editor** for code editing
- **Vditor** for rich markdown editing. The files it loads while it runs are in the build, in
  `assets/vditor-<version>/` (`scripts/vite-vditor.mjs`); code, formulas and Mermaid it draws with the page's own
  libraries (`features/editor/vditorParts.js`)
- **xterm.js** for the terminal
- **highlight.js** for canvas code viewer

## Directory structure

```
src/kohakuterrarium-frontend/src/
├── main.js, App.vue                 # start, router, the frame of the page
├── style.css, print.css, fonts.css  # theme variables, the printed page, fonts
├── structure.json                   # the order of the folders: who may import whom
├── platform/                        # API client, sockets, languages, theme, hosts, desktop bridge; knows no feature
├── design/                          # controls and layout parts without a subject
├── state/                           # what several features ask and none of them draws; no components
│   ├── sessions/                    # running and saved sessions, their members, projects and names
│   ├── tabs/ settings/ palette/     # what is open and where it is
│   ├── machines/ gems/ setup/       # machines, Gems, how far the first run is
│   └── attention/ waiting/ resume/ newSession/ message/
├── features/                        # one folder per subject, with its components, stores and helpers
│   ├── shell/                       # the frame: list on the left, tabs, phone shell, palette, windows
│   ├── session/                     # a session: its pages, dock, side views, members, phone layout
│   ├── chat/                        # transcript, messages, tool calls, composer, inline UI, rooms
│   ├── graph/ canvas/ drives/ memory/ screen/ files/ editor/    # what stands beside a chat
│   ├── lab/ history/ waiting/ newSession/ find/ places/         # ways to a session and to a page
│   ├── settings/ setup/ accounts/ models/ cluster/ update/      # settings, first run, sign-in, machines
│   ├── catalog/ studio/                                         # packages, creature and module editing
│   ├── gems/ symbionts/                                         # who looks after the whole KT
│   ├── markdown/ pageFrame/ pictures/ stickers/ looks/          # text, pages and pictures in a message
│   └── phone/ questions/ attention/ pointing/                   # parts that many of the others show
├── ext/                             # the host of UI extensions, their kinds, overlays, the SDK
└── public/chat/                     # what the shared chat package offers to other apps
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
`features/chat/composer/ChatComposer.vue`.

A text that is too long for its row shows its beginning there (`beginningOf`) with a `WholeButton`; `useWhole` opens the window
with all of it. Both are in `features/chat/whole/`. What a call was given and gave back whole comes through `useWholeCall`
(`features/chat/tools/`), which asks the server for what the page lacks. Text that a creature typed into the screen is shown as
dots until somebody asks for it (`argumentRows`).

Of a conversation that goes on for hours the page holds the newest part (`features/chat/store/history/held.js`); what comes before
it is read again when somebody scrolls up. Nothing is let go of while a reader is above the end or has left the
conversation there. So `messagesByTab` is never the whole conversation: ask the server for that.

A history that is read while the conversation goes on may come late. What decides is the order in the log, not which answer
came last: a live frame carries its place there (`log_position`), a read says up to which place it reaches (`live.position`),
and one that does not reach to the frame shown last is not placed but asked for again (`features/chat/store/history/upToDate.js`).
A change without a place in the log, which the page made itself, is noted with `_changedHere(tab)`. What was done here and is not
in the log yet (an answer, a message, the state of a widget) lies over every history until the server has it. So a handler of a
new kind of frame needs no care of its own; a new action of the page that changes rows calls `_changedHere`.

What a turn changed is one card, `features/chat/changes/TurnChanges.vue`, on every surface: a line with the
count of files, the lines and **Undo this turn**, which opens to the list; with `show` on the phone, which has a page for one
change. The answer to a command that a person typed is a row of the log (`session/command_answers.py`), so a reloaded and a
saved conversation show it. It also goes to every window that has the conversation open, which knows by `answer_id` one it has
already; until the log is read the page shows its own copy (`features/chat/store/commandResults.js`).

When a tool fails with a sentence that KT itself wrote, `features/chat/tools/saidErrors.js` finds its text, and
the opened call has what the tool said below. The sentences and their texts are in `builtins/tool_words/` of the Python
package, which the terminals read as well. The test reads the tools: who changes a sentence there changes it in that folder.
What a program or a service says is never translated.

A row keeps its message object when the log takes the place of the live stream (`features/chat/store/continuedRows.js`), so what the
reader opened or marked in it stays. State of a row is therefore never kept under the id of its message.

Scrolling up a long conversation stays smooth because a row that did not change is not drawn again:

- `keptRows` gives Vue the same vnode for a row until its message, or something reactive that `draw` read, changes. So
  `draw` must not read the whole list; what a row needs from it goes through `perMessage` (`features/chat/transcript/places.js`), which
  tells the row only when the answer for its message changes.
- What appears only under the pointer (`useLaterParts`) is drawn once the rows stand still, or at once under the pointer
  and the keyboard.
- What the list itself asks of every row at each drawing goes through `rowFacts`, which reads a message once until it
  changes.
- One batch of rows is mounted between two frames, a smaller one on a slow computer. While the reader scrolls up, rows
  far below leave as others come, on a slow computer in a frame of their own; once they rest, those far away on either side leave a few in each frame.
- An older page is replayed before it is shown (`readyOlderHistory`), in parts with frames between them. It counts only
  for the records and the branches it was made from: after a change, putting the page in replays it again.
- A row is contained (`.kt-conversation-row`), so rows that come above it only move it. A part of a row that covers the
  whole page has to be named in that rule.

A text field that grows with its text has `field-sizing: content`, and `platform/keyboard/fitToText.js` for browsers
that do not know it. Never make the field small to measure it: the view above gets taller for that moment, the browser
moves it, and the conversation takes that for a reader who scrolls up and stops following the answer.

## Where a file goes

A file belongs to the feature whose subject it is about. `state/` takes what several features ask and none of them
draws, `design/` what has no subject, `platform/` what every feature needs and that knows none of them.

All folders stand in one order, in `src/structure.json`. A folder imports its own files and those of the folders before
it, so no two features import each other. A feature that has to show a part of a later one gets it from its caller, or
from the shell at the start. A folder holds at most 20 files without tests. `src/structure.test.js` checks both; its
message says what to do with a wrong import.

## Browsers that are too old

A small script in `index.html` asks for what the page cannot do without and an old browser lacks: `Array.findLast`
(Chrome 97, Firefox 104) and lookbehind in regular expressions (Safari 16.4). Where one is missing, or the page's own
code cannot be read, it loads `public/old-browser.js`, which says so. Both are JavaScript of 2009 and use nothing of the
page. When the first screen or a conversation begins to need something newer, add it to that script, and raise `OLDEST`
in `BrowserPart.java` of the Android app.

## The top edge on an iPhone

On iOS 27 the system blurs the top of a page opened from the home screen, its first line included, unless it finds an
element there whose colour it can give the line of the clock. That element is `.kt-top-edge` in `index.html`. It paints nothing: Safari reads
its `background-color` from the style.

- Safari looks 4 px below the top, in the middle, for an element with `position: fixed` or `sticky` that is as wide as
  the screen, higher than 10 px and not see-through. What lies above it counts first, so it lies above everything.
- `env(safe-area-inset-top)` is 0 on the home screen, so no height here comes from it.
- For another colour `paintTopEdge()` (`platform/device/topEdge.js`) puts it in anew: a fixed element that comes or goes
  makes Safari look again. A bar at the top does this through `useTopBar`, a whole page with a ground of its own
  through `useTopEdge`.
- The pages without Vue (pairing, sign-in of an agent, end of a sign-in) have an `.edge` of their own.

## A finger and `hover:`

A browser keeps `:hover` on what a finger touched last. `platform/device/fingerPoints.js` marks `<html>` with
`data-finger` while a finger points at the page, and under it a `hover:` class (`uno.config.js`) holds only as long as the
finger presses. `group-hover:` goes on, since it brings out what a row has. CSS of your own says the same with
`:hover:where(:active, html:not([data-finger]) *)`.

## Small endless animations

A ring that turns or a line that breathes costs what the window costs each time it is drawn. What stands as long as
something works therefore goes in steps, 30 a second, and all of them step at the same moments:
`platform/device/inStep.js` has each one begin on a beat of 1/30 s. A new one takes `steps()` with one step for each
1/30 s of its duration (1 s: `steps(30)`). What is seen only for a moment, or goes a way of many px, stays smooth.

A drawn loop keeps the times its pictures were drawn with: never round them to a beat, one would see it stumble
(`features/looks/figure/clock.js`). Many of one kind (figures that breathe, the small animals) begin whole steps apart
instead: each is at another place of its loop, and all change at the same moment.

## Sizes of text

A text takes its size from what it is, with a class of the scale (`uno.config.js`; the sizes themselves are the
`--kt-fs-*` tokens in `style.css`, where a phone or tablet has its own). A stylesheet uses the token.

| Class | Size | For |
| --- | --- | --- |
| `kt-text-emphasis` | 16 px | what one reads: messages, documents |
| `kt-text-body` | 14 px | what one picks or works with: names, rows, tabs, buttons, fields, menus |
| `kt-text-code` | 13.5 px | code, and names that are code |
| `kt-text-caption` | 13 px | the line under a name, values, hints |
| `kt-text-micro` | 12 px | counts, small headings |
| `kt-text-title`, `-h2`, `-h1` | 18, 20, 24 px | titles |

A label is shown as it is written, never in forced capitals: its place comes from its size and its grey. Capitals stay for
codes a user types and for initials in a face. The column of the labels is as wide as the longest of them
(`grid-cols-[max-content_minmax(0,1fr)]`), since a word is longer in another language; the values give way.

`src/style.text-scale.test.js` fails for forced capitals, and for a size written by hand and lists the places that have sizes of their own.

## The font for Traditional Chinese

Latin text is Inter, code JetBrains Mono (`fonts.css`); both come with KT. The signs of Chinese, Japanese and Korean come
from the computer, by the list of the page's language in `style.css`. Traditional Chinese is the exception: Microsoft
JhengHei UI, the font of Windows, has strokes of 56/1000 beside 88 of Inter and no medium weight. So a `zh-TW` page takes,
in this order (`--kt-font-han`):

1. PingFang TC (macOS, iOS), Noto Sans TC or Noto Sans CJK TC, where the computer has one of them;
2. Noto Sans TC from KT's own server;
3. Microsoft JhengHei UI, also while the parts of 2 are on their way and for signs they lack.

- The font of KT is 101 files, each with the signs that often stand together. A browser asks for those it draws and only if
  1 finds nothing. `scripts/vite-chinese-font.mjs` leaves out the part of 2.5 MB with rare signs.
- `platform/i18n/chineseFont.js` brings the style sheet that names the files: for `zh-TW` alone, on Windows and Linux.
  Phones, tablets and Macs never get it.
- A place that names its own font (Monaco, the terminal, the Markdown editor) puts `--kt-font-han` behind it.
- A page on the canvas gets the list, but not the files: its frame may load nothing from KT.
- Signs such as ◇ and ■ are as wide as a Chinese sign in these fonts. An icon in a narrow place is no letter.

The license of every font is in `licenses/` of the build (`scripts/vite-licenses.mjs`).

## Width of a page

A tab may stand in a split pane, so a page asks for its own width and not for that of the window. The root of a page
has the class `kt-pane`; inside it `narrow:` (below 48 rem) and `tight:` (below 40 rem) hold when the pane is narrow,
and on a phone. A script asks `useNarrow(element, rem)` in `design/split/`; a side panel that folds by itself uses
`useSidePanel`. A dialog or menu of a page with `kt-pane` goes to `body`: older browsers place `position: fixed`
inside the pane.

## A page the user made larger

The size of the whole page is `zoom` on `<html>` (`platform/device/pageZoom.js`). A browser still measures `vh`, `vw`,
the safe areas and `@media` by the screen and then enlarges what comes of it, so `100dvh` at 1.5 would end half a
screen below the edge. Everything is therefore written as if there were no zoom, and the build measures it by the
page (`scripts/postcss-page-screen.mjs`, over Element Plus and the classes too):

| Written | Built |
| --- | --- |
| `60dvh`, `90vw` | `calc(60 * var(--kt-vh))`, `calc(90 * var(--kt-vw))` |
| `env(safe-area-inset-top)` | the same, divided by `--kt-zoom` |
| `@media (max-width: …)` | `@container kt-screen (…)`; that container is `<html>` |

- The build does not see a size in a script or in the `width` of a dialog: there use `%`, `ownScreen()`, or
  `/ var(--kt-zoom, 1)`. `pageScreen.test.js` finds what was forgotten.
- `innerWidth`, `clientX` and `getBoundingClientRect()` are pixels of the screen, a style is pixels of the page:
  `ownPx()` and `ownRect()` turn the one into the other.
- Vue Flow takes a pixel of the screen for one of its canvas. Its element stands without the zoom, and its own zoom
  holds both; `useOwnFlow` (`design/dom/ownFlow.js`) gives its picture in pixels of the page. Use it, not `useVueFlow`,
  for anything that reads or sets that picture.
- `useShellKind` lays the page out for the room it has. Which of the two sizes counts, that of a phone or that of a
  desktop (`phoneSized`), follows from the screen alone, or the choice would change itself.
- The touch shell does not mean a finger. The user may choose it anywhere (`tablet`: two columns from 640 px on, 320 for
  each; `compact`: always one). Ask `columns` for the room and `pointer: coarse` for the size of what is pressed. What a
  finger does by holding or pulling, a mouse needs too: a right-click, a button.
- A box where one writes to a creature gives its keys to `isSendKey(event)` of `platform/keyboard/send/useSendKey.js` and
  never judges Enter itself. `realKeyboard.js` there tells a real keyboard from one on the screen: by a
  letter or digit that was held down as a finger holds a real key, and off Android also by the height a keyboard on the
  screen takes. Enter itself says nothing: some keyboards of the screen send it with a `code`. In doubt it begins a
  line. The layout has no part in it.
- A phone at 2 has about 190 px for itself. A row wraps there, and the bar at the bottom keeps all its buttons in view
  without their names (`useWordsFit`).
- In the row below the message the name of the model is cut last: the options of the model, the words of the other
  buttons and the provider go first, in this order, one by one (`useGiveWay`). In a narrow column the row moves above
  the other buttons, the earlier the more buttons it has. A name without room is shown in whole words, "…sonnet-5.6"
  (`features/models/named/shortName.js`).

## Lines of a page

Things stand on common lines by what is drawn, not by the invisible room of a button: the ink of an icon below the
first letter of a text. On a phone every page has one line at 16 px on each side, a running channel one at 20 px:
`kt-phone-room` sets `--kt-side`, by which its header, its messages and what lies over the message box stand. `scripts/page_lines/measure.py`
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

A field for one is `design/settings/SecretInput.vue`: it shows dots, and no browser offers to save it as the password of
KT. The type `password` is only for people who sign in to KT (`features/accounts/`); `npm run lint` refuses it elsewhere.

## Choosing one of several

The form says how long the list is. Both are in `design/choice/`, scroll sideways when they do not fit, and tell what
is chosen by `aria-pressed`.

| Form | For |
| --- | --- |
| `Segments` | one of a few fixed kinds: a filter by kind, the options of a model |
| `ChoiceRow`, or a button with the class `kt-choice` | an open list, or several at once: tags, creatures, folders |

A round pill (`chip-warm`, `gem-badge`) is a label that nobody presses.

## One picture, large

Every place that shows one picture large lets the user look into it in the same way: wheel, pinch, click,
double tap, drag and keys are in `platform/links/pictureZoom.js`. A panel uses
`features/pictures/PictureView.vue`; over the whole page it is `openImageLightbox()` of
`platform/links/imageLightbox.js`. A field for an answer in words is `features/questions/AnswerField.vue`.

## WebSocket protocols

### Chat (`/ws/sessions/{session_id}/creatures/{creature_id}/chat`)
Existing; managed by `features/chat/store/chat.js`. Streams text chunks, tool
start/done, token usage, session info, compaction events. The page opens it with `?groups=1`: frames that are ready together
come as one message, `{type: "frames", frames: [...]}`, and are taken one after the other (`_takeFrame`).

Upstream model recovery uses transient `type: "model_recovery"` frames with
`source`, `turn_index`, `branch_id`, `request_id`, `request_started_at`,
`sequence`, and `phase` (`"waiting"`, `"reconnecting"`, or `null`). The
`session_info.model_recovery` field carries the current snapshot on local and
remote attach. `features/chat/store/sending/recovery.js` rejects stale request/sequence markers and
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

1. Create the component under `features/session/` (`features/session/dock/widgets/`, `features/session/side/`, or a folder for a page).
2. Name it in `WIDGETS`, `SIDES` or `TABS` of `features/session/model/registry.js`.
3. Add its button in `features/session/model/sessionModel.js` (`MORE_ITEMS`, `dockItems` or `SESSION_TABS`).
4. Add its texts (`widget.<id>.title`, `side.<id>.title` or `tab.<id>`) in `platform/i18n/locales/session/`, in every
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

## Views a creature may change (`kt.view`)

With the plugin `ui.view` a creature shows its user something else in the window they wrote
in. The parts are in `features/chat/widgets/view/`; why it is made this way is in
`docs/decisions/2026-12-29-view-changes-design.md`.

- `views.js` holds the views that are mounted. A view registers `{id, owner, settings(),
  mark(), keep()}` in its setup and unregisters on unmount. `owner` is the chat scope it
  belongs to; the inspector of a live session provides it with `provideViewOwner`, and a
  view without one is never registered. `settings()` gives, by name, `{values, now,
  set(value), said(value), brings}`. `mark()` is another text whenever the view shows
  something else. `keep()` gives a function that shows again what is shown now.
- `windowSaid(owner)` is what each message carries as `viewing.window`: the name of this
  page (`PAGE`, new at every load), the number of the message and `can`, the names with their
  values. It keeps the marks of that moment.
- `viewController.js` is `onOpen` / `onClose` of the renderer. It acts only when
  `spec.page` is this page, one call after the other, and answers one message `view`
  with `{outcome, shows, can, other}`. `outcome` is `changed`, `same`, `moved` (the mark is not that
  of the message), `unknown` or `shown`. An answer that cannot be sent takes the change back.
- `ViewChangeLine.vue` is the line with Undo. The view places it above its content.
- `register.js` registers the renderer, version 2. `main.js` calls it, so the dashboard
  announces `kt.view` and the shared chat package does not. The chat itself draws nothing.

| View | Names | File |
|---|---|---|
| The session page | `tab`, `beside_chat`, `panel`, `record` | `features/session/model/sessionView.js` |
| Trace of a live record | `trace_errors_only` | `features/history/viewer/trace/traceView.js` |

A new setting takes absolute values, only shows, and can be taken back whole by `keep()`. Names
and values are words of `a-z` and `_`. It goes through the view's own state, so the user
and the creature change it the same way, and nothing it does is kept as a choice of the
user (`showOnce` of the session context). Add its name to the table in
`builtin_skills/tools/adjust_view.md`.

## A choice of the user

`getHybridPrefSync` and `setHybridPref` (`platform/prefs/uiPrefs.js`) keep a choice in the
browser and a copy on the server. Whether the copy belongs to the device or goes with the user
stands in one table, `studio/identity/ui_prefs/belongs.py`, each with its reason; what stands
nowhere there goes with the user to a new device. So a new choice about sizes, places or looks
gets a line there. `writeLocalPref` is for what may be lost, such as a draft or which row is
open.

## Theme

`platform/prefs/theme.js` manages dark/light mode. Components use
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
`theme.dark` (`platform/prefs/theme.js`) and call their respective theme-switch APIs.
