/** Tells when the user is back at the page after a while without a key, a pointer or a look at it. */

const AWAY_MS = 10 * 60_000
// A pointer that moves is asked no more often than this.
const SELDOM_MS = 1000

const waiting = new Set()
let last = 0

function seen() {
  const now = Date.now()
  if (now - last < SELDOM_MS || document.visibilityState === "hidden") return
  const away = now - last
  last = now
  if (away >= AWAY_MS) for (const tell of waiting) tell()
}

const SIGNS = ["pointermove", "pointerdown", "keydown", "wheel"]

/** Call `tell()` each time the user is back, until the returned function is called. */
export function onReturn(tell) {
  if (!waiting.size) {
    last = Date.now()
    for (const sign of SIGNS) window.addEventListener(sign, seen, { capture: true, passive: true })
    document.addEventListener("visibilitychange", seen)
  }
  waiting.add(tell)
  return () => {
    waiting.delete(tell)
    if (waiting.size) return
    for (const sign of SIGNS) window.removeEventListener(sign, seen, { capture: true })
    document.removeEventListener("visibilitychange", seen)
  }
}
