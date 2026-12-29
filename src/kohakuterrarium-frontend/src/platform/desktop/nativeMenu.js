import {
  desktopCapabilities,
  hostKind,
  hostSupports,
  showContextMenu,
} from "@/platform/desktop/hostBridge"

/** Page event the shell raises with the chosen row's id in `detail.id`. */
export const CHOICE_EVENT = "kt:desktop-context-choice"

let handler = null
let listening = false

/** Whether this page is in a shell worth asking for a context menu; `showNativeMenu` says whether it drew one. */
export function nativeMenuSupported() {
  return hostKind() === "tauri" && hostSupports("show_context_menu")
}

/** Not on Linux, where a Wayland compositor puts such a menu into the middle of the window. */
async function shellDrawsMenus() {
  const shell = await desktopCapabilities()
  return shell?.contextMenus === true && shell.platform !== "linux"
}

function onChoice(event) {
  const choose = handler
  handler = null
  choose?.(event.detail?.id)
}

/**
 * Show `items` (`{ id, label, enabled? }` or `{ separator: true }`) at the pointer and call
 * `onChoose(id)` if a row is chosen; a dismissed menu calls nothing. Resolves ``false`` when the
 * shell shows none, so that the caller opens its own menu.
 */
export async function showNativeMenu(items, onChoose) {
  if (!(await shellDrawsMenus())) return false
  if (!listening) {
    window.addEventListener(CHOICE_EVENT, onChoice)
    listening = true
  }
  handler = onChoose
  const shown = await showContextMenu(items)
  if (!shown) handler = null
  return shown
}
