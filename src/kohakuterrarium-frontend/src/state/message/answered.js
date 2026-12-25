/**
 * The earlier message of a chat that a message of the user answers. It is the first part of
 * that message, a file part whose content says `by` whom it is ("creature" or "user"), its
 * `turn` and what is told of it: `text`, how it begins, or with `chosen` the part the user
 * selected; `name`, who wrote it when that was another person; `files` and `tools` by name
 * for one without words, a tool with how often it was called; `after`, how the user's message before it begins. The server reads
 * the same in `utils/wording/answered.py`. Pure functions.
 */

import { plainLine } from "@/state/message/plainText"

export const POINTING_MIME = "application/vnd.kt.pointing+json"
const TARGET = "message"
const BEGINS = 160
const CHOSEN = 400
const SHORT = 80
/** A text of fewer characters is told with the message before it. */
const TOO_FEW = 40
const MOST_NAMES = 6

function cut(text, most) {
  const letters = Array.from(
    String(text ?? "")
      .replace(/\s+/g, " ")
      .trim(),
  )
  return letters.length <= most
    ? letters.join("")
    : `${letters
        .slice(0, most - 1)
        .join("")
        .trimEnd()}…`
}

const isFilled = (value) => (Array.isArray(value) ? value.length > 0 : Boolean(value))

function counted(names) {
  const counts = new Map()
  for (const name of names) counts.set(name, (counts.get(name) || 0) + 1)
  return [...counts].map(([name, n]) => (n > 1 ? `${name} ×${n}` : name)).slice(0, MOST_NAMES)
}

/**
 * What an answer tells of a message: `by`, `turn`, its `text` in Markdown or the `chosen` part
 * of it, `name`, the names in `files` and `tools`, and the text of the message `before` it.
 */
export function quoteOf({
  by,
  turn,
  text = "",
  chosen = "",
  name,
  files = [],
  tools = [],
  before,
}) {
  const words = chosen ? cut(chosen, CHOSEN) : cut(plainLine(text), BEGINS)
  const bare = !words
  const said = {
    target: TARGET,
    by,
    turn,
    text: words,
    chosen: Boolean(chosen),
    name,
    files: bare ? files.slice(0, MOST_NAMES) : [],
    tools: bare && !files.length ? counted(tools) : [],
    after: words.length < TOO_FEW ? cut(plainLine(before || ""), SHORT) : "",
  }
  return Object.fromEntries(Object.entries(said).filter(([, value]) => isFilled(value)))
}

/** What is shown of an answered message: its words, else what is in it. */
export function answeredWords(said) {
  if (said?.text && typeof said.text === "string") return cut(said.text, CHOSEN)
  const names = [said?.files, said?.tools].find((one) => Array.isArray(one) && one.length) || []
  return names.map((name) => cut(name, SHORT)).join(", ")
}

/** The part of a message that tells of the message it answers. */
export function partOfQuote(said) {
  const file = { name: answeredWords(said), mime: POINTING_MIME, content: JSON.stringify(said) }
  return { type: "file", file: { ...file, path: null } }
}

/** What `part` tells of an answered message; null for any other part. */
export function answeredIn(part) {
  if (part?.type !== "file" || part.file?.mime !== POINTING_MIME) return null
  try {
    const said = JSON.parse(part.file.content)
    return said?.target === TARGET ? said : null
  } catch {
    return null
  }
}

/** The message that `content` answers, or null, and `content` without it. */
export function splitAnswered(content) {
  if (!Array.isArray(content)) return { quote: null, rest: content }
  const quote = content.map(answeredIn).find(Boolean) || null
  return { quote, rest: quote ? content.filter((part) => !answeredIn(part)) : content }
}
