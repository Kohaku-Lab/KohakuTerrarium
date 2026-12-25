import { expect, it } from "vitest"

import { BEAT_MS, beatAfter, installInStep } from "./inStep"

const animation = (startTime, iterations) => ({
  startTime,
  effect: { getTiming: () => ({ iterations }) },
})

it("has what turns without end begin on a beat, and leaves the rest as it is", () => {
  installInStep()
  const el = document.createElement("i")
  document.body.append(el)
  const [ring, line, once] = [
    animation(1010, Infinity),
    animation(2 * BEAT_MS + 1, Infinity),
    animation(1010, 1),
  ]
  el.getAnimations = () => [ring, line, once, animation(null, Infinity)]
  el.dispatchEvent(new Event("animationstart", { bubbles: true }))
  expect(ring.startTime).toBeCloseTo(1000)
  expect(line.startTime).toBeCloseTo(2 * BEAT_MS)
  expect(once.startTime).toBe(1010)
  el.remove()
})

it("takes a time on a beat for that beat, however it was rounded", () => {
  for (let n = 0; n < 5000; n++) expect(beatAfter(n * BEAT_MS)).toBeCloseTo(n * BEAT_MS, 6)
  expect(beatAfter(1001)).toBeCloseTo(1000 + BEAT_MS)
})
