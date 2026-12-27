/** What a reader chose in the tabs of a session, for as long as the session is open. */

import { onBeforeUnmount } from "vue"

// The store of a session → its name and what was chosen in each of its tabs.
const kept = new WeakMap()

/**
 * Give `refs` what they had when the tab `part` of the session of `detail` was left last,
 * and note it again when the calling component goes. Returns whether there was something.
 */
export function useKept(detail, part, refs) {
  const { name } = detail
  const of = kept.get(detail)
  const had = of?.name === name ? of.parts[part] : null
  for (const [key, value] of Object.entries(had || {})) refs[key].value = value
  onBeforeUnmount(() => {
    if (detail.name !== name) return
    const values = Object.entries(refs).map(([key, one]) => [key, one.value])
    const before = kept.get(detail)
    const parts = before?.name === name ? before.parts : {}
    kept.set(detail, { name, parts: { ...parts, [part]: Object.fromEntries(values) } })
  })
  return Boolean(had)
}
