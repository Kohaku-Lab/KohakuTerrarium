import { expect, it } from "vitest"

import { pointInRect, pointInTriangle, safeTriangleBase } from "./safeTriangle"

const panel = { left: 500, top: 80, right: 900, bottom: 400 }
const start = { x: 100, y: 100 }

it.each([
  ["inside", 300, 200, true],
  ["at its start", 100, 100, true],
  ["on the edge of the panel", 500, 200, true],
  ["below", 300, 500, false],
  ["behind the start", 50, 200, false],
  ["above", 300, 0, false],
  ["past the edge of the panel", 700, 200, false],
])("the way from a row to its panel: a pointer %s", (_where, x, y, within) => {
  expect(pointInTriangle({ x, y }, start, ...safeTriangleBase(panel))).toBe(within)
})

it.each([
  ["inside", 600, 200, true],
  ["on a corner", 500, 80, true],
  ["to the right", 1000, 200, false],
  ["above", 600, 50, false],
])("a panel: a pointer %s", (_where, x, y, within) => {
  expect(pointInRect({ x, y }, panel)).toBe(within)
})
