/** What is new in a shown file since the version of the question before. Pure functions. */

import { parsePatch } from "@/design/diff/diffLines"
import { lineDiff } from "@/features/session/model/debug/debugModel"

const CONTEXT = 3

/** The files of a patch: `[{path, hunks}]`; one without names has the path "". */
export function patchFiles(text) {
  const parts = String(text || "").split(/^(?=diff --git |--- [^\n]*\n\+\+\+ )/m)
  const files = []
  for (const part of parts) {
    // The head of git and the names of the file are two pieces of one file.
    const own = part.startsWith("--- ") && files.at(-1)?.open ? files.pop() : null
    const whole = (own?.text || "") + part
    const hunks = parsePatch(whole)
    const path =
      /^\+\+\+ (?:b\/)?([^\t\r\n]+)/m.exec(whole)?.[1].replace(/^\/dev\/null$/, "") ||
      /^--- (?:a\/)?([^\t\r\n]+)/m.exec(whole)?.[1] ||
      /^diff --git a\/(\S+)/.exec(whole)?.[1] ||
      ""
    if (hunks.length || path)
      files.push({ path, hunks, text: whole, open: !hunks.length && part.startsWith("diff --git") })
  }
  return files.map(({ path, hunks }) => ({ path, hunks }))
}

const changes = (hunk) => hunk.lines.filter((line) => line.kind !== "context")
const keyOf = (path, line) => `${path}\0${line.kind}\0${line.text}`

/** The hunks of `files` with a changed line that the patch `before` does not have. */
export function newInPatch(files, before) {
  const known = new Set(
    patchFiles(before).flatMap(({ path, hunks }) =>
      hunks.flatMap((hunk) => changes(hunk).map((line) => keyOf(path, line))),
    ),
  )
  return files
    .map(({ path, hunks }) => ({
      path,
      hunks: hunks.filter((hunk) => changes(hunk).some((line) => !known.has(keyOf(path, line)))),
    }))
    .filter(({ hunks }) => hunks.length)
}

/** The hunks that turn the text `before` into `after`. */
export function textHunks(before, after) {
  let [old, now] = [1, 1]
  const lines = lineDiff(before, after).map(({ kind, text }) => {
    if (kind === "same") return { kind: "context", text, old: old++, new: now++ }
    if (kind === "del") return { kind: "removed", text, old: old++, new: null }
    return { kind: "added", text, old: null, new: now++ }
  })
  const near = lines.map((_, i) =>
    lines.slice(Math.max(0, i - CONTEXT), i + CONTEXT + 1).some((line) => line.kind !== "context"),
  )
  const hunks = []
  lines.forEach((line, i) => {
    if (!near[i]) return
    if (!near[i - 1]) hunks.push([])
    hunks.at(-1).push(line)
  })
  return hunks.map((part) => {
    const [olds, news] = [part.filter((l) => l.old != null), part.filter((l) => l.new != null)]
    return {
      old_start: olds[0]?.old ?? 0,
      old_lines: olds.length,
      new_start: news[0]?.new ?? 0,
      new_lines: news.length,
      header: "",
      lines: part,
    }
  })
}
