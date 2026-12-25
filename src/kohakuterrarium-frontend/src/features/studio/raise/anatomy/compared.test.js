import { describe, expect, it } from "vitest"

import { comparedWords } from "./compared"

const part = (more) => ({ lead: "", lines: [], from: "", ...more })
const told = (before, now) =>
  comparedWords(part(before), part(now)).map(
    (row) => `${row.kind} ${row.label}|${row.pieces.join("|")}`,
  )

describe("what is another in the words of a part", () => {
  it.each([
    [
      "leaves out the sentences that stayed",
      { lead: "Reads mail.", lines: [{ text: "Effort: low" }] },
      { lead: "Reads mail.", lines: [{ text: "Effort: high" }] },
      ["removed |Effort: |low|", "added |Effort: |high|"],
    ],
    [
      "tells of a long list only what came and went",
      { lines: [{ label: "Tools", text: "a, b and 9 more", items: ["a", "b", "x"] }] },
      {
        lines: [
          { label: "Tools", text: "a, b and 9 more", items: ["a", "b", "y"], whole: "a, b, y" },
        ],
      },
      ["removed Tools||x|", "added Tools||y|"],
    ],
    [
      "says nothing is gone when a list only grew",
      { lines: [{ label: "Tools", text: "a", items: ["a"] }] },
      { lines: [{ label: "Tools", text: "a, b", items: ["a", "b"] }] },
      ["added Tools||b|"],
    ],
    [
      "puts another time before what it is told then, in full",
      { lines: [{ label: "Every day at 09:00", text: "Look at the mail." }] },
      { lines: [{ label: "Every Monday at 09:00", text: "Look at the mail." }] },
      [
        "removed Every day at 09:00||Look at the mail.|",
        "added Every Monday at 09:00||Look at the mail.|",
      ],
    ],
    [
      "marks the changed words of Chinese",
      { lines: [{ text: "每天看信，告訴我" }] },
      { lines: [{ text: "每週看信，告訴我" }] },
      ["removed |每|天|看信，告訴我", "added |每|週|看信，告訴我"],
    ],
    [
      "leaves the start of a prompt to the comparison of its file",
      { lead: "You read…", leadFromFile: true },
      { lead: "You write…", leadFromFile: true },
      [],
    ],
  ])("%s", (_what, before, now, rows) => {
    expect(told(before, now)).toEqual(rows)
  })
})
