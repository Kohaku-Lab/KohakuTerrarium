/**
 * Finds the ``<ui>`` blocks of a reply.
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/split.py``; both run
 * ``tests/fixtures/kt_ui_markup.json``.
 */

import { FENCE, IMPLICIT_COMPONENTS, IMPLICIT_START, isElement, readRun, readTree } from "./lex.js"

const BLOCK = /^<ui(?=[\s>/]|$)/
const STRAY = /^<\/ui\s*>[ \t]*$/
// ``<ui>`` after words, with a component right behind it.
const LATE = /<ui(?:\s[^<>\n]*)?>\s*(?=<[a-z])/y
const PARTIAL = /^<\/?[a-z_]*$/
const TAGS = ["ui", "/ui", "table", ...IMPLICIT_COMPONENTS]
const STARTS = TAGS.map((name) => `<${name}`)

/** Whether ``splitMarkup`` could find a block, or the start of one, in ``text`` (a cheap look). */
export function mayHaveMarkup(text, { streaming = false } = {}) {
  if (typeof text !== "string" || !text.includes("<")) return false
  if (STARTS.some((tag) => text.includes(tag))) return true
  return streaming && partialStart(text.slice(text.lastIndexOf("\n") + 1)) >= 0
}

function startsRun(line) {
  IMPLICIT_START.lastIndex = 0
  return IMPLICIT_START.test(line)
}

/** Where the part of ``line`` that may still grow into the start of a block begins, or -1. */
function partialStart(line) {
  const at = line.lastIndexOf("<")
  if (at < 0) return -1
  const tail = line.slice(at)
  const alone = at <= 3 && !line.slice(0, at).trim()
  if (alone) {
    if (tail.startsWith("<table ") && !tail.includes(">")) return at
    return PARTIAL.test(tail) && STARTS.some((tag) => tag.startsWith(tail)) ? at : -1
  }
  return tail.length > 1 && /^<ui?(?:\s[^<>]*)?>?\s*$/.test(tail) && line[at - 1] !== "`" ? at : -1
}

class Splitter {
  constructor(text, final) {
    this.text = text
    this.final = final
    this.segments = []
    // where the Markdown that is not yet cut off begins
    this.said = 0
  }

  /** Cuts off the Markdown before ``end``; the rest goes on at ``following``. */
  markdown(end, following) {
    if (end > this.said)
      this.segments.push({ kind: "markdown", text: this.text.slice(this.said, end) })
    this.said = following
  }

  block(start, tree, source) {
    if (tree.over && !tree.root.children.some(isElement)) {
      // nothing but words in it: they are the reply
      this.markdown(start, tree.end)
      return tree.end
    }
    const closed = tree.closed || (tree.over && this.final)
    this.markdown(start, tree.end)
    this.segments.push({ kind: "ui", source, closed })
    return tree.end
  }

  /** The block that ``<ui`` opens at ``start``; ``at`` is where its line begins. */
  opened(at, start) {
    const tree = readTree(this.text, start, this.final)
    return this.block(at, tree, this.text.slice(start, tree.end))
  }

  /** The bare components from ``start``, as if ``<ui>`` stood around them. */
  run(at, start) {
    const { text } = this
    const tree = readRun(text, start, this.final)
    const parts = tree.root.children.filter(isElement)
    let source = parts
      .map((part, i) => {
        const end = i < parts.length - 1 ? part.end : tree.end
        return text.slice(part.start, end).trimEnd()
      })
      .join("\n")
    if (!parts.length || !(tree.closed || tree.over)) source = text.slice(start)
    return this.block(at, tree, tree.closed ? `<ui>\n${source}\n</ui>` : `<ui>\n${source}`)
  }

  split() {
    const { text } = this
    const size = text.length
    let i = 0
    let fence = ""
    let fresh = true
    while (i < size) {
      const newline = text.indexOf("\n", i)
      const lineEnd = newline < 0 ? size : newline
      const line = text.slice(i, lineEnd)
      const stripped = line.replace(/^ +/, "")
      const start = i + line.length - stripped.length
      const marker = FENCE.exec(line)
      if (fresh && start - i <= 3) {
        if (fence) {
          if (marker?.[1].startsWith(fence) && !line.slice(marker[0].length).trim()) fence = ""
        } else if (marker) fence = marker[1]
        else if (BLOCK.test(stripped)) {
          i = this.opened(i, start)
          fresh = false
          continue
        } else if (startsRun(stripped)) {
          i = this.run(i, start)
          fresh = false
          continue
        } else if (STRAY.test(stripped)) this.markdown(i, Math.min(size, lineEnd + 1))
      }
      const late = !fence && line.includes("<ui") ? this.late(i, lineEnd) : -1
      if (late >= 0) {
        this.markdown(late, late)
        i = this.opened(late, late)
        fresh = false
        continue
      }
      i = lineEnd + 1
      fresh = true
    }
    if (!this.final && !fence) this.hold()
    if (this.said < size) this.markdown(size, size)
    return this.segments
  }

  /** Leaves out a last line that may still become the start of a block. */
  hold() {
    const from = Math.max(this.said, this.text.lastIndexOf("\n") + 1)
    const at = partialStart(this.text.slice(from))
    if (at >= 0) this.markdown(from + at, this.text.length)
  }

  /** A block that opens at the end of a line of words, or -1. */
  late(i, lineEnd) {
    const line = this.text.slice(i, lineEnd)
    for (let at = line.indexOf("<ui"); at >= 0; at = line.indexOf("<ui", at + 1)) {
      const before = line.slice(0, at)
      LATE.lastIndex = i + at
      if (before.trim() && before.split("`").length % 2 && LATE.test(this.text)) return i + at
    }
    return -1
  }
}

/**
 * Cut a reply into ``{kind: "markdown", text}`` and ``{kind: "ui", source, closed}``.
 *
 * A block starts with ``<ui`` at the start of a line (up to three spaces of indent) outside
 * fenced code, and ends with ``</ui>``; one that is never closed ends after its last
 * component. A line that starts with a component that has no HTML meaning (``callout``,
 * ``stat``, …) opens an implicit block holding that run of components. ``streaming`` is a
 * reply that still comes: a last line that may become a block is held back.
 */
export function splitMarkup(text, { streaming = false } = {}) {
  const value = String(text ?? "")
  if (!value) return []
  if (!streaming && !mayHaveMarkup(value)) return [{ kind: "markdown", text: value }]
  return new Splitter(value, !streaming).split()
}
