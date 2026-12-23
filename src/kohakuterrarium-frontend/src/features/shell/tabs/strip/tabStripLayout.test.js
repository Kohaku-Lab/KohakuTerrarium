import { describe, expect, it } from "vitest"

import {
  DEFAULT_TAB_WIDTH,
  avatarPlacement,
  stripCollapsedShifts,
  stripContentX,
  stripGroupOf,
  stripInsertionIndex,
  stripTabShifts,
} from "@/features/shell/tabs/strip/tabStripLayout"

const ITEMS = [
  { id: "a", left: 0, width: 100 },
  { id: "b", left: 100, width: 100 },
  { id: "c", left: 200, width: 100 },
]

describe("stripInsertionIndex", () => {
  it("counts the other tabs whose midpoint is left of the pointer", () => {
    expect(stripInsertionIndex(ITEMS, 10)).toBe(0)
    expect(stripInsertionIndex(ITEMS, 49)).toBe(0)
    expect(stripInsertionIndex(ITEMS, 51)).toBe(1)
    expect(stripInsertionIndex(ITEMS, 150)).toBe(1)
    expect(stripInsertionIndex(ITEMS, 151)).toBe(2)
    expect(stripInsertionIndex(ITEMS, 260)).toBe(3)
    expect(stripInsertionIndex(ITEMS, 260, "a")).toBe(2)
    expect(stripInsertionIndex(ITEMS, 10, "c")).toBe(0)
    expect(stripInsertionIndex(ITEMS, 160, "b")).toBe(1)
  })
})

describe("stripTabShifts", () => {
  it("opens a gap for a drag from elsewhere, with the default width when unknown", () => {
    const { shifts, dragged } = stripTabShifts(ITEMS, 1, null, 140)
    expect(shifts).toEqual({ b: 140, c: 140 })
    expect(dragged).toBe(null)
    expect(stripTabShifts(ITEMS, 2, null).shifts).toEqual({ c: DEFAULT_TAB_WIDTH })
  })

  it("slides the tabs between the source and the pointer toward the source slot", () => {
    const right = stripTabShifts(ITEMS, 2, "a")
    expect(right.shifts).toEqual({ b: -100, c: -100 })
    expect(right.dragged).toEqual({ id: "a", translateX: 200, width: 100 })

    const left = stripTabShifts(ITEMS, 0, "c")
    expect(left.shifts).toEqual({ a: 100, b: 100 })
    expect(left.dragged).toEqual({ id: "c", translateX: -200, width: 100 })

    const oneStepRight = stripTabShifts(ITEMS, 1, "a")
    expect(oneStepRight.shifts).toEqual({ b: -100 })
    expect(oneStepRight.dragged.translateX).toBe(100)
    const oneStepLeft = stripTabShifts(ITEMS, 0, "b")
    expect(oneStepLeft.shifts).toEqual({ a: 100 })
    expect(oneStepLeft.dragged.translateX).toBe(-100)

    const same = stripTabShifts(ITEMS, 1, "b")
    expect(same.shifts).toEqual({})
    expect(same.dragged.translateX).toBe(0)
  })

  it("lands on the shifted right edge of the last tab it passes when widths differ", () => {
    const narrow = [
      { id: "a", left: 0, width: 60 },
      { id: "b", left: 60, width: 140 },
      { id: "c", left: 200, width: 60 },
    ]
    const toEnd = stripTabShifts(narrow, 2, "a")
    expect(toEnd.shifts).toEqual({ b: -60, c: -60 })
    expect(toEnd.dragged).toEqual({ id: "a", translateX: 200, width: 60 })

    const afterB = stripTabShifts(narrow, 1, "a")
    expect(afterB.shifts).toEqual({ b: -60 })
    expect(afterB.dragged.translateX).toBe(140)

    const wide = stripTabShifts(narrow, 2, "b")
    expect(wide.shifts).toEqual({ c: -140 })
    expect(wide.dragged.translateX).toBe(60)
  })
})

describe("avatarPlacement", () => {
  const grab = { x: 20, y: 10 }
  const size = { width: 100, height: 32 }
  const strip = { left: 100, right: 400, top: 8, height: 32 }

  it("follows the pointer when it is not over a strip", () => {
    expect(avatarPlacement({ x: 300, y: 200 }, grab, size)).toEqual({ left: 280, top: 190 })
  })

  it("snaps to the strip's row and stays between its edges", () => {
    expect(avatarPlacement({ x: 250, y: 500 }, grab, size, strip)).toEqual({ left: 230, top: 8 })
    expect(avatarPlacement({ x: 105, y: 500 }, grab, size, strip)).toEqual({ left: 100, top: 8 })
    expect(avatarPlacement({ x: 395, y: 500 }, grab, size, strip)).toEqual({ left: 300, top: 8 })
    expect(avatarPlacement({ x: 250, y: 500 }, grab, size, { ...strip, height: 40 }).top).toBe(12)
    const narrow = { ...strip, right: 150 }
    expect(avatarPlacement({ x: 130, y: 500 }, grab, size, narrow).left).toBe(100)
  })
})

describe("stripCollapsedShifts", () => {
  it("closes the gap with the tabs after the dragged one", () => {
    expect(stripCollapsedShifts(["a", "b", "c"], "a", 100)).toEqual({ b: -100, c: -100 })
    expect(stripCollapsedShifts(["a", "b", "c"], "b", 100)).toEqual({ c: -100 })
    expect(stripCollapsedShifts(["a", "b", "c"], "c", 100)).toEqual({})
    expect(stripCollapsedShifts(["a", "b"], "missing", 100)).toEqual({})
  })
})

describe("stripGroupOf", () => {
  it("finds the tab group whose strip holds the element, and nothing outside strips", () => {
    const strip = document.createElement("div")
    strip.setAttribute("data-tab-strip", "tg_2")
    const tab = document.createElement("span")
    strip.append(tab)
    expect(stripGroupOf(tab)).toBe("tg_2")
    expect(stripGroupOf(strip)).toBe("tg_2")
    const loose = document.createElement("div")
    document.body.append(loose)
    expect(stripGroupOf(loose)).toBe(null)
    expect(stripGroupOf(null)).toBe(null)
    loose.remove()
  })
})

describe("stripContentX", () => {
  it("turns a viewport pointer into the strip's content coordinates", () => {
    const row = { left: 100, right: 400, top: 5, height: 32, scrollLeft: 0 }
    expect(stripContentX(250, row)).toBe(150)
    expect(stripContentX(130, { ...row, scrollLeft: 150 })).toBe(180)
  })
})
