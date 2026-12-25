/**
 * Reads the tags of a ``<ui>`` block into a tree, whatever is wrong with them.
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/lex.py``; both run
 * ``tests/fixtures/kt_ui_markup.json``. ``readTree`` gives ``{root, end, closed, cut, over}``:
 * the elements of the block, where it ends in the text, whether ``</ui>`` ended it, whether
 * the text ended inside one of its parts and whether another block or text follows.
 *
 * An element is ``{name, kind, start, attrs, children, raw, end, cut}``: ``name`` is the plain
 * name it was written with, ``kind`` the component it stands for ("" for a part or something
 * unknown), ``raw`` the content of a component that takes it as written. Words between tags
 * are ``{text, start, end}``. An attribute is ``{name, kind, value}`` with the kind ``str``
 * (quoted), ``expr`` (braced) or ``bare``.
 */

import { MAX_DEPTH, stringEnd } from "@/features/chat/widgets/ktui/live/expr.js"
import { COMPONENTS, INLINE, PARTS, PROPS, kindOf, own, plain, shortName } from "./words.js"

/** The prop that the words inside a component stand for. */
export const TEXT_CHILD = {
  text: "value",
  heading: "value",
  badge: "value",
  stat: "value",
  button: "label",
  callout: "value",
  quote: "value",
  link: "label",
  quiz: "question",
}
/** The same for components that take their content exactly as it is written. */
export const RAW_CHILD = {
  code: "value",
  diagram: "source",
  html: "source",
  math: "value",
  copy: "value",
}
/** Components with no HTML meaning: written bare at a line start they open an implicit block. */
export const IMPLICIT_COMPONENTS = (
  "accordion badge button callout card chart checkbox compare copy diagram each gallery " +
  "grid heading kv let progress quiz radio rating slider stack stat state steps tabs " +
  "text_input timeline timer toggle tree"
).split(" ")
const HTML_TOO = ["button", "progress", "text"]
const NO_HTML = new Set(IMPLICIT_COMPONENTS.filter((name) => !HTML_TOO.includes(name)))
export const IMPLICIT_START = new RegExp(
  String.raw`<(?:(?:${IMPLICIT_COMPONENTS.join("|")})(?=[\s>/]|$)|table\s(?=[^>]*(?:columns|rows)=))`,
  "y",
)

const NAME = /[A-Za-z][A-Za-z0-9_.:-]*/y
const ATTR = /[:@]?[\p{L}_][\p{L}\p{N}_.:-]*/uy
const AFTER_NAME = /[\s/>]|$/y
// What may follow the value of an attribute: the end of the tag, or more attributes.
const AFTER_VALUE =
  /\s*(?:\/?>|$)|\s+(?:[\p{L}\p{N}_.:@\-]+\s+)*[\p{L}\p{N}_.:@\-]+\s*(?:=|\/?>|$)|[A-Za-z_][\p{L}\p{N}_\-]*=/uy
const BARE_VALUE = /(?:[^\s>/]|\/(?!>))+/y
const NESTED_CLOSE = { "{": "}", "[": "]", "(": ")" }
const MARK = /^ {0,3}(?:(<\/ui\s*>)|<ui(?=[\s>/]|$(?![\s\S])))/gm
const UI_CLOSE = /<\/ui\s*>/g
export const FENCE = /^ {0,3}(`{3,}|~{3,})/
const LINE_TAG = /^[ \t]*<([A-Za-z][\w.:-]*)(?=[\s/>])/gm
const CLOSE = /<\/([A-Za-z][\w.:-]*)\s*>/g
const CLOSE_HERE = /<\/([A-Za-z][\w.:-]*)\s*>/y
// a tag of which only the beginning has arrived
const PARTIAL_TAG =
  /(?:<(?:\/|\/?[A-Za-z][\w.:-]*(?:\s+[\w:-]+=(?:"[^"]*"?|'[^']*'?|\{[^{}]*\}?)?)*(?:\s+[\w:-]*)?\s*\/?)?)?$/
const PARTIAL_CLOSE = /(?:<\/[A-Za-z0-9_.:-]*)?$/
// what may still become the next component of an open block, or its end
const TAG_TO_COME = /^\s*(?:<\/?[A-Za-z0-9_.:-]*\s*)?$/
const BLANK = String.raw`\n[ \t]*\n`
const WORDS_LINE = String.raw`[\p{L}\p{N}_](?<!\d)[^<>\{\};=\n]*`
// Markdown that no component holds: a heading, a rule or a fence after an empty line.
const MARKDOWN = new RegExp(
  String.raw`${BLANK}(?=#{1,6} \S|(?:---+|\*\*\*+)[ \t]*(?:\n|$)|${"```"}|~~~)`,
  "g",
)
const PROSE_AFTER_TAG = new RegExp(
  String.raw`^</[A-Za-z][^>\n]*>[ \t]*${BLANK}(?=${WORDS_LINE}(?:\n|$(?![\s\S])))`,
  "gmu",
)
const PROSE = new RegExp(
  String.raw`${BLANK}(?=${WORDS_LINE} [^<>\{\};=\n]*[.。!！?？:：](?:\n|$))`,
  "gu",
)
const FIRST_BLANK = new RegExp(BLANK, "g")
const COMMENT = /<!--[\s\S]*?-->|\{\/\*[\s\S]*?\*\/\}/y
const FOLLOWING_TAG = /\s*<([A-Za-z]\w*)/y

// An open part that the next one of these ends, as in HTML.
const CELLS = ["td", "th"]
const ENDS = {
  li: ["li"],
  td: CELLS,
  th: CELLS,
  tr: [...CELLS, "tr"],
  tbody: [...CELLS, "tr", "thead", "tbody"],
  tfoot: [...CELLS, "tr", "thead", "tbody"],
  option: ["option"],
  dt: ["dt", "dd"],
  dd: ["dt", "dd"],
}
const NESTED_RAW = new Set(["html", "svg"])
// Elements that are HTML by themselves: their own tag belongs to the source.
const OUTER = new Set(["svg", "canvas", "style", "script", "iframe"])

/** The text ends inside a tag. */
class Unfinished extends Error {}

export const isElement = (node) => "children" in node
const escapeRe = (text) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")
const closeOf = (name, flags = "gi") => new RegExp(String.raw`</${escapeRe(name)}\s*>`, flags)

/**
 * The match of ``pattern`` in ``text`` from ``i`` on, as if the text ended at ``end``: the
 * next one for a ``g`` pattern, the one right there for a ``y`` pattern.
 */
function find(pattern, text, i, end = text.length) {
  const body = end < text.length ? text.slice(0, end) : text
  pattern.lastIndex = i
  return i > body.length ? null : pattern.exec(body)
}

function* findAll(pattern, text, i, end) {
  const own = new RegExp(pattern.source, pattern.flags)
  for (let found = find(own, text, i, end); found; ) {
    yield found
    found = find(own, text, own.lastIndex, end)
  }
}

const matchEnd = (found) => found.index + found[0].length

function element(name, kind, start, attrs = [], end = 0) {
  return { name, kind, start, attrs, children: [], raw: "", end, cut: false }
}

function tree(root, end, { closed = false, cut = false, over = false } = {}) {
  return { root, end, closed, cut, over }
}

/** Index just past the bracket that closes ``text[i]``, or -1. Strings are skipped. */
export function nestedEnd(text, i, end, loose = false) {
  const waiting = []
  while (i < end) {
    const ch = text[i]
    if (ch === '"' || ch === "'" || ch === "`") {
      const after = stringEnd(text, i, end, loose)
      if (after < 0) return -1
      i = after
      continue
    }
    if (ch === "{" || ch === "[" || ch === "(") {
      waiting.push(NESTED_CLOSE[ch])
      if (waiting.length > MAX_DEPTH) return -1
    } else if (waiting.length && ch === waiting.at(-1)) {
      waiting.pop()
      if (!waiting.length) return i + 1
    } else if (ch === "}" && waiting[0] === "}") return i + 1
    i += 1
  }
  return -1
}

/** Index just past the string at ``text[i]``: a quote inside the words does not end it. */
function quotedEnd(text, i, end) {
  let first = -1
  for (let j = text.indexOf(text[i], i + 1); j >= 0 && j < end; j = text.indexOf(text[i], j + 1)) {
    if (first < 0) first = j
    if (text[j - 1] !== "\\" && find(AFTER_VALUE, text, j + 1, end)) return j + 1
  }
  return first >= 0 ? first + 1 : -1
}

function bracedEnd(text, i, end) {
  const strict = nestedEnd(text, i, end)
  if (strict >= 0 && find(AFTER_VALUE, text, strict, end)) return strict
  const loose = nestedEnd(text, i, end, true)
  return loose >= 0 && find(AFTER_VALUE, text, loose, end) ? loose : strict
}

/** Where a value that is never closed ends: before the end of its tag. */
function valueStop(text, i, end) {
  for (const stop of [/\s*\/>/g, /\s*>[ \t]*(?:\n|<|$)/g]) {
    const found = find(stop, text, i, end)
    if (found) return found.index
  }
  const line = text.indexOf("\n", i)
  return line >= 0 && line < end ? line : end
}

const isPart = (name) => kindOf(name) || PARTS.has(shortName(name))

class Reader {
  constructor(text, final) {
    this.text = text
    this.size = text.length
    this.final = final
  }

  // ── where things end ──────────────────────────────────────────────────

  /** The next line that opens or closes a block, and whether it closes one. */
  mark(i) {
    const found = find(MARK, this.text, i)
    return found ? [found.index, found[1] !== undefined] : [this.size, false]
  }

  lineStart(i) {
    return !this.text.slice(this.text.lastIndexOf("\n", i - 1) + 1, i).trim()
  }

  ownClose(name, i, end) {
    return find(closeOf(name), this.text, i, end)?.index ?? -1
  }

  balancedClose(name, i) {
    const tag = new RegExp(String.raw`<(/?)${escapeRe(name)}(?=[\s>/])[^>]*>`, "gi")
    let depth = 1
    for (const found of findAll(tag, this.text, i)) {
      if (found[1]) {
        depth -= 1
        if (!depth) return found.index
      } else if (!found[0].endsWith("/>")) depth += 1
    }
    return -1
  }

  /** Where the words of a text component end, and whether its own tag ends them. */
  wordsEnd(tag) {
    const { text } = this
    const i = tag.end
    let [end] = this.mark(i)
    const own = this.ownClose(tag.name, i, end)
    const again = new RegExp(String.raw`^[ \t]*<${escapeRe(tag.name)}(?=[\s>/])`, "gm")
    if (own >= 0 && !find(again, text, i, own)) return [own, true]
    end = find(UI_CLOSE, text, i, end)?.index ?? end
    for (const found of findAll(LINE_TAG, text, i, end)) {
      if (isPart(found[1])) {
        end = matchEnd(found) - found[1].length - 1
        break
      }
    }
    for (const found of findAll(CLOSE, text, i, end)) {
      if (isPart(found[1])) {
        end = found.index
        break
      }
    }
    return [find(MARKDOWN, text, i, end)?.index ?? end, false]
  }

  /**
   * The same for a component that takes its content as written. It may hold ``</ui>``
   * itself, when both its own tag and one more ``</ui>`` follow.
   */
  rawEnd(tag, kind) {
    const { text } = this
    const i = tag.end
    let [end, closes] = this.mark(i)
    const own = NESTED_RAW.has(shortName(tag.name))
      ? this.balancedClose(tag.name, i)
      : this.ownClose(tag.name, i, this.size)
    if (own >= 0 && (own <= end || this.holdsMarks(i, own))) return [own, true]
    const inline = find(UI_CLOSE, text, i, end)
    if (inline) [end, closes] = [inline.index, true]
    for (const found of findAll(LINE_TAG, text, i, end))
      if (NO_HTML.has(found[1])) return [matchEnd(found) - found[1].length - 1, false]
    if (closes) return [end, false]
    const signals = [MARKDOWN]
    if (this.final) signals.push(kind === "html" ? PROSE_AFTER_TAG : PROSE)
    for (const signal of signals) {
      const found = find(signal, text, i, end)
      if (found) end = Math.min(end, matchEnd(found))
    }
    return [end, false]
  }

  holdsMarks(i, own) {
    let depth = 0
    let opens = false
    for (const found of findAll(MARK, this.text, i, own)) {
      depth += found[1] ? -1 : 1
      opens = opens || !found[1]
    }
    if (opens && depth) return false
    const after = find(UI_CLOSE, this.text, own)
    const [following, closes] = this.mark(own)
    return after !== null && (closes || after.index < following)
  }

  // ── one tag ───────────────────────────────────────────────────────────

  /** The open tag at ``i``. Throws ``Unfinished`` when the text ends in it. */
  tag(i, limit) {
    const { text } = this
    const name = find(NAME, text, i + 1)[0]
    const closedAt = find(UI_CLOSE, text, i, limit)
    const hard = closedAt ? closedAt.index : limit
    const ended = closedAt !== null || limit < this.size
    const attrs = []
    const done = (end, alone = false) => ({ name, attrs, end, alone })
    let j = i + 1 + name.length
    for (;;) {
      while (j < hard && " \t\r\n,;\"'".includes(text[j])) j += 1
      if (j >= hard) {
        if (!ended) throw new Unfinished()
        return done(hard)
      }
      if (text.startsWith("/>", j)) return done(j + 2, true)
      if (text[j] === ">") return done(j + 1)
      if (text[j] === "<" && this.isTag(j)) return done(j)
      if (text[j] === "{") {
        const after = nestedEnd(text, j, hard)
        j = after >= 0 ? after : j + 1
        continue
      }
      const found = find(ATTR, text, j)
      if (!found) {
        if (j + 1 >= hard && !ended) throw new Unfinished()
        j += 1
        continue
      }
      j = this.attr(found, hard, ended, attrs)
    }
  }

  /** Reads the value of the attribute ``found``; gives the index after it. */
  attr(found, hard, ended, attrs) {
    const { text } = this
    const bound = /^(?::|v-bind:)/.test(found[0])
    const name = found[0].replace(/^v-bind:/, "").replace(/^:/, "")
    const skip = (at) => {
      while (at < hard && " \t\r\n".includes(text[at])) at += 1
      return at
    }
    let k = skip(matchEnd(found))
    if (k >= hard && !ended) throw new Unfinished()
    if (k >= hard || text[k] !== "=") {
      attrs.push({ name, kind: "bare", value: "" })
      return matchEnd(found)
    }
    k = skip(k + 1)
    if (k >= hard) {
      if (!ended) throw new Unfinished()
      return k
    }
    if (text[k] === '"' || text[k] === "'") {
      let end = quotedEnd(text, k, hard)
      let value
      if (end < 0) {
        if (!ended) throw new Unfinished()
        end = valueStop(text, k + 1, hard)
        value = text.slice(k + 1, end)
      } else value = text.slice(k + 1, end - 1)
      value = value.replaceAll("\\" + text[k], text[k])
      attrs.push({ name, kind: bound ? "expr" : "str", value })
      return end
    }
    if (text[k] === "{" || text[k] === "[") {
      const from = text[k] === "{" ? k + 1 : k
      let end = bracedEnd(text, k, hard)
      let value
      if (end < 0) {
        if (!ended) throw new Unfinished()
        end = valueStop(text, k + 1, hard)
        value = text.slice(from, end)
      } else value = text.slice(from, text[k] === "{" ? end - 1 : end)
      attrs.push({ name, kind: "expr", value })
      return end
    }
    if (text[k] === "<" && this.isTag(k)) return k
    const bare = find(BARE_VALUE, text, k, hard)
    if (!bare) return k
    attrs.push({ name, kind: "str", value: bare[0] })
    return matchEnd(bare)
  }

  /** Whether ``text[i]`` starts a tag of any name. */
  isTag(i) {
    const name = find(NAME, this.text, i + 1 + (this.text[i + 1] === "/" ? 1 : 0))
    return name !== null && find(AFTER_NAME, this.text, matchEnd(name)) !== null
  }

  // ── the tree ──────────────────────────────────────────────────────────

  /**
   * Reads into the last of ``stack`` up to ``limit``; gives the end and what ended it.
   *
   * ``words`` reads the content of a text component, where a tag only counts when it is
   * whole. ``run`` stops after the last of the bare components that follow each other.
   */
  children(i, limit, stack, { words = false, run = false } = {}) {
    const { text } = this
    const base = stack.length
    let said = i
    const say = (end) => {
      if (end >= this.size && !this.final) end = said + text.slice(said).search(PARTIAL_TAG)
      if (end > said) stack.at(-1).children.push({ text: text.slice(said, end), start: said, end })
    }
    while (i < limit) {
      const ch = text[i]
      if (ch === "`" || ch === "~") {
        const after = this.codeEnd(i, limit)
        if (after > i) {
          i = after
          continue
        }
      }
      const comment = (ch === "<" || ch === "{") && find(COMMENT, text, i, limit)
      if (comment) {
        say(i)
        i = said = matchEnd(comment)
        continue
      }
      if (ch !== "<" || !this.isTag(i)) {
        i += 1
        continue
      }
      if (text[i + 1] === "/") {
        const close = find(CLOSE_HERE, text, i, limit)
        if (!close) {
          const shut = text.indexOf(">", i)
          if ((shut < 0 || shut >= limit) && !words) {
            say(i)
            return [limit, "unfinished"]
          }
          i += 1
          continue
        }
        const name = shortName(close[1])
        if (name === "ui" && !words) {
          say(i)
          return [matchEnd(close), "closed"]
        }
        const inline = Object.hasOwn(INLINE, name)
        const drops = kindOf(name) || PARTS.has(name)
        if (inline || (!words && !this.closes(stack, base, name) && !drops)) {
          i = matchEnd(close)
          continue
        }
        say(i)
        i = said = matchEnd(close)
        const at = this.closes(stack, base, name)
        if (at) {
          while (stack.length > at) stack.pop().end = i
          if (run && stack.length === base && !this.more(i)) return [i, "run"]
        }
        continue
      }
      const name = find(NAME, text, i + 1)[0]
      const after = this.inlineEnd(name, i, limit, words)
      if (after > i) {
        i = after
        continue
      }
      if (name === "ui" && !words) {
        if (run || this.lineStart(i)) {
          say(i)
          return [i, run ? "run" : "opened"]
        }
      }
      if (!this.counts(name, i, limit, words)) {
        i += 1
        continue
      }
      let tag
      try {
        tag = this.tag(i, limit)
      } catch (err) {
        if (!(err instanceof Unfinished)) throw err
        say(i)
        return [limit, "unfinished"]
      }
      say(i)
      i = said = this.element(i, tag, limit, stack, base)
      if (run && stack.length === base && !this.more(i)) return [i, "run"]
    }
    say(limit)
    return [limit, "ended"]
  }

  /** The height of the stack once ``</name>`` has closed its element, or 0. */
  closes(stack, base, name) {
    const kind = kindOf(name)
    for (let at = stack.length - 1; at >= base; at--)
      if (stack[at].name === name || (kind && stack[at].kind === kind)) return at
    return 0
  }

  more(i) {
    while (i < this.size && " \t\r\n".includes(this.text[i])) i += 1
    return find(IMPLICIT_START, this.text, i) !== null
  }

  /** The end of the Markdown code that starts at ``i``, or ``i``. */
  codeEnd(i, limit) {
    const { text } = this
    const from = text.lastIndexOf("\n", i - 1) + 1
    const fence = FENCE.exec(text.slice(from, i + 200))
    if (fence && from + fence[0].length - fence[1].length === i) {
      const shut = new RegExp(String.raw`^ {0,3}${fence[1]}+[ \t]*$`, "gm")
      const found = find(shut, text, from + fence[0].length, limit)
      const [end, closes] = this.mark(i)
      if (found && (found.index < end || this.holdsMarks(i, found.index))) return matchEnd(found)
      return closes ? i + 3 : Math.min(end, limit)
    }
    if (text[i] === "~") return i
    const ticks = find(/`+/y, text, i)[0]
    const line = text.indexOf("\n", i)
    const shut = new RegExp("(?<!`)" + ticks + "(?!`)", "g")
    const found = find(shut, text, i + ticks.length, line < 0 ? limit : Math.min(line, limit))
    return found ? matchEnd(found) : i + ticks.length
  }

  /**
   * The end of a ``code``, ``a`` or ``img`` that stands in a sentence, or ``i``. It is written
   * as Markdown there, see ``inline.js``.
   */
  inlineEnd(name, i, limit, words) {
    const lower = name.toLowerCase()
    if (!["code", "a", "img"].includes(lower)) return i
    const { text } = this
    const line = text.indexOf("\n", i)
    const stop = line < 0 ? limit : Math.min(line, limit)
    const at = name === "img" ? text.slice(0, stop).indexOf(">", i) : this.ownClose(name, i, stop)
    if (at < 0) return i
    const end = text.indexOf(">", at) + 1
    const before = text.slice(text.lastIndexOf("\n", i - 1) + 1, i).trimEnd()
    const after = text.slice(end, stop).trimStart()
    const among = (before && !before.endsWith(">")) || (after && !after.startsWith("<"))
    return words || among ? end : i
  }

  /** Whether the open tag at ``i`` is an element; else it is text that looks like one. */
  counts(name, i, limit, words) {
    const short = plain(name)
    if (Object.hasOwn(INLINE, short)) return false
    const known = Boolean(kindOf(name)) || PARTS.has(short)
    if (known && !words) return true
    let whole = this.ownClose(name, i, limit) >= 0
    if (!whole) {
      try {
        const tag = this.tag(i, limit)
        const told = tag.attrs.length > 0 || !this.final
        whole = tag.alone || (!known && told && !words)
      } catch (err) {
        if (!(err instanceof Unfinished)) throw err
        return false
      }
    }
    return whole && (known || !words)
  }

  /** Adds the element whose open tag is ``tag``; gives the index to go on from. */
  element(i, tag, limit, stack, base) {
    const kind = kindOf(tag.name)
    const node = element(shortName(tag.name), kind, i, tag.attrs, tag.end)
    if (node.name === "ui") return tag.end
    this.makeRoom(node, stack, base)
    stack.at(-1).children.push(node)
    if (tag.alone) return tag.end
    const raw = own(RAW_CHILD, kind)
    const target = raw || own(TEXT_CHILD, kind)
    if (target) {
      const [measured, closes] = raw ? this.rawEnd(tag, kind) : this.wordsEnd(tag)
      let end = Math.min(measured, limit)
      if (!closes && tag.attrs.some((attr) => plain(attr.name) === target)) return tag.end
      node.cut = !closes && end >= this.size
      if (node.cut) end -= PARTIAL_CLOSE.exec(this.text.slice(tag.end))[0].length
      if (raw) {
        const outer = OUTER.has(node.name)
        node.raw = this.text.slice(outer ? i : tag.end, end)
        if (outer && closes) node.raw += `</${tag.name}>`
      } else this.children(tag.end, end, [node], { words: true })
      const close = closes && find(CLOSE_HERE, this.text, end)
      node.end = close ? matchEnd(close) : end
      return node.end
    }
    if (this.holds(tag, kind, limit)) stack.push(node)
    return tag.end
  }

  /** Closes what a new ``node`` cannot be inside of. */
  makeRoom(node, stack, base) {
    const ends = own(ENDS, node.name) || []
    while (stack.length > base && ends.includes(stack.at(-1).name)) stack.pop().end = node.start
    if (node.kind !== "tab") return
    for (let at = stack.length - 1; at >= base; at--) {
      if (stack[at].kind === "tabs") return
      if (stack[at].kind !== "tab") continue
      while (stack.length > at) stack.pop().end = node.start
      return
    }
  }

  /** Whether something may be inside this element. */
  holds(tag, kind, limit) {
    const props = Object.values(own(COMPONENTS, kind) || {})
    if (!kind || props.some((p) => ["children", "tabs", "child"].includes(p.kind))) return true
    const [end] = this.mark(tag.end)
    if (this.ownClose(tag.name, tag.end, Math.min(end, limit)) >= 0) return true
    if (!this.final && end >= this.size) {
      const all = own(COMPONENTS, kind) || {}
      const lists = Object.keys(all).filter((key) => all[key].kind === "list")
      const words = own(PROPS, kind) || {}
      const given = tag.attrs.map((attr) => own(words, plain(attr.name)) ?? plain(attr.name))
      // its entries may still come
      return lists.length > 0 && !lists.some((key) => given.includes(key))
    }
    const following = find(FOLLOWING_TAG, this.text, tag.end, limit)
    return Boolean(following) && PARTS.has(shortName(following[1])) && !kindOf(following[1])
  }
}

const lastElement = (node) => node.children.findLast(isElement)

/** Where a block without ``</ui>`` ends. ``stack`` is what is still open in it. */
function openEnd(text, stack, end, settled) {
  const inner = stack.at(-1)
  const last = inner.children.at(-1)
  const before = lastElement(inner)
  if (!last || isElement(last)) return last ? last.end : inner.end || end
  // directly in the block, the words after the last component are the reply again
  if (stack.length === 1) return before ? before.end : inner.end
  if (!settled) return end
  return find(before ? FIRST_BLANK : MARKDOWN, text, last.start, last.end)?.index ?? end
}

/** The block that ``<ui`` opens at ``start``. ``final`` says that no more text comes. */
export function readTree(text, start = 0, final = true) {
  const reader = new Reader(text, final)
  let tag
  try {
    tag = reader.tag(start, text.length)
  } catch (err) {
    if (!(err instanceof Unfinished)) throw err
    return tree(element("ui", "ui", start, [], text.length), text.length, { cut: true })
  }
  const root = element("ui", "ui", start, tag.attrs, tag.end)
  if (tag.alone) return tree(root, tag.end, { closed: true })
  return finish(reader, root, tag.end, false)
}

/** The run of bare components that begins at ``start``. */
export function readRun(text, start, final = true) {
  return finish(new Reader(text, final), element("ui", "ui", start, [], start), start, true)
}

function finish(reader, root, i, run) {
  const { text } = reader
  const stack = [root]
  const [end, how] = reader.children(i, text.length, stack, { run })
  if (how === "run" && isCut(root)) return tree(root, end, { cut: true })
  if (how === "closed" || how === "run") {
    for (const node of stack.slice(1)) node.end = end
    return tree(root, end, { closed: true })
  }
  const settled = reader.final || how === "opened"
  if (!settled) for (const node of stack.slice(1)) node.cut = true
  if (how === "unfinished") return tree(root, end, { cut: true })
  let stop = openEnd(text, stack, end, settled)
  if (!settled && TAG_TO_COME.test(text.slice(stop))) stop = text.length
  if (!settled && !lastElement(root)) return tree(root, text.length, { cut: true })
  const over = Boolean(text.slice(stop).trim())
  return tree(root, stop, { cut: !over && isCut(stack.at(-1)), over })
}

const isCut = (inner) => Boolean(lastElement(inner)?.cut)
