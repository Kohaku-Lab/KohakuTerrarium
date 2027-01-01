/** A long text in blocks, so that a browser lays out only those it shows. */

const LINES = 200
const CHARS = 20000
// About what one line on the screen holds.
const WIDTH = 120

/** `[{text, lines}]` with about how many lines each takes; a block ends where a line does, but inside a line longer than a block. */
export function blocksOf(text) {
  const blocks = []
  let start = 0
  while (start < text.length) {
    let end = start
    let lines = 0
    while (end < text.length && lines < LINES && end - start < CHARS) {
      const next = text.indexOf("\n", end)
      const after = next < 0 ? text.length : next + 1
      if (after - start > 2 * CHARS) {
        end = lines ? end : wholeSign(text, start + CHARS)
        break
      }
      end = after
      lines++
    }
    // The end of the block is the end of its last line.
    const last = text[end - 1] === "\n" && end < text.length ? end - 1 : end
    blocks.push({
      text: text.slice(start, last),
      lines: Math.max(lines, Math.ceil((end - start) / WIDTH)),
    })
    start = end
  }
  return blocks
}

/** `at`, or one further where that would part a sign of two halves. */
const wholeSign = (text, at) => (/[\uDC00-\uDFFF]/.test(text[at] || "") ? at + 1 : at)
