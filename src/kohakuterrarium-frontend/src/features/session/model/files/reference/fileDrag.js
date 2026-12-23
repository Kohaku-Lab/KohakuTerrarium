/** Dragging a file of the workspace into a chat. */

import { fullPath, pathKey } from "@/features/session/touch/files/changes"

const FILE_DRAG = "application/x-kt-file"
// In the desktop app the drag is the system's and brings back a path only.
let handedOver = null

/** Let the browser drag `file`, `{path, machine}`. */
export function dragFile(event, file) {
  event.dataTransfer.effectAllowed = "copy"
  event.dataTransfer.setData(FILE_DRAG, JSON.stringify(file))
}

/** Remember `file` while the desktop app drags it. */
export const handOverFile = (file) => (handedOver = file)

export const carriesFile = (event) =>
  Array.from(event.dataTransfer?.types || []).includes(FILE_DRAG)

/** The file dropped with `event`, or null. */
export function droppedFile(event) {
  try {
    return JSON.parse(event.dataTransfer.getData(FILE_DRAG))
  } catch {
    return null
  }
}

/** The file of the workspace when just that one was dropped by the desktop app as `paths`. */
export function handedOverAs(paths) {
  const file = handedOver
  handedOver = null
  const same = file && paths.length === 1 && keyOf(paths[0]) === keyOf(file.path)
  return same ? file : null
}

const keyOf = (path) => pathKey(fullPath("", path))
