// @vitest-environment node
import { describe, expect, it } from "vitest"

import { curvedPath } from "./lines"
import { distanceTo, lineNear } from "./near"
import { roundedPath } from "./route"

const P = (x, y) => ({ x, y })
const led = (id, ...points) => ({ id, path: roundedPath(points) })

describe("distanceTo", () => {
  it.each([
    ["beside a stretch", roundedPath([P(0, 0), P(100, 0), P(100, 100)]), P(50, 7), 7],
    ["beyond the end", roundedPath([P(0, 0), P(100, 0)]), P(103, 4), 5],
    ["at the middle of a curve", curvedPath(P(0, 0), P(200, 100), "right").path, P(100, 50), 0],
  ])("measures %s", (_, path, point, far) => {
    expect(distanceTo(path, point)).toBeCloseTo(far, 1)
  })
})

describe("lineNear", () => {
  const top = led("top", P(0, 0), P(100, 0), P(100, 100))
  const below = led("below", P(0, 0), P(100, 0), P(100, -100))
  const beside = led("beside", P(0, 8), P(200, 8))

  it("takes the nearest, not the one on top", () => {
    expect(lineNear([top, below, beside], P(50, 7))).toBe("beside")
  })

  it("goes on to the next of the lines that lie on each other, and round again", () => {
    const at = P(50, 1)
    const first = lineNear([top, below, beside], at)
    const second = lineNear([top, below, beside], at, first)
    expect([first, second, lineNear([top, below, beside], at, second)]).toEqual([
      "top",
      "below",
      "top",
    ])
    expect(lineNear([top, below, beside], at, "below", 0)).toBe("below")
  })
})
