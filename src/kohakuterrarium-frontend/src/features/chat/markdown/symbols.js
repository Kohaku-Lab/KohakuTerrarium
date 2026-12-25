/**
 * Emoji, stickers and GIFs of chat apps in a text: `:name:` or `[sticker: name]`.
 * A host that has their pictures provides them; `MarkdownRenderer` then draws
 * each in the place of its name. Hosts that provide nothing keep the names.
 */

import { computed, inject, provide } from "vue"

const SYMBOLS_KEY = Symbol("kt-chat-symbols")
// The text of a message is shown without the signs that choose an emoji's look.
const LOOK = /\uFE0F/g

/** `pictures` is a ref with the address of a picture by the name in the text. */
export function provideSymbols(pictures) {
  // The same pictures given again are the same map, so that no text is drawn again for them.
  const shown = computed((before) => {
    const rows = Object.entries(pictures.value || {}).map(([name, url]) => [
      name.replace(LOOK, ""),
      url,
    ])
    const same =
      before?.size === rows.length && rows.every(([name, url]) => before.get(name) === url)
    return same ? before : new Map(rows)
  })
  provide(SYMBOLS_KEY, shown)
}

export function useSymbols() {
  return inject(SYMBOLS_KEY, null)
}

const escaped = (name) => name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")

/** Splits `text` into `{ text }` and `{ name }` pieces; the longest name wins. */
export function splitSymbols(text, names) {
  const known = names.filter((name) => name && text.includes(name))
  if (!known.length) return [{ text }]
  known.sort((a, b) => b.length - a.length)
  const pattern = new RegExp(
    `(?<![A-Za-z0-9_])(?:${known.map(escaped).join("|")})(?![A-Za-z0-9_])`,
    "g",
  )
  const out = []
  let from = 0
  for (const match of text.matchAll(pattern)) {
    if (match.index > from) out.push({ text: text.slice(from, match.index) })
    out.push({ name: match[0] })
    from = match.index + match[0].length
  }
  if (from < text.length) out.push({ text: text.slice(from) })
  return out
}

/** Teach a markdown-it instance to draw them; code and links keep the names. */
export function applySymbolRule(md, symbols) {
  md.core.ruler.push("kt_symbols", (state) => {
    const pictures = symbols.value
    if (!pictures.size) return
    const names = [...pictures.keys()]
    for (const block of state.tokens) {
      if (block.type !== "inline" || !block.children) continue
      let links = 0
      block.children = block.children.flatMap((token) => {
        if (token.type === "link_open") links += 1
        if (token.type === "link_close") links -= 1
        if (links || token.type !== "text") return [token]
        const pieces = splitSymbols(token.content, names)
        if (pieces.length === 1 && pieces[0].text !== undefined) return [token]
        return pieces.map((piece) => pieceToken(state, piece, token.level, pictures))
      })
      enlargeAlone(block.children)
    }
  })
  return md
}

function pieceToken(state, piece, level, pictures) {
  const drawn = piece.name !== undefined
  const token = new state.Token(drawn ? "symbol" : "text", drawn ? "img" : "", 0)
  token.level = level
  if (!drawn) {
    token.content = piece.text
    return token
  }
  const kind = piece.name.startsWith("[") ? "kt-symbol kt-symbol--picture" : "kt-symbol"
  token.attrs = [
    ["class", kind],
    ["src", pictures.get(piece.name)],
    ["alt", piece.name],
    ["title", piece.name],
    ["loading", "lazy"],
  ]
  return token
}

/** Emoji without words are shown large, as in the chat apps. */
function enlargeAlone(tokens) {
  const alone = tokens.every(
    (token) =>
      token.type === "symbol" ||
      token.type.endsWith("break") ||
      (token.type === "text" && !token.content.trim()),
  )
  if (!alone) return
  for (const token of tokens) {
    if (token.type === "symbol") token.attrJoin("class", "kt-symbol--alone")
  }
}
