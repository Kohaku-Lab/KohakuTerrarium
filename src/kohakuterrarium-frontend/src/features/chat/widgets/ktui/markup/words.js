/**
 * The components of kt.ui and the names models write for them, their props, entries and
 * values. ``table.json`` is written from the backend by ``scripts/kt_ui_table.py``.
 */

import table from "../table.json"

/** An own value of a table, or undefined; a name is whatever a model wrote. */
export const own = (record, key) => (Object.hasOwn(record, key) ? record[key] : undefined)

export const COMPONENTS = Object.fromEntries(
  Object.entries(table.components).map(([name, component]) => [name, component.props]),
)
export const INPUT_TYPES = Object.keys(COMPONENTS).filter(
  (name) => table.components[name].group === "input",
)
export const COMMON = {
  type: { kind: "text" },
  visible: { kind: "bool" },
  alt: { kind: "text" },
}
export const TAG_PROPS = table.tagProps
export const INLINE = table.inline
export const PARTS = new Set(table.parts)
export const COMMON_WORDS = table.commonProps
export const PROPS = table.props
export const ABOVE = new Set(table.above)
export const BELOW = new Set(table.below)
export const ENTRIES = table.entries
export const LISTS = table.lists
const IGNORED = new Set(table.ignored)

/** ``name`` as the tables have it. */
export function plain(name) {
  return String(name).split(/[.:]/).at(-1).toLowerCase().replaceAll("-", "").replaceAll("_", "")
}

/** Whether an attribute only matters to HTML, as a class or a handler. */
export function isIgnored(name) {
  const lower = name.toLowerCase()
  return IGNORED.has(plain(name)) || table.ignoredStarts.some((start) => lower.startsWith(start))
}

/** The plain name of a tag; ``CardHeader`` and ``Card.Header`` are a ``header``. */
export function shortName(tag) {
  const short = plain(tag)
  const known = (name) => Object.hasOwn(table.tags, name) || PARTS.has(name)
  if (known(short) || Object.hasOwn(INLINE, short)) return short
  for (const component of Object.keys(COMPONENTS)) {
    const start = component.replaceAll("_", "")
    if (short.startsWith(start) && known(short.slice(start.length)))
      return short.slice(start.length)
  }
  return short
}

/** The component a tag stands for, or "". */
export const kindOf = (tag) => own(table.tags, shortName(tag)) || ""

/** The one of ``choices`` that ``value`` says for ``prop``, or null. */
export function choice(prop, value, choices) {
  if (choices.includes(value)) return value
  if (typeof value !== "string") return null
  const short = plain(value.trim())
  const known = choices.find((one) => plain(one) === short)
  if (known !== undefined) return known
  const word = own(own(table.values, prop) || {}, short)
  return choices.includes(word) ? word : null
}
