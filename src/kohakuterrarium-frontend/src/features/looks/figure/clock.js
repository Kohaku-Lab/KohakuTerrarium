/** One clock for every moving picture of the page; it stands still while the page is hidden or nothing moves. */

const STEP_MS = 55
const moving = new Set()
let timer = null

const tick = () => {
  const now = performance.now()
  for (const draw of moving) draw(now)
}

function mind() {
  const run = moving.size > 0 && document.visibilityState !== "hidden"
  if (run && !timer) timer = setInterval(tick, STEP_MS)
  else if (!run && timer) timer = clearInterval(timer)
}

if (typeof document !== "undefined") document.addEventListener("visibilitychange", mind)

/** Call `draw(now)` about 18 times a second until the returned function is called. */
export function onClock(draw) {
  moving.add(draw)
  mind()
  return () => {
    moving.delete(draw)
    mind()
  }
}
