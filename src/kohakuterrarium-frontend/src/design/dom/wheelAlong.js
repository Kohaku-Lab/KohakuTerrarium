const LINE = 16

/**
 * `@wheel` of a row that scrolls sideways without a bar: a mouse wheel moves
 * along it. At the end of the row, and for a wheel that already goes sideways
 * or is held with Ctrl or Shift, the browser does what it always does.
 */
export function wheelAlong(event) {
  const row = event.currentTarget
  const { deltaX, deltaY } = event
  if (event.ctrlKey || event.shiftKey || Math.abs(deltaX) >= Math.abs(deltaY)) return
  if (row.scrollHeight > row.clientHeight + 1) return
  const from = row.scrollLeft
  row.scrollLeft += event.deltaMode === 1 ? deltaY * LINE : deltaY
  if (row.scrollLeft !== from) event.preventDefault()
}
