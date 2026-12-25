/** `source` with the text `old` of one string of it as `next`; null where it does not stand there exactly once. */
export function saidInCode(source, old, next) {
  if (!source || !old) return null
  const quoted = [JSON.stringify(old), `'${old.replace(/\\/g, "\\\\").replace(/'/g, "\\'")}'`]
  const places = quoted.flatMap((text) => placesOf(source, text))
  if (places.length !== 1) return null
  const [{ at, length }] = places
  return source.slice(0, at) + JSON.stringify(next) + source.slice(at + length)
}

/** Where `text` stands as a string by itself, and not inside of triple quotes. */
function placesOf(source, text) {
  const found = []
  for (let at = source.indexOf(text); at >= 0; at = source.indexOf(text, at + 1)) {
    const beside = [source[at - 1], source[at + text.length]]
    if (!beside.includes(text[0])) found.push({ at, length: text.length })
  }
  return found
}
