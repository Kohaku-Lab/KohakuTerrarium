// @vitest-environment node
import { describe, expect, it } from "vitest"

import { spokenPieces } from "@/features/session/chat/spokenPieces"

/** What is said of `text` when it arrives a few letters at a time. */
function said(text, step = 7) {
  const pieces = spokenPieces()
  const out = []
  for (let end = step; end < text.length; end += step) out.push(pieces.next(text.slice(0, end)))
  out.push(pieces.next(text, true))
  return out.filter(Boolean)
}

const SENTENCE = "The jars of this shelf are full and stand in the light. "
const CODE = "```python\nprint(1)\n\nprint(2)\n```"

describe("an answer read aloud while it is written", () => {
  it.each([
    ["one short line", "It is done.", ["It is done."]],
    ["paragraphs", "First.\n\nSecond, longer.\n\nThird.", ["First.", "Second, longer.", "Third."]],
    ["code with an empty line in it", `See:\n\n${CODE}\n\nSo.`, ["See:", CODE, "So."]],
  ])("comes in whole parts: %s", (_, text, parts) => {
    expect(said(text)).toEqual(parts)
  })

  it.each([
    ["spaces", SENTENCE.repeat(12).trim(), /\.$/],
    ["no spaces", "架子上的罐子都滿了，放在有光的地方。".repeat(30), /。$/],
  ])("does not wait for the end of a long paragraph: %s", (_, text, end) => {
    const parts = said(text)
    expect(parts.length).toBeGreaterThan(1)
    for (const part of parts) expect(part).toMatch(end)
    expect(parts.join("").replace(/\s/g, "")).toBe(text.replace(/\s/g, ""))
  })

  it("begins anew when the answer was written anew", () => {
    const pieces = spokenPieces()
    pieces.next("Old words.\n\nMore")
    expect(pieces.next("New words.", true)).toBe("New words.")
  })
})
