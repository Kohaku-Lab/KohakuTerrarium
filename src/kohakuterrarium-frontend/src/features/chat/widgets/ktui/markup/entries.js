/**
 * The entries of a list prop, in the shapes models write them, as the drawing reads them.
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/entries.py``. ``steps``, ``kv``,
 * ``timeline`` and the others hold objects with fixed keys. An entry may also be a text, a
 * pair, an object with other words for its keys, or an element inside the component.
 */

import { UNNAMED, templateExpression } from "@/features/chat/widgets/ktui/live/expr.js"
import { isElement } from "./lex.js"
import { display, numberOf, splitList } from "./values.js"
import { COMPONENTS, ENTRIES, choice, own, plain } from "./words.js"

const TONES = COMPONENTS.badge.tone.choices
const COLUMN_FORMATS = ["text", "number", "percent", "currency", "date"]
const STEP_STATUS = ["done", "current", "todo"]
// What the first and second value of an entry without keys are.
const PAIR = {
  field: ["label", "value"],
  option: ["value", "label"],
  column: ["key", "label"],
  step: ["title", "detail"],
  event: ["title", "detail"],
  node: ["label", "children"],
  picture: ["src", "caption"],
  side: ["title", "pros"],
  series: ["name", "data"],
  question: ["question", "options"],
}
// Where the words inside an element go: the first of these that has no value yet.
const WORDS = {
  ...PAIR,
  option: ["label"],
  column: ["label"],
  node: ["label", "badge"],
  picture: ["caption"],
  side: ["title", "verdict"],
  series: ["data"],
}
const TEXT_LISTS = { side: ["pros", "cons"], series: ["data"], question: ["options"] }
const ALIGN = { left: "left", start: "left", center: "center", right: "right", end: "right" }
const AROUND = ["items", "options", "fields", "events", "nodes", "columns", "list"]

export const isTemplate = (value) => typeof value === "string" && templateExpression(value) !== null
export const isObject = (value) =>
  value !== null && typeof value === "object" && !Array.isArray(value)
const given = (value) => value !== null && value !== undefined

/** Whether an object stands for the whole list and not for its one entry. */
function isWholeList(shape, value) {
  const keys = Object.keys(value).map((key) => keyOf(shape, key))
  return !keys.includes(PAIR[shape][0]) && !(shape === "field" && keys.includes("value"))
}

function keyOf(shape, key) {
  const known = Object.values(ENTRIES[shape])
  if (known.includes(key)) return key
  const short = plain(key)
  return known.includes(short) ? short : own(ENTRIES[shape], short) || key
}

/** The entries of the shape ``shape`` that ``value`` holds. */
export function entries(shape, value) {
  if (isObject(value)) {
    if (isWholeList(shape, value))
      return Object.entries(value).map(([k, v]) => fromPair(shape, k, v))
    value = [value]
  }
  if (!Array.isArray(value)) value = [value]
  if (shape === "series" && value.length) value = seriesList(value)
  return value.filter(given).flatMap((item) => {
    if (shape === "field" && isObject(item) && isWholeList(shape, item))
      return Object.entries(item).map(([k, v]) => fromPair(shape, k, v))
    // entries with one pair of brackets too many
    if (Array.isArray(item) && item.length && item.every(isObject)) return entries(shape, item)
    return [entry(shape, item)]
  })
}

function fromPair(shape, key, value) {
  let [first, second] = PAIR[shape]
  if (shape === "event") [first, second] = ["date", "title"]
  if (shape === "node" && !(value && typeof value === "object"))
    return entry(shape, { [first]: key, ...(value ? { badge: value } : {}) })
  if (isObject(value) && shape !== "node" && shape !== "field")
    return entry(shape, { [first]: key, ...value })
  return entry(shape, { [first]: key, [second]: value })
}

/** One entry, put right. */
export function entry(shape, item) {
  if (Array.isArray(item)) {
    const names = shape === "event" && item.length > 2 ? ["date", "title", "detail"] : PAIR[shape]
    item = Object.fromEntries(names.slice(0, item.length).map((name, i) => [name, item[i]]))
  }
  if (!isObject(item)) return fromText(shape, item)
  const out = {}
  for (const [key, value] of Object.entries(item)) {
    const known = keyOf(shape, key)
    if (key === UNNAMED || !given(value)) continue
    if (known === key || !(Object.hasOwn(out, known) || Object.hasOwn(item, known)))
      out[known] = value
  }
  if (Object.hasOwn(item, UNNAMED)) {
    const free = PAIR[shape].find((name) => !Object.hasOwn(out, name))
    if (free) out[free] = item[UNNAMED]
  }
  return FINISH[shape] ? FINISH[shape](out) : out
}

function fromText(shape, item) {
  if (shape === "field") {
    const said = display(item)
    const at = said.includes(":") ? said.indexOf(":") : said.indexOf("：")
    if (at < 0) return { label: "", value: item }
    return { label: said.slice(0, at).trim(), value: said.slice(at + 1).trim() }
  }
  if (shape === "side") return { title: display(item) }
  if (shape === "question") return { question: display(item) }
  if (["step", "event", "node", "picture"].includes(shape) && typeof item !== "string")
    return display(item)
  return item
}

/** ``value`` as a list of texts. */
function texts(value) {
  if (typeof value === "string") value = /[\n;]/.test(value) ? splitList(value) : [value]
  return (Array.isArray(value) ? value : [value]).filter(given).map(display)
}

function shown(out, ...keys) {
  for (const key of keys)
    if (key in out && typeof out[key] !== "string")
      out[key] = Array.isArray(out[key]) ? texts(out[key]).join("; ") : display(out[key])
}

function worded(out, key, choices) {
  if (!(key in out) || isTemplate(out[key])) return
  const found = choice(key, out[key], choices)
  if (found === null) delete out[key]
  else out[key] = found
}

function step(out) {
  shown(out, "title", "detail", "date")
  if (!("title" in out)) {
    out.title = out.detail ?? ""
    delete out.detail
  }
  if (typeof out.status === "boolean") out.status = out.status ? "done" : "todo"
  worded(out, "status", STEP_STATUS)
  worded(out, "tone", TONES)
  return out
}

const FINISH = {
  step,
  event: step,
  field(out) {
    if (!("label" in out) && !("value" in out)) {
      const keys = Object.keys(out)
      if (keys.length === 1) return { label: keys[0], value: out[keys[0]] }
    }
    out.label ??= ""
    out.value ??= ""
    if (Array.isArray(out.value)) out.value = display(out.value)
    return out
  },
  option(out) {
    if (!("value" in out)) out.value = out.label ?? ""
    return out
  },
  column(out) {
    if (!("key" in out)) out.key = out.label ?? ""
    worded(out, "format", COLUMN_FORMATS)
    const align = own(ALIGN, String(out.align ?? "").toLowerCase())
    if (align) out.align = align
    else delete out.align
    const digits = typeof out.digits === "string" ? numberOf(out.digits) : out.digits
    if (Number.isInteger(digits) && digits >= 0 && digits <= 10) out.digits = digits
    else delete out.digits
    return out
  },
  node(out) {
    shown(out, "label", "badge")
    out.label ??= ""
    const inside = out.children
    delete out.children
    if (inside && display(inside)) out.children = entries("node", inside)
    return out
  },
  picture(out) {
    shown(out, "caption", "alt")
    return out
  },
  side(out) {
    shown(out, "title", "verdict")
    out.title ??= ""
    for (const key of ["pros", "cons"]) if (key in out) out[key] = texts(out[key])
    return out
  },
  series(out) {
    out.name ??= ""
    out.data = numbers(out.data ?? [])
    return out
  },
}

/** The data of a series, with the numbers among its texts as numbers. */
export function numbers(value) {
  if (typeof value === "string" && !isTemplate(value)) value = splitList(value)
  if (!Array.isArray(value)) return typeof value === "string" ? value : [value]
  return value.map((item) => (typeof item === "string" ? (numberOf(item) ?? item) : item))
}

/** One series written as its bare data. */
function seriesList(value) {
  if (value.some(isObject)) return value
  if (value.every(Array.isArray)) return value.map((data) => ({ name: "", data }))
  return [{ name: "", data: value }]
}

// ── entries written as elements ───────────────────────────────────────────

/**
 * Reads the elements inside a component as its entries. ``valueOf`` gives the value of an
 * attribute and ``wordsOf`` the text inside an element.
 */
export class Children {
  constructor(valueOf, wordsOf) {
    this.valueOf = valueOf
    this.wordsOf = wordsOf
  }

  entries(shape, children) {
    return children.flatMap((child) => {
      if (!isElement(child)) return splitList(child.text).map((line) => entry(shape, line))
      const around = !child.attrs.length && holdsEntries(shape, child)
      return around ? this.entries(shape, child.children) : [entry(shape, this.entry(shape, child))]
    })
  }

  entry(shape, node) {
    const out = {}
    for (const attr of node.attrs) {
      const value = this.valueOf(attr)
      if (value !== null && value !== undefined) out[keyOf(shape, attr.name)] = value
    }
    let words = ""
    for (const child of node.children) {
      if (!isElement(child)) {
        words += child.text
        continue
      }
      const key = keyOf(shape, child.name)
      if (shape === "node" && key !== "label" && key !== "badge") {
        const inside = key === "children" ? child.children : [child]
        out.children = [...(out.children || []), ...this.entries("node", inside)]
      } else if ((shape === "question" && key === "options") || child.name === "option") {
        out.options = [...(out.options || []), ...this.entries("option", [child])]
      } else if (TEXT_LISTS[shape]?.includes(key)) {
        out[key] = [...(out[key] || []), ...this.lines(child)]
      } else if (Object.values(ENTRIES[shape]).includes(key)) out[key] = this.wordsOf(child)
      else words += this.wordsOf(child)
    }
    const free = words.trim() && WORDS[shape].find((key) => !(key in out))
    if (free) out[free] = words.trim()
    return out
  }

  /** The texts inside ``<pros>`` or a list: one for each element or line. */
  lines(node) {
    const inner = node.children.filter(isElement)
    if (inner.length) return inner.map((child) => this.wordsOf(child)).filter(Boolean)
    return texts(this.wordsOf(node))
  }
}

/** Whether an element such as ``<items>`` only stands around the entries. */
function holdsEntries(shape, node) {
  if (!node.children.some(isElement)) return false
  if (Object.values(ENTRIES[shape]).includes(keyOf(shape, node.name))) return false
  return AROUND.includes(node.name) || node.kind === "list" || node.kind === "stack"
}
