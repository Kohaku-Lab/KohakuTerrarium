import RULES from "../../../../../kohakuterrarium/builtins/tool_words/sentences.json"

/**
 * The sentences KT itself writes when a tool call fails, so that a page can say them in
 * its language. What a program or a service says stays as it is.
 */

/**
 * `[key, sentence, values?]`: `sentence` begins the error as the tools write it, `{…}` stands
 * for what differs. The first that fits is taken; its text is `chat.said.<key>`. The terminals
 * read the same files (`builtins/tool_words/`).
 */
export const SENTENCES = RULES.sentences
/** The same for the tools of Drives, whose words another tool may use for something else. */
export const OF_DRIVES = RULES.of_drives

/** Keys whose name is that of an argument, not of a thing. */
const OF_ARGUMENTS = new Set(RULES.of_arguments)

const literal = (text) => text.replace(/[.*+?^$()|[\]\\]/g, "\\$&")

/** The expression for a sentence; `slot(name, atEnd)` gives that for what differs. */
export function expressionOf(sentence, slot) {
  const pieces = sentence.split(/\{(\w+)\}/)
  return pieces
    .map((piece, at) =>
      at % 2 ? slot(piece, at === pieces.length - 2 && !pieces.at(-1)) : literal(piece),
    )
    .join("")
}

const compiled = ([key, sentence, values]) => {
  const word = (name) => (OF_ARGUMENTS.has(key) || name !== "name" ? RULES.shapes[name] : null)
  const slot = (name, atEnd) =>
    `(?<${name}>${word(name) || ".+?"})${atEnd && !word(name) ? RULES.end : ""}`
  return { key, values, pattern: new RegExp(`^${expressionOf(sentence, slot)}`) }
}
const PATTERNS = SENTENCES.map(compiled)
const DRIVES = OF_DRIVES.map(compiled)

/**
 * What the error `result` of the tool `name` says when KT wrote it: `{key, values}` of a text, or null
 * for words of somebody else.
 */
export function saidError(result, name = "") {
  if (typeof result !== "string") return null
  const said = result.trim().replace(/^(?:ERROR|Error): /, "")
  for (const { key, values, pattern } of name.startsWith("drive_")
    ? DRIVES.concat(PATTERNS)
    : PATTERNS) {
    const found = pattern.exec(said)
    if (!found) continue
    const { axis, other, names, ...rest } = { ...found.groups, ...values }
    if (names) rest.name = names
    if (other) rest.name = `${rest.name}, ${other}`
    return { key: `chat.said.${key.replace("{axis}", axis)}`, values: rest }
  }
  return null
}
