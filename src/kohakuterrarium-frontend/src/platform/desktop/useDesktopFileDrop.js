import { onActivated, onBeforeUnmount, onDeactivated, onMounted } from "vue"

import { clipboardFilePaths } from "./hostBridge"

/** Page event the desktop shell sends while files are dragged over its window. */
export const FILE_DROP_EVENT = "kt:desktop-file-drop"

/** Event with the dropped `paths` at the element under the pointer; one that takes them prevents its default. */
export const PATHS_DROPPED = "kt-paths-dropped"

/** Text that refers to dropped files: one path per line, quoted so spaces survive. */
export function formatDroppedPaths(paths) {
  return paths
    .filter((path) => typeof path === "string" && path)
    .map((path) => (path.includes("`") ? JSON.stringify(path) : `\`${path}\``))
    .join("\n")
}

/** What a paste of files writes in the desktop app: their paths, as dropped files are written. */
export const pastedPaths = async () => formatDroppedPaths(await clipboardFilePaths())

/** Append dropped paths to a draft on their own lines. */
export function appendDroppedPaths(draft, paths) {
  const added = formatDroppedPaths(paths)
  if (!added) return draft
  if (!draft) return added
  return `${draft}${draft.endsWith("\n") ? "" : "\n"}${added}`
}

/**
 * Put dropped paths in place of the draft's ``start``..``end`` selection, or
 * append them when there is no valid selection. The paths sit on their own
 * lines: a line break is added before and after them when the neighbouring
 * text would otherwise touch. Returns the new text and the caret position
 * just after the inserted paths, before a trailing line break.
 */
export function insertDroppedPaths(draft, paths, start, end) {
  const added = formatDroppedPaths(paths)
  const valid =
    Number.isInteger(start) &&
    Number.isInteger(end) &&
    0 <= start &&
    start <= end &&
    end <= draft.length
  if (!added || !valid) {
    const text = appendDroppedPaths(draft, paths)
    return { text, caret: text.length }
  }
  const before = draft.slice(0, start)
  const after = draft.slice(end)
  const lead = before && !before.endsWith("\n") ? "\n" : ""
  const tail = after && !after.startsWith("\n") ? "\n" : ""
  return {
    text: `${before}${lead}${added}${tail}${after}`,
    caret: start + lead.length + added.length,
  }
}

function insideElement(element, x, y) {
  const rect = element?.getBoundingClientRect?.()
  if (!rect) return false
  return x >= rect.left && x < rect.right && y >= rect.top && y < rect.bottom
}

/** Give `paths` to the box under the pointer, where there is one that takes them itself. */
function takenBelow(target, x, y, paths) {
  const below = document.elementFromPoint?.(x, y)
  if (!below || !target.contains(below)) return false
  const event = new CustomEvent(PATHS_DROPPED, {
    bubbles: true,
    cancelable: true,
    detail: { paths },
  })
  return !below.dispatchEvent(event)
}

/**
 * React to files dragged over the desktop window while the pointer is over
 * ``target``: ``onHover(true|false)`` follows the pointer, ``onPaths(paths)``
 * receives the real file paths on release, unless a box below the pointer takes
 * them (`PATHS_DROPPED`). Does nothing in a browser.
 */
export function useDesktopFileDrop(target, { enabled = () => true, onHover, onPaths }) {
  let hovering = false

  function setHover(value) {
    if (value === hovering) return
    hovering = value
    onHover?.(value)
  }

  function onEvent(event) {
    const { phase, paths = [], x = 0, y = 0 } = event.detail || {}
    if (phase === "leave" || !enabled()) {
      setHover(false)
      return
    }
    const ratio = window.devicePixelRatio || 1
    const at = [x / ratio, y / ratio]
    const over = insideElement(target.value, ...at)
    if (phase === "drop") {
      setHover(false)
      if (over && paths.length && !takenBelow(target.value, ...at, paths)) onPaths?.(paths)
      return
    }
    setHover(over)
  }

  const listen = () => window.addEventListener(FILE_DROP_EVENT, onEvent)
  const unlisten = () => {
    window.removeEventListener(FILE_DROP_EVENT, onEvent)
    setHover(false)
  }
  onMounted(listen)
  onActivated(listen)
  onDeactivated(unlisten)
  onBeforeUnmount(unlisten)
}
