import { expect, it } from "vitest"

import { isStillThere, withoutIts } from "@/features/studio/design/changes/keepers"

const FILE = "prompts/system.md"
const state = (text, config = {}) => ({ config, prompts: { [FILE]: text } })

it.each([
  ["the keeper's line is there", "one", "one\ntwo", "one\ntwo", true],
  ["the user wrote on below it", "one", "one\ntwo", "one\ntwo\nthree", true],
  ["it was taken back, and the user wrote something", "one", "one\ntwo", "one\nthree", false],
  ["a line that the keeper took out is still gone", "one\ntwo", "one", "one\nthree", true],
  [
    "the user polished the keeper's line",
    "Knows tea.",
    "Knows green tea.",
    "Knows green teas.",
    true,
  ],
  [
    "it was taken back, and the user wrote there",
    "Knows tea.",
    "Knows green tea.",
    "Knows tees.",
    false,
  ],
  ["the keeper's line went too", "one\ntwo\nend", "one\n2\nend", "one\nend", false],
  [
    "it was taken back, and the user wrote a part of their own with an empty line before it",
    "one",
    "one\n\n## Style\n}",
    "one\n\n## Units\n}",
    false,
  ],
  ["empty lines alone came", "one\ntwo", "one\n\ntwo", "one\n\ntwo", true],
])("marks who it is only while %s", (_what, before, its, now, marked) => {
  expect(isStillThere("who", state(before), state(its), state(now))).toBe(marked)
})

it("does not call the user's own model or timer the keeper's", () => {
  const llm = (name) => state("", { controller: { llm: name } })
  expect(isStillThere("model", llm("a"), llm("b"), llm("b"))).toBe(true)
  expect(isStillThere("model", llm("a"), llm("b"), llm("c"))).toBe(false)
  const wakes = (...times) =>
    state("", { triggers: times.map((daily_at) => ({ options: { daily_at } })) })
  expect(isStillThere("wakes", wakes(), wakes("16:00"), wakes("16:00", "18:00"))).toBe(true)
  expect(isStillThere("wakes", wakes(), wakes("16:00"), wakes("18:00"))).toBe(false)
  expect(isStillThere("wakes", wakes("9:00"), wakes("16:00"), wakes("18:00"))).toBe(false)
})

it("does not call code of a tool the keeper's once that was taken back", () => {
  const file = "tools/note.py"
  const config = { tools: [{ name: "note", module: `./${file}` }] }
  const its = { config, files: { [file]: { before: "a = 1", now: "a = 1\nb = 2" } } }
  const shows = (now) => {
    const before = { config, files: { [file]: { before: "a = 1", now } } }
    return isStillThere("tools:note", before, its, { config })
  }
  expect(shows("a = 1\nb = 2\nc = 3")).toBe(true)
  expect(shows("a = 1\nc = 3")).toBe(false)
})

it.each([
  ["everything where nobody wrote since", "one", "one\ntwo", "one\ntwo", "one"],
  [
    "and keeps what the user wrote since",
    "one",
    "one\ntwo",
    "zero\none\ntwo\nthree",
    "zero\none\nthree",
  ],
  [
    "a line the user polished, with the old one back",
    "old\nend",
    "new\nend",
    "newer\nend",
    "old\nend",
  ],
  ["a line that went", "one\ntwo", "one", "one\nthree", "one\ntwo\nthree"],
])("takes back %s", (_what, before, its, now, left) => {
  expect(withoutIts(before, its, now)).toBe(left)
})
