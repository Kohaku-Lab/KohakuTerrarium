// @vitest-environment node
import { expect, it } from "vitest"

import { newInPatch, patchFiles, textHunks } from "@/features/questions/shown/compare"

const file = (name, ...lines) =>
  [
    `diff --git a/${name} b/${name}`,
    "index 1..2 100644",
    `--- a/${name}`,
    `+++ b/${name}`,
    `@@ -1,1 +1,${lines.length} @@`,
    ...lines,
    "",
  ].join("\n")

it.each(["\n", "\r\n"])("reads each file of a patch once, with line end %j", (end) => {
  const patch = (file("a.py", " x", "+one") + file("b c.py", " y", "+two")).replaceAll("\n", end)
  expect(patchFiles(patch).map((one) => [one.path, one.hunks.length])).toEqual([
    ["a.py", 1],
    ["b c.py", 1],
  ])
})

it("names files without lines to show, and what became of them", () => {
  const picture =
    "diff --git a/a b.png b/a b.png\nnew file mode 100644\nindex 0..1\nBinary files /dev/null and b/a b.png differ\n"
  const moved =
    "diff --git a/old.py b/new.py\nsimilarity index 100%\nrename from old.py\nrename to new.py\n"
  const files = patchFiles(file("a.py", "+Binary files ") + picture + moved)
  expect(files.map(({ path, notes }) => [path, ...notes])).toEqual([
    ["a.py"],
    ["a b.png", "new", "binary"],
    ["new.py", "renamed"],
  ])
  expect(newInPatch(files, picture).map((one) => one.path)).toEqual(["a.py", "new.py"])
})

it("reads a patch without the head of git", () => {
  const patch = "--- a/a.py\n+++ b/a.py\n@@ -1 +1 @@\n-x\n+y\n"
  expect(patchFiles(patch)).toMatchObject([{ path: "a.py", hunks: [{}] }])
})

it("keeps the hunks with a line the version before did not have", () => {
  const before = file("a.py", " x", "+one") + file("b.py", " y", "+two")
  const now = file("a.py", " x", "+one") + file("b.py", " y", "+three")
  expect(newInPatch(patchFiles(now), before).map((one) => one.path)).toEqual(["b.py"])
  expect(newInPatch(patchFiles(now), now)).toEqual([])
})

it("numbers the lines that a text changed, with three around them", () => {
  const rows = Array.from({ length: 20 }, (_, i) => `row ${i + 1}`)
  const after = rows.with(9, "new")
  const [hunk, ...more] = textHunks(rows.join("\n"), after.join("\n"))
  expect(more).toEqual([])
  expect(hunk).toMatchObject({ old_start: 7, old_lines: 7, new_start: 7, new_lines: 7 })
  expect(hunk.lines.find((line) => line.kind === "added")).toMatchObject({ text: "new", new: 10 })
})
