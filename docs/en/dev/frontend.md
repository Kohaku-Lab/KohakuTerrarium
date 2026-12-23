---
title: Frontend
summary: Vue 3 dashboard layout, state stores, WebSocket plumbing, and how to contribute UI changes.
tags:
  - dev
  - frontend
---

# Frontend architecture

Developer reference for the Vue 3 web dashboard. Covers the component
tree, store design, WebSocket protocols, and how to add new panels.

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
  composition API for layout/canvas/palette)
- **Vite** (rolldown-vite) with UnoCSS, unplugin-auto-import,
  unplugin-vue-components, unplugin-vue-router
- **Element Plus 2.11** for dialogs, dropdowns, selects, tooltips
- **Monaco Editor** for code editing
- **Vditor** for rich markdown editing
- **xterm.js** for the terminal panel
- **highlight.js** for canvas code viewer
- **splitpanes** (legacy, used in old SplitPane.vue component only)

## Directory structure

```
src/kohakuterrarium-frontend/src/
├── App.vue                    # Root: NavRail + router-view + global composables
├── main.js                    # Pinia + router + panel registration (sync!)
├── style.css                  # Theme variables, font stacks
├── components/
│   ├── chat/                  # ChatPanel, ChatMessage, ToolCallBlock
│   ├── chrome/                # AppHeader, StatusBar, ModelSwitcher,
│   │                            CommandPalette, ToastCenter
│   ├── common/                # StatusDot, SplitPane, GemBadge, MarkdownRenderer
│   ├── editor/                # EditorMain, MonacoEditor, VditorEditor,
│   │                            FileTree, FileTreeNode, EditorStatus
│   ├── layout/                # WorkspaceShell, LayoutNode, EditModeBanner,
│   │                            PanelHeader, PanelPicker, SavePresetModal,
│   │                            NavRail, NavItem, Zone*.vue (legacy)
│   ├── panels/                # ActivityPanel, StatePanel, FilesPanel,
│   │                            CreaturesPanel, CanvasPanel, SettingsPanel,
│   │                            DebugPanel, TerminalPanel
│   │   ├── canvas/            # CodeViewer, MarkdownViewer, HtmlViewer
│   │   ├── debug/             # LogsTab, TraceTab, PromptTab, EventsTab
│   │   └── settings/          # ModelTab, PluginsTab, ExtensionsTab, etc.
│   ├── registry/              # ConfigCard
│   └── status/                # StatusDashboard (large tabbed status panel)
├── composables/
│   ├── useKeyboardShortcuts.js  # Ctrl+1..6, Ctrl+Shift+L, Ctrl+K
│   ├── useBuiltinCommands.js    # Palette command registry
│   ├── useAutoTriggers.js       # Canvas notification, error→debug
│   ├── useArtifactDetector.js   # Scans chat for code blocks → canvas store
│   ├── useLogStream.js          # /ws/logs WebSocket composable
│   └── useFileWatcher.js        # /ws/files WebSocket composable (unused on Windows)
├── stores/
│   ├── chat.js                # WebSocket chat, messages, runningJobs, tokenUsage
│   ├── layout.js              # Presets, panels, edit mode, split tree mutations
│   ├── layoutPanels.js        # Panel + preset registration (called from main.js)
│   ├── canvas.js              # Artifact detection + storage
│   ├── files.js               # Touched files derived from chat events
│   ├── memory.js              # The notes in the creatures' memory
│   ├── palette.js             # Command palette registry + fuzzy search
│   ├── notifications.js       # Toast + history
│   ├── instances.js           # Running instance list
│   ├── editor.js              # Open files, active file, tree
│   ├── theme.js               # Dark/light toggle
│   └── ...
├── pages/
│   ├── instances/[id].vue     # Main instance view (WorkspaceShell)
│   ├── editor/[id].vue        # Editor-focused view (WorkspaceShell)
│   ├── detached/[key].vue     # Pop-out single panel
│   ├── panel-debug.vue        # Debug page: each panel as a tab
│   ├── index.vue, new.vue, sessions.vue, registry.vue, settings.vue
│   └── ...
└── utils/
    ├── api.js                 # Axios HTTP client (all REST endpoints)
    └── layoutEvents.js        # CustomEvent bus for cross-component actions
```

## Layout system

### Binary split tree

The layout is a recursive binary tree where each node is:

```js
// Split: two children with a draggable divider
{ type: "split", direction: "horizontal"|"vertical", ratio: 0-100, children: [Node, Node] }

// Leaf: renders one panel
{ type: "leaf", panelId: "chat" }
```

`LayoutNode.vue` is the recursive renderer. For splits, it renders two
children in a flex container with a pointer-captured drag handle. For
leaves, it resolves the panel component from the layout store and
renders it via `<component :is>`.

### Panel registration

Panels are registered in `stores/layoutPanels.js` at app startup
(synchronous, before `app.mount()`):

```js
layout.registerPanel({
  id: "chat",
  label: "Chat",
  description: "The conversation with the focused creature.",
  component: ChatPanel,
});
```

The `component` is wrapped in `markRaw()` internally so Vue reactivity
doesn't wrap it. `description` is the English fallback shown in the
panel picker and palette; `utils/i18n.js` translates both label and
description by panel id. Pass `hidden: true` for an alias a legacy
preset still references but users should never be offered; such panels
stay resolvable but drop out of `layout.visiblePanelList`.

### Presets

Presets are tree definitions with an id, label, and optional shortcut:

```js
const CHAT_FOCUS = {
  id: "chat-focus",
  label: "Chat Focus",
  shortcut: "Ctrl+1",
  tree: hsplit(70, leaf("chat"), vsplit(40, leaf("status-tab"), leaf("state"))),
};
```

Helper functions `hsplit(ratio, left, right)`, `vsplit(ratio, top, bottom)`,
and `leaf(panelId)` create the tree nodes concisely. `DEFAULT_PRESET_ID`
names the preset every fresh attach tab lands on; the instance's shape
never picks a different one.

### Panel props

Route pages (e.g., `pages/instances/[id].vue`) provide runtime props to
panels via Vue's `provide("panelProps", computed(() => ({...})))`. The
`LayoutNode` injects this and passes the appropriate slice to each leaf
component based on `panelId`.

### Edit mode

`layout.enterEditMode()` deep-clones the active preset. All tree
mutations (replace, split, close) operate on the clone.
`layout.exitEditMode()` restores the original. `layout.saveEditMode()`
persists the clone (user presets only).

## WebSocket protocols

### Chat (`/ws/creatures/{agent_id}` or `/ws/terrariums/{id}`)
Existing; managed by `stores/chat.js`. Streams text chunks, tool
start/done, token usage, session info, compaction events.

Upstream model recovery uses transient `type: "model_recovery"` frames with
`source`, `turn_index`, `branch_id`, `request_id`, `request_started_at`,
`sequence`, and `phase` (`"waiting"`, `"reconnecting"`, or `null`). The
`session_info.model_recovery` field carries the current snapshot on local and
remote attach. `chatRecovery.js` rejects stale request/sequence markers and
clears at turn end; the chat store gates display by the viewed branch. These
frames are excluded from the event replay ring and session transcript. They
describe the model connection, independently of the browser's `wsStatus`.

### Logs (`/ws/logs`)
Server process log tail. Messages: `{type: "meta"|"line"|"error", ...}`.
Lines parsed into `{ts, level, module, text}`.

### Terminal (`/ws/terminal/{agent_id}`)
PTY shell in the agent's working directory. Messages:
- Client → Server: `{type: "input", data: "..."}`, `{type: "resize", rows, cols}`
- Server → Client: `{type: "output", data: "..."}`, `{type: "error", data: "..."}`

### Files (`/ws/files/{agent_id}`)
File system watcher (watchfiles). Messages:
`{type: "ready"|"change"|"error", ...}`. Changes include path + action
(added/modified/deleted). Currently unreliable on Windows.

## Adding a new panel

1. Create `components/panels/MyPanel.vue`
2. Register in `stores/layoutPanels.js`:
   ```js
   import MyPanel from "@/components/panels/MyPanel.vue";
   layout.registerPanel({ id: "my-panel", label: "My Panel", component: MyPanel });
   ```
3. Add to a preset tree:
   ```js
   tree: hsplit(50, leaf("chat"), leaf("my-panel"))
   ```
4. If the panel needs runtime props (like `instance`), add an entry to
   the route page's `panelProps` computed.

## Canvas publications

The canvas detector observes tool-result replacements as well as transcript
growth, so a background completion can update an older message while the
controller is idle. Tool jobs retain their `canvas_preview` metadata in live
events and persisted history. For earlier records missing that metadata,
successful `canvas_image` results supply the image and path directly.

Canvas dismissal records are browser-local and scoped by attach target. Tool
job IDs identify publications across live/replayed messages and relative versus
resolved path spellings. Message-derived images and text blocks still use
message IDs, so their dismissal across live-to-history rekeying is best effort.

## Adjustable views (`kt.view`)

A creature with the `ui.view` plugin can propose a change to a view the
user has open (issue #626). The pieces live in
`components/chat/widgets/view/`:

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

The Trace tab is the one view today (`components/sessions/trace/traceView.js`):
`session.trace:<owner>`, state `{errors_only, agent}`, target the agent
its picker shows, action `set_errors_only`. Its revision moves on every
Trace filter change (the picker included) or rebinding. Picker values are
session namespaces, which equal the creature names used as chat tabs;
attached-agent namespaces never match a tab, so they are never offered. A new view
follows the same shape: register in setup, unregister on unmount, apply
through the view's own state so the user and the creature change it the
same way.

## Theme

`stores/theme.js` manages dark/light mode. Components use
`useThemeStore().dark` reactively. CSS uses `html.dark` class for dark
mode overrides. UnoCSS `dark:` prefix works throughout.

Studio applies `kt-conversation-host` to its `ChatTranscriptSection` instance
to supply the shared conversation palette. The shared transcript component
inherits its host's tokens; it does not establish another palette scope.
VS Code supplies its own scope and maps tokens to editor theme variables.

For global dark selectors in scoped Vue styles, keep the complete selector
inside `:global(...)`, for example
`:global(html.dark .kt-chat-composer__shell)`. Combining
`:global(.dark) :deep(...)` can compile to a bare `.dark` rule and lose the
target component selector.

Vditor and xterm.js have their own theme systems; both watch
`themeStore.dark` and call their respective theme-switch APIs.
