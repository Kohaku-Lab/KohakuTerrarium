/**
 * Hold the pointer from a `pointerdown` until it is let go: its element gets
 * every move, whatever lies under it, and the browser starts no drag or
 * selection of its own. `move` gets each move, `end` the event that ended it
 * (`pointerup` or `pointercancel`). Returns a function that lets go at once.
 */
export function holdPointer(down, { move, end = () => {} }) {
  const { pointerId, currentTarget: grip } = down
  const held = new AbortController()
  const release = () => {
    held.abort()
    if (grip?.hasPointerCapture?.(pointerId)) grip.releasePointerCapture(pointerId)
  }
  const mine = (fn) => (e) => e.pointerId === pointerId && fn(e)
  const finish = mine((e) => {
    release()
    end(e)
  })
  const own = { signal: held.signal }
  window.addEventListener("pointermove", mine(move), own)
  window.addEventListener("pointerup", finish, own)
  window.addEventListener("pointercancel", finish, own)
  for (const native of ["dragstart", "selectstart"])
    window.addEventListener(native, (e) => e.preventDefault(), { ...own, capture: true })
  grip?.setPointerCapture?.(pointerId)
  return release
}
