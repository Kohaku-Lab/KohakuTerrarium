import { describe, expect, it } from "vitest"

import { groundOf } from "./ground"

// A chat of 1200 with a composer of 800 in its middle; she is 112 wide.
const CHAT = { width: 1200, height: 800, left: 200, right: 1000, top: 700, size: 112, tall: 150 }
const dock = { left: 850, right: 990, top: 650, bottom: 690, dock: true }
const aside = { left: 1040, right: 1190, top: 740, bottom: 780, dock: true }
const opened = { left: 700, right: 1190, top: 200, bottom: 690 }

describe("the place of the figure", () => {
  it.each([
    ["her own place", null, [], 876, false],
    ["her own place, left of the dock", null, [dock], 676, false],
    ["where she was put on the composer", 400, [dock], 400, false],
    ["over an end of the composer, whose place beside it she does not reach", 170, [], 200, false],
    ["left of the composer", 20, [], 20, true],
    ["right of the composer, with all of her clear of it", 980, [], 1008, true],
    ["at the very right", 2000, [], 1088, true],
    ["on a dock that lies beside the composer", 2000, [aside], 1088, true],
    ["on the composer while a window lies over her place beside it", 1088, [opened], 576, false],
    ["left of a window over her place on the composer", 800, [opened], 576, false],
  ])("is %s", (_, at, parts, x, beside) => {
    const spot = groundOf({ ...CHAT, parts }, at)
    expect([spot.x, spot.beside, spot.squeezed]).toEqual([x, beside, false])
  })

  it("stays on the composer where nothing is free beside it", () => {
    const phone = { ...CHAT, width: 390, left: 0, right: 390, size: 72 }
    expect([-40, 0, 200, 390].map((at) => groundOf(phone, at).x)).toEqual([0, 0, 200, 318])
  })

  it.each([
    ["where the dock may still get wider", 380, 226, 56, false],
    ["at its left end, clear of a wider dock", 380, 130, 0, false],
    ["nowhere where the dock leaves too little", 380, 100, 0, true],
  ])("on a narrow composer is %s", (_, wide, dockAt, x, squeezed) => {
    const narrow = { ...CHAT, width: wide, left: 0, right: wide }
    const parts = [{ ...dock, left: dockAt, right: wide - 8 }]
    const spot = groundOf({ ...narrow, parts })
    expect([spot.x, spot.squeezed]).toEqual([x, squeezed])
  })

  it.each([
    ["the dock ends it on the right", 300, [dock], [100, 438]],
    [
      "a window ends it on the left",
      800,
      [{ left: 0, right: 500, top: 200, bottom: 690 }],
      [300, 88],
    ],
    ["the dock below her is not in the way", 1088, [aside], [80, 0]],
  ])("says how much is free beside her: %s", (_, at, parts, free) => {
    const spot = groundOf({ ...CHAT, parts }, at)
    expect([spot.before, spot.after]).toEqual(free)
  })

  it("stands on the upper edge of a dock beside the composer", () => {
    expect(groundOf({ ...CHAT, parts: [aside] }, 1088).floor).toBe(740)
    expect(groundOf(CHAT, 1088).floor).toBe(800)
  })

  it("says so when a window leaves no room at all", () => {
    const wide = { left: 0, right: 1200, top: 200, bottom: 690 }
    expect(groundOf({ ...CHAT, parts: [wide] }, 400).squeezed).toBe(true)
  })
})
