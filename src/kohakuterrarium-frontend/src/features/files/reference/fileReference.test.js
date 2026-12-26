// @vitest-environment node
import { describe, expect, it } from "vitest"

import { fileAttachment, findPlace, pointedFile, quoteText } from "./fileReference"
import { isPointing, pointedPearl } from "./pointing"

const FILE = ["import os", "", "def total(self):", "    return 0", "", "x = 1", ""].join("\n")
const said = (from, to) => ({ lines: [from, to], ...quoteText(FILE, from, to) })

describe("a reference to a file", () => {
  it("is named by its lines and says what stood there", () => {
    const { name, kind, existingPart } = fileAttachment({ path: "src/cart.py", ...said(3, 4) })
    expect([name, kind, isPointing(existingPart)]).toEqual(["cart.py:3-4", "pointing", true])
    expect(pointedPearl(existingPart)).toBeNull()
    expect(pointedFile(existingPart)).toEqual({
      path: "src/cart.py",
      machine: "",
      place: { lines: [3, 4], text: "def total(self):\n    return 0" },
    })
    const whole = fileAttachment({ path: "C:\\w\\a.py", machine: "gpu" })
    expect(whole.name).toBe("a.py")
    expect(pointedFile(whole.existingPart)).toEqual({
      path: "C:\\w\\a.py",
      machine: "gpu",
      place: null,
    })
  })

  it("keeps whole lines of a long part and says it is cut", () => {
    const { text, cut } = quoteText(`${"y".repeat(99)}\n`.repeat(100), 1, 100)
    expect(cut).toBe(true)
    expect(text.split("\n")).toHaveLength(40)
    expect(quoteText("z".repeat(9000), 1, 1)).toEqual({ text: "z".repeat(4000), cut: true })
  })
})

describe("finding the lines again", () => {
  it("stays where they are, whatever else changed and however they are indented", () => {
    expect(findPlace(FILE, said(3, 4))).toEqual({ from: 3, to: 4 })
    expect(findPlace(FILE.replace("x = 1", "x = 2"), said(3, 4))).toEqual({ from: 3, to: 4 })
    const indented = FILE.replace(/^(def|    return)/gm, "  $1").replaceAll("\n", "\r\n")
    expect(findPlace(indented, said(3, 4))).toEqual({ from: 3, to: 4 })
  })

  it("follows them to the nearest place they moved to", () => {
    expect(findPlace(`# new\n# head\n${FILE}`, said(3, 4))).toEqual({ from: 5, to: 6 })
    const twice = ["x = 1", "", "", "", "", "a", "x = 1", "b"].join("\n")
    expect(findPlace(twice, said(6, 6))).toEqual({ from: 7, to: 7 })
    expect(findPlace(twice, { lines: [3, 3], text: "x = 1" })).toEqual({ from: 1, to: 1 })
  })

  it("answers nothing when what stood there is gone", () => {
    expect(findPlace(FILE.replace("return 0", "return sum()"), said(3, 4))).toBeNull()
    expect(findPlace("", { lines: [40, 41] })).toBeNull()
  })

  it("knows a cut text by its beginning, and a change by what it left", () => {
    const long = "z".repeat(9000)
    const cut = { lines: [2, 2], ...quoteText(long, 1, 1) }
    expect(findPlace(`a\n${long}`, cut)).toEqual({ from: 2, to: 2 })
    const change = {
      lines: [3, 4],
      text: " def total(self):\n-    pass\n+    return 0",
      diff: true,
    }
    expect(findPlace(`#\n${FILE}`, change)).toEqual({ from: 4, to: 5 })
    expect(findPlace(FILE, { text: "+x = 1", diff: true })).toEqual({ from: 6, to: 6 })
    expect(findPlace(FILE, { lines: [3, 3], text: "-gone", diff: true })).toBeNull()
  })
})
