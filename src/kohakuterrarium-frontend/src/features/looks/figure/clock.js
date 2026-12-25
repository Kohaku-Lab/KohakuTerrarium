/**
 * One clock for every moving picture of the page. Each is drawn when its own next picture is due,
 * so that a loop keeps the times it was drawn with, however many move beside it. The clock sleeps
 * until then, and while the page is hidden.
 */

// The shortest time a picture of a loop stands.
const STEP_MS = 50
// Who draws, with the time each is due and was drawn last.
const moving = new Map()
let timer = null

const dueAt = ({ due, last }) => Math.max(due, last + STEP_MS)

function tick() {
  timer = null
  const now = performance.now()
  for (const [draw, times] of moving) {
    if (dueAt(times) > now) continue
    times.last = now
    times.due = draw(now)
  }
  mind()
}

function mind() {
  clearTimeout(timer)
  timer = null
  if (!moving.size || document.visibilityState === "hidden") return
  const next = Math.min(...[...moving.values()].map(dueAt))
  timer = setTimeout(tick, Math.max(0, next - performance.now()))
}

if (typeof document !== "undefined") document.addEventListener("visibilitychange", mind)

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
