// @vitest-environment node
import { describe, expect, it } from "vitest"

import {
  changedPart,
  gapBefore,
  movePick,
  parsePatch,
  partOf,
  replacementHunk,
  textBefore,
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

  it("finds the text before the changes, and none for a file that is another by now", () => {
    const hunks = parsePatch("@@ -3 +3,2 @@\n-c\n+C\n+c2\n@@ -6 +6,0 @@\n-f\n@@ -8,0 +8 @@\n+new")
    expect(textBefore("a\nb\nC\nc2\nd\ne\ng\nnew\nh\n", hunks)).toBe("a\nb\nc\nd\ne\nf\ng\nh\n")
    expect(textBefore("a\nb\nc\n", hunks)).toBe(null)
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

  it("gives lines by the numbers the file has now, and by the old ones for what is gone", () => {
    const [hunk] = parsePatch(PATCH)
    expect(partOf(hunk, 1, 3).lines).toEqual([4, 5])
    expect(partOf(hunk, 1, 1).lines).toEqual([4, 4])
    const written = replacementHunk("a", "b")
    expect(partOf(written, 0, 1)).toEqual({ lines: null, rows: ["-a", "+b"] })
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
