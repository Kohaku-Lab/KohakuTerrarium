import { describe, expect, it } from "vitest"

import {
  changedPart,
  gapBefore,
  movePick,
  parsePatch,
  placeOf,
  quoteLines,
  replacementHunk,
} from "./diffLines"

const PATCH = `--- a/x.py
+++ b/x.py
@@ -3,3 +3,4 @@ def a():
 three
-four
+FOUR
+four and a half
 five
@@ -20,2 +21 @@
-twenty
 twenty one
\\ No newline at end of file`

const kinds = (hunk) => hunk.lines.map((line) => [line.kind[0], line.old, line.new, line.text])

describe("diffLines", () => {
  it("reads a patch with the numbers both sides have", () => {
    const [first, second] = parsePatch(PATCH)
    expect(first.header).toBe("def a():")
    expect(kinds(first)).toEqual([
      ["c", 3, 3, "three"],
      ["r", 4, null, "four"],
      ["a", null, 4, "FOUR"],
      ["a", null, 5, "four and a half"],
      ["c", 5, 6, "five"],
    ])
    expect(kinds(second)).toEqual([
      ["r", 20, null, "twenty"],
      ["c", 21, 21, "twenty one"],
    ])
  })

  it("does not take a removed line that looks like a header for a new part", () => {
    const [hunk, ...rest] = parsePatch("@@ -1,2 +1,1 @@\n-@@ -9 +9 @@\n keep")
    expect(rest).toEqual([])
    expect(kinds(hunk)).toEqual([
      ["r", 1, null, "@@ -9 +9 @@"],
      ["c", 2, 1, "keep"],
    ])
  })

  it("counts what is left out before each part, also when a part only removes", () => {
    const hunks = parsePatch(PATCH)
    expect([gapBefore(hunks, 0), gapBefore(hunks, 1)]).toEqual([2, 14])
    // "+4,0" stands after line 4.
    expect(gapBefore(parsePatch("@@ -5,1 +4,0 @@\n-five"), 0)).toBe(4)
    expect(gapBefore(parsePatch("@@ -0,0 +1,1 @@\n+one"), 0)).toBe(0)
    expect(gapBefore([replacementHunk("a", "b")], 0)).toBe(0)
  })

  it("shows a replacement by what differs in it, with a few lines around", () => {
    expect(
      kinds(replacementHunk("1\n2\n3\n4\nold\nend\n", "1\n2\n3\n4\nnew\nmore\nend\n")),
    ).toEqual([
      ["c", null, null, "2"],
      ["c", null, null, "3"],
      ["c", null, null, "4"],
      ["r", null, null, "old"],
      ["a", null, null, "new"],
      ["a", null, null, "more"],
      ["c", null, null, "end"],
    ])
    // A repeated line belongs to one end only.
    expect(kinds(replacementHunk("x\n", "x\nx\n"))).toEqual([
      ["c", null, null, "x"],
      ["a", null, null, "x"],
    ])
    expect(replacementHunk("same\r\n", "same\n")).toBeNull()
    expect(replacementHunk("", undefined)).toBeNull()
  })

  it("names the place by the numbers the file has now, and by the old ones for what is gone", () => {
    const [hunk] = parsePatch(PATCH)
    expect(placeOf("x.py", hunk, 1, 3)).toBe("x.py:4-5")
    expect(placeOf("x.py", hunk, 1, 1)).toBe("x.py:4")
    expect(placeOf("x.py", replacementHunk("a", "b"), 0, 1)).toBe("x.py")
  })

  it("quotes lines as a diff that a fence in them cannot close, and cuts a long part", () => {
    const [hunk] = parsePatch("@@ -1,1 +1,2 @@\n-```js\n+````js\n+x")
    expect(quoteLines("a.md", hunk, 0, 2)).toBe("a.md:1-2\n`````diff\n-```js\n+````js\n+x\n`````\n")
    const long = replacementHunk("", Array.from({ length: 30 }, (_, i) => `l${i}`).join("\n"))
    const quote = quoteLines("a", long, 0, 29).split("\n")
    expect(quote.slice(20, 24)).toEqual(["+l18", "+l19", "… (10 more)", "```"])
  })

  it("picks what changed, and moves the picked line across parts but not out of them", () => {
    const hunks = parsePatch(PATCH)
    expect(changedPart(hunks, 0)).toEqual({ hunk: 0, from: 1, to: 3 })
    expect(movePick(hunks, { hunk: 0, from: 1, to: 3 }, 1)).toEqual({ hunk: 0, from: 4, to: 4 })
    expect(movePick(hunks, { hunk: 0, from: 4, to: 4 }, 1)).toEqual({ hunk: 1, from: 0, to: 0 })
    expect(movePick(hunks, { hunk: 1, from: 0, to: 0 }, -1)).toEqual({ hunk: 0, from: 4, to: 4 })
    expect(movePick(hunks, { hunk: 0, from: 0, to: 0 }, -1)).toEqual({ hunk: 0, from: 0, to: 0 })
    expect(movePick(hunks, { hunk: 1, from: 1, to: 1 }, 1)).toEqual({ hunk: 1, from: 1, to: 1 })
  })
})
