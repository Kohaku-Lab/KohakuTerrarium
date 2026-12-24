/**
 * Turns one ``<ui>`` block into a kt.ui v1 spec that can be drawn.
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/convert.py``; both run
 * ``tests/fixtures/kt_ui_markup.json``. No block is refused: what is written in another way
 * than the component table says is read the way it is meant, and a component that cannot be
 * drawn leaves its words. The creature hears from the backend what was lost.
 */

import { EXTRA, finish, listChildren, quizChildren, tabsIn } from "./finish.js"
import { clean, decode, guard, markdown, textNode } from "./inline.js"
import { RAW_CHILD, TEXT_CHILD, isElement, readTree } from "./lex.js"
import { Unread, Values, constant, isName, numberOf, readExpr } from "./values.js"
import {
  ABOVE,
  BELOW,
  COMMON,
  COMMON_WORDS,
  COMPONENTS,
  INPUT_TYPES,
  PARTS,
  PROPS,
  TAG_PROPS,
  choice,
  isIgnored,
  own,
  plain,
} from "./words.js"

const LAYOUTS = ["inline", "page", "line"]
const DECLARATIONS = ["state", "let"]
const BOOLEAN_INPUTS = ["toggle", "checkbox"]
const NUMBER_INPUTS = ["slider", "number", "rating"]
// The props of a component that say something by themselves.
const SPOKEN = [
  "title",
  "label",
  "question",
  "value",
  "source",
  "message",
  "subtitle",
  "hint",
  "name",
  "alt",
]
const MARKS = ["**", "`", "](", "\n", "$"]
const WHY = "it says nothing that can be drawn"

const TEXT = { kind: "text" }

/** What ``read`` gives, or ``fallback`` when the value cannot be read. */
export function attempt(read, fallback) {
  try {
    return read()
  } catch (err) {
    if (!(err instanceof Unread)) throw err
    return fallback
  }
}

export const isStateName = (name) => isName(name) && !name.startsWith("__")

/** Reads the elements of one block; ``finish.js`` holds what single components need. */
export class Block {
  constructor(streaming = false) {
    // the reply still comes: what has only begun is not drawn yet
    this.streaming = streaming
    this.state = {}
    this.computed = {}
    this.inputs = 0
    // the names the creature declared itself
    this.declared = new Set()
  }

  // ── declarations ──────────────────────────────────────────────────────

  /** Takes every ``<state>`` and ``<let>`` of the block; gives the names declared. */
  declare(root) {
    const lets = new Map()
    for (const node of taken(root)) {
      for (const attr of namedPair(node.attrs)) {
        const name = attr.name.replaceAll("-", "_")
        if (!isStateName(name)) continue
        if (node.kind === "let") lets.set(name, attr)
        else this.setState(name, attr)
      }
    }
    for (const attr of root.attrs) {
      if (plain(attr.name) !== "state" || attr.kind !== "expr") continue
      const value = attempt(() => constant(readExpr(attr.value)), null)
      if (value && typeof value === "object" && !Array.isArray(value))
        Object.assign(this.state, value)
    }
    this.resolve(lets)
    this.declared = new Set([...Object.keys(this.state), ...Object.keys(this.computed)])
    return new Set(this.declared)
  }

  setState(name, attr) {
    const text = attr.value.trim()
    if (attr.kind === "bare") this.state[name] = true
    else if (attr.kind === "str" && !/^[[{]/.test(text)) {
      const value = decode(attr.value)
      this.state[name] = own({ true: true, false: false }, value.toLowerCase()) ?? value
    } else {
      this.state[name] = attempt(
        () => constant(readExpr(text), { ...this.state }),
        attr.kind === "str" ? attr.value : null,
      )
    }
  }

  /** Keeps every computed value whose names are all declared, whatever their order. */
  resolve(lets) {
    const waiting = new Map()
    for (const [name, attr] of lets) {
      const found = attempt(() => readExpr(attr.kind === "bare" ? "true" : attr.value), null)
      if (found) waiting.set(name, found)
      else if (attr.kind === "str") this.state[name] = decode(attr.value)
    }
    const known = new Set([...Object.keys(this.state), ...waiting.keys()])
    for (const [name, found] of [...waiting]) {
      // a quoted text that reads names which nothing declares
      const attr = lets.get(name)
      if (attr.kind === "str" && [...found.names].some((one) => !known.has(one))) {
        this.state[name] = decode(attr.value)
        waiting.delete(name)
      }
    }
    for (const name of waiting.keys()) delete this.state[name]
    const kept = new Set(Object.keys(this.state))
    const sources = new Map()
    for (;;) {
      const ready = [...waiting].filter(([, found]) => [...found.names].every((n) => kept.has(n)))
      if (!ready.length) break
      for (const [name, found] of ready) {
        kept.add(name)
        waiting.delete(name)
        sources.set(name, found.source)
      }
    }
    // in the order they were written
    for (const name of lets.keys()) if (sources.has(name)) this.computed[name] = sources.get(name)
  }

  // ── the tree ──────────────────────────────────────────────────────────

  /** The spec nodes of what stands inside a container. */
  nodes(children, values) {
    const out = []
    let bullets = []
    const flush = () => {
      if (bullets.length) out.push(...this.bullets(bullets, values, false))
      bullets = []
    }
    for (const child of children) {
      if (isElement(child)) {
        if ((child.name === "li" || child.name === "item") && !child.kind) {
          bullets.push(child)
          continue
        }
        flush()
        out.push(...this.element(child, values))
        continue
      }
      if (child.text.trim()) flush()
      const text = clean(markdown(child.text))
      const shown = text && values.template(text)
      if (shown) out.push(textNode(shown))
    }
    flush()
    return out
  }

  element(node, values) {
    if (!node.kind || node.kind === "ui") return this.unknown(node, values)
    return this.component(node, values)
  }

  /** Something that is no component: what is in it, or what its attributes say. */
  unknown(node, values) {
    const inside = this.nodes(node.children, values)
    const said = []
    for (const attr of node.attrs) {
      if (attr.kind === "bare" || isIgnored(attr.name)) continue
      const text = attempt(() => values.read("", TEXT, attr), null)
      if (text === null) continue
      if (ABOVE.has(plain(attr.name))) inside.unshift(textNode(`**${text}**`))
      else if (isProse(text) || !node.children.length) said.push(`${attr.name}: ${text}`)
    }
    if (said.length) inside.push(textNode(said.join("\n")))
    return inside
  }

  component(node, values) {
    const { kind } = node
    if (this.streaming && node.cut && kind === "diagram") return []
    const out = { type: kind }
    const above = []
    const below = []
    const rest = this.props(node, out, values, above, below)
    if (kind === "each") values = values.within(out.as || "item", "index")
    const after = this.content(node, out, values)
    for (const [key, value] of Object.entries(own(TAG_PROPS, node.name) || {}))
      if (!(key in out)) out[key] = value
    let drawn = finish(this, node, out, rest, values) ?? this.left(node, out)
    drawn = [...above, ...drawn, ...below]
    if ((above.length || below.length) && drawn.length) {
      const around = { type: "stack", gap: "sm", children: drawn }
      if ("visible" in out) {
        around.visible = out.visible
        delete out.visible
      }
      drawn = [around]
    }
    return [...drawn, ...after]
  }

  /** Reads the attributes into ``out``; gives those that only one component knows. */
  props(node, out, values, above, below) {
    const { kind } = node
    if (kind === "html" && node.name !== "html") return {}
    const props = { ...COMMON, ...COMPONENTS[kind] }
    const names = node.attrs.map((attr) => propName(kind, attr.name, props))
    const given = new Set(names.filter(([, sure]) => sure).map(([name]) => name))
    const rest = {}
    node.attrs.forEach((attr, i) => {
      const [name, sure] = names[i]
      if (!name || (!sure && (given.has(name) || name in out))) {
        this.extra(node, attr, values, rest, above, below)
      } else if (takesIcon(props[name]) && !isAscii(attr.value)) {
        rest.emoji = attr
      } else {
        const value = attempt(() => values.read(name, props[name], attr), undefined)
        if (value !== undefined) out[name] = value
      }
    })
    return rest
  }

  /** An attribute that is no prop of its component: shown when it has words for the reader. */
  extra(node, attr, values, rest, above, below) {
    const short = plain(attr.name)
    const known = own(own(PROPS, node.kind) || {}, short) || short
    if (known === "hidden" || own(EXTRA, node.kind)?.includes(known)) {
      rest[known] = attr
      return
    }
    if (attr.kind === "bare" || isIgnored(attr.name)) return
    const text = attempt(() => values.read("", TEXT, attr), null)
    if (text === null) return
    if (ABOVE.has(short) && text) above.push({ type: "text", value: `**${text}**`, size: "sm" })
    else if (BELOW.has(short) || isProse(text))
      below.push({ type: "text", value: text, size: "sm", muted: true })
  }

  /** Reads what is inside an element into ``out``; gives what has to follow it. */
  content(node, out, values) {
    const { kind } = node
    const props = COMPONENTS[kind]
    const target = own(RAW_CHILD, kind)
    if (target) {
      let raw = this.streaming && node.cut && kind === "html" ? "" : clean(node.raw)
      if (raw) {
        if ((raw.includes("&lt;") && !raw.includes("<")) || kind === "math") raw = decode(raw)
        out[target] = props[target].kind === "text" ? guard(raw) : raw
      } else if (node.raw && !(target in out)) out[target] = ""
      return []
    }
    const children = this.namedParts(node, out, values)
    if (own(TEXT_CHILD, kind)) return this.words(node, children, out, values)
    const kinds = Object.values(props).map((prop) => prop.kind)
    if (kinds.includes("children") || kinds.includes("tabs")) {
      out.children = this.nodes(children, values)
      return []
    }
    if (kinds.includes("child")) {
      const inside = this.nodes(children, values)
      if (inside.length === 1) out.child = inside[0]
      else if (inside.length) out.child = { type: "stack", gap: "sm", children: inside }
      return []
    }
    const filled = children.some((child) => isElement(child) || child.text.trim())
    if (kinds.includes("list") && filled) return listChildren(this, node, children, out, values)
    const inside = this.nodes(children, values)
    const words = inside.filter((n) => n.type === "text").map((n) => n.value)
    const label = ["label", "title", "alt"].find((key) => key in props && !(key in out))
    if (!words.length || !label) return inside
    out[label] = words.join(" ")
    return inside.filter((n) => n.type !== "text")
  }

  /** Takes the elements that give a prop its value, as ``<title>`` in a card. */
  namedParts(node, out, values) {
    const props = COMPONENTS[node.kind]
    return node.children.filter((child) => {
      if (!isElement(child) || !PARTS.has(child.name) || child.attrs.length) return true
      const [name] = propName(node.kind, child.name, props)
      const wanted = name && !(name in out) && ["text", "literal"].includes(props[name].kind)
      if (!wanted || child.children.some(isElement)) return true
      out[name] = this.wordsOf(child, values)
      return false
    })
  }

  /** The words of a text component, and the components that stand among them. */
  words(node, children, out, values) {
    const { kind } = node
    const target = TEXT_CHILD[kind]
    if (kind === "quiz") children = quizChildren(this, children, out, values)
    let said = ""
    const after = []
    for (const child of children) {
      if (!isElement(child)) said += child.text
      else if (!child.kind || child.kind === "text" || child.kind === "heading")
        said += `\n\n${this.wordsOf(child, values, true)}\n\n`
      else after.push(...this.element(child, values))
    }
    // a tag of its own name that was never closed
    const again = new RegExp(`</?${node.name.replace(/\W/g, "\\$&")}(?:\\s[^<>]*)?>`, "gi")
    const text = clean(markdown(said.replace(again, "\n\n")))
    const shown = text && values.template(text, node.cut)
    if (!shown) return after
    if (!(target in out) || shown.includes(out[target])) out[target] = shown
    else if (out[target] !== shown) {
      const second = { stat: "hint", quiz: "explain" }[kind] || target
      out[second] = second in out ? `${out[second]}\n\n${shown}` : shown
    }
    return after
  }

  /** All words inside an element, whatever stands around them. */
  wordsOf(node, values, raw = false) {
    let parts = [
      node.raw,
      ...node.children.map((child) =>
        isElement(child) ? this.wordsOf(child, values, true) : child.text,
      ),
    ]
    if (!parts.some((part) => part.trim())) {
      const named = node.attrs.find((a) => SPOKEN.includes(plain(a.name)) && a.kind === "str")
      parts = named ? [named.value] : []
    }
    const text = parts.join("")
    return raw ? text : values.template(clean(markdown(text)))
  }

  /** ``<li>`` elements as a list, or as Markdown when more than words is in them. */
  bullets(items, values, ordered) {
    const read = items.map((item) => this.bullet(item, values, 0))
    const rich = read.some(([, marked]) => marked)
    const lines = read.map(([text]) => text).filter(Boolean)
    if (!lines.length) return []
    if (!rich) return [{ type: "list", items: lines, ...(ordered ? { ordered: true } : {}) }]
    const body = lines.map((line, i) => {
      const mark = ordered ? `${i + 1}. ` : "- "
      return mark + line.replaceAll("\n", "\n" + " ".repeat(mark.length))
    })
    return [textNode(body.join("\n"))]
  }

  /** The Markdown of one entry, and whether it is more than plain words. */
  bullet(item, values, depth) {
    let out = ""
    let rich = false
    for (const child of item.children) {
      if (!isElement(child)) out += child.text
      else if (child.kind === "list" && depth < 6) {
        rich = true
        child.children.filter(isElement).forEach((inner, i) => {
          const mark = child.name === "ol" ? `${i + 1}. ` : "- "
          const text = this.bullet(inner, values, depth + 1)[0]
          out = out.trimEnd() + "\n" + mark + text.replaceAll("\n", "\n  ")
        })
      } else out += this.wordsOf(child, values, true)
    }
    if (!out.trim()) return [this.wordsOf(item, values), false]
    const text = clean(markdown(out))
    return [values.template(text), rich || MARKS.some((mark) => text.includes(mark))]
  }

  /** What stands for a component that cannot be drawn: its words, or a note. */
  left(node, out) {
    const said = SPOKEN.map((key) => out[key]).filter((v) => typeof v === "string" && v)
    if (said.length) return [textNode(said.join("\n\n"))]
    // what it says may still come
    if (this.streaming && node.cut) return []
    return [{ type: "left_out", what: out.type, why: WHY }]
  }

  // ── inputs ────────────────────────────────────────────────────────────

  /** Gives an input the state it sets, declared by the block or not. */
  bound(out, rest) {
    const kind = out.type
    if (!isStateName(out.bind) || Object.hasOwn(this.computed, out.bind)) {
      // without a name, or named after a <let>, which nothing can set
      this.inputs += 1
      out.bind = `${kind}_${this.inputs}`
    }
    const name = out.bind
    if (!this.declared.has(name) && (this.state[name] ?? null) === null)
      this.state[name] = this.initial(kind, out, rest)
    const value = this.state[name]
    if (typeof value !== "string") return
    if (NUMBER_INPUTS.includes(kind)) this.state[name] = numberOf(value)
    else if (BOOLEAN_INPUTS.includes(kind))
      this.state[name] = !["", "0", "no", "off"].includes(value)
  }

  /** What an input holds before it is touched. */
  initial(kind, out, rest) {
    const attr = rest.value
    if (attr?.kind === "bare") return true
    if (attr?.kind === "str") return attr.value
    if (attr) {
      const value = attempt(() => constant(readExpr(attr.value), this.state), undefined)
      if (value !== undefined) return value
    }
    if (BOOLEAN_INPUTS.includes(kind)) return false
    if (kind === "slider") return typeof out.min === "number" ? out.min : 0
    return { rating: 0, text_input: "", date: "" }[kind] ?? null
  }

  // ── the whole ─────────────────────────────────────────────────────────

  read(root) {
    const spec = {}
    const values = new Values(this.declare(root))
    this.predeclare(root, values)
    for (const attr of root.attrs) {
      const name = plain(attr.name)
      if (["title", "heading", "label"].includes(name)) {
        const title = attempt(() => values.read("title", TEXT, attr), null)
        if (title !== null) spec.title = title
      } else if (name === "layout") {
        const said = attr.value.trim().replace(/^["']+|["']+$/g, "")
        const layout = choice("layout", said, LAYOUTS)
        if (layout !== null) spec.layout = layout
      }
    }
    const body = tabsIn(this.nodes(root.children, values))
    if (Object.keys(this.state).length) spec.state = this.state
    if (Object.keys(this.computed).length) spec.computed = this.computed
    if (body.length === 1) spec.root = body[0]
    else if (body.length) spec.root = { type: "stack", gap: "md", children: body }
    return spec
  }

  /** Declares what an input binds before any expression that reads it is met. */
  predeclare(root, values) {
    for (const child of root.children) {
      if (!isElement(child)) continue
      if (INPUT_TYPES.includes(child.kind)) {
        for (const attr of child.attrs) {
          if (plain(attr.name) !== "bind") continue
          const name = attempt(() => values.read("bind", { kind: "var" }, attr), "")
          if (!isName(name) || values.names.has(name)) continue
          values.names.add(name)
          if (!Object.hasOwn(this.state, name)) this.state[name] = null
        }
      }
      this.predeclare(child, values)
    }
  }
}

const isAscii = (text) => /^[\x00-\x7f]*$/.test(text)

/** Whether a prop takes the name of an icon. */
const takesIcon = (prop) => String(prop.choices) === String(COMPONENTS.icon.name.choices)

/** Every declaration under ``root``, taken out of where it stands. */
function taken(root) {
  const found = []
  root.children = root.children.flatMap((child) => {
    if (!isElement(child)) return [child]
    if (!DECLARATIONS.includes(child.kind)) {
      found.push(...taken(child))
      return [child]
    }
    found.push(child, ...taken(child))
    return child.children.filter(isElement)
  })
  return found
}

/** ``name="x" value={1}`` as ``x={1}``. */
function namedPair(attrs) {
  const byName = (...names) =>
    names.map((n) => attrs.findLast((a) => plain(a.name) === n)).find(Boolean)
  const named = byName("name", "key", "var")
  const value = byName("value", "initial", "default", "expr")
  if (attrs.length !== 2 || !value || named?.kind !== "str" || !named.value.trim()) return attrs
  return [{ ...value, name: named.value.trim() }]
}

/** The prop an attribute stands for, and whether that is its own name. */
function propName(kind, name, props) {
  const short = plain(name)
  if (short === "send" && "message" in props) return ["message", true]
  if (name !== "type") {
    if (Object.hasOwn(props, name)) return [name, true]
    const same = Object.keys(props).find((prop) => prop !== "type" && plain(prop) === short)
    if (same) return [same, true]
  }
  let known = own(own(PROPS, kind) || {}, short)
  if (known === "send") known = "message"
  if (known && Object.hasOwn(props, known)) return [known, false]
  known = own(COMMON_WORDS, short)
  return known && Object.hasOwn(props, known) ? [known, false] : ["", false]
}

/** Whether a value is words for a reader and no setting. */
function isProse(text) {
  const said = text.trim()
  if (said.includes(":") && said.includes(";")) return false
  return said.includes(" ") || /[\u2e80-\u{10ffff}]/u.test(said)
}

/**
 * ``{spec, cut}`` of one ``<ui>`` block: its spec (without ``root`` when nothing is in it)
 * and whether the text ended inside one of its parts. While it is ``streaming``, what has
 * arrived of it is read, without what has only begun: a diagram is left out until it is
 * whole, and an ``html`` component is empty until then.
 */
export function readMarkup(source, { streaming = false } = {}) {
  const text = String(source ?? "").trimStart()
  if (!text.startsWith("<ui")) return { spec: {}, cut: false }
  try {
    const tree = readTree(text, 0, !streaming)
    return { spec: new Block(streaming).read(tree.root), cut: tree.cut }
  } catch (err) {
    if (!(err instanceof RangeError)) throw err
    // nested too deeply: as it was written
    const root = { type: "code", value: guard(text.trimEnd()), lang: "html" }
    return { spec: { root }, cut: false }
  }
}

/** The spec of one ``<ui>`` block, see ``readMarkup``. */
export const convertMarkup = (source, options) => readMarkup(source, options).spec
