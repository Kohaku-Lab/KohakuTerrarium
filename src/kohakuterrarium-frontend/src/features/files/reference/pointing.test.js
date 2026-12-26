// @vitest-environment node
import { describe, expect, it } from "vitest"

import {
  POINTING_MIME,
  isPointing,
  linesPlace,
  pointedPearl,
  pointingAttachment,
  readPlace,
} from "./pointing"

const t = (key, values) => (values ? `${key} ${Object.values(values).join("-")}` : key)
const pearl = { key: "lead/w1", pearl_id: "w1", kind: "page", title: "Plan" }
const version = { number: 2, title: "Our plan" }

describe("what a pearl reports", () => {
  it("keeps the known fields, on one line and cut to size", () => {
    const { place, label } = readPlace({
      element: "svg > rect",
      text: "a\n  b" + "x".repeat(2000),
      label: "y".repeat(99),
      box: [0, 0.1, 0.5, 1],
      of: "canvas",
      onclick: "evil",
    })
    expect(Object.keys(place)).toEqual(["element", "text", "box", "of"])
    expect(place.text.startsWith("a b")).toBe(true)
    expect(place.text).toHaveLength(800)
    expect(label).toHaveLength(40)
  })

  it("drops what is no place", () => {
    for (const raw of [
      null,
      "x",
      {},
      { element: 5, text: {} },
      { box: [0, 1] },
      { box: [0, 0, 1, 9] },
    ])
      expect(readPlace(raw)).toBe(null)
    expect(readPlace({ box: [0, 0, 1, 1], of: "iframe" }).place.of).toBe("page")
  })
})

describe("the attachment", () => {
  it("names the version's title and the place, and tells the server which pearl it is", () => {
    const found = readPlace({ element: "rect", text: "us-east-1 240 ms", label: "us-east-1" })
    const { name, kind, pearlKey, existingPart } = pointingAttachment(pearl, version, found, t)
    expect([name, kind, pearlKey]).toEqual(["Our plan · us-east-1", "pointing", "lead/w1"])
    expect(existingPart.file).toMatchObject({ name, mime: POINTING_MIME, path: null })
    expect(JSON.parse(existingPart.file.content)).toEqual({
      pearl_id: "w1",
      title: "Our plan",
      kind: "page",
      version: 2,
      place: { element: "rect", text: "us-east-1 240 ms" },
    })
    expect(isPointing(existingPart)).toBe(true)
    expect(pointedPearl(existingPart)).toEqual({ id: "w1", number: 2 })
  })

  it("names lines, and an area without a name", () => {
    const text = "one\ntwo\nthree"
    const name = (found) => pointingAttachment(pearl, version, found, t).name
    expect(linesPlace(text, { from: 2, to: 3 }).place).toEqual({ lines: [2, 3], text: "two three" })
    expect(name(linesPlace(text, { from: 2, to: 2 }))).toBe("Our plan · pearl.point.line 2")
    expect(name(linesPlace(text, { from: 2, to: 3 }))).toBe("Our plan · pearl.point.lines 2-3")
    expect(name(readPlace({ box: [0, 0, 1, 1] }))).toBe("Our plan · pearl.point.area")
  })
})

it("does not take another file, or content it cannot read, for a pointing", () => {
  expect(isPointing({ type: "file", file: { name: "a.txt", mime: "text/plain" } })).toBe(false)
  for (const content of ["{", "null", '{"pearl_id":3}'])
    expect(pointedPearl({ type: "file", file: { mime: POINTING_MIME, content } })).toBe(null)
})
