/**
 * A row that is read again keeps its object, and everything in it that says the
 * same as before: only what differs is written, so only that is drawn again.
 */

import { reactive, toRaw } from "vue"

import { placesOfParts } from "@/features/chat/store/continuedRows"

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

/**
 * Write what `fresh` says into `kept`, which keeps what `fresh` does not name, unless `only` that
 * is to stay. Read past the proxy, which only a write has to go through.
 */
function writeChanged(kept, fresh, { only = false } = {}) {
  const before = toRaw(kept)
  if (only) for (const key of Object.keys(before)) if (!(key in fresh)) delete reactive(before)[key]
  for (const key of Object.keys(fresh)) {
    if (!Object.hasOwn(before, key) || !sameValue(before[key], fresh[key]))
      reactive(before)[key] = fresh[key]
  }
}

/** Whether each part of `fresh` stands where the one with its id stands in `had`. */
const sameParts = (had, fresh) =>
  had.length === fresh.length &&
  fresh.every(
    (part, at) => part?.id != null && part.id === had[at]?.id && part.type === had[at].type,
  )

/** The parts of `fresh`, each as the object of `had` it goes on with, known by its id or its place. */
function keptParts(had, fresh, live) {
  if (sameParts(had, fresh)) {
    had.forEach(
      (part, at) => part !== toRaw(fresh[at]) && writeChanged(part, fresh[at], { only: live }),
    )
    return had
  }
  const byId = new Map()
  for (const part of had) if (part?.id != null) byId.set(part.id, part)
  const places = placesOfParts(had)
  const byPlace = new Map(had.map((part, at) => [places[at], part]))
  const used = new Set()
  return placesOfParts(fresh).map((place, at) => {
    const part = fresh[at]
    const before = (part?.id != null && byId.get(part.id)) || byPlace.get(place)
    if (!part || !before || before === toRaw(part) || before.type !== part.type || used.has(before))
      return part
    used.add(before)
    const { id } = before
    const said = id === part.id ? part : { ...part, id, loggedId: part.id }
    if (id == null) delete said.id
    writeChanged(before, said, { only: live })
    return before
  })
}

/**
 * Make the row `kept` say what `fresh` says. A part keeps the id it is drawn under;
 * `loggedId` is the one the log gives it. Of a `live` row only what the log says stays.
 */
export function updateRow(kept, fresh, { live = false } = {}) {
  const parts = Array.isArray(fresh.parts) ? fresh.parts : null
  const before = toRaw(kept)
  const had = toRaw(before.parts)
  if (parts && Array.isArray(had)) fresh.parts = keptParts(had.map(toRaw), parts, live)
  // Output shown before the log held any belongs to the live stream, which adds it again.
  if (!parts && "parts" in before) delete reactive(before).parts
  writeChanged(kept, fresh, { only: live })
}
