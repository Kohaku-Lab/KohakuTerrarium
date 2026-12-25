/** A skill as its file has it: some lines about it, then the text. */

const HEAD = /^---\r?\n([\s\S]*?)\r?\n---\r?\n?/

const unquoted = (text) => {
  const said = text.trim()
  try {
    return /^".*"$/s.test(said)
      ? JSON.parse(said)
      : said.replace(/^'(.*)'$/s, "$1").replace(/''/g, "'")
  } catch {
    return said
  }
}

/** `{ description, body }` of the text of a SKILL.md. */
export function readSkill(text) {
  const head = HEAD.exec(text || "")
  const lines = head ? head[1].split(/\r?\n/) : []
  const at = lines.findIndex((one) => /^description:/.test(one))
  let description = ""
  if (at >= 0) {
    const first = lines[at].replace(/^description:/, "").trim()
    const more = []
    for (const line of lines.slice(at + 1)) {
      if (!/^\s+\S/.test(line)) break
      more.push(line.trim())
    }
    description = /^[>|][+-]?$/.test(first) ? more.join(" ") : unquoted([first, ...more].join(" "))
  }
  return { description, body: (text || "").slice(head?.[0].length || 0).replace(/^\n+/, "") }
}

/** The text of a file with another `description` or `body`; its other lines stay. */
export function writeSkill(text, { name, description, body }) {
  const now = readSkill(text)
  const said = `description: ${JSON.stringify(description ?? now.description)}`
  const head = HEAD.exec(text || "")
  const lines = head ? head[1].split(/\r?\n/) : [`name: ${name}`]
  const at = lines.findIndex((one) => /^description:/.test(one))
  let kept = [...lines, said]
  if (at >= 0) {
    let end = at + 1
    while (end < lines.length && /^\s+\S/.test(lines[end])) end++
    kept = [...lines.slice(0, at), said, ...lines.slice(end)]
  }
  return `---\n${kept.join("\n")}\n---\n\n${body ?? now.body}`
}
