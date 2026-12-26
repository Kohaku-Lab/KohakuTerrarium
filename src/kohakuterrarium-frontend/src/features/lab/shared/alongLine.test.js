// @vitest-environment node
import { expect, it } from "vitest"

import { stepsAlong } from "./alongLine"

it.each([
  [
    "an elbow",
    "M10,20 V40 H90 V60",
    ["10, 20", "10, 40", "90, 40", "90, 60"],
    [0, 1 / 6, 5 / 6, 1],
  ],
  [
    "back to the left and up",
    "M90,60.5 V40.5 H50 V0.5",
    ["90, 60.5", "90, 40.5", "50, 40.5", "50, 0.5"],
    [0, 0.2, 0.6, 1],
  ],
  ["straight down", "M10,20 V60", ["10, 20", "10, 60"], [0, 1]],
])("keeps a mark on the line at one speed: %s", (_, d, places, at) => {
  const steps = stepsAlong(d)
  expect(steps.map((step) => step.transform)).toEqual(
    places.map((xy) => `translate(${xy.replace(", ", "px, ")}px)`),
  )
  steps.forEach((step, i) => expect(step.offset).toBeCloseTo(at[i]))
})
