/** Highlighting of a whole file for the file view, and its single lines. */

import hljs from "highlight.js"

const MAX_HIGHLIGHT_CHARS = 300_000

// Server language ids that highlight.js knows under another name.
const ALIASES = { vue: "xml", html: "xml", toml: "ini", dotenv: "ini", shell: "bash" }

const escapeHtml = (text) => text.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")

/** `text` as escaped HTML, highlighted when the language is known and the file is not too long. */
export function highlightFile(text, language) {
  const id = ALIASES[language] || language
  if (!id || id === "plaintext" || text.length > MAX_HIGHLIGHT_CHARS || !hljs.getLanguage(id))
    return escapeHtml(text)
  return hljs.highlight(text, { language: id, ignoreIllegals: true }).value
}

export function countLines(text) {
  if (!text) return 0
  const breaks = text.split("\n").length
  return text.endsWith("\n") ? breaks - 1 : breaks
}

/** The lines of highlighted HTML, each complete in itself: a mark that spans lines is closed and opened again. */
export function htmlLines(html) {
  const open = []
  return html.split("\n").map((line) => {
    const lead = open.join("")
    for (const [tag] of line.matchAll(/<span[^>]*>|<\/span>/g))
      if (tag === "</span>") open.pop()
      else open.push(tag)
    return lead + line + "</span>".repeat(open.length)
  })
}
