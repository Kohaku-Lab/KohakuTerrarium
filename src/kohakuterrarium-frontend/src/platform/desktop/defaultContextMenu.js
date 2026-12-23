/**
 * Default context-menu guard: in the Tauri shell the WebView's stock
 * Back / Refresh / Save as / Print menu reads as a broken app menu, so
 * right-clicks are suppressed wherever the app defines no menu of its
 * own. Text fields and non-collapsed selections keep the native menu so
 * copy and paste still work.
 */

import { hostKind } from "@/platform/desktop/hostBridge"

/** Whether this contextmenu event is one the page keeps the native menu for. */
function keepsNativeMenu(event) {
  if (event.defaultPrevented) return true
  const target = event.target
  if (target?.closest?.('input, textarea, [contenteditable]:not([contenteditable="false"])'))
    return true
  if (window.getSelection()?.toString()) return true
  return false
}

export function installDefaultContextMenuGuard(
  root = typeof document === "undefined" ? null : document,
) {
  if (!root) return () => {}

  const onContextMenu = (event) => {
    if (hostKind() !== "tauri") return
    if (keepsNativeMenu(event)) return
    event.preventDefault()
  }

  root.addEventListener("contextmenu", onContextMenu)
  return () => {
    root.removeEventListener("contextmenu", onContextMenu)
  }
}
