/**
 * Hunks of a unified diff as a page shows them. A hunk is
 * `{ old_start, old_lines, new_start, new_lines, header, lines }` and a line
 * `{ kind: "context" | "added" | "removed", old, new, text }`; numbers are
 * null when they are not known. Pure functions.
 */

const CONTEXT = 3
export const SIGNS = { added: "+", removed: "−", context: "" }
const PATCH_SIGNS = { added: "+", removed: "-", context: " " }

const firstNew = (hunk) => (hunk.new_lines ? hunk.new_start : hunk.new_start + 1)

/** How many unchanged lines lie between hunk `i` and what is shown before it. */
export function gapBefore(hunks, i) {
  const hunk = hunks[i]
  if (hunk?.new_start == null) return 0
  const before = i ? hunks[i - 1] : null
  if (before && before.new_start == null) return 0
  return Math.max(0, firstNew(hunk) - (before ? firstNew(before) + before.new_lines : 1))
}

/** The number a line goes by: where it is now, or where it was when it is gone. */
export const lineNumber = (line) => line.new ?? line.old ?? null

/** Lines `from`..`to` of a hunk: `lines`, their first and last number or null, and `rows`, each behind its sign. */
export function partOf(hunk, from, to) {
  const part = hunk.lines.slice(from, to + 1)
  const now = part.map((line) => line.new).filter((n) => n != null)
  const numbers = now.length ? now : part.map(lineNumber).filter((n) => n != null)
  return {
    lines: numbers.length ? [numbers[0], numbers[numbers.length - 1]] : null,
    rows: part.map((line) => PATCH_SIGNS[line.kind] + line.text),
  }
}

/** The part of hunk `h` from its first to its last change, without the unchanged lines around them. */
export function changedPart(hunks, h) {
  const changed = hunks[h].lines.map((line) => line.kind !== "context")
  const from = changed.indexOf(true)
  return from < 0
    ? { hunk: h, from: 0, to: changed.length - 1 }
    : { hunk: h, from, to: changed.lastIndexOf(true) }
}

/** The line `step` lines on from the picked one, across hunks; the picked one at an end. */
export function movePick(hunks, { hunk, from, to }, step) {
  let at = hunk
  let line = (step > 0 ? to : from) + step
  while (at >= 0 && at < hunks.length && (line < 0 || line >= hunks[at].lines.length)) {
    if (line < 0) {
      at -= 1
      line += hunks[at]?.lines.length || 0
    } else {
      line -= hunks[at].lines.length
      at += 1
    }
  }
  return hunks[at] ? { hunk: at, from: line, to: line } : { hunk, from, to }
}

/** Added and removed lines of all hunks. */
export function countChanges(hunks) {
  const count = (kind) =>
    hunks.reduce((sum, hunk) => sum + hunk.lines.filter((line) => line.kind === kind).length, 0)
  return { added: count("added"), removed: count("removed") }
}

/** The two texts of hunks that hold every line of a file: `{old, new}`. */
export function bothTexts(hunks) {
  const side = (other) => {
    const lines = hunks.flatMap((hunk) => hunk.lines).filter((line) => line.kind !== other)
    const end = !lines.length || lines[lines.length - 1].no_newline ? "" : "\n"
    return lines.map((line) => line.text).join("\n") + end
  }
  return { old: side("added"), new: side("removed") }
}

/** What `text` was before the changes in `hunks`; null when their new lines are not in it. */
export function textBefore(text, hunks) {
  const now = text.split(/\r?\n/)
  let before = []
  let at = 0
  for (const hunk of hunks) {
    before = before.concat(now.slice(at, firstNew(hunk) - 1))
    at = firstNew(hunk) - 1
    for (const line of hunk.lines) {
      if (line.kind !== "removed" && now[at++] !== line.text) return null
      if (line.kind !== "added") before.push(line.text)
    }
  }
  return before.concat(now.slice(at)).join("\n")
}

const splitLines = (text) => {
  const lines = String(text ?? "").split("\n")
  if (lines[lines.length - 1] === "") lines.pop()
  return lines.map((line) => line.replace(/\r$/, ""))
}

const unnumbered = (lines) => ({
  old_start: null,
  old_lines: null,
  new_start: null,
  new_lines: null,
  header: "",
  lines,
})

const line = (kind, text, old = null, now = null) => ({ kind, text, old, new: now })

/** One hunk without numbers that turns `before` into `after`, or null when they are equal. */
export function replacementHunk(before, after) {
  const old = splitLines(before)
  const now = splitLines(after)
  let head = 0
  while (head < old.length && head < now.length && old[head] === now[head]) head += 1
  let tail = 0
  while (
    tail < Math.min(old.length, now.length) - head &&
    old[old.length - 1 - tail] === now[now.length - 1 - tail]
  )
    tail += 1
  const removed = old.slice(head, old.length - tail)
  const added = now.slice(head, now.length - tail)
  if (!removed.length && !added.length) return null
  return unnumbered([
    ...old.slice(Math.max(0, head - CONTEXT), head).map((text) => line("context", text)),
    ...removed.map((text) => line("removed", text)),
    ...added.map((text) => line("added", text)),
    ...now
      .slice(now.length - tail, now.length - tail + CONTEXT)
      .map((text) => line("context", text)),
  ])
}

const HUNK_HEAD = /^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*?)\r?$/

/** The hunks of a unified diff given as text. */
export function parsePatch(patch) {
  const hunks = []
  let old = 0
  let now = 0
  let left = 0
  for (const text of String(patch || "").split("\n")) {
    const head = left > 0 ? null : HUNK_HEAD.exec(text)
    if (head) {
      const [oldLines, newLines] = [Number(head[2] ?? 1), Number(head[4] ?? 1)]
      old = Number(head[1])
      now = Number(head[3])
      left = oldLines + newLines
      hunks.push({
        old_start: old,
        old_lines: oldLines,
        new_start: now,
        new_lines: newLines,
        header: head[5].trim(),
        lines: [],
      })
      continue
    }
    if (left <= 0 || text.startsWith("\\")) continue
    const { lines } = hunks[hunks.length - 1]
    const rest = text.slice(1).replace(/\r$/, "")
    if (text[0] === "+") lines.push(line("added", rest, null, now++))
    else if (text[0] === "-") lines.push(line("removed", rest, old++, null))
    else lines.push(line("context", rest, old++, now++))
    left -= text[0] === "+" || text[0] === "-" ? 1 : 2
  }
  return hunks
}
