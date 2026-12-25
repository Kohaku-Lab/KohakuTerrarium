/** Where words of a rendered Markdown text stand in its source. Pure functions. */

// Marks of Markdown, which the reader does not see, and all space.
const UNSEEN = /[\s*_`~#>[\]()!|\\+-]/g
const ENOUGH = [32, 16, 8]

const seen = (text) => text.replace(UNSEEN, "")

/** The line of `source` where `words` begin, the one nearest to the text `before` them; 0 when not found. */
export function lineOfWords(source, words, before = "") {
  const lines = String(source || "")
    .split("\n")
    .map(seen)
  const whole = lines.join("")
  const near = seen(before).length
  for (const length of ENOUGH) {
    const start = seen(words).slice(0, length)
    if (!start) return 0
    let best = -1
    for (let at = whole.indexOf(start); at >= 0; at = whole.indexOf(start, at + 1))
      if (best < 0 || Math.abs(at - near) < Math.abs(best - near)) best = at
    if (best < 0) continue
    let passed = 0
    return 1 + lines.findIndex((line) => (passed += line.length) > best)
  }
  return 0
}
