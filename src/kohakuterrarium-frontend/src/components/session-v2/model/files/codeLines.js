/** Highlighting of a whole file for the file view. */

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
