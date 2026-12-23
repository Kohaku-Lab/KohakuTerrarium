/** The parts of one step a chat app describes in Markdown: `[{text, bold, href}]`; other marks stay as written. */
export function stepParts(step) {
  const parts = []
  const mark = /\*\*([^*]+)\*\*|\[([^\]]+)\]\((https:\/\/[^\s)]+)\)/g
  let from = 0
  for (const found of step.matchAll(mark)) {
    if (found.index > from) parts.push({ text: step.slice(from, found.index) })
    parts.push(found[1] ? { text: found[1], bold: true } : { text: found[2], href: found[3] })
    from = found.index + found[0].length
  }
  if (from < step.length) parts.push({ text: step.slice(from) })
  return parts
}
