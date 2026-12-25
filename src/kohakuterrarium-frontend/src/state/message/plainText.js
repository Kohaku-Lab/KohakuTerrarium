/**
 * Text written in Markdown, for places that draw plain text: the marks go, the
 * words stay. Code keeps every character. Pure.
 */

const FENCE = /^\s*(```|~~~)/
const HEAD = /^\s*(?:>\s?)*\s*(?:#{1,6}\s+|[-*+]\s+(?:\[[ xX]\]\s+)?)?/
/** The row of dashes under the head of a table. */
const TABLE_RULE = /^\s*\|?\s*:?-+:?\s*(?:\|\s*:?-+:?\s*)+\|?\s*…?\s*$/
/** The same inside a line, of a table that was put on one line. */
const FLAT_RULE = /\|\s*:?-{2,}:?\s*(?:\||…?$)/
const FLAT_RULES = /\|(?:\s*:?-+:?\s*(?:\||(?=…?$)))+/g
const CUT = "…"

/** What `text`, one line without code, says. */
function words(text) {
  return text
    .replace(/!?\[([^\]]*)\]\([^()\s]*(?:\s+"[^"]*")?\)/g, "$1")
    .replace(/<(https?:\/\/[^\s>]+)>/g, "$1")
    .replace(/(\s)(?:#{2,6}|[-*] \[[ xX]\])\s+/g, "$1")
    .replace(/\*\*(?=\S)([^*]*[^*\s])\*\*/g, "$1")
    .replace(/(^|[^\w])__(?=\S)([^_]*\s[^_]*[^_\s])__(?!\w)/g, "$1$2")
    .replace(/~~(?=\S)([^~]*[^~\s])~~/g, "$1")
    .replace(/(^|[^\w*])\*(?=[^\s*])([^*]*[^*\s])\*(?![\w*])/g, "$1$2")
    .replace(/(^|[^\w])_(?=[^\s_])([^_]*[^_\s])_(?!\w)/g, "$1$2")
}

/** The words of a table row, without the lines between its cells. */
const cells = (line) =>
  line
    .split(/(?<!\\)\|/)
    .map((cell) => cell.trim())
    .filter(Boolean)
    .join(" ")
    .replace(/\\\|/g, "|")

/** A piece of a line that holds a whole table, without the lines between its cells. */
const cellsInLine = (piece) => piece.replace(FLAT_RULES, "|").replace(/(?:\s*\|)+\s*/g, " ")

function plain(line) {
  const table = FLAT_RULE.test(line.replace(/`[^`]*`/g, "")) ? cellsInLine : (piece) => piece
  const text = line
    .replace(HEAD, "")
    .replace(/```[\w+-]*(?=\s|$)/g, "")
    .split(/(`[^`]+`)/)
    .map((part, i) => (i % 2 ? part.slice(1, -1) : words(table(part))))
    .join("")
  // A text that was cut short can have lost the closing mark.
  return text.endsWith(CUT) ? text.replace(/(^|\s)(?:\*\*|`)(?=\S)/g, "$1") : text
}

/** `text` without its Markdown marks, line by line. */
export function plainText(text) {
  const lines = String(text ?? "").split("\n")
  let code = false
  let table = false
  const out = []
  lines.forEach((line, i) => {
    if (FENCE.test(line) && !/```.*\s/.test(line.trim())) {
      code = !code
      table = false
    } else if (code) out.push(line)
    else {
      table = line.includes("|") && (table || TABLE_RULE.test(lines[i + 1] ?? ""))
      if (!table) out.push(plain(line))
      else if (!TABLE_RULE.test(line)) out.push(plain(cells(line)))
    }
  })
  return out.join("\n").trim() || String(text ?? "").trim()
}

/** The same on one line, for a row. */
export const plainLine = (text) => plainText(text).replace(/\s+/g, " ")
