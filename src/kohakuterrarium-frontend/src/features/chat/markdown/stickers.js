/**
 * Stickers in a text: `[sticker: words]`. A host that has stickers provides them;
 * `MarkdownRenderer` then draws one in the place of its words. Hosts that provide
 * nothing keep the words.
 */

import { computed, inject, provide } from "vue"

const STICKERS_KEY = Symbol("kt-chat-stickers")
const MARK = /\[sticker:[ \t]*([^[\]\n]+)\]/gi
const START = "[sticker:"

export const stickerToken = (words) => `[sticker: ${words}]`

/**
 * `pictures` is a ref with the address of a picture by its token, null while they are not
 * loaded, and `want()` loads them. Where `chooses` is true the answers hold marks of a
 * Gems: `chosen(words)` is the picture for one, "" when there is none (yet), and
 * `choose(words)` finds it; the ref `found` changes when it did.
 */
export function provideStickers(host) {
  const seen = computed(() => ({ pictures: host.pictures.value, answer: false }))
  const answers = computed(() => ({
    pictures: host.pictures.value,
    answer: host.chooses.value,
    found: host.found.value,
  }))
  provide(STICKERS_KEY, { ...host, shown: seen, answers: { ...host, shown: answers } })
}

export const useStickers = () => inject(STICKERS_KEY, null)

/** The texts below the calling component are answers of the creature. */
export function provideAnswerStickers() {
  const host = useStickers()
  if (host?.answers) provide(STICKERS_KEY, host.answers)
}

/** Whether `message` is one sticker and nothing else. */
export function isSticker(host, message) {
  const parts = message.contentParts
  const text = parts?.length === 1 ? parts[0].text : parts?.length ? "" : message.content
  return typeof text === "string" && !!host?.pictures.value?.has(text.trim())
}

/** Splits `text` into `{ text }` and `{ words, token }` pieces. */
export function splitStickers(text) {
  const out = []
  let from = 0
  for (const match of text.matchAll(MARK)) {
    if (match.index > from) out.push({ text: text.slice(from, match.index) })
    const words = match[1].trim()
    out.push({ words, token: stickerToken(words), text: match[0] })
    from = match.index + match[0].length
  }
  if (from < text.length) out.push({ text: text.slice(from) })
  return out
}

/** `text` without a mark at its end that is still being written. */
export function withoutBegun(text) {
  const at = text.lastIndexOf("[")
  if (at < 0) return text
  const rest = text.slice(at).toLowerCase()
  const begun = rest.length > 1 && (START.startsWith(rest) || rest.startsWith(START))
  return begun && !rest.includes("]") && !rest.includes("\n") ? text.slice(0, at) : text
}

/** Teach a markdown-it instance to draw them; code and links keep the words. */
export function applyStickerRule(md, stickers) {
  md.core.ruler.push("kt_stickers", (state) => {
    const { pictures, answer } = stickers.shown.value
    const blocks = state.tokens.filter((block) => block.type === "inline" && block.children)
    for (const block of blocks) {
      let links = 0
      const last = block === blocks.at(-1) && block.children.at(-1)
      block.children = block.children.flatMap((token) => {
        if (token.type === "link_open") links += 1
        if (token.type === "link_close") links -= 1
        if (links || token.type !== "text" || !token.content.includes("[")) return [token]
        if (answer && token === last) token.content = withoutBegun(token.content)
        const pieces = splitStickers(token.content)
        if (!pieces.some((piece) => piece.words)) return [token]
        if (!pictures) stickers.want()
        return pieces.flatMap((piece) => drawn(state, piece, token.level))
      })
    }

    function drawn(state, piece, level) {
      let url = piece.words && pictures?.get(piece.token)
      if (piece.words && !url && answer) {
        url = stickers.chosen(piece.words)
        if (!url) {
          stickers.choose(piece.words)
          return []
        }
      }
      const token = new state.Token(url ? "sticker" : "text", url ? "img" : "", 0)
      token.level = level
      if (!url) token.content = piece.text
      else
        token.attrs = [
          ["class", "kt-sticker"],
          ["src", url],
          ["alt", piece.token],
          ["title", piece.words],
          ["loading", "lazy"],
          ["data-kt-decor", ""],
        ]
      return [token]
    }
  })
  return md
}
