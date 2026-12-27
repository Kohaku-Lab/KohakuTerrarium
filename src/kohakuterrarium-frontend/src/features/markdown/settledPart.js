/**
 * Where, in the HTML of a block that still grows, everything before is done: behind the
 * last row, item or paragraph but one. What is written next can only change what follows
 * there, or else the beginning differs too and shows it.
 */

/** Elements whose children stand by themselves: each can be drawn without those before it. */
const HOLDERS = new Set(["table", "thead", "tbody", "ul", "ol", "li", "blockquote"])
const VOID = new Set(["area", "br", "col", "embed", "hr", "img", "input", "source", "wbr"])
const TAG = /<(\/?)([a-z][^\s/>]*)(?:"[^"]*"|[^">])*>/gi

/**
 * `{ at, open }` for `html`: all before `at` is done, and `open` names the elements that
 * are open there, from the outside in. Null when there is no such place. `from` is the
 * answer for an earlier text with the same beginning.
 */
export function settledPart(html, from = null) {
  const open = from ? [...from.open] : []
  // How many of the open elements hold parts, counted from the outside.
  let holders = open.length
  let last = from?.at ?? 0
  let found = null
  TAG.lastIndex = last
  for (let tag = TAG.exec(html); tag; tag = TAG.exec(html)) {
    const [whole, closes, written] = tag
    const name = written.toLowerCase()
    const inHolder = open.length === holders
    if (closes) {
      if (open.pop() !== name) return null
      holders = Math.min(holders, open.length)
    } else {
      if (inHolder && open.length) found = { at: last, open: [...open] }
      if (!open.length && tag.index > 0) return null
      if (!VOID.has(name) && !whole.endsWith("/>")) {
        if (inHolder && HOLDERS.has(name)) holders += 1
        open.push(name)
      }
    }
    if (open.length === holders) last = TAG.lastIndex
  }
  return open.length ? null : found
}
