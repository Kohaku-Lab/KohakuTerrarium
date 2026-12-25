/**
 * `@name` in chat text. A host that knows the names in a conversation provides
 * them; `MarkdownRenderer` then marks each name, and a click on a creature's
 * opens it. Hosts that provide nothing keep plain text.
 */

import { inject, provide } from "vue"

const MENTIONS_KEY = Symbol("kt-mentions")
// How creatures address the user.
const USER = "human"
/** The word after an `@` that means every creature of a channel. */
export const EVERYBODY_WORD = "all"

/** `names()` gives the creatures, `me()` what the user is called, `open(name)` follows a click. */
export function provideMentions(mentions) {
  provide(MENTIONS_KEY, mentions)
}

export function useMentions() {
  return inject(MENTIONS_KEY, null)
}

/** The creature a rendered mention names, or "" for any other element. */
export function mentionTarget(element) {
  return element?.closest?.(".kt-mention[data-mention]")?.dataset.mention || ""
}

const escaped = (name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")

/** Splits `text` into `{ text }`, `{ name, me }` and `{ name, everybody }` pieces; the longest name wins. */
export function splitMentions(text, names) {
  if (!text.includes("@")) return [{ text }]
  const known = [...names, USER, EVERYBODY_WORD].filter(Boolean).sort((a, b) => b.length - a.length)
  const pattern = new RegExp(
    `(?<![A-Za-z0-9._@/])@(${known.map(escaped).join("|")})(?![A-Za-z0-9_-])`,
    "gi",
  )
  const written = (word) =>
    known.find((name) => name === word) ||
    known.find((name) => name.toLowerCase() === word.toLowerCase())
  const out = []
  let from = 0
  for (const match of text.matchAll(pattern)) {
    if (match.index > from) out.push({ text: text.slice(from, match.index) })
    const name = written(match[1])
    const creature = names.includes(name)
    if (creature) out.push({ name, me: false })
    else out.push({ name, me: name === USER, everybody: name === EVERYBODY_WORD })
    from = match.index + match[0].length
  }
  if (from < text.length) out.push({ text: text.slice(from) })
  return out
}

/** Teach a markdown-it instance to mark mentions for `mentionTarget`. */
export function applyMentionRule(md, mentions) {
  md.core.ruler.push("kt_mentions", (state) => {
    const names = mentions.names()
    if (!names.length) return
    for (const block of state.tokens) {
      if (block.type !== "inline" || !block.children) continue
      let links = 0
      block.children = block.children.flatMap((token) => {
        if (token.type === "link_open") links += 1
        if (token.type === "link_close") links -= 1
        if (links || token.type !== "text") return [token]
        const pieces = splitMentions(token.content, names)
        if (pieces.length === 1 && pieces[0].text !== undefined) return [token]
        return pieces.flatMap((piece) => pieceTokens(state, piece, token.level, mentions))
      })
    }
  })
  return md
}

function pieceTokens(state, piece, level, mentions) {
  const text = new state.Token("text", "", 0)
  text.level = level
  text.content = piece.text ?? `@${piece.me ? mentions.me() : piece.name}`
  if (piece.text !== undefined) return [text]
  const open = new state.Token("mention_open", "span", 1)
  const close = new state.Token("mention_close", "span", -1)
  open.level = close.level = level
  open.attrs = [["class", piece.me ? "kt-mention kt-mention--me" : "kt-mention"]]
  if (!piece.me && !piece.everybody)
    open.attrs.push(["role", "link"], ["tabindex", "0"], ["data-mention", piece.name])
  return [open, text, close]
}
