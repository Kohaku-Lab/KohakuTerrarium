/**
 * A ``kt.ui`` node with its choices and lists worked out in one scope: what an expression
 * makes of ``tone="{{ bad ? … }}"`` or of the rows of a table.
 * Twin of ``kohakuterrarium/builtins/kt_ui/settle.py``.
 */

import { interpolate } from "./expr.js"
import { entries } from "@/features/chat/widgets/ktui/markup/entries.js"
import { guard } from "@/features/chat/widgets/ktui/markup/inline.js"
import { COMPONENTS, LISTS, choice, own } from "@/features/chat/widgets/ktui/markup/words.js"

const PROPS = Object.fromEntries(
  Object.entries(COMPONENTS).map(([kind, props]) => [
    kind,
    Object.keys(props).filter((key) => ["enum", "list"].includes(props[key].kind)),
  ]),
)

/** ``node`` with every choice and list made; a choice that fails is left to the default. */
export function settled(node, scope) {
  const waiting = (own(PROPS, node?.type) || []).filter((key) => waits(node[key]))
  if (!waiting.length) return node
  const out = { ...node }
  for (const key of waiting) {
    const { kind, choices } = COMPONENTS[node.type][key]
    let value = made(node[key], scope)
    if (kind === "enum") value = choice(key, value, choices) ?? undefined
    else if (value !== null && typeof value === "object") {
      const shape = own(LISTS, `${node.type}.${key}`)
      if (shape) value = entries(shape, value)
    }
    if (value === undefined) delete out[key]
    else out[key] = value
  }
  return out
}

function waits(value) {
  if (typeof value === "string") return value.includes("{{")
  return value !== null && typeof value === "object" && Object.values(value).some(waits)
}

/** ``value`` with its templates evaluated; one that fails stays a template. */
function made(value, scope) {
  if (Array.isArray(value)) return value.map((entry) => made(entry, scope))
  if (value !== null && typeof value === "object")
    return Object.fromEntries(Object.entries(value).map(([key, v]) => [key, made(v, scope)]))
  if (typeof value !== "string" || !value.includes("{{")) return value
  try {
    const out = interpolate(value, scope)
    return typeof out === "string" ? guard(out) : out
  } catch {
    return value
  }
}
