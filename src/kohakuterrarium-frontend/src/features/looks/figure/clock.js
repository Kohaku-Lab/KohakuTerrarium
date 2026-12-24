/** One clock for every moving picture of the page; it sleeps until the next picture is due, and while the page is hidden. */

const STEP_MS = 55
// Who draws, with the time each is due.
const moving = new Map()
let timer = null
let last = 0

function tick() {
  timer = null
  last = performance.now()
  for (const [draw, due] of moving) {
    if (due > last) continue
    const next = draw(last)
    if (moving.has(draw)) moving.set(draw, next)
  }
  mind()
}

function mind() {
  clearTimeout(timer)
  timer = null
  if (!moving.size || document.visibilityState === "hidden") return
  const due = Math.max(Math.min(...moving.values()), last + STEP_MS)
  timer = setTimeout(tick, Math.max(0, due - performance.now()))
}

if (typeof document !== "undefined") document.addEventListener("visibilitychange", mind)

/** Something happened that a drawing may answer: `draw`, or every one, is due now. */
export function stir(draw) {
  for (const one of draw ? [draw] : moving.keys()) if (moving.has(one)) moving.set(one, 0)
  mind()
}

/**
 * Call `draw(now)`, which returns the time it wants to be called again, until the
 * returned function is called; all of them together at most about 18 times a second.
 */
export function onClock(draw) {
  moving.set(draw, 0)
  mind()
  return () => {
    moving.delete(draw)
    mind()
  }
}
