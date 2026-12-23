/** Pictures of emoji and stickers in a message: the model gets them, the text names them. */

const isSymbol = (part) => String(part?.meta?.source_type || "").startsWith("symbol:")

/** A message's parts without such pictures and the labels before them. */
export function withoutSymbolParts(content) {
  if (!Array.isArray(content) || !content.some(isSymbol)) return content
  return content.filter((part, i) => {
    const next = content[i + 1]
    const label = part?.type === "text" && isSymbol(next)
    return !isSymbol(part) && !(label && part.text === `${next.meta.source_name} is this picture:`)
  })
}
