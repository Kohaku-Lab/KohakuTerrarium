/**
 * Ctrl+W, on a Mac Cmd+W, in a window of KT's own: the desktop app and the installed web app.
 * A browser keeps the key for its own tabs.
 */

import { onBeforeUnmount, onMounted } from "vue"

import { hasDesktopHost } from "@/platform/desktop/hostBridge"
import { layerOpen } from "@/platform/keyboard/focus/layers"
import { MOD_KEY } from "@/platform/keyboard/keyNames"

const INSTALLED = ["standalone", "minimal-ui", "window-controls-overlay"]
  .map((mode) => `(display-mode: ${mode})`)
  .join(", ")
/** These send the keys on; on a Mac they have no use for Cmd. */
const TAKES_CTRL = ".xterm, [data-takes-keys]"

/** Whether this page has a window that is not a tab of a browser. */
export const inOwnWindow = () => hasDesktopHost() || Boolean(window.matchMedia?.(INSTALLED).matches)

function isCloseKey(event) {
  if (event.key?.toLowerCase() !== "w" || event.altKey || event.shiftKey) return false
  if (MOD_KEY !== "Ctrl") return event.metaKey && !event.ctrlKey
  return event.ctrlKey && !event.metaKey && !event.target?.closest?.(TAKES_CTRL)
}

/** Run `close` on that key while the component is mounted; where it returns false, the window does what it does by itself. */
export function useCloseKey(close) {
  function onKeydown(event) {
    if (event.defaultPrevented || !isCloseKey(event) || !inOwnWindow()) return
    // A held key closes one thing, and what lies under a dialog stays.
    if (event.repeat || layerOpen() || close() !== false) event.preventDefault()
  }
  onMounted(() => window.addEventListener("keydown", onKeydown))
  onBeforeUnmount(() => window.removeEventListener("keydown", onKeydown))
}
