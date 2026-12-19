/**
 * Structural sharing for kt.ui specs: ``shareSpec(previous, next)`` returns a
 * value equal to ``next`` in which every subtree equal to the one at the same
 * place in ``previous`` is that very object, so consumers can skip it by identity.
 */

function isContainer(value) {
  return value !== null && typeof value === "object"
}

export function shareSpec(previous, next) {
  if (previous === next || !isContainer(previous) || !isContainer(next)) return next
  if (Array.isArray(previous) !== Array.isArray(next)) return next
  if (Array.isArray(next)) {
    let same = previous.length === next.length
    const out = next.map((item, i) => {
      const shared = shareSpec(previous[i], item)
      if (shared !== previous[i]) same = false
      return shared
    })
    return same ? previous : out
  }
  const keys = Object.keys(next)
  let same = Object.keys(previous).length === keys.length
  const out = {}
  for (const key of keys) {
    const shared = shareSpec(previous[key], next[key])
    if (!(key in previous) || shared !== previous[key]) same = false
    out[key] = shared
  }
  return same ? previous : out
}
