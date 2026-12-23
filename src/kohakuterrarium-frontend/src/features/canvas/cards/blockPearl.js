/** A code block of the chat as a pearl of its own. */

const LANG_EXTENSIONS = {
  python: "py",
  javascript: "js",
  typescript: "ts",
  shell: "sh",
  bash: "sh",
  powershell: "ps1",
  rust: "rs",
  ruby: "rb",
  csharp: "cs",
  kotlin: "kt",
  "c++": "cpp",
  yaml: "yml",
  text: "txt",
  plaintext: "txt",
}
const DEFINED =
  /^\s*(?:export\s+|pub\s+|public\s+|async\s+|default\s+)*(?:class|def|fn|func|function|struct|interface|enum)\s+([A-Za-z_]\w*)/m

function blockTitle(kind, text, ext) {
  const line = (found) => found?.[1].replace(/\s+/g, " ").trim().slice(0, 60)
  if (kind === "page") return line(/<title[^>]*>([^<]+)<\/title>/i.exec(text)) || "page"
  if (kind === "doc") return line(/^#{1,6}\s+(.+?)\s*#*$/m.exec(text)) || "document"
  return `${DEFINED.exec(text)?.[1] || "code"}.${ext}`
}

/**
 * What a code block of the chat is as a pearl, `{kind, title, content}`, or null for an
 * empty one. Its title is not among `titles`, so two blocks can be told apart.
 */
export function blockPearl({ content, lang, name } = {}, titles = []) {
  if (typeof content !== "string" || !content.trim()) return null
  const language = (lang || "text").toLowerCase()
  const kind = { html: "page", htm: "page", md: "doc", markdown: "doc" }[language] || "code"
  const ext = LANG_EXTENSIONS[language] || (/^[a-z]\w{0,9}$/.test(language) ? language : "txt")
  const title = name || blockTitle(kind, content, ext)
  const [, stem, tail] = /^(.*?)(\.\w+)?$/s.exec(title)
  let free = title
  for (let n = 2; titles.includes(free); n++)
    free = kind === "code" ? `${stem} ${n}${tail || ""}` : `${title} ${n}`
  return { kind, title: free, content }
}
