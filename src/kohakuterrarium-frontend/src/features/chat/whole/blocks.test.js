// @vitest-environment node
import { expect, it } from "vitest"

import { beginningOf } from "./beginning"
import { blocksOf } from "./blocks"

const LINES = Array.from({ length: 1000 }, (_, i) => `line ${i}`).join("\n")

it.each([
  ["lines", LINES],
  ["lines and an end of line", `${LINES}\n`],
  ["empty lines", `a\n\n\n${"\n".repeat(900)}b`],
  ["one long line among others", `first\n${"x".repeat(150000)}\nlast`],
  ["a long line of signs with two halves", `${"🐉".repeat(60000)}`],
])("loses nothing of %s", (_, text) => {
  const blocks = blocksOf(text).map((block) => block.text)
  expect(blocks.length).toBeGreaterThan(1)
  // A block that ends at the end of a line leaves it out, and is a line of its own.
  const signs = (all) => all.replace(/\n/g, "")
  expect(signs(blocks.join(""))).toBe(signs(text))
  expect(blocks.every((block) => block.isWellFormed())).toBe(true)
})

it.each([
  ["short", "short", false],
  ["a\nb", "a\nb", false],
  ["1\n2\n3\n4", "1\n2…", true],
  ["abcdefghijklmnop", "abcdefghij…", true],
])("shows of %j the beginning", (text, shown, cut) => {
  expect(beginningOf(text, { lines: 2, chars: 10 })).toEqual({ text: shown, cut })
})
