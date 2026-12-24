/** Elements handed to Vue Flow keep their identity where nothing in them changed, so only what changed is drawn anew. */

const isPlain = (v) => !!v && typeof v === "object" && Object.getPrototypeOf(v) === Object.prototype

/** `now` with every part that equals its counterpart in `before` replaced by that one. */
export function sameParts(before, now) {
  if (Object.is(before, now)) return before
  const lists = Array.isArray(before) && Array.isArray(now)
  if (!lists && !(isPlain(before) && isPlain(now))) return now
  const keys = Object.keys(now)
  const out = lists ? [] : {}
  let same = keys.length === Object.keys(before).length
  for (const key of keys) {
    out[key] = sameParts(before[key], now[key])
    same &&= key in before && Object.is(out[key], before[key])
  }
  return same ? before : out
}

/** The elements `now`, each in its form of the list `before` as far as it is the same. */
export function sameElements(before, now) {
  const known = new Map(before.map((e) => [e.id, e]))
  return now.map((e) => (known.has(e.id) ? sameParts(known.get(e.id), e) : e))
}
