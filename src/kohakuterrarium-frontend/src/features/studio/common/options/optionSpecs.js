/**
 * Options of a module as one form shows them: `{ key, label, about, named, kind, type,
 * default, choices, min, max, placeholder, required, suggestions }`. `label` is a sentence
 * where anybody wrote one, `named` says that it is only the name.
 */

import { firstSaid } from "@/features/studio/common/firstSaid"

/** The kind of field for a type that a plugin declares. */
const DECLARED = { bool: "switch", int: "number", float: "number", enum: "choice", dict: "json" }
const NUMBER = /^(int|integer|float|number)$/

const withoutStop = (text) => text.replace(/[.。]$/, "")

/** What it is called, and what more there is to say of it. */
function said(key, label, ...docs) {
  const text = docs.filter(Boolean).join(" ").trim()
  if (label) return { label, about: text, named: false }
  if (!text) return { label: key, about: "", named: true }
  const first = firstSaid(text)
  return { label: withoutStop(first), about: text.slice(first.length).trim(), named: false }
}

function declaredKind(spec) {
  if (spec.type !== "list") return DECLARED[spec.type] || "text"
  if (spec.item_type === "dict") return "json"
  return NUMBER.test(spec.item_type) ? "numbers" : "words"
}

/** Those a plugin declares in `schema`; `fields` are the words of `modulePresentation`. */
export function fromSchema(schema, fields = {}) {
  return Object.entries(schema || {}).map(([key, given]) => {
    const spec = given || {}
    const words = fields[key] || {}
    return {
      key,
      ...said(key, words.label, words.doc, words.hint),
      kind: declaredKind(spec),
      type: spec.item_type ? `${spec.type}[${spec.item_type}]` : spec.type || "string",
      default: spec.default ?? null,
      choices: (spec.values || []).map((value) => ({
        value,
        label: words.labels?.[value] || String(value),
        why: words.disabledValues?.[value] || "",
      })),
      min: spec.min,
      max: spec.max,
      placeholder: words.placeholder || "",
    }
  })
}

/** The values of `Literal["a", "b"]`. */
const literals = (hint) =>
  [...(/\bLiteral\[(.*)\]/s.exec(hint)?.[1] || "").matchAll(/"([^"]*)"|'([^']*)'|([-\w.]+)/g)].map(
    ([, double, single, bare]) => double ?? single ?? (Number.isNaN(Number(bare)) ? bare : +bare),
  )

function kindOfList(inner, usual) {
  if (NUMBER.test(inner)) return "numbers"
  if (/^(dict|list|tuple|any)\b/i.test(inner)) return "json"
  const known = Array.isArray(usual) && usual.length && !inner
  if (known && usual.every((one) => typeof one === "number")) return "numbers"
  return known && usual.some((one) => typeof one === "object") ? "json" : "words"
}

function hintedKind(hint, usual) {
  if (/\bLiteral\[/.test(hint)) return "choice"
  const bare = hint
    .replace(/^Optional\[(.*)\]$/s, "$1")
    .replace(/\s*\|\s*None\b|\bNone\s*\|\s*/g, "")
    .trim()
  const list = /^(?:list|set|tuple|sequence)(?:\[(.*)\])?$/is.exec(bare)
  if (list) return kindOfList((list[1] || "").replace(/,\s*\.\.\.$/, "").trim(), usual)
  if (/^bool$/i.test(bare)) return "switch"
  if (NUMBER.test(bare.toLowerCase())) return "number"
  if (/^(dict|mapping|any)\b/i.test(bare)) return "json"
  if (bare) return "text"
  if (Array.isArray(usual)) return kindOfList("", usual)
  return (
    { boolean: "switch", number: "number", object: usual ? "json" : "text" }[typeof usual] || "text"
  )
}

/** Those the code of a module takes: `[{ name, type_hint, default, required, description }]`. */
export function fromParams(params) {
  return (params || []).map((one) => {
    const hint = one.type_hint || ""
    return {
      key: one.name,
      ...said(one.name, "", one.description),
      kind: hintedKind(hint, one.default),
      type: hint,
      default: one.default ?? null,
      choices: literals(hint).map((value) => ({ value, label: String(value), why: "" })),
      placeholder: "",
      required: !!one.required,
    }
  })
}

/** A value in one line, as the line behind the question mark shows it. */
export function shownValue(value) {
  if (value === null || value === undefined || value === "") return ""
  if (Array.isArray(value) && value.every((one) => typeof one !== "object")) return value.join(", ")
  return typeof value === "object" ? JSON.stringify(value) : String(value)
}
