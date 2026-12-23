import { openPopoutWindow, popoutWindowsSupported } from "@/platform/desktop/hostBridge"
import { makeWindowLabel } from "@/features/shell/popout/windowLabel"

export const POPOUT_PARAM = "kt_popout"
export const POPOUT_LABEL_PREFIX = "popout-"
/** Pixels between the pointer and the window's top-left corner when a tab is dragged out. */
const DRAG_OUT_OFFSET = { x: 120, y: 16 }
/** Window event the shell raises in the main window when a session window hands its session back. */
export const POPOUT_RETURN_EVENT = "kt:desktop-popout-return"
/** Window event the shell raises in the main window while a session window is dragged over it. */
export const POPOUT_HOVER_EVENT = "kt:desktop-popout-hover"
/** Window event the shell raises in the main window when a dragged session window is released over it. */
export const POPOUT_RELEASE_EVENT = "kt:desktop-popout-release"

/**
 * The `popout_ghost` calls a hover change needs, each `[scope, ghosted]`.
 * `ghosted` is the window ghosted now, `next` the one that should be (or null).
 */
export function ghostTransition(ghosted, next) {
  if (ghosted === next) return []
  const calls = []
  if (ghosted) calls.push([ghosted, false])
  if (next) calls.push([next, true])
  return calls
}

/** The session a window was opened for, or ``null`` in the normal app. */
export function popoutScopeFromSearch(search) {
  return new URLSearchParams(search || "").get(POPOUT_PARAM) || null
}

/** Native window label for a session: one window per session. */
export function popoutLabel(scope) {
  return makeWindowLabel(POPOUT_LABEL_PREFIX, scope)
}

/**
 * Show ``scope`` in a window of its own, at ``position`` (`{ x, y }` screen pixels)
 * when given. Resolves ``false`` where the shell cannot.
 */
export async function popOutSession(scope, title = "", position = null) {
  if (!scope || !popoutWindowsSupported()) return false
  const spec = { label: popoutLabel(scope), scope, title: title || "KohakuTerrarium" }
  if (Number.isFinite(position?.x) && Number.isFinite(position?.y)) {
    spec.x = Math.round(position.x)
    spec.y = Math.round(position.y)
  }
  return openPopoutWindow(spec)
}

/** Where a window dragged out at the pointer (`screenX`, `screenY`) should appear. */
export function dragOutPosition(event) {
  return { x: event.screenX - DRAG_OUT_OFFSET.x, y: event.screenY - DRAG_OUT_OFFSET.y }
}
