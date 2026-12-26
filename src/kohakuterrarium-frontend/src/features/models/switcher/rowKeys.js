/** The list of the model picker by keyboard: one Tab stop, the arrow keys move in it. */

import { ownPx } from "@/platform/device/pageZoom"

const rowsOf = (list) => [...(list?.querySelectorAll(".model-row") || [])]
const chosenOf = (list) => list?.querySelector(".model-row.is-active")

/** From the search field into the list: the chosen row, or the first one. */
export function enterRows(event, list) {
  if (event.isComposing || !["ArrowDown", "Enter"].includes(event.key)) return
  const row = chosenOf(list) || rowsOf(list)[0]
  if (!row) return
  event.preventDefault()
  row.focus()
}

/** Keydown in the list. Up from the first row calls `leave`, Enter on the chosen row `apply`. */
export function moveInRows(event, list, { leave, apply }) {
  const rows = rowsOf(list)
  const at = rows.indexOf(event.target.closest?.(".model-row"))
  if (at < 0) return
  let next
  if (event.key === "ArrowDown") next = Math.min(at + 1, rows.length - 1)
  else if (event.key === "ArrowUp") next = at - 1
  else if (event.key === "Home") next = 0
  else if (event.key === "End") next = rows.length - 1
  else if (event.key !== "Enter" || rows[at] !== chosenOf(list)) return
  event.preventDefault()
  if (event.key === "Enter") apply()
  else if (next < 0) leave()
  else rows[next].focus()
}

/** Scrolls the list, and nothing around it, to its chosen row. */
export function showChosen(list) {
  const row = chosenOf(list)
  if (!row) return
  const [inner, outer] = [row.getBoundingClientRect(), list.getBoundingClientRect()]
  if (inner.top >= outer.top && inner.bottom <= outer.bottom) return
  list.scrollTop += ownPx(inner.top - outer.top - (outer.height - inner.height) / 2)
}
