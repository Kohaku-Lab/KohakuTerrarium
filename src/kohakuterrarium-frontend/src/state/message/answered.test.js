// @vitest-environment node
import { readFileSync } from "node:fs"

import { expect, it } from "vitest"

import { answeredWords, partOfQuote, quoteOf, splitAnswered } from "./answered"
import { extractTextPreview } from "./multimodal"

const { cases } = JSON.parse(readFileSync("../../tests/fixtures/answered.json", "utf-8"))

it.each(cases)("tells of a message what the server tells: $words", ({ given, said, words }) => {
  expect(quoteOf(given)).toEqual(said)
  expect(answeredWords(said)).toBe(words)
})

it.each([
  [{ chosen: "the *second*\nstep", text: "First, the second step" }, "the *second* step"],
  [{ text: "x".repeat(161) }, `${"x".repeat(159)}…`],
  [{ files: ["a.png", "b.txt"], tools: ["bash"] }, "a.png, b.txt"],
  [{ tools: ["bash", "edit", "bash"] }, "bash ×2, edit"],
  [{}, ""],
])("shows of %j: %s", (given, words) => {
  expect(answeredWords(quoteOf({ by: "creature", ...given }))).toBe(words)
})

it("is taken off a message, and is not among its words", () => {
  const said = quoteOf({ by: "creature", turn: 2, text: "The kettle is on the stove." })
  const words = { type: "text", text: "Thank you" }
  const file = { type: "file", file: { name: "a.txt", mime: "text/plain", content: "{}" } }
  const content = [partOfQuote(said), words, file]
  expect(splitAnswered(content)).toEqual({ quote: said, rest: [words, file] })
  expect(splitAnswered([words, file])).toEqual({ quote: null, rest: [words, file] })
  expect(splitAnswered("Thank you")).toEqual({ quote: null, rest: "Thank you" })
  expect(extractTextPreview(content)).toBe("Thank you [file]")
})
