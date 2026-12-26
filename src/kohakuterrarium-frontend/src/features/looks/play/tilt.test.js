import { expect, it } from "vitest"

import { leanOf } from "./tilt"

it.each([
  ["upright", { x: 0, y: 9.8 }, 0],
  ["tipped to the right", { x: -3.4, y: 9.2 }, 10],
  ["tipped to the left", { x: 3.4, y: 9.2 }, -10],
  ["on its side", { x: 9.8, y: 0.1 }, -14],
  ["on the table", { x: 0.9, y: 0.3 }, 0],
])("the figure leans the way things fall: %s", (_how, felt, degrees) => {
  expect(leanOf(felt)).toBe(degrees)
})
