/**
 * A row that is read again keeps its object, and everything in it that says the
 * same as before: only what differs is written, so only that is drawn again.
 */

import { reactive, toRaw } from "vue"

/** Whether two plain values say the same. Anything but plain objects and arrays is compared as itself. */
export function sameValue(one, other) {
  const a = toRaw(one)
  const b = toRaw(other)
  if (Object.is(a, b)) return true
  if (!a || !b || typeof a !== "object" || typeof b !== "object") return false
  if (Array.isArray(a)) {
    return (
      Array.isArray(b) && a.length === b.length && a.every((value, at) => sameValue(value, b[at]))
    )
  }
  if (
    Object.getPrototypeOf(a) !== Object.prototype ||
    Object.getPrototypeOf(b) !== Object.prototype
  )
    return false
  const keys = Object.keys(a)
  return (
    keys.length === Object.keys(b).length &&
    keys.every((key) => Object.hasOwn(b, key) && sameValue(a[key], b[key]))
  )
}

/** Write what `fresh` says into `kept`, which keeps what `fresh` does not name. */
function writeChanged(kept, fresh) {
  const before = toRaw(kept)
  for (const key of Object.keys(fresh)) {
    if (!Object.hasOwn(before, key) || !sameValue(before[key], fresh[key])) kept[key] = fresh[key]
  }
}

/** Make the row `kept` say what `fresh` says; its parts are kept by their id. */
export function updateRow(kept, fresh) {
  const parts = Array.isArray(fresh.parts) ? fresh.parts : null
  // Read past the proxy, which only a write has to go through.
  const had = toRaw(toRaw(kept).parts)
  if (parts && Array.isArray(had)) {
    const byId = new Map()
    for (const part of had.map(toRaw)) if (part?.id != null) byId.set(part.id, part)
    parts.forEach((part, at) => {
      const before = part?.id != null ? byId.get(part.id) : undefined
      if (!before || before === toRaw(part)) return
      writeChanged(reactive(before), part)
      parts[at] = before
    })
  }
  // Output shown before the log held any belongs to the live stream, which adds it again.
  if (!parts) delete kept.parts
  writeChanged(kept, fresh)
}
