/** Position maths for Chrome-style tab reordering in one tab strip. */

import { ownPx } from "@/platform/device/pageZoom"

/** Width assumed for a tab whose own width is not known. */
export const DEFAULT_TAB_WIDTH = 120

/** Insertion slot among `items` for a pointer at `clientX`, ignoring the dragged tab of this strip. */
export function stripInsertionIndex(items, clientX, draggedId = null) {
  let index = 0
  for (const item of items) {
    if (item.id === draggedId) continue
    if (clientX > item.left + item.width / 2) index += 1
  }
  return index
}

/**
 * Translate amounts for a strip at insertion slot `index`: `shifts` maps a tab id to px,
 * and `dragged` places the dragged tab of this strip (null for a drag from elsewhere).
 */
export function stripTabShifts(items, index, draggedId = null, externalWidth = DEFAULT_TAB_WIDTH) {
  const shifts = {}
  const from = draggedId ? items.findIndex((item) => item.id === draggedId) : -1
  if (from < 0) {
    for (let i = Math.max(0, index); i < items.length; i++) shifts[items[i].id] = externalWidth
    return { shifts, dragged: null }
  }
  const width = items[from].width
  if (index === from) return { shifts, dragged: { id: draggedId, translateX: 0, width } }
  const lower = Math.min(index, from)
  const upper = Math.max(index, from)
  const delta = index < from ? width : -width
  for (let i = lower; i <= upper; i++) {
    if (i !== from) shifts[items[i].id] = delta
  }
  const translateX =
    index > from
      ? items[index].left + items[index].width - width - items[from].left
      : items[index].left - items[from].left
  return {
    shifts,
    dragged: { id: draggedId, translateX, width },
  }
}

/** Where the dragged tab's avatar sits: on the hovered strip's row, else under the pointer. */
export function avatarPlacement(pointer, grab, size, strip = null) {
  if (!strip) return { left: pointer.x - grab.x, top: pointer.y - grab.y }
  const maxLeft = Math.max(strip.left, strip.right - size.width)
  const left = Math.min(Math.max(pointer.x - grab.x, strip.left), maxLeft)
  return { left, top: strip.top + (strip.height - size.height) / 2 }
}

/** Shifts for a strip whose dragged tab has left it: the tabs after it close the gap. */
export function stripCollapsedShifts(ids, draggedId, width) {
  const shifts = {}
  const from = ids.indexOf(draggedId)
  if (from < 0) return shifts
  for (let i = from + 1; i < ids.length; i++) shifts[ids[i]] = -width
  return shifts
}

/** The tab group whose strip `element` lies in, if any. */
export function stripGroupOf(element) {
  return element?.closest?.("[data-tab-strip]")?.getAttribute("data-tab-strip") ?? null
}

/** The pointer in the strip's content coordinates: its viewport x minus the strip's left edge and scroll. */
export function stripContentX(clientX, row) {
  return ownPx(clientX - row.left) + (row.scrollLeft ?? 0)
}
