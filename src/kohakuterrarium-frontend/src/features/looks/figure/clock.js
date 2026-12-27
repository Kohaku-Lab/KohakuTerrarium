/**
 * One clock for every moving picture of the page. Each is drawn when its own next picture is due,
 * so that a loop keeps the times it was drawn with, however many move beside it. The clock sleeps
 * until then, and while the page is hidden. While the user works in another window every picture
 * stands still, and is drawn once when something happened to it.
 */

// The shortest time a picture of a loop stands.
const STEP_MS = 50
// Who draws, with the time each is due and was drawn last.
const moving = new Map()
let timer = null
// Whether another window than this one is in front.
let behind = false

const dueAt = ({ due, last }) => Math.max(due, last + STEP_MS)

function tick() {
  timer = null
  const now = performance.now()
  for (const [draw, times] of moving) {
    if (dueAt(times) > now || (behind && times.due)) continue
    times.last = now
    times.due = draw(now)
  }
  mind()
}

function mind() {
  clearTimeout(timer)
  timer = null
  if (!moving.size || document.visibilityState === "hidden") return
  const next = Math.min(...[...moving.values()].filter(({ due }) => !behind || !due).map(dueAt))
  if (next < Infinity) timer = setTimeout(tick, Math.max(0, next - performance.now()))
}

function look() {
  // A frame inside the page takes the focus as well.
  behind = !document.hasFocus()
  mind()
}

// A script without a page has none of these, or not all.
if (typeof document !== "undefined") document.addEventListener("visibilitychange", mind)
if (typeof window !== "undefined") {
  window.addEventListener("blur", look)
  window.addEventListener("focus", () => {
    behind = false
    mind()
  })
}

/** Something happened that a drawing may answer: `draw`, or every one, is due now. */
export function stir(draw) {
  for (const one of draw ? [draw] : moving.keys()) if (moving.has(one)) moving.get(one).due = 0
  mind()
}

/**
 * Call `draw(now)`, which returns the time it wants to be called again, until the
 * returned function is called; each of them at most 20 times a second.
 */
export function onClock(draw) {
  moving.set(draw, { due: 0, last: -Infinity })
  mind()
  return () => {
    moving.delete(draw)
    mind()
  }
}
