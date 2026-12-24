/**
 * The words of a ``<ui>`` block: HTML inside a sentence as Markdown, entities as characters,
 * and text that must reach the spec without being read as a template.
 *
 * Twin of ``kohakuterrarium/builtins/kt_ui/markup/inline.py``.
 */

import { INLINE, own } from "./words.js"

const ENTITIES = {
  amp: "&",
  lt: "<",
  gt: ">",
  quot: '"',
  apos: "'",
  nbsp: "\u00a0",
  hellip: "…",
  mdash: "—",
  ndash: "–",
  times: "×",
  divide: "÷",
  deg: "°",
  copy: "©",
  rarr: "→",
  larr: "←",
  middot: "·",
  bull: "•",
  lsquo: "‘",
  rsquo: "’",
  ldquo: "“",
  rdquo: "”",
  check: "✓",
  le: "≤",
  ge: "≥",
  ne: "≠",
}
const ENTITY = /&(?:#(\d{1,6})|#[xX]([0-9a-fA-F]{1,5})|([a-z]+));/g
const CODE = /(```[\s\S]*?(?:```|$)|`[^`\n]*`)/
const BREAK = /[ \t]*<br\s*\/?>[ \t]*\n?/gi
const LINK = /<a\s[^<>]*?href=["'{]*([^"'}\s>]+)[^<>]*>([\s\S]*?)<\/a\s*>/gi
const IMAGE = /<img\s[^>]*?src=["']([^"']+)["'][^>]*>/gi
const ALT = /alt=["']([^"']*)["']/i
const CODE_TAG = /<code(?:\s[^<>]*)?>([^`\n]*?)<\/code\s*>/gi
const MARKED = Object.entries(INLINE).filter(([name]) => name !== "br")
// one that is not closed ends with its paragraph
const PAIRS = MARKED.map(([name, mark]) => [
  new RegExp(
    String.raw`<${name}(?:\s[^<>]*)?>(\s*)([\s\S]*?)(\s*)(?:</${name}\s*>|(?=\n[ \t]*\n)|$)`,
    "gi",
  ),
  mark,
])
const LONE_CLOSE = new RegExp(String.raw`</(?:${MARKED.map(([name]) => name).join("|")})\s*>`, "gi")

/** ``text`` with the entities of HTML as the characters they stand for. */
export function decode(text) {
  if (!text.includes("&")) return text
  return text.replace(ENTITY, (written, digits, hexed, name) => {
    if (name) return own(ENTITIES, name) ?? written
    const code = digits ? Number(digits) : parseInt(hexed, 16)
    const known = code > 31 && code < 0x110000 && !(code > 0xd7ff && code < 0xe000)
    return known ? String.fromCodePoint(code) : written
  })
}

/** Drop blank edge lines, dedent and trim. */
export function clean(text) {
  const lines = text.split("\n")
  while (lines.length && !lines[0].trim()) lines.shift()
  while (lines.length && !lines.at(-1).trim()) lines.pop()
  let margin = null
  for (const line of lines) {
    if (!line.trim()) continue
    const lead = /^[ \t]*/.exec(line)[0]
    if (margin === null) margin = lead
    let k = 0
    while (k < margin.length && margin[k] === lead[k]) k += 1
    margin = margin.slice(0, k)
  }
  const cut = margin ? margin.length : 0
  return lines
    .map((line) => (line.trim() ? line.slice(cut) : ""))
    .join("\n")
    .trim()
}

function asMarkdown(text) {
  if (text.includes("<")) {
    text = text
      .replace(CODE_TAG, (_, code) => `\`${code}\``)
      .replace(LINK, (_, href, label) => `[${label}](${href})`)
      .replace(IMAGE, (tag, src) => `![${ALT.exec(tag)?.[1] ?? ""}](${src})`)
    for (const [pattern, mark] of PAIRS)
      text = text.replace(pattern, (_, before, words, after) =>
        words ? before + mark + words + mark + after : "",
      )
    text = text
      .replace(LONE_CLOSE, "")
      .split("\n")
      .map((line) => line.replace(BREAK, line.trimStart().startsWith("|") ? " " : "\n"))
      .join("\n")
  }
  return decode(text)
}

/** Loose words of a block as Markdown; what is written as code stays as it is. */
export function markdown(text) {
  if (!text.includes("<") && !text.includes("&")) return text
  return text
    .split(CODE)
    .map((part, i) => (i % 2 ? part : asMarkdown(part)))
    .join("")
}

export const textNode = (value) => ({ type: "text", value })

/** ``text`` for a spec, where ``{{`` would begin a template. */
export const guard = (text) => text.replaceAll("{{", '{{ "{{" }}')
