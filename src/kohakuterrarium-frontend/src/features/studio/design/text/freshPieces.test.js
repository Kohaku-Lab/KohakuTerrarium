import { expect, it } from "vitest"

import { freshPieces } from "@/features/studio/design/text/freshPieces"

const marked = (before, now) =>
  freshPieces(before, now)
    .map(({ text, fresh }) => (fresh ? `[${text}]` : text))
    .join("")

it.each([
  ["nothing without a before", null, "It waters plants.", "It waters plants."],
  [
    "a sentence that came",
    "It waters plants.",
    "It waters plants. Not in winter.",
    "It waters plants.[ Not in winter.]",
  ],
  ["a word in Chinese", "你照顧植物。", "你照顧室內植物。", "你照顧[室內]植物。"],
  ["a line that came", "one\nthree", "one\ntwo\nthree", "one\n[two]\nthree"],
  ["nothing where words only went", "one\ntwo", "one", "one"],
])("marks %s", (_what, before, now, shown) => {
  expect(marked(before, now)).toBe(shown)
  // It stands under the text itself, letter for letter.
  expect(
    freshPieces(before, now)
      .map((one) => one.text)
      .join(""),
  ).toBe(now)
})
