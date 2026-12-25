/**
 * Structural check of a kt.ui spec in the browser, used before an inline
 * ``<ui>`` block is drawn.
 *
 * A subset of ``kohakuterrarium/builtins/kt_ui/spec.py``: known components and
 * props, required props, enum choices, ``bind`` targets and expression syntax
 * with known names. A bad file or image ``src`` is left to the component, which
 * says so in its place. Returns ``[path, message]`` pairs; empty means drawable.
 */

import { freeNames, parse } from "@/features/chat/widgets/ktui/live/expr.js"
import { isTemplate } from "@/features/chat/widgets/ktui/markup/entries.js"
import { COMMON, COMPONENTS, own } from "@/features/chat/widgets/ktui/markup/words.js"

export const MAX_HTML_BYTES = 48 * 1024
const OUTWARD_URL = /^https?:\/\/[^\s<>"']+$/i
const LAYOUTS = ["inline", "page", "line"]
const TOP_LEVEL = new Set(["version", "title", "layout", "state", "computed", "root"])
const TEMPLATE = /\{\{([\s\S]*?)\}\}/g
const MAX_ERRORS = 20

/** ``{kind, required}`` of ``prop`` on a ``type`` node, or null when the prop is unknown. */
export function propKind(type, prop) {
  return own({ ...COMMON, ...own(COMPONENTS, type) }, prop) ?? null
}

class Checker {
  constructor(state, computed) {
    this.errors = []
    this.state = new Set(Object.keys(state))
    this.scope = new Set([...this.state, ...Object.keys(computed)])
  }
  error(path, message) {
    if (this.errors.length < MAX_ERRORS) this.errors.push([path, message])
  }
  expression(path, text, scope) {
    try {
      for (const name of freeNames(parse(text)))
        if (!scope.has(name)) this.error(path, `unknown name '${name}'`)
    } catch (err) {
      this.error(path, `bad expression ${JSON.stringify(text)}: ${err.message}`)
    }
  }
  templates(path, value, scope) {
    if (typeof value === "string") {
      for (const match of value.matchAll(TEMPLATE)) this.expression(path, match[1], scope)
    } else if (Array.isArray(value))
      value.forEach((v, i) => this.templates(`${path}[${i}]`, v, scope))
    else if (value && typeof value === "object")
      for (const [k, v] of Object.entries(value)) this.templates(`${path}.${k}`, v, scope)
  }
  node(path, node, scope, depth = 0) {
    if (depth > 24) return this.error(path, "nested too deeply")
    if (!node || typeof node !== "object" || Array.isArray(node))
      return this.error(path, "must be a component")
    if (node.type === "left_out") return
    const props = own(COMPONENTS, node.type)
    if (!props) return this.error(`${path}.type`, `unknown component '${node.type}'`)
    const all = { ...COMMON, ...props }
    for (const key of Object.keys(node))
      if (!(key in all)) this.error(`${path}.${key}`, `unknown prop for ${node.type}`)
    for (const [key, { kind, required, choices }] of Object.entries(all)) {
      if (!(key in node)) {
        if (required) this.error(`${path}.${key}`, "is required")
        continue
      }
      if (key === "type") continue
      this.prop(`${path}.${key}`, node, key, kind, choices, scope, depth)
    }
    for (const [key, message] of nodeProblems(node)) this.error(`${path}.${key}`, message)
  }
  prop(path, node, key, kind, choices, scope, depth) {
    const value = node[key]
    switch (kind) {
      case "children":
      case "tabs":
        if (!Array.isArray(value)) return this.error(path, "must be a list of components")
        value.forEach((child, i) => {
          if (kind === "tabs" && child?.type !== "tab")
            this.error(`${path}[${i}]`, "tabs hold only tab nodes")
          else this.node(`${path}[${i}]`, child, scope, depth + 1)
        })
        return
      case "child": {
        const name = typeof node.as === "string" ? node.as : "item"
        return this.node(path, value, new Set([...scope, name, "index"]), depth + 1)
      }
      case "enum":
        if (isTemplate(value)) return this.templates(path, value, scope)
        if (!choices.includes(value)) this.error(path, `must be one of ${choices.join(", ")}`)
        return
      case "var":
        if (typeof value !== "string" || !this.state.has(value))
          this.error(path, `'${value}' is not a key of state`)
        return
      case "expr":
        if (typeof value !== "string") return this.error(path, "must be an expression")
        return this.expression(path, value, scope)
      case "setmap":
        if (!value || typeof value !== "object")
          return this.error(path, "must map state keys to expressions")
        for (const [k, expr] of Object.entries(value)) {
          if (!this.state.has(k)) this.error(`${path}.${k}`, `'${k}' is not a key of state`)
          if (typeof expr === "string") this.expression(`${path}.${k}`, expr, scope)
          else this.error(`${path}.${k}`, "must be an expression")
        }
        return
      case "text":
      case "name":
        if (typeof value !== "string") return this.error(path, "must be a string")
        return this.templates(path, value, scope)
      case "literal":
        if (typeof value !== "string") this.error(path, "must be a string")
        return
      case "url": {
        if (typeof value !== "string") return this.error(path, "must be a string")
        this.templates(path, value, scope)
        if (isTemplate(value)) return
        const fixed = value.split("{{", 1)[0]
        const ok = fixed === value ? OUTWARD_URL.test(value) : /^https?:\/\//i.test(fixed)
        if (!ok) this.error(path, "must be an http:// or https:// link")
        return
      }
      case "bool":
        if (typeof value !== "boolean" && typeof value !== "string")
          this.error(path, "must be true, false or a template")
        return this.templates(path, value, scope)
      case "num":
      case "int":
        if (typeof value !== "number" && typeof value !== "string")
          this.error(path, "must be a number or a template")
        return this.templates(path, value, scope)
      case "list":
        if (!Array.isArray(value) && !isTemplate(value))
          return this.error(path, "must be an array or a template")
        return this.templates(path, value, scope)
      default:
        return this.templates(path, value, scope)
    }
  }
}

function optionValues(options) {
  return Array.isArray(options)
    ? options.map((o) => (o && typeof o === "object" ? o.value : o))
    : null
}

/** ``[prop, message]`` problems that span several props of one node (``shapes.py``). */
function nodeProblems(node) {
  const out = []
  switch (node.type) {
    case "form":
      if (!("send" in node) && !("message" in node)) out.push(["send", "is required"])
      break
    case "html":
      if (
        typeof node.source === "string" &&
        new TextEncoder().encode(node.source).length > MAX_HTML_BYTES
      )
        out.push(["source", "is too large"])
      break
    case "quiz": {
      const values = optionValues(node.options)
      if (values && typeof node.answer === "string" && !values.map(String).includes(node.answer))
        out.push(["answer", "must be the value of one of the options"])
      break
    }
    case "timer":
      if ((node.mode ?? "countdown") === "countdown" && !("seconds" in node))
        out.push(["seconds", "a countdown needs 'seconds'"])
      break
    case "gallery":
      if (Array.isArray(node.items))
        node.items.forEach((item, i) => {
          const src = item && typeof item === "object" ? item.src : item
          if (typeof src !== "string")
            out.push([`items[${i}]`, "a gallery item is a src string or {src, alt, caption}"])
        })
      break
    case "table":
      for (const key of ["columns", "rows"])
        if (!(key in node) && !("src" in node)) out.push([key, "is required"])
      break
    case "chart":
      if (!("series" in node) && !("src" in node)) out.push(["series", "is required"])
      break
    case "compare":
      if (Array.isArray(node.items) && (node.items.length < 1 || node.items.length > 6))
        out.push(["items", "compare holds 1-6 items"])
      break
  }
  return out
}

/** ``[path, message]`` problems of a spec; an empty list means it can be drawn. */
export function validateSpec(spec) {
  if (!spec || typeof spec !== "object") return [["spec", "must be an object"]]
  const errors = []
  for (const key of Object.keys(spec))
    if (!TOP_LEVEL.has(key)) errors.push([key, "unknown top-level key"])
  if (spec.layout !== undefined && !LAYOUTS.includes(spec.layout))
    errors.push(["layout", "must be 'inline', 'page' or 'line'"])
  const state = spec.state && typeof spec.state === "object" ? spec.state : {}
  const computed = spec.computed && typeof spec.computed === "object" ? spec.computed : {}
  for (const name of Object.keys(state))
    if (name.startsWith("__"))
      errors.push([`state.${name}`, "names starting with '__' are reserved"])
  const checker = new Checker(state, computed)
  for (const [name, expr] of Object.entries(computed)) {
    if (name in state) checker.error(`computed.${name}`, "is already a key of state")
    if (typeof expr === "string") checker.expression(`computed.${name}`, expr, checker.scope)
    else checker.error(`computed.${name}`, "must be an expression")
  }
  if (typeof spec.title === "string") checker.templates("title", spec.title, checker.scope)
  if (spec.root === undefined) checker.error("root", "is required")
  else checker.node("root", spec.root, checker.scope)
  return [...errors, ...checker.errors].slice(0, MAX_ERRORS)
}
