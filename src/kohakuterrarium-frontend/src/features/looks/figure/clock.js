/**
 * One clock for every moving picture of the page. It sleeps until the next picture is due, and while
 * the page is hidden. It draws on a beat, at which the small endless animations change, too: the
 * window is then drawn once for both.
 */

import { BEAT_MS, beatAfter, beatBefore } from "@/platform/device/inStep"

const STEP_MS = 2 * BEAT_MS
// How long before the beat the frame is asked for that shows it.
const AHEAD_MS = 4
// Who draws, with the time each is due.
const moving = new Map()
let timer = null
let frame = null
// The beat it waits for.
let aim = null
let last = 0

function draw(now) {
  last = beatBefore(now)
  for (const [one, due] of moving) {
    if (due > now) continue
    const next = one(now)
    if (moving.has(one)) moving.set(one, next)
  }
}

const nextBeat = () => beatAfter(Math.max(Math.min(...moving.values()), last + STEP_MS))

function rest() {
  clearTimeout(timer)
  cancelAnimationFrame(frame)
  timer = frame = aim = null
}

function onFrame(now) {
  if (now < aim) return void (frame = requestAnimationFrame(onFrame))
  rest()
  draw(performance.now())
  mind()
}

function mind() {
  if (!moving.size || document.visibilityState === "hidden") return rest()
  const beat = nextBeat()
  if (beat === aim) return
  rest()
  aim = beat
  const ahead = beat - performance.now() - AHEAD_MS
  timer = setTimeout(() => (frame = requestAnimationFrame(onFrame)), Math.max(0, ahead))
}

if (typeof document !== "undefined") document.addEventListener("visibilitychange", mind)

/** Something happened that a drawing may answer: `draw`, or every one, is due now. */
export function stir(draw) {
  for (const one of draw ? [draw] : moving.keys()) if (moving.has(one)) moving.set(one, 0)
  mind()
}

/**
 * Call `draw(now)`, which returns the time it wants to be called again, until the
 * returned function is called; all of them together at most 15 times a second.
 */
export function onClock(draw) {
  moving.set(draw, 0)
  mind()
  return () => {
    moving.delete(draw)
    mind()
  }
}
