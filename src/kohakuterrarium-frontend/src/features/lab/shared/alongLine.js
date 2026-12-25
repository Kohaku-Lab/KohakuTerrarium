/** Moves a mark along a line of `miniGraph.js`, without the page painting it again. */

import { BEAT_MS, beatBefore } from "@/platform/device/inStep"

/** The steps of a steady walk along `d`, a path of only `M`, `H` and `V`. */
export function stepsAlong(d) {
  const steps = []
  let [x, y, length] = [0, 0, 0]
  for (const [, kind, a, b] of d.matchAll(/([MHV])([-\d.e]+)(?:,([-\d.e]+))?/g)) {
    const [fromX, fromY] = [x, y]
    if (kind !== "V") x = Number(a)
    if (kind !== "H") y = Number(kind === "M" ? b : a)
    if (kind !== "M") length += Math.abs(x - fromX) + Math.abs(y - fromY)
    steps.push({ x, y, length })
  }
  return steps.map((step) => ({
    transform: `translate(${step.x}px, ${step.y}px)`,
    offset: length ? step.length / length : null,
  }))
}

const walks = new WeakMap()

function walk(el, { value, oldValue }) {
  if (value.d === oldValue?.d && value.seconds === oldValue?.seconds) return
  walks.get(el)?.cancel()
  if (!el.animate) return
  const beats = Math.round((value.seconds * 1000) / BEAT_MS)
  const timing = { duration: beats * BEAT_MS, easing: `steps(${beats})`, iterations: Infinity }
  const walking = el.animate(stepsAlong(value.d), timing)
  walking.startTime = beatBefore(performance.now())
  walks.set(el, walking)
}

/** `v-along="{ d, seconds }"`: the element goes along `d` again and again. */
export const vAlong = { mounted: walk, updated: walk }
