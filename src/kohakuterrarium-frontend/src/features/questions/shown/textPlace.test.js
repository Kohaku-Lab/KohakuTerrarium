// @vitest-environment node
import { expect, it } from "vitest"

import { lineOfWords } from "@/features/questions/shown/textPlace"

const LETTER =
  "# New *windows*\n\nDear Ms. Berg,\n\nThe **kitchen** is wet,\nthe hall too.\n\n- the frame\n- the door\n\nThe kitchen is wet, really."

it.each([
  ["New windows", "", 1],
  ["The kitchen is wet, the hall too.", "New windows Dear Ms. Berg,", 5],
  ["the hall", "New windows Dear Ms. Berg, The kitchen is wet,", 6],
  ["the door", "New windows Dear Ms. Berg, The kitchen is wet, the hall too. the frame", 9],
  ["The kitchen is wet, really.", LETTER, 11],
  ["nothing of this", "", 0],
])("finds %j in the source", (words, before, line) => {
  expect(lineOfWords(LETTER, words, before)).toBe(line)
})
