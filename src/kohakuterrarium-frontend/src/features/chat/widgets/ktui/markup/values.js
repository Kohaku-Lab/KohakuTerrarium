/**
 * Reads one attribute of a component as the kind of value its prop wants.
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/values.py``. A value is taken the way it is
 * naturally written: ``"200"`` is a number, ``"a, b"`` a list, ``disabled="false"`` is false.
 * A value that could mean something else throws ``Unread``, and the component does without it.
 */

import {
  KEYWORDS,
  evaluate,
  freeNames,
  parse,
  parseLoose,
  toDisplay,
} from "@/features/chat/widgets/ktui/live/expr.js"
import { decode, guard } from "./inline.js"
import { nestedEnd } from "./lex.js"
import { choice } from "./words.js"

const IDENT = /^[A-Za-z_][A-Za-z0-9_]*$/
const NAME = /^[\p{L}_][\p{L}\p{N}_]*$/u

/** Whether a value of the block may have this name. */
export const isName = (name) => typeof name === "string" && NAME.test(name) && !KEYWORDS.has(name)
const TRUE = ["true", "yes", "on", "1", ""]
const FALSE = ["false", "no", "off", "0", "none"]
const THOUSANDS = /^-?\d{1,3}(?:,\d{3})+(?:\.\d+)?$/
const NUMBER = /^([+-]?(?:\d+(?:\.\d+)?|\.\d+))\s*(?:px|%|rem|em|pt|sec|secs|seconds?|s)?$/
const CLOCK = /^(?:(\d{1,6}):)?(\d{1,3}):(\d{2})$/
const SPAN = /^(\d+(?:\.\d+)?)\s*(h|hours?|hrs?|m|min|mins|minutes?)$/
const ASSIGN = /^\s*([\p{L}_][\p{L}\p{N}_]*)\s*([+\-*/]?)=(?!=)\s*([\s\S]+)$/u
const COMMENT = /\/\*[\s\S]*?\*\//g
const DOMAIN = /^(?:www\.|[\w-]+(?:\.[\w-]+)*\.[a-z]{2,}(?:[/?#:]|$))\S*$/
const SCHEME = /^[a-z][a-z0-9+.-]*:/i
// Braces of a formula, which hold no expression: ``\frac{a}``, ``x^{2}``, ``x_{i}``.
const FORMULA = /(?:\\[A-Za-z]+(?:\{[^{}]*\})*|[\^_])$/
const SEPARATORS = ["\n", "|", "、", "，", ",", "；", ";"]
const BULLET = /^\s*(?:[-*•]\s+|\d+[.)]\s+)/
const TRACKS = /^[\s\d.a-z(),%]*\dfr[\s\d.a-z(),%]*$/

/** A value that cannot be read as what its prop wants. */
export class Unread extends Error {}

const whole = (source) => `{{ ${source} }}`
const isSubset = (names, known) => [...names].every((name) => known.has(name))

/** Expression source text for a parsed AST (fully parenthesized). */
export function unparse(node) {
  const [op, a, b, c] = node
  switch (op) {
    case "lit":
      return typeof a === "number" ? toDisplay(a) : JSON.stringify(a)
    case "name":
      return a
    case "list":
      return `[${a.map(unparse).join(", ")}]`
    case "obj":
      return `{${a.map(([k, v]) => `${IDENT.test(k) ? k : JSON.stringify(k)}: ${unparse(v)}`).join(", ")}}`
    case "call":
      return `${a}(${b.map(unparse).join(", ")})`
    case "member":
      return `${unparse(a)}.${b}`
    case "index":
      return `${unparse(a)}[${unparse(b)}]`
    case "map":
      return `${unparse(a)}.map((${b.join(", ")}) => ${unparse(c)})`
    case "neg":
      return `-(${unparse(a)})`
    case "pos":
      return `+(${unparse(a)})`
    case "not":
      return `not (${unparse(a)})`
    case "and":
    case "or":
      return `(${unparse(a)} ${op} ${unparse(b)})`
    case "cond":
      return `(${unparse(a)} ? ${unparse(b)} : ${unparse(c)})`
    default:
      return `(${unparse(b)} ${a} ${unparse(c)})`
  }
}

/** ``{source, node, names}`` of the expression that ``source`` says; throws ``Unread``. */
export function readExpr(source) {
  const text = source.trim()
  try {
    const node = parse(text)
    return { source: text.replace(COMMENT, "").trim(), node, names: freeNames(node) }
  } catch {
    for (const candidate of new Set([text, decode(text)])) {
      try {
        const node = parseLoose(candidate)
        return { source: unparse(node), node, names: freeNames(node) }
      } catch {
        continue
      }
    }
  }
  throw new Unread("bad expression")
}

/** The value of an expression that reads nothing but ``scope``. */
export function constant(found, scope = {}) {
  try {
    return evaluate(found.node, scope)
  } catch {
    throw new Unread("no constant")
  }
}

/** A constant as the text it is shown as. */
export const display = (value) =>
  Array.isArray(value) ? value.map(display).join(", ") : toDisplay(value)

/** The number that ``text`` writes, with its unit or thousands left out, or null. */
export function numberOf(text) {
  let said = text.trim()
  if (THOUSANDS.test(said)) said = said.replaceAll(",", "")
  const found = NUMBER.exec(said)
  const value = found ? Number(found[1]) : Infinity
  return Number.isFinite(value) ? value : null
}

/** A duration such as ``25 min`` or ``25:00`` in seconds. */
function secondsOf(text) {
  const said = text.trim().toLowerCase()
  const clock = CLOCK.exec(said)
  if (clock) return Number(clock[1] || 0) * 3600 + Number(clock[2]) * 60 + Number(clock[3])
  const span = SPAN.exec(said)
  if (span) return Number(span[1]) * (span[2].startsWith("h") ? 3600 : 60)
  return numberOf(said)
}

/** The entries of a list written as text. */
export function splitList(text) {
  const said = text.trim()
  const mark = SEPARATORS.find((one) => said.includes(one))
  return (mark ? said.split(mark) : [said])
    .map((part) => part.replace(BULLET, "").trim())
    .filter(Boolean)
}

/** How many columns a CSS ``grid-template-columns`` names. */
function tracks(text) {
  const repeat = /repeat\(\s*(\d{1,4})/.exec(text)
  if (repeat) return Number(repeat[1])
  return TRACKS.test(text) ? text.trim().split(/\s+/).length : 0
}

/** Reads values against the names a block has declared. */
export class Values {
  constructor(names) {
    this.names = names
  }

  /** The same, inside an ``each`` that names its item. */
  within(...names) {
    return new Values(new Set([...this.names, ...names]))
  }

  /** An expression all of whose names are declared; throws ``Unread``. */
  expr(source) {
    const found = readExpr(source)
    if (!isSubset(found.names, this.names)) throw new Unread("unknown name")
    return found
  }

  // ── text ──────────────────────────────────────────────────────────────

  /**
   * Text with ``{expr}`` as spec text with ``{{ expr }}``. Braces that hold nothing a block
   * could show stay as they are; ``cut`` text leaves out an unfinished one.
   */
  template(text, cut = false) {
    if (!text.includes("{") && !text.includes("}}")) return text
    let out = ""
    let i = 0
    while (i < text.length) {
      if (text.startsWith("}}", i)) {
        out += "}"
        i += 2
      } else if (text[i] !== "{") {
        out += text[i]
        i += 1
      } else {
        const end = nestedEnd(text, i, text.length)
        if (end < 0) {
          if (cut) return out.trimEnd()
          out += "{"
          i += text.startsWith("{{", i) ? 2 : 1
          continue
        }
        out += this.braces(text.slice(i, end), text.slice(0, i))
        i = end
      }
    }
    return out
  }

  /** One ``{…}`` of a text as the spec has it. */
  braces(written, before) {
    const double = written.startsWith("{{") && written.endsWith("}}")
    const inner = double ? written.slice(2, -2) : written.slice(1, -1)
    const literal = guard(`{${inner}}`)
    if (!inner.trim() || FORMULA.test(before.slice(-60))) return double ? literal : guard(written)
    let found
    try {
      found = readExpr(inner)
    } catch {
      return literal
    }
    const number = found.node[0] === "lit" && typeof found.node[1] === "number"
    if (number || !isSubset(found.names, this.names) || (double && !found.names.size))
      return literal
    return whole(found.source)
  }

  /** A constant whose texts may hold ``{name}`` of the block. */
  fill(value) {
    if (typeof value === "string") return this.filled(value)
    if (Array.isArray(value)) return value.map((entry) => this.fill(entry))
    if (value && typeof value === "object")
      return Object.fromEntries(Object.entries(value).map(([k, v]) => [k, this.fill(v)]))
    return value
  }

  filled(text) {
    let out = ""
    let i = 0
    for (let at = text.indexOf("{"); at >= 0; at = text.indexOf("{", i)) {
      const end = nestedEnd(text, at, text.length)
      const inner = (end > 0 ? text.slice(at + 1, end - 1) : "")
        .replace(/^\{/, "")
        .replace(/\}$/, "")
      let found = null
      try {
        if (inner.trim()) found = readExpr(inner)
      } catch {
        found = null
      }
      out += text.slice(i, at)
      const reads = found && found.names.size && isSubset(found.names, this.names)
      if (reads && !FORMULA.test(text.slice(0, at).slice(-60))) {
        out += whole(found.source)
        i = end
      } else {
        i = at + (text.startsWith("{{", at) ? 2 : 1)
        out += guard(text.slice(at, i))
      }
    }
    return out + text.slice(i)
  }

  // ── props ─────────────────────────────────────────────────────────────

  /** The value of ``attr`` for the prop ``name``; throws ``Unread``. */
  read(name, prop, attr) {
    const { kind } = prop
    const inner = attr.value.trim()
    if (
      attr.kind === "str" &&
      !["text", "url", "literal"].includes(kind) &&
      inner.startsWith("{") &&
      nestedEnd(inner, 0, inner.length) === inner.length
    ) {
      const value = kind === "map" || kind === "setmap" ? inner : inner.slice(1, -1)
      attr = { name: attr.name, kind: "expr", value }
    }
    if (attr.kind === "bare" && kind !== "bool") throw new Unread("needs a value")
    switch (kind) {
      case "text":
        return this.text(attr)
      case "literal":
        return attr.kind === "str" ? attr.value : display(constant(this.expr(attr.value)))
      case "expr":
        return this.expr(attr.value).source
      case "bool":
        return this.bool(name, attr)
      case "num":
      case "int":
        return this.number(name, prop, attr)
      case "enum":
        return this.choice(name, prop, attr)
      case "var": {
        const value = attr.value
          .trim()
          .replace(/^["']+|["']+$/g, "")
          .replace(/^(?:state\.|\$)/, "")
        if (!NAME.test(value)) throw new Unread("is no name")
        return value
      }
      case "src":
      case "file":
        return this.text(attr).trim()
      case "url": {
        const value = this.text(attr).trim()
        if (value.startsWith("//")) return "https:" + value
        return !SCHEME.test(value) && DOMAIN.test(value) ? "https://" + value : value
      }
      case "list":
        return this.list(attr)
      case "map":
        return this.map(attr)
      case "setmap":
        return this.setmap(attr)
      default:
        throw new Unread("is set by child elements")
    }
  }

  /** ``[constant, ""]``, or ``[null, template]`` for an expression that reads names. */
  dynamic(attr) {
    const found = this.expr(attr.value)
    return found.names.size ? [null, whole(found.source)] : [constant(found), ""]
  }

  text(attr) {
    if (attr.kind === "str") return this.template(decode(attr.value))
    const [value, template] = this.dynamic(attr)
    if (template) return template
    if (value === null) throw new Unread("is null")
    return typeof value === "string" ? this.filled(value) : guard(display(value))
  }

  bool(name, attr) {
    if (attr.kind === "bare") return true
    if (attr.kind === "str") {
      const word = attr.value.trim().toLowerCase()
      if (TRUE.includes(word) || word === name) return true
      if (FALSE.includes(word)) return false
    }
    const [value, template] = this.dynamic(attr)
    if (template) return template
    if (typeof value === "string" && FALSE.includes(value.trim().toLowerCase())) return false
    if (value && typeof value === "object") return Object.keys(value).length > 0
    return Boolean(value)
  }

  number(name, prop, attr) {
    const read = name === "seconds" ? secondsOf : numberOf
    let value = attr.kind === "str" ? read(attr.value) : null
    if (name === "columns" && value === null) value = tracks(attr.value) || null
    if (value === null) {
      const [made, template] = this.dynamic(attr)
      if (template) return template
      value = typeof made === "string" ? read(made) : made
    }
    if (typeof value !== "number") throw new Unread("is no number")
    if (prop.kind === "int") value = Math.floor(value + 0.5)
    if (prop.low !== undefined) value = Math.max(value, prop.low)
    if (prop.high !== undefined) value = Math.min(value, prop.high)
    return value
  }

  choice(name, prop, attr) {
    let value = attr.value.trim()
    if (attr.kind === "expr") {
      const [made, template] = this.dynamic(attr)
      if (template) return template
      value = made
    }
    const found = choice(name, value, prop.choices)
    if (found === null) throw new Unread("is none of the choices")
    return found
  }

  list(attr) {
    const text = attr.value.trim()
    if (attr.kind === "str" && !this.names.has(text) && !/^[[{]/.test(text))
      return this.fill(splitList(decode(text)))
    let found
    try {
      found = this.expr(text)
    } catch {
      // ``{"a", "b"}`` and ``{a: 1}`` with the list's own brackets forgotten
      found = this.expr(/^[\p{L}\p{N}_"']+\s*:/u.test(text) ? `{${text}}` : `[${text}]`)
    }
    const value = this.spread(found.node)
    if (typeof value === "boolean") throw new Unread("needs a list")
    return value
  }

  /**
   * A list or object with a template for each value in it that reads a name, so that its
   * entries can still be put right one by one.
   */
  spread(node) {
    if (!freeNames(node).size) return this.fill(constant({ node }))
    if (node[0] === "list") return node[1].map((item) => this.spread(item))
    if (node[0] === "obj")
      return Object.fromEntries(node[1].map(([key, value]) => [key, this.spread(value)]))
    return whole(unparse(node))
  }

  map(attr) {
    const text = attr.value.trim()
    let found
    try {
      found = this.expr(text)
    } catch {
      found = this.expr(`{${text}}`)
    }
    if (found.names.size) return whole(found.source)
    const value = constant(found)
    if (!value || typeof value !== "object" || Array.isArray(value))
      throw new Unread("needs {key: value, …}")
    return this.fill(value)
  }

  setmap(attr) {
    const text = decode(attr.value.trim())
    if (!text) throw new Unread("needs {key: expression, …}")
    for (const candidate of [text, `{${text}}`]) {
      let found
      try {
        found = readExpr(candidate)
      } catch {
        continue
      }
      if (found.node[0] !== "obj") continue
      return Object.fromEntries(
        found.node[1].map(([key, value]) => {
          if (!isSubset(freeNames(value), this.names)) throw new Unread("unknown name")
          return [key, unparse(value)]
        }),
      )
    }
    const assigned = {}
    for (const part of text.replace(/^[{}]+|[{}]+$/g, "").split(/[;\n]/)) {
      if (!part.trim()) continue
      const match = ASSIGN.exec(part.trim())
      if (!match) throw new Unread("needs {key: expression, …}")
      const [, key, operator, source] = match
      assigned[key] = this.expr(operator ? `${key} ${operator} (${source})` : source).source
    }
    return assigned
  }
}
