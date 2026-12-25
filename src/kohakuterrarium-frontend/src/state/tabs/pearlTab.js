/** The address of one pearl by itself, a tab of KT: `pearl:<session>/<creature>/<pearl>`. */

const PREFIX = "pearl:"

/** The tab for the pearl with these names, as its session is saved under. */
export function pearlTab({ session, creature, pearl, title = "" }) {
  const id = PREFIX + [session, creature, pearl].map(encodeURIComponent).join("/")
  return { kind: "pearl", id, ...(title && { name: title }) }
}

/** The tab with this id, with the `session`, `creature` and `pearl` it names, or null. */
export function readPearlTab(id) {
  const parts = id.slice(PREFIX.length).split("/")
  if (!id.startsWith(PREFIX) || parts.length !== 3 || !parts.every(Boolean)) return null
  try {
    const [session, creature, pearl] = parts.map(decodeURIComponent)
    return { kind: "pearl", id, session, creature, pearl }
  } catch {
    return null
  }
}

/** The part of the page's address that opens the tab `id` again (`places.js`), empty for others. */
export function pearlAddress(id) {
  return readPearlTab(id) ? `pearl/${id.slice(PREFIX.length)}` : ""
}
