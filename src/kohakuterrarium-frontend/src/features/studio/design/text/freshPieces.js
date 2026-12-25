import { lineDiff } from "@/design/diff/lineDiff"
import { pieces } from "@/features/studio/raise/anatomy/compared"

/**
 * `now` in pieces `{ text, fresh }`, fresh being what `before` did not have; null says nothing
 * of before. With the text `its` only what came with that one is fresh.
 */
export function freshPieces(before, now, its = null) {
  if (before === null || before === now || !now) return [{ text: now || "", fresh: false }]
  const lines = lineDiff(before, now)
  const came = its === null ? null : new Set(its.split("\n"))
  const found = []
  const say = (text, fresh) => text && found.push({ text, fresh })
  let gone = []
  let first = true
  for (const { kind, text } of lines) {
    if (kind === "del") {
      gone.push(text)
      continue
    }
    if (!first) say("\n", false)
    first = false
    if (kind === "same" || (came && !came.has(text))) {
      gone = []
      say(text, false)
      continue
    }
    const [head, middle, tail] = gone.length ? pieces(text, gone.shift()) : ["", text, ""]
    say(head, false)
    say(middle, true)
    say(tail, false)
  }
  return found
}
