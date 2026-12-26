// @vitest-environment node
import { readFileSync } from "node:fs"
import { describe, expect, it } from "vitest"

import { plainLine, plainText } from "./plainText"

const CASES = JSON.parse(readFileSync("../../tests/fixtures/plain_text.json", "utf-8"))

describe("plain text", () => {
  it.each(CASES.one_line)("says %j on one line", (text, plain) => {
    expect(plainLine(text)).toBe(plain)
  })

  it.each(CASES.lines)("says %j line by line", (text, plain) => {
    expect(plainText(text)).toBe(plain)
  })

  it.each(CASES.alone)("leaves %j alone", (text) => {
    expect(plainText(text)).toBe(text)
  })

  it("takes nothing for text", () => {
    expect([plainLine(undefined), plainLine(null)]).toEqual(["", ""])
  })
})
