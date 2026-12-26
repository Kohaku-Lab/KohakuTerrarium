/**
 * What happens on a phone and wakes a creature: `{ what, which?, between? }`, the rules of
 * `utils/timing/happenings.py`.
 */

import api from "@/platform/api/api"

/** Those the app of KT tells of. */
export const HAPPENINGS = ["charging", "unplugged", "tag"]

/** The keys of a trigger that say what happens. */
export const RULE = ["what", "which", "between"]

/** What a new time of day begins with. */
export const EVENING = ["18:00", "23:00"]

/** The rule of a trigger without its days; null for one that goes by a clock. */
export function happeningOf(trigger) {
  const given = { ...trigger, ...(trigger.options || {}) }
  if (!given.what) return null
  return Object.fromEntries(
    RULE.filter((key) => given[key]?.length).map((key) => [key, given[key]]),
  )
}

/** The names of the tags that were touched, the last one first. */
export async function knownTags() {
  const { data } = await api.get("/happenings")
  const tags = data.happenings.filter(({ what, which }) => what === "tag" && which)
  return [...new Set(tags.map(({ which }) => which))]
}
