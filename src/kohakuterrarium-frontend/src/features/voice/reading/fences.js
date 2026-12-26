/** What the mark of a code block is called when it is read. */

const NAMES = {
  py: "Python",
  js: "JavaScript",
  ts: "TypeScript",
  sh: "shell",
  bash: "shell",
  ps1: "PowerShell",
  rs: "Rust",
  go: "Go",
  cpp: "C++",
  cs: "C#",
  json: "JSON",
  yaml: "YAML",
  yml: "YAML",
  html: "HTML",
  css: "CSS",
  sql: "SQL",
  toml: "TOML",
  md: "Markdown",
}
const NONE = new Set(["", "text", "txt", "plain", "plaintext", "console", "output"])

/** The name of the language `mark` stands for, "" where it names none. */
export function fencedLanguage(mark) {
  const word = mark.toLowerCase()
  if (NONE.has(word)) return ""
  return NAMES[word] || word[0].toUpperCase() + word.slice(1)
}
