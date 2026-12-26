// @vitest-environment node
// "Keep both" would lose or misplace lines of the user or of the creature.
import { expect, it } from "vitest"

import { mergeLines } from "./mergeLines"

const base = "title\none\ntwo\nthree\nfour\n"

it.each([
  [
    "changes far apart",
    "Title\none\ntwo\nthree\nfour\n",
    "title\none\ntwo\nthree\nFOUR\n",
    "Title\none\ntwo\nthree\nFOUR\n",
  ],
  [
    "changes in lines that follow each other",
    "title\nONE\ntwo\nthree\nfour\n",
    "title\none\nTWO\nthree\nfour\n",
    "title\nONE\nTWO\nthree\nfour\n",
  ],
  [
    "a line taken out and one put in",
    "title\ntwo\nthree\nfour\n",
    "title\none\ntwo\nthree\nfour\nfive\n",
    "title\ntwo\nthree\nfour\nfive\n",
  ],
  [
    "a line put in right before a changed one",
    "title\nnew\none\ntwo\nthree\nfour\n",
    "title\nONE\ntwo\nthree\nfour\n",
    "title\nnew\nONE\ntwo\nthree\nfour\n",
  ],
  [
    "a line put in right after a changed one",
    "title\none\nnew\ntwo\nthree\nfour\n",
    "title\nONE\ntwo\nthree\nfour\n",
    "title\nONE\nnew\ntwo\nthree\nfour\n",
  ],
  [
    "several changes, one of them made by both",
    "Title\none\ntwo\nTHREE\nfour\n",
    "Title\none\ntwo\nthree\nfour\n5\n",
    "Title\none\ntwo\nTHREE\nfour\n5\n",
  ],
  ["only one side changed anything", base, "title\nthree\n", "title\nthree\n"],
])("puts together %s", (_, mine, theirs, both) => {
  expect(mergeLines(base, mine, theirs)).toBe(both)
  expect(mergeLines(base, theirs, mine)).toBe(both)
})

it.each([
  ["the same line changed", "title\nmine\ntwo\nthree\nfour\n", "title\ntheirs\ntwo\nthree\nfour\n"],
  [
    "different lines put in at one place",
    "title\none\nmine\ntwo\nthree\nfour\n",
    "title\none\ntheirs\ntwo\nthree\nfour\n",
  ],
  [
    "a line changed that the other took out with its neighbours",
    "title\none\nTWO\nthree\nfour\n",
    "title\nfour\n",
  ],
  [
    "a line put into a piece the other took out",
    "title\none\nnew\ntwo\nthree\nfour\n",
    "title\nthree\nfour\n",
  ],
])("does not choose between %s", (_, mine, theirs) => {
  expect(mergeLines(base, mine, theirs)).toBe(null)
  expect(mergeLines(base, theirs, mine)).toBe(null)
})
