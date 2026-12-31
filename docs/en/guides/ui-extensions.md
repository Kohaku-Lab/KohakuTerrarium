---
title: UI extensions
summary: Give a package, a plugin, a tool or a trigger its own UI in the dashboard.
tags:
  - guides
  - extending
  - frontend
---

# UI extensions

Any module can own dashboard UI: a **package**, a **plugin**, a **tool**
or a **trigger**. The UI is inserted into fixed mount points, and every
component talks to **its own owner** through one SDK call, `useOwner()`.
The code of a component is the same whatever kind its owner is.

This guide covers:

1. [Mount points and owners](#mount-points-and-owners)
2. [The `ui:` manifest slot](#the-ui-manifest-slot)
3. [Writing the frontend part](#writing-the-frontend-part)
4. [Writing the owner side](#writing-the-owner-side)
5. [The owner RPC and push protocol](#the-owner-rpc-and-push-protocol)
6. [Loading, assets and security](#loading-assets-and-security)
7. [Developer workflow](#developer-workflow)
8. [Example: session-aware virtual pet overlay](#example-session-aware-virtual-pet-overlay)
9. [Built-in contributions](#built-in-contributions)

## Mount points and owners

| Mount kind (`kind:`) | Where it shows | Owner kind | Scope |
|---|---|---|---|
| `settings` | a section in Settings | `package` | host-wide |
| `tab` | a workspace tab (new-tab menu) | `package` | host-wide |
| `rail` | a group in the left rail | `package` | host-wide |
| `panel` | a panel in the session dock: in its **More** menu, or with a button of its own (`dock: true`) | `plugin` | one creature |
| `tool-renderer` | replaces the body of that tool's call/result block in chat | `tool` | one creature |
| `trigger-renderer` | replaces the body of that trigger's event block in chat | `trigger` | one creature |
| `widget` | draws every chat widget whose renderer id is the contribution's `renderer` | any | wherever the widget opens |
| `command` | a command in the search (Ctrl+K), with an optional key combination | `package` | host-wide |
| `overlay` | a floating window above the whole app, on every page and in the browser as well as the desktop app | `package` | host-wide |
| `status-item` | a segment in the bar at the top of a session | `package` | host-wide |
| `message-renderer` | replaces a closed code fence named after its `renderer` id inside an assistant reply | any | wherever replies are drawn |
| `message-decorator` | extra display above or below a message, outside its text | `package` | host-wide |
| `file-view` | a read-only view of a workspace file, chosen by file name pattern, beside the code editor | `package` | host-wide |
| `graph-badge` | a small component on a graph node (creature, channel or group) | `package` | host-wide |
| `graph-panel` | a section in the details of a graph node | `package` | host-wide |
| `tray-item` | an entry in the desktop app's tray menu | `package` | host-wide |
| `notification-channel` | a handler told whenever something needs the user | `package` | host-wide |
| `voice-recognizer` | a speech recognizer that runs in the browser, offered in Voice settings | `package` | host-wide |
| `action` | a button or menu entry on a message, the composer, a tab, a rail item, a file or a graph node or edge | `package` | host-wide |

A `panel` is shown only while the **focused creature has that plugin
loaded and enabled**; otherwise it renders nothing. Renderers render past
and live blocks of their tool or trigger. If two packages provide a
renderer for the same tool, the first one registered wins and the other is
reported in the browser console.

A `widget` contribution names the renderer id it provides in `renderer:`
(a dotted id such as `board.grid`; the `kt.` and `mcp.` prefixes are
reserved). Every declared widget renderer is announced to the backend in the
client's `client_hello`, so tools that require it become visible.

Owner references are `<kind>:<name>`:

- `package:<pkg>` (or just `package`) — the package itself. A package may
  not claim another package.
- `plugin:<plugin name>`, `tool:<tool name>`, `trigger:<trigger id>` —
  a module running on a creature. A trigger may also match by its
  `ui_name` class attribute.

## The `ui:` manifest slot

```yaml
# kohaku.yaml
ui:
  sdk: ">=1,<2"                 # required SDK range (default ">=1,<2")
  root: ui                      # folder that is served (default "ui")
  entry: ui/index.js            # ESM module; default export register(kt)
  frame: ui/frame.html          # page of `isolation: frame` contributions
  styles: [ui/style.css]        # optional stylesheets
  i18n:                         # optional message bundles (JSON)
    en: ui/i18n/en.json
  handler: my_pkg.ui:PackageUI  # optional package owner class
  api: my_pkg.api:router        # optional raw-route fallback (APIRouter / FastAPI)
  node: my_pkg.node             # optional module whose functions run beside the creatures
  contributes:
    - kind: settings            # settings | tab | rail | panel | tool-renderer | trigger-renderer | widget | overlay | command | status-item | action | message-renderer | message-decorator | file-view | graph-badge | graph-panel | tray-item | notification-channel | voice-recognizer
      id: login                 # [a-z0-9][a-z0-9._-]*, unique in the package
      label: "QQ Bot"
      owner: package            # default for settings / tab / rail
      icon: i-carbon-chat       # optional UnoCSS icon class
      description: ""           # optional
      order: 100                # optional sort order
      minDensity: compact       # compact | regular (tabs)
      isolation: inline         # inline | frame (see "Frame isolation")
    - kind: panel
      id: chats
      label: "QQ chats"
      owner: plugin:qq_feed     # required for panel / renderers
```

Rules (checked without importing package code):

- `root` must resolve (after symlinks) inside the package; `entry`,
  `styles` and `i18n` paths must be inside `root`. Served files are
  checked against both.
- `entry` is required when any contribution is `inline`; `frame` is required
  when any contribution is `isolation: frame` (and must be inside `root`).
- A `plugin:` / `tool:` / `trigger:` owner must be a module this package's
  own manifest declares in its `plugins:` / `tools:` / `triggers:` slot.
  (Built-in contributions shipped with the dashboard are exempt.)
- `sdk` is a comma-separated list of `>= <= > < = ^ ~` comparators.
- An invalid block marks only that package as broken; the error is shown
  in the Library and the package's UI does not load.

`isolation: frame` runs the contribution as a page in a sandboxed iframe; see
[Frame isolation](#frame-isolation).

## Writing the frontend part

The entry module is plain ESM. Bare imports of `vue`, `element-plus` and
`@kohakuterrarium/ui-sdk` resolve through the page's import map to the
dashboard's own Vue instance and SDK, so no bundler is needed and
`template:` strings work (the template compiler loads on first use).

```js
import { defineExtension, useOwner } from "@kohakuterrarium/ui-sdk"

const Panel = {
  setup() {
    const owner = useOwner()
    return { owner, reset: () => owner.call("reset") }
  },
  template: `<div>Turns: {{ owner.state.value?.turns ?? 0 }}
    <button @click="reset">Reset</button></div>`,
}

export default defineExtension((kt) => {
  kt.registerPanel("chats", Panel)
})
```

The pieces below that begin with `kt.` stand inside this function.

### The `kt` handle (passed to `register(kt)`)

| Member | Purpose |
|---|---|
| `kt.package`, `kt.sdkVersion` | identity |
| `kt.signal` | AbortSignal canceled at disposal; use it for asynchronous initialization. Late contribution registration is ignored. |
| `kt.onDispose(callback)` | Register synchronous cleanup for package unload, reload, host switch or failed registration. Returns a function that unregisters the callback. Callbacks registered after disposal run immediately. |
| `registerTab / registerPanel / registerRailGroup / registerSettingsSection / registerToolRenderer / registerTriggerRenderer / registerWidgetRenderer (id, component, options?)` | provide the component for a declared contribution. An undeclared id is added on the fly; runtime-owned kinds then need `options.owner`, and an undeclared widget needs `options.renderer`. `registerWidgetRenderer` also takes `version` and `surfaces` (`chat`, `canvas`, `side-panel`, `modal`). |
| `kt.t(key, params)` | message from the package's i18n bundles (`{name}` interpolation) |
| `kt.assetUrl(path)` | URL of a file under the UI root, with a currently valid token (tokens are renewed before they expire) |
| `await kt.freshAssetUrl(path)` | Mint a new asset token and return a URL; use for iframe navigation or resource loads after a long idle period. Rejects if renewal fails or the extension/host changes. Do not reuse an iframe's old token-bearing URL for navigation. |
| `kt.api.get/post/put/patch/delete/request` | raw-route fallback, `/api/ext/<pkg>/<path>` on the active host. Resolves to `{data, status, headers}`; a refusal rejects with `error.response` of the same shape. The last argument takes `params`, `headers`, `timeout` (ms), `signal`, `responseType` (`text`, `blob`, `arraybuffer`) and `onUploadProgress({loaded, total, progress})`; any other option is left out, and the console says so |
| `kt.ws(path)` | WebSocket to `/api/ext/<pkg>/<path>` (raw fallback) |
| `kt.openTab(id)` | open one of the package's tab contributions by its string id; use the SDK's named `openTab` export for core tabs such as Settings |
| `kt.registerCommand(id, handler, options?)`, `kt.storage` | provide a [command](#commands-and-shortcuts) handler; per-package [storage](#host-services) |
| `kt.registerStatusItem(id, component, options?)` | provide a [status-bar segment](#status-items) |
| `kt.registerMessageRenderer(id, component, options?)` | provide the component of a [message renderer](#message-renderers); an undeclared one needs `options.renderer` |
| `kt.registerTrayItem(id, handler)`, `kt.registerNotificationChannel(id, handler)` | provide a [tray item](#tray-items) or [notification channel](#notification-channels) handler |
| `kt.registerFileView(id, component, options?)` | provide a [file view](#file-views); an undeclared one needs `options.patterns` |
| `kt.registerGraphBadge(id, component, options?)`, `kt.registerGraphPanel(id, component, options?)` | provide a [graph badge or panel](#graph-badges-and-panels) |
| `kt.registerMessageDecorator(id, component, options?)` | provide a [message decorator](#message-decorators) |
| `kt.registerAction(id, handler, options?)` | provide the handler of an [action](#actions); an undeclared action needs `options.targets` |
| `kt.registerVoiceRecognizer(id, recognize, options?)` | provide a [voice recognizer](#browser-dictation); the id must be declared in the manifest; `options.live` (SDK 1.4) adds [live dictation previews](#browser-dictation) |
| `kt.registerOverlay(id, component, options?)`, `kt.showOverlay / hideOverlay / toggleOverlay(id)` | provide and control a floating [overlay](#overlays) |

### SDK exports (`@kohakuterrarium/ui-sdk` v1)

SDK 1.4 adds the optional `live` callback in `kt.registerVoiceRecognizer(id, recognize, { live })`
for live previews during ordinary dictation (see [Browser dictation](#browser-dictation)).
Packages that require `live` declare `ui.sdk: ">=1.4,<2"`; a package that keeps
`ui.sdk: ">=1.3,<2"` also loads on SDK 1.3, which ignores the third argument and uses
whole-recording `recognize`.

SDK 1.3 adds `kt.registerVoiceRecognizer`; packages using it must declare `ui.sdk: ">=1.3,<2"`.

SDK 1.2 adds `kt.signal` and explicit `useWorkContext({ target, enabled })`
observation. Packages requiring those APIs declare `ui.sdk: ">=1.2,<2"`.

SDK 1.1 adds `NewSessionDialog` and `openChat`; packages using them must declare
`ui.sdk: ">=1.1,<2"`.

`NewSessionDialog` exposes the host's normal creation dialog. Mount it only after
a user action, preferably in a Vue `Teleport` to `body`. Optional props
`initialConfig`, `initialName`, `initialPwd` and `initialAttachMode`
(`chat` by default, `both`, or `none`) prefill the form; they never start a
session by themselves. Handle `close` to unmount it. `started` carries
`{id, opened}` after a successful start.

`await openChat({sessionId, creatureId?}, {signal?})` opens a running session
and focuses the requested creature (ID, source name, or `root`). It validates
the target through the host, reuses the chat tab, and never creates a creature
or sends a message. It rejects unavailable targets and returns `false` for
cancelled navigation or a host/account change during lookup.

`SDK_VERSION`, `satisfiesRange`, `defineExtension`, `useExtension`,
`useOwner`, `useOverlay`, `useWidget`, `useMessageBlock`, `useMessage`, `useFileView`, `useGraphNode`, `OwnerCallError`, `notifyDesktop`, `openExternal`,
`hostInfo`, `useHost`, `useSession`, `useCreature`,
`useSessionEvents`, `useWorkContext`, `useLocale`, `useTheme`, `THEME_TOKENS`, `notify`,
`ActionButton`, `SettingsGroup`, `SettingsRow`,
`confirm`, `openTab`, `FRAME_PROTOCOL`, `FRAME_MESSAGES`, `FRAME_SUPPORTED`,
`FrameIsolationUnsupportedError`, `createFrameBridge` (the dashboard side of
the frame protocol; frame pages use `window.kt` instead).

### Observed session work

`useWorkContext()` returns a read-only Vue computed ref reflecting the aggregate
activity of the **dashboard's active session tab**.

Unlike `useSession()`, which accesses the session surrounding the calling component,
`useWorkContext()` follows the focused tab and returns `null` when that tab is not an
active live-session attach view (such as Settings, the catalog, or an offline saved-session tab).
It aggregates the chat and attention facts across observed creatures in that
session (excluding channel tabs) without starting a separate session monitor.
After switching dashboard hosts, it returns `null` until the focused session is
bound to the selected host; events from an old binding are not relabeled as new-host work.

Companions can use `useWorkContext({ retainLast: true })` to keep observing the
last focused live-session tab while visiting a preview or Settings. Tracking
starts with the extension host, before the companion mounts. Focusing another
live session changes the binding; closing its tab or switching hosts clears it.
This observes the existing chat connection and does not open a background monitor.

An explicit `target` ref/getter contains `{sessionId, creatureId?, label?}`.
The observer retains a scoped chat connection without opening or focusing a tab;
its selected speaker does not change when the visible chat selects another Agent.
`enabled` may be a boolean, ref or getter. Disabling or disposing the effect scope
releases that connection. This can read a conversation while its UI tab is closed,
but never starts a creature or a model turn. The caller owns target validity and
must update its session ID after graph changes. A failed resolution returns null.

On supported desktop shells, retained observations accept explicit selection
from focused chat popouts. Background events and settings/overlay focus do not
change the selected conversation. `openTab` and `openChat` called from an overlay
route navigation to the main window.

`includeSpeech: true` additionally exposes `speech`, an ephemeral snapshot of the
selected creature's live reply output: `{ stream, sequence, text, active, at }`.
`text` is only the latest chunk's last 256 UTF-16 code units; `at` is its local
receipt time in milliseconds. A changed `stream` establishes a new baseline and
`sequence` deduplicates repeated snapshots. Inactive snapshots clear the text.
Consumers must expire stale chunks and stop on disconnect, selection changes or
`active: false`. This opt-in does not expose the transcript, replay history,
reasoning, tools or another creature's output, and does not create an LLM call.

| Field | Meaning |
|---|---|
| `hostId` | The session binding's host ID (matching the selected dashboard host), or `null` for the same-origin host. |
| `sessionId` | Target session or graph ID of the active attach tab. |
| `label` | Tab display label, falling back to its target ID. |
| `creatureId` | Selected creature target within that session; empty on channel tabs. |
| `connected` | Whether the bound chat WebSocket is open. A disconnected snapshot is not a fresh outcome. |
| `status` | Current work state: `'idle'`, `'running'`, `'waiting'`, `'ready'`, or `'failed'`. |
| `busy` | Whether any observed creature is processing or awaiting background work, independent of pending input. |
| `started` | In-memory counter of observed live idle-to-busy transitions. |
| `completed` | In-memory counter of live work settlements with no pending input. Closing a question, history replay, and restored snapshots do not increment it. |

#### Status Precedence

1. **`waiting`**: An input prompt is awaiting user response. Takes precedence whenever input is required, and can coexist with `busy: true` or `busy: false`.
2. **`running`**: Observed creatures are actively working or background jobs are in progress (`busy: true`).
3. **`ready` / `failed`**: The outcome of the most recently settled work. `ready` marks observed work settlement, rather than an attention-level completion counter or a guarantee that a final response turn has finished (for example, a background job can complete before an auto-wake reporting turn begins).
4. **`idle`**: No active work or pending input.

Settled outcomes (`ready`/`failed`) remain in the snapshot after work finishes; consuming components choose their own display lifetimes.

#### The `started` Counter

The `started` counter increments exclusively on live `processing_start` events that transition a session from idle to busy. It is not advanced by historical replays, reconnected session snapshots, or optimistic composer state.

Use increases in `completed` to trigger a new result cue; a transition from `waiting` to a retained `ready` outcome alone is not a new result. The same reset and binding rules apply to both counters.

Consuming components should establish a fresh baseline upon mounting, switching hosts or sessions, scope disposal, or whenever the counter decreases. Do not persist this counter as a task ID or replay past cues from it. Only host-observed sessions are covered.

For automated testing, `createMockHost({ work: snapshot })` accepts initial work snapshots, and updating `host.state.work` drives consumers directly.

### Settings UI and localization

Package settings sections automatically inherit the host settings layout (outer title, description, width, and padding). Custom contributions should render directly within this container without duplicating the page header.

Import shared Vue controls from `@kohakuterrarium/ui-sdk`:

- `SettingsGroup`: Groups related setting rows into a captioned card matching built-in settings. Props: `title`, `description`. Slots: default (content rows), `action` (card-level action button).
- `SettingsRow`: Renders an individual setting row. Props: `title` (required), `hint` (optional string), `status` (optional authored status text), `tone` (`'muted' | 'ok' | 'warn' | 'error'`, controls status text color), `inline` (boolean; preserves horizontal layout on narrow screens). Slots: default (interactive controls), `detail` (additional setting details rendered within the text column below the hint). Note that `status` is authored text, not an enum.
- `ActionButton`: Standardized button component. Props: `variant` (`'primary' | 'secondary' | 'ghost' | 'danger'`), `size` (`'sm' | 'md'`), `disabled`, `type`, `icon`. Slots: default (label). Events: `click`.

The testing mock exports semantic doubles of these controls. Use the public `THEME_TOKENS` for custom styling rather than internal host CSS classes, and verify layouts across light, dark, keyboard, and narrow screen viewports.

`useLocale()` provides the active locale. Packages supply their own translation dictionaries. Authored UI text—such as labels, tooltips, confirmations, and error envelopes—should be localized. User-imported names and raw backend diagnostics should remain unlocalized data. Locale changes should update UI strings reactively without interrupting active animations or resetting transient message timers.

Application settings are distinct from session settings. To open or focus a specific extension settings section, use the SDK's **named export**:

```js
import { openTab } from "@kohakuterrarium/ui-sdk"

const openPetSettings = () => openTab({
  kind: "settings",
  id: "settings",
  section: "ext:virtual-pet/pets",
})
```

The section key follows `ext:<installed-package-name>/<section-id>`. When constructing it inside a contribution component, `useExtension().package` supplies the installed name dynamically, ensuring deep links work even if the package is renamed at install time. Repeated calls will focus that section even if the Settings tab is already open.

*(Note: `kt.openTab("tab-id")` is reserved for opening custom tab contributions declared by your package, and takes a simple string ID rather than an options object).*

### Overlays

An `overlay` is drawn in a layer above the whole app and stays while the
user moves between pages and tabs. Declare it in the manifest:

```yaml
contributes:
  - kind: overlay
    id: pet
    label: "Desk pet"
    anchor: bottom-right     # top-left | top-right | bottom-left | bottom-right | center
    width: 160               # pixels, default 320
    height: 160              # default 240
    draggable: true          # default true
    resizable: false         # default false
    clickThrough: false      # default false
    defaultVisible: true     # default true
    surface: app             # app | window (window: a native desktop window, see below)
    alwaysOnTop: true        # window surface only, default true
    windowReady: false       # opt in to ready() presentation handshake
    contentPlacement: false  # preserve transparent margins and content-sized geometry
```

```js
const Pet = { template: `<img src="${kt.assetUrl("pet.png")}" alt="Pet">` }
kt.registerOverlay("pet", Pet, { anchor: "top-left" })   // options override the manifest
kt.showOverlay("pet"); kt.hideOverlay("pet"); kt.toggleOverlay("pet")
kt.isOverlayVisible("pet")  // reactive visibility, including a native window still loading
```

Inside the component, `useOverlay()` returns `visible` and `bounds` (refs),
`show()`, `hide()`, `toggle()`, `move(left, top)`, `resize(width, height)` and
`startDrag(event)`, `mode` (`app` or `window`) and `setHitRegions(regions)`.
Regions are up to 16 `[x, y, width, height]` rectangles in overlay-local CSS
pixels; `[]` passes all input through and `null` restores the normal host
behavior. Use them for transparent canvas/iframe content whose DOM box is larger
than its visible content. In-app movement then clamps the content, allowing
transparent margins outside the viewport. Native windows use the same regions
for mouse pass-through.

`await getViewport(x, y)` returns the visible `[left, top, width, height]` in
overlay-local CSS pixels. Use it to keep menus inside the host viewport, or
the monitor work area at `(x, y)` for native windows. A transparent overlay
can extend beyond that area. Older desktop shells return `null`; fall back to
the overlay's own dimensions in that case.

An optional `controller` component in `registerOverlay` options is mounted once
in the main window while the package is loaded, including when the overlay is
hidden or rendered in its own window. It receives `useExtension()` but no
`useOverlay()` context. Use it for lightweight work/command forwarding and
cleanup, not a second renderer.

- By default the host draws a title bar with a hide button and, when
  `resizable`, a resize grip. With `clickThrough: true` the host draws no
  chrome and the overlay does not catch the mouse; only elements with the
  class `kt-overlay-hit` do. Call `startDrag(event)` from a `pointerdown`
  handler on such an element to let the user move it.
- The overlay loads the first time it is shown. Position, size and visibility
  are remembered per host in the browser; Settings → Overlays lists every
  overlay with a switch and "Reset position".
- Settings → Overlays also offers an expandable configuration section when the
  same package declares exactly one settings contribution. It loads only when
  expanded, including before the overlay has ever been shown. If a package has
  several settings sections, select a local ID at registration with
  `kt.registerOverlay("pet", Pet, { settingsSection: "preferences" })`. This
  explicit link becomes available after the entry loads; cross-package IDs are
  rejected.
- `startupGroup: pet` opts into the host's single-pet selection. **Settings →
  Overlays → Pet** owns the selected type and a separate display switch. Showing
  another pet replaces the current pet; changing type while hidden keeps it
  hidden. Closing a pet persists across reloads and restarts. Individual package
  settings configure appearance and behavior; they can link to the host settings
  with `openTab({ kind: "settings", id: "settings", section: "overlays" })`.
  Replacement waits for the previous native window to close, including switching
  the same pet back into the app; a failed close exposes Retry instead of
  displaying two pets.
- Legacy preferences first select an explicitly visible pet, then a pet that
  was visible by default without an explicit hide override. Hiding only Live2D
  therefore preserves a still-visible sprite pet. If no pet was visible, an
  explicit hidden choice stays hidden; only fresh preferences use
  `startupFallback: true`. Multiple visible pets migrate deterministically to one.
  Selection and visibility are scoped per host/user and backed by the debounced
  UI-preference store. Backend preferences are restored before migration and
  defaults, including when only the host-verified Virtual Pet is enabled: its
  effective `pet` group comes from the host's shared contribution policy.
  Disabled packages are not rendered, and a missing selected package does not
  silently select another pet. An inline entry
  can consume its one-shot fallback with `kt.consumeStartupFallback(id)` to
  initialize an appearance. Other startup groups retain their once-per-run
  fallback behavior.
- Overlays run inline in the dashboard origin, with the same trust as other
  contributions.

#### Desktop window overlays

An overlay with `surface: window` is drawn in its own frameless, transparent
window on the desktop when the installed app (Tauri shell) hosts the
dashboard. Everywhere else (browser, `kt app`) it is drawn in the app layer
exactly like a `surface: app` overlay, so the same component works on every
host.

- Third-party packages require consent: the user must switch on **Settings → Overlays →
  Show on the desktop** for that overlay. Until then it stays in the app layer. The host-reviewed built-in
  Virtual Pet can default to desktop presentation; its exact manifest and UI
  digest are checked by the host. Neither option below grants that permission.
- `windowReady: true` retains the in-app renderer until it calls `ready()`,
  creates a hidden native renderer, and presents it only after that renderer
  also calls `ready()`. Call `ready(false)` when app content becomes unavailable.
  Failures and timeouts keep the in-app fallback with an explicit retry.
- `contentPlacement: true` preserves a content-sized window's native position
  and size while part of it remains reachable. It does not periodically shrink
  or pull transparent margins back inside the screen. Use `getViewport()` to
  keep menus visible. Without this option, the shell fits the full window into
  a monitor work area. Shells missing the required capabilities use the app layer.
- `alwaysOnTop` keeps it above other applications; `anchor`, `width` and
  `height` give its first position on the primary monitor, and the shell
  remembers where the user moved it.
- With `clickThrough: true` the window catches the mouse only over elements
  with the class `kt-overlay-hit`; the rest of the window lets clicks through
  to whatever is underneath. Call `startDrag(event)` from a `pointerdown`
  handler on such an element to move the window. Shells without reliable global
  pointer coordinates (including Wayland) keep these overlays in the app layer.
- Without `clickThrough` the host draws a title bar that drags the window
  and hides the overlay.
- In a window overlay `move(left, top)` and `resize(width, height)` take
  logical pixels, and `hide()` closes the window. Resizing preserves native
  bottom-center anchor; placement uses shell geometry rather than WebView `screenX/Y`.
  Reset position recenters content-sized overlays; other overlays return to their
  declared size and anchor. Pending resets apply on the next native opening.
- The window loads the same dashboard origin and session cookie as the main
  window. The shell only lets an overlay window move, resize and close
  itself; it cannot open other windows or use the app's other native
  commands.

### Commands and shortcuts

A `command` contribution adds a command to the search (Ctrl+K) and,
optionally, an in-app key combination:

```yaml
contributes:
  - kind: command
    id: toggle-pet
    label: "Toggle desk pet"
    icon: i-carbon-paw
    keywords: "cat overlay"          # extra search words
    shortcut: "Ctrl+Alt+P"           # needs Ctrl, Alt or Meta; one key (A-Z, 0-9, F1-F12)
```

```js
kt.registerCommand("toggle-pet", () => kt.toggleOverlay("pet"))
```

The command is found before the package loads; running the command (or
pressing its shortcut) loads the package, then calls the handler. A failing
handler shows an error toast. `Ctrl` also matches `Cmd` on macOS. A shortcut
that the app (`Ctrl+K`, `Ctrl+Shift+0`, `Ctrl+1`…`Ctrl+6`)
or an earlier command already owns is ignored with a console warning. These
shortcuts work while the app window has focus; system-wide shortcuts are a
desktop-shell feature.

### Dock panels

Every `panel` is in the **More** menu of the session dock (and a row in the
phone menu); `dock: true` gives it a dock button instead. It opens as the
floating widget, titled with the panel's `label`, and can be pinned to the side
view like the built-in widgets. The panel shows its content only while the
creature of the open conversation has its plugin loaded, and says so otherwise.

```yaml
- kind: panel
  id: queue
  label: Queue
  icon: i-carbon-task
  owner: plugin:job_queue
  dock: true
```

### Status items

A `status-item` is a small segment in the session bar. The host places it,
orders it and caps its width; the component draws the content and handles its
own clicks (use `el-popover` for a popup).

```yaml
- kind: status-item
  id: branch
  label: Git branch
  side: left          # left | right (default right)
  maxWidth: 120       # 24..320 px (default 160); overflow is clipped
  order: 10           # lower first within a side
```

```js
kt.registerStatusItem("branch", {
  setup() {
    const owner = useOwner()
    return { owner }
  },
  template: `<span>{{ owner.state.value?.branch ?? "—" }}</span>`,
})
```

A status item shows state that its owner (package backend) keeps; it does not
read or change session content.

### Actions

An `action` adds a button or a menu entry to the surfaces it names. The host
calls the handler with a read-only description of the thing acted on. An
action never changes stored content: the owner (package backend) does the work.

```yaml
- kind: action
  id: translate
  label: Translate
  icon: i-carbon-translate
  targets: [message, tab]   # message | composer | tab | rail-item | file | graph-node | graph-edge
  roles: [assistant]        # message only: assistant | user | tool | system (default assistant)
```

```js
kt.registerAction("translate", async (ctx) => {
  if (ctx.target === "message") await kt.api.post("translate", { text: ctx.text })
})
```

| Target | Shown as | Context passed to the handler |
|---|---|---|
| `message` | a button in the hover bar of a message with a matching role | `id`, `role`, `text`, `turn`, `tab` |
| `composer` | a button in the message box toolbar | `tab`, `draft`, `setDraft(text)`, `insertText(text)` |
| `tab` | a row in the tab's right-click menu | `id`, `kind`, `label` |
| `rail-item` | a row in the rail item's right-click menu | `id`, `name` |
| `file` | a row in the workspace file tree's right-click menu | `path`, `name`, `isDirectory`, `node` (the machine that holds it, `_host` for this server) |
| `graph-node` / `graph-edge` | a row in the graph's right-click menu | `kind`, `id`, `name`, `sessionId` |

The composer context only fills the draft the user is typing; nothing is sent
until the user sends it. Content that must reach the agent or the stored
session goes through a backend plugin hook instead.

### Message renderers

A `message-renderer` draws a code fence in an assistant reply as a component.
It is the display half of a new answer format: a backend plugin teaches the
model the format, the model writes it as ordinary text, and the renderer draws
it. The stored reply keeps the fence as written, so the CLI and the session
store show the raw text.

```yaml
- kind: message-renderer
  id: poll
  renderer: demo.poll   # dotted id; the fence info string is exactly this
```

````
```demo.poll
{"question": "Which database?", "options": ["SQLite", "Postgres"]}
```
````

```js
import { defineExtension, useMessageBlock } from "@kohakuterrarium/ui-sdk"

kt.registerMessageRenderer("poll", {
  setup() {
    const block = useMessageBlock() // { id, source: Ref<string>, say(text) }
    return { block }
  },
  template: `<button @click="block.say('SQLite')">{{ block.source.value }}</button>`,
})
```

Rules the host applies:

- **Closed fences only.** A fence still streaming stays raw text until its closing
  line arrives, so the component never sees half a payload.
- **Fallback.** If the renderer is not registered the fence shows as an ordinary
  code block. A component that cannot parse its `source` should draw the raw text.
- **Untrusted payload.** `source` is text the model wrote. Parse it as data; never
  insert it as HTML. Anything that needs the backend goes through `useOwner()`.
- **Replies back.** `say(text)` sends `text` as a normal user message, so the agent
  and the stored session see it. A text beginning with `/` is refused.
- **Pairing.** The renderer id is announced in `client_hello`. A plugin lists it in
  `prompt_renderers` and returns its prompt part from `presentation_contribution`
  only while the id is attached, so the model is told about the format only when it
  can be drawn. `examples/ui-extensions/poll-block` is a complete package.

### Message decorators

A `message-decorator` adds display above (`header`) or below (`footer`) a
message: a cost line, a badge, a translate toggle. It sits beside the message,
never inside its text, and cannot change the message or what is stored. State
that must persist is kept by the owner (package backend) or a plugin hook.

```yaml
- kind: message-decorator
  id: cost
  position: footer      # header | footer (default footer)
  roles: [assistant]    # assistant | user | tool | system (default assistant)
  maxHeight: 60         # 16..400 px (default 120); taller content scrolls
```

```js
import { useMessage, useOwner } from "@kohakuterrarium/ui-sdk"

kt.registerMessageDecorator("cost", {
  setup() {
    const message = useMessage() // read-only ref: { id, role, text, turn, tab }
    const owner = useOwner()
    return { message, owner }
  },
  template: `<small>{{ owner.state.value?.costs?.[message.id] ?? "" }}</small>`,
})
```

The host shows at most three decorators per package on one message.

### File views

A `file-view` shows a workspace file in your component instead of the code
editor. It is a read-only presentation of the open buffer: editing, saving and
the stored file stay with the code editor.

```yaml
- kind: file-view
  id: table
  label: Table
  icon: i-carbon-table
  patterns: ["*.csv", "*.tsv"]   # "*.ext" matches the end of the base name; others match exactly; case-insensitive
  defaultView: false             # true opens matching files in this view first
```

```js
import { useFileView } from "@kohakuterrarium/ui-sdk"

kt.registerFileView("table", {
  setup() {
    const file = useFileView() // read-only ref: { path, name, content, language }
    return { file }
  },
  template: `<pre>{{ file.content }}</pre>`,
})
```

A button per matching view appears in the editor toolbar; clicking the shown
view again returns to the code editor. The content follows the buffer, so an
agent edit or the user's typing updates the view.

### Graph badges and panels

A `graph-badge` is a small component on graph nodes; a `graph-panel` is a
section under **Details** of an opened creature or channel, or in the card of
a group. Both read the node through `useGraphNode()` and name the node kinds they apply to.

```yaml
- kind: graph-badge
  id: health
  nodes: [creature]            # creature | channel | group (default: all three)
- kind: graph-panel
  id: history
  label: History
  nodes: [creature, channel]
```

```js
import { useGraphNode, useOwner } from "@kohakuterrarium/ui-sdk"

kt.registerGraphBadge("health", {
  setup() {
    const node = useGraphNode() // read-only ref: { kind, id, name, sessionId }
    const owner = useOwner()
    return { node, owner }
  },
  template: `<span>{{ owner.state.value?.health?.[node.id] ?? "" }}</span>`,
})
```

Badges are not drawn when the canvas is zoomed far out. Graph actions
(`graph-node`, `graph-edge`) receive the same `{ kind, id, name, sessionId }`.

### Tray items

A `tray-item` adds an entry to the desktop app's tray icon menu, between Show
and Quit. Choosing it runs the handler. It works only in the desktop app;
elsewhere it is ignored. The shell shows at most 12 items with labels of up to
60 characters, and the page must be open (the window can be hidden in the tray)
because the handler runs in it.

```yaml
- kind: tray-item
  id: pause
  label: Pause the bot
```

```js
kt.registerTrayItem("pause", async () => {
  await kt.api.post("pause", {})
})
```

### Browser dictation

Add a `voice-recognizer` under `ui.contributes` to use the existing microphone and text box. Each entry names one recognizer the user can select in **Settings → Voice** on this browser. Its entry loads on demand when the recognizer is first needed, not when a contribution renders.

```yaml
- kind: voice-recognizer
  id: dictation
  label: Browser dictation
```

Register the same ID declared in the manifest in the package entry. Only declared IDs can be registered. Here `transcribe` is your own on-device decoder:

```js
const recognize = async ({ samples, language, words = [], signal }) => {
  return transcribe(samples, { language, words, signal })
}
kt.registerVoiceRecognizer("dictation", recognize)
```

`samples` is a copy of one finished recording (mono 16 kHz `Int16Array`). `language` is a hint and may be empty. Return the final text, stop work when the signal aborts, and throw on failure. The signal aborts when the user cancels or the package unloads; a pending call rejects then even if the recognizer ignores the signal. KT handles insertion and retry. Use `kt.onDispose` to release workers and models. A recognizer runs inline only (`isolation: frame` is rejected) and exists only while its package's UI is enabled and loaded.

`words` is an optional list of spelling hints from the user's vocabulary and names at the microphone. Ignore unsupported hints. Return only speech, never the list itself: in a voice conversation KT sends text automatically after a pause. KT supplies complete segments and handles silence detection; recognizers need not stream. Return an empty string for silence, not for a failed request.

#### Live preview (SDK 1.4)

`recognize` is always required. To show provisional text above the message box during ordinary dictation, pass a `live` function as the third argument to the same registration (`kt.registerVoiceRecognizer("dictation", recognize, { live })`). Keep one registration per recognizer id, since the first registration wins:

```js
const live = async ({ audio, language, words = [], signal, preview }) => {
  const chunks = []
  let length = 0
  for await (const chunk of audio) { // Int16Array, 16 kHz mono; ends at EOF when recording closes
    chunks.push(chunk)
    length += chunk.length
    // Feed your streaming session here; optionally call preview(text) with the full text so far.
  }
  signal.throwIfAborted()
  const all = new Int16Array(length)
  for (let i = 0, at = 0; i < chunks.length; i++) {
    all.set(chunks[i], at)
    at += chunks[i].length
  }
  return transcribe(all, { language, words, signal }) // final text for the whole recording, after EOF
}
```

- `live({ audio, language, words, signal, preview })` returns a `Promise<string>` with the complete final text of the whole recording. `audio` is an `AsyncIterable` of mono 16 kHz `Int16Array` chunks. Read `audio` through to EOF — it ends when the recording closes — before resolving; resolving before EOF fails the call. `language`, `words` and `signal` mean the same as for `recognize`; return only speech (an empty string for silence), never the hints list.
- `preview(text)` is optional. Pass the **full** current preview text, not a delta; pass `""` to clear it. KT shows non-empty preview text above the message box only while recording or writing; it is never inserted into the draft and never sent on its own. Previews after cancel or unload are ignored. You can omit `preview` calls altogether.
- KT calls `live` only for ordinary dictation with a browser recognizer, starting once the recording reaches 0.4 s (6,400 samples at 16 kHz) without waiting for another chunk; later chunks and closing audio arrive through `audio`. Recordings shorter than 0.4 s are still discarded. Voice conversations (**Talking**) never call `live` and keep passing whole segments to `recognize`. `live` can run concurrently with `recognize` or another `live` call, so serialize shared model state yourself and do not let overlapping calls switch models mid-request.
- Recognizers registered without `live` (including SDK 1.3 packages) get the complete recording in `recognize` when recording stops. Retrying a failed or discarded recording — with its original source or a one-time destination — always transcribes the finished recording as a whole (`recognize` for a browser recognizer), never through `live`.
- If `live` fails early, KT keeps recording, does not retry it automatically, and reports the failure when the user stops, keeping the recording for manual whole-recording retry. Throw on failure, and stop work when `signal` aborts; as with `recognize`, a pending call rejects on cancel or package unload even if you ignore `signal`. Cancelling cannot take back audio chunks already yielded into `audio` (your engine may already have processed them): stop consuming `audio`, release the session and discard late results.

Use trusted packages: the extension receives audio and hints. Disclose any forwarding to other services. KT does not automatically upload failed browser recordings; the user can explicitly retry a recording on the host.

### Notification channels

A `notification-channel` handler is called whenever the dashboard raises an
attention event: a creature waiting for the user, or a turn that finished. Use
it to forward the event to a chat app or webhook. It follows the user's
"notify when waiting / when finished" settings and runs in the open dashboard
page, so it sees events only while the page is open. Delivery that must not
depend on a browser belongs in a backend plugin (`on_event`).

```yaml
- kind: notification-channel
  id: webhook
```

```js
kt.registerNotificationChannel("webhook", async (event) => {
  // event: { kind: "waiting-input" | "completed", title, body, target }
  await kt.api.post("notify", event)
})
```

A failing handler is logged once and never affects other channels.

### Frame isolation

A contribution with `isolation: frame` is a web page (`frame:` in the `ui:` block)
that runs in an iframe with `sandbox="allow-scripts"`. The page has an opaque
origin: it cannot read the dashboard's DOM, cookies, local storage or tokens,
cannot navigate or open windows, and cannot make network requests of its own. It
talks to the dashboard only through `window.kt`, which the host injects before the
page's own scripts. Use it for code you do not fully trust, such as a package from
a marketplace.

```yaml
ui:
  frame: ui/frame.html
  contributes:
    - kind: tab
      id: board
      label: Board
      isolation: frame
```

```html
<!-- ui/frame.html -->
<link rel="stylesheet" href="style.css">
<div id="app"></div>
<script src="app.js"></script>
```

```js
// ui/app.js (a classic script)
async function start() {
  const ctx = await kt.ready // { package, id, locale, dark, tokens, subject }
  const data = await kt.api.get("items") // /api/ext/<package>/items
  const result = await kt.owner.call("reset", {}) // the contribution's owner
  const show = (state) => (document.querySelector("#app").textContent = JSON.stringify(state))
  kt.owner.onState(show)
  kt.notify("saved", "success")
}
start()
```

| `window.kt` | Purpose |
|---|---|
| `ready`, `context`, `onContext(fn)` | package, locale, `dark`, theme `tokens`, and `subject`: the message block, message, file or graph node the contribution is drawn for |
| `api.get/post/put/patch/delete(path, data?)`, `api.request({method, path, data})` | the package's own API only; any path outside it is refused |
| `owner.call(action, args)`, `owner.state`, `owner.onState(fn)`, `owner.on(event, fn)` | the owner RPC and pushes |
| `notify(message, kind?)`, `openTab(id)`, `say(text)`, `resize(height)` | toast, open one of the package's own tabs, send a user message (message renderers), size an inline frame |

What the host enforces:

- **Content security policy.** Scripts, styles, images and fonts load only from
  the package's asset folder (relative URLs resolve against it); `connect-src`,
  `frame-src` and `object-src` are `'none'`, and `eval` is blocked. The page's own
  `<base>` and CSP tags are dropped.
- **Classic scripts only.** ES module scripts need cross-origin access the opaque
  origin does not have; bundle the page into classic scripts or inline scripts.
- **One message protocol** (`kt-ui-frame/1`) with checked shapes: sizes, paths and
  message lengths are bounded, only messages from this iframe's window are read,
  and at most 32 requests may be in flight.
- **Window overlays** are frames too, so a framed overlay never shares the page's
  origin; it still needs the user's consent to open its own native window.

A frame contribution is not loaded through `entry`; a package may mix inline
contributions (from `entry`) and frame contributions (from `frame`).

### Host services

Calls that use the desktop shell when there is one and a sensible browser
fallback otherwise:

| Call | Behaviour |
|---|---|
| `notifyDesktop(title, body?)` | system notification in the desktop app; an in-app toast elsewhere. Resolves `"native"` or `"toast"`. |
| `openExternal(url)` | opens `http(s):` and `mailto:` links outside the app. Resolves `false` for any other scheme. |
| `hostInfo()` | `{ kind: "tauri" \| "pywebview" \| "browser" }` |
| `kt.storage.get(key, fallback?)`, `.set(key, value)`, `.remove(key)` | JSON values in this browser/profile, separate for each package; kept in memory when storage is blocked. |
| `await kt.preferences.get(key, fallback?)`, `.set(key, value)`, `.remove(key)` | Inline extensions only: infrequent JSON settings, scoped per package, using KT's hybrid UI preferences. Reads use local values first and await the backend fallback; writes are locally immediate and debounced to the current host's UI preference store. |

`useOwner()` returns:

| Member | Meaning |
|---|---|
| `state` | ref: the owner's `ui_state()`, replaced by every `"state"` push |
| `status` | ref: `idle` / `loading` / `ready` / `absent` (owner not loaded) / `error` |
| `error` | ref: last error message |
| `call(action, args)` | runs `ui_call`; rejects with `OwnerCallError` (`code`, `status`) |
| `on(event, fn)` | other pushes; `"*"` receives `(event, data)`; removed with the component |
| `refresh()` | re-read `ui_state()` |

For runtime owners the scope is the session the component is mounted in
and its focused creature; it follows the user when the focus changes.

Renderers receive their block as a prop: tool renderers get `call` (the
tool-call record: `name`, `args`, `status`, `result`, …), trigger renderers
get `event` (`triggerName`, `triggerUiName`, `content`, `triggerContent`,
`channel`, `sender`). A trigger renderer matches the trigger id or the
trigger class's `ui_name`, so runtime-added triggers with generated ids
still find their renderer.

Widget renderers get `widget` (`id`, `renderer`, `version`, `title`,
`spec`, `state`, `surface`, `interactive`, `awaiting`, `closed`,
`fallback`) and `host` (`send(name, data)` sends a widget message,
`setState(patch)` saves state, debounced). Nested components reach the same
pair with `useWidget()`.

Colors and sizes come from CSS variables (`THEME_TOKENS`, e.g.
`--color-surface`, `--color-text`, `--kt-fs-body`); they follow dark mode.

## Writing the owner side

Every owner kind implements the same optional interface:

```python
from kohakuterrarium.modules.ui_owner import (
    OwnerArgumentError, OwnerForbiddenError, UIOwnerMixin,
)

class PackageUI(UIOwnerMixin):                     # referenced by ui.handler
    def ui_state(self, context=None) -> dict:       # sync or async
        return {"bound": self.bound}

    def ui_call(self, action, args, context=None):  # sync or async
        if action == "bind":
            if context.multi_user and not context.is_admin:
                raise OwnerForbiddenError("admins only")
            ...
            self.ui_emit("state", self.ui_state())   # push to subscribers
            return {"ok": True}
        raise OwnerArgumentError(f"unknown action {action}")

    def close(self):          # optional; or `async def aclose(self)`
        ...                   # release resources when the handler is replaced
```

- **Packages**: `ui.handler` names a class; one instance per host process
  is created on first use. It is rebuilt only when **that package's own**
  manifest changes (installing another package never touches it); the
  replaced instance's optional `aclose()` / `close()` is called.
- **Plugins, tools, triggers**: implement the methods on the class. The
  live instance on the addressed creature handles the call. `BasePlugin`,
  `BaseTool` and `BaseTrigger` already provide `ui_emit`. A trigger may
  set the class attribute `ui_name` to be addressable as
  `trigger:<ui_name>` whatever its runtime id is.
- `context` is passed to `ui_state` and `ui_call` when the method accepts
  it. It is a `UICallContext` (exported from `kohakuterrarium.api.ext`):
  `user_id`, `role`, `owner`, `creature_id`, `multi_user` (whether the host
  runs multi-user mode) and `is_admin` (the admin role under multi-user
  mode, else the admin token — the same rule as `require_admin`). Its `data_dir`
  is the caller's folder for the owner's files, created when missing; a plugin
  has the same one at `PluginContext.data_dir()`. On a WS
  subscribe, `ui_state(context)` runs once so the owner can refuse.
- **Errors**: raise `OwnerArgumentError` for a bad action or arguments
  (400 `bad_request`) and `OwnerForbiddenError` when the caller may not do
  it (403 `owner_forbidden`, an `error` frame on the socket; not logged as a
  failure). Any other exception is 500 `owner_failed` and is logged with its
  traceback.
- `ui_emit(event, data, user_id=None)` is a no-op until a UI subscribes;
  it may be called from any thread.

### Multi-user hosts (package owners)

A package owner is shared by every user of the host, so on a multi-user
host:

- `ui_state` and `ui_call` **must accept `context`**; otherwise every
  request, call and subscribe is refused with 403 `owner_not_multi_user`.
- A push is delivered only to the user named by `ui_emit(..., user_id=)`.
  An untargeted push reaches subscribers only on single-user hosts.

Runtime owners (plugin / tool / trigger) live in one user's engine, so
their pushes reach every subscriber of that creature.

### Code that runs beside the creatures (`ui.node`)

The creatures run in the server or in
[a process of their own](../reference/configuration.md#node-process-nodejson).
`ui.handler` always runs in the server, and `ui.api` does unless it uses
`current_engine`, so what looks at live creatures, or at anything your plugins
and tools keep in memory, goes into the module that `ui.node` names. It works
the same in both cases:

```python
# my_pkg/node.py                       (ui.node: my_pkg.node)
from kohakuterrarium.errors import NotFoundError

def bots(engine):
    return [c.name for c in engine.list_creatures()]

async def status(engine, *, creature):         # sync or async
    if creature not in engine:
        raise NotFoundError("That creature does not run")
    return engine.get_creature(creature).get_status()
```

```python
# my_pkg/api.py                        (ui.api: my_pkg.api:router)
from fastapi import APIRouter, Depends
from kohakuterrarium.api.ext import package_node

router = APIRouter()

@router.get("/bots")
async def bots(node=Depends(package_node)):
    return await node.call("bots")

# my_pkg/ui.py                         (ui.handler: my_pkg.ui:PackageUI)
class PackageUI:
    async def ui_state(self, context):
        return {"bots": await context.node.call("bots")}
```

A page of a package says in one line above it when `framework` in `kohaku.yaml` does not
name the running version of KohakuTerrarium, and how to update. It works all the same.

- A function takes the engine first, then keyword arguments. Arguments and
  answers are JSON data. Only public functions that the module itself defines
  can be called; an unknown name is a `NotFoundError`.
- A call without an answer after 30 seconds raises. The typed errors of
  `kohakuterrarium.errors` arrive as themselves (`NotFoundError` is 404,
  `InvalidRequestError` 400, `ConflictError` 409 in a route).
- `node.call(...)` asks for the creatures of the caller. On a host with user
  accounts, `node.call_all(...)` asks for those of every account and gives a
  list. It raises when one does not answer. Put it behind `require_admin`.
- Before you delete a file that a creature may use, ask, and delete only when
  the answer came and says that none does.
- `examples/packages/live2d_pet` is a complete package.

### Host-wide resources

Some package resources belong to the whole host, not to one user (a chat
bot bound to the host, a hardware device). Code inside a creature asks
whether it may use them:

```python
from kohakuterrarium.terrarium import host_resources_allowed

def use_the_device(context):  # ToolContext / PluginContext / bound trigger / Agent
    if not host_resources_allowed(context):
        raise PermissionError("Only an administrator may use the device.")
```

The answer comes from the engine's `host_resources` flag
(`Terrarium(host_resources=...)`, default `True`). A solo agent, or a
source not inside any engine, counts as allowed. On a multi-user host the
API layer sets the flag per user engine: `True` for admin users, `False`
for everyone else and for the anonymous slot, refreshed on each request so
a role change applies to the live engine. Single-user hosts, `kt run` and
the CLI keep `True`.

The built-in `budget` plugin is a working example (`ui_state()` plus a
`"state"` push after every turn and tool call).

## The owner RPC and push protocol

HTTP (normal auth layers apply; under required multi-user mode an
anonymous caller gets 401):

```
POST /api/extensions/owner/state
  {"owner": "plugin:budget", "session_id": "<graph id>", "creature_id": "<id or name>"}
  → {"owner": "plugin:budget", "state": {...}}

POST /api/extensions/owner/call
  {"owner": ..., "session_id": ..., "creature_id": ..., "action": "reset", "args": {}}
  → {"owner": ..., "result": ...}
```

`session_id` / `creature_id` are required for runtime owners and ignored
for `package:` owners. The creature must belong to that session on the
caller's own engine (per-user under multi-user mode), so a runtime owner
cannot be reached across sessions or users. A runtime owner declared by a
package whose UI is disabled is refused as well. Failures return
`{"detail": {"error": <code>, "message": ...}}`:

| Code | Status | Meaning |
|---|---|---|
| `owner_not_loaded` | 404 | no such owner in this scope (also: another session or user) |
| `owner_disabled` | 404 | the declaring package's UI is disabled |
| `owner_has_no_ui` | 404 | the owner implements neither method |
| `owner_forbidden` | 403 | the owner raised `OwnerForbiddenError` |
| `owner_not_multi_user` | 403 | package owner without `context` on a multi-user host |
| `bad_request` | 400 | `OwnerArgumentError`, or a malformed request |
| `owner_unsupported` | 501 | the node of the creature runs a KT version without plugin pages |
| `owner_failed` | 500 | any other exception from the owner |

Pushes use one dedicated, multiplexed WebSocket per host,
`/ws/extensions/owner`:

```
client → {"op": "subscribe", "id": "s1", "owner": ..., "session_id": ..., "creature_id": ...}
client → {"op": "unsubscribe", "id": "s1"}
client → {"op": "ping"}
server → {"type": "subscribed", "id": "s1", "owner": ...}
server → {"type": "event", "id": "s1", "event": "state", "data": {...}}
server → {"type": "error", "id": "s1", "error": "owner_not_loaded", "message": ...}
server → {"type": "pong"}
server → {"type": "overflow", "dropped": 12}
```

A dedicated socket is used instead of the session chat socket because
package owners have no session, and because one socket then carries every
owner on the page with its own small protocol. The client re-subscribes
after a reconnect.

Each socket queues at most 256 outgoing frames. When a slow client falls
behind, the **oldest** queued frames are dropped and the next frame is
`overflow`; the dashboard then re-reads the state of every owner on that
socket. If the server cannot send at all, the socket session ends and its
subscriptions are removed.

## Loading, assets and security

- `GET /api/extensions/ui` lists every UI package with its contributions,
  `enabled`, `choice`, `error` and `dev_url`.
- Contributions are registered as soon as the listing arrives, so
  launchers appear at once; the entry, styles and bundles load when a
  contribution first renders.
- Assets are served from `/api/ext/<pkg>/ui/<token>/<path>`. The token is
  short-lived (6 h), signed per process **for one package**, minted by
  `POST /api/extensions/ui/asset-token` `{"package": "<pkg>"}`, and only
  opens GET/HEAD on that package's asset paths (a token for one package is
  refused for another with 403 `asset_token_invalid`). It sits in the path
  so relative imports keep it. The dashboard renews tokens before they
  expire and re-imports an entry once with a fresh token if loading fails.
- The installed-package scan and the enable choices are cached for about
  2 s; installs, uninstalls and enable toggles take effect at once, other
  manifest edits within that window.
- Each contribution renders inside an error boundary: a crash shows an
  error card with Retry and never breaks the dashboard.
- Extension JS runs in the dashboard origin with full access, the same
  trust as the package's Python code.
- **Enable/disable**: Library → Installed shows "contributes UI" and a
  switch (`PUT /api/extensions/ui/<pkg>` `{"enabled": true|false|null}`,
  admin-gated). An installed package is enabled until it is switched off,
  with and without user accounts.
- Switching to another host (or user) drops that host's extensions and
  loads the new host's set.
- The raw `ui.api` router is a **fallback** for what the owner RPC cannot
  express (file downloads, streaming). It is served under
  `/api/ext/<pkg>/` with the host's auth and state; when the host requires
  user accounts, an anonymous request gets 401 before reaching the package.
  Use the helpers in `kohakuterrarium.api.ext` (`current_service`,
  `package_node`, `current_engine`, `studio`, `current_user`, `require_user`,
  `require_admin`, `caller_is_admin`, `package_name`) instead of importing
  `api.auth`.
- Reach creatures through `current_service` or
  [`ui.node`](#code-that-runs-beside-the-creatures-uinode). A router with a
  route that depends on `current_engine`, or whose module imports
  `LocalTerrariumService`, works too: when the creatures run in a
  process of their own, all its routes run there, WebSockets and streams
  included. It then shares no memory with `ui.handler` or the server
  (`request.app.state`), and it knows neither the creatures of connected machines nor those of
  other accounts (`call_all` answers 501 there when the host has accounts).
- The Element Plus copy given to extensions has its `:root` / dark-mode
  theme variables removed at build time, so the dashboard's theme wins.

## Developer workflow

```bash
kt extension new my-ext --ui      # settings section + plugin side panel, both with useOwner()
kt install ./my-ext -e
kt serve
```

- Edit `ui/index.js` and reload the page. Python changes are picked up
  when `kohaku.yaml` changes (or on restart).
- With a bundler: `npx vite` in the package and run the dashboard with
  `KT_UI_DEV=my-ext=http://localhost:5174/ui/index.js`. The generated
  `vite.config.js` keeps the shared modules external.
- Tests: `npm install && npm test`. `ui/test/kt-sdk/sdk-mock.js` is a test
  double of the SDK (`createMockHost({ owner: { state, actions } })`,
  `host.emit(event, data)`, `host.registered`, `host.ownerCalls`).

## Example: session-aware virtual pet overlay

The [`examples/packages/virtual_pet/`](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md)
package provides a complete reference implementation combining custom settings with an
application overlay:
- **Settings tab:** Uses `SettingsGroup`, `SettingsRow`, and `ActionButton` to import, preview, and manage Codex V1/V2 sprite sheets independently of any running session.
- **Companion overlay:** Uses `useWorkContext()` to mirror the active session's work state (busy, waiting for input, ready, failed) with animated sprite feedback.
- **Deep links:** Demonstrates opening extension settings programmatically from within the overlay.

For API contracts and design details, see [Observed session work](#observed-session-work) and [Settings UI and localization](#settings-ui-and-localization). For full setup, interaction gestures, and sprite format requirements, see the [package README](https://github.com/Kohaku-Lab/KohakuTerrarium/blob/main/examples/packages/virtual_pet/README.md).

## Built-in contributions

Core modules ship UI through the same records and `register(kt)` entry;
their entry is a lazy chunk of the dashboard itself
(`src/ext/builtin/`). The built-in **Budget** panel (`plugin:budget`)
shows turn / tool-call / walltime usage of the budget plugin.
