// @vitest-environment node
import { describe, expect, it } from "vitest"

import { bendAround } from "./floating"

const box = (x, y) => ({ x, y, width: 200, height: 70 })

describe("the bow of a line around other cards", () => {
  it.each([
    ["nothing between them", [], 0],
    ["a card beside the line", [box(300, 400)], 0],
  ])("stays straight with %s", (_, others, bend) => {
    expect(bendAround(box(0, 0), box(600, 0), others)).toBe(bend)
  })

  it("bows past a card in the way, to the side with room", () => {
    const [source, target] = [box(0, 0), box(600, 0)]
    const one = bendAround(source, target, [box(300, 0)])
    expect(one).not.toBe(0)
    const other = Math.sign(one) > 0 ? box(300, 90) : box(300, -90)
    expect(Math.sign(bendAround(source, target, [box(300, 0), other]))).toBe(-Math.sign(one))
  })
})
