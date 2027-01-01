/**
 * Desktop host bridge: the one place the frontend talks to its native shell.
 *
 * Two shells embed this page: pywebview (`kt app`) exposes `window.pywebview.api`
 * and Tauri (the installed app) exposes `window.__TAURI_INTERNALS__.invoke`. Both
 * implement the same operations under the same snake_case names. A plain browser
 * has neither, and every operation then reports "unavailable" instead of throwing.
 * Callers test capabilities, never the shell kind.
 */

import { shallowRef } from "vue"

export const DESKTOP_PROTOCOL = 1

const KIND_PYWEBVIEW = "pywebview"
const KIND_TAURI = "tauri"

/** The embedding shell, or ``null`` in a plain browser. */
export function hostKind() {
  if (typeof window === "undefined") return null
  if (window.pywebview?.api) return KIND_PYWEBVIEW
  if (typeof window.__TAURI_INTERNALS__?.invoke === "function") return KIND_TAURI
  return null
}

/** Whether a native shell is hosting this page. */
export function hasDesktopHost() {
  return hostKind() !== null
}

function call(name, ...args) {
  switch (hostKind()) {
    case KIND_PYWEBVIEW: {
      const fn = window.pywebview.api[name]
      return typeof fn === "function" ? fn(...args) : undefined
    }
    case KIND_TAURI:
      return window.__TAURI_INTERNALS__.invoke(name, args.length ? { args } : {})
    default:
      return undefined
  }
}

/** Whether the shell implements `name`. Tauri commands are assumed present. */
export function hostSupports(name) {
  switch (hostKind()) {
    case KIND_PYWEBVIEW:
      return typeof window.pywebview.api[name] === "function"
    case KIND_TAURI:
      return true
    default:
      return false
  }
}

let capabilitiesBridge, capabilitiesPromise
const nativeCapabilities = shallowRef(null)

/** Shell capabilities cached for the current native bridge. Missing fields mean unsupported. */
export function desktopCapabilities({ refresh = false } = {}) {
  const bridge = window.pywebview?.api || window.__TAURI_INTERNALS__?.invoke
  if (!bridge) return Promise.resolve(null)
  if (capabilitiesBridge !== bridge) {
    capabilitiesBridge = bridge
    nativeCapabilities.value = null
    capabilitiesPromise = null
  }
  if (!hostSupports("get_desktop_capabilities")) return Promise.resolve(null)
  if (refresh || !capabilitiesPromise) {
    const pending = (async () => {
      try {
        const value = await call("get_desktop_capabilities")
        const result =
          value?.surface === "desktop" && value.protocol === DESKTOP_PROTOCOL ? value : null
        if (capabilitiesBridge === bridge && capabilitiesPromise === pending)
          nativeCapabilities.value = result
        return result
      } catch {
        return null
      }
    })()
    capabilitiesPromise = pending
    void pending.then((result) => {
      if (!result && capabilitiesPromise === pending) capabilitiesPromise = null
    })
  }
  return capabilitiesPromise
}

/** Ask the shell to flash or bounce its window. Resolves ``false`` when it cannot. */
export async function requestDesktopAttention() {
  if (!hostSupports("request_desktop_attention")) return false
  try {
    return (await call("request_desktop_attention")) === true
  } catch {
    return false
  }
}

/** Open `url` in the system browser through the shell. Resolves ``false`` when it cannot. */
export async function openExternalViaHost(url) {
  if (!hostSupports("open_external")) return false
  try {
    return (await call("open_external", String(url))) === true
  } catch {
    return false
  }
}

/** Open the file at `path` under the agent's `/mnt/data` with the system's default app. Resolves ``false`` when the shell refuses it. */
export function openSandboxFile(path) {
  return callBoolean("open_sandbox_file", String(path))
}

/** Show a system notification through the shell. Resolves ``false`` when it cannot. */
export async function showDesktopNotification(title, body) {
  if (!hostSupports("show_notification")) return false
  try {
    return (await call("show_notification", String(title), String(body))) === true
  } catch {
    return false
  }
}

/**
 * Show a system notification with buttons (`[{ id, label }]`); the pressed one comes back as a
 * `kt:desktop-notification-action` page event carrying `token`. Resolves ``false`` when it cannot.
 */
export function showActionNotification(title, body, actions, token) {
  return callBoolean(
    "show_action_notification",
    String(title),
    String(body),
    actions,
    String(token),
  )
}

/** Take the notification `token` away again. Resolves ``false`` when the shell cannot. */
export function hideActionNotification(token) {
  return callBoolean("hide_action_notification", String(token))
}

/** Whether the shell starts the app at login, or ``null`` when it cannot say. */
export async function getAutostart() {
  if (!hostSupports("get_autostart")) return null
  try {
    const enabled = await call("get_autostart")
    return typeof enabled === "boolean" ? enabled : null
  } catch {
    return null
  }
}

/** Ask the shell to start (or stop starting) the app at login. Resolves the new state. */
export async function setAutostart(enabled) {
  if (!hostSupports("set_autostart")) return null
  try {
    const applied = await call("set_autostart", Boolean(enabled))
    return applied === true ? Boolean(enabled) : !enabled
  } catch {
    return null
  }
}

/** Whether closing the window keeps the app running in the tray, or ``null`` when the shell has no tray. */
export async function getCloseToTray() {
  if (!hostSupports("get_close_to_tray")) return null
  try {
    return (await call("get_close_to_tray")) === true
  } catch {
    return null
  }
}

/** Keep the app running in the tray when its window is closed. Resolves the state afterwards. */
export async function setCloseToTray(enabled) {
  if (!hostSupports("set_close_to_tray")) return null
  try {
    const applied = await call("set_close_to_tray", Boolean(enabled))
    return applied === true ? Boolean(enabled) : !enabled
  } catch {
    return null
  }
}

/** The system-wide shortcut that raises the app, or ``null`` when none is set or the shell has none. */
export async function getSummonShortcut() {
  if (!hostSupports("get_summon_shortcut")) return null
  try {
    return (await call("get_summon_shortcut"))?.shortcut || null
  } catch {
    return null
  }
}

/** Set (an accelerator string) or clear (``null``) the system-wide summon shortcut. Resolves ``false`` if it cannot be used. */
export function setSummonShortcut(shortcut) {
  return callBoolean("set_summon_shortcut", shortcut ?? null)
}

/** Show how much is `waiting` for the user (`held`: somebody stands still for it) and how many turns `failed`, are `running` and `finished` on the tray icon and taskbar entry; `tip` says it in the language of the page. */
export function setAttentionState({
  waiting = 0,
  held = waiting > 0,
  failed = 0,
  running = 0,
  finished = 0,
  tip = "",
} = {}) {
  const count = (value) => Math.max(0, value | 0)
  return callBoolean("set_attention_state", {
    waiting: count(waiting),
    held: Boolean(held),
    failed: count(failed),
    running: count(running),
    finished: count(finished),
    ...(tip && { tip: String(tip) }),
  })
}

/** Show these sessions (and optional localized labels) in the tray menu. */
export function setTraySessions({ waiting = [], sessions = [], labels } = {}) {
  const entries = (list) => list.map(({ id, label }) => ({ id: String(id), label: String(label) }))
  const payload = {
    waiting: entries(waiting),
    sessions: entries(sessions),
  }
  if (labels && typeof labels === "object") {
    payload.labels = Object.fromEntries(
      Object.entries(labels).map(([key, value]) => [key, String(value)]),
    )
  }
  return callBoolean("set_tray_sessions", payload)
}

/** Replace the extension items in the tray menu with `[{ id, label }]`. Resolves ``false`` if the shell has no tray menu. */
export function setTrayItems(items) {
  return callBoolean(
    "set_tray_items",
    (items || []).map(({ id, label }) => ({ id: String(id), label: String(label) })),
  )
}

/** Every shell setting with its current value, or ``null`` when the shell keeps none. */
export async function getShellSettings() {
  if (hostKind() !== KIND_TAURI || !hostSupports("get_shell_settings")) return null
  try {
    return (await call("get_shell_settings")) || null
  } catch {
    return null
  }
}

/** Apply a `{ key: value }` patch all-or-nothing. Resolves the full settings, or ``null`` when the shell refuses it. */
export async function patchShellSettings(patch) {
  if (hostKind() !== KIND_TAURI || !hostSupports("patch_shell_settings")) return null
  try {
    const result = await call("patch_shell_settings", patch)
    return result?.ok === true ? result.settings : null
  } catch {
    return null
  }
}

/**
 * How the backend process is doing: `{ state, port, pid, uptimeSec, restarts, memoryBytes, processes }`,
 * or ``null`` when the shell does not manage a backend.
 */
export async function getBackendStatus() {
  if (hostKind() !== KIND_TAURI || !hostSupports("get_backend_status")) return null
  try {
    return (await call("get_backend_status")) || null
  } catch {
    return null
  }
}

/** Restart the backend process and reload the app windows. Resolves ``false`` if a restart is already running. */
export function restartBackend() {
  return callBoolean("restart_backend")
}

/**
 * Load the window anew once its server was started again and does not know this page: `kt app`
 * is let in by the server that runs now, the installed app starts its own once more.
 */
export function openPageAgain() {
  return callBoolean(hostKind() === KIND_TAURI ? "restart_backend" : "open_page_again")
}

/** Show the backend log in the file manager. */
export function openLogs() {
  return callBoolean("open_logs")
}

/** Show a native context menu at the pointer. Resolves ``false`` where the shell cannot or there are no rows. */
export function showContextMenu(items) {
  return callBoolean("show_context_menu", { items })
}

/** Colour the native caption and border to `[r, g, b]`. Resolves ``false`` where the system cannot. */
export function setWindowChrome(background) {
  return callBoolean("set_window_chrome", { background })
}

/** Keep (``true``) or stop keeping the computer awake. Resolves ``false`` if the shell could not. */
export function setKeepAwake(on) {
  return callBoolean("set_keep_awake", Boolean(on))
}

/** Put a `.kohakutr` file in the system's recent documents (the Windows jump list). */
export function addRecentSession(path) {
  return callBoolean("add_recent_session", String(path))
}

/** Whether the Explorer "Open with KohakuTerrarium" entries are installed, or ``null`` when the shell has none. */
export async function getExplorerVerbs() {
  if (hostKind() !== KIND_TAURI || !hostSupports("get_explorer_verbs")) return null
  try {
    return (await call("get_explorer_verbs")) === true
  } catch {
    return null
  }
}

/** Add or remove the Explorer entries. Resolves ``false`` if the shell could not. */
export function setExplorerVerbs(on) {
  return callBoolean("set_explorer_verbs", Boolean(on))
}

/** Reinstall the release shipped with the shell while the backend is stopped. Resolves ``false`` if a restart is already running. */
export function repairRuntime() {
  return callBoolean("repair_runtime")
}

/**
 * Save a diagnostics bundle (versions, logs, settings; credentials removed). Without
 * ``path`` the shell asks where. Resolves `{ ok, path?, files?, cancelled?, error? }`.
 */
export async function exportDiagnostics(path) {
  if (hostKind() !== KIND_TAURI || !hostSupports("export_diagnostics")) {
    return { ok: false, error: "unsupported" }
  }
  try {
    return (
      (path ? await call("export_diagnostics", path) : await call("export_diagnostics")) || {
        ok: false,
      }
    )
  } catch (error) {
    return { ok: false, error: String(error?.message || error) }
  }
}

/** Whether the shell can start a native drag of files out of the window. */
export function fileDragOutSupported() {
  return hostKind() === KIND_TAURI && hostSupports("start_file_drag")
}

/** Start a native drag of the files at `paths` (absolute, on this machine). Resolves ``false`` when none qualifies. */
export function startFileDrag(paths) {
  return callBoolean("start_file_drag", paths)
}

/** Absolute paths of the files copied to the system clipboard; empty where the shell cannot read them. */
export async function clipboardFilePaths() {
  if (!hostSupports("clipboard_file_paths")) return []
  try {
    const paths = await call("clipboard_file_paths")
    return Array.isArray(paths) ? paths : []
  } catch {
    return []
  }
}

/** Whether the shell can show the operating system's own file and folder dialogs. */
export function nativeDialogsSupported() {
  return hostKind() === KIND_TAURI && hostSupports("pick_folder")
}

/**
 * Ask for a folder in the OS dialog: `{ title, defaultPath }`. Resolves the path,
 * ``null`` when the user cancelled, or ``undefined`` when the shell has no dialog.
 */
export async function pickFolderNative(options = {}) {
  if (!nativeDialogsSupported()) return undefined
  try {
    return (await call("pick_folder", options)) || null
  } catch {
    return undefined
  }
}

/**
 * Ask where to save a picture and write it there: `{ title, fileName, filters, data }`, `data` in
 * base64. Resolves `{ ok, cancelled?, error? }`, or ``null`` when the shell cannot save one.
 */
export async function savePicture(spec) {
  if (!hostSupports("save_picture")) return null
  try {
    return (await call("save_picture", spec)) || null
  } catch {
    return null
  }
}

/**
 * Show a picture in a window of its own: `{ title, type, data, dark, width, height }`, `data` in
 * base64. Resolves ``false`` when the shell cannot.
 */
export function openPictureWindow(spec) {
  return callBoolean("open_picture_window", spec)
}

/**
 * Whether a newer shell build is published: `{ available, version?, failed? }`, or ``null`` if the shell
 * cannot check. `failed` is why that version could not be installed a moment ago.
 */
export async function checkShellUpdate() {
  if (!hostSupports("check_shell_update")) return null
  try {
    return (await call("check_shell_update")) || null
  } catch {
    return null
  }
}

/**
 * Download and install the newer shell build and restart into it: `{ done, error }`, where `error` is
 * why it did not work, empty from a shell that does not say.
 */
export async function installShellUpdate() {
  if (!hostSupports("install_shell_update")) return { done: false, error: "" }
  try {
    const told = await call("install_shell_update")
    return { done: told === true, error: told?.error || "" }
  } catch (err) {
    return { done: false, error: String(err?.message || err || "") }
  }
}

/**
 * Have the shell fetch its newer build for the next start (`true`) or keep none (`false`):
 * `{ ready, version?, tried?, held?, error? }`, or ``null`` from a shell that cannot.
 */
export async function keepShellUpdate(wanted) {
  if (!hostSupports("keep_shell_update")) return null
  try {
    return (await call("keep_shell_update", wanted)) || null
  } catch {
    return null
  }
}

/** Whether the shell can draw an extension overlay in its own native window. */
export function overlayWindowsSupported() {
  const caps = nativeCapabilities.value
  return (
    hostKind() === KIND_TAURI &&
    capabilitiesBridge === window.__TAURI_INTERNALS__?.invoke &&
    caps?.overlayWindows === true
  )
}

async function callBoolean(name, ...args) {
  if (!hostSupports(name)) return false
  try {
    return (await call(name, ...args)) === true
  } catch {
    return false
  }
}

/** What the window asks when it closes; its usual question for an empty text. Resolves ``false`` when the shell has none. */
export function setClosingQuestion(text) {
  return callBoolean("set_closing_question", String(text))
}

/** Close the window and end the server, once the user has said yes to `question`. */
export function quitApp(question) {
  return callBoolean("quit_app", String(question))
}

/** Bring the main window forward showing the running session `scope`; called by the HUD window. */
export function focusSession(scope) {
  return callBoolean("focus_session", String(scope))
}

export async function desktopWindowFocused() {
  if (!(await desktopCapabilities())?.desktopContextFocus) return document.hasFocus()
  return callBoolean("desktop_window_focused")
}

export async function navigateMain(target) {
  if (!(await desktopCapabilities())?.mainNavigation) return false
  return callBoolean("navigate_main", target)
}

/** Open (or show) a native overlay window: `{ label, key, width, height, anchor, alwaysOnTop }`. */
export function openOverlayWindow(spec) {
  return callBoolean("open_overlay_window", spec)
}

/** Whether the shell can show a session in a window of its own. */
export function popoutWindowsSupported() {
  return hostKind() === KIND_TAURI && hostSupports("open_popout_window")
}

/** Close the calling session window; with ``showInMain`` the main window first shows that session. */
export function returnPopoutWindow(showInMain = false) {
  return callBoolean("popout_return", Boolean(showInMain))
}

/** Show, move or hide the tab-sized chip the shell follows the pointer with (`null` hides it). */
export function popoutChip(spec) {
  return callBoolean("popout_chip", spec ?? null)
}

/** Close the session window showing `scope` without handing its session back to the main window. */
export function dockPopoutWindow(scope) {
  return callBoolean("popout_dock", String(scope))
}

/** Make the session window showing `scope` translucent (`ghosted`) or solid again; Windows only. */
export function ghostPopoutWindow(scope, ghosted) {
  return callBoolean("popout_ghost", String(scope), Boolean(ghosted))
}

/** Open (or raise) a native window for one session: `{ label, scope, title, x?, y? }`. */
export function openPopoutWindow(spec) {
  return callBoolean("open_popout_window", spec)
}

/** Tell the shell the session window's page is running and could call a native command. */
export function ackPopoutWindow() {
  return callBoolean("popout_ack")
}

/** Close the native overlay window with `label`. */
export function closeOverlayWindow(label) {
  return callBoolean("close_overlay_window", String(label))
}

/** Start dragging the calling overlay window. */
export function startOverlayDrag() {
  return callBoolean("overlay_start_drag")
}

/** Move and resize the calling overlay window (logical screen pixels). */
export function setOverlayBounds(x, y, width, height) {
  return callBoolean("overlay_set_bounds", x, y, width, height)
}

/** Resize in place; WebView screen coordinates are not authoritative. */
export async function resizeOverlayWindow(width, height) {
  const capabilities = await desktopCapabilities()
  if (capabilities?.overlayResize) return callBoolean("overlay_resize", width, height)
  const bounds = await getOverlayBounds()
  return setOverlayBounds(
    bounds?.[0] ?? window.screenX,
    bounds?.[1] ?? window.screenY,
    width,
    height,
  )
}

export async function getOverlayBounds() {
  try {
    const bounds = await call("overlay_get_bounds")
    return Array.isArray(bounds) && bounds.length === 4 && bounds.every(Number.isFinite)
      ? bounds
      : null
  } catch {
    return null
  }
}

/** Visible monitor work area in overlay-relative CSS pixels. */
export async function getOverlayViewport(x, y) {
  try {
    const rect = await call("overlay_get_viewport", x, y)
    return Array.isArray(rect) &&
      rect.length === 4 &&
      rect.every(Number.isFinite) &&
      rect[2] >= 0 &&
      rect[3] >= 0
      ? rect
      : null
  } catch {
    return null
  }
}

/** Report the `[x, y, width, height]` rectangles of the calling overlay that catch the mouse. */
export function setOverlayHitRegions(regions, input) {
  return input === undefined
    ? callBoolean("overlay_set_hit_regions", regions)
    : callBoolean("overlay_set_hit_regions", regions, input)
}

/** Reveal decoded overlay content and acknowledge its current creation generation. */
export function presentOverlayWindow(generation) {
  return callBoolean("overlay_present", String(generation))
}

export function openOverlaySettings(section) {
  return callBoolean("overlay_open_settings", String(section || ""))
}

export function resetOverlayWindow(spec) {
  return callBoolean("reset_overlay_window", spec)
}

export function showOverlayWindow(label, generation) {
  return callBoolean("show_overlay_window", String(label), String(generation))
}

/** Tell the shell the overlay page is running and could call a native command. */
export function ackOverlayWindow() {
  return callBoolean("overlay_ack")
}

/**
 * Files and folders the app was launched with or handed while running and the
 * page has not taken yet: ``[{ kind: "session" | "workspace", path }]``.
 */
export async function takePendingOpens() {
  if (!hostSupports("take_pending_opens")) return []
  try {
    const opens = await call("take_pending_opens")
    return Array.isArray(opens) ? opens : []
  } catch {
    return []
  }
}

/** The deep link that arrived before the page could ask for it, or ``null``. */
export async function takeDeepLink() {
  if (!hostSupports("take_deep_link")) return null
  try {
    return (await call("take_deep_link")) || null
  } catch {
    return null
  }
}

/**
 * Run `listener` once a shell is available: immediately when one already is,
 * otherwise when pywebview announces itself. Returns an unsubscribe function.
 */
export function onHostReady(listener) {
  if (typeof window === "undefined") return () => {}
  if (hasDesktopHost()) listener()
  window.addEventListener("pywebviewready", listener)
  return () => window.removeEventListener("pywebviewready", listener)
}
