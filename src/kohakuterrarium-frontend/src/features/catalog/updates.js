/** Which version of a package the marketplace gives, and whether that is an update of an installed one. */

/** The version an install without one takes: the newest that names this KT, else the newest; withdrawn ones never. */
export function offeredVersion(entry) {
  const given = (entry?.versions || []).filter((version) => !version.yanked)
  return given.find((version) => version.fits) || given[0] || null
}

/** Whether every version of a package was withdrawn by its author. */
export function isWithdrawn(entry) {
  return Boolean(entry?.versions?.length) && !offeredVersion(entry)
}

/** A tag is written with a leading v, the version of a manifest without. */
export const plain = (version) => String(version || "").replace(/^v(?=\d)/, "")

/** `{ numbers, rest }` of a version such as 1.2.0-rc.1, or null for the name of a branch. */
function parts(version) {
  const found = /^(\d+(?:\.\d+)*)(.*)$/.exec(plain(version))
  return found && { numbers: found[1].split(".").map(Number), rest: found[2] }
}

/** Whether version `a` comes after `b`; a release comes after its own previews. */
function isNewer(a, b) {
  const [left, right] = [parts(a), parts(b)]
  if (!left || !right) return false
  for (let i = 0; i < Math.max(left.numbers.length, right.numbers.length); i++) {
    const step = (left.numbers[i] || 0) - (right.numbers[i] || 0)
    if (step) return step > 0
  }
  if (left.rest === right.rest) return false
  return !left.rest || (Boolean(right.rest) && left.rest > right.rest)
}

/** The tag an installed package can be updated to, "" when there is none. The `tag` it was taken at counts before the version of its manifest. */
export function updateFor(installed, entry) {
  const tag = offeredVersion(entry)?.tag || ""
  return isNewer(tag, installed?.tag || installed?.version) ? tag : ""
}
