/**
 * Text written in Markdown, for places that draw plain text: the marks go, the
 * words stay. Code keeps every character. Pure.
 */

const FENCE = /^\s*(```|~~~)/
const HEAD = /^\s*(?:>\s?)*\s*(?:#{1,6}\s+|[-*+]\s+(?:\[[ xX]\]\s+)?)?/
const CUT = "…"

/** What `text`, one line without code, says. */
function words(text) {
  return text
    .replace(/!?\[([^\]]*)\]\([^()\s]*(?:\s+"[^"]*")?\)/g, "$1")
    .replace(/<(https?:\/\/[^\s>]+)>/g, "$1")
    .replace(/(\s)#{2,6}\s+/g, "$1")
    .replace(/\*\*(?=\S)([^*]*[^*\s])\*\*/g, "$1")
    .replace(/(^|[^\w])__(?=\S)([^_]*\s[^_]*[^_\s])__(?!\w)/g, "$1$2")
    .replace(/~~(?=\S)([^~]*[^~\s])~~/g, "$1")
    .replace(/(^|[^\w*])\*(?=[^\s*])([^*]*[^*\s])\*(?![\w*])/g, "$1$2")
    .replace(/(^|[^\w])_(?=[^\s_])([^_]*[^_\s])_(?!\w)/g, "$1$2")
}

function plain(line) {
  const text = line
    .replace(HEAD, "")
    .replace(/```[\w+-]*(?=\s|$)/g, "")
    .split(/(`[^`]+`)/)
    .map((part, i) => (i % 2 ? part.slice(1, -1) : words(part)))
    .join("")
  // A text that was cut short can have lost the closing mark.
  return text.endsWith(CUT) ? text.replace(/(^|\s)(?:\*\*|`)(?=\S)/g, "$1") : text
}

/** `text` without its Markdown marks, line by line. */
export function plainText(text) {
  const lines = String(text ?? "").split("\n")
  let code = false
  const out = []
  for (const line of lines) {
    if (FENCE.test(line) && !/```.*\s/.test(line.trim())) code = !code
    else out.push(code ? line : plain(line))
  }
  return out.join("\n").trim() || String(text ?? "").trim()
}

/** The same on one line, for a row. */
export const plainLine = (text) => plainText(text).replace(/\s+/g, " ")
